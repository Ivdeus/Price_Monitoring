import csv
import json
import os
import re
import time
from datetime import datetime
from urllib.parse import quote

from curl_cffi import requests

HOY = datetime.now().strftime("%Y-%m-%d")

CATEGORIES_CONFIG = {
    "REF": {
        "csv": "historico_neveras.csv",
        "json": "data_dashboard.json",
        "cap_col": "litros",
        "queries": ["nevera no frost", "nevecon"],
        "default_tech": "No Frost",
        "min_price": 450000,
    },
    "WM": {
        "csv": "historico_lavadoras.csv",
        "json": "data_dashboard_wm.json",
        "cap_col": "kg",
        "queries": ["lavadora", "lavadora secadora"],
        "default_tech": "Carga Superior",
        "min_price": 350000,
    },
    "HOME_CARE": {
        "csv": "historico_home_care.csv",
        "json": "data_dashboard_home_care.json",
        "cap_col": "capacidad",
        "queries": ["aspiradora", "robot aspirador", "hidrolavadora"],
        "default_tech": "Cuidado del Hogar",
        "min_price": 60000,
    },
    "KITCHEN": {
        "csv": "historico_kitchen.csv",
        "json": "data_dashboard_kitchen.json",
        "cap_col": "capacidad",
        "queries": ["freidora de aire", "licuadora", "cafetera"],
        "default_tech": "Freidora de Aire",
        "min_price": 50000,
    },
    "PERSONAL_CARE": {
        "csv": "historico_personal_care.csv",
        "json": "data_dashboard_personal_care.json",
        "cap_col": "capacidad",
        "queries": ["secador cabello", "afeitadora electrica", "plancha cabello"],
        "default_tech": "Cuidado Personal",
        "min_price": 40000,
    },
}

HEADERS_DEFAULT = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-CO,es;q=0.9,en;q=0.8",
}


def limpiar_numero(val):
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        return int(round(val)) if val > 0 else 0
    s = re.sub(r"[^\d]", "", str(val).strip())
    return int(s) if s else 0


def extraer_capacidad(nombre, cat):
    txt = str(nombre or "").lower()
    if cat == "REF":
        m = re.search(r"(\d{2,3})\s*(?:l|lt|lts|litro|litros)\b", txt)
        if m:
            v = int(m.group(1))
            if 60 <= v <= 900:
                return v
    elif cat == "WM":
        m = re.search(r"(\d{1,2}(?:[.,]\d)?)\s*(?:kg|kilos?)\b", txt)
        if m:
            v = float(m.group(1).replace(",", "."))
            if 3 <= v <= 35:
                return int(round(v))
        m_lb = re.search(r"(\d{2})\s*(?:lb|lbs|libras?)\b", txt)
        if m_lb:
            v = round(int(m_lb.group(1)) * 0.453592)
            if 3 <= v <= 35:
                return v
    elif cat == "KITCHEN":
        m = re.search(r"(\d{1,2}(?:[.,]\d)?)\s*(?:l|lt|lts|litros?)\b", txt)
        if m:
            v = float(m.group(1).replace(",", "."))
            if 0.5 <= v <= 120:
                return v
    else:
        m = re.search(r"(\d{3,4})\s*(?:w|watts?)\b", txt)
        if m:
            v = int(m.group(1))
            if 100 <= v <= 5000:
                return v
    return 1


def inferir_tecnologia(nombre, cat, default_tech):
    txt = str(nombre or "").lower()
    if cat == "REF":
        if "nevec" in txt or "side by side" in txt or "french door" in txt:
            return "Nevecón"
        if "no frost" in txt or "inverter" in txt:
            return "No Frost"
        return "Convencional"
    if cat == "WM":
        if "torre" in txt or "centro de lavado" in txt:
            return "Torre / Centro Lavado"
        if "lavadora secadora" in txt or "lavasecadora" in txt or "lava seca" in txt:
            return "Lavadora-Secadora"
        if "secadora" in txt:
            return "Secadora"
        if "semiautom" in txt or "doble tina" in txt:
            return "Semiautomática"
        if "frontal" in txt:
            return "Carga Frontal"
        return "Carga Superior"
    return default_tech


def scrape_meli(session, cat, cfg):
    rows = []
    seen = set()
    for q in cfg["queries"]:
        url = f"https://api.mercadolibre.com/sites/MCO/search?q={quote(q)}&limit=50"
        try:
            resp = session.get(url, headers=HEADERS_DEFAULT, impersonate="chrome124", timeout=25)
            if resp.status_code != 200:
                print(f"[MELI][{cat}] HTTP {resp.status_code} para '{q}'")
                continue
            results = resp.json().get("results") or []
            for item in results:
                sku = str(item.get("id", "")).strip()
                if not sku or sku in seen:
                    continue
                nombre = str(item.get("title", "")).strip()
                p_oferta = limpiar_numero(item.get("price"))
                p_lista = limpiar_numero(item.get("original_price")) or p_oferta
                if p_oferta < cfg["min_price"]:
                    continue

                marca = "Generica"
                for attr in item.get("attributes") or []:
                    if attr.get("id") == "BRAND" and attr.get("value_name"):
                        marca = str(attr["value_name"]).strip()
                        break

                seller_obj = item.get("seller") or {}
                seller_name = str(seller_obj.get("nickname") or "Mercado Libre").strip()
                tipo_v = "Directo (1P)" if item.get("official_store_id") else "Marketplace (3P)"

                seen.add(sku)
                rows.append({
                    "fecha": HOY,
                    "retailer": "Mercado Libre",
                    "marca": marca,
                    "sku": sku,
                    "nombre": nombre,
                    "cap": extraer_capacidad(nombre, cat),
                    "tecnologia": inferir_tecnologia(nombre, cat, cfg["default_tech"]),
                    "precio_lista": max(p_lista, p_oferta),
                    "precio_oferta": p_oferta,
                    "tipo_vendedor": tipo_v,
                    "vendedor": seller_name,
                })
            time.sleep(0.6)
        except Exception as e:
            print(f"[MELI][{cat}] Error en '{q}': {e}")
    return rows


def merge_into_csv(csv_path, cap_col, new_rows):
    if not new_rows:
        return 0
    existing = []
    fieldnames = []
    if os.path.exists(csv_path):
        with open(csv_path, "r", encoding="utf-8-sig", errors="replace") as f:
            reader = csv.DictReader(f)
            fieldnames = [h.replace("\ufeff", "").strip() for h in (reader.fieldnames or [])]
            for r in reader:
                existing.append({k.replace("\ufeff", "").strip(): v for k, v in r.items() if k})

    if not fieldnames:
        fieldnames = [
            "fecha", "retailer", "marca", "sku", "nombre",
            cap_col, "tecnologia", "precio_lista", "precio_oferta",
            "tipo_vendedor", "vendedor",
        ]

    index = {}
    for r in existing:
        key = (str(r.get("fecha", "")).strip()[:10], str(r.get("retailer", "")).strip(), str(r.get("sku", "")).strip())
        index[key] = r

    added = 0
    for nr in new_rows:
        row = {col: "" for col in fieldnames}
        row["fecha"] = nr["fecha"]
        row["retailer"] = nr["retailer"]
        row["marca"] = nr["marca"]
        row["sku"] = nr["sku"]
        row["nombre"] = nr["nombre"]
        row["tecnologia"] = nr["tecnologia"]
        row["precio_lista"] = nr["precio_lista"]
        row["precio_oferta"] = nr["precio_oferta"]
        row["tipo_vendedor"] = nr["tipo_vendedor"]
        row["vendedor"] = nr["vendedor"]
        if "capacidad" in row:
            row["capacidad"] = nr["cap"]
        if cap_col in row:
            row[cap_col] = nr["cap"]
        if "carga" in row and cap_col == "kg":
            row["carga"] = nr["tecnologia"]

        key = (row["fecha"], row["retailer"], row["sku"])
        if key not in index:
            added += 1
        index[key] = row

    final_rows = sorted(
        index.values(),
        key=lambda x: (str(x.get("fecha", "")), str(x.get("retailer", "")), str(x.get("sku", ""))),
    )

    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(final_rows)

    return added


def merge_into_json(json_path, cap_col, new_rows):
    if not new_rows or not os.path.exists(json_path):
        return
    with open(json_path, "r", encoding="utf-8-sig") as f:
        data = json.loads(f.read().replace(": NaN", ": null"))

    hoy_list = data.get("precios_hoy") or []
    index = {(str(r.get("retailer", "")).strip(), str(r.get("sku", "")).strip()): r for r in hoy_list}

    for nr in new_rows:
        item = {
            "fecha": nr["fecha"],
            "retailer": nr["retailer"],
            "marca": nr["marca"],
            "sku": nr["sku"],
            "nombre": nr["nombre"],
            cap_col: nr["cap"],
            "capacidad": nr["cap"],
            "tecnologia": nr["tecnologia"],
            "precio_lista": nr["precio_lista"],
            "precio_oferta": nr["precio_oferta"],
            "tipo_vendedor": nr["tipo_vendedor"],
            "vendedor": nr["vendedor"],
        }
        index[(item["retailer"], item["sku"])] = item

    data["precios_hoy"] = list(index.values())
    data["ultima_actualizacion"] = HOY

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def main():
    session = requests.Session()
    print(f"=== Scraper Mercado Libre ({HOY}) ===")
    for cat, cfg in CATEGORIES_CONFIG.items():
        meli_rows = scrape_meli(session, cat, cfg)
        added = merge_into_csv(cfg["csv"], cfg["cap_col"], meli_rows)
        merge_into_json(cfg["json"], cfg["cap_col"], meli_rows)
        print(f"[{cat}] MELI: {len(meli_rows)} | Nuevos en {cfg['csv']}: {added}")


if __name__ == "__main__":
    main()
