"""Durable answer acceptance and optimistic turn commits, independent of inference."""
import copy
import json
import re
import sqlite3
import time
from contextlib import closing
from difflib import SequenceMatcher
from uuid import uuid4


class TurnConflict(ValueError):
    pass


def commit(store, before, after):
    after['version'] = before.get('version', 0) + 1
    with closing(sqlite3.connect(store.path)) as db, db:
        cursor = db.execute('UPDATE live_sessions SET data=? WHERE id=? AND data=? AND owner=?',
                            (json.dumps(after), before['id'], json.dumps(before), store.owner))
        if cursor.rowcount != 1:
            raise TurnConflict('This interview changed. Reload it before continuing.')


def repeated(text, messages):
    normalize = lambda value: ' '.join(re.findall(r'\w+', value.lower()))
    candidate = normalize(text)
    return any(SequenceMatcher(None, candidate, normalize(m['content'])).ratio() >= .84
               for m in messages if m['role'] == 'assistant')


FALLBACKS = {
    'technical': ['How would you check the quality of data used for these job responsibilities?', 'Which job requirement would you need the most support with initially?', 'How would you verify that your work meets the requirements of this role?'],
    'behavioral': ['Can you describe a time you explained a complex finding to a colleague?', 'Tell me about a time you changed your approach after receiving feedback?', 'How have you handled competing priorities in a past project?'],
    'scenario': ['Suppose two stakeholders disagree about a deadline; how would you approach the situation?', 'Suppose the information needed for a task is incomplete; what would you do first?', 'Suppose a key assumption changes midway through a project; how would you respond?'],
    'hr': ['What would you like to clarify about the responsibilities in this role?', 'What support would help you get started in this role?', 'Which aspect of this role would you most like to develop further?'],
}


def reliable_answer_events(store, identifier, answer, generate, provider, grounded_provider,
                           request_id=None, expected_turn=None, expected_version=None, require_identity=False, voice_mode=None):
    if not isinstance(answer, str) or not answer.strip() or len(answer) > 3000:
        raise ValueError('Answer must contain 1–3000 characters')
    answer = answer.strip()
    if require_identity and (not isinstance(request_id, str) or not request_id or len(request_id)>100
                             or type(expected_turn) is not int or type(expected_version) is not int):
        raise ValueError('request_id, turn_id and version are required; reload the updated app')
    original = store.get(identifier)
    receipts = original.get('turn_receipts', {})
    if request_id in receipts:
        receipt = receipts[request_id]
        if receipt['answer'] != answer or receipt['turn_id'] != expected_turn:
            raise TurnConflict('A request ID cannot be reused for a different answer or turn')
        # A delayed retry must not roll the browser back to an earlier question.
        yield {'type':'done', 'session':original}
        return
    pending = original.get('pending_turn')
    request_id = request_id or (pending['request_id'] if pending else str(uuid4()))
    if original['status'] != 'active':
        raise ValueError('Interview is already complete')
    if expected_turn is not None and expected_turn != original['question_count']:
        raise TurnConflict('This answer belongs to an older question. Reload the interview.')
    if expected_version is not None and expected_version != original.get('version',0):
        raise TurnConflict('This interview changed. Reload before retrying.')
    if pending and (pending['request_id'] != request_id or pending['answer'] != answer):
        raise TurnConflict('An answer is already saved for this question. Retry that pending turn.')
    if pending and pending.get('voice_mode') and pending['voice_mode'] != voice_mode:
        raise TurnConflict('Retry the saved answer with its original question mode.')
    claimed = copy.deepcopy(original)
    if voice_mode in ('quick', 'model'):
        claimed['question_mode'] = voice_mode
    # Compact legacy receipts when the next turn is saved.
    for receipt in claimed.get('turn_receipts', {}).values():
        receipt.pop('result', None)
    claimed['pending_turn'] = {'request_id':request_id,'turn_id':original['question_count'],
        'voice_mode':voice_mode,
        'answer':answer,'status':'generating','attempts':(pending or {}).get('attempts',0)+1,
        'accepted_at':(pending or {}).get('accepted_at',time.time()),'started_at':time.time()}
    commit(store,original,claimed)
    yield {'type':'accepted','session':claimed}
    started=time.monotonic()
    class StagedStore:
        result = None
        def get(self, _): return copy.deepcopy(claimed)
        def put(self, value): self.result=value
    staged=StagedStore()
    duplicate_rejections=[]
    def checked(session, value):
        for attempt in range(2):
            proposal_context=copy.deepcopy(session)
            proposal_context['_retry_repeated_question']=bool(attempt)
            result=grounded_provider(proposal_context,value)
            if not repeated(result['content'],session['messages']): return result
            duplicate_rejections.append(result['content'])
        category=session['question_plan'][session['question_count']]
        for question in FALLBACKS[category]:
            if not repeated(question,session['messages']):
                return {'content':question,'category':category,'kind':'hypothetical' if category=='scenario' else 'grounded',
                        'sources':[{'id':'JD-1', 'text':session['job_description'][:450]}],
                        'generation_method':'standard_repetition_fallback'}
        raise RuntimeError('No unused fallback remains; trainer review is required')
    try:
        # Buffer output until the entire next turn is durable. A disconnected client
        # can then retry its request ID without rerunning generation.
        events=list(generate(staged,identifier,answer,provider,checked))
        result=staged.result
        if not result: raise RuntimeError('Generation did not produce a complete turn')
        if result['status']=='active' and repeated(result['messages'][-1]['content'],claimed['messages']):
            raise RuntimeError('Repeated question rejected; saved answer can be retried')
        result.pop('pending_turn',None)
        result['last_turn_event']={'request_id':request_id,'generation_seconds':round(time.monotonic()-started,3),
                                   'duplicate_rejections':duplicate_rejections,'status':'completed'}
        result.setdefault('turn_events',[]).append(copy.deepcopy(result['last_turn_event']))
        result['version']=claimed['version']+1
        result.setdefault('turn_receipts',{})[request_id]={'answer':answer,'turn_id':claimed['question_count']}
        commit(store,claimed,result)
    except Exception as error:
        failed=copy.deepcopy(claimed)
        failed['pending_turn'].update(status='failed',error=type(error).__name__,generation_seconds=round(time.monotonic()-started,3),duplicate_rejections=duplicate_rejections)
        failed.setdefault('turn_events',[]).append(copy.deepcopy(failed['pending_turn']))
        try: commit(store,claimed,failed)
        except TurnConflict: pass
        raise
    for event in events:
        if event['type']=='done': event={'type':'done','session':result}
        yield event
