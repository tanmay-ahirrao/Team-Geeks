"""Field test of complaint locations: how far off were they, and did the system flag the doubtful ones?

    python scripts/field_test.py template > readings.csv     # the columns to fill in on site
    python scripts/field_test.py export  > readings.csv      # measured side from the database (true_lat/true_lon blank)
    python scripts/field_test.py report readings.csv         # the results

The report uses only the rows you give it. It never invents or fills in readings: an empty or template file
produces no numbers. Targets (from the PRD, proposals until field tests show what is achievable):
90% of confirmed pins within 10 m of the true spot, every uncertain location flagged, under 60 s to capture and
confirm, tested at 50 or more known spots.
"""
import argparse
import csv
import json
import math
import statistics
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import geo, location  # noqa: E402

COLUMNS = ["case_id", "true_lat", "true_lon", "measured_lat", "measured_lon", "accuracy_m", "source",
           "flagged_for_review", "capture_seconds", "environment", "device", "corrected_lat", "corrected_lon"]
WITHIN_M, SHARE_TARGET, CAPTURE_LIMIT_S, MIN_SPOTS = 10.0, 0.90, 60.0, 50


def _num(text):
    try:
        v = float(str(text).strip())
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _flag(text):
    t = str(text or "").strip().lower()
    return True if t in ("1", "true", "yes", "y") else False if t in ("0", "false", "no", "n") else None


def percentile(values, p):
    v = sorted(values)
    if not v:
        return None
    k = (len(v) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def is_uncertain(accuracy_m, source) -> bool:
    """The same rule the server uses to flag a location (poor or unknown accuracy, or a pin placed by hand)."""
    g = SimpleNamespace(latitude=0.0, longitude=0.0, location_source=source or "GPS", location_accuracy_m=accuracy_m,
                        location_flag=None, location_reviewed_by=None)
    return location.needs_review(g)


def read_rows(path):
    """(rows, skipped): a row needs a true position and a measured position; anything else is listed, not guessed."""
    rows, skipped = [], []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for i, r in enumerate(csv.DictReader(fh), start=2):
            vals = {k: _num(r.get(k)) for k in ("true_lat", "true_lon", "measured_lat", "measured_lon")}
            if any(v is None for v in vals.values()) or not geo.valid_coords(vals["true_lat"], vals["true_lon"]) \
                    or not geo.valid_coords(vals["measured_lat"], vals["measured_lon"]):
                skipped.append((i, r.get("case_id") or "", "true or measured position missing or invalid"))
                continue
            acc = _num(r.get("accuracy_m"))
            row = {"case_id": (r.get("case_id") or f"row{i}").strip(), "accuracy_m": acc,
                   "source": (r.get("source") or "GPS").strip().upper(), "flagged": _flag(r.get("flagged_for_review")),
                   "seconds": _num(r.get("capture_seconds")), "environment": (r.get("environment") or "").strip().lower() or "unlabelled",
                   "device": (r.get("device") or "").strip() or "unlabelled",
                   "error_m": geo.haversine_m(vals["true_lat"], vals["true_lon"], vals["measured_lat"], vals["measured_lon"]),
                   "corrected_error_m": None}
            cl, co = _num(r.get("corrected_lat")), _num(r.get("corrected_lon"))
            if cl is not None and co is not None and geo.valid_coords(cl, co):
                row["corrected_error_m"] = geo.haversine_m(vals["true_lat"], vals["true_lon"], cl, co)
            rows.append(row)
    return rows, skipped


def _stats(errors):
    return {"n": len(errors), "mean_m": round(statistics.fmean(errors), 1), "median_m": round(statistics.median(errors), 1),
            "p90_m": round(percentile(errors, 0.9), 1), "max_m": round(max(errors), 1),
            "within_10m": round(sum(e <= WITHIN_M for e in errors) / len(errors), 3)}


def analyse(rows):
    out = {"spots": len(rows), "enough_spots": len(rows) >= MIN_SPOTS}
    errors = [r["error_m"] for r in rows]
    out["error"] = _stats(errors)
    uncertain = [r for r in rows if is_uncertain(r["accuracy_m"], r["source"])]
    rated = [r for r in uncertain if r["flagged"] is not None]
    out["uncertain"] = {"by_rule": len(uncertain), "with_flag_recorded": len(rated),
                        "flagged": sum(bool(r["flagged"]) for r in rated),
                        "share_flagged": round(sum(bool(r["flagged"]) for r in rated) / len(rated), 3) if rated else None,
                        "missed": [r["case_id"] for r in rated if not r["flagged"]]}
    bad = [r for r in rows if r["error_m"] > WITHIN_M and r["flagged"] is not None]
    out["bad_fixes"] = {"over_10m": sum(r["error_m"] > WITHIN_M for r in rows), "with_flag_recorded": len(bad),
                        "not_flagged": [r["case_id"] for r in bad if not r["flagged"]]}
    secs = [r["seconds"] for r in rows if r["seconds"] is not None]
    out["capture"] = ({"n": len(secs), "median_s": round(statistics.median(secs), 1), "p90_s": round(percentile(secs, 0.9), 1),
                       "max_s": round(max(secs), 1), "share_under_60s": round(sum(s < CAPTURE_LIMIT_S for s in secs) / len(secs), 3)}
                      if secs else None)
    fixed = [r["corrected_error_m"] for r in rows if r["corrected_error_m"] is not None]
    out["after_officer_correction"] = _stats(fixed) if fixed else None
    for key in ("environment", "device"):
        groups = {}
        for r in rows:
            groups.setdefault(r[key], []).append(r["error_m"])
        out["by_" + key] = {k: _stats(v) for k, v in sorted(groups.items())}
    t = out["error"]["within_10m"] >= SHARE_TARGET
    u = out["uncertain"]["share_flagged"]
    c = out["capture"]
    out["targets"] = {
        "within_10m_at_least_90pct": t,
        "every_uncertain_flagged": None if u is None else u == 1.0,
        "capture_p90_under_60s": None if c is None else c["p90_s"] < CAPTURE_LIMIT_S,
    }
    return out


def render(r, skipped):
    e, u, b, c = r["error"], r["uncertain"], r["bad_fixes"], r["capture"]
    pct = lambda x: "n/a" if x is None else f"{x * 100:.0f}%"
    L = [f"Field test: {r['spots']} spots" + ("" if r["enough_spots"] else f"  (fewer than {MIN_SPOTS}: too few to judge the targets)"),
         "", "Error in metres (measured pin against the surveyed true spot)",
         f"  mean {e['mean_m']}   median {e['median_m']}   90th percentile {e['p90_m']}   worst {e['max_m']}",
         f"  within 10 m: {pct(e['within_10m'])}   (target 90%)"]
    if r["after_officer_correction"]:
        f = r["after_officer_correction"]
        L += [f"  after officer correction ({f['n']} cases): median {f['median_m']} m, within 10 m {pct(f['within_10m'])}"]
    L += ["", "Uncertain locations (accuracy worse than 30 m or unknown, or a pin placed by hand)",
          f"  {u['by_rule']} by the rule; {u['with_flag_recorded']} have a recorded flag; flagged: {pct(u['share_flagged'])}   (target 100%)"]
    if u["missed"]:
        L.append("  not flagged: " + ", ".join(u["missed"]))
    L += [f"  fixes over 10 m off: {b['over_10m']}; of those with a recorded flag, not flagged: {len(b['not_flagged'])}"]
    if b["not_flagged"]:
        L.append("  " + ", ".join(b["not_flagged"]))
    L += ["", "Time to capture and confirm"]
    L += [f"  median {c['median_s']} s   90th percentile {c['p90_s']} s   worst {c['max_s']} s   under 60 s: {pct(c['share_under_60s'])}"
          if c else "  no capture times recorded"]
    for key in ("environment", "device"):
        L += ["", f"By {key}"] + [f"  {k}: {s['n']} spots, median {s['median_m']} m, within 10 m {pct(s['within_10m'])}"
                                   for k, s in r["by_" + key].items()]
    L += ["", "Targets"] + [f"  {'PASS' if v else 'FAIL' if v is False else 'NO DATA'}  {k}" for k, v in r["targets"].items()]
    if skipped:
        L += ["", f"Skipped {len(skipped)} rows without a usable true and measured position:"] + \
             [f"  line {i} {cid}: {why}" for i, cid, why in skipped[:20]]
    return "\n".join(L)


def cmd_report(args):
    rows, skipped = read_rows(args.file)
    if not rows:
        print("No usable readings in this file. Fill in the surveyed true position and the measured position for each\n"
              "spot (see `template`). This tool never makes up readings.", file=sys.stderr)
        return 2
    result = analyse(rows)
    print(json.dumps({**result, "skipped_rows": len(skipped)}, indent=2) if args.json else render(result, skipped))
    failed = any(v is False for v in result["targets"].values()) or not result["enough_spots"]
    return 1 if args.strict and failed else 0


def cmd_template(_):
    csv.writer(sys.stdout, lineterminator="\n").writerow(COLUMNS)
    return 0


def cmd_export(args):
    from app.db.models import Grievance
    from app.db.session import SessionLocal
    db = SessionLocal()
    try:
        q = db.query(Grievance).filter(Grievance.latitude.isnot(None), Grievance.identity_mask.isnot(True))
        if args.since:
            q = q.filter(Grievance.created_at >= args.since)
        w = csv.writer(sys.stdout, lineterminator="\n")
        w.writerow(COLUMNS)
        for g in q.order_by(Grievance.id.desc()).limit(args.limit):
            moved = g.original_latitude is not None        # an officer moved it: the citizen's own pin is the measured one
            lat, lon, acc, src = ((g.original_latitude, g.original_longitude, g.original_accuracy_m, g.original_source)
                                  if moved else (g.latitude, g.longitude, g.location_accuracy_m, g.location_source))
            w.writerow([g.reference_no, "", "", lat, lon, "" if acc is None else acc, src or "",
                        str(bool(g.location_needs_review)).lower(), "" if g.capture_seconds is None else g.capture_seconds,
                        "", "", g.latitude if moved else "", g.longitude if moved else ""])
    finally:
        db.close()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("template").set_defaults(fn=cmd_template)
    ex = sub.add_parser("export")
    ex.add_argument("--since", help="only cases created on or after this date (YYYY-MM-DD)")
    ex.add_argument("--limit", type=int, default=500)
    ex.set_defaults(fn=cmd_export)
    rp = sub.add_parser("report")
    rp.add_argument("file")
    rp.add_argument("--json", action="store_true")
    rp.add_argument("--strict", action="store_true", help="exit 1 if a target fails or there are fewer than 50 spots")
    rp.set_defaults(fn=cmd_report)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
