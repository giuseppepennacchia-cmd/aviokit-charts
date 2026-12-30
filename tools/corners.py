"""Mostra i ritagli di sheets.json: per ogni riquadro i quattro angoli, i lati a metà e il foglio intero con la linea rossa."""
import json, os, shutil, sys
import numpy as np, rasterio
from PIL import Image, ImageDraw
from rasterio.warp import transform
from faa import fetch

Image.MAX_IMAGE_PIXELS = None
edition, shard, shards = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
os.makedirs("out", exist_ok=True)
places = {}
for sheet in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sheets.json")))[shard::shards]:
    files = fetch(edition, sheet["id"], "work")
    for number, part in enumerate(sheet["parts"]):
        path = next(f for f in files if os.path.basename(f) == part["file"])
        raster = rasterio.open(path)
        t = raster.transform
        places[part["file"]] = dict(origin=[t.c, t.f], res=[t.a, t.e], size=[raster.width, raster.height], crs=raster.crs.to_dict())
        image = Image.open(path).convert("RGB")
        draw = ImageDraw.Draw(image)
        views = []
        for ring in [part["polygon"]] if "polygon" in part else [[(w, s), (w, n), (e, n), (e, s)] for w, s, e, n in part["areas"]]:
            points = []
            for a, b in zip(ring, ring[1:] + ring[:1]):
                xs, ys = transform(4326, raster.crs, list(np.linspace(a[0], b[0], 41)), list(np.linspace(a[1], b[1], 41)))
                points += [((x - t.c) / t.a, (y - t.f) / t.e) for x, y in zip(xs, ys)]
            draw.line(points, fill=(255, 0, 0), width=5)
            for x, y in [points[0], points[20], points[41], points[61], points[82], points[102], points[123], points[143]]:
                left, top = round(x) - 450, round(y) - 300
                views.append(image.crop((left, top, left + 900, top + 600)).resize((450, 300), Image.LANCZOS))
        sheetview = Image.new("RGB", (1800, 300 * -(-len(views) // 4)))
        for k, view in enumerate(views): sheetview.paste(view, (k % 4 * 450, k // 4 * 300))
        ImageDraw.Draw(sheetview).text((8, 8), part["file"], fill=(255, 0, 0), font_size=36, stroke_width=4, stroke_fill="white")
        sheetview.save(f"out/corner-{sheet['id']}-{number}.jpg", quality=80)
        if "polygon" in part or len(part["areas"]) > 1:
            image.resize((image.width // 8, image.height // 8), Image.BOX).save(f"out/whole-{sheet['id']}-{number}.jpg", quality=85)
    shutil.rmtree("work")
json.dump(places, open(f"out/places-{shard}.json", "w"))
