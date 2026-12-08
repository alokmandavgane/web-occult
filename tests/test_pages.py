"""The built site. When the Moon rises or sets during an occultation a city sees only one half of it, and the event
page must say which; and the sitemap must list every asteroid event, since they all live at one URL with a query and a
crawler has no way to guess the ids. Data files only — no DE431 needed."""
import glob
import json
import os
import re
import sys
import zoneinfo

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import build_pages as bp  # noqa: E402


def _row(slug, name):
    d = json.load(open(os.path.join(HERE, "..", "data", f"{slug}.json")))
    return d, next(c for c in d["cities"] if c["name"] == name)


def test_moon_rising_leaves_only_the_reappearance():
    d, c = _row("jupiter-2026-10-06", "Mexico City, MX")      # the Moon rises while Jupiter is behind it
    seen, at = bp.horizon_split(d, c)
    assert seen == "rises" and at["D2"][0] < 0 < at["R1"][0]
    row = bp.city_row(c, d, zoneinfo.ZoneInfo("America/Mexico_City"))
    assert "Moon not yet up" in row and "at reappearance" in row and "below the horizon" not in row
    assert bp.verdict_text(c, d).startswith("reappearance only")


def test_moon_setting_leaves_only_the_disappearance():
    d, c = _row("mars-2026-10-05", "Beijing, CN")             # the Moon sets before Mars comes back
    seen, at = bp.horizon_split(d, c)
    assert seen == "sets" and at["D2"][0] > 0 > at["R1"][0]
    row = bp.city_row(c, d, zoneinfo.ZoneInfo("Asia/Shanghai"))
    assert "Moon has set" in row and "at reappearance" not in row


def test_whole_occultation_is_unchanged():
    d, c = _row("venus-2026-09-14", "Mumbai")
    seen, at = bp.horizon_split(d, c)
    assert seen == "both"
    row = bp.city_row(c, d, zoneinfo.ZoneInfo("Asia/Kolkata"))
    assert "not yet up" not in row and "has set" not in row


def test_element_azimuth_matches_the_generator():
    """The element geometry's Moon azimuth against the generator's Skyfield value at disappearance."""
    d, c = _row("venus-2026-09-14", "Mumbai")
    _, at = bp.horizon_split(d, c)
    assert abs(at["D2"][1] - c["moon_az"]) < 0.3 and abs(at["D2"][0] - c["moon_alt"]) < 0.2


def test_sitemap_lists_every_asteroid_event():
    """One page draws every asteroid occultation, chosen by `?e=<id>`, so the sitemap is the only way a crawler ever
    reaches one. Every event in every month file must be there, nothing stale must be left over, and the page itself
    must canonicalise to the same URL — the id alone, without whatever spot the reader last pinned."""
    site = os.path.join(HERE, "..", "site")
    path = os.path.join(site, "sitemap.xml")
    if not os.path.exists(path):
        import pytest
        pytest.skip("site not built")
    xml = open(path).read()
    listed = set(re.findall(r"<loc>[^<]*/asteroid\?e=([^<]+)</loc>", xml))
    want = {e["id"] for f in sorted(glob.glob(os.path.join(HERE, "..", "data", "asteroids-*.json")))
            for e in json.load(open(f))["events"]}
    assert listed == want, (sorted(want - listed)[:5], sorted(listed - want)[:5])
    assert "&" not in xml.replace("&amp;", ""), "a bare ampersand would make the sitemap invalid XML"
    page = open(os.path.join(site, "asteroid.html")).read()
    assert "canon.href = base + (id ? '?e=' + encodeURIComponent(id)" in page
    # and ONLY that one: a static canonical beside it made Google fold half the events into /asteroid
    assert '<link rel="canonical"' not in page
    headers = open(os.path.join(site, "_headers")).read()
    for d in ("/data/*", "/kml/*"):
        assert "X-Robots-Tag: noindex" in headers.split(d + "\n")[1].split("\n/")[0], d


def test_place_never_rides_in_the_query():
    """A crawler takes every distinct query string for a page of its own, so `?city=` links in the public calendar
    feeds and in shared addresses turned each event page into hundreds of per-place copies ("Alternate page with proper
    canonical tag"). The place goes in the fragment, which a crawler ignores; old `?city=` links are still read."""
    site = os.path.join(HERE, "..", "site")
    feeds = sorted(glob.glob(os.path.join(site, "ics", "*.ics")))
    if not feeds:
        import pytest
        pytest.skip("site not built")
    for f in feeds:
        text = open(f).read().replace("\r\n ", "")       # unfold the folded lines
        assert not re.search(r"occult\.alokm\.com/[^\s]*\?(city|lat|lon)=", text), os.path.basename(f)
        assert not re.search(r"&(lat|lon)=[^\s]*\?", text)
    js = open(os.path.join(site, "js", "occultation.js")).read()
    assert "'#city=' + encodeURIComponent(label)" in js and "'?city='" not in js
    page = open(os.path.join(site, "asteroid.html")).read()
    assert "'#lat=' + LOC.lat.toFixed(4)" in page and "'&lat=' + LOC.lat" not in page


def test_service_worker_is_wired_up():
    """The site is read in fields with no signal, so every page registers a worker that keeps what it fetched. What can
    go wrong quietly: a precached URL that 404s (a stale ?v= hash), a page that never registers the worker, or a worker
    served from cache so a fix can never reach anyone."""
    site = os.path.join(HERE, "..", "site")
    sw = os.path.join(site, "sw.js")
    if not os.path.exists(sw):
        import pytest
        pytest.skip("site not built")
    js = open(sw).read()
    assert "__VER__" not in js and "__CORE__" not in js, "the worker's placeholders were left unfilled"
    core = json.loads(re.search(r"CORE = (\[[^\]]*\])", js).group(1))
    assert "/" in core and "/asteroid" in core
    for u in core:
        if u in ("/", "/asteroid"):
            continue                                   # served without their .html by Cloudflare, not present as paths
        f = os.path.join(site, u.split("?")[0].lstrip("/"))
        assert os.path.exists(f), u
        assert u in open(os.path.join(site, "asteroid.html")).read(), f"{u} is not the URL the page itself asks for"
    for page in ("index.html", "asteroid.html", "calendar.html"):
        assert "navigator.serviceWorker.register('/sw.js')" in open(os.path.join(site, page)).read(), page
    headers = open(os.path.join(site, "_headers")).read()
    assert "/sw.js\n  Cache-Control: no-cache" in headers, "a cached worker cannot be replaced"
    # a deploy must not throw away what a reader kept for the field: the cache keeps one name, whatever the build
    assert "var SITE = 'occult-site'" in js and not re.search(r"'occult-[0-9a-f]{10}'", js)


def _site():
    site = os.path.join(HERE, "..", "site")
    if not os.path.exists(os.path.join(site, "index.html")):
        import pytest
        pytest.skip("site not built")
    return site


def test_shared_files_match_their_hash():
    """The stylesheet, the scripts, the city lists and the map outlines are shared files cached for 30 days, so a page
    that links one must name the content it was built with: every /css, /js and /img URL on every page carries a ?v=
    that is the hash of the file on disk, and every <use> points at an id the file has. /data URLs must at least exist."""
    import hashlib
    site = _site()
    seen = {}
    for page in sorted(glob.glob(os.path.join(site, "*.html"))):
        text = open(page).read()
        for url in set(re.findall(r'(?:href|src)="(/(?:css|js|img|data)/[^"]+)"', text)):
            path, _, rest = url.partition("?")
            f = os.path.join(site, path.lstrip("/"))
            assert os.path.exists(f), f"{os.path.basename(page)}: {url}"
            if path.startswith("/data/"):
                continue
            v, _, frag = rest.partition("#")
            assert v.startswith("v="), f"{os.path.basename(page)} links {path} without a content hash"
            if path not in seen:
                seen[path] = open(f, "rb").read()
            assert hashlib.sha1(seen[path]).hexdigest()[:10] == v[2:], f"{os.path.basename(page)}: stale {url}"
            if frag:
                assert f'id="{frag}"'.encode() in seen[path], f"{os.path.basename(page)}: no #{frag} in {path}"
    assert any(p.startswith("/css/") for p in seen) and any(p.startswith("/img/map-") for p in seen)
    headers = open(os.path.join(site, "_headers")).read()
    for d in ("/css/*", "/js/*", "/img/*"):
        assert f"{d}\n  Cache-Control: public, max-age=2592000" in headers, d


def test_outlines_and_scripts_are_not_inlined():
    """What every page of a kind shares lives in one file: no page carries the base stylesheet, a map outline or a city
    dropdown of its own, and an event page for the whole world has no world inset (it would be its main map again)."""
    site = _site()
    base_css = open(os.path.join(site, "css", "base.css")).read()
    marker = base_css.split("\n")[0].strip()                       # the stylesheet's opening comment
    for page in sorted(glob.glob(os.path.join(site, "*.html"))):
        text = open(page).read()
        name = os.path.basename(page)
        assert marker not in text, f"{name} inlines the base stylesheet"
        assert '<path class="land"' not in text and '<path class="border"' not in text, f"{name} inlines a map outline"
        if 'id="loc-sheet"' in text:
            sheet = text.split('id="loc-sheet"')[1].split("</dialog>")[0]
            assert not re.search(r'<option value="[^"]', sheet), f"{name}: city options in the HTML"
    seed = json.load(open(os.path.join(HERE, "..", "seed.json")))
    for e in seed["events"]:
        aud = json.load(open(os.path.join(HERE, "..", "data", f"{e['slug']}.json")))["audience"]
        text = open(os.path.join(site, f"{e['slug']}.html")).read()
        assert ("occ-inset" in text) == (aud != "world"), (e["slug"], aud)


def test_saturn_config_packs_losslessly():
    """Saturn's hourly positions travel packed (second differences, run-length flags); the page's own unpackConfig(),
    run under node, must give back exactly the samples the engine wrote."""
    import shutil
    import subprocess
    import pytest
    import build_jupiter as bj
    files = sorted(glob.glob(os.path.join(HERE, "..", "data", "saturn-moons-*.json")))
    if not files or not shutil.which("node"):
        pytest.skip("no Saturn data or no node")
    c = json.load(open(files[0]))["config"]
    c = dict(c, xyf={k: v[:3 * 800] for k, v in c["xyf"].items()})     # about a month of hourly samples
    js = bj.UNPACK_JS + "const c = JSON.parse(require('fs').readFileSync(0, 'utf8')); unpackConfig(c); process.stdout.write(JSON.stringify(c.xyf));"
    res = subprocess.run(["node", "-e", js], input=json.dumps(bj.pack_config(c)), capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr[-2000:]
    assert json.loads(res.stdout) == c["xyf"]


def test_moon_diagram_carries_the_nights_either_side():
    """The diagram's full screen runs noon to noon in the reader's zone, so the night before the 1st and the morning after the
    last belong to the month too: Saturn's hourly positions and every month's events must reach PAD_S past both ends (up to
    where the data itself stops), or the moons freeze and the shadows vanish at a month's edge."""
    import build_jupiter as bj
    from datetime import datetime, timezone
    site = _site()
    pad = 26 * 3600                  # noon to noon from UTC−12 to UTC+14
    assert bj.PAD_S >= pad
    for planet in ("jupiter", "saturn"):
        pages = sorted(glob.glob(os.path.join(site, f"{planet}-moons-*.html")))
        assert pages, planet
        for f in pages:
            text = open(f).read()
            dd = json.loads(re.search(r'id="diary-data">(.*?)</script>', text).group(1).replace("<\\/", "</"))
            y, m = map(int, os.path.basename(f)[len(planet) + 7:-5].split("-"))
            m0 = datetime(y, m, 1, tzinfo=timezone.utc).timestamp()
            m1 = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=timezone.utc).timestamp()
            assert 'id="config-card"' in text and 'id="cfg-scrub"' in text and 'data-act="now"' in text, f
            assert dd["keys"] and dd["months"] and all(m0 - bj.PAD_S <= it["t"] < m1 + bj.PAD_S for it in dd["pad"]), f
            ym = f"{y}-{m:02d}"
            if planet == "saturn" and dd["months"][0] < ym < dd["months"][-1]:
                c = dd["config"]
                n = sum(c["xyf"][c["moons"][0]][2][1:])          # the samples, from the run lengths of the in-front flag
                assert c["t0"] <= m0 - pad + 3600, f
                assert c["t0"] + (n - 1) * c["step_min"] * 60 >= m1 + pad - 3600, f


def test_location_pages_load_the_shared_helpers_first():
    """Every page with a location sheet calls site.js from its own script — back closes the sheet, a spot gets a city's name,
    a first visit is asked for a place — so each must load site.js, and before any script of its own after the footer."""
    site = _site()
    pages = [f for f in sorted(glob.glob(os.path.join(site, "*.html"))) if 'id="loc-sheet"' in open(f).read()]
    assert len(pages) > 100, len(pages)
    for f in pages:
        tail = open(f).read().split("</footer>")[-1]
        name = os.path.basename(f)
        assert "/js/site.js?v=" in tail, f"{name} does not load js/site.js"
        at = tail.index("/js/site.js?v=")
        for mine in re.finditer(r'<script src="/js/(?:occultation|moons|moonstars|asteroid-month)\.js|<script>', tail):
            assert at < mine.start(), f"{name} runs its own script before site.js"


def test_moons_first_view_is_written_by_the_pages_own_script():
    """The Jupiter and Saturn pages' first view (New Delhi, what it can see) comes from RENDER_JS under node — there is
    no Python renderer. The rows must be the events with the planet over 10 degrees up and the Sun 6 down, worked out
    here from the page's own data with plain trigonometry, in time order; and the built page must carry them."""
    import math
    import shutil
    if not shutil.which("node"):
        pytest.skip("node not installed")
    import build_jupiter as bj
    name, lat, lon, _ = bj.DEFAULT_PLACE

    def alt(s, ra, dec):
        dd = s / 86400 + 2440587.5 - 2451545
        gmst = (280.46061837 + 360.98564736629 * dd + 0.000387933 * (dd / 36525) ** 2) % 360
        ha = math.radians(gmst + lon - ra)
        return math.degrees(math.asin(math.sin(math.radians(lat)) * math.sin(math.radians(dec))
                                      + math.cos(math.radians(lat)) * math.cos(math.radians(dec)) * math.cos(ha)))

    good = lambda s, it: alt(s, it["ra"], it["dec"]) > 10 and alt(s, it["sra"], it["sdec"]) < -6
    site = os.path.join(HERE, "..", "site")
    rows = 0
    for planet in ("jupiter", "saturn"):
        pages = sorted(glob.glob(os.path.join(site, f"{planet}-moons-*.html")))
        assert pages
        for path in pages[:: max(1, len(pages) // 4)]:
            page = open(path).read()
            meta = json.loads(re.search(r'<script type="application/json" id="jmeta">(.*?)</script>', page, re.S).group(1).replace("<\\/", "</"))
            want = [it["t"] for it in sorted(meta["items"], key=lambda it: it["t"])
                    if (good(it["t"], it) if it["kind"] in ("mutual", "grs")
                        else any(h and h["seen"] and good(h["t"], it) for h in (it["start"], it["end"])))]
            pre = bj.prerender(meta)
            assert [int(t) for t in re.findall(r'<li class="jev [^"]*" data-t="(\d+)"', pre["nights"])] == want, path
            assert pre["n"] == len(want) and pre["nights"] in page and pre["cal"] in page and pre["count"] in page, path
            rows += len(want)
    assert rows > 50


def test_the_pages_solver_under_node_is_the_generators():
    """The build asks the event page's own script (under node) for contacts and altitudes; the generator's
    element_geometry() / solve_from_elements() are its twins. A city the event lists, one it does not, one far off."""
    sys.path.insert(0, os.path.join(HERE, "..", "engine"))
    import pytest
    oe = pytest.importorskip("occultation_event")
    d = json.load(open(os.path.join(HERE, "..", "data", "jupiter-2026-10-06.json")))
    el = d["elements"]
    spots = [("mex", 19.43, -99.13), ("field", 31.2, -104.7), ("far", 28.6, 77.2)]
    mins = [-120.0, -31.5, 0.0, 47.25, 150.0]
    out = bp.event_solver([{"el": el, "rings": d["maps"]["world"]["region"]}],
                          at=[[0, la, lo, mins] for _, la, lo in spots], places=[[k, la, lo, []] for k, la, lo in spots])
    for (_, la, lo), got in zip(spots, out["at"]):
        geom = oe.element_geometry(el, la, lo)
        for m, (alt_m, az_m, alt_s) in zip(mins, got):
            g = geom(m)
            assert abs(alt_m - g["alt_m"]) < 1e-6 and abs(alt_s - g["alt_s"]) < 1e-6
            assert abs((az_m - g["az_m"] + 180) % 360 - 180) < 1e-6
    solved = {k: con for k, _, con in out["solved"]}
    assert "far" not in solved and {"mex", "field"} <= set(solved)
    for k, la, lo in spots[:2]:
        ref = oe.solve_from_elements(el, la, lo)["contacts_min"]
        assert set(solved[k]) == set(ref)
        for c in ref:
            assert abs(solved[k][c] - ref[c]) * 60 < 0.05, (k, c)
