"""Temporary stores and simulated browsers for the local practice server."""
import base64
import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest

from backend.live_interviewer import Store, create_session, handler_class
from backend.tester_server import protected_handler

CONFIG = dict(role="Curator", experience="2", target_level="mid", resume="I assisted at an exhibition.", job_description="Assess exhibits.", question_limit=4)


class InterviewPrivacy(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.store = Store(self.directory / 'test.db')
        self.auth = 'Basic ' + base64.b64encode(b'tester:synthetic-only').decode()

    def start(self, handler):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval':.02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def request(self, method, path, data=None, cookie='', headers=None):
        conn = HTTPConnection('127.0.0.1', self.port, timeout=4)
        try:
            conn.request(method, path, json.dumps(data) if data is not None else None,
                         headers={'Authorization':self.auth, 'Cookie':cookie, **(headers or {})})
            response = conn.getresponse()
            body = response.read()
            value = json.loads(body.splitlines()[-1]) if body else {}
            return response.status, value, response.headers
        finally:
            conn.close()

    def test_new_interview_requires_experience_and_target(self):
        self.start(handler_class(self.store))
        for key in ('experience', 'target_level'):
            data = CONFIG.copy()
            del data[key]
            self.assertEqual(self.request('POST', '/api/sessions', data)[0], 400)
            data[key] = ' '
            self.assertEqual(self.request('POST', '/api/sessions', data)[0], 400)
        code, session, _ = self.request('POST', '/api/sessions', dict(CONFIG, experience=0))
        self.assertEqual(code, 201)
        self.assertEqual(session['experience_plan']['start'], 'entry')

    def test_tester_history_bound_to_browser_including_report_submission_and_removal(self):
        config = self.directory / 'access.json'
        config.write_text(json.dumps(dict(username='tester', password='synthetic-only', expires=time.time()+600)))
        self.store.put(create_session(CONFIG))
        self.start(protected_handler(self.store, config))
        path = '/api/sessions'
        code, session, headers = self.request('POST', path, CONFIG)
        self.assertEqual(code, 201)
        cookie = headers['Set-Cookie']
        self.assertIn('HttpOnly', cookie)
        self.assertIn('SameSite=Strict', cookie)
        first = cookie.split(';')[0]
        _, rows, headers = self.request('GET', path)
        second = headers['Set-Cookie'].split(';')[0]
        self.assertEqual(rows, [])
        self.assertNotEqual(first, second)
        self.assertEqual([r['id'] for r in self.request('GET', path, cookie=first)[1]], [session['id']])
        url = path + '/' + session['id']
        payload = dict(answer='I checked the exhibits.', request_id='one', turn_id=1, version=0, voice_mode='quick')
        for route in (url, url+'/report'):
            self.assertEqual(self.request('GET', route, cookie=second)[0],404)
            self.assertEqual(self.request('GET', route, cookie=first)[0],200)
        self.assertEqual(self.request('POST',url+'/answer',payload,second)[0],404)
        self.assertEqual(self.request('DELETE',url,cookie=second,headers={'If-Match':'"0"'})[0],404)
        self.assertEqual(self.request('POST',url+'/answer',payload,first)[1]['type'],'done')
        self.assertEqual(self.request('DELETE',url,cookie=first,headers={'If-Match':'"0"'})[0],409)
        self.assertEqual(self.request('DELETE',url,cookie=first)[0],428)
        self.assertEqual(self.request('DELETE',url,cookie=first,headers={'If-Match':'"2"'})[0],200)
        self.assertEqual(self.request('GET', url, cookie=first)[0],404)
        self.assertEqual(len(self.store.list()),1)

    def test_existing_local_store_survives_upgrade(self):
        path = self.directory / 'legacy.db'
        session = create_session(CONFIG)
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE live_sessions (id TEXT PRIMARY KEY, created TEXT NOT NULL, data TEXT NOT NULL)")
            db.execute("INSERT INTO live_sessions VALUES (?,?,?)", (session['id'],session['created'],json.dumps(session)))
        db.close()
        self.assertEqual(Store(path).get(session['id']), session)
        self.assertEqual(Store(path).scoped('tester').list(), [])

    def test_local_history_has_consistent_request_checks(self):
        self.start(handler_class(self.store))
        path = '/api/sessions'
        code, _, headers = self.request('GET',path)
        self.assertEqual(code,200)
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertEqual(headers['Referrer-Policy'],'no-referrer')
        self.assertIn("frame-ancestors 'none'",headers['Content-Security-Policy'])
        for method in ('GET','POST','DELETE'):
            self.assertEqual(self.request(method,path,headers={'Origin':'https://unrelated.example'})[0],403)
        self.assertEqual(self.request('GET',path+'/')[0],404)
        self.assertEqual(self.request('GET',path+'/foo/other')[0],404)

    def test_unconfigured_tester_fails_closed(self):
        config = self.directory / 'bad.json'
        config.write_text('{}')
        self.start(protected_handler(self.store,config))
        self.assertEqual(self.request('GET','/api/sessions')[0],503)
