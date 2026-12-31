"""Only one process may run the scheduler."""
import asyncio
import subprocess
import sys
import textwrap
from pathlib import Path

from sqlalchemy import create_engine

from app.services import scheduler
from app.services.leader import SchedulerLock

CHILD = textwrap.dedent("""
    import sys
    from sqlalchemy import create_engine
    from app.services.leader import SchedulerLock
    lock = SchedulerLock(create_engine("sqlite://"), path=sys.argv[1])
    print("leader" if lock.hold() else "follower", flush=True)
    sys.stdin.readline()
""")


def start(path):
    p = subprocess.Popen([sys.executable, "-c", CHILD, path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, cwd=Path(__file__).resolve().parents[1])
    return p, p.stdout.readline().strip()


def test_one_leader_among_processes_and_takeover(tmp_path):
    path = str(tmp_path / "s.lock")
    a, first = start(path)
    b, second = start(path)
    assert (first, second) == ("leader", "follower")
    a.kill()                                   # no clean shutdown
    a.wait()
    c, third = start(path)
    assert third == "leader"
    for p in (b, c):
        p.communicate("\n", timeout=20)


def test_follower_loop_never_runs_a_cycle(tmp_path, monkeypatch):
    path = str(tmp_path / "s.lock")
    holder = SchedulerLock(create_engine("sqlite://"), path=path)
    assert holder.hold()
    ran = []
    monkeypatch.setattr(scheduler, "SchedulerLock", lambda: SchedulerLock(create_engine("sqlite://"), path=path))
    monkeypatch.setattr(scheduler, "run_periodic_cycle", lambda db: ran.append(1))
    monkeypatch.setattr(scheduler.settings, "SCHEDULER_INTERVAL_SECONDS", 5)

    async def run():
        stop = asyncio.Event()
        task = asyncio.create_task(scheduler.scheduler_loop(stop))
        await asyncio.sleep(5.5)
        assert not ran
        holder.release()                       # the leader goes away: this loop takes over
        await asyncio.sleep(5.5)
        stop.set()
        await task

    asyncio.run(run())
    assert ran
