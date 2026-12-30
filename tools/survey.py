"""Per ogni foglio: misure, proiezione e una vista ridotta con un grado di griglia."""
import json, math, os, shutil, sys
import numpy as np, rasterio
from PIL import Image, ImageDraw
from rasterio.warp import transform, transform_bounds
from faa import NAMES, fetch

Image.MAX_IMAGE_PIXELS = None
edition, shard, shards = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
os.makedirs("out", exist_ok=True)
report = {}
for name in NAMES[shard::shards]:
    for path in fetch(edition, name, "work"):
        sheet = rasterio.open(path)
        crs = sheet.crs
        parameters = crs.to_dict()
        middle = parameters.get("lon_0", 0)
        try:
            west, south, east, north = transform_bounds(crs, 4326, *sheet.bounds, densify_pts=41)
        except Exception as error:
            print(path, error); continue
        title = os.path.splitext(os.path.basename(path))[0].replace(" ", "_")
        report[title] = dict(zip=name, size=[sheet.width, sheet.height], res=[sheet.transform.a, sheet.transform.e], bounds=[west, south, east, north], crs=parameters)
        print(title, json.dumps(report[title]), flush=True)
        scale = max(sheet.width, sheet.height) / 1800
        image = Image.open(path).convert("RGB").resize((round(sheet.width / scale), round(sheet.height / scale)), Image.BOX)
        draw = ImageDraw.Draw(image)

        def points(longitudes, latitudes):
            xs, ys = transform(4326, crs, list(longitudes), list(latitudes))
            return [((x - sheet.transform.c) / sheet.transform.a / scale, (y - sheet.transform.f) / sheet.transform.e / scale) for x, y in zip(xs, ys)]

        if west > east:
            east += 360
        wrap = lambda value: (value + 180) % 360 - 180
        for value in range(math.floor(west), math.ceil(east) + 1):
            line = points([wrap(value)] * 60, np.linspace(south, north, 60))
            draw.line(line, fill=(255, 0, 0), width=2)
            draw.text(line[30], str(int(wrap(value))), fill=(0, 0, 255), font_size=24, stroke_width=3, stroke_fill="white")
        for value in range(math.floor(south), math.ceil(north) + 1):
            line = points([wrap(v) for v in np.linspace(west, east, 60)], [value] * 60)
            draw.line(line, fill=(255, 0, 0), width=2)
            draw.text(line[30], str(value), fill=(0, 0, 255), font_size=24, stroke_width=3, stroke_fill="white")
        image.save(f"out/{title}.jpg", quality=80)
    shutil.rmtree("work")
json.dump(report, open(f"out/report-{shard}.json", "w"), indent=1)
