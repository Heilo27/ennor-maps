import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import warp_fit


def main():
    predicted = {r["id"]: r for r in json.load(open(warp_fit.FIT_TABLE_JSON))}
    rows = []
    for c in warp_fit.build_constraints():
        measured = warp_fit.path_miles(c.points, c.axis)
        fit = predicted.get(c.id, {"after": measured})
        rows.append((c.id, c.text, fit["after"], measured, 100 * (measured / fit["after"] - 1), 100 * (measured / c.text - 1)))
    print("%-34s %8s %8s %8s %7s %7s" % ("constraint", "text", "fit", "measured", "d fit%", "d text%"))
    for r in rows:
        print("%-34s %8.1f %8.1f %8.1f %+7.2f %+7.1f" % r)
    worst = max(rows, key=lambda r: abs(r[4]))
    print("largest deviation from the fit:", worst[0], "%+.2f%%" % worst[4])
    far = [r for r in rows if abs(r[4]) > 1.0]
    print("constraints more than 1%% from the fit: %d of %d" % (len(far), len(rows)))
    for r in far:
        print("  ", r[0], "fit %.1f measured %.1f" % (r[2], r[3]))


if __name__ == "__main__":
    main()
