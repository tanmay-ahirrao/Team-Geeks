"""A local stand-in for the Langfuse server. It keeps every request the real SDK sends, so a test can read all of it."""
import gzip
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.sdk.trace import TracerProvider


def _any(v):
    kind = v.WhichOneof("value")
    if kind == "array_value":
        return [_any(x) for x in v.array_value.values]
    if kind == "kvlist_value":
        return {x.key: _any(x.value) for x in v.kvlist_value.values}
    return getattr(v, kind) if kind else None


class FakeLangfuse:
    def __init__(self):
        self.requests = []          # (method, path, headers, body bytes after gzip)
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _serve(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if self.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                outer.requests.append((self.command, self.path, dict(self.headers), body))
                if self.path.startswith("/api/public/projects"):
                    out, ctype = json.dumps({"data": [{"id": "fake-project", "name": "fake", "metadata": {},
                                                       "organization": {"id": "o", "name": "o"}}]}).encode(), "application/json"
                else:
                    out, ctype = b"", "application/x-protobuf"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            do_GET = do_POST = do_PUT = do_PATCH = _serve

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.client = None

    def connect(self, public_key):
        """The real SDK, pointed at this server, with its own OpenTelemetry provider."""
        from langfuse import Langfuse
        self.client = Langfuse(public_key=public_key, secret_key="sk-fake", host=self.url,
                               tracer_provider=TracerProvider())
        return self.client

    def spans(self):
        out = []
        for _, path, _, body in self.requests:
            if not path.endswith("/v1/traces"):
                continue
            msg = ExportTraceServiceRequest.FromString(body)
            for rs in msg.resource_spans:
                for ss in rs.scope_spans:
                    for s in ss.spans:
                        out.append({"name": s.name, "trace_id": s.trace_id.hex(),
                                    "attributes": {a.key: _any(a.value) for a in s.attributes},
                                    "resource": {a.key: _any(a.value) for a in rs.resource.attributes},
                                    "scope": {a.key: _any(a.value) for a in ss.scope.attributes},
                                    "events": len(s.events), "links": len(s.links), "status": s.status.message})
        return out

    def wire_text(self):
        """Everything that left the process, as one string: request lines, headers and raw bodies."""
        return "\n".join(f"{m} {p} {h} {b.decode('utf-8', 'replace')}" for m, p, h, b in self.requests)

    def clear(self):
        self.requests.clear()

    def close(self):
        if self.client is not None:
            self.client.shutdown()
        self.server.shutdown()
        self.server.server_close()
