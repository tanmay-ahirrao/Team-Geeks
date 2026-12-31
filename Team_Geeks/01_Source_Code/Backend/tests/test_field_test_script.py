"""The field-test script's arithmetic. The numbers below are made-up FIXTURES to check the code; they are not
results and are never written to a report file."""
import csv
import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("field_test", Path("scripts/field_test.py"))
ft = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ft)

LAT, LON = 19.15, 77.30
M = 1 / 111_320


def _write(tmp_path, rows):
    p = tmp_path / "r.csv"
    with p.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=ft.COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in ft.COLUMNS})
    return p


def _row(i, err_m, **kw):
    base = {"case_id": f"S{i}", "true_lat": LAT, "true_lon": LON, "measured_lat": LAT + err_m * M, "measured_lon": LON,
            "accuracy_m": 8, "source": "GPS", "flagged_for_review": "false", "capture_seconds": 20,
            "environment": "open", "device": "phone A"}
    base.update(kw)
    return base


def test_error_in_metres_and_share_within_10m(tmp_path):
    rows, skipped = ft.read_rows(_write(tmp_path, [_row(i, e) for i, e in enumerate([0, 5, 9, 10.5, 40])]))
    assert skipped == []
    out = ft.analyse(rows)
    assert out["spots"] == 5 and out["error"]["within_10m"] == 0.6
    assert out["error"]["median_m"] == pytest.approx(9, abs=0.2) and out["error"]["max_m"] == pytest.approx(40, abs=0.5)
    assert out["enough_spots"] is False
    assert out["targets"]["within_10m_at_least_90pct"] is False


def test_percentile_and_pass_on_enough_good_data(tmp_path):
    rows = [_row(i, 3 + (i % 5)) for i in range(60)]
    out = ft.analyse(ft.read_rows(_write(tmp_path, rows))[0])
    assert out["enough_spots"] and out["error"]["within_10m"] == 1.0
    assert out["targets"] == {"within_10m_at_least_90pct": True, "every_uncertain_flagged": None, "capture_p90_under_60s": True}
    assert ft.percentile([1, 2, 3, 4], 0.5) == 2.5 and ft.percentile([], 0.9) is None


def test_uncertain_rule_matches_the_server():
    assert not ft.is_uncertain(30, "GPS") and ft.is_uncertain(31, "GPS") and ft.is_uncertain(None, "GPS")
    assert ft.is_uncertain(None, "MANUAL_PIN") and ft.is_uncertain(8, "MANUAL_PIN")


def test_uncertain_cases_must_all_be_flagged(tmp_path):
    rows = [_row(1, 3), _row(2, 80, accuracy_m=120, flagged_for_review="true"),
            _row(3, 50, accuracy_m=90, flagged_for_review="false"),
            _row(4, 12, source="MANUAL_PIN", accuracy_m="", flagged_for_review="true")]
    out = ft.analyse(ft.read_rows(_write(tmp_path, rows))[0])
    assert out["uncertain"]["by_rule"] == 3 and out["uncertain"]["share_flagged"] == round(2 / 3, 3)
    assert out["uncertain"]["missed"] == ["S3"] and out["targets"]["every_uncertain_flagged"] is False
    assert out["bad_fixes"]["not_flagged"] == ["S3"] and out["bad_fixes"]["over_10m"] == 3


def test_a_good_looking_fix_that_is_far_off_is_reported_as_unflagged(tmp_path):
    out = ft.analyse(ft.read_rows(_write(tmp_path, [_row(1, 60, accuracy_m=5, flagged_for_review="false")]))[0])
    assert out["bad_fixes"]["not_flagged"] == ["S1"]           # confident and wrong: the worst case


def test_rows_without_a_flag_value_are_not_counted_as_flagged_or_missed(tmp_path):
    out = ft.analyse(ft.read_rows(_write(tmp_path, [_row(1, 80, accuracy_m=120, flagged_for_review="")]))[0])
    assert out["uncertain"]["with_flag_recorded"] == 0 and out["uncertain"]["share_flagged"] is None
    assert out["targets"]["every_uncertain_flagged"] is None


def test_capture_time(tmp_path):
    secs = [10, 20, 30, 40, 50, 70, 90]
    out = ft.analyse(ft.read_rows(_write(tmp_path, [_row(i, 2, capture_seconds=s) for i, s in enumerate(secs)]))[0])
    c = out["capture"]
    assert (c["median_s"], c["max_s"], c["share_under_60s"]) == (40, 90, round(5 / 7, 3))
    assert out["targets"]["capture_p90_under_60s"] is False


def test_groups_and_officer_correction(tmp_path):
    rows = [_row(1, 30, environment="lane", device="B", corrected_lat=LAT + 2 * M, corrected_lon=LON),
            _row(2, 4, environment="open", device="A")]
    out = ft.analyse(ft.read_rows(_write(tmp_path, rows))[0])
    assert set(out["by_environment"]) == {"lane", "open"} and set(out["by_device"]) == {"A", "B"}
    assert out["after_officer_correction"]["n"] == 1 and out["after_officer_correction"]["within_10m"] == 1.0


def test_bad_rows_are_skipped_and_listed_not_guessed(tmp_path):
    rows = [_row(1, 3), _row(2, 3, true_lat=""), _row(3, 3, measured_lon="abc"), _row(4, 3, true_lat="95")]
    parsed, skipped = ft.read_rows(_write(tmp_path, rows))
    assert [r["case_id"] for r in parsed] == ["S1"] and [s[1] for s in skipped] == ["S2", "S3", "S4"]


def test_the_template_and_empty_files_produce_no_numbers(tmp_path, capsys):
    assert ft.main(["report", "docs/field_test_template.csv"]) == 2
    only_bad = _write(tmp_path, [_row(1, 3, true_lat="")])
    assert ft.main(["report", str(only_bad)]) == 2
    assert "never makes up readings" in capsys.readouterr().err


def test_report_text_and_json_and_strict(tmp_path, capsys):
    p = _write(tmp_path, [_row(i, 4) for i in range(60)])
    assert ft.main(["report", str(p), "--strict"]) == 0
    text = capsys.readouterr().out
    assert "within 10 m: 100%" in text and "PASS  within_10m_at_least_90pct" in text
    assert ft.main(["report", str(p), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["error"]["within_10m"] == 1.0
    few = _write(tmp_path, [_row(1, 4)])
    assert ft.main(["report", str(few), "--strict"]) == 1


def test_export_leaves_the_truth_blank_and_skips_protected_cases(tmp_path, capsys):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.db.session import SessionLocal
    from app.db.models import Grievance
    with TestClient(app):
        db = SessionLocal()
        db.add(Grievance(reference_no="GRV-FT-OPEN", citizen_id="c", raw_text="x", category_id="C001", taluka="Nanded",
                         locality="L", status="TRIAGED", latitude=LAT, longitude=LON, location_accuracy_m=9.0,
                         location_source="GPS", location_needs_review=False, capture_seconds=14.2,
                         original_latitude=LAT + 5 * M, original_longitude=LON, original_accuracy_m=22.0, original_source="GPS"))
        db.add(Grievance(reference_no="GRV-FT-SECRET", citizen_id="c", raw_text="x", category_id="C001", taluka="Nanded",
                         locality="L", status="TRIAGED", latitude=LAT, longitude=LON, identity_mask=True,
                         location_source="GPS_COARSE"))
        db.commit()
        db.close()
    assert ft.main(["export"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    by = {r["case_id"]: r for r in rows}
    assert "GRV-FT-SECRET" not in by
    r = by["GRV-FT-OPEN"]
    assert (r["true_lat"], r["true_lon"]) == ("", "")
    assert float(r["measured_lat"]) == pytest.approx(LAT + 5 * M) and r["accuracy_m"] == "22.0"   # the citizen's own pin
    assert float(r["corrected_lat"]) == pytest.approx(LAT)
