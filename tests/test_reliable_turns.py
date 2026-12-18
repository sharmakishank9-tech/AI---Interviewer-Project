import tempfile
import unittest
from pathlib import Path
from backend.live_interviewer import Store, create_session, answer_events
from backend.reliable_turns import TurnConflict, commit


class ReliableTurnsTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.directory.name)/'test.db')
        self.session=create_session(dict(role='Analyst',resume='Analyzed datasets',job_description='Analyze data',question_limit=8))
        self.store.put(self.session)

    def tearDown(self): self.directory.cleanup()

    def send(self, provider, request='one', turn=1, version=0, answer='I checked the totals.'):
        return list(answer_events(self.store,self.session['id'],answer,grounded_provider=provider,
            request_id=request,expected_turn=turn,expected_version=version,require_identity=True))

    @staticmethod
    def good(*_): return dict(content='How would you investigate inconsistent records?',category='technical',kind='grounded',sources=[])

    def test_failure_restart_retry_twice_advances_once(self):
        def fail(*_): raise RuntimeError('offline')
        with self.assertRaises(RuntimeError): self.send(fail)
        self.store=Store(self.store.path)
        saved=self.store.get(self.session['id'])
        self.assertEqual(saved['pending_turn']['answer'],'I checked the totals.')
        self.assertEqual(saved['question_count'],1)
        result=self.send(self.good,version=saved['version'])[-1]['session']
        replay=self.send(fail,version=0)[-1]['session']
        self.assertEqual(replay['messages'],result['messages'])
        self.assertEqual(self.store.get(self.session['id'])['question_count'],2)
        self.assertNotIn('pending_turn',result)

    def test_stale_tab_and_reused_key_rejected(self):
        self.send(self.good)
        with self.assertRaises(TurnConflict): self.send(self.good,request='two')
        with self.assertRaises(TurnConflict): self.send(self.good,answer='different')

    def test_lost_response_is_recoverable_after_commit(self):
        iterator=answer_events(self.store,self.session['id'],'I checked the totals.',grounded_provider=self.good,
            request_id='one',expected_turn=1,expected_version=0,require_identity=True)
        next(iterator); next(iterator); iterator.close()
        self.assertEqual(self.store.get(self.session['id'])['question_count'],2)
        self.assertEqual(self.send(self.good)[-1]['session']['question_count'],2)

    def test_duplicate_generation_uses_bounded_fallback(self):
        calls=[]
        def duplicate(s,a):
            calls.append(1)
            return dict(content=s['messages'][0]['content'],category='technical',kind='grounded',sources=[])
        result=self.send(duplicate)[-1]['session']
        self.assertEqual(len(calls),2)
        self.assertEqual(result['messages'][-1]['generation_method'],'standard_repetition_fallback')
        self.assertEqual(result['messages'][-1]['sources'][0]['text'], self.session['job_description'])
        self.assertNotEqual(result['messages'][0]['content'],result['messages'][-1]['content'])

    def test_compare_and_swap_rejects_stale_worker(self):
        before=self.store.get(self.session['id'])
        commit(self.store,before,{**before,'marker':'new'})
        with self.assertRaises(TurnConflict): commit(self.store,before,{**before,'marker':'old'})
        self.assertEqual(self.store.get(self.session['id'])['marker'],'new')

    def test_identity_required(self):
        with self.assertRaises(ValueError):
            list(answer_events(self.store,self.session['id'],'Answer',require_identity=True))

    def test_http_failure_restart_replay_and_stale_tab(self):
        import json
        import threading
        import urllib.request
        import urllib.error
        from http.server import ThreadingHTTPServer
        from unittest.mock import patch
        from backend.live_interviewer import handler_class
        failing=[True]
        def provider(*args):
            if failing[0]: raise RuntimeError('Injected inference outage')
            return self.good(*args)
        def wrapper(store,identifier,answer,**kwargs):
            return answer_events(store,identifier,answer,grounded_provider=provider,**kwargs)
        server=None
        def boot():
            srv=ThreadingHTTPServer(('127.0.0.1',0),handler_class(Store(self.store.path)))
            thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
            return srv,thread
        def post(payload):
            req=urllib.request.Request(f'http://127.0.0.1:{server.server_port}/api/sessions/{self.session["id"]}/answer',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
            try:
                with urllib.request.urlopen(req,timeout=5) as response:
                    return response.status,[json.loads(line) for line in response.read().splitlines()]
            except urllib.error.HTTPError as error:
                code=error.code;error.close();return code,None
        with patch('backend.live_interviewer.answer_events',side_effect=wrapper):
            server,thread=boot()
            try:
                payload=dict(answer='I checked the totals.',request_id='http-one',turn_id=1,version=0)
                status,events=post(payload)
                self.assertEqual(status,200)
                self.assertEqual(events[0]['type'],'accepted')
                self.assertEqual(events[-1]['type'],'error')
                server.shutdown();server.server_close();thread.join()
                server,thread=boot()
                with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/sessions/{self.session["id"]}') as response:
                    saved=json.load(response)
                self.assertEqual(saved['pending_turn']['answer'],payload['answer'])
                payload['version']=saved['version'];failing[0]=False
                self.assertEqual(post(payload)[0],200)
                self.assertEqual(post(payload)[1][-1]['session']['question_count'],2)
                self.assertEqual(post({**payload,'request_id':'stale-tab'})[0],409)
                self.assertEqual(self.store.get(self.session['id'])['question_count'],2)
            finally:
                server.shutdown();server.server_close();thread.join()
