"""Password-protected, temporary single-tester server. Never use the private DB."""
import base64
import hmac
import json
import math
import re
from http.cookies import SimpleCookie, CookieError
from urllib.parse import urlsplit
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
            if getattr(self, 'new_cookie', None):
                self.send_header('Set-Cookie', self.new_cookie)
            super().end_headers()

        def authorize(self):
            try:
                config = json.loads(config_path.read_text(encoding='utf-8'))
                if not all(isinstance(config[k], str) and config[k] for k in ('username', 'password')):
                    raise ValueError()
                expires = float(config['expires'])
                origin = config.get('origin') or ''
                url = urlsplit(origin)
                if (not math.isfinite(expires) or (origin and
                        (not url.hostname or url.username or origin != 'https://' + url.netloc))):
                    raise ValueError()
            except (KeyError, TypeError, ValueError, OSError, AttributeError, OverflowError):
                self.json_response(503,{'error':'Tester access is not configured'});return False
            if time.time()>=expires:
                self.json_response(403,{'error':'This test link has expired'});return False
            expected=b'Basic '+base64.b64encode((config['username']+':'+config['password']).encode())
            if not hmac.compare_digest(self.headers.get('Authorization','').encode(),expected):
                self.send_response(401)
                self.send_header('WWW-Authenticate','Basic realm="Private interviewer test"')
                self.send_header('Content-Length','0');self.end_headers();return False
            if not self.trusted_request(origin):
                return False
            # Login grants access to the pilot. Each browser gets its own
            # history within that login. Never send the DB owner key to it.
            name = '__Host-cadence' if origin else 'cadence_tester'
            cookies = SimpleCookie()
            try:
                cookies.load(self.headers.get('Cookie', ''))
            except CookieError:
                cookies.clear()
            token = cookies[name].value if name in cookies else ''
            if not re.fullmatch('[a-f0-9]{64}', token):
                token = secrets.token_hex(32)
                self.new_cookie = (f'{name}={token}; Path=/; HttpOnly; SameSite=Strict; '
                                   f'Max-Age={max(1, int(expires-time.time()))}' +
                                   ('; Secure' if origin else ''))
            owner = hmac.digest(config['password'].encode(), token.encode(), 'sha256').hex()
            self.sessions = store.scoped(owner)
            return True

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
