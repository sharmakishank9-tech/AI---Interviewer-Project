import base64
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer
from backend.live_interviewer import Store
from backend.tester_server import protected_handler


class TesterAccessTests(unittest.TestCase):
    def test_authentication_origin_expiry_and_empty_store(self):
        with tempfile.TemporaryDirectory() as directory:
            config=Path(directory)/'access.json'
            settings=dict(username='tester',password='test-only-secret',origin='https://demo.example',expires=time.time()+60)
            config.write_text(json.dumps(settings))
            server=ThreadingHTTPServer(('127.0.0.1',0),protected_handler(Store(Path(directory)/'empty.db'),config))
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            auth='Basic '+base64.b64encode(b'tester:test-only-secret').decode()
            def call(path='/',headers=None,data=None):
                req=urllib.request.Request(f'http://127.0.0.1:{server.server_port}'+path,headers=headers or {},data=data)
                try:
                    with urllib.request.urlopen(req,timeout=5) as response: return response.status,response.read()
                except urllib.error.HTTPError as error:
                    code=error.code;error.close();return code,b''
            try:
                for path in ['/','/api/sessions','/api/voice/status','/interviewer.js']:
                    self.assertEqual(call(path)[0],401)
                self.assertEqual(call(headers={'Authorization':'Basic wrong'})[0],401)
                self.assertEqual(json.loads(call('/api/sessions',{'Authorization':auth})[1]),[])
                self.assertEqual(call(headers={'Authorization':auth,'Origin':'https://evil.example'})[0],403)
                self.assertEqual(call(headers={'Authorization':auth,'Sec-Fetch-Site':'cross-site'})[0],403)
                body=json.dumps(dict(role='Synthetic tester',resume='Built reports',job_description='Build reports',
                                     experience='3',target_level='senior',question_limit=4)).encode()
                self.assertEqual(call('/api/sessions',{'Authorization':auth,'Origin':'https://demo.example'},body)[0],201)
                settings['expires']=0;config.write_text(json.dumps(settings))
                self.assertEqual(call(headers={'Authorization':auth})[0],403)
            finally:
                server.shutdown();server.server_close();worker.join()
