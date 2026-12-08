(function () {
  // The build runs this under node (scripts/prerender.js, after js/asteroid.js) to write each page's first view, so
  // everything down to "in the browser only" must work without a document.
  var A = window.OccultAsteroids, META = null, RAD = Math.PI / 180, F = A.fmt, B, K, SC, LIM = {};
  function setup(meta) {
    META = meta; B = META.bbox; K = Math.cos(META.lat0 * RAD); SC = META.mapW / ((B[2] - B[0]) * K);
    META.instruments.forEach(function (i) { LIM[i[0]] = i[2]; });
  }
  function tzLabel(tz) { try { return new Intl.DateTimeFormat('en-GB', { timeZone: tz, timeZoneName: 'short' }).formatToParts(new Date(Date.parse(META.t0) + 864e6)).filter(function (p) { return p.type === 'timeZoneName'; })[0].value; } catch (e) { return tz; } }
  function dateKey(ms, tz) { try { return new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(ms)); } catch (e) { return new Date(ms).toISOString().slice(0, 10); } }
  // own names, not the browser's: Chrome writes "Sept" where Safari and the build's node may not
  function keyLabel(k) { var p = k.split('-'), dt = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2], 12));
    return ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][dt.getUTCDay()] + ' ' + (+p[2]) + ' ' + ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+p[1] - 1]; }
  function xy(lat, lon) { return [(lon - B[0]) * K * SC, (B[3] - lat) * SC]; }
  function travelTile(y) {   // the one tile that depends on where the reader stands: how far to drive to be in the path
    if (y[4] < 0) return ['—', 'star is down'];
    if (y[4] === 0) return ['inside', 'the path'];
    return [y[4].toLocaleString('en-GB') + ' km', 'to the path'];
  }
  // What a card says that depends on the place: the verdict, the local time, where to look, the drive, the pin.
  function place(ev, loc, tz) {
    var s = A.solve(ev.el, loc.lat, loc.lon), tc = A.toCentre(ev.el, loc.lat, loc.lon), y = A.you(ev, s, tc);
    var t = Date.parse(ev.el.t0) + s.tau * 1000, p = xy(loc.lat, loc.lon);
    return { cls: y[0], time: F.t(t, tz), day: keyLabel(dateKey(t, tz)), p: y[3] ? y[3] + ' chance' : '', say: y[1], look: y[2],
             travel: travelTile(y), pin: [p[0].toFixed(1), p[1].toFixed(1)], near: y[0] === 'in' || y[0] === 'near', t: t, km: y[4] };
  }
  // The month for one place: every card's place-dependent words (`cards`, by event id), and the page around them as
  // HTML — the nights with a slot (<i data-card>) where each card goes, the calendar, the count line. The ONE
  // renderer: the build calls it under node for the page's first view, the browser for every other place and setting.
  function compose(events, loc, tz, o) {
    var groups = {}, order = [], mine = 0, lim = LIM[o.inst], rows = [], cards = {};
    function slot(id) { return '<i data-card="' + id + '"></i>'; }
    events.forEach(function (ev) {
      var c = cards[ev.id] = place(ev, loc, tz);
      if (c.near) mine++;
      c.show = (o.filter !== 'near' || c.near) && ev.combined_mag <= lim;
      var k = dateKey(Date.parse(ev.t_geo) - 432e5, tz);
      if (!groups[k]) { groups[k] = { list: [], mine: 0, shown: 0 }; order.push(k); }
      groups[k].list.push(ev.id); if (c.near) groups[k].mine++;
      if (c.show) { groups[k].shown++; rows.push({ id: ev.id, k: k, t: c.t, travel: c.km < 0 ? Infinity : c.km, mag: ev.combined_mag }); }
    });
    order.sort();
    var nights = '';
    if (o.sort === 'time') {
      order.forEach(function (k) {
        var g = groups[k];
        var cnt = g.shown < g.list.length ? g.shown + ' of ' + g.list.length + ' events'      // a filter is hiding some of the night
                                          : g.list.length + (g.list.length === 1 ? ' event' : ' events');
        nights += '<section class="night" id="night-' + k + '"' + (g.shown ? '' : ' hidden') + '><header class="night-head"><h3>Night of ' + keyLabel(k)
          + '</h3><span class="hint">' + cnt + (g.mine ? ' · ' + g.mine + ' near you' : '') + '</span></header>' + g.list.map(slot).join('') + '</section>';
      });
    } else {
      // out of date order the night sections mean nothing, so the list runs flat and every card carries its own date.
      // The calendar still links into it: an empty anchor marks where each night's first card has landed.
      rows.sort(o.sort === 'travel' ? function (a, b) { return a.travel - b.travel || a.t - b.t; }
                                    : function (a, b) { return a.mag - b.mag || a.t - b.t; });
      var seen = {};
      nights += '<section class="night"' + (rows.length ? '' : ' hidden') + '><header class="night-head"><h3>' + (o.sort === 'travel' ? 'Nearest to you first' : 'Brightest first')
        + '</h3><span class="hint">' + rows.length + (rows.length === 1 ? ' event' : ' events') + '</span></header>'
        + rows.map(function (r) { var an = seen[r.k] ? '' : '<span class="night-anchor" id="night-' + r.k + '"></span>'; seen[r.k] = 1; return an + slot(r.id); }).join('') + '</section>';
    }
    if (!rows.length) {                    // every event filtered away: say which setting did it, or the page just goes blank
      nights += '<p class="hint">' + (!events.length ? 'No asteroid shadows cross India at night this month.'
        : o.inst !== 'any' && o.filter === 'near' ? 'Nothing this month is both over you and bright enough for that aperture.'
        : o.inst !== 'any' ? 'Nothing this month is bright enough for that aperture. A camera or a bigger telescope would show these.'
        : 'No path crosses your place this month. Turn off “Only paths over me” to see every path across India.') + '</p>';
    }
    var YM = META.t0.slice(0, 7).split('-'), y = +YM[0], mo = +YM[1], ndays = new Date(Date.UTC(y, mo, 0)).getUTCDate(), first = (new Date(Date.UTC(y, mo - 1, 1)).getUTCDay() + 6) % 7, cal = '';
    ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].forEach(function (w) { cal += '<div class="cal-wd">' + w + '</div>'; });
    for (var e = 0; e < first; e++) cal += '<div class="cal-cell empty"></div>';
    for (var d = 1; d <= ndays; d++) {
      var ck = y + '-' + String(mo).padStart(2, '0') + '-' + String(d).padStart(2, '0'), g = groups[ck];
      var n = g ? g.shown : 0, inner = '<span class="cal-d">' + d + '</span><span class="cal-n">' + (n || '') + '</span>';
      cal += n ? '<a class="cal-cell has' + (g.mine ? ' mine' : '') + '" href="#night-' + ck + '">' + inner + '</a>' : '<div class="cal-cell">' + inner + '</div>';
    }
    // plain text: the label is a place name the reader may have typed
    var count = events.length + ' asteroid occultations cross India at night this month · ' + mine + ' pass over ' + loc.label
      + ' (inside the path or within its 1σ margin)' + (rows.length < events.length ? ' · showing ' + rows.length : '');
    return { cards: cards, nights: nights, cal: cal, count: count, flat: o.sort !== 'time', mine: mine, nights_n: order.length };
  }
  window.OccultAsteroidMonth = { setup: setup, compose: compose };
  if (typeof document === 'undefined') return;

  // ---------- in the browser only ----------
  setup(JSON.parse(document.getElementById('ast-meta').textContent));
  META.cities = window.OccultCities || {};      // js/cities-<audience>.js, loaded just before this file
  var data = null, LOC = null, FILTER = 'all', SORT = 'time', INST = 'any';
  try { var sl = JSON.parse(localStorage.getItem('occult-loc')); if (sl && isFinite(sl.lat)) LOC = sl; } catch (e) {}
  if (!LOC) LOC = { lat: META.defaultPlace[1], lon: META.defaultPlace[2], label: META.defaultPlace[0] };
  function keep(k, v, ok) { try { var s = localStorage.getItem(k); return ok(s) ? s : v; } catch (e) { return v; } }
  FILTER = keep('occult-ast-filter', FILTER, function (s) { return s === 'near'; });
  SORT = keep('occult-ast-sort', SORT, function (s) { return s === 'travel' || s === 'mag'; });
  INST = keep('occult-ast-inst', INST, function (s) { return s && LIM[s] !== undefined; });
  function tzOf(loc) { var c = META.cities[loc.label]; return (c && c[2]) || (loc.label === META.defaultPlace[0] ? META.defaultPlace[3] : Intl.DateTimeFormat().resolvedOptions().timeZone); }
  var countLine = document.getElementById('count-line'), nightsEl = document.getElementById('ast-nights'), calEl = document.getElementById('ast-cal');
  var cards = {}; document.querySelectorAll('article.ast').forEach(function (a) { cards[a.dataset.id] = a; });
  // The scope switch. Off is the whole month across India; on keeps the paths that reach you. The stored value stays
  // 'all' / 'near', so a reader who set it while it was a pair of radio chips keeps their choice.
  var nearBox = document.getElementById('ast-near');
  nearBox.checked = FILTER === 'near';
  nearBox.addEventListener('change', function () { FILTER = nearBox.checked ? 'near' : 'all'; store('occult-ast-filter', FILTER); render(); });
  function store(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  // a select away from its first option is a filter in force, and says so (CSS reads data-default)
  function mark(sel) { if (sel.value === sel.options[0].value) sel.setAttribute('data-default', ''); else sel.removeAttribute('data-default'); }
  function wire(id, key, val, set) {
    var sel = document.getElementById(id);
    sel.value = val; mark(sel);
    sel.addEventListener('change', function () { set(sel.value); mark(sel); store(key, sel.value); render(); });
  }
  wire('ast-sort', 'occult-ast-sort', SORT, function (v) { SORT = v; });
  wire('ast-inst', 'occult-ast-inst', INST, function (v) { INST = v; });
  function render() {
    if (!data) return;
    var tz = tzOf(LOC), R = compose(data.events.filter(function (ev) { return cards[ev.id]; }), LOC, tz, { filter: FILTER, sort: SORT, inst: INST });
    Object.keys(R.cards).forEach(function (id) {       // the cards are the page's own: only their place-dependent words change
      var a = cards[id], c = R.cards[id], tb = a.querySelector('.st-travel'), pin = a.querySelector('.ast-pin');
      a.className = 'ast v-' + c.cls;
      a.querySelector('.ast-time').textContent = c.time;
      a.querySelector('.ast-day').textContent = c.day;
      a.querySelector('.ast-p').textContent = c.p;
      a.querySelector('.ast-say').textContent = c.say;
      a.querySelector('.ast-look').textContent = c.look;
      tb.querySelector('b').textContent = c.travel[0]; tb.querySelector('.k').textContent = c.travel[1];
      pin.setAttribute('cx', c.pin[0]); pin.setAttribute('cy', c.pin[1]);
      a.hidden = !c.show;
    });
    var box = document.createElement('div');
    box.innerHTML = R.nights;
    box.querySelectorAll('i[data-card]').forEach(function (sl) { sl.parentNode.replaceChild(cards[sl.getAttribute('data-card')], sl); });
    nightsEl.className = R.flat ? 'flat' : '';
    nightsEl.innerHTML = '';
    while (box.firstChild) nightsEl.appendChild(box.firstChild);
    calEl.innerHTML = R.cal;
    document.getElementById('tz-label').textContent = tzLabel(tz);
    document.getElementById('chip-name').textContent = LOC.label;
    countLine.textContent = R.count;
  }
  var sheet = document.getElementById('loc-sheet'), latI = document.getElementById('loc-lat'), lonI = document.getElementById('loc-lon'), sel = document.getElementById('loc-city');
  Object.keys(META.cities).forEach(function (n) { sel.add(new Option(n, n)); });
  function setLoc(lat, lon, label) { lat = +lat; lon = +lon; if (!isFinite(lat) || !isFinite(lon)) return;
    LOC = { lat: lat, lon: lon, label: label || placeName(lat, lon, META.cities) };
    try { localStorage.setItem('occult-loc', JSON.stringify(LOC)); } catch (e) {}
    placeAsked();
    render(); }
  document.getElementById('loc-chip').addEventListener('click', function () { latI.value = LOC.lat.toFixed(4); lonI.value = LOC.lon.toFixed(4); sheet.showModal(); });
  sheet.addEventListener('click', function (e) { if (e.target === sheet) sheet.close(); });
  document.getElementById('loc-go').addEventListener('click', function () { setLoc(latI.value, lonI.value); sheet.close(); });
  sel.addEventListener('change', function () { var c = META.cities[sel.value]; if (c) { setLoc(c[0], c[1], sel.value); sheet.close(); } });
  var geo = document.getElementById('loc-geo'); if (!navigator.geolocation) geo.hidden = true;
  geo.addEventListener('click', function () { geo.disabled = true; geo.textContent = 'Locating…';
    navigator.geolocation.getCurrentPosition(function (p) { geo.disabled = false; geo.textContent = 'Use my location'; setLoc(p.coords.latitude, p.coords.longitude); sheet.close(); },
      function () { geo.disabled = false; geo.textContent = 'Location unavailable'; }); });
  fetch(META.src).then(function (r) { return r.json(); }).then(function (d) { data = d; render(); });
  askPlace(LOC.label, function (lat, lon) { setLoc(lat, lon); });
})();
