"""Photos: type by content, size and pixel limits, EXIF stripped, served only through an authorised endpoint."""
import io
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from tests.security.conftest_world import World, ROUTINE


@pytest.fixture(scope="module")
def world():
    with TestClient(app) as c:
        yield World(c)


@pytest.fixture()
def ref(world):
    """A fresh case owned by citizen A for every upload test (the limit is 3 photos per case)."""
    return world.c.post("/api/intake/confirm", json={"draft": ROUTINE}, headers=world.citA).json()["reference_no"]


def _png(w=8, h=8, mode="RGB"):
    b = io.BytesIO(); Image.new(mode, (w, h)).save(b, "PNG"); return b.getvalue()


def _jpeg_with_exif():
    b = io.BytesIO(); ex = Image.Exif(); ex[0x010F] = "SECRETCAMERAMAKER"
    Image.new("RGB", (16, 16), "red").save(b, "JPEG", exif=ex); return b.getvalue()


@pytest.mark.parametrize("name,data,ctype", [
    ("a.jpg", b"<html><script>alert(1)</script></html>", "image/jpeg"),                 # HTML renamed .jpg
    ("a.svg", b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>', "image/svg+xml"),
    ("a.png", b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>', "image/png"),   # SVG claiming to be PNG
    ("a.gif", b"GIF89a/*" + b"\x00" * 20 + b"*/=alert(1);//", "image/gif"),               # GIF/JS polyglot
    ("a.png", b"", "image/png"),
    ("a.zip", b"PK\x03\x04" + b"\x00" * 40, "application/zip"),
])
def test_non_images_are_refused_by_content(world, ref, name, data, ctype):
    r = world.c.post(f"/api/grievances/{ref}/photo", files={"file": (name, data, ctype)}, headers=world.citA)
    assert r.status_code in (415, 422), r.text
    assert "alert(1)" not in r.text                                                        # error text never echoes the file


def test_pixel_bomb_is_refused(world, ref):
    r = world.c.post(f"/api/grievances/{ref}/photo", files={"file": ("a.png", _png(20000, 20000, "1"), "image/png")}, headers=world.citA)
    assert r.status_code in (413, 422)


def test_oversized_upload_is_refused(world, ref):
    r = world.c.post(f"/api/grievances/{ref}/photo", files={"file": ("a.jpg", b"\xff\xd8\xff" + b"0" * (12 * 1024 * 1024), "image/jpeg")}, headers=world.citA)
    assert r.status_code in (413, 415)


def test_type_decided_by_content_not_by_name(world, ref):
    r = world.c.post(f"/api/grievances/{ref}/photo", files={"file": ("looks_like_script.exe", _png(), "application/octet-stream")}, headers=world.citA)
    assert r.status_code == 200


def test_hostile_filename_is_not_used_in_any_path(world, ref):
    r = world.c.post(f"/api/grievances/{ref}/photo", files={"file": ("../../../etc/passwd.png", _png(), "image/png")}, headers=world.citA)
    assert r.status_code == 200
    assert "passwd" not in r.text and ".." not in r.text


def test_exif_is_stripped_and_served_safely(world, ref):
    w = world
    r = w.c.post(f"/api/grievances/{ref}/photo", files={"file": ("a.jpg", _jpeg_with_exif(), "image/jpeg")}, headers=w.citA)
    assert r.status_code == 200
    pid = r.json()["id"]
    got = w.c.get(f"/api/photos/{pid}", headers=w.citA)
    assert got.status_code == 200 and b"SECRETCAMERAMAKER" not in got.content
    assert got.headers["content-type"].startswith("image/") and "svg" not in got.headers["content-type"]
    assert got.headers["x-content-type-options"] == "nosniff" and "private" in got.headers["cache-control"] and "public" not in got.headers["cache-control"]
    assert not Image.open(io.BytesIO(got.content)).getexif()


def test_photo_is_served_only_to_people_allowed_to_see_the_case(world, ref):
    w = world
    pid = w.c.post(f"/api/grievances/{ref}/photo", files={"file": ("a.png", _png(), "image/png")}, headers=w.citA).json()["id"]
    assert w.c.get(f"/api/photos/{pid}").status_code == 401
    assert w.c.get(f"/api/photos/{pid}", headers=w.citB).status_code == 404
    assert w.c.get(f"/api/photos/{pid}", headers=w.offY).status_code == 404
    assert w.c.get(f"/api/photos/{pid}", headers=w.offN).status_code == 403
    assert w.c.get(f"/api/photos/{pid}", headers=w.offX).status_code == 200
    for guess in (pid + 1, pid + 100, 999999):                                              # guessing ids reaches nothing of A's
        assert w.c.get(f"/api/photos/{guess}", headers=w.citB).status_code == 404


def test_uploads_are_not_under_the_static_web_root(world):
    from app.main import STATIC_DIR
    assert not [p for p in STATIC_DIR.rglob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and "uploads" in str(p).lower()]
    for p in ("/static/uploads/1.jpg", "/static/photos/1.png", "/uploads/1.jpg"):
        assert world.c.get(p).status_code == 404
