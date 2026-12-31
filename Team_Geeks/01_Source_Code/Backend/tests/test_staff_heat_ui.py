"""Staff map screens: the officer and admin maps use the new map API and MapView, not the old heat layer."""
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
APP = (STATIC / "staff_app.js").read_text(encoding="utf-8")
HTML = (STATIC / "staff.html").read_text(encoding="utf-8")
SCREENS = APP.split("let GEOMAP = null")[1].split("function drawEquity(")[0]


def test_mapview_loads_between_leaflet_and_the_app_and_heat_is_gone():
    order = [HTML.index(s) for s in ("leaflet/leaflet.js", "staff_plugins/mapview.js", "staff_app.js")]
    assert order == sorted(order)
    assert "leaflet-heat" not in HTML and "heatLayer" not in APP and "/analytics/heat" not in APP


def test_both_roles_have_the_map():
    officer, admin = APP.split("JUNIOR: [")[1].split("ADMIN: [")
    assert "'Heat map', staffHeat" in officer and "'Map & Equity', adminGeo" in admin


def test_api_and_mapview_wiring():
    assert "/analytics/map/clusters?days=" in SCREENS and "/analytics/map/points?" in SCREENS
    for call in ("drawGroups", "drawPoints", "highlight", "clear"):
        assert f"MapView.{call}(" in SCREENS


def test_controls_legend_and_department_limit():
    for part in ('id="mapDept"', 'id="mapEach"', 'id="mapHot"', 'id="mapNoLoc"', "10 or more complaints"):
        assert part in SCREENS
    assert "ME.role === 'ADMIN' ? $('mapDept').value : (ME.department_id || '')" in SCREENS
    assert all(f'value="{d}"' in SCREENS for d in (30, 90, 365))
