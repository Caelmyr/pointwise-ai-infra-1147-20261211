"""JSON HTTP transport for the physical desk operations."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from json import dumps
from sqlite3 import Error as DatabaseError
from urllib.parse import unquote, urlsplit

from ..film import MAX_DOC, LabError, read_document
from ..vault import catalog
from .actions import EDITS, PLAIN


def serve(bench, host, port):
    class DeskHandler(BaseHTTPRequestHandler):
        def write_json(self, payload, code=200):
            body = dumps(payload, sort_keys=True).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def respond(self, work):
            try:
                result = work()
            except LabError as err:
                self.write_json({'error': str(err)}, 400)
            except DatabaseError:
                self.write_json({'error': 'vault is unavailable'}, 503)
            else:
                self.write_json(result)

        def load_request(self):
            self.connection.settimeout(2)
            media = self.headers.get_content_type()
            if self.headers.get('Transfer-Encoding') or media != 'application/json':
                raise LabError('supply one bounded JSON body')
            length = self.headers.get('Content-Length', '')
            if len(length) > 10 or not length.isdecimal() or int(length) > MAX_DOC:
                raise LabError('invalid body length')
            try:
                body = self.rfile.read(int(length))
            except TimeoutError as exc:
                raise LabError('incomplete request body') from exc
            if len(body) != int(length):
                raise LabError('incomplete request body')
            return read_document(body)

        def log_message(self, template, *args):
            line = template % args
            safe = ''.join(ch if 32 <= ord(ch) < 127 else '?' for ch in line)
            super().log_message('%s', safe)

        def path_parts(self):
            return urlsplit(self.path).path.split('/')[1:]

        def do_GET(self):
            path = self.path_parts()
            if path == ['healthz']:
                self.write_json({'ok': True, 'service': 'lanterndesk'})
                return
            if path == ['strips']:
                self.respond(lambda: catalog(bench.vault, {'after': None, 'size': 25}))
                return
            if len(path) == 3 and path[0] == 'strips' and path[2] in PLAIN - EDITS:
                self.respond(lambda: bench.run(unquote(path[1]), path[2]))
                return
            self.write_json({'error': 'no readable resource at this path'}, 404)

        def do_POST(self):
            path = self.path_parts()
            if path == ['strips']:
                self.respond(lambda: catalog(bench.vault, self.load_request()))
                return
            if len(path) != 3 or path[0] != 'strips':
                self.write_json({'error': 'no darkroom command at this path'}, 404)
                return
            self.respond(lambda: bench.run(unquote(path[1]), path[2], self.load_request()))

    return ThreadingHTTPServer((host, port), DeskHandler)
