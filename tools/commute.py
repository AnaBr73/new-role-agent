"""Find which towns are within N minutes' drive of an office.

Uses free public services: Photon / OpenStreetMap Nominatim (geocoding) and the OSRM demo
server (driving times, free-flow traffic). No API key needed.

    python tools/commute.py --office "Schlieren, Switzerland" \
        --towns output/run/02_towns_to_check.json --max-minutes 40 \
        --out output/run/02_commute_zone.json
"""
import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = {"User-Agent": "new-role-sourcing-agent/1.0 (demo)"}
CACHE = Path(__file__).parent / ".cache" / "geocode_v2.json"
SUSPICIOUS_KM = 90  # a town listed as "near the office" but this far away was probably geocoded to the wrong place


def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def load_cache():
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def geocode(place, cache):
    """Town-centre point. Photon returns the town's 'place' node (its centre), which is
    better for routing than Nominatim's municipality centroid (e.g. Zug's lies on a hill)."""
    if place in cache:
        return cache[place]
    hit = None
    try:
        q = urllib.parse.urlencode({"q": place, "limit": 1, "layer": "city"})
        feats = get_json(f"https://photon.komoot.io/api/?{q}").get("features", [])
        if feats:
            lon, lat = feats[0]["geometry"]["coordinates"]
            hit = {"lat": lat, "lon": lon, "via": "photon"}
    except Exception:
        pass
    if not hit:  # fallback: Nominatim (usage policy: max 1 request per second)
        time.sleep(1.1)
        q = urllib.parse.urlencode({"q": place, "format": "json", "limit": 1})
        res = get_json(f"https://nominatim.openstreetmap.org/search?{q}")
        if res:
            hit = {"lat": float(res[0]["lat"]), "lon": float(res[0]["lon"]), "via": "nominatim"}
    cache[place] = hit
    return hit


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--office", required=True)
    ap.add_argument("--towns", required=True, help="JSON file: list of 'Town, Country' strings")
    ap.add_argument("--max-minutes", type=float, default=40)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    towns = json.loads(Path(a.towns).read_text(encoding="utf-8"))
    cache = load_cache()
    office = geocode(a.office, cache)
    if not office:
        sys.exit(f"Could not geocode office: {a.office}")

    points, names, failed = [], [], []
    for t in towns:
        g = geocode(t, cache)
        if g:
            points.append(g)
            names.append(t)
        else:
            failed.append(t)
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")

    coords = ";".join(f"{p['lon']},{p['lat']}" for p in [office] + points)
    table = get_json(
        f"https://router.project-osrm.org/table/v1/driving/{coords}"
        "?sources=0&annotations=duration,distance"
    )
    durs, dists = table["durations"][0][1:], table["distances"][0][1:]

    rows = []
    for name, d, km in zip(names, durs, dists):
        if d is None:
            failed.append(name)
            continue
        row = {"town": name, "minutes": round(d / 60), "km": round(km / 1000, 1)}
        if row["km"] > SUSPICIOUS_KM:
            row["warning"] = "far away - probably the wrong town; add canton/postcode and re-run"
        rows.append(row)
    rows.sort(key=lambda r: r["minutes"])
    within = [r for r in rows if r["minutes"] <= a.max_minutes]
    outside = [r for r in rows if r["minutes"] > a.max_minutes]

    result = {
        "office": a.office, "office_coords": office, "max_minutes": a.max_minutes,
        "method": "Driving time by car, free-flow traffic (OpenStreetMap: Photon geocoding + OSRM routing)",
        "within": within, "outside": outside, "not_found": failed,
    }
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Office: {a.office}  |  limit: {a.max_minutes:.0f} min by car")
    for r in within:
        print(f"  IN   {r['minutes']:>3} min  {r['km']:>5} km  {r['town']}")
    for r in outside:
        flag = "  <-- CHECK: " + r["warning"] if r.get("warning") else ""
        print(f"  out  {r['minutes']:>3} min  {r['km']:>5} km  {r['town']}{flag}")
    if failed:
        print("  not found:", ", ".join(failed))
    print(f"{len(within)} of {len(rows)} towns are within {a.max_minutes:.0f} minutes.")


if __name__ == "__main__":
    main()
