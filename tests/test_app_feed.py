"""The Nightkit app's month files (engine/app_feed.py -> data/app/v1/) against the portal's own.

The app solves any place on the phone from these, so they must be the portal's month files and nothing else:
the same Moon, Sun, rotation and planets, and exactly the stars to the binocular limit. Reads committed files only.
"""
import glob
import gzip
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..")
APP = os.path.join(REPO, "data", "app", "v1")
sys.path.insert(0, os.path.join(REPO, "engine"))
import datetime  # noqa: E402

from app_feed import MONTHS, REBUILD_AFTER_MONTHS, VMAG_MAX, month_range, stale  # noqa: E402
from star_occultations import INSTRUMENTS, MonthModel, visible  # noqa: E402


def _months():
    man = json.load(open(os.path.join(APP, "manifest.json")))
    out = {}
    for f in man["files"]:
        raw = open(os.path.join(APP, f["file"]), "rb").read()
        assert len(raw) == f["bytes"] and hashlib.sha256(raw).hexdigest()[:16] == f["sha256"], f["file"]
        assert len(gzip.compress(raw, 9, mtime=0)) == f["gz"]
        year = json.loads(raw)
        assert [m["month"] for m in year["months"]] == f["months"] and year["vmag_max"] == VMAG_MAX
        out.update({m["month"]: m for m in year["months"]})
    return man, out


def test_manifest_matches_the_files_and_covers_ten_years_without_a_gap():
    man, months = _months()
    assert list(months) == month_range(man["from"], MONTHS) and man["to"] == list(months)[-1]
    assert {f["file"] for f in man["files"]} | {"manifest.json"} == set(os.listdir(APP))
    assert sum(f["gz"] for f in man["files"]) < 2.5e6          # what the app bundles
    assert sum(len(m["planets"]) for m in months.values()) > 80


def test_app_months_are_the_portals_months_cut_to_binoculars():
    _, months = _months()
    paths = sorted(glob.glob(os.path.join(REPO, "data", "moon-stars-*.json")))
    shared = 0
    for path in paths:
        d = json.load(open(path))
        a = months.get(d["month"])
        if a is None:
            continue
        shared += 1
        for key in d:
            if key in ("lib", "stars"):
                assert key == "stars" or key not in a
            else:
                assert a[key] == d[key], (d["month"], key)
        st = d["stars"]
        keep = [i for i, v in enumerate(st["vmag"]) if v <= VMAG_MAX]
        assert a["stars"]["label"] == [st["label"][i] for i in keep]
        assert a["stars"]["t"] == [st["t"][i] for i in keep]
        assert a["stars"]["u"] == [x for i in keep for x in st["u"][3 * i:3 * i + 3]]
    assert shared >= 24


def test_a_binocular_user_is_shown_the_same_from_either_file():
    """The cut loses nothing `visible()` would show: New Delhi and Nairobi, one shared month, both files."""
    _, months = _months()
    d = json.load(open(os.path.join(REPO, "data", "moon-stars-2027-01.json")))
    a = months["2027-01"]
    assert VMAG_MAX == INSTRUMENTS["binoculars"][1]
    for lat, lon in ((28.6139, 77.2090), (-1.2864, 36.8172)):
        def shown(m):
            evs = MonthModel(m).events(MonthModel.star_list(m) + MonthModel.planet_list(m), lat, lon)
            return [(e["label"], sorted((k, round(c["m"], 6)) for k, c in visible(e, "binoculars").items()))
                    for e in evs if visible(e, "binoculars")]
        full = shown(d)
        assert full and shown(a) == full


def test_the_build_asks_for_a_rebuild_after_a_year():
    man = {"from": "2026-12"}
    assert REBUILD_AFTER_MONTHS == 14
    assert stale(man, datetime.date(2026, 12, 8)) == 0 and stale(man, datetime.date(2028, 2, 28)) == 0
    assert stale(man, datetime.date(2028, 3, 1)) == 15
