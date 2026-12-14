"""Password-protected, temporary single-tester server. Never use the private DB."""
import base64
import hmac
import json
from pathlib import Path
import secrets
import time
from http.server import ThreadingHTTPServer
from backend.live_interviewer import Store, handler_class, ROOT

CONFIG = ROOT / 'reports/deployment/access.json'


def prepare():
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    value = dict(username='tester', password=secrets.token_urlsafe(24), origin='', expires=time.time()+8*3600)
    CONFIG.write_text(json.dumps(value,indent=2),encoding='utf-8')
    print('Tester credentials saved locally in reports/deployment/access.json',flush=True)


def protected_handler(store, config_path=CONFIG):
    parent=handler_class(store)
    class Protected(parent):
        def end_headers(self):
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('X-Frame-Options','DENY')
            super().end_headers()

        def authorize(self):
            try: config=json.loads(config_path.read_text(encoding='utf-8'))
            except Exception:
                self.json_response(503,{'error':'Tester access is not configured'});return False
            if time.time()>=config['expires']:
                self.json_response(403,{'error':'This test link has expired'});return False
            expected='Basic '+base64.b64encode((config['username']+':'+config['password']).encode()).decode()
            if not hmac.compare_digest(self.headers.get('Authorization',''),expected):
                self.send_response(401)
                self.send_header('WWW-Authenticate','Basic realm="Private interviewer test"')
                self.send_header('Content-Length','0');self.end_headers();return False
            allowed={f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'}
            if config.get('origin'): allowed.add(config['origin'])
            origin=self.headers.get('Origin')
            if origin and origin not in allowed:
                self.json_response(403,{'error':'Untrusted request origin'});return False
            if self.headers.get('Sec-Fetch-Site')=='cross-site':
                self.json_response(403,{'error':'Cross-site requests are disabled'});return False
            # The outer boundary has validated the external origin. Adapt it for
            # the unchanged localhost-only inner handler.
            if origin:
                self.headers.replace_header('Origin',f'http://127.0.0.1:{self.server.server_port}')
            return True

        def do_GET(self):
            if self.authorize(): super().do_GET()

        def do_POST(self):
            if self.authorize(): super().do_POST()

    return Protected


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare',action='store_true')
    args=parser.parse_args()
    if args.prepare: prepare()
    else:
        if not CONFIG.exists(): raise SystemExit('Run with --prepare first')
        server=ThreadingHTTPServer(('127.0.0.1',8005),protected_handler(Store(ROOT/'database/tester_demo.sqlite3')))
        print('Protected tester server on localhost:8005; isolated test database',flush=True)
        server.serve_forever()
