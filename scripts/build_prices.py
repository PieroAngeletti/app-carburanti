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
from zoneinfo import ZoneInfo

PRICE_URL = "https://www.mimit.gov.it/images/exportCSV/prezzo_alle_8.csv"
STATION_URL = "https://www.mimit.gov.it/images/exportCSV/anagrafica_impianti_attivi.csv"
AVERAGE_URL = "https://www.mimit.gov.it/images/stories/carburanti/MediaRegionaleStradale.csv"
PROVINCE_REGION = {}
for region, codes in {
    "Lazio": "FR LT RI RM VT",
    "Abruzzo": "AQ CH PE TE",
    "Basilicata": "MT PZ",
    "Bolzano": "BZ",
    "Calabria": "CS CZ KR RC VV",
    "Campania": "AV BN CE NA SA",
    "Emilia Romagna": "BO FC FE MO PC PR RA RE RN",
    "Friuli Venezia Giulia": "GO PN TS UD",
    "Liguria": "GE IM SP SV",
    "Lombardia": "BG BS CO CR LC LO MB MI MN PV SO VA",
    "Marche": "AN AP FM MC PU",
    "Molise": "CB IS",
    "Piemonte": "AL AT BI CN NO TO VB VC",
    "Puglia": "BA BR BT FG LE TA",
    "Sardegna": "CA CI NU OG OR OT SS SU VS",
    "Sicilia": "AG CL CT EN ME PA RG SR TP",
    "Toscana": "AR FI GR LI LU MS PI PO PT SI",
    "Trento": "TN",
    "Umbria": "PG TR",
    "Valle d Aosta": "AO",
    "Veneto": "BL PD RO TV VE VI VR",
}.items():
    for province_code in codes.split():
        PROVINCE_REGION[province_code] = region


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
                normalized["__extra__"] = value if isinstance(value, list) else [value]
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


def station_coordinates(row: dict[str, str]) -> tuple[float | None, float | None]:
    lat = number(pick(row, "Latitudine", "latitudine", "lat"))
    lon = number(pick(row, "Longitudine", "longitudine", "lon", "lng"))
    if lat is not None and lon is not None and 35 <= lat <= 48 and 6 <= lon <= 19:
        return lat, lon

    # A few MIMIT rows contain an unescaped "|" in a text field. DictReader
    # then shifts the remaining values and places the real longitude in the
    # overflow columns. Recover only high precision coordinate-looking values.
    values = []
    for value in row.values():
        values.extend(value if isinstance(value, list) else [value])
    candidates = []
    for index, value in enumerate(values):
        raw = str(value or "").strip()
        parsed = number(raw)
        decimals = re.search(r"[.,](\d+)$", raw)
        if parsed is not None and decimals and len(decimals.group(1)) >= 4:
            candidates.append((index, parsed))
    pairs = []
    for lat_index, candidate_lat in candidates:
        if not 35 <= candidate_lat <= 48:
            continue
        for lon_index, candidate_lon in candidates:
            if lon_index <= lat_index or not 6 <= candidate_lon <= 19:
                continue
            pairs.append((abs(lat_index - 8) + abs(lon_index - 9), candidate_lat, candidate_lon))
    if pairs:
        _, recovered_lat, recovered_lon = min(pairs)
        return recovered_lat, recovered_lon
    return None, None


def is_self(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "si", "sì", "self", "fai-da-te"}


def date_order(value: str) -> datetime:
    """Compare MIMIT communication times, including Italian dates with seconds."""
    value = value.strip()
    for pattern in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, pattern).replace(tzinfo=ZoneInfo("Europe/Rome")).astimezone(timezone.utc)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=ZoneInfo("Europe/Rome"))
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)


def build(price_bytes: bytes, station_bytes: bytes, average_bytes: bytes) -> dict:
    station_rows = read_csv(station_bytes)
    price_rows = read_csv(price_bytes)
    average_rows = read_csv(average_bytes)
    average_prices = []
    for row in average_rows:
        region = pick(row, "Regione", "Area", "Territorio", "NomeRegione")
        fuel = pick(row, "Tipologia", "Carburante", "Tipo carburante")
        mode = pick(row, "Erogazione", "Modalita", "Modalità")
        price = number(pick(row, "Prezzo medio", "PrezzoMedio", "Prezzo"))
        if region and fuel and mode and price is not None:
            average_prices.append({
                "region": region.strip(),
                "fuel": fuel.strip(),
                "mode": mode.strip().upper(),
                "price": price,
            })
    if not average_prices:
        raise RuntimeError("Prezzi medi regionali MIMIT non riconosciuti: il formato CSV potrebbe essere cambiato")
    stations: dict[str, dict] = {}
    for row in station_rows:
        station_id = pick(row, "idImpianto", "id_impianto", "id").strip()
        lat, lon = station_coordinates(row)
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
            "region": pick(row, "Regione", "regione") or PROVINCE_REGION.get(pick(row, "Provincia", "provincia").strip().upper(), ""),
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
            "averageDownloadedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
        "stations": list(stations.values()),
        "averagePrices": average_prices,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="site/data")
    args = parser.parse_args()
    try:
        payload = build(download(PRICE_URL), download(STATION_URL), download(AVERAGE_URL))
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
