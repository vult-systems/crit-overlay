"""Input and repaint benchmark for the overlay: what one pen event costs
while drawing, placing and dragging, on a full-monitor capture.

Not a unit test (the name keeps it out of `unittest discover`): timings
depend on the machine, so run it by hand before and after work on
rendering, input or the Crit Library, and before a release.

    python -m tests.perf_bench              # compare with tests/perf_baseline.json
    python -m tests.perf_bench --save       # record a new baseline (say why in the commit)
    python -m tests.perf_bench --split      # also: native (Qt, libmypaint) vs Python share
    python -m tests.perf_bench --profile NAME   # cProfile one scenario, top functions

How it measures: events are sent at pen rate, each one handled and then,
every second event, the pending repaint is painted (processEvents), like a
240 Hz pen coalesced to ~120 Hz repaints. "ms/event" is handler plus paint
time divided by the number of events: above ~4.2 ms a 240 Hz pen outruns
the overlay. Each scenario runs --repeat times (default 3) on a fresh
overlay and the fastest run counts, the usual way to cut scheduler noise.

Limits: Qt's offscreen platform, so no Windows compositor, no real pen
event timing and no GPU presentation; the fake monitor is 1920x1200 at
100%. Use it to catch regressions and compare approaches, not as the
latency a user feels. Exit code 1 when a scenario is both 1.5x and 1 ms
slower than the baseline.
"""

import cProfile
import io
import json
import math
import platform
import pstats
import statistics
import sys
import time
import unittest
import zlib
from pathlib import Path

from tests import qt_env  # must come before other PySide6 imports

import PySide6  # noqa: E402
from PySide6.QtCore import QRect  # noqa: E402

from crit_overlay import crit_kinds as ck  # noqa: E402
from crit_overlay.constants import APP_VERSION  # noqa: E402
from tests.test_crit_kinds import OverlayTests  # noqa: E402

BASELINE = Path(__file__).with_name("perf_baseline.json")
RATIO, SLACK_MS = 1.5, 1.0

CIRCLE = [(900 + 300 * math.cos(t / 60 * 2 * math.pi), 600 + 250 * math.sin(t / 60 * 2 * math.pi))
          for t in range(241)]
WAVE = [(300 + i * 3, 300 + 60 * math.sin(i / 20)) for i in range(240)]


def line(a, b, n=120):
    return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]


def is_native(fname, func):
    return fname == "~" or "built-in" in func or "PySide6" in fname or "method '" in func


class Bench(OverlayTests):
    """One fresh overlay per repeat; scenarios run in order on it, so the
    later ones meet a canvas that already holds the earlier strokes."""

    options = {}
    results = {}

    def setUp(self):
        super().setUp()
        self.capture(QRect(0, 0, 1920, 1200))
        self.o.show()

    def gesture(self, name, pts, pen=False, setup=None):
        o, opt = self.o, self.options
        if setup:
            setup()
        ev = self.pen if pen else self.mouse
        v = [self.view(*p) for p in pts]
        ev("press", v[0].x(), v[0].y())
        o.repaint()
        profiler = cProfile.Profile() if opt.get("split") or opt.get("profile") == name else None
        hand, paint = [], []
        if profiler:
            profiler.enable()
        for i, q in enumerate(v[1:]):
            t0 = time.perf_counter()
            ev("move", q.x(), q.y())
            hand.append((time.perf_counter() - t0) * 1000)
            if i % 2 == 0:
                t0 = time.perf_counter()
                qt_env.app.processEvents()   # paints what update() asked for, as the app does
                paint.append((time.perf_counter() - t0) * 1000)
        t0 = time.perf_counter()
        ev("release", v[-1].x(), v[-1].y())
        qt_env.app.processEvents()
        release = (time.perf_counter() - t0) * 1000
        if profiler:
            profiler.disable()
        row = {"ms_event": (sum(hand) + sum(paint)) / len(hand),
               "handler_med": statistics.median(hand), "paint_med": statistics.median(paint),
               "release": release}
        if profiler:
            stats = pstats.Stats(profiler)
            native = sum(s[2] for (f, _, fn), s in stats.stats.items() if is_native(f, fn))
            total = sum(s[2] for s in stats.stats.values())
            row["native_share"] = native / total if total else 0.0
            if opt.get("profile") == name:
                out = io.StringIO()
                pstats.Stats(profiler, stream=out).sort_stats("tottime").print_stats(20)
                print(out.getvalue())
        self.record(name, row)

    def idle_repaint(self, name, n=10):
        times = []
        for _ in range(n):
            t0 = time.perf_counter()
            self.o.repaint()
            times.append((time.perf_counter() - t0) * 1000)
        self.record(name, {"ms_event": statistics.median(times)})

    def record(self, name, row):
        best = self.results.get(name)
        if best is None or row["ms_event"] < best["ms_event"]:
            self.results[name] = row

    def test_scenarios(self):
        o = self.o
        lib = o.library()
        self.gesture("brush", WAVE, pen=True, setup=lambda: o._set_mode("brush"))
        self.gesture("lasso_shape", CIRCLE, setup=lambda: o._set_mode("lasso"))
        self.gesture("shape_silhouette", [(x - 40, y) for x, y in CIRCLE],
                     setup=lambda: o.use_preset(lib.get("silhouette-mass")))
        self.gesture("shape_negative", [(x + 50, y + 20) for x, y in CIRCLE],
                     setup=lambda: o.use_preset(lib.get("negative-space")))
        for eid, a, b in (("proportion", (150, 100), (150, 1000)), ("taper", (200, 900), (900, 1000)),
                          ("plane-ridge", (200, 200), (900, 300)), ("light-key", (1500, 100), (1700, 500)),
                          ("rhythm-even", (200, 1100), (1200, 1100))):
            self.gesture("place_" + eid.split("-")[0], line(a, b),
                         setup=lambda eid=eid: o.use_preset(lib.get(eid)))
        st = o.selection
        h = ck.KINDS["rhythm"].handles(st)["d1"]
        self.gesture("drag_handle", [(h.x() + i, h.y()) for i in range(120)])
        self.gesture("drag_move", [(700 + i, 1100) for i in range(120)])
        o._set_mode("select")
        self.idle_repaint("full_repaint")


def run(repeat, split, profile):
    Bench.options = {"split": split, "profile": profile}
    Bench.results = {}
    for _ in range(repeat):
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(Bench("test_scenarios"))
        if not result.wasSuccessful():
            for _, trace in result.errors + result.failures:
                print(trace, file=sys.stderr)
            sys.exit(2)
    return Bench.results


def machine():
    return {"cpu": platform.processor() or platform.machine(), "node_hash": zlib.crc32(platform.node().encode()) & 0xFFFF,
            "python": platform.python_version(), "pyside6": PySide6.__version__, "os": platform.platform()}


def main(argv):
    repeat = int(argv[argv.index("--repeat") + 1]) if "--repeat" in argv else 3
    profile = argv[argv.index("--profile") + 1] if "--profile" in argv else None
    split = "--split" in argv
    results = run(repeat, split, profile)
    base = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.exists() else None
    ref = (base or {}).get("scenarios", {})
    print(f"{'scenario':18s} {'ms/event':>9s} {'baseline':>9s} {'handler':>8s} {'paint':>7s} "
          f"{'release':>8s} {'native':>7s}")
    slower = []
    for name, row in results.items():
        was = ref.get(name, {}).get("ms_event")
        flag = ""
        if was is not None and not (split or profile) and row["ms_event"] > was * RATIO and row["ms_event"] - was > SLACK_MS:
            flag = "  SLOWER"
            slower.append(name)
        native = f"{row['native_share']:.0%}" if "native_share" in row else ""
        print(f"{name:18s} {row['ms_event']:9.2f} {was if was is not None else float('nan'):9.2f} "
              f"{row.get('handler_med', float('nan')):8.2f} {row.get('paint_med', float('nan')):7.2f} "
              f"{row.get('release', float('nan')):8.1f} {native:>7s}{flag}")
    if split or profile:
        print("(cProfile was on: timings include its overhead and are not compared or saved)")
        return 0
    if base and base.get("machine", {}).get("node_hash") != machine()["node_hash"]:
        print("note: the baseline was recorded on another machine; compare trends, not values")
    if "--save" in argv:
        rounded = {k: {f: round(v, 3) for f, v in r.items()} for k, r in results.items()}
        BASELINE.write_text(json.dumps({"app_version": APP_VERSION, "recorded": time.strftime("%Y-%m-%d"),
                                        "repeat": repeat, "machine": machine(), "scenarios": rounded},
                                       indent=2) + "\n", encoding="utf-8")
        print(f"saved {BASELINE.name}")
        return 0
    if slower:
        print(f"slower than the baseline (>{RATIO}x and >{SLACK_MS} ms): {', '.join(slower)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
