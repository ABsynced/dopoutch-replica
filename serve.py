"""Run DoPoutch offline: python serve.py, then open http://localhost:8778/

Serves only the files in the site folder. Nothing is fetched from the internet,
and the Content-Security-Policy header stops the page from contacting other hosts.
"""
import functools
import http.server
import pathlib
import re
import sys
import threading
import webbrowser

SITE = pathlib.Path(__file__).resolve().parent / 'site'
URL = 'http://localhost:8778/'
CSP = ("default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; "
       "connect-src 'self' data: blob:")


class Handler(http.server.SimpleHTTPRequestHandler):
    # Keep connections open: opening one per file makes Windows reset some of them.
    protocol_version = 'HTTP/1.1'
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      '.js': 'application/javascript', '.webp': 'image/webp',
                      '.ogg': 'audio/ogg'}

    def translate_path(self, path):
        # Some pages from the grab still ask for name__hash.ext; the file is name.ext.
        return super().translate_path(re.sub(r'__[0-9a-f]{8}(?=\.\w+(?:\?|$))', '', path))

    def end_headers(self):
        self.send_header('Content-Security-Policy', CSP)
        self.send_header('Cache-Control', 'no-cache')
        # The site's own guest switch: without it, it asks /api/profil for an account.
        self.send_header('Set-Cookie', 'dopoutch-compte=0; Path=/; SameSite=Lax')
        super().end_headers()


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128
    # Windows would otherwise let a second copy bind the same port.
    allow_reuse_address = False


if __name__ == '__main__':
    try:
        server = Server(('127.0.0.1', 8778), functools.partial(Handler, directory=str(SITE)))
    except OSError:
        sys.exit('Port 8778 is already in use: DoPoutch is probably running. Open ' + URL)
    if '--open' in sys.argv:
        threading.Timer(0.5, webbrowser.open, [URL]).start()
    print('DoPoutch on', URL, '(Ctrl+C to stop)')
    server.serve_forever()
