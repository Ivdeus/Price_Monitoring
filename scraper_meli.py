import csv
import json
import os
import re
import time
from datetime import datetime
from urllib.parse import quote

from bs4 import BeautifulSoup
from curl_cffi import requests

HOY = datetime.now().strftime("%Y-%m-%d")

CATEGORIES_CONFIG = {
    "REF": {
        "csv": "historico_neveras.csv",
        "json": "data_dashboard.json",
        "cap_col": "litros",
        "queries": ["nevera-no-frost", "nevecon"],
        "default_tech": "No Frost",
        "min_price": 450000,
    },
    "WM": {
        "csv": "historico_lavadoras.csv",
        "json": "data_dashboard_wm.json",
        "cap_col": "kg",
        "queries": ["lavadora", "lavadora-secadora"],
        "default_tech": "Carga Superior",
        "min_price": 350000,
    },
    "HOME_CARE": {
        "csv": "historico_home_care.csv",
        "json": "data_dashboard_home_care.json",
        "cap_col": "capacidad",
        "queries": ["aspiradora", "robot-aspirador", "hidrolavadora"],
        "default_tech": "Cuidado del Hogar",
        "min_price": 60000,
    },
    "KITCHEN": {
        "csv": "historico_kitchen.csv",
        "json": "data_dashboard_kitchen.json",
        "cap_col": "capacidad",
        "queries": ["freidora-de-aire", "licuadora", "cafetera"],
        "default_tech": "Freidora de Aire",
        "min_price": 50000,
    },
    "PERSONAL_CARE": {
        "csv": "historico_personal_care.csv",
        "json": "data_dashboard_personal_care.json",
        "cap_col": "capacidad",
        "queries": ["secador-cabello", "afeitadora-electrica", "plancha-cabello"],
        "default_tech": "Cuidado Personal",
        "min_price": 40000,
    },
}

HEADERS_HTML = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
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


def inferir_marca(nombre):
    marcas_conocidas = [
        "Samsung", "LG", "Whirlpool", "Mabe", "Haceb", "Challenger", "Kalley",
        "Electrolux", "Bosch", "Philips", "Oster", "Imusa", "Black+Decker",
        "Karcher", "Remington", "Wahl", "Braun", "Xiaomi", "Ninja", "Tefal",
    ]
    nl = str(nombre or "").lower()
    for m in marcas_conocidas:
        if m.lower() in nl:
            return m
    return "Generica"


def scrape_meli(session, cat, cfg):
    rows = []
    seen = set()
    for q in cfg["queries"]:
        for offset in (1, 51):
            suffix = "" if offset == 1 else f"_Desde_{offset}"
            url = f"https://listado.mercadolibre.com.co/{quote(q)}{suffix}"
            try:
                resp = session.get(url, headers=HEADERS_HTML, impersonate="chrome124", timeout=25)
                if resp.status_code != 200:
                    print(f"[MELI][{cat}] HTTP {resp.status_code} para '{q}' (offset {offset})")
                    break

                soup = BeautifulSoup(resp.text, "html.parser")
                cards = soup.select("li.ui-search-layout__item, div.ui-search-result__wrapper")
                if not cards:
                    break

                nuevos = 0
                for card in cards:
                    link = card.select_one("a[href*='MCO']")
                    href = link.get("href", "") if link else ""
                    m_sku = re.search(r"(MCO-?\d{6,})", href)
                    sku = m_sku.group(1).replace("-", "") if m_sku else ""
                    if not sku or sku in seen:
                        continue

                    title_el = card.select_one("h2, h3, a.poly-component__title")
                    nombre = title_el.get_text(" ", strip=True) if title_el else ""
                    if not nombre:
                        continue

                    price_el = card.select_one(".andes-money-amount__fraction")
                    p_oferta = limpiar_numero(price_el.get_text(strip=True)) if price_el else 0
                    if p_oferta < cfg["min_price"]:
                        continue

                    prev_el = card.select_one("s .andes-money-amount__fraction")
                    p_lista = limpiar_numero(prev_el.get_text(strip=True)) if prev_el else p_oferta

                    seller_el = card.select_one(".poly-component__seller, .ui-search-official-store-label")
                    seller_name = seller_el.get_text(" ", strip=True) if seller_el else "Mercado Libre"
                    tipo_v = "Directo (1P)" if "tienda oficial" in seller_name.lower() else "Marketplace (3P)"

                    seen.add(sku)
                    nuevos += 1
                    rows.append({
                        "fecha": HOY,
                        "retailer": "Mercado Libre",
                        "marca": inferir_marca(nombre),
                        "sku": sku,
                        "nombre": nombre,
                        "cap": extraer_capacidad(nombre, cat),
                        "tecnologia": inferir_tecnologia(nombre, cat, cfg["default_tech"]),
                        "precio_lista": max(p_lista, p_oferta),
                        "precio_oferta": p_oferta,
                        "tipo_vendedor": tipo_v,
                        "vendedor": seller_name,
                    })

                if nuevos == 0:
                    break
                time.sleep(0.8)
            except Exception as e:
                print(f"[MELI][{cat}] Error en '{q}': {e}")
                break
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
