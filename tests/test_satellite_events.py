"""A moon's shadow on its planet: one transit each time, at the published times.

The shadow of Ganymede on 2 December 2026 was listed twice: 17:13:37 to 17:17:39 UTC, then 17:24:42 to
20:56:48. Jupiter was two months short of opposition, so the shadow came on at our limb, and for the few
minutes before that it fell on ground the Sun lights but we do not see. The search measured its distance
from "the disc" against the Sun's outline there and against ours after, and the jump between the two made
a short transit of those minutes and put the real one's beginning five minutes late.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
import ephem_paths  # noqa: E402

pytestmark = pytest.mark.skipif(not (os.path.exists(ephem_paths.DE431) and os.path.exists(os.path.join(ephem_paths.EPHEM_DIR, "jup365.bsp"))),
                                reason="needs de431t.bsp and jup365.bsp")

# IMCCE (opale.imcce.fr/api/v1/phenomena/satellites/599, read 2026-12-02; INPOP19A + NOE-5-2021), UTC:
# the middle of each shadow's ingress and egress, the moment its centre is on the edge
IMCCE = {
    "ganymede": ("2026-12-02T17:19:26Z", "2026-12-02T20:56:06Z"),
    "io": ("2026-12-03T01:04:19Z", "2026-12-03T03:20:44Z"),
}


@pytest.fixture(scope="module")
def geometry():
    import satellite_events as se
    se.configure("jupiter")
    return se, se.Geometry()


def _centres(g, ev):
    c = ev["contacts"]
    return [g.ts.tt_jd((c[a].tt + c[b].tt) / 2) for a, b in (("D1", "D2"), ("R1", "R2"))]


def test_a_shadow_crosses_once_at_the_published_times(geometry):
    se, g = geometry
    t0, t1 = g.ts.utc(2026, 12, 2, 12), g.ts.utc(2026, 12, 3, 12)
    for moon, want in IMCCE.items():
        found = se.scan_phenomenon(g, "shadow", moon, t0, t1, lambda s: None)
        assert len(found) == 1, (moon, [{k: t.utc_iso() for k, t in ev["contacts"].items()} for ev in found])
        assert sorted(found[0]["contacts"]) == ["D1", "D2", "R1", "R2"]
        for got, iso in zip(_centres(g, found[0]), want):
            y, mo, d, h, mi, s = (int(x) for x in iso.replace("T", "-").replace(":", "-").rstrip("Z").split("-"))
            assert abs(got.tt - g.ts.utc(y, mo, d, h, mi, s).tt) * 86400 < 10, (moon, got.utc_iso(), iso)


def test_no_shadow_is_listed_in_two_pieces(geometry):
    """Three months either side of quadrature and opposition: each shadow transit of a moon is hours from its next."""
    se, g = geometry
    t0, t1 = g.ts.utc(2026, 10, 1), g.ts.utc(2027, 4, 1)
    for moon in se.MOONS:
        found = se.scan_phenomenon(g, "shadow", moon, t0, t1, lambda s: None)
        assert found, moon
        for a, b in zip(found, found[1:]):
            gap = (min(t.tt for t in b["contacts"].values()) - max(t.tt for t in a["contacts"].values())) * 24
            assert gap > 12, (moon, gap, {k: t.utc_iso() for k, t in b["contacts"].items()})
        for ev in found:
            c = ev["contacts"]
            if len(c) == 2 and "D1" in c and "D2" in c:
                continue                          # cut off by the end of the stretch searched
            assert (max(t.tt for t in c.values()) - min(t.tt for t in c.values())) * 1440 > 30, (moon, {k: t.utc_iso() for k, t in c.items()})
