#!/usr/bin/env python3
"""Turn the PPM frames of a boot into something a person can be shown.

Reads every shots/<edition>-t<N>.ppm, measures it, and writes a PNG plus a
base64 copy of that PNG beside it. Frames that are black, a flat colour, or
otherwise unusable are reported and then dropped, so what comes out of a run is
only the pictures worth looking at, plus the numbers that say why the rest were
not kept.

    frame-report.py shots
"""

import base64
import glob
import json
import os
import subprocess
import sys


def read_ppm(path):
    with open(path, "rb") as handle:
        data = handle.read()
    if not data.startswith(b"P6"):
        return None
    # P6 <width> <height> <maxval>\n<pixels>
    parts = data.split(b"\n", 3)
    if len(parts) < 4:
        return None
    try:
        width, height = [int(value) for value in parts[1].split()]
    except ValueError:
        return None
    return width, height, parts[3]


def measure(width, height, pixels):
    count = min(len(pixels), width * height * 3)
    sample = pixels[:count]
    step = max(3, (count // 3 // 4000) * 3)
    values = sample[0::step]
    mean = sum(values) / max(1, len(values))
    dark = sum(1 for value in values if value < 24) / max(1, len(values))
    distinct = len(set(sample[0::step]))
    # Worth keeping: not black, not one flat wash of colour, and with enough
    # different values to actually carry text or a window.
    usable = mean > 18 and dark < 0.97 and distinct > 12
    return round(mean, 1), round(dark, 3), distinct, usable


def main(argv=None):
    argv = argv or sys.argv[1:]
    folder = argv[0] if argv else "shots"
    index = []
    # every frame in the folder: the scheduled ones (…-t90) and the named
    # ones that carry the language question and the answer (…-question)
    for ppm in sorted(glob.glob(os.path.join(folder, "*.ppm"))):
        parsed = read_ppm(ppm)
        if not parsed:
            print("skip (not a P6 ppm): %s" % ppm)
            continue
        width, height, pixels = parsed
        mean, dark, distinct, usable = measure(width, height, pixels)
        png = ppm[:-4] + ".png"
        with open(png, "wb") as handle:
            subprocess.run(["pnmtopng", ppm], stdout=handle, check=False)
        size = os.path.getsize(png)
        entry = {
            "frame": os.path.basename(ppm)[:-4],
            "width": width,
            "height": height,
            "mean_brightness": mean,
            "dark_fraction": dark,
            "distinct_values": distinct,
            "png_bytes": size,
            "kept": usable,
        }
        if usable and size > 2000:
            with open(png + ".b64", "wb") as handle:
                with open(png, "rb") as source:
                    handle.write(base64.encodebytes(source.read()))
        else:
            entry["kept"] = False
        index.append(entry)
    with open(os.path.join(folder, "index.json"), "w", encoding="utf-8") as handle:
        json.dump(index, handle, indent=1)
    print(json.dumps(index, indent=1))
    kept = [item["frame"] for item in index if item["kept"]]
    print("kept: %s" % (", ".join(kept) if kept else "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
