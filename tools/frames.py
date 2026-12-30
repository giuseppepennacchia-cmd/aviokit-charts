"""Trova la cornice di ogni foglio: a ovest e a sud la carta finisce dove comincia il margine bianco."""
import json, os, shutil, sys
import numpy as np, rasterio
from rasterio.warp import transform
from faa import NAMES, fetch

edition, shard, shards = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
os.makedirs("out", exist_ok=True)
report = {}
for name in NAMES[shard::shards]:
    for path in fetch(edition, name, "work"):
        sheet = rasterio.open(path)
        colours = np.array([sheet.colormap(1)[i][:3] for i in range(256)])
        white = (colours.min(1) >= 252)[sheet.read(1)]
        crs, t = sheet.crs, sheet.transform

        def sample(longitudes, latitudes):
            """Frazione di bianco lungo la linea; None se per più di un quarto è fuori dal file."""
            xs, ys = transform(4326, crs, list(longitudes), list(latitudes))
            column, row = ((np.array(xs) - t.c) / t.a).astype(int), ((np.array(ys) - t.f) / t.e).astype(int)
            inside = (column >= 0) & (column < sheet.width) & (row >= 0) & (row < sheet.height)
            return None if inside.mean() < 0.75 else white[row[inside], column[inside]].mean()

        centre = transform(crs, 4326, [t.c + t.a * sheet.width * 0.55], [t.f + t.e * sheet.height * 0.5])
        lon, lat = centre[0][0], centre[1][0]
        wrap = lambda value: (value + 180) % 360 - 180
        step, result = 1 / 60, {}
        half = 0.9 if sheet.height < 8000 else 1.8

        def edge(line):
            for index in range(1, 700):
                value = line(index * step)
                if value is None:
                    return ["file", index * step]
                if value > 0.6:
                    return ["bianco", index * step]
            return ["?", 0]

        span = np.linspace(lat - half, lat + half, 400)
        found = {"W": edge(lambda d: sample([wrap(lon - d)] * 400, span)), "E": edge(lambda d: sample([wrap(lon + d)] * 400, span))}
        across = [wrap(v) for v in np.linspace(lon - 2.5, lon + 2.5, 400)]
        found["S"] = edge(lambda d: sample(across, [lat - d] * 400))
        found["N"] = edge(lambda d: sample(across, [lat + d] * 400))
        sign = dict(W=(lon, -1), E=(lon, 1), S=(lat, -1), N=(lat, 1))
        report[os.path.basename(path)[:-4]] = {k: [v[0], round(wrap(sign[k][0] + sign[k][1] * v[1]), 3)] for k, v in found.items()}
    shutil.rmtree("work")
json.dump(report, open(f"out/frames-{shard}.json", "w"), indent=1)
