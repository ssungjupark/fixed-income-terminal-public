"""Public noncommercial issue terms only. No trading tape or credentials in responses."""
import json
from urllib.parse import urlsplit, parse_qs
from scripts.issuer_credit import analyze
from http.server import BaseHTTPRequestHandler
from scripts.issue_feed import get_feed


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        data=get_feed()
        query=parse_qs(urlsplit(self.path).query)
        if query.get('watch')==['1']:
            from scripts.credit_risk import monitor
            data=monitor(data)
        elif 'isin' in query:
            data=analyze(data,query['isin'][0])
        payload=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','public, max-age=60')
        self.send_header('Vercel-CDN-Cache-Control','public, s-maxage=300' if data.get('fallback',True) else 'public, s-maxage=3600, stale-while-revalidate=600')
        self.end_headers()
        self.wfile.write(payload)
