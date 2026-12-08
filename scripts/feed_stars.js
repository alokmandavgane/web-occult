// The calendar feeds' star occultations, solved by the page's own script (site/js/moonstars.js) under node.
//   node feed_stars.js <moonstars.js> <meta json> <instrument> <places.json> <month file>...
// places.json: [[slug, lat, lon], ...].   ->   { "<slug>": [[month index, label, vmag, graze, { D: contact, R: contact }], ...] }
// Only what the instrument shows (the page's `visible`), a contact as the page computes it. Stars only: the feeds
// take planets from the hand-picked events.
var fs = require('fs'), window = {};
new Function('window', fs.readFileSync(process.argv[2], 'utf8'))(window);
var M = window.OccultMonth, meta = JSON.parse(process.argv[3]), inst = process.argv[4], lim = meta.instruments[inst][1];
var places = JSON.parse(fs.readFileSync(process.argv[5], 'utf8'));
var months = process.argv.slice(6).map(function (path) {
  var d = JSON.parse(fs.readFileSync(path, 'utf8'));
  // no fainter star can pass `visible` with this instrument: its dark-limb limit is the most it ever allows
  return { model: new M.Model(d), stars: M.starsOf(d).filter(function (s) { return !s.u.c && s.vmag <= lim; }) };
});
M.setup(Object.assign({ t0: '2000-01-01T00:00:00Z' }, meta));
var out = {};
places.forEach(function (p) {
  var rows = [];
  months.forEach(function (mo, i) {
    mo.model.events(mo.stars, p[1], p[2]).forEach(function (ev) {
      var v = M.visible(ev, inst), keep = {}, any = false;
      ['D', 'R'].forEach(function (k) { if (v[k]) { any = true; keep[k] = { m: v[k].m, limb: v[k].limb, moon_alt: v[k].moon_alt, moon_az: v[k].moon_az, sun_alt: v[k].sun_alt }; } });
      if (any) rows.push([i, ev.label, ev.vmag, ev.graze, keep]);
    });
  });
  out[p[0]] = rows;
});
process.stdout.write(JSON.stringify(out));
