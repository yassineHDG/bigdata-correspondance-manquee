"""Acquire missing METAR archives for verified origin stations."""

import csv
import gzip
from http.client import HTTPException
import json
import shutil
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from urllib.request import urlopen

IEM = "https://mesonet.agron.iastate.edu"
STATION_INDEX = f"{IEM}/geojson/network/AZOS.geojson"
NOAA_INDEX = "https://aviationweather.gov/data/cache/stations.cache.json.gz"


def download(url, path):
    if path.is_file():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            temporary = Path(temp.name)
            try:
                with urlopen(url, timeout=90) as response:
                    shutil.copyfileobj(response, temp)
                    expected_size = response.headers.get("Content-Length")
                    if expected_size and temp.tell() != int(expected_size):
                        raise OSError(f"Incomplete download: {url}")
            except (OSError, HTTPException):
                temp.close()
                temporary.unlink()
                if attempt == 2:
                    raise
                time.sleep(2 ** (attempt + 1))
                continue
        temporary.replace(path)
        return


def verified_stations(origins, root, year):
    catalog = root / "metadata/AZOS.geojson"
    noaa = root / "metadata/stations.cache.json.gz"
    download(STATION_INDEX, catalog)
    download(NOAA_INDEX, noaa)
    historical = set()
    aliases = {}
    for feature in json.loads(catalog.read_text(encoding="utf-8"))["features"]:
        props = feature["properties"]
        begin, end = props["archive_begin"], props["archive_end"]
        if begin and begin < f"{year + 1}-01-01" and (not end or end >= f"{year}-01-01"):
            area = props["state"] if props["country"] == "US" else props["country"]
            station = props["sid"]
            historical.add((station, area))
            former_id = props["attributes"].get("WAS")
            if former_id:
                aliases.setdefault((former_id, area), set()).add(station)
    with gzip.open(noaa, "rt", encoding="utf-8") as handle:
        for station in json.load(handle):
            code, icao = station.get("iataId"), station.get("icaoId")
            area = station.get("state") or station.get("country")
            if code and icao and (icao, area) in historical:
                aliases.setdefault((code, area), set()).add(icao)

    mapping = {}
    missing = []
    for code, area in sorted(origins):
        candidates = {code} if (code, area) in historical else aliases.get((code, area), set())
        if len(candidates) == 1:
            mapping[code] = candidates.pop()
        else:
            missing.append(f"{code} ({area})")
    return mapping, missing


def metar_inventory(path, year):
    """Count source rows and check their station and UTC year without altering them."""
    stations = set()
    count = 0
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.DictReader(handle)
        if not {"station", "valid", "metar"}.issubset(rows.fieldnames or []):
            raise ValueError(f"Invalid IEM CSV: {path}")
        for row in rows:
            if not row["station"] or not row["valid"].startswith(f"{year}-") or None in row:
                raise ValueError(f"Invalid IEM row in {path}")
            stations.add(row["station"])
            count += 1
    return stations, count


def acquire_metar(origins, root, year, hubs):
    initial = root / "asos.csv"
    existing, count = metar_inventory(initial, year)
    if existing != set(hubs):
        raise ValueError(f"Unexpected set of hub stations in {initial}: {existing}")
    mapping, unverified = verified_stations(origins, root, year)
    remaining = set(mapping.values()) - existing
    files = {initial: count}
    without_observations = []
    archive_root = root / str(year)
    for path in sorted(archive_root.glob("*/asos.csv")):
        requested = set(path.parent.name.split("-"))
        if not requested.issubset(remaining):
            raise ValueError(f"Overlapping or out-of-scope METAR archive: {path}")
        present, count = metar_inventory(path, year)
        if not present.issubset(requested):
            raise ValueError(f"Unexpected IEM stations in {path}: {present - requested}")
        without_observations.extend(sorted(requested - present))
        remaining.difference_update(requested)
        files[path] = count
    missing_stations = sorted(remaining)
    for start in range(0, len(missing_stations), 16):
        stations = missing_stations[start : start + 16]
        path = archive_root / "-".join(stations) / "asos.csv"
        query = urlencode({
            "station": ",".join(stations), "data": "all",
            "sts": f"{year}-01-01T00:00:00Z", "ets": f"{year + 1}-01-01T00:00:00Z",
            "tz": "UTC", "format": "onlycomma", "report_type": "3,4", "direct": "yes",
        })
        if not path.is_file():
            time.sleep(1.1)  # IEM publishes a one-second per-IP request limit.
        download(f"{IEM}/cgi-bin/request/asos.py?{query}&data=metar", path)
        present, count = metar_inventory(path, year)
        if not present.issubset(stations):
            raise ValueError(f"Unexpected IEM stations in {path}: {present - set(stations)}")
        without_observations.extend(sorted(set(stations) - present))
        files[path] = count
        print(f"METAR {path.parent.name}: {count} observations", flush=True)
    return files, mapping, unverified, without_observations