#!/usr/bin/env python3
"""Build a compact static snapshot from the MIMIT public CSV exports."""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

PRICE_URL = "https://www.mimit.gov.it/images/exportCSV/prezzo_alle_8.csv"
STATION_URL = "https://www.mimit.gov.it/images/exportCSV/anagrafica_impianti_attivi.csv"


def key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.strip().lower())


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "CarburantiApp/1.0 (MIMIT open data)"})
    with urllib.request.urlopen(request, timeout=90) as response:
        if response.status != 200:
            raise RuntimeError(f"Download non riuscito: {url} (HTTP {response.status})")
        payload = response.read()
    if not payload or len(payload) < 100:
        raise RuntimeError(f"File vuoto o troppo piccolo: {url}")
    return payload


def read_csv(payload: bytes) -> list[dict[str, str]]:
    text = None
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = payload.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise RuntimeError("Codifica CSV non riconosciuta")
    lines = text.splitlines()
    header_index = None
    delimiter = None
    for index, line in enumerate(lines[:12]):
        choices = [(line.count(candidate), candidate) for candidate in ("|", ";", ",", "\t")]
        count, candidate = max(choices)
        if count >= 2:
            header_index, delimiter = index, candidate
            break
    if header_index is None or delimiter is None:
        raise RuntimeError("Intestazione CSV non individuata")
    reader = csv.DictReader(lines[header_index:], delimiter=delimiter)
    parsed_rows = []
    for row in reader:
        normalized = {}
        for column, value in row.items():
            # DictReader assegna le colonne in eccesso alla chiave None.
            # Alcuni export possono avere delimitatori finali o campi aggiuntivi.
            if column is None:
                continue
            if isinstance(value, list):
                value = delimiter.join(value)
            normalized[key(column)] = (value or "").strip().strip('"')
        parsed_rows.append(normalized)
    return parsed_rows


def pick(row: dict[str, str], *names: str) -> str:
    for name in names:
        value = row.get(key(name), "")
        if value:
            return value
    return ""


def number(value: str) -> float | None:
    try:
        parsed = float(value.strip().replace(",", "."))
        return parsed if parsed > 0 else None
    except (ValueError, AttributeError):
        return None


def is_self(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "si", "sì", "self", "fai-da-te"}


def date_order(value: str) -> datetime:
    value = value.strip()
    for pattern in ("%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(value, pattern)
            return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
        except ValueError:
            continue
    return datetime.min.replace(tzinfo=timezone.utc)


def build(price_bytes: bytes, station_bytes: bytes) -> dict:
    station_rows = read_csv(station_bytes)
    price_rows = read_csv(price_bytes)
    # Temporary check of the station reported during the field test. It shows
    # whether the MIMIT source has the row and whether its coordinates are blank.
    diagnostic_ids = set()
    for row in station_rows:
        name = pick(row, "NomeImpianto", "nomeImpianto", "nome")
        address = pick(row, "Indirizzo", "indirizzo")
        municipality = pick(row, "Comune", "comune")
        searchable = " ".join((name, address, municipality, pick(row, "Gestore", "gestore"))).lower()
        if any(term in searchable for term in ("iperoil", "spend oil", "trotta car", "zagarolo", "prenestina nuova")):
            station_id = pick(row, "idImpianto", "id_impianto", "id").strip()
            diagnostic_ids.add(station_id)
            if station_id == "60432":
                print("RIGA RAW 60432:", repr(row))
            print("DIAGNOSTICA IMPIANTO MIMIT:", station_id, name, "|", address, "|", municipality,
                  "| lat=", pick(row, "Latitudine", "latitudine", "lat"),
                  "lon=", pick(row, "Longitudine", "longitudine", "lon", "lng"))
    for row in price_rows:
        station_id = pick(row, "idImpianto", "id_impianto", "id").strip()
        if station_id in diagnostic_ids:
            print("DIAGNOSTICA PREZZO MIMIT:", station_id,
                  pick(row, "DescCarburante", "descCarburante", "Carburante", "carburante", "prodotto"),
                  pick(row, "Prezzo", "prezzo"), pick(row, "dtComu", "dataComunicazione", "data_comunicazione"))
    stations: dict[str, dict] = {}
    for row in station_rows:
        station_id = pick(row, "idImpianto", "id_impianto", "id").strip()
        lat = number(pick(row, "Latitudine", "latitudine", "lat"))
        lon = number(pick(row, "Longitudine", "longitudine", "lon", "lng"))
        if not station_id or lat is None or lon is None:
            continue
        stations[station_id] = {
            "id": station_id,
            "name": pick(row, "NomeImpianto", "nomeImpianto", "nome") or "Impianto senza nome",
            "brand": pick(row, "Bandiera", "bandiera", "brand") or "Indipendente",
            "manager": pick(row, "Gestore", "gestore"),
            "address": pick(row, "Indirizzo", "indirizzo"),
            "municipality": pick(row, "Comune", "comune"),
            "province": pick(row, "Provincia", "provincia"),
            "region": pick(row, "Regione", "regione"),
            "lat": lat,
            "lng": lon,
            "updatedAt": "",
            "fuels": [],
        }
    matched_prices = 0
    for row in price_rows:
        station_id = pick(row, "idImpianto", "id_impianto", "id").strip()
        station = stations.get(station_id)
        price = number(pick(row, "Prezzo", "prezzo"))
        fuel = pick(row, "DescCarburante", "descCarburante", "Carburante", "carburante", "prodotto")
        if not station or price is None or not fuel:
            continue
        communication = pick(row, "dtComu", "dataComunicazione", "data_comunicazione", "insertDate")
        station["fuels"].append({
            "name": fuel,
            "fuelId": pick(row, "idCarburante", "id_carburante", "idCarb", "idProdotto"),
            "price": price,
            "self": is_self(pick(row, "isSelf", "self", "is_self", "modalita")),
            "updatedAt": communication,
        })
        if communication and date_order(communication) > date_order(station["updatedAt"]):
            station["updatedAt"] = communication
        matched_prices += 1
    stations = {sid: s for sid, s in stations.items() if s["fuels"]}
    if not stations or not matched_prices:
        raise RuntimeError("Nessun impianto/prezzo riconosciuto: il formato MIMIT potrebbe essere cambiato")
    return {
        "meta": {
            "source": "MIMIT - Osservaprezzi Carburanti",
            "snapshotFile": "prezzo_alle_8.csv",
            "downloadedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "snapshotLabel": "Prezzi in vigore alle 08:00 secondo il file MIMIT",
            "stationCount": len(stations),
            "priceCount": matched_prices,
        },
        "stations": list(stations.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="site/data")
    args = parser.parse_args()
    try:
        payload = build(download(PRICE_URL), download(STATION_URL))
        output = Path(args.output)
        output.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        (output / "carburanti.json").write_bytes(raw)
        with (output / "carburanti.json.gz").open("wb") as compressed:
            with gzip.GzipFile(fileobj=compressed, mode="wb", compresslevel=9, mtime=0) as target:
                target.write(raw)
        print(f"Snapshot creato: {payload['meta']['stationCount']} impianti, {payload['meta']['priceCount']} prezzi, {len(raw)} byte JSON")
    except Exception as exc:
        print(f"ERRORE aggiornamento MIMIT: {exc}", file=sys.stderr)
        raise


if __name__ == "__main__":
    main()
