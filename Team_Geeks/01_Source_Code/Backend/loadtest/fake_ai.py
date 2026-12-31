"""Stands in for Sarvam: same response shape, a fixed delay, no network. GET /count shows how often it was called."""
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DELAY = float(os.getenv("FAKE_AI_DELAY", "1.5"))
CALLS = []
DRAFT = {"category_id": "C001", "category_name": "Road damage", "category_confidence": 0.9,
         "description": "Deep potholes on the main road near Vazirabad", "taluka": "Nanded", "locality": "Vazirabad",
         "normalized_english": "Deep potholes on the main road near Vazirabad", "urgency": "MEDIUM",
         "language": "English", "is_ready_for_confirmation": True}


class Handler(BaseHTTPRequestHandler):
    def reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply({"calls": len(CALLS)})

    def do_POST(self):
        asked = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8", "replace")
        CALLS.append(1)
        time.sleep(DELAY)
        text = json.dumps(DRAFT) if "JSON" in asked else DRAFT["normalized_english"]
        self.reply({"choices": [{"message": {"content": text}}], "usage": {"total_tokens": 100}})

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    request_queue_size = 1024
    daemon_threads = True


if __name__ == "__main__":
    Server(("127.0.0.1", 8098), Handler).serve_forever()
