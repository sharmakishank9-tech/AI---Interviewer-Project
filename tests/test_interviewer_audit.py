"""Regression checks for real turn routing, review evidence and recovery."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch

from backend.grounding import validate_question
from backend.live_interviewer import Store, create_session, report, answer_events, voice_question, handler_class
from backend.quick_questions import quick_question
from backend.reliable_turns import TurnConflict


class InterviewAudit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / 'sessions.db')
        self.config = dict(role='Data Engineer', resume='Used Spark.',
                           job_description='Spark, Kubernetes, SQL and ETL.', question_limit=8)
        self.session = create_session(self.config)
        self.store.put(self.session)

    def send(self, number, answer, provider=quick_question, mode='quick'):
        return list(answer_events(self.store, self.session['id'], answer, grounded_provider=provider,
                                  expected_turn=number, voice_mode=mode, request_id=str(number)))[-1]['session']

    def test_team_probe_then_move_on(self):
        with patch('backend.live_interviewer.grounded_question', side_effect=AssertionError('slow inference')):
            probe = voice_question(self.session, 'We built an ETL job.')
        self.assertEqual(probe['probe'], 'ownership')
        self.assertIn('personally', probe['content'])
        session = self.send(1, 'We built an ETL job.')
        self.assertEqual(session['messages'][-1]['probe'], 'ownership')
        session = self.send(2, 'We built an ETL job.')
        self.assertEqual(session['messages'][-1]['category'], 'behavioral')
        self.assertNotIn('probe', session['messages'][-1])
        session = self.send(3, 'I explained the change to the team.')
        self.assertEqual(session['messages'][-1]['probe'], 'outcome')

    def test_sufficient_declined_and_short_interviews(self):
        for answer in ('I built a report and reduced latency by 35%.', 'I never built one.',
                       'I automated reconciliation and tested it.', 'I would prefer not to answer.'):
            self.assertNotIn('probe', quick_question(self.session, answer))
        session = create_session({**self.config, 'question_limit':4})
        self.assertEqual(quick_question(session, 'We built ETL.')['category'], 'behavioral')

    def test_named_topic_boundary_and_citations(self):
        jd = 'MySQL ' + ' ' * 441 + 'Kubernetes and ETL.'
        session = create_session({**self.config, 'job_description':jd})
        first = session['messages'][0]
        self.assertIn('Kubernetes', first['content'])
        self.assertEqual([s['id'] for s in first['sources']], ['JD-1','JD-2'])
        self.assertIn('Kubernetes', ''.join(s['text'] for s in first['sources']))
        self.assertIn('ETL', quick_question(session, 'I used ETL.')['content'])

    def test_blocks_assumed_results_private_topics_and_unrelated_tools(self):
        sources = [{'id':'JD-1','text':'Build Python APIs.'}]
        for question in ('How did you save your previous employer ten million dollars?',
                         'How did you cut costs by 50% at Acme?', 'What is your marital status?',
                         'How old are you?', 'How would you scale Kubernetes?'):
            raw = dict(question=question, kind='grounded', source_ids=['JD-1'])
            with self.assertRaises(ValueError):
                validate_question(json.dumps(raw), sources, 'technical')
        neutral = dict(question='How would you test Python APIs?', kind='grounded', source_ids=['JD-1'])
        self.assertEqual(validate_question(json.dumps(neutral), sources, 'technical')['content'], neutral['question'])

    def test_delayed_retry_returns_latest_and_review_quotes_answers(self):
        for i in range(1,9):
            session = self.send(i,'We built an ETL job.' if i == 1 else 'I used SQL.')
        replay = self.send(1,'We built an ETL job.')
        self.assertEqual(replay['status'],'completed')
        self.assertEqual(replay['messages'],session['messages'])
        self.assertTrue(all('result' not in entry for entry in replay['turn_receipts'].values()))
        data = report(replay)
        review = data['review']
        self.assertEqual(review['follow_ups'],[2])
        self.assertEqual(len(review['sections']),4)
        self.assertEqual(sum(s['count'] for s in review['sections']),8)
        for s in review['sections']:
            self.assertIn(s['quote'],data['evidence'][s['question_number']-1]['answer'])
        sql = next(t for t in review['topics'] if t['term']=='SQL')
        self.assertEqual(sql['mentioned'], list(range(2,9)))
        self.assertEqual(sql['asked'][0],1)

    def test_pending_answer_cannot_silently_change_strategy(self):
        def offline(*_):
            raise RuntimeError('offline')
        with self.assertRaises(RuntimeError):
            self.send(1,'I tested it.', offline)
        with self.assertRaises(TurnConflict):
            self.send(1,'I tested it.',mode='model')
        self.assertEqual(self.send(1,'I tested it.')['question_count'],2)

    def test_guided_interviews_finish_for_every_length(self):
        for count in range(4,21):
            session = create_session({**self.config,'question_limit':count})
            self.store.put(session)
            self.session = session
            for number in range(1,count+1):
                session = self.send(number, ('I built it.', 'We built it.', 'I checked the totals.')[number % 3])
            questions = [m for m in session['messages'] if m.get('category')]
            self.assertEqual([m['category'] for m in questions], session['question_plan'])
            self.assertEqual(len(set(q['content'] for q in questions)),count)
            self.assertTrue(all(q['sources'] for q in questions))
            self.assertEqual(session['status'],'completed')

    def test_unrelated_interview_can_continue_during_slow_turn(self):
        other = create_session(self.config)
        self.store.put(other)
        entered, release = threading.Event(), threading.Event()
        def slow(session, answer):
            if session['id'] == self.session['id']:
                entered.set()
                release.wait(8)
            return quick_question(session, answer)
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler_class(self.store))
        def post(session):
            payload = dict(turn_id=1, request_id='one', version=0, answer='I used SQL.', voice_mode='quick')
            url = f"http://127.0.0.1:{server.server_port}/api/sessions/{session['id']}/answer"
            with urlopen(Request(url, data=json.dumps(payload).encode()), timeout=10) as r:
                return json.loads(r.read().splitlines()[-1])['type']
        with patch('backend.live_interviewer.quick_question', side_effect=slow):
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            results = []
            worker = threading.Thread(target=lambda: results.append(post(self.session)))
            worker.start()
            try:
                self.assertTrue(entered.wait(3))
                with self.assertRaises(HTTPError) as error:
                    post(self.session)
                self.assertEqual(error.exception.code, 409)
                error.exception.close()
                self.assertEqual(post(other),'done')
                self.assertTrue(worker.is_alive())
            finally:
                release.set()
                worker.join(10)
                server.shutdown()
                server.server_close()
                thread.join()
            self.assertEqual(results,['done'])
