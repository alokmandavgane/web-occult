"""Pins the Moon-and-stars pipeline (engine/star_occultations.py).

  * Aldebaran, 2017-01-09, run through the WHOLE monthly pipeline — merged catalogue, day polynomials,
    the vectorised solver the page's JS mirrors — against in-the-sky.org's published disappearance
    times for Jaipur / New Delhi / Silchar (±5 s; they publish whole seconds, mean limb).
  * October 2026: the solver against direct Skyfield topocentric searches at random places (±0.5 s), and the
    renderer's libration / lunar-pole position angle against JPL Horizons (0.02° / 0.3°).
  * Every star once: catalogue ids and labels are unique, and no month file lists two stars under one label
    within an hour (a repeated Gaia source, or two components of a double sharing a name, showed one
    occultation twice on the page).

The pipeline tests need DE431 (OCCULT_DE431, default ../kaalshodh/api/de431t.bsp) and skip without it;
the uniqueness tests read the committed catalogue and month files only.
"""

import csv
import glob
import importlib.util
import json
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..")
DE431 = os.environ.get("OCCULT_DE431") or os.path.join(REPO, "..", "kaalshodh", "api", "de431t.bsp")

needs_de431 = pytest.mark.skipif(not os.path.exists(DE431), reason="DE431 not found (set OCCULT_DE431)")


def test_catalogue_ids_and_labels_are_unique():
    rows = list(csv.DictReader(open(os.path.join(REPO, "catalog", "moonband.csv"))))
    for key in ("id", "label"):
        seen, repeats = set(), set()
        for r in rows:
            (repeats if r[key] in seen else seen).add(r[key])
        assert not repeats, (key, sorted(repeats)[:10])


def test_month_files_list_each_star_once():
    paths = sorted(glob.glob(os.path.join(REPO, "data", "moon-stars-*.json")))
    assert paths
    for path in paths:
        st = json.load(open(path))["stars"]
        times = {}
        for label, t in zip(st["label"], st["t"]):
            times.setdefault(label, []).append(t / 10.0)          # minutes from the month's start
        close = {label: ts for label, ts in times.items()
                 if any(b - a < 60 for a, b in zip(sorted(ts), sorted(ts)[1:]))}
        assert not close, (os.path.basename(path), close)


@pytest.fixture(scope="module")
def env():
    spec = importlib.util.spec_from_file_location("star_occultations", os.path.join(REPO, "engine", "star_occultations.py"))
    so = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(so)
    from skyfield.api import load, load_file
    return so, load.timescale(), load_file(so.DE431), so.load_catalog()


@needs_de431
def test_aldebaran_2017_through_the_monthly_pipeline(env):
    so, ts, eph, rows = env
    assert so.validate_aldebaran(rows, ts, eph) <= 5.0


@pytest.fixture(scope="module")
def october(env):
    so, ts, eph, rows = env
    return so.build_month("2026-10", rows, ts, eph, log=lambda s: None)


@needs_de431
def test_monthly_solver_matches_skyfield(env, october):
    so, ts, eph, rows = env
    d, ids = october
    assert so.validate("2026-10", d, ids, rows, ts, eph, samples=12, seed=7) <= 0.5


# JPL Horizons, Moon from the geocentre, quantities 14 + 17 (fetched 2026-09-14): 12:00 UT on the given day ->
# (ObsSub-LON east-positive, ObsSub-LAT, north-pole position angle). Horizons measures the pole PA from the
# true-of-date north; the month file uses ICRS north, so ~0.2 deg of precession separates them.
HORIZONS_2026_10 = {1: (359.378110, -6.534864, 351.3116), 8: (4.770658, 2.322054, 21.5709),
                    15: (1.512039, 6.283599, 6.0815), 22: (353.987699, -1.659906, 339.0907),
                    29: (0.834256, -5.972094, 355.5112)}


@needs_de431
def test_libration_matches_horizons(october):
    d, _ = october
    for day, (lon, lat, pa) in HORIZONS_2026_10.items():
        mlat, mlon, mpa = d["lib"][day]          # segment k is centred on day k at 12:00 UT
        dlon = (mlon - lon + 540) % 360 - 180
        dpa = (mpa - pa + 540) % 360 - 180
        assert abs(dlon) < 0.02 and abs(mlat - lat) < 0.02, (day, mlon, mlat, lon, lat)
        assert abs(dpa) < 0.3, (day, mpa, pa)


# ---- planets: each close pass carries its own polynomial in the month file -------------------------------

def _hand_picked_planets():
    """(event file, month file) for every hand-picked planet occultation whose month has been built."""
    out = []
    for path in sorted(glob.glob(os.path.join(REPO, "data", "*-20??-??-??.json"))):
        ev = json.load(open(path))
        if ev.get("target", {}).get("kind") != "graha":
            continue
        month = os.path.join(REPO, "data", f"moon-stars-{ev['geocentric']['t_min'][:7]}.json")
        if os.path.exists(month):
            out.append((ev, json.load(open(month))))
    return out


def _minutes(iso, d):
    import datetime as dt
    f = lambda s: dt.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
    return (f(iso) - f(d["t0"])).total_seconds() / 60


def test_month_files_hold_every_hand_picked_planet_event():
    """The month solver, with no hand-picking, finds each seed planet event and gives the event page's own
    mean-limb contacts (computed by direct Skyfield searches, stored to the whole second) for its cities."""
    import sys
    sys.path.insert(0, os.path.join(REPO, "engine"))
    from star_occultations import MonthModel
    pairs = _hand_picked_planets()
    assert len(pairs) >= 15
    compared = 0
    for ev, d in pairs:
        name, tmin = ev["target"]["names"]["common"], _minutes(ev["geocentric"]["t_min"], d)
        mine = [p for p in MonthModel.planet_list(d) if p[0] == name and abs(p[3] - tmin) < 5]
        assert len(mine) == 1, (ev["slug"], [(p["label"], p["t"]) for p in d["planets"]])
        model = MonthModel(d)
        rows = [c for c in ev["cities"] if len(c["contacts_mean_limb"]) == 4]
        for c in rows[:: max(1, len(rows) // 3)][:3]:
            disc = model.events(mine, c["lat"], c["lon"])[0]["disc"]
            assert set(disc) == set(c["contacts_mean_limb"]), (ev["slug"], c["name"])
            for key, iso in c["contacts_mean_limb"].items():
                assert abs(disc[key] - _minutes(iso, d)) * 60 < 1.5, (ev["slug"], c["name"], key)
                compared += 1
    assert compared > 100


def _seen_in_the_dark(model, planet, step_lat=5, step_lon=7.5):
    """Places on a world grid where the planet's centre crosses the Moon's limb with the Moon at least 5
    degrees up and the Sun at least 6 degrees down: the least anyone needs to watch it. MonthModel.events'
    own arithmetic over the pass's window alone screens the grid (the whole month for every place took six
    minutes): altitudes at the 2-minute samples either side of the crossing, with half a degree of slack."""
    import numpy as np
    from star_occultations import C_KMS, R_MOON_KM
    grid = np.arange(planet[3] - 200, planet[3] + 200 + 1e-9, 2.0)
    places = []
    for lat in range(-85, 86, step_lat):
        for k in range(int(360 / step_lon)):
            lon = -180 + k * step_lon
            model.observer(lat, lon)
            um, dist, sun, up, vobs = model.geom_vec(grid)
            us = model.target(grid, planet[2])[0] + vobs / C_KMS
            us /= np.linalg.norm(us, axis=1)[:, None]
            inside = np.arccos(np.clip(np.sum(um * us, axis=1), -1, 1)) < np.arcsin(R_MOON_KM / dist)
            dark = (np.degrees(np.arcsin(np.sum(um * up, axis=1))) >= 4.5) & (np.degrees(np.arcsin(np.sum(sun * up, axis=1))) <= -5.5)
            cross = inside[1:] != inside[:-1]
            if np.any(cross & (dark[1:] | dark[:-1])) and any(             # the exact contacts settle a near miss
                    key != "C" and c["moon_alt"] >= 5 and c["sun_alt"] <= -6
                    for ev in model.events([planet], lat, lon) for key, c in ev["contacts"].items()):
                places.append((lat, lon))
    return places


# A pass the geometry allows but nobody would go out for. Each needs its reason; the test fails when one goes stale.
NOT_WORTH_A_PAGE = {
    ("Mercury", "2029-09-09"): "V 2.5 beside a 1% Moon at most 7 degrees up in twilight, Southern Ocean south of Australia only",
}
# Telescope planets: the event pages do not do them (engine/occultation_event.py has no such target). The month
# pages list their passes for the reader's place.
MONTH_PAGES_ONLY = ("Uranus", "Neptune")


def test_no_watchable_planet_pass_is_missing_from_the_hand_picked_list():
    """The home page, the event pages and the calendar feeds list planets from seed.json alone. The month
    files find every pass with no hand-picking, so they say when the list has a gap: a pass someone can watch
    in a dark sky that seed.json lacks fails here. (December 2026: the passes it lacks are within 12 degrees
    of the Sun, or seen only from the Southern Ocean in daylight.) Uranus and Neptune are not the list's to hold."""
    import datetime as dt
    import sys
    sys.path.insert(0, os.path.join(REPO, "engine"))
    from star_occultations import MonthModel
    seed = json.load(open(os.path.join(REPO, "seed.json")))["events"]
    picked = {(e["target"], dt.date.fromisoformat(e["date"])) for e in seed}
    listed = lambda name, day: any((name.lower(), day + dt.timedelta(days=k)) in picked for k in (-1, 0, 1))
    first = min(day for _, day in picked)                   # the list starts there: earlier passes are not gaps
    passes = unlisted = control = 0
    excused = set()
    for path in sorted(glob.glob(os.path.join(REPO, "data", "moon-stars-*.json"))):
        d = json.load(open(path))
        model = None
        for p in MonthModel.planet_list(d):
            when = dt.datetime.strptime(d["t0"][:19], "%Y-%m-%dT%H:%M:%S") + dt.timedelta(minutes=p[3])
            if when.date() < first:
                continue
            passes += 1
            if listed(p[0], when.date()):
                if control == 0 and p[0] in ("Mars", "Jupiter", "Saturn"):          # the rule is not vacuous
                    control = len(_seen_in_the_dark(MonthModel(d), p, 10, 15))
                continue
            if p[0] in MONTH_PAGES_ONLY:
                continue
            unlisted += 1
            model = model or MonthModel(d)
            places = _seen_in_the_dark(model, p)
            if (p[0], f"{when:%Y-%m-%d}") in NOT_WORTH_A_PAGE:
                assert places, f"{p[0]} {when:%Y-%m-%d} needs no excuse any more: take it out of NOT_WORTH_A_PAGE"
                excused.add((p[0], f"{when:%Y-%m-%d}"))
                continue
            assert not places, (f"{p[0]} {when:%Y-%m-%d %H:%M} UT can be watched in a dark sky "
                                f"but is not in seed.json", places[:8])
    assert passes >= 25 and unlisted >= 5 and control > 0, (passes, unlisted, control)
    assert excused == set(NOT_WORTH_A_PAGE), set(NOT_WORTH_A_PAGE) - excused


@needs_de431
def test_planet_contacts_match_skyfield(env, october):
    """Jupiter and Mars, October 2026: all four disc contacts against direct topocentric searches."""
    import numpy as np
    from skyfield.api import wgs84
    from skyfield.searchlib import find_discrete
    so, ts, eph, rows = env
    d, _ = october
    T0 = ts.from_datetime(so.month_bounds("2026-10")[0])
    planets = {p[0]: p for p in so.MonthModel.planet_list(d)}
    assert sorted(planets) == ["Jupiter", "Mars"]
    model = so.MonthModel(d)
    for name, lat, lon in (("Jupiter", -4.3276, 15.3136), ("Jupiter", 19.4326, -99.1332), ("Mars", 39.9042, 116.4074)):
        p = planets[name]
        key, radius = next((k, r) for n, k, r in so.PLANETS if n == name)
        obs = eph["earth"] + wgs84.latlon(lat, lon)
        ref = {}
        for edge, names in ((1, ("D1", "R2")), (-1, ("D2", "R1"))):
            def hidden(t, edge=edge):
                o = obs.at(t)
                mm, pp = o.observe(eph["moon"]).apparent(), o.observe(eph[key]).apparent()
                return mm.separation_from(pp).degrees < np.degrees(np.arcsin(so.R_MOON_KM / mm.distance().km)
                                                                   + edge * np.arcsin(radius / pp.distance().km))
            hidden.step_days = 1.0 / 1440
            tt, vv = find_discrete(ts.tt_jd(T0.tt + (p[3] - 180) / 1440), ts.tt_jd(T0.tt + (p[3] + 180) / 1440), hidden, epsilon=1e-8)
            ref.update({names[0] if v else names[1]: (t.tt - T0.tt) * 1440 for t, v in zip(tt, vv)})
        ev = model.events([p], lat, lon)[0]
        assert ref and set(ev["disc"]) == set(ref), (name, lat, lon)
        for k, m in ref.items():
            assert abs(ev["disc"][k] - m) * 60 < 0.5, (name, lat, k)
        for a, c, b in (("D1", "D", "D2"), ("R1", "R", "R2")):
            if a in ref and b in ref:
                assert ref[a] < ev["contacts"][c]["m"] < ref[b]


def test_page_solver_is_the_engines_twin():
    """site/js/moonstars.js under node against MonthModel.events: the same events, contacts and circumstances for
    bright stars and the planets — the planet branch (its own polynomial, a disc) included."""
    import shutil
    import subprocess
    import sys
    if not shutil.which("node"):
        pytest.skip("node not installed")
    sys.path.insert(0, os.path.join(REPO, "engine"))
    sys.path.insert(0, os.path.join(REPO, "scripts"))
    from star_occultations import MonthModel
    from build_moonstars import SOLVER_JS
    path = os.path.join(REPO, "data", "moon-stars-2026-10.json")
    d = json.load(open(path))
    places = [(28.6139, 77.2090), (-4.3276, 15.3136), (39.9042, 116.4074), (19.4326, -99.1332), (-33.8688, 151.2093)]
    js = ("var window = {};\n" + SOLVER_JS + """
var d = JSON.parse(require('fs').readFileSync(process.argv[1])), M = window.OccultMonth, model = new M.Model(d);
var stars = M.starsOf(d).filter(function (s) { return s.vmag <= 6.5 || s.u.c; });
console.log(JSON.stringify(JSON.parse(process.argv[2]).map(function (ll) { return model.events(stars, ll[0], ll[1]); })));
""")
    out = json.loads(subprocess.run(["node", "-e", js, path, json.dumps(places)], capture_output=True, text=True, check=True).stdout)
    stars = [s for s in MonthModel.star_list(d) if s[1] <= 6.5] + MonthModel.planet_list(d)
    model, planets_seen = MonthModel(d), 0
    for (lat, lon), theirs in zip(places, out):
        mine = model.events(stars, lat, lon)
        assert [e["label"] for e in mine] == [e["label"] for e in theirs]
        for a, b in zip(mine, theirs):
            assert a["graze"] == b["graze"] and set(a["contacts"]) == set(b["contacts"]), a["label"]
            for k, c in a["contacts"].items():
                assert abs(c["m"] - b["contacts"][k]["m"]) * 60 < 0.05, (a["label"], k)
                assert c["limb"] == b["contacts"][k]["limb"]
                for f in ("pa", "cusp", "moon_alt", "moon_az", "sun_alt"):
                    assert abs((c[f] - b["contacts"][k][f] + 180) % 360 - 180) < 0.01, (a["label"], k, f)
            if a.get("planet"):
                assert b["planet"] and set(a["disc"]) == set(b["disc"]) and abs(a["sd_arcsec"] - b["sd_arcsec"]) < 1e-6
                planets_seen += bool(a["disc"])
                for k, m in a["disc"].items():
                    assert abs(m - b["disc"][k]) * 60 < 0.05, (a["label"], k)
    assert planets_seen >= 3


def test_first_view_is_written_by_the_pages_own_script():
    """The month pages' first view (New Delhi, 80 mm) comes from site/js/moonstars.js under node — there is no
    Python renderer. It must hold what the engine finds: the same rows in the same order at the same second,
    the same counts, and the built page must carry exactly that HTML."""
    import datetime as dt
    import re
    import shutil
    import sys
    import zoneinfo
    if not shutil.which("node"):
        pytest.skip("node not installed")
    sys.path.insert(0, os.path.join(REPO, "engine"))
    sys.path.insert(0, os.path.join(REPO, "scripts"))
    import build_moonstars as bm
    from star_occultations import MonthModel, visible
    ym = "2026-10"
    path = os.path.join(REPO, "data", f"moon-stars-{ym}.json")
    d = json.load(open(path))
    pre = bm.prerender([path])[ym]
    name, lat, lon, tzname = bm.DEFAULT_PLACE
    evs = MonthModel(d).events(MonthModel.star_list(d) + MonthModel.planet_list(d), lat, lon)
    rows = []
    for ev in evs:
        vis = visible(ev, bm.DEFAULT_INSTRUMENT)
        if "D" in vis or "R" in vis:
            rows.append((min(c["m"] for c in vis.values()), ev["label"]))
    rows.sort()
    t0 = dt.datetime.strptime(d["t0"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    clock = lambda m: (t0 + dt.timedelta(minutes=m)).astimezone(zoneinfo.ZoneInfo(tzname)).strftime("%H:%M:%S")
    shown = re.findall(r'<span class="ev-time">([\d:]+)</span> <b class="ev-star" title="([^"]*)"', pre["nights"])
    assert len(shown) == pre["n"] == len(rows) > 20
    assert pre["occ"] == sum(1 for e in evs if "D" in e["contacts"] or "R" in e["contacts"])
    assert [label for _, label in shown] == [bm.esc(label) for _, label in rows]
    for (t, label), (m, _) in zip(shown, rows):
        assert t in (clock(m - 0.001), clock(m + 0.001)), (label, t, clock(m))      # a contact on the turn of a second
    assert pre["count"].startswith(f"{len(rows)} occultations you can see from {name} with a small telescope (80 mm) this month, on ")
    page = open(os.path.join(REPO, "site", f"moon-stars-{ym}.html")).read()
    assert pre["nights"] in page and pre["cal"] in page and pre["count"] in page
