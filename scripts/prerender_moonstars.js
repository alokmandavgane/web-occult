// The Moon-and-stars pages' first view, written by the page's own script (site/js/moonstars.js) under node.
//   node prerender_moonstars.js <moonstars.js> <meta json> <month file>...   ->   { "<YYYY-MM>": { nights, cal, count, n, nights_n, occ } }
// The meta is what the page carries in #ms-meta, less the month's own t0; the place and instrument are its defaults.
var fs = require('fs'), src = fs.readFileSync(process.argv[2], 'utf8'), base = JSON.parse(process.argv[3]), out = {};
process.argv.slice(4).forEach(function (path) {
  var d = JSON.parse(fs.readFileSync(path, 'utf8')), window = {};
  new Function('window', src)(window);
  var M = window.OccultMonth, p = base.defaultPlace;
  M.setup(Object.assign({}, base, { t0: d.t0 }));
  var r = M.compose(new M.Model(d), M.starsOf(d), { lat: p[1], lon: p[2], label: p[0] }, base.defaultInstrument, p[3]);
  out[d.t0.slice(0, 7)] = { nights: r.nights, cal: r.cal, count: r.count, n: r.n, nights_n: r.order.length, occ: r.occ };
});
process.stdout.write(JSON.stringify(out));
