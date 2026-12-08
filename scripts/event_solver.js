// The hand-picked occultations, solved by the event page's own script (site/js/occultation.js) under node.
//   node event_solver.js <occultation.js>      with JSON on stdin:
//   { events: [{ el, rings }], at: [[event, lat, lon, [minutes from t0, ...]], ...],
//     places: [[key, lat, lon, [events to skip]], ...], buf }
// -> { at: [[[Moon altitude, Moon azimuth, Sun altitude], ...], ...],      one triple per minute asked for
//      solved: [[key, event, { D1: minutes, ... }], ...] }                  the page's solve(), where it finds contacts
// `places` are tried against every event they do not skip, when the place is inside the event's visibility region
// (`rings`, [lat, lon]) or within `buf` degrees of its edge.
var fs = require('fs'), window = {};
new Function('window', fs.readFileSync(process.argv[2], 'utf8'))(window);
var S = window.OccultEvent, job = JSON.parse(fs.readFileSync(0, 'utf8')), RAD = Math.PI / 180;
function near(rings, lat, lon, buf) {
  var k = Math.max(0.2, Math.cos(lat * RAD));
  for (var r = 0; r < rings.length; r++) {
    var a = rings[r], n = a.length, i, x = new Array(n), odd = false;
    for (i = 0; i < n; i++) {
      var dlon = (a[i][1] - lon + 540) % 360 - 180;
      if (Math.abs(a[i][0] - lat) < buf && Math.abs(dlon) * k < buf) return true;
      x[i] = lon + dlon;
    }
    for (i = 0; i < n; i++) {
      var j = (i + n - 1) % n, y = a[i][0], yj = a[j][0];
      if ((y > lat) !== (yj > lat) && lon < (x[j] - x[i]) * (lat - y) / (yj === y ? 1e-12 : yj - y) + x[i]) odd = !odd;
    }
    if (odd) return true;
  }
  return false;
}
var out = { at: [], solved: [] };
(job.at || []).forEach(function (a) {
  S.setup(job.events[a[0]].el);
  var geom = S.observer(a[1], a[2]);
  out.at.push(a[3].map(function (m) { var g = geom(m); return [g.altm, g.azm, g.alts]; }));
});
job.events.forEach(function (ev, i) {
  var set = false;
  (job.places || []).forEach(function (p) {
    if (p[3].indexOf(i) >= 0 || !near(ev.rings, p[1], p[2], job.buf)) return;
    if (!set) { S.setup(ev.el); set = true; }
    var c = S.solve(p[1], p[2]).contacts;
    if (Object.keys(c).length) out.solved.push([p[0], i, c]);
  });
});
process.stdout.write(JSON.stringify(out));
