"""Decide quale edizione convertire: quella in vigore o la prossima, se la FAA l'ha già pubblicata e manca nell'elenco."""
import datetime, json, os, sys, urllib.request
from faa import url

FIRST, LENGTH = datetime.date(2026, 12, 24), 56


def dates(today):
    current = FIRST + datetime.timedelta(days=(today - FIRST).days // LENGTH * LENGTH)
    return [current, current + datetime.timedelta(days=LENGTH)]


def is_out(edition):
    try:
        with urllib.request.urlopen(urllib.request.Request(url(edition, "Omaha"), method="HEAD", headers={"User-Agent": "aviokit-charts"}), timeout=60) as answer:
            return answer.status == 200
    except urllib.error.HTTPError as error:
        if error.code == 404: return False
        raise


if __name__ == "__main__":
    published = {e["id"] for e in json.load(open(sys.argv[1]))["editions"]} if os.path.exists(sys.argv[1]) else set()
    wanted = next((str(d) for d in dates(datetime.datetime.now(datetime.timezone.utc).date()) if str(d) not in published and is_out(str(d))), "")
    print("Da convertire:", wanted or "nulla", file=sys.stderr)
    print(f"edition={wanted}")
