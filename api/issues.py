"""Public noncommercial issue terms only. No trading tape or credentials in responses."""
import json
from http.server import BaseHTTPRequestHandler
from scripts.issue_feed import get_feed


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        data=get_feed()
        payload=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','public, max-age=60')
        self.send_header('Vercel-CDN-Cache-Control','public, s-maxage=300' if data['fallback'] else 'public, s-maxage=3600, stale-while-revalidate=600')
        self.end_headers()
        self.wfile.write(payload)
