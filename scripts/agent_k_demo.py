"""Run and replay a labeled Agent-K simulation against the real local voice API.

Candidate answers are supplied externally by Agent-K one question at a time.
Only synthetic audio is retained. No microphone or Teams participation is implied.
"""
from uuid import uuid4
import argparse
from difflib import SequenceMatcher
from html import escape
from io import BytesIO
import json
from pathlib import Path
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import wave

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/agent_k_demo'
BASE = 'http://127.0.0.1:8001'


def request(path, data=None, content_type='application/json'):
    req = urllib.request.Request(BASE+path, data=data, headers={'Content-Type': content_type})
    try:
        with urllib.request.urlopen(req, timeout=240) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        message = error.read().decode(errors='replace')
        error.close()
        raise RuntimeError(message) from error


def post_json(path, data):
    return json.loads(request(path, json.dumps(data).encode()))


def save(state):
    (OUT/'state.json').write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding='utf-8')
    render(state)


def render(state):
    turns = state['turns']
    cards = []
    for turn in turns:
        audio = ''.join(f'<p>{label}</p><audio controls preload="none" src="{name}"></audio>' for label,name in [('Interviewer',turn.get('question_audio')),('Agent-K simulated candidate',turn.get('answer_audio'))] if name)
        cards.append(f'''<article><span class="tag">{escape(turn['category'])} · Question {turn['number']}</span>
        <h2>{escape(turn['question'])}</h2>{audio}<p><b>Agent-K intended answer:</b> {escape(turn['intended_answer'])}</p>
        <p><b>System heard:</b> {escape(turn.get('transcript', {}).get('text','Pending'))}</p>
        <p class="timing">STT {turn.get('stt_seconds','—')} s · Interview model {turn.get('model_seconds','—')} s · Next speech {turn.get('next_tts_seconds','—')} s</p>
        <p>{escape(turn.get('error',''))}</p></article>''')
    findings = state.get('findings', [])
    findings_html = ''.join('<li>'+escape(item)+'</li>' for item in findings)
    replay = '<h2>Listen to the complete demo</h2><audio controls preload="none" src="full_interview.wav"></audio><p>Processing waits are omitted from this replay. Actual response times appear below.</p>' if state.get('complete') else '<p>Test in progress. Refresh to see new turns.</p>'
    html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Agent-K voice interview demo</title>
    <style>body{{margin:0;background:#0d1423;color:#eef3ff;font:16px/1.6 system-ui}}main{{max-width:940px;margin:auto;padding:32px 22px}}h1{{font-size:36px;line-height:1.2}}article,.intro{{background:#151f32;border:1px solid #344661;border-radius:16px;padding:24px;margin:22px 0}}h2{{font-size:21px}}audio{{width:100%}}.tag,.timing{{color:#a8caff}}a{{color:#a8caff}}li{{margin:8px 0}}.badge{{background:#254b45;padding:5px 12px;border-radius:20px}}p{{overflow-wrap:anywhere}}</style></head><body><main>
    <span class="badge">SIMULATED CANDIDATE · LOCAL VOICE TEST</span><h1>Agent-K interviews for Financial Analyst II</h1>
    <div class="intro"><p>Based on the supplied résumé and JD. Agent-K is an AI role-play candidate, not Deep Patel. Answers are synthetic and are not evidence of the real candidate's abilities or experience.</p>
    <p>Interviewer: local Phi-3 + Kokoro. Candidate: Agent-K, voiced with Kokoro. Listening: local Whisper. This tests the audio/API pipeline, not a live microphone, speakers or Teams.</p>
    <p><b>{len(turns)} of 8 answers recorded</b> · <a href="{BASE}/?session={state['session_id']}">Open saved interview</a> · <a href="state.json">Download test evidence</a></p>{replay}</div>
    <h2>Test findings</h2><ul>{findings_html or '<li>Evaluation in progress.</li>'}</ul>{''.join(cards)}</main></body></html>'''
    (OUT/'index.html').write_text(html, encoding='utf-8')


def initialize(resume, jd):
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT/'state.json').exists():
        raise RuntimeError('A demo already exists. Resume it instead of overwriting evidence.')
    documents = {}
    for kind, source in [('resume',resume),('job_description',jd)]:
        path=Path(source)
        result=json.loads(request('/api/documents/extract?'+urllib.parse.urlencode({'kind':kind,'filename':path.name}),path.read_bytes(),'application/octet-stream'))
        if result['characters'] > result['limit']: raise RuntimeError(f'{kind} needs manual shortening')
        documents[kind]=result['text']
    session=post_json('/api/sessions',dict(role='Financial Analyst II — Agent-K simulation',experience='4+ years claimed in supplied resume',skills='FP&A, forecasting, SQL, risk analysis, stakeholder collaboration',question_limit=8,**documents))
    state={'session_id':session['id'],'source_files':[Path(resume).name,Path(jd).name],'candidate':'Agent-K simulation, not the real candidate','turns':[],'complete':False}
    save(state)
    print(json.dumps({'session_id':session['id'],'question':session['messages'][-1]['content'],'category':session['messages'][-1].get('category')}),flush=True)


def run_turn(answer_file):
    state=json.loads((OUT/'state.json').read_text(encoding='utf-8'))
    session=json.loads(request('/api/sessions/'+state['session_id']))
    if session['status']!='active': raise RuntimeError('Interview already complete')
    if len(state['turns'])!=session['question_count']-1: raise RuntimeError('Evidence/session mismatch. Inspect before continuing')
    answer=Path(answer_file).read_text(encoding='utf-8').strip()
    if not answer or len(answer)>1500: raise ValueError('Candidate answer must be 1–1500 characters')
    number=session['question_count']; question=session['messages'][-1]
    turn={'number':number,'category':question.get('category','unknown'),'question':question['content'],'sources':question.get('sources',[]),'intended_answer':answer}
    state['turns'].append(turn)
    qfile=f'question_{number:02}.wav'
    if not (OUT/qfile).exists(): (OUT/qfile).write_bytes(request('/api/voice/speak',json.dumps({'text':question['content']}).encode()))
    turn['question_audio']=qfile
    from voice.tts_engine import load_engine
    import soundfile as sf
    engine=load_engine(ROOT/'voice/models')
    samples,rate=engine.create(answer,voice='am_adam',speed=1.0,lang='en-us')
    afile=f'agent_k_{number:02}.wav'; sf.write(OUT/afile,samples,rate,subtype='PCM_16')
    turn['answer_audio']=afile
    save(state)
    started=time.monotonic()
    transcript=json.loads(request('/api/voice/transcribe',(OUT/afile).read_bytes(),'audio/wav'))
    turn['stt_seconds']=round(time.monotonic()-started,2); turn['transcript']=transcript
    words=lambda s:re.findall(r"[a-z0-9]+",s.lower())
    turn['word_similarity']=round(SequenceMatcher(None,words(answer),words(transcript['text'])).ratio(),3)
    save(state)
    if transcript['retry']:
        turn['error']='Recognition requested a repeat; no answer submitted.'; save(state)
        raise RuntimeError(turn['error'])
    started=time.monotonic()
    try:
        raw=request('/api/sessions/'+state['session_id']+'/answer',json.dumps({'answer':transcript['text'],'request_id':str(uuid4()),'turn_id':session['question_count'],'version':session.get('version',0)}).encode())
        events=[json.loads(line) for line in raw.splitlines()]
        if events[-1]['type']!='done': raise RuntimeError(str(events[-1]))
        next_session=events[-1]['session']
    except Exception as error:
        turn['error']=str(error); save(state); raise
    turn['model_seconds']=round(time.monotonic()-started,2)
    next_question=next_session['messages'][-1]['content']
    started=time.monotonic()
    next_audio=request('/api/voice/speak',json.dumps({'text':next_question}).encode())
    turn['next_tts_seconds']=round(time.monotonic()-started,2)
    turn['answer_end_to_audio_ready_seconds']=round(turn['stt_seconds']+turn['model_seconds']+turn['next_tts_seconds'],2)
    name='closing.wav' if next_session['status']=='completed' else f'question_{number+1:02}.wav'
    (OUT/name).write_bytes(next_audio)
    state['complete']=next_session['status']=='completed'
    save(state)
    if state['complete']: combine(state)
    print(json.dumps({'turn':number,'heard':transcript['text'],'word_similarity':turn['word_similarity'], 'response_seconds':turn['answer_end_to_audio_ready_seconds'], 'next_question':next_question,'next_category':next_session['messages'][-1].get('category'),'status':next_session['status']},ensure_ascii=False),flush=True)


def combine(state):
    files=[]
    for turn in state['turns']: files.extend([turn['question_audio'],turn['answer_audio']])
    files.append('closing.wav')
    with wave.open(str(OUT/'full_interview.wav'),'wb') as target:
        target.setnchannels(1); target.setsampwidth(2); target.setframerate(24000)
        for name in files:
            with wave.open(str(OUT/name),'rb') as source:
                if (source.getnchannels(),source.getsampwidth(),source.getframerate())!=(1,2,24000): raise ValueError('Unexpected speech format')
                target.writeframes(source.readframes(source.getnframes()))
            target.writeframes(b'\x00'*24000)
    save(state)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    init=sub.add_parser('init');init.add_argument('--resume',required=True);init.add_argument('--jd',required=True)
    turn=sub.add_parser('turn');turn.add_argument('--answer-file',required=True)
    sub.add_parser('render')
    args=parser.parse_args()
    if args.command=='init': initialize(args.resume,args.jd)
    elif args.command=='turn': run_turn(args.answer_file)
    else: render(json.loads((OUT/'state.json').read_text(encoding='utf-8')))
