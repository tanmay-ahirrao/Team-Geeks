"""Citizens sign up, then file complaints through POST /api/grievances/submit (the path the worker processes).
Normally started by run_loadtest.py. Makes no AI calls when SARVAM_API_KEY is empty on the server."""
import json
import math
import os
import random
import time
import uuid

import gevent
from locust import HttpUser, between, events, task

RUN_ID = os.getenv("LT_RUN_ID") or uuid.uuid4().hex[:8]
TICKETS = int(os.getenv("LT_TICKETS", "3"))
OUT = os.getenv("LT_OUT", "loadtest_result.json")

ISSUES = ["Deep pothole on the road", "Streetlight is not working", "Garbage has not been collected",
          "Water pipe is leaking", "Drain is blocked and overflowing"]
PLACES = ["Vazirabad", "Shivaji Nagar", "Taroda Naka", "Anand Nagar", "CIDCO", "Itwara"]

data = {"run_id": RUN_ID, "registered": 0, "register_failed": 0, "finished_users": 0,
        "submit_ms": [], "submit_failed": 0, "acked": [], "errors": {}}


def note_error(what, response):
    key = f"{what} HTTP {response.status_code}"
    data["errors"][key] = data["errors"].get(key, 0) + 1


class Citizen(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        self.filed = 0
        self.ready = False
        name = f"lt_{RUN_ID}_{uuid.uuid4().hex[:10]}"
        r = self.client.post("/api/auth/register", timeout=60, name="register",
                             json={"username": name, "password": "Lt-" + uuid.uuid4().hex})
        if r.status_code != 200:
            note_error("register", r)
            data["register_failed"] += 1
            data["finished_users"] += 1
            return                      # stays idle; stopping would make Locust start a replacement user
        self.ready = True
        data["registered"] += 1
        self.client.headers["Authorization"] = "Bearer " + r.json()["access_token"]

    @task
    def submit(self):
        if not self.ready or self.filed >= TICKETS:
            return
        place = random.choice(PLACES)
        form = {"description": f"{random.choice(ISSUES)} near {place}, please repair. Test {uuid.uuid4().hex[:6]}",
                "taluka": "Nanded", "locality": place}
        started = time.perf_counter()
        with self.client.post("/api/grievances/submit", data=form, timeout=60, name="submit",
                              headers={"Idempotency-Key": uuid.uuid4().hex}, catch_response=True) as r:
            data["submit_ms"].append((time.perf_counter() - started) * 1000)
            ref = None
            if r.status_code == 200:
                try:
                    ref = r.json().get("reference_no")
                except ValueError:
                    ref = None
            if ref:
                data["acked"].append(ref)
                r.success()
            else:
                data["submit_failed"] += 1
                note_error("submit", r)
                r.failure(f"HTTP {r.status_code}")
        self.filed += 1
        if self.filed >= TICKETS:
            data["finished_users"] += 1


@events.test_start.add_listener
def stop_when_everyone_is_done(environment, **_):
    def watch():
        target = environment.parsed_options.num_users
        while data["finished_users"] < target:
            gevent.sleep(1)
        environment.runner.quit()
    gevent.spawn(watch)


@events.test_stop.add_listener
def save(environment, **_):
    ms = sorted(data["submit_ms"])
    data["p95_ms"] = round(ms[math.ceil(0.95 * len(ms)) - 1]) if ms else None   # nearest-rank p95
    data["max_ms"] = round(ms[-1]) if ms else None
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f)
