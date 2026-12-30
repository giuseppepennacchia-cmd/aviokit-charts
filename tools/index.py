"""Unisce le schede dei fogli convertiti in index.json, tenendo le edizioni ancora valide già pubblicate."""
import datetime, glob, json, os, sys

edition, folder, old, target = sys.argv[1:5]
here = os.path.dirname(os.path.abspath(__file__))
expected = {s["id"] for s in json.load(open(os.path.join(here, "sheets.json")))}
sheets = sorted((json.load(open(f)) for f in glob.glob(os.path.join(folder, "*.json"))), key=lambda s: s["id"])
missing = expected ^ {s["id"] for s in sheets}
if missing: raise SystemExit(f"Fogli mancanti o in più: {sorted(missing)}")
for sheet in sheets:
    if os.path.getsize(os.path.join(folder, sheet["id"] + ".mbtiles")) != sheet["size"]: raise SystemExit(f"{sheet['id']}: peso diverso")
stamp = lambda day: f"{day}T09:01:00Z"
start = datetime.date.fromisoformat(edition)
now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
editions = [e for e in (json.load(open(old))["editions"] if os.path.exists(old) else []) if e["end"] > now and e["id"] != edition]
editions.append(dict(id=edition, start=stamp(start), end=stamp(start + datetime.timedelta(days=56)), sheets=sheets))
editions.sort(key=lambda e: e["id"])
json.dump(dict(editions=editions), open(target, "w"), separators=(",", ":"))
print([(e["id"], len(e["sheets"]), round(sum(s["size"] for s in e["sheets"]) / 1e6)) for e in editions])
