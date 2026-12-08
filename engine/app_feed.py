#!/usr/bin/env python3
"""Month files for the Nightkit app: ten years, binocular depth, one file a year.

  .venv/bin/python engine/app_feed.py build [--start YYYY-MM] [--months 120]   -> data/app/v1/, from this month
  .venv/bin/python engine/app_feed.py check 2036-11 [--samples 12]             a month against Skyfield
  .venv/bin/python engine/app_feed.py vectors <dir>                            test cases for the app's solver

The app bundles these and solves any latitude and longitude on the phone with a port of `MonthModel` /
`visible` (engine/star_occultations.py), so a month here is the portal's own month file with two cuts and
nothing else changed:

  * stars to V 6.5 only — the binocular dark-limb limit in INSTRUMENTS, which `visible()` never exceeds, so
    nothing a binocular user could be shown is missing; the planets' passes are all kept;
  * no `lib` (the Moon's face for the page's renderer).

The files are the same for every user: nothing about a place is in a request for them. `manifest.json` lists
each year's file with its size and hash so the app can tell a newer build from the one it carries. Months
the portal also publishes (data/moon-stars-<YYYY-MM>.json) must agree with it number for number —
tests/test_app_feed.py — and months past the portal's range are the same `build_month`.

Needs DE431 (OCCULT_DE431). Earth's rotation far ahead is Skyfield's forecast of delta-T, and each year that passes
is a year fewer ahead, so the files are rebuilt once a year: the site's build says so when they are more than
REBUILD_AFTER_MONTHS old (`stale`), and README.md has the steps.
"""
import argparse
import gzip
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ephem_paths import DE431, REPO, require_de431  # noqa: E402
from instruments import INSTRUMENTS  # noqa: E402  (the engine itself is imported where it is used: `stale` is read by the site build)

OUT_DIR = os.path.join(REPO, "data", "app", "v1")
LAYER = "b"                                   # binoculars; fainter layers would be s (80 mm) and t (200 mm)
VMAG_MAX = INSTRUMENTS["binoculars"][1]
MONTHS = 120
REBUILD_AFTER_MONTHS = 14                     # a yearly rebuild, with two months' grace


def this_month(today=None):
    import datetime
    return (today or datetime.datetime.now(datetime.timezone.utc).date()).strftime("%Y-%m")


def stale(manifest, today=None):
    """Months since the files' first month, when that is more than REBUILD_AFTER_MONTHS; else 0."""
    (y0, m0), (y1, m1) = ((int(x) for x in s.split("-")) for s in (manifest["from"], this_month(today)))
    age = (y1 - y0) * 12 + m1 - m0
    return age if age > REBUILD_AFTER_MONTHS else 0


def month_range(start, n):
    y, m = (int(x) for x in start.split("-"))
    out = []
    for _ in range(n):
        out.append(f"{y}-{m:02d}")
        y, m = y + (m == 12), m % 12 + 1
    return out


def slim(d):
    """The portal's month dict cut to the app's layer."""
    st = d["stars"]
    keep = [i for i, v in enumerate(st["vmag"]) if v <= VMAG_MAX]
    out = {k: v for k, v in d.items() if k not in ("lib", "stars")}
    out["stars"] = {"label": [st["label"][i] for i in keep], "vmag": [st["vmag"][i] for i in keep],
                    "u": [x for i in keep for x in st["u"][3 * i:3 * i + 3]], "t": [st["t"][i] for i in keep]}
    return out


def build(start, n):
    from skyfield.api import load, load_file
    from star_occultations import build_month, load_catalog
    require_de431()
    ts, eph, rows = load.timescale(), load_file(DE431), load_catalog()
    os.makedirs(OUT_DIR, exist_ok=True)
    years = {}
    for ym in month_range(start, n):
        d, _ = build_month(ym, rows, ts, eph, log=lambda s: None)
        years.setdefault(ym[:4], []).append(slim(d))
        print(f"   {ym}: {len(years[ym[:4]][-1]['stars']['label'])} stars to V {VMAG_MAX}, {len(d['planets'])} planet passes", flush=True)
    files = []
    for year, months in sorted(years.items()):
        name = f"{LAYER}-{year}.json"
        raw = json.dumps({"schema": 1, "layer": LAYER, "vmag_max": VMAG_MAX, "year": int(year), "months": months},
                         ensure_ascii=False, separators=(",", ":")).encode()
        with open(os.path.join(OUT_DIR, name), "wb") as f:
            f.write(raw)
        files.append({"file": name, "year": int(year), "months": [m["month"] for m in months], "bytes": len(raw),
                      "gz": len(gzip.compress(raw, 9, mtime=0)), "sha256": hashlib.sha256(raw).hexdigest()[:16]})
    yms = month_range(start, n)
    manifest = {"schema": 1, "month_schema": months[0]["schema"], "layer": LAYER, "vmag_max": VMAG_MAX,
                "from": yms[0], "to": yms[-1], "files": files}
    with open(os.path.join(OUT_DIR, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    for stale in set(os.listdir(OUT_DIR)) - {x["file"] for x in files} - {"manifest.json"}:
        os.remove(os.path.join(OUT_DIR, stale))
    print(f"wrote {os.path.relpath(OUT_DIR, REPO)}: {len(files)} files, {yms[0]} to {yms[-1]}, "
          f"{sum(x['bytes'] for x in files) / 1e6:.2f} MB, {sum(x['gz'] for x in files) / 1e6:.2f} MB gzipped")


def check(ym, samples):
    """The slimmed month's solver against direct Skyfield topocentric searches at random places."""
    from skyfield.api import load, load_file
    from star_occultations import build_month, load_catalog, validate
    require_de431()
    ts, eph, rows = load.timescale(), load_file(DE431), load_catalog()
    d, ids = build_month(ym, rows, ts, eph, log=lambda s: None)
    keep = [i for i, v in enumerate(d["stars"]["vmag"]) if v <= VMAG_MAX]
    worst = validate(ym, slim(d), [ids[i] for i in keep], rows, ts, eph, samples=samples, seed=3)
    print(f"{ym}: worst {worst:.3f} s")
    return worst


# The app's Kotlin solver is held to this engine by the same months and places: two months with planets in them
# (Mercury and Venus in 2027-08, Mars in 2027-12), five places from 70 N to 34 S. Reads data/app/v1 only.
VECTOR_MONTHS = ("2027-08", "2027-12")
VECTOR_PLACES = (("New Delhi", 28.6139, 77.2090), ("Kinshasa", -4.3276, 15.3136), ("Tromso", 69.6492, 18.9553),
                 ("Sydney", -33.8688, 151.2093), ("Mexico City", 19.4326, -99.1332))


def vectors(out_dir):
    """<dir>/occult-months.json (the two months, in a year file's shape) and <dir>/occult-expected.json: every event
    `MonthModel.events` finds at each place, unrounded, and which contacts `visible()` keeps per instrument."""
    from star_occultations import MonthModel, visible
    year = json.load(open(os.path.join(OUT_DIR, f"{LAYER}-{VECTOR_MONTHS[0][:4]}.json")))
    year["months"] = [m for m in year["months"] if m["month"] in VECTOR_MONTHS]
    assert len(year["months"]) == len(VECTOR_MONTHS)
    cases = []
    for d in year["months"]:
        model = MonthModel(d)
        targets = MonthModel.star_list(d) + MonthModel.planet_list(d)
        for name, lat, lon in VECTOR_PLACES:
            evs = model.events(targets, lat, lon)
            for e in evs:
                e["visible"] = {k: sorted(visible(e, k)) for k in INSTRUMENTS}
            cases.append({"month": d["month"], "place": name, "lat": lat, "lon": lon, "events": evs})
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "occult-months.json"), "w") as f:
        json.dump(year, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(out_dir, "occult-expected.json"), "w") as f:
        json.dump(cases, f, ensure_ascii=False, separators=(",", ":"))
    n = sum(len(c["events"]) for c in cases)
    print(f"wrote {out_dir}: {len(cases)} place-months, {n} events, "
          f"{sum(1 for c in cases for e in c['events'] if e.get('planet'))} of planets")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--start", default=this_month()); b.add_argument("--months", type=int, default=MONTHS)
    c = sub.add_parser("check"); c.add_argument("ym"); c.add_argument("--samples", type=int, default=12)
    v = sub.add_parser("vectors"); v.add_argument("dir")
    args = ap.parse_args()
    if args.cmd == "build":
        build(args.start, args.months)
    elif args.cmd == "vectors":
        vectors(args.dir)
    else:
        assert check(args.ym, args.samples) <= 0.5


if __name__ == "__main__":
    main()
