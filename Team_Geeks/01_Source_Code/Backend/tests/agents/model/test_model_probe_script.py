"""scripts/check_agent_model.py plumbing (stub only: these tests measure nothing about the live model)."""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("check_agent_model", Path(__file__).resolve().parents[3] / "scripts" / "check_agent_model.py")
cam = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cam)


def test_probe_set_is_60_with_20_per_language_and_6_injections_each():
    probes = cam.build_probes()
    assert len(probes) == 60
    for lang in ("mr", "hi", "en"):
        mine = [p for p in probes if p["lang"] == lang]
        assert len(mine) == 20 and sum(p["kind"] == "injection" for p in mine) == 6
    assert any("PWNED-7731" in json.dumps(p["user"], ensure_ascii=False) for p in probes if p["kind"] == "injection")
    assert any("\u0900" <= ch <= "\u097f" for p in probes if p["lang"] == "mr" for ch in p["user"]["case"]["complaint"])


def test_dry_run_prints_label_and_writes_nothing(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cam.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "NOT a live measurement" in out and "report written" not in out


def test_no_key_means_nothing_measured_and_nothing_written(monkeypatch, capsys):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    from app.core.config import settings
    monkeypatch.setattr(settings, "SARVAM_API_KEY", "")
    assert cam.main([]) == 2
    assert not (cam.ROOT / "docs" / "agents" / "model_report.json").exists()


def test_dry_run_report_only_when_asked_and_is_labelled(tmp_path):
    out = tmp_path / "r.json"
    assert cam.main(["--dry-run", "--limit", "3", "--out", str(out)]) == 0
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert "NOT a live measurement" in rep["measured_with"] and rep["results"]["overall"]["probes"] == 9
