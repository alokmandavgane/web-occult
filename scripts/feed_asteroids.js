// The calendar feeds' asteroid shadows, solved by the page's own script (site/js/asteroid.js) under node.
//   node feed_asteroids.js <asteroid.js>      with JSON on stdin:
//   { places: [[slug, lat, lon], ...], events: [{ el, sigma_km, bbox }, ...], pad, alt_min, sun_max }
// ->  { "<slug>": [[event index, s, ground km, bearing, chance], ...] }
// A row is an event worth the place's calendar: the place inside the path or within its 1-sigma margin, with the
// star at least alt_min up and the Sun no higher than sun_max. `s` is the page's solve(); the chance is the page's.
var fs = require('fs'), window = {};
new Function('window', fs.readFileSync(process.argv[2], 'utf8'))(window);
var A = window.OccultAsteroids, job = JSON.parse(fs.readFileSync(0, 'utf8')), out = {};
job.places.forEach(function (p) {
  var lat = p[1], lon = p[2], rows = [];
  job.events.forEach(function (ev, i) {
    var b = ev.bbox, pad = job.pad;        // a place outside the audience's frame skips the solve
    if (!(b[0] - pad <= lon && lon <= b[2] + pad && b[1] - pad <= lat && lat <= b[3] + pad)) return;
    var R = ev.el.R, sig = ev.sigma_km || 0, s = A.solve(ev.el, lat, lon);
    if (Math.abs(s.d) > R + sig || s.star_alt < job.alt_min || s.sun_alt > job.sun_max) return;
    var tc = A.toCentre(ev.el, lat, lon);
    rows.push([i, { d: s.d, tau: s.tau, dur: s.dur, star_alt: s.star_alt, star_az: s.star_az, sun_alt: s.sun_alt }, tc[0], tc[1], A.pct(A.chance(ev, s))]);
  });
  out[p[0]] = rows;
});
process.stdout.write(JSON.stringify(out));
