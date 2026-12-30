"""Scarica i fogli pubblicati come farebbe l'app, controlla che si aprano e disegna le unioni tra fogli vicini."""
import io, json, math, os, sqlite3, sys, urllib.request
from PIL import Image

SITE = "https://github.com/giuseppepennacchia-cmd/aviokit-charts/releases/"
edition, shard, shards = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
# Un punto a cavallo di due o più fogli.
SEAMS = [("omaha-chicago", 42.0, -93.0), ("denver-las-vegas", 38.0, -111.0), ("four-corners", 40.0, -97.0), ("washington-new-york", 40.0, -76.0),
         ("anchorage-seward", 61.0, -148.0), ("phoenix-los-angeles", 33.5, -115.5), ("hawaii", 21.3, -157.9), ("guam", 13.5, 144.8), ("samoa", -14.2, -170.2), ("aleutians", 51.9, 178.0),
         ("el-paso-albuquerque", 32.0, -106.0), ("seattle-klamath", 44.55, -121.0)]


def get(address):
    with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "aviokit-charts"}), timeout=300) as answer: return answer.read()


index = json.loads(get(SITE + "latest/download/index.json"))
sheets = sorted(next(e for e in index["editions"] if e["id"] == edition)["sheets"], key=lambda s: s["id"])
os.makedirs("out", exist_ok=True)
os.makedirs("work", exist_ok=True)


def open_sheet(sheet):
    path = f"work/{sheet['id']}.mbtiles"
    if not os.path.exists(path):
        data = get(f"{SITE}download/{edition}/{sheet['id']}.mbtiles")
        assert len(data) == sheet["size"], sheet["id"]
        open(path, "wb").write(data)
    base = sqlite3.connect(path)
    assert base.execute("pragma integrity_check").fetchone()[0] == "ok", sheet["id"]
    assert dict(base.execute("select name, value from metadata"))["version"] == edition, sheet["id"]
    return base


for sheet in sheets[shard::shards]:
    base = open_sheet(sheet)
    print(sheet["id"], f"{sheet['size'] / 1e6:.1f} MB", base.execute("select min(zoom_level), max(zoom_level), count(*) from tiles").fetchone(), flush=True)

for name, latitude, longitude in SEAMS[shard::shards]:
    near = [s for s in sheets if any(a["west"] - 0.1 <= longitude <= a["east"] + 0.1 and a["south"] - 0.1 <= latitude <= a["north"] + 0.1 for a in s["areas"])]
    bases = [open_sheet(s) for s in near]
    zoom = min(b.execute("select max(zoom_level) from tiles").fetchone()[0] for b in bases)
    for level in (zoom, zoom - 3):
        count = 2 ** level
        column = int((longitude / 360 + 0.5) * count - 0.5) - 0
        row = int((1 - math.asinh(math.tan(math.radians(latitude))) / math.pi) / 2 * count - 0.5)
        picture = Image.new("RGBA", (768, 768), (255, 0, 255, 255))
        for base in bases:
            for i in range(2):
                for j in range(2):
                    found = base.execute("select tile_data from tiles where zoom_level=? and tile_column=? and tile_row=?", (level, column + i, count - 1 - row - j)).fetchone()
                    if found:
                        piece = Image.open(io.BytesIO(found[0])).convert("RGBA")
                        picture.alpha_composite(piece, (i * 384, j * 384))
        picture.convert("RGB").save(f"out/seam-{name}-{level}.jpg", quality=80)
    print(name, [s["id"] for s in near], flush=True)
