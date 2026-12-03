#!/usr/bin/env python3
"""Wait for one "Book" click from a flight report page, write it to a file, then exit.

The agent runs this in the background after opening a report; the process exiting
re-invokes the agent, which reads the request file and drives the booking up to payment.

Usage: book_listener.py --token-file flight-report/.book-token --out flight-report/book-request.json [--port 8768]
"""
import argparse
import json
import pathlib
from http.server import BaseHTTPRequestHandler, HTTPServer

ap = argparse.ArgumentParser()
ap.add_argument("--token-file", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--port", type=int, default=8768)
args = ap.parse_args()
TOKEN = pathlib.Path(args.token_file).read_text().strip()
FIELDS = ("option", "date", "fare", "price", "where", "url")
done = False


class H(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        global done
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 8192)))
        except (ValueError, json.JSONDecodeError):
            body = {}
        ok = self.path == "/book" and isinstance(body, dict) and body.get("token") == TOKEN
        self.send_response(200 if ok else 403)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"ok": ok}).encode())
        if ok:
            req = {k: str(body.get(k, ""))[:300] for k in FIELDS}
            pathlib.Path(args.out).write_text(json.dumps(req, indent=1, ensure_ascii=False))
            print("BOOK REQUEST:", json.dumps(req, ensure_ascii=False), flush=True)
            done = True

    def log_message(self, *a):
        pass


srv = HTTPServer(("127.0.0.1", args.port), H)
print(f"Listening for Book clicks on 127.0.0.1:{args.port}", flush=True)
while not done:
    srv.handle_request()
