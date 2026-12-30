"""Scarica i fogli dal sito della FAA."""
import datetime, os, time, urllib.request, zipfile

NAMES = """Albuquerque Anchorage Atlanta Bethel Billings Brownsville Cape_Lisburne Charlotte Cheyenne Chicago Cincinnati Cold_Bay
Dallas-Ft_Worth Dawson Denver Detroit Dutch_Harbor El_Paso Fairbanks Great_Falls Green_Bay Halifax Hawaiian_Islands Houston Jacksonville
Juneau Kansas_City Ketchikan Klamath_Falls Kodiak Lake_Huron Las_Vegas Los_Angeles McGrath Memphis Miami Montreal New_Orleans New_York
Nome Omaha Phoenix Point_Barrow St_Louis Salt_Lake_City San_Antonio San_Francisco Seattle Seward Twin_Cities Washington
Western_Aleutian_Islands Wichita""".split()


def url(edition, name):
    day = datetime.date.fromisoformat(edition)
    return f"https://aeronav.faa.gov/visual/{day:%m-%d-%Y}/sectional-files/{name}.zip"


def fetch(edition, name, folder):
    """Scarica un foglio e restituisce i suoi GeoTIFF."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name + ".zip")
    for attempt in range(4):
        try:
            request = urllib.request.Request(url(edition, name), headers={"User-Agent": "aviokit-charts"})
            with urllib.request.urlopen(request, timeout=120) as source, open(path, "wb") as target:
                while block := source.read(1 << 20):
                    target.write(block)
            archive = zipfile.ZipFile(path)
            if archive.testzip() is None:
                break
        except Exception as error:
            print(name, "tentativo", attempt + 1, error, flush=True)
            time.sleep(15 * (attempt + 1))
    else:
        raise SystemExit(f"{name}: non scaricato")
    found = []
    for item in archive.namelist():
        if item.lower().endswith((".tif", ".htm")):
            target = os.path.join(folder, os.path.basename(item))
            with archive.open(item) as source, open(target, "wb") as out:
                out.write(source.read())
            if target.lower().endswith(".tif"):
                found.append(target)
    os.remove(path)
    return found
