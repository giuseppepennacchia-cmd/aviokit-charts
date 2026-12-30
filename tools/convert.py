"""Un foglio FAA -> un file MBTiles ritagliato sulla cornice, con le tessere in WebP."""
import io, json, math, os, shutil, sqlite3, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np, rasterio
from PIL import Image
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform
from faa import fetch

SIDE, QUALITY, LOWEST = 384, 60, 4
WORLD = 20037508.342789244
HERE = os.path.dirname(os.path.abspath(__file__))


def x_of(longitude): return longitude / 180 * WORLD
def y_of(latitude): return math.asinh(math.tan(math.radians(latitude))) / math.pi * WORLD


def boxes(sheet):
    """I riquadri coperti. Un foglio inclinato ha un poligono: si riempie di riquadri di un quarto di grado."""
    result = []
    for part in sheet["parts"]:
        if "areas" in part:
            result += part["areas"]
            continue
        ring, step = part["polygon"], 0.25
        south, north = min(p[1] for p in ring), max(p[1] for p in ring)
        row = math.ceil(south / step)
        while (row + 1) * step <= north:
            spans = []
            for latitude in (row * step, (row + 0.5) * step, (row + 1) * step):
                cross = [a[0] + (latitude - a[1]) / (b[1] - a[1]) * (b[0] - a[0]) for a, b in zip(ring, ring[1:] + ring[:1]) if (a[1] <= latitude) != (b[1] <= latitude)]
                if len(cross) == 2: spans.append(sorted(cross))
            if len(spans) == 3:
                west, east = max(s[0] for s in spans), min(s[1] for s in spans)
                if east - west > 0.05: result.append([round(west, 3), row * step, round(east, 3), (row + 1) * step])
            row += 1
    return result


def zoom_for(sheet, resolution):
    """Il primo ingrandimento che non perde dettaglio, con una tolleranza: più in là la carta sarebbe solo più pesante."""
    middle = np.mean([(a[1] + a[3]) / 2 for a in boxes(sheet)])
    native = resolution / math.cos(math.radians(middle))
    zoom = 5
    while 2 * WORLD / 2 ** zoom / SIDE > native * 1.15: zoom += 1
    return min(zoom, 11)


class Store:
    def __init__(self, path):
        if os.path.exists(path): os.remove(path)
        self.base = sqlite3.connect(path)
        self.base.executescript("""create table metadata (name text, value text);
            create table tiles (zoom_level integer, tile_column integer, tile_row integer, tile_data blob);""")
        self.pending = {}

    def add(self, zoom, column, row, image):
        """Due pezzi della stessa tessera, come ai lati di un foglio in due parti, si fondono."""
        key = (zoom, column, row)
        if key in self.pending: image = Image.alpha_composite(self.pending[key], image)
        self.pending[key] = image

    def finish(self, metadata):
        def encode(item):
            (zoom, column, row), image = item
            low, high = image.getextrema()[3]
            if high == 0: return None
            data = io.BytesIO()
            (image.convert("RGB") if low == 255 else image).save(data, "webp", quality=QUALITY, method=6)
            return zoom, column, 2 ** zoom - 1 - row, data.getvalue()
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            tiles = [t for t in pool.map(encode, sorted(self.pending.items())) if t]
        self.base.executemany("insert into tiles values (?,?,?,?)", tiles)
        self.base.execute("create unique index tile_index on tiles (zoom_level, tile_column, tile_row)")
        self.base.executemany("insert into metadata values (?,?)", metadata.items())
        self.base.commit(); self.base.execute("vacuum"); self.base.close()
        return len(tiles)


def draw(store, source, crs, place, clip, zoom):
    """`clip` è un anello di longitudini e latitudini che non attraversa il meridiano 180."""
    ring = [(x_of(a), y_of(b)) for a, b in clip]
    side = 2 * WORLD / 2 ** zoom
    first, last = int((min(p[0] for p in ring) + WORLD) // side), int(math.ceil((max(p[0] for p in ring) + WORLD) / side)) - 1
    top, bottom = int((WORLD - max(p[1] for p in ring)) // side), int(math.ceil((WORLD - min(p[1] for p in ring)) / side)) - 1
    width, height, step = (last - first + 1) * SIDE, (bottom - top + 1) * SIDE, side / SIDE
    grid = from_origin(first * side - WORLD, WORLD - top * side, step, step)
    colour = np.zeros((3, height, width), "uint8")
    reproject(source, colour, src_transform=place, src_crs=crs, dst_transform=grid, dst_crs="EPSG:3857", resampling=Resampling.cubic, num_threads=os.cpu_count())
    inside = np.zeros((height, width), "uint8")
    reproject(np.full(source.shape[1:], 255, "uint8"), inside, src_transform=place, src_crs=crs, dst_transform=grid, dst_crs="EPSG:3857", resampling=Resampling.nearest, num_threads=os.cpu_count())
    mask = rasterize([({"type": "Polygon", "coordinates": [ring + ring[:1]]}, 255)], (height, width), transform=grid, dtype="uint8")
    holes = float(((mask == 255) & (inside == 0)).sum() / max(1, (mask == 255).sum()))
    image = Image.fromarray(np.moveaxis(np.vstack([colour, (mask & inside)[None]]), 0, 2))
    while zoom >= LOWEST:
        for i in range(image.width // SIDE):
            for j in range(image.height // SIDE):
                piece = image.crop((i * SIDE, j * SIDE, (i + 1) * SIDE, (j + 1) * SIDE))
                if piece.getextrema()[3][1]: store.add(zoom, first + i, top + j, piece)
        # Prima di dimezzare ci si allinea alla tessera madre.
        left, up = first % 2 * SIDE, top % 2 * SIDE
        size = [-(-n // (2 * SIDE)) * 2 * SIDE for n in (image.width + left, image.height + up)]
        larger = Image.new("RGBA", size)
        larger.paste(image, (left, up))
        image = larger.resize((size[0] // 2, size[1] // 2), Image.BOX)
        first, top, zoom = first // 2, top // 2, zoom - 1
    return holes


def frame_moved(source, crs, place, area):
    """Se la FAA spostasse la cornice, appena dentro il ritaglio a ovest o a sud ci sarebbe il margine bianco."""
    west, south, east, north = area
    inset, white = 1 / 60, source.min(0) >= 252
    for line in ([(west + inset, v) for v in np.linspace(south + 0.2, north - 0.2, 400)], [(v, south + inset) for v in np.linspace(west + 0.2, east - 0.2, 400)]):
        xs, ys = transform(4326, crs, [p[0] for p in line], [p[1] for p in line])
        columns, rows = ((np.array(xs) - place.c) / place.a).astype(int), ((np.array(ys) - place.f) / place.e).astype(int)
        if white[rows.clip(0, white.shape[0] - 1), columns.clip(0, white.shape[1] - 1)].mean() > 0.6: return True
    return False


def convert(sheet, files, edition, folder):
    begin = time.time()
    store = Store(path := os.path.join(folder, sheet["id"] + ".mbtiles"))
    zoom = None
    for part in sheet["parts"]:
        file = next(f for f in files if os.path.basename(f) == part["file"])
        raster = rasterio.open(file)
        table = np.array([raster.colormap(1)[i][:3] for i in range(256)], "uint8")
        source = np.moveaxis(table[raster.read(1)], 2, 0)
        zoom = zoom or zoom_for(sheet, abs(raster.transform.a))
        clips = [part["polygon"]] if "polygon" in part else [[(w, s), (e, s), (e, n), (w, n)] for w, s, e, n in part["areas"]]
        if len(part.get("areas", [])) == 1 and frame_moved(source, raster.crs, raster.transform, part["areas"][0]):
            raise SystemExit(f"{sheet['id']}: la cornice non è dove dovrebbe")
        for clip in clips:
            holes = draw(store, source, raster.crs, raster.transform, clip, zoom)
            if holes > 0.002: raise SystemExit(f"{sheet['id']}: il ritaglio esce dal foglio per {holes:.1%}")
    areas = boxes(sheet)
    limits = [min(a[0] for a in areas), min(a[1] for a in areas), max(a[2] for a in areas), max(a[3] for a in areas)]
    count = store.finish(dict(name=f"FAA Sectional {sheet['name']}", version=edition, format="webp", minzoom=str(LOWEST), maxzoom=str(zoom),
                              bounds=",".join(map(str, limits)), attribution="FAA Aeronautical Information Services. For study only, not for navigation."))
    entry = dict(id=sheet["id"], name=sheet["name"], size=os.path.getsize(path), areas=[dict(west=a[0], south=a[1], east=a[2], north=a[3]) for a in areas])
    json.dump(entry, open(os.path.join(folder, sheet["id"] + ".json"), "w"))
    print(sheet["id"], f"zoom {zoom}, {count} tessere, {entry['size'] / 1e6:.1f} MB, {time.time() - begin:.0f} s", flush=True)


if __name__ == "__main__":
    edition, shard, shards = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs("out", exist_ok=True)
    for sheet in json.load(open(os.path.join(HERE, "sheets.json")))[shard::shards]:
        convert(sheet, fetch(edition, sheet["id"], "work"), edition, "out")
        shutil.rmtree("work")
