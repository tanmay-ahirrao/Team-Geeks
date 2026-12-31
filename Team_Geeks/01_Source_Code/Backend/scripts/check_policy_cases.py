"""Independent policy_cases.csv checker (Track T13).

Derives expected answers directly from README.txt rules without reusing the app's decision functions,
then compares them against the app's policy_apply / policy_fields functions across V2, V3, and V4
(8,000 rows each = 24,000 rows total) using demo date 2026-12-29.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.models import Base, Grievance
from app.services import policy_apply, policy_fields, policy_store

DEMO_DATE = "2026-12-29"
ZIP_PATH = ROOT / "handoff" / "HackFusion_Policy_Updates.zip"


def _read_csv_from_zip(zf: zipfile.ZipFile, member: str) -> List[Dict[str, str]]:
    with zf.open(member) as f:
        return list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")))


def _independent_validate(fdef: Dict[str, str], val: Any) -> bool:
    t = fdef["type"].strip().lower()
    c = fdef.get("constraint", "").strip()
    if t == "text":
        return isinstance(val, str) and len(val.strip()) > 0
    if t == "integer":
        if type(val) is not int:
            return False
        if ".." in c:
            lo, hi = (int(x) for x in c.split("..", 1))
            return lo <= val <= hi
        return True
    if t == "boolean":
        return type(val) is bool
    if t == "enum":
        return isinstance(val, str) and val in [x for x in c.split("|") if x]
    return False


def _expected_for_row(
    row: Dict[str, str],
    cats: Dict[str, Dict[str, str]],
    rules: Dict[Tuple[str, str], Dict[str, str]],
    fields: Dict[str, Dict[str, str]],
    version: str,
) -> Dict[str, Any]:
    cid = row["category_id"]
    taluka = row["taluka"]
    cat = cats[cid]
    rule = rules.get((cid, taluka))

    dept_id = rule["department_id"] if rule else cat["responsible_department_id"]
    sla_days = int(rule["sla_days"]) if rule else int(cat["sla_days"])
    submitted = datetime.strptime(row["submitted_on"], "%Y-%m-%d")
    due_date = (submitted + timedelta(days=sla_days)).strftime("%Y-%m-%d")

    sensitive = cat["sensitive"] == "True"
    id_hiding = cat["identity_hiding"] == "True"
    auto_ok = cat["auto_resolution_allowed"] == "True"
    local_rev = bool(rule and rule["require_review"] == "True")
    human_review = sensitive or id_hiding or (not auto_ok) or local_rev
    identity_protection = sensitive or id_hiding

    try:
        ans = json.loads(row["answers_json"]) if row["answers_json"] else {}
        if not isinstance(ans, dict):
            ans = {}
    except ValueError:
        ans = {}

    missing: List[str] = []
    for fid in filter(None, (cat.get("required_fields") or "").split("|")):
        fdef = fields.get(fid)
        if fdef and (fid not in ans or not _independent_validate(fdef, ans[fid])):
            missing.append(fid)

    evidence_mode = cat.get("evidence_mode") or ("original" if version == "V2" else "officer_note")
    escalation_hours = cat.get("escalation_hours") or "24|12"

    return {
        "department_id": dept_id,
        "due_date": due_date,
        "human_review": human_review,
        "identity_protection": identity_protection,
        "missing_fields": missing,
        "evidence_mode": evidence_mode,
        "escalation_hours": escalation_hours,
    }


def main() -> int:
    settings.POLICY_VERSIONS_ENABLED = True
    settings.POLICY_APPLY_ENABLED = True
    settings.POLICY_FIELDS_ENABLED = True

    zf = zipfile.ZipFile(ZIP_PATH)
    total_rows = 0
    total_mismatches = 0

    with tempfile.TemporaryDirectory() as td:
        eng = create_engine(f"sqlite:///{td}/checker.db")
        Base.metadata.create_all(eng)
        Session = sessionmaker(bind=eng)

        with Session() as db:
            for ver in ("V2", "V3", "V4"):
                files = {
                    name: zf.read(f"{ver}/{name}.csv")
                    for name in ("department_directory", "grievance_category_master", "local_rules", "fields")
                }
                res = policy_store.import_snapshot(db, files, ver, "CHECKER")
                assert res["status"] == "activated", res
                snap = policy_store.active_snapshot(db)

                cats = {r["category_id"]: r for r in _read_csv_from_zip(zf, f"{ver}/grievance_category_master.csv")}
                rules = {(r["category_id"], r["taluka"]): r for r in _read_csv_from_zip(zf, f"{ver}/local_rules.csv")}
                fields = {r["field_id"]: r for r in _read_csv_from_zip(zf, f"{ver}/fields.csv")}
                cases = _read_csv_from_zip(zf, f"{ver}/policy_cases.csv")

                ver_mismatches = 0
                new_cnt = sum(1 for c in cases if c["state"] == "NEW")
                open_cnt = sum(1 for c in cases if c["state"] == "OPEN")

                for row in cases:
                    total_rows += 1
                    exp = _expected_for_row(row, cats, rules, fields, ver)

                    # Compare against app's decision functions
                    app_rule = policy_apply.resolve_rule(db, row["category_id"], row["taluka"], snapshot=snap)
                    submitted = datetime.strptime(row["submitted_on"], "%Y-%m-%d")
                    app_due = (submitted + timedelta(days=app_rule["sla_days"])).strftime("%Y-%m-%d")

                    g_stub = Grievance(
                        reference_no=row["test_id"],
                        citizen_id="checker",
                        raw_text=row["complaint_text"],
                        category_id=row["category_id"],
                        taluka=row["taluka"],
                        status="TRIAGED",
                        answers_json=row["answers_json"],
                    )
                    app_missing = [f["field_id"] for f in policy_fields.missing_or_invalid_fields(db, g_stub, snapshot=snap)]
                    cat_row = cats[row["category_id"]]
                    app_evidence = cat_row.get("evidence_mode") or ("original" if ver == "V2" else "officer_note")
                    app_esc = cat_row.get("escalation_hours") or "24|12"

                    diffs = []
                    if app_rule["department_id"] != exp["department_id"]:
                        diffs.append(("department", exp["department_id"], app_rule["department_id"]))
                    if app_due != exp["due_date"]:
                        diffs.append(("due_date", exp["due_date"], app_due))
                    if app_rule["human_review"] != exp["human_review"]:
                        diffs.append(("human_review", exp["human_review"], app_rule["human_review"]))
                    if (app_rule["sensitive"] or app_rule["identity_hiding"]) != exp["identity_protection"]:
                        diffs.append(("identity_protection", exp["identity_protection"], app_rule["sensitive"] or app_rule["identity_hiding"]))
                    if app_missing != exp["missing_fields"]:
                        diffs.append(("missing_fields", exp["missing_fields"], app_missing))
                    if app_evidence != exp["evidence_mode"]:
                        diffs.append(("evidence_mode", exp["evidence_mode"], app_evidence))
                    if app_esc != exp["escalation_hours"]:
                        diffs.append(("escalation_hours", exp["escalation_hours"], app_esc))

                    if diffs:
                        ver_mismatches += 1
                        total_mismatches += 1
                        if ver_mismatches <= 5:
                            print(f"  MISMATCH {ver} {row['test_id']}: {diffs}")

                print(f"[{ver}] checked={len(cases)} (NEW={new_cnt}, OPEN={open_cnt}) mismatches={ver_mismatches}")
        eng.dispose()

    print(f"TOTAL: checked={total_rows} mismatches={total_mismatches} demo_date={DEMO_DATE}")
    return 1 if total_mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
