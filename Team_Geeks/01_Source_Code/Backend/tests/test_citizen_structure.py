"""v27.1 Track 1: the citizen page is index.html + css/ + js/. Guards that the pieces stay consistent with each other,
with the service worker (offline cache) and with the three languages."""
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.page_source import APP, refs

HTML = (APP / "index.html").read_text(encoding="utf-8")
SW = (APP / "sw.js").read_text(encoding="utf-8")
CSS, JS = refs(HTML)


def test_index_is_only_the_shell():
    assert "<style" not in HTML and not re.search(r"<script>", HTML)        # no inline code
    assert len(HTML) < 25_000


def test_every_referenced_file_exists_and_nothing_is_left_out():
    assert all((APP / "css" / f).is_file() for f in CSS) and all((APP / "js" / f).is_file() for f in JS)
    assert sorted(CSS) == sorted(p.name for p in (APP / "css").glob("*.css"))
    assert sorted(JS) == sorted(p.name for p in (APP / "js").glob("*.js"))


def test_load_order_that_the_code_depends_on():
    assert CSS[0] == "tokens.css" and CSS[-1] == "accessibility.css"       # tokens first, overrides last
    assert JS[:2] == ["theme.js", "i18n.js"] and JS[-1] == "main.js"      # theme (in <head>) and strings first, start-up last
    assert JS.index("core.js") < JS.index("chat.js") < JS.index("location.js")
    assert JS.index("account.js") < JS.index("settings.js") < JS.index("main.js")      # v27.4


def test_all_files_carry_the_same_version_as_the_service_worker():
    versions = set(re.findall(r'\?v=([0-9.]+)"', HTML))
    assert len(versions) == 1
    assert re.search(r"const V = '%s'" % re.escape(versions.pop()), SW)


def test_service_worker_caches_exactly_the_files_the_page_loads():
    def arr(name):
        return re.findall(r"'([^']+)'", re.search(r"const %s = \[(.*?)\];" % name, SW, re.S).group(1))
    assert [f + ".css" for f in arr("CSS")] == CSS
    assert [f + ".js" for f in arr("JS")] == JS
    assert "shell-v12" in SW                                                 # bump the cache name when the file list changes


def test_files_are_served():
    with TestClient(app) as c:
        for f in CSS:
            r = c.get(f"/static/app/css/{f}")
            assert r.status_code == 200 and "text/css" in r.headers["content-type"]
        for f in JS:
            r = c.get(f"/static/app/js/{f}")
            assert r.status_code == 200 and "javascript" in r.headers["content-type"]
        assert c.get("/").status_code == 200 and "no-cache" in c.get("/").headers["cache-control"]


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_every_script_parses_and_strings_are_complete_in_all_languages(tmp_path):
    for f in JS:
        assert subprocess.run(["node", "--check", str(APP / "js" / f)], capture_output=True).returncode == 0, f
    probe = tmp_path / "parity.js"
    probe.write_text(
        "const vm=require('vm'),fs=require('fs');"
        "const d=vm.runInNewContext(fs.readFileSync(process.argv[2],'utf8')+';({T,CT,SJ,QF,AT,QZT,XT,XN,LT,WT})',{});"   # runs with no DOM
        "const bad=[];for(const [n,o] of Object.entries(d)){const all=new Set(['mr','hi','en'].flatMap(l=>Object.keys(o[l])));"
        "for(const l of ['mr','hi','en'])for(const k of all)if(!(k in o[l]))bad.push(n+'.'+l+'.'+k)}"
        "console.log(JSON.stringify(bad))", encoding="utf-8")
    out = subprocess.run(["node", str(probe), str(APP / "js" / "i18n.js")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]", out.stdout          # a string missing in one language
