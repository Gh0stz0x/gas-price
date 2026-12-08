#!/usr/bin/python3
# -*- coding: utf-8 -*-

"""
align_osm.py
Scarica tutti i distributori di carburante (amenity=fuel) in Italia da OpenStreetMap
(Overpass API) e riallinea le coordinate imprecise dell'anagrafica MIMIT
usando una ricerca spaziale (KD-Tree / Haversine) + verifica del marchio (brand).

Produce un file JSON (es. osm_aligned.json) da passare a it.py con --osm-map.
"""

import csv
import io
import json
import math
import os
import re
from difflib import SequenceMatcher

import click
import requests

URL_ANAGRAFICA = "https://www.mimit.gov.it/images/exportCSV/anagrafica_impianti_attivi.csv"
OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

# Query Overpass: tutti i nodi, way e relation amenity=fuel dentro i confini amministrativi dell'Italia
OVERPASS_QUERY = """
[out:json][timeout:180];
area["ISO3166-1"="IT"][admin_level=2]->.italy;
(
  node["amenity"="fuel"](area.italy);
  way["amenity"="fuel"](area.italy);
  relation["amenity"="fuel"](area.italy);
);
out center tags;
"""

# Normalizzazione dei nomi dei marchi più comuni tra MIMIT e OpenStreetMap
BRAND_ALIASES = {
    "agip": "eni",
    "agip eni": "eni",
    "eni station": "eni",
    "esso italiana": "esso",
    "q8": "kuwait",
    "q8 easy": "kuwait",
    "kuwait petroleum italia": "kuwait",
    "ip": "api",
    "ip matic": "api",
    "api-ip": "api",
    "totalerg": "total",
    "tamoil italia": "tamoil",
    "repsol italia": "repsol",
    "pompe bianche": "indipendente",
    "no logo": "indipendente",
}


def normalize_brand(raw_brand):
    if not raw_brand:
        return ""
    b = re.sub(r"[^a-z0-9\s]", " ", raw_brand.lower()).strip()
    b = re.sub(r"\s+", " ", b)
    return BRAND_ALIASES.get(b, b)


def brands_match(mimit_brand, osm_tags):
    """Verifica se il marchio MIMIT è compatibile con i tag brand/operator/name di OSM."""
    b_mimit = normalize_brand(mimit_brand)
    if not b_mimit or b_mimit in ("unknown", "indipendente"):
        return False

    candidates = [
        osm_tags.get("brand", ""),
        osm_tags.get("operator", ""),
        osm_tags.get("name", ""),
    ]
    for cand in candidates:
        b_osm = normalize_brand(cand)
        if not b_osm:
            continue
        if b_mimit in b_osm or b_osm in b_mimit:
            return True
        if SequenceMatcher(None, b_mimit, b_osm).ratio() >= 0.78:
            return True
    return False


def haversine_m(lat1, lon1, lat2, lon2):
    """Distanza in metri tra due coordinate WGS84."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def fetch_osm_stations(cache_path=None):
    """Scarica i distributori da Overpass API (o li legge da cache locale)."""
    if cache_path and os.path.exists(cache_path):
        print(f"Carico dati OpenStreetMap dalla cache locale: {cache_path}")
        with open(cache_path, "r", encoding="utf-8") as f:
            raw_data = json.load(f)
    else:
        raw_data = None
        last_err = None
        for endpoint in OVERPASS_ENDPOINTS:
            try:
                print(f"Scarico distributori italiani da Overpass API ({endpoint})...")
                resp = requests.post(endpoint, data={"data": OVERPASS_QUERY}, timeout=210)
                resp.raise_for_status()
                raw_data = resp.json()
                break
            except Exception as e:
                print(f"Errore su {endpoint}: {e}")
                last_err = e

        if raw_data is None:
            raise RuntimeError(f"Impossibile scaricare dati da Overpass API: {last_err}")

        if cache_path:
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(raw_data, f)
            print(f"Cache OSM salvata in: {cache_path}")

    osm_stations = []
    for el in raw_data.get("elements", []):
        if "lat" in el and "lon" in el:
            lat, lon = float(el["lat"]), float(el["lon"])
        elif "center" in el:
            lat, lon = float(el["center"]["lat"]), float(el["center"]["lon"])
        else:
            continue
        osm_stations.append({
            "osm_id": f"{el.get('type', 'n')}/{el.get('id')}",
            "lat": lat,
            "lon": lon,
            "tags": el.get("tags", {}),
        })

    print(f"Distributori estratti da OpenStreetMap: {len(osm_stations)}")
    return osm_stations


def load_mimit_stations(stations_source):
    """Legge l'anagrafica MIMIT con il parser posizionale robusto."""
    if os.path.exists(stations_source):
        raw_fp = open(stations_source, "rb")
        text_stream = io.TextIOWrapper(raw_fp, encoding="utf-8", errors="replace", newline="")
    else:
        resp = requests.get(stations_source, stream=True, timeout=30)
        resp.raise_for_status()
        resp.raw.decode_content = True
        text_stream = io.TextIOWrapper(resp.raw, encoding="utf-8", errors="replace", newline="")

    delim = "|"
    for _ in range(5):
        line = text_stream.readline()
        if not line:
            break
        if "idImpianto" in line:
            delim = "|" if "|" in line else ";"
            break

    reader = csv.reader(text_stream, delimiter=delim, quoting=csv.QUOTE_NONE)
    mimit_list = []
    try:
        for row in reader:
            if len(row) < 5:
                continue
            sid = row[0].strip()
            if not sid:
                continue
            try:
                lat = float(row[-2].replace(",", "."))
                lon = float(row[-1].replace(",", "."))
            except ValueError:
                continue
            if lat == 0 or lon == 0:
                continue
            brand = row[2].strip() if len(row) > 2 else ""
            mimit_list.append({"id": sid, "lat": lat, "lon": lon, "brand": brand})
    finally:
        text_stream.close()

    print(f"Impianti MIMIT con coordinate valide: {len(mimit_list)}")
    return mimit_list


def build_spatial_grid(osm_stations, cell_deg=0.02):
    """
    Indicizza i punti OSM in una griglia spaziale (0.02 gradi ~ 2.2 km)
    per rendere la ricerca veloce senza dipendenze esterne (scipy/numpy).
    """
    grid = {}
    for idx, st in enumerate(osm_stations):
        gx = int(math.floor(st["lat"] / cell_deg))
        gy = int(math.floor(st["lon"] / cell_deg))
        grid.setdefault((gx, gy), []).append(idx)
    return grid, cell_deg


def find_best_osm_match(mimit_st, osm_stations, grid, cell_deg, max_dist_any, max_dist_brand):
    gx0 = int(math.floor(mimit_st["lat"] / cell_deg))
    gy0 = int(math.floor(mimit_st["lon"] / cell_deg))

    best_brand_candidate = None
    best_brand_dist = float("inf")

    best_any_candidate = None
    best_any_dist = float("inf")

    # Controlla la cella corrente e le 8 adiacenti (~4.4 x 6.6 km di finestra)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for idx in grid.get((gx0 + dx, gy0 + dy), ()):
                osm_st = osm_stations[idx]
                d = haversine_m(mimit_st["lat"], mimit_st["lon"], osm_st["lat"], osm_st["lon"])

                if d <= max_dist_brand and brands_match(mimit_st["brand"], osm_st["tags"]):
                    if d < best_brand_dist:
                        best_brand_dist = d
                        best_brand_candidate = (osm_st, d, "brand+dist")

                if d <= max_dist_any and d < best_any_dist:
                    best_any_dist = d
                    best_any_candidate = (osm_st, d, "dist_only")

    # Priorità 1: stesso marchio entro max_dist_brand (es. 600 m, utile quando MIMIT punta al centro paese)
    if best_brand_candidate is not None:
        return best_brand_candidate
    # Priorità 2: distributore più vicino entro max_dist_any (es. 120 m, per correggere lo scarto strada/piazzale)
    return best_any_candidate


@click.command()
@click.option("-s", "stations_in", default=None, help="CSV anagrafica MIMIT locale (default: scarica online)")
@click.option("-o", "out_json", default="osm_aligned.json", help="File JSON di output con le coordinate corrette")
@click.option("--osm-cache", default="osm_fuel_italy.json", help="Cache locale della risposta Overpass API")
@click.option("--max-dist-any", default=120.0, show_default=True,
              help="Raggio massimo (m) per aggancio solo per vicinanza (senza conferma marchio)")
@click.option("--max-dist-brand", default=600.0, show_default=True,
              help="Raggio massimo (m) per aggancio se il marchio (brand) corrisponde")
def main(stations_in, out_json, osm_cache, max_dist_any, max_dist_brand):
    osm_stations = fetch_osm_stations(cache_path=osm_cache)
    mimit_stations = load_mimit_stations(stations_in if stations_in else URL_ANAGRAFICA)

    grid, cell_deg = build_spatial_grid(osm_stations)
    aligned = {}
    stats = {"brand+dist": 0, "dist_only": 0, "unmatched": 0}

    for st in mimit_stations:
        match = find_best_osm_match(st, osm_stations, grid, cell_deg, max_dist_any, max_dist_brand)
        if match:
            osm_st, dist_m, method = match
            aligned[st["id"]] = {
                "lat": round(osm_st["lat"], 7),
                "lon": round(osm_st["lon"], 7),
                "osm_id": osm_st["osm_id"],
                "shift_m": round(dist_m, 1),
                "method": method,
            }
            stats[method] += 1
        else:
            stats["unmatched"] += 1

    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(aligned, f, indent=2)

    print(f"\nRiallineamento completato -> {out_json}")
    print(f"  Agganciati con conferma marchio (<= {max_dist_brand} m): {stats['brand+dist']}")
    print(f"  Agganciati per stretta vicinanza (<= {max_dist_any} m):  {stats['dist_only']}")
    print(f"  Non agganciati (mantenuta coord. MIMIT):             {stats['unmatched']}")


if __name__ == "__main__":
    main()
