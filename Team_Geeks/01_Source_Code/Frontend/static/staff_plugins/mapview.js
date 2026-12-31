/* Staff map drawing (Phase 4). Uses the global Leaflet L. Text goes in through textContent only. */
(function () {
  'use strict';

  var RADIUS_M = 100;
  var SAME_SPOT_M = 10;   // markers closer than this share one numbered marker
  var BLUE = '#2563eb';
  var states = new WeakMap();

  function colour(count) { return count >= 10 ? '#d7191c' : count >= 7 ? '#ffd000' : '#1a9641'; }

  function valid(p) { return !!p && Number.isFinite(p.lat) && Number.isFinite(p.lon); }

  // Circles are solid inside their own pane and the pane is see-through,
  // so overlapping circles look like one shape instead of getting darker.
  function pane(map, name, z, opacity) {
    var el = map.getPane(name) || map.createPane(name);
    el.style.zIndex = z;
    el.style.opacity = opacity;
    el.style.pointerEvents = 'none';
    return el;
  }

  function circle(c, paneName, fill) {
    return L.circle([c.lat, c.lon], {
      radius: RADIUS_M, stroke: false, fillColor: fill, fillOpacity: 1,
      pane: paneName, interactive: false
    });
  }

  function state(map) {
    var s = states.get(map);
    if (!s) {
      s = { groups: L.layerGroup(), high: L.layerGroup(), points: L.layerGroup(),
            fan: L.layerGroup(), open: null, off: null };
      states.set(map, s);
    }
    [s.groups, s.high, s.points, s.fan].forEach(function (g) { if (!map.hasLayer(g)) g.addTo(map); });
    return s;
  }

  function clear(map) {
    var s = states.get(map);
    if (!s) return;
    if (s.off) s.off();
    s.off = s.open = null;
    [s.groups, s.high, s.points, s.fan].forEach(function (g) { g.clearLayers(); g.remove(); });
    map.closePopup();
  }

  function drawGroups(map, groups) {
    clear(map);
    var s = state(map);
    pane(map, 'mv-groups', 350, 0.5);
    // Draw red last so it stays on top where separate shapes touch.
    (groups || []).slice().sort(function (a, b) { return a.count - b.count; }).forEach(function (g) {
      (g.circles || []).filter(valid).forEach(function (c) {
        circle(c, 'mv-groups', colour(g.count)).addTo(s.groups);
      });
    });
  }

  function highlight(map, circles) {
    var s = state(map);
    var list = (circles || []).filter(valid);
    s.high.clearLayers();
    pane(map, 'mv-groups', 350, list.length ? 0.2 : 0.5);
    if (!list.length) return;
    pane(map, 'mv-high', 360, 0.65);
    var bounds = L.latLngBounds([]);
    list.forEach(function (c) {
      circle(c, 'mv-high', BLUE).addTo(s.high);
      bounds.extend(L.latLng(c.lat, c.lon).toBounds(RADIUS_M * 2));
    });
    map.fitBounds(bounds, { padding: [30, 30], maxZoom: 17 });
  }

  function icon(label, size) {
    var el = document.createElement('div');
    el.textContent = label;
    el.style.cssText = 'box-sizing:border-box;width:100%;height:100%;border-radius:50%;background:' + BLUE +
      ';color:#fff;border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.5);text-align:center;' +
      'font:bold 12px/' + (size - 4) + 'px system-ui,sans-serif';
    return L.divIcon({ html: el, className: '', iconSize: [size, size] });
  }

  function popup(p, onOpen) {
    var box = document.createElement('div');
    var acc = Number.isFinite(p.accuracy_m) ? 'about ' + Math.round(p.accuracy_m) + ' m' : 'not known';
    [['Reference', p.reference_no], ['Category', p.category], ['Status', p.status], ['Accuracy', acc]]
      .forEach(function (row) {
        var line = document.createElement('div');
        var name = document.createElement('b');
        name.textContent = row[0] + ': ';
        line.appendChild(name);
        line.appendChild(document.createTextNode(String(row[1] == null || row[1] === '' ? 'not known' : row[1])));
        box.appendChild(line);
      });
    if (typeof onOpen === 'function') {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-sm btn-primary mt-2';
      btn.textContent = 'Open case';
      btn.addEventListener('click', function () { onOpen(p.reference_no); });
      box.appendChild(btn);
    }
    return box;
  }

  function marker(at, p, onOpen) {
    var title = String(p.reference_no || 'Complaint');
    return L.marker(at, { icon: icon('', 18), title: title, alt: title, zIndexOffset: 1000 })
      .bindPopup(popup(p, onOpen));
  }

  // Groups points that sit on the same spot. Positions themselves are never changed.
  function spots(map, points) {
    var out = [];
    points.filter(valid).forEach(function (p) {
      var at = L.latLng(p.lat, p.lon);
      var found = out.find(function (s) { return map.distance(s.at, at) <= SAME_SPOT_M; });
      if (found) found.items.push(p);
      else out.push({ at: at, items: [p] });
    });
    return out;
  }

  // Spreads one spot's markers in a ring, each with a line back to its true position.
  function fanOut(map, s, spot, onOpen) {
    var n = spot.items.length;
    var r = Math.max(40, n * 24 / (2 * Math.PI));
    var centre = map.latLngToLayerPoint(spot.at);
    spot.items.forEach(function (p, i) {
      var angle = 2 * Math.PI * i / n - Math.PI / 2;
      var at = map.layerPointToLatLng(centre.add([r * Math.cos(angle), r * Math.sin(angle)]));
      var truth = [p.lat, p.lon];
      L.polyline([truth, at], { color: '#334155', weight: 1.5, interactive: false }).addTo(s.fan);
      L.circleMarker(truth, { radius: 3, stroke: false, fillColor: '#334155', fillOpacity: 1, interactive: false }).addTo(s.fan);
      marker(at, p, onOpen).addTo(s.fan);
    });
  }

  function drawPoints(map, points, onOpen) {
    clear(map);
    var s = state(map);
    function close() { s.fan.clearLayers(); s.open = null; }
    spots(map, points || []).forEach(function (spot) {
      var n = spot.items.length;
      if (n === 1) { marker(spot.at, spot.items[0], onOpen).addTo(s.points); return; }
      var label = n + ' complaints at this spot';
      L.marker(spot.at, { icon: icon(String(n), 28), title: label, alt: label })
        .on('click', function () {
          var wasOpen = s.open === spot;
          close();
          if (!wasOpen) { s.open = spot; fanOut(map, s, spot, onOpen); }
        })
        .addTo(s.points);
    });
    // The ring is measured in screen pixels, so close it when the map zooms.
    map.on('click zoomstart', close);
    s.off = function () { map.off('click zoomstart', close); };
  }

  window.MapView = { drawGroups: drawGroups, highlight: highlight, drawPoints: drawPoints, clear: clear };
})();
