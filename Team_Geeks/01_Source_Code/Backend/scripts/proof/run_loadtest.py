"""Run the Locust test at several user counts, then compare accepted tickets with database rows.

  python scripts/proof/run_loadtest.py                       (Docker Compose, http://localhost:8080)
  python scripts/proof/run_loadtest.py --target k8s          (Kubernetes,     http://localhost:8080)
Run it from the project folder. Results go to scripts/proof/results/.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit(f"Command failed: {' '.join(cmd[:6])} ...\n{p.stderr.strip()}")
    return p.stdout.strip()


def k8s_db(namespace):
    for target in ("deployment/db", "statefulset/db"):
        if subprocess.run(["kubectl", "get", target, "-n", namespace], capture_output=True).returncode == 0:
            return target
    sys.exit("Could not find the database in Kubernetes. Pass it with --k8s-db, e.g. --k8s-db statefulset/postgres")


def make_sql(a):
    if a.target == "compose":
        base = ["docker", "compose", "exec", "-T", "db", "psql", "-U", "grievance", "-d", "grievance"]
    elif a.target == "k8s":
        db = a.k8s_db or k8s_db(a.namespace)
        base = ["kubectl", "exec", "-n", a.namespace, db, "--", "psql", "-U", "grievance", "-d", "grievance"]
    else:
        base = ["psql", a.psql_url]
    return lambda q: [line for line in run(base + ["-At", "-c", q]).splitlines() if line]


def check_no_ai_key(a):
    test = 'if [ -z "$SARVAM_API_KEY" ]; then echo empty; else echo set; fi'
    if a.target == "compose":
        state = run(["docker", "compose", "exec", "-T", "api", "sh", "-c", test])
    elif a.target == "k8s":
        state = run(["kubectl", "exec", "-n", a.namespace, "deployment/api", "--", "sh", "-c", test])
    else:
        state = "set" if os.getenv("SARVAM_API_KEY") else "empty"
        print("Note: --target psql cannot look inside the server. Make sure it has no SARVAM_API_KEY.")
    if state != "empty":
        sys.exit("STOP: SARVAM_API_KEY is set on the api. Empty it in .env and restart, or you will pay for AI calls.")


def one_level(a, sql, users):
    run_id = f"{users}u{uuid.uuid4().hex[:6]}"
    out = RESULTS / f"raw_{run_id}.json"
    env = dict(os.environ, LT_RUN_ID=run_id, LT_TICKETS=str(a.tickets), LT_OUT=str(out))
    print(f"\n=== {users} users, {a.tickets} complaints each (run {run_id}) ===", flush=True)
    log = RESULTS / f"locust_{run_id}.log"
    with open(log, "w", encoding="utf-8") as f:
        subprocess.run([sys.executable, "-m", "locust", "-f", str(HERE / "locustfile.py"), "--headless",
                        "-u", str(users), "-r", str(a.spawn_rate), "--host", a.url, "--run-time", a.run_time],
                       env=env, stdout=f, stderr=subprocess.STDOUT)
    if not out.exists():
        sys.exit(f"Locust produced no result. Read {log}")
    d = json.loads(out.read_text(encoding="utf-8"))

    mine = f"FROM grievances g JOIN users u ON g.citizen_id = 'citizen_' || u.id WHERE starts_with(u.username, 'lt_{run_id}_')"
    jobs_q = ("SELECT j.status || '=' || count(*) FROM jobs j WHERE j.complaint_id IN "
              f"(SELECT g.reference_no {mine}) GROUP BY j.status")
    started = time.time()
    while True:
        jobs = dict((k, int(v)) for k, v in (line.split("=") for line in sql(jobs_q)))
        waiting = jobs.get("pending", 0) + jobs.get("processing", 0)
        if not waiting or time.time() - started > a.drain_timeout:
            break
        print(f"  worker still has {waiting} to do ...", flush=True)
        time.sleep(5)
    drain = round(time.time() - started)

    # read rows after the drain, so requests that were still running when Locust stopped have finished
    rows = sql(f"SELECT g.reference_no {mine}")
    acked = d["acked"]
    sent = len(d["submit_ms"])
    return {
        "users": users,
        "registered": d["registered"],
        "register_failed": d["register_failed"],
        "unfinished_users": users - d["finished_users"],
        "submits": sent,
        "submit_failed": d["submit_failed"],
        "failure_rate_pct": round(100 * d["submit_failed"] / sent, 2) if sent else None,
        "p95_submit_ms": d["p95_ms"],
        "max_submit_ms": d["max_ms"],
        "tickets_accepted": len(acked),
        "db_rows": len(rows),
        "accepted_but_missing": len(set(acked) - set(rows)),
        "rows_without_reply": len(set(rows) - set(acked)),
        "match": bool(acked) and len(acked) == len(rows) and set(acked) == set(rows),
        "jobs_done": jobs.get("done", 0),
        "jobs_review": jobs.get("review", 0),
        "jobs_still_waiting": waiting,
        "extra_drain_seconds": drain,
        "errors": d["errors"],
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--target", choices=["compose", "k8s", "psql"], default="compose")
    p.add_argument("--url")
    p.add_argument("--users", type=int, nargs="+", default=[50, 200, 500])
    p.add_argument("--tickets", type=int, default=3, help="complaints per user (keep under 20)")
    p.add_argument("--spawn-rate", type=float, default=10, help="new users per second")
    p.add_argument("--run-time", default="15m", help="hard stop for each level")
    p.add_argument("--drain-timeout", type=int, default=900, help="seconds to wait for the worker")
    p.add_argument("--namespace", default="sarathi")
    p.add_argument("--k8s-db", help="e.g. deployment/db or statefulset/db")
    p.add_argument("--psql-url", default="postgresql://grievance@localhost:5432/grievance")
    a = p.parse_args()
    a.url = a.url or "http://localhost:8080"

    try:
        urllib.request.urlopen(a.url + "/api/health", timeout=10)
    except Exception as e:
        sys.exit(f"The app does not answer at {a.url}: {e}")
    check_no_ai_key(a)
    sql = make_sql(a)
    RESULTS.mkdir(exist_ok=True)

    rows = []
    for users in a.users:
        rows.append(one_level(a, sql, users))
        (RESULTS / "report.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(json.dumps(rows[-1], indent=2), flush=True)
        if users != a.users[-1]:
            time.sleep(60)   # let the per-minute rate limit counters expire

    lines = ["| Users | Submits | Failure rate % | p95 submit ms | Accepted | DB rows | Match | Jobs done / review / waiting |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['users']} | {r['submits']} | {r['failure_rate_pct']} | {r['p95_submit_ms']} | "
                     f"{r['tickets_accepted']} | {r['db_rows']} | {'yes' if r['match'] else 'NO'} | "
                     f"{r['jobs_done']} / {r['jobs_review']} / {r['jobs_still_waiting']} |")
    (RESULTS / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines))
    bad = [r for r in rows if not r["match"] or r["submit_failed"] or r["register_failed"] or r["unfinished_users"]]
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
