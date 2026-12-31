"""The worker's department webhook, against a real local HTTP server."""
import json
import threading
import time
import uuid
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.core.config import settings
from app.db.models import Grievance, WebhookDelivery, WorkOrder
from app.db.session import SessionLocal, init_db
from app.services import webhook


@pytest.fixture
def server(monkeypatch):
    got, replies = [], []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            got.append((self.headers["Idempotency-Key"], json.loads(body)))
            code = replies.pop(0) if replies else 200
            if code == "slow":
                time.sleep(0.6)
                code = 200
            try:
                self.send_response(code)
                self.end_headers()
            except OSError:
                pass

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings, "WEBHOOK_URL", f"http://127.0.0.1:{srv.server_port}/hook")
    monkeypatch.setattr(settings, "WEBHOOK_TIMEOUT_SECONDS", 0.2)
    yield got, replies
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def db():
    init_db()
    with SessionLocal() as s:
        s.query(WebhookDelivery).delete()            # rows other tests left waiting
        s.commit()
        yield s


def work_order(db):
    ref = f"WH-{uuid.uuid4().hex[:8]}"
    db.add(Grievance(reference_no=ref, citizen_id="cit_wh", raw_text="SECRET complaint words", taluka="Nanded",
                     locality="Vazirabad", priority="L3"))
    db.add(WorkOrder(grievance_id=ref, department_id="D002", assignee="Officer", mock_webhook_id="MOCK-WEBHOOK-D002",
                     payload="{}"))
    db.commit()
    return ref


def later():
    return webhook._now() + timedelta(hours=1)


def row(db):
    db.expire_all()
    return db.query(WebhookDelivery).one()


def test_sent_once_with_ids_only(db, server):
    got, _ = server
    ref = work_order(db)
    assert webhook.deliver_one(db) == "delivered"
    assert webhook.deliver_one(db, later()) is None and len(got) == 1
    key, body = got[0]
    assert body["reference_no"] == ref and key == row(db).key
    assert set(body) == {"event", "work_order_id", "reference_no", "department_id", "priority"}


@pytest.mark.parametrize("first", [503, "slow"])
def test_error_or_timeout_is_retried_with_the_same_key(db, server, first):
    got, replies = server
    replies.append(first)
    work_order(db)
    assert webhook.deliver_one(db) == "pending"
    assert webhook.deliver_one(db) is None                      # backoff not over
    assert webhook.deliver_one(db, later()) == "delivered"
    assert webhook.deliver_one(db, later()) is None
    assert len(got) == 2 and got[0][0] == got[1][0]


def test_gives_up(db, server, monkeypatch):
    got, replies = server
    monkeypatch.setattr(settings, "WEBHOOK_MAX_ATTEMPTS", 2)
    replies.extend([500, 500])
    work_order(db)
    assert [webhook.deliver_one(db, later() + timedelta(hours=i)) for i in range(3)] == ["pending", "failed", None]
    assert len(got) == 2


def test_client_error_and_redirect_are_not_retried(db, server):
    got, replies = server
    for code in (400, 302):
        db.query(WebhookDelivery).delete()
        db.commit()
        replies.append(code)
        work_order(db)
        assert webhook.deliver_one(db) == "failed"
    assert len(got) == 2


def test_no_url_sends_nothing(db, server, monkeypatch):
    got, _ = server
    monkeypatch.setattr(settings, "WEBHOOK_URL", "")
    work_order(db)
    assert webhook.deliver_one(db) == "skipped" and not got
