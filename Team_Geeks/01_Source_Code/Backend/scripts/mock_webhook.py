"""Tiny local receiver: prints every webhook it gets."""
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        print(self.headers.get("Idempotency-Key"), body.decode(), flush=True)
        self.send_response(200)
        self.end_headers()


if __name__ == "__main__":
    print("listening on http://127.0.0.1:8099/webhook", flush=True)
    HTTPServer(("127.0.0.1", 8099), Handler).serve_forever()
