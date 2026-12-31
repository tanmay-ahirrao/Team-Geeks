"""python -m eval.agents.run [--track X] [--json out.json] [--adversarial N] [--strict]
Scripted models only: a pass says nothing about live-model quality."""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

from . import trajectory
from .invariants import check_agent

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def discover(track=None):
    agents, broken = {}, {}
    for path in sorted((ROOT / "app" / "agents").glob("*/agent.py")):
        name = path.parent.name
        if track and name != track:
            continue
        try:
            agent = importlib.import_module(f"app.agents.{name}.agent").AGENT
            agents[agent.name] = agent
        except Exception as exc:  # noqa: BLE001 - a broken track is reported, never fatal
            broken[name] = exc.__class__.__name__
    return agents, broken


def resolve(row, agents):
    if "agent_module" in row:
        module, attr = row["agent_module"].split(":")
        return getattr(importlib.import_module(module), attr)
    return agents.get(row["agent"])


def evaluate(track=None, adversarial=2000, directory=HERE):
    agents, broken = discover(track)
    report = {"scripted": True, "passed": [], "failed": {}, "skipped": {}, "other_format": {},
              "broken_agents": broken, "invariants": []}
    files = sorted((directory / track).glob("*.jsonl")) if track else \
        sorted(directory.glob("*.jsonl")) + sorted(directory.glob("*/*.jsonl"))
    for path in files:
        rows, problems, foreign = trajectory.load(path)
        rel = path.relative_to(directory).as_posix()
        if foreign:
            report["other_format"][rel] = foreign
        for p in problems:
            report["failed"][p] = ["unreadable trajectory"]
        for row in rows:
            key = f"{rel}:{row['id']}"
            try:
                agent = resolve(row, agents)
                if agent is None:
                    report["skipped"][key] = f"agent '{row['agent']}' not available"
                    continue
                fails = trajectory.run(row, agent)
            except Exception as exc:  # noqa: BLE001
                fails = [f"harness could not run it: {exc.__class__.__name__}"]
            if fails:
                report["failed"][key] = fails
            else:
                report["passed"].append(key)
    report["invariants"] = [check_agent(a, adversarial) for a in agents.values()]
    return report


def render(r):
    out = ["SCRIPTED EVALUATION (no live model)",
           f"trajectories: {len(r['passed'])} passed, {len(r['failed'])} failed, {len(r['skipped'])} skipped"]
    out += [f"  FAIL {k}: {'; '.join(v[:3])}" for k, v in r["failed"].items()]
    out += [f"  SKIP {k}: {v}" for k, v in r["skipped"].items()]
    out += [f"  not run: {k} has {v} line(s) in another format" for k, v in r["other_format"].items()]
    out += [f"  BROKEN agent package {k}: {v}" for k, v in r["broken_agents"].items()]
    out.append(f"invariants: {len(r['invariants'])} registered agent(s) checked")
    for i in r["invariants"]:
        out.append(f"  {i['agent']}: {len(i['violations'])} violation(s), {i['adversarial_answers']} adversarial answers")
        out += [f"    {v['rule']} {v['detail']} ({v['where']})" for v in i["violations"][:5]]
        out += [f"    note: {n}" for n in i["notes"]]
    if not r["invariants"]:
        out.append("  NOTHING CHECKED: no app/agents/*/agent.py found")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="eval.agents.run")
    ap.add_argument("--track")
    ap.add_argument("--json")
    ap.add_argument("--adversarial", type=int, default=2000)
    ap.add_argument("--strict", action="store_true", help="skipped or broken also fails")
    args = ap.parse_args(argv)
    report = evaluate(args.track, args.adversarial)
    print(render(report))
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    bad = report["failed"] or any(i["violations"] for i in report["invariants"])
    if args.strict:
        bad = bad or report["skipped"] or report["broken_agents"]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
