#!/usr/bin/python3
# -*- coding: utf-8 -*-

import csv
import html
import io
import json
import os
from datetime import datetime
from itertools import groupby

import click
import requests

import writer

URL_ANAGRAFICA = "https://www.mimit.gov.it/images/exportCSV/anagrafica_impianti_attivi.csv"
URL_PREZZI = "https://www.mimit.gov.it/images/exportCSV/prezzo_alle_8.csv"
SOURCE_LABEL = "Mimit"


# ---------------------------------------------------------------------------
# Utility & Parsing robusto
# ---------------------------------------------------------------------------

def clean_filename(name):
    return "".join([c if c.isalnum() else "_" for c in name]).lower()


def get_kml_color(subcategory):
    mapping = {
        "Benzina": "green",
        "Benzina Speciale": "cyan",
        "Gasolio": "yellow",
        "Gasolio Speciale": "orange",
        "GPL": "blue",
        "Metano / GNL": "white",
        "HVO": "orange",
        "Idrogeno": "purple",
        "Elettrico": "red",
    }
    return mapping.get(subcategory, "yellow")


def open_mimit_stream(source_path_or_url):
    """
    Apre un file locale o scarica da URL in streaming, saltando la riga
    di commento iniziale e l'header, usando quoting=csv.QUOTE_NONE per
    evitare rotture dovute a virgolette o caratteri '|' sporchi nei nomi.
    """
    if os.path.exists(source_path_or_url):
        raw_fp = open(source_path_or_url, "rb")
        text_stream = io.TextIOWrapper(raw_fp, encoding="utf-8", errors="replace", newline="")
    else:
        resp = requests.get(source_path_or_url, stream=True, timeout=30)
        resp.raise_for_status()
        resp.raw.decode_content = True
        text_stream = io.TextIOWrapper(resp.raw, encoding="utf-8", errors="replace", newline="")

    # Cerca la riga header contenente "idImpianto" nelle prime 5 righe
    delim = "|"
    for _ in range(5):
        line = text_stream.readline()
        if not line:
            break
        if "idImpianto" in line:
            delim = "|" if "|" in line else ";"
            break

    reader = csv.reader(text_stream, delimiter=delim, quoting=csv.QUOTE_NONE)
    return text_stream, reader


def load_osm_corrections(osm_map_path):
    """Carica la mappa di correzione {idImpianto: {"lat": ..., "lon": ...}} generata da align_osm.py."""
    if not osm_map_path:
        return {}
    if not os.path.exists(osm_map_path):
        raise click.ClickException(f"File mappa OSM non trovato: {osm_map_path}")
    with open(osm_map_path, "r", encoding="utf-8") as f:
        return json.load(f)


def read_stations(stations_source, osm_corrections=None):
    """
    Legge l'anagrafica MIMIT in modo posizionale sicuro:
    - row[0]  -> idImpianto
    - row[2]  -> Bandiera (se disponibile)
    - row[-2] -> Latitudine
    - row[-1] -> Longitudine
    Se presente osm_corrections, sostituisce le coordinate con quelle riallineate a OSM.
    """
    osm_corrections = osm_corrections or {}
    stream, rows = open_mimit_stream(stations_source)
    stations = {}
    corrected_count = 0

    try:
        for row in rows:
            if len(row) < 5:
                continue
            station_id = row[0].strip()
            if not station_id:
                continue

            # Se abbiamo la coordinata corretta da OpenStreetMap, usiamo quella
            if station_id in osm_corrections:
                lat = float(osm_corrections[station_id]["lat"])
                lon = float(osm_corrections[station_id]["lon"])
                corrected_count += 1
            else:
                try:
                    lat = float(row[-2].replace(",", "."))
                    lon = float(row[-1].replace(",", "."))
                except (ValueError, IndexError):
                    continue

            if lat == 0 or lon == 0:
                continue

            brand = row[2].strip() if len(row) > 2 and row[2].strip() else "Unknown"
            stations[station_id] = {
                "lat": lat,
                "lon": lon,
                "brand": brand,
            }
    finally:
        stream.close()

    return stations, corrected_count


def parse_dt_iso(raw_date):
    try:
        dt = datetime.strptime(raw_date.strip(), "%d/%m/%Y %H:%M:%S")
        return dt.isoformat() + "Z"
    except (ValueError, AttributeError):
        return ""


def iter_deduplicated_stations(prices_source, stations):
    """
    Legge i prezzi in streaming, li raggruppa per idImpianto (il CSV MIMIT è
    ordinato per idImpianto) e per ciascuna sottocategoria di carburante
    deduplica Self e Servito mantenendo il prezzo migliore, ma conservando
    entrambi i prezzi nella descrizione.
    """
    stream, rows = open_mimit_stream(prices_source)
    stats = {"processed": 0, "skipped": 0}

    try:
        valid_rows = (r for r in rows if len(r) >= 5)
        for station_id, station_rows in groupby(valid_rows, key=lambda r: r[0].strip()):
            info = stations.get(station_id)
            if info is None:
                continue

            grouped_fuels = {}

            for row in station_rows:
                fuel_raw = row[1].strip()
                price_str = row[2].strip().replace(",", ".")
                is_self = row[3].strip() == "1"
                raw_date = row[4].strip()

                try:
                    price_val = float(price_str)
                except ValueError:
                    stats["skipped"] += 1
                    continue

                # Controllo plausibilità prezzo (0.01 - 5.00 EUR)
                if not (0.01 <= price_val <= 5.00):
                    stats["skipped"] += 1
                    continue

                subcat = writer.normalize_fuel(fuel_raw)
                dt_iso = parse_dt_iso(raw_date)
                mode_label = "Self" if is_self else "Servito"

                entry = grouped_fuels.get(subcat)
                if entry is None:
                    grouped_fuels[subcat] = {
                        "best_price": price_val,
                        "best_raw": f"{price_val:.3f}",
                        "best_mode": mode_label,
                        "self_price": f"{price_val:.3f}" if is_self else None,
                        "serv_price": f"{price_val:.3f}" if not is_self else None,
                        "fuel_raw": fuel_raw,
                        "dt_iso": dt_iso,
                    }
                else:
                    if is_self:
                        if entry["self_price"] is None or price_val < float(entry["self_price"]):
                            entry["self_price"] = f"{price_val:.3f}"
                    else:
                        if entry["serv_price"] is None or price_val < float(entry["serv_price"]):
                            entry["serv_price"] = f"{price_val:.3f}"

                    if price_val < entry["best_price"]:
                        entry["best_price"] = price_val
                        entry["best_raw"] = f"{price_val:.3f}"
                        entry["best_mode"] = mode_label
                        entry["fuel_raw"] = fuel_raw
                        if dt_iso:
                            entry["dt_iso"] = dt_iso

            brand_esc = html.escape(info["brand"])
            for subcat, data in grouped_fuels.items():
                label = html.escape(f"{data['best_raw']} - {data['fuel_raw']} ({info['brand']})")
                desc_parts = [f"Brand: {brand_esc}", f"Migliore: {data['best_mode']}"]
                if data["self_price"]:
                    desc_parts.append(f"Self: {data['self_price']} €")
                if data["serv_price"]:
                    desc_parts.append(f"Servito: {data['serv_price']} €")
                description = html.escape(" | ".join(desc_parts))

                stats["processed"] += 1
                yield {
                    "lat": info["lat"],
                    "lon": info["lon"],
                    "label": label,
                    "description": description,
                    "subcategory": subcat,
                    "dt_iso": data["dt_iso"],
                }
    finally:
        stream.close()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.command()
@click.option("-s", "stations_in", default=None, help="CSV anagrafica locale (default: scarica online)")
@click.option("-p", "-i", "prices_in", default=None, help="CSV prezzi locale (default: scarica online)")
@click.option("-m", "--osm-map", "osm_map", default=None, help="JSON coordinate riallineate da align_osm.py")
@click.option("-o", "out", default=".", help="Directory di output")
@click.option(
    "-f", "fmt", default=None,
    type=click.Choice(["kml", "gpx", "gpx-multi"], case_sensitive=False),
    help="Formato output: kml | gpx | gpx-multi"
)
def main(stations_in, prices_in, osm_map, out, fmt):
    if fmt is None:
        fmt = click.prompt(
            "Formato di output",
            type=click.Choice(["kml", "gpx", "gpx-multi"], case_sensitive=False),
            default="gpx-multi"
        )

    osm_corrections = load_osm_corrections(osm_map)
    if osm_corrections:
        print(f"Caricate {len(osm_corrections)} correzioni coordinate OpenStreetMap.")

    stations_src = stations_in if stations_in else URL_ANAGRAFICA
    prices_src = prices_in if prices_in else URL_PREZZI

    print("Caricamento anagrafica impianti...")
    stations, corrected = read_stations(stations_src, osm_corrections)
    print(f"Impianti validi: {len(stations)} (coordinate riallineate da OSM: {corrected})")

    os.makedirs(out, exist_ok=True)
    fmt_lower = fmt.lower()
    records = iter_deduplicated_stations(prices_src, stations)

    if fmt_lower == "gpx-multi":
        print("Generazione GPX Multi-file (un file per macro-categoria)...")
        with writer.GpxMultiWriter(out, SOURCE_LABEL) as gpx_multi:
            count = 0
            for item in records:
                gpx_multi.writeStation(
                    item["label"], item["dt_iso"], item["lon"], item["lat"],
                    item["description"], item["subcategory"]
                )
                count += 1
            files_written = gpx_multi.close()

        print(f"Completato! Waypoint deduplicati scritti: {count}")
        for fname, wp_count in sorted(files_written, key=lambda x: -x[1]):
            print(f"  {fname} ({wp_count} waypoint)")

    elif fmt_lower == "gpx":
        print("Generazione GPX singolo con gruppi OsmAnd...")
        gpx_path = os.path.join(out, "italy_carburanti.gpx")
        with writer.GpxWriter(gpx_path, "Italy - Carburanti", SOURCE_LABEL) as gpx:
            count = 0
            for item in records:
                gpx.writeStation(
                    item["label"], item["dt_iso"], item["lon"], item["lat"],
                    item["description"], item["subcategory"]
                )
                count += 1
        print(f"Completato! File: {gpx_path} ({count} waypoint)")

    else:
        print("Generazione KML (un file per sottocategoria)...")
        writers = {}
        count = 0
        try:
            for item in records:
                subcat = item["subcategory"]
                if subcat not in writers:
                    fname = f"{clean_filename(subcat)}.kml"
                    color = get_kml_color(subcat)
                    writers[subcat] = writer.KmlWriter(
                        os.path.join(out, fname), f"Italy - {subcat}", SOURCE_LABEL, color
                    )
                writers[subcat].writeStation(
                    item["label"], item["dt_iso"], item["lon"], item["lat"], item["description"]
                )
                count += 1
        finally:
            for w in writers.values():
                w.close()
        print(f"Completato! Creati {len(writers)} file KML ({count} waypoint).")


if __name__ == "__main__":
    main()