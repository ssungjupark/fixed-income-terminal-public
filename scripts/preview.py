"""Serve the public build with its clean URLs on Windows."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
from urllib.parse import urlsplit

class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        path=urlsplit(self.path).path
        if re.fullmatch(r'/(market|curves|strategies|bonds(/[^/]+/analytics)?|portfolios(/[^/]+)?|reports|repo)/?',path):
            self.path='/index.html'
        super().do_GET()

if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]/'dist'
    ThreadingHTTPServer(('127.0.0.1',4173),partial(Handler,directory=str(root))).serve_forever()
