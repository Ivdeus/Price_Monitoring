import csv
import json
import os
import re
import time
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

from curl_cffi import requests

AHORA_BOG = datetime.now(ZoneInfo("America/Bogota"))
HOY = AHORA_BOG.strftime("%Y-%m-%d")

CATEGORIES_CONFIG = {
    "REF": {
        "csv": "historico_neveras.csv",
        "json": "data_dashboard.json",
        "cap_col": "litros",
        "easy_queries": ["nevera", "nevecon"],
        "homecenter_urls": [
            "https://www.homecenter.com.co/homecenter-co/category/cat10850/neveras-y-nevecones"
        ],
        "homecenter_queries": [],
        "default_tech": "No Frost",
        "min_price": 450000,
    },
    "WM": {
        "csv": "historico_lavadoras.csv",
        "json": "data_dashboard_wm.json",
        "cap_col": "kg",
        "easy_queries": ["lavadora", "secadora ropa"],
        "homecenter_urls": [
            "https://www.homecenter.com.co/homecenter-co/category/cat40494643/lavado-secado-y-planchado/"
        ],
        "homecenter_queries": [],
        "default_tech": "Carga Superior",
        "min_price": 350000,
        "exclude_words": ["plancha", "vaporizador", "mesa de planchar", "tendedero", "canasta", "funda", "repuesto"],
    },
    "HOME_CARE": {
        "csv": "historico_home_care.csv",
        "json": "data_dashboard_home_care.json",
        "cap_col": "capacidad",
        "easy_queries": ["aspiradora", "hidrolavadora", "plancha vapor"],
        "homecenter_urls": [],
        "homecenter_queries": ["aspiradora", "hidrolavadora", "robot aspirador"],
        "default_tech": "Cuidado del Hogar",
        "min_price": 60000,
    },
    "KITCHEN": {
        "csv": "historico_kitchen.csv",
        "json": "data_dashboard_kitchen.json",
        "cap_col": "capacidad",
        "easy_queries": ["freidora aire", "licuadora", "cafetera", "microondas"],
        "homecenter_urls": [],
        "homecenter_queries": ["freidora de aire", "licuadora", "cafetera", "microondas"],
        "default_tech": "Freidora de Aire",
        "min_price": 50000,
    },
    "PERSONAL_CARE": {
        "csv": "historico_personal_care.csv",
        "json": "data_dashboard_personal_care.json",
        "cap_col": "capacidad",
        "easy_queries": ["secador cabello", "plancha cabello", "afeitadora"],
        "homecenter_urls": [],
        "homecenter_queries": ["secador cabello", "afeitadora"],
        "default_tech": "Cuidado Personal",
        "min_price": 40000,
    },
    "TV": {
        "csv": "historico_tv.csv",
        "json": "data_dashboard_tv.json",
        "cap_col": "capacidad",
        "easy_queries": ["televisor", "smart tv"],
        "homecenter_urls": [],
        "homecenter_queries": ["televisor", "smart tv"],
        "default_tech": "4K UHD",
        "min_price": 350000,
        "exclude_words": [
            "mesa para tv", "mesa de tv", "mesa tv", "panel de tv", "panel para tv",
            "mueble", "rack", "soporte", "control remoto", "pedestal", "brazo",
            "base ", "cable", "antena", "decodificador", "chromecast", "fire tv",
            "roku", "tv box", "funda", "forro", "protector", "limpiador",
            "proyector", "smartwatch", "reloj", "barra de sonido", "soundbar",
            "torre de sonido", "parlante"
        ],
    },
    "AUDIO": {
        "csv": "historico_audio.csv",
        "json": "data_dashboard_audio.json",
        "cap_col": "capacidad",
        "easy_queries": ["barra de sonido", "parlante", "torre de sonido", "minicomponente"],
        "homecenter_urls": [],
        "homecenter_queries": ["barra de sonido", "torre de sonido", "parlante"],
        "default_tech": "Parlante / Altavoz",
        "min_price": 200000,
        "exclude_words": [
            "televisor", "smart tv", "audifonos", "audífonos", "diadema", "earbuds",
            "microfono", "micrófono", "cable ", "soporte", "base ", "funda", "forro",
            "estuche", "protector", "control remoto", "bateria", "batería", "cargador",
            "adaptador", "radio reloj"
        ],
    },
    "GAMING": {
        "csv": "historico_gaming.csv",
        "json": "data_dashboard_gaming.json",
        "cap_col": "capacidad",
        "easy_queries": ["consola", "playstation", "xbox", "monitor gamer", "audifonos gamer", "control gamer"],
        "homecenter_urls": [],
        "homecenter_queries": ["consola", "monitor gamer", "audifonos gamer", "control ps5"],
        "default_tech": "Consolas",
        "min_price": 50000,
        "exclude_words": [
            "funda", "forro", "estuche", "case ", "carcasa", "skin", "sticker",
            "protector de pantalla", "protectores de pantalla", "vidrio templado", "mica ",
            "cable ", "adaptador", "soporte", "stand ", "brazo ", "silla", "escritorio", "mesa ",
            "control remoto", "control para tv", "control universal", "alfombrilla",
            "mousepad", "teclado", "mouse ", "webcam", "micrófono", "microfono",
            "televisor", "smart tv", "repuesto",
            "banana boat", "sun pro", "protector solar", "bloqueador", "locion", "loción",
            "fps50", "fps 50", "control brillo", "citofono", "citófono", "tripode", "trípode",
            "multitoma", "supresor de picos", "powerbank", "power bank", "bateria extraible",
            "batería extraíble", "bateria externa", "batería externa", "videojuego ",
            "juegos clasicos", "juegos clásicos", "mini consola", "miniconsola",
            "remastered", "far cry", "immortals fenyx", "paw patrol", "big buck hunter",
            "brick games", "parlante", "parlantes"
        ],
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


def limpiar_sku(val):
    s = str(val or "").strip()
    return re.sub(r"\.0$", "", s)


def es_excluido(nombre, cfg):
    excl = cfg.get("exclude_words") or []
    if not excl:
        return False
    nl = str(nombre or "").lower()
    return any(w in nl for w in excl)


def es_estacion_carga(txt):
    return any(k in txt for k in [
        "estacion de carga", "estación de carga", "base de carga", "base cargadora",
        "base cargador", "dock de carga", "cargador para control", "cargador de controles",
        "estación cargadora", "estacion cargadora", "charging station", "charging dock"
    ])


def es_consola_principal(txt):
    if re.search(r"\b(consola|steam deck|rog ally|legion go)\b", txt):
        if not re.search(r"\b(para|compatible con)\s+(la\s+)?consola\b", txt):
            return True
    if any(k in txt for k in ["ps5 slim", "ps5 digital", "ps5 pro", "playstation 5", "xbox series x", "xbox series s", "nintendo switch oled", "nintendo switch lite", "nintendo switch 2"]):
        if not re.search(r"\b(para|compatible con)\s+(ps5|playstation|xbox|nintendo|switch)\b", txt):
            return True
    return False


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
    elif cat == "TV":
        m_in = re.search(r'(\d{2,3})(?:[.,]\d+)?\s*(?:"|\'\'|″|pulgadas\b|pulg\b|in\b)', txt)
        if m_in:
            v = int(m_in.group(1))
            if 24 <= v <= 105:
                return v
        m_tv_num = re.search(r"(?:televisor|smart tv|tv)\s+(?:[a-z0-9]+\s+){0,2}(\d{2,3})\b", txt)
        if m_tv_num:
            v = int(m_tv_num.group(1))
            if 24 <= v <= 105:
                return v
    elif cat == "AUDIO":
        m_w = re.search(r"(\d{2,4})\s*(?:w\b|watts\b|vatios\b|rms\b)", txt)
        if m_w:
            v = int(m_w.group(1))
            if 40 <= v <= 3500:
                return v
    elif cat == "GAMING":
        if "monitor" in txt:
            m_in = re.search(r'(\d{2})(?:[.,]\d)?\s*(?:"|\'\'|″|pulgadas\b|pulg\b|in\b)', txt)
            if m_in:
                v = int(m_in.group(1))
                if 21 <= v <= 49:
                    return v
        return 1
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
    if cat == "TV":
        if "oled" in txt:
            return "OLED"
        if any(k in txt for k in ["mini led", "miniled", "qned", "neo qled"]):
            return "Mini LED / QNED"
        if any(k in txt for k in ["qled", "uled"]):
            return "QLED"
        if any(k in txt for k in ["4k", "uhd", "ultra hd", "nanocell", "crystal"]):
            return "4K UHD"
        return "HD / FHD"
    if cat == "AUDIO":
        if any(k in txt for k in ["barra de sonido", "soundbar"]):
            return "Barra de Sonido"
        if any(k in txt for k in ["torre de sonido", "partybox", "xboom", "bafle", "baffle"]):
            return "Torre / Party Speaker"
        if any(k in txt for k in ["teatro en casa", "minicomponente", "equipo de sonido", "subwoofer"]):
            return "Teatro / Minicomponente"
        return "Parlante / Altavoz"
    if cat == "GAMING":
        if es_consola_principal(txt):
            return "Consolas"
        if any(k in txt for k in ["audifono", "audífono", "diadema", "headset", "auricular"]):
            return "Audífonos"
        if es_estacion_carga(txt):
            return "Estaciones de Carga"
        if any(k in txt for k in ["control ", "mando ", "gamepad", "dualsense", "dualshock", "joy con", "joy-con", "joystick"]):
            return "Controles"
        if "monitor" in txt:
            return "Monitores"
        return None
    return default_tech


def buscar_resultados_next_data(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "results" and isinstance(v, list) and v and isinstance(v[0], dict):
                if any(x in v[0] for x in ("skuId", "productId", "displayName", "prices")):
                    return v
        for v in obj.values():
            found = buscar_resultados_next_data(v)
            if found:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = buscar_resultados_next_data(item)
            if found:
                return found
    return []


def scrape_easy(session, cat, cfg):
    rows = []
    seen = set()
    for q in cfg["easy_queries"]:
        for start in (0, 50, 100):
            end = start + 49
            url = f"https://www.easy.com.co/api/catalog_system/pub/products/search/{quote(q)}?_from={start}&_to={end}"
            try:
                resp = session.get(url, headers=HEADERS_DEFAULT, impersonate="chrome124", timeout=25)
                if resp.status_code not in (200, 206):
                    print(f"[Easy][{cat}] HTTP {resp.status_code} para '{q}' ({start}-{end})")
                    continue
                data = resp.json()
                if not isinstance(data, list) or not data:
                    break
                for prod in data:
                    sku = limpiar_sku(prod.get("productId", ""))
                    if not sku or sku in seen:
                        continue
                    nombre = str(prod.get("productName", "")).strip()
                    if es_excluido(nombre, cfg):
                        continue
                    if cat == "GAMING" and re.search(r"\b\d{2,4}\s*juegos\b", nombre.lower()):
                        continue
                    tech = inferir_tecnologia(nombre, cat, cfg["default_tech"])
                    if tech is None:
                        continue
                    marca = str(prod.get("brand", "Generica")).strip() or "Generica"
                    items = prod.get("items") or []
                    if not items:
                        continue
                    sellers = items[0].get("sellers") or []
                    if not sellers:
                        continue
                    seller_info = sellers[0]
                    offer = seller_info.get("commertialOffer") or {}
                    p_oferta = limpiar_numero(offer.get("Price"))
                    p_lista = limpiar_numero(offer.get("ListPrice")) or p_oferta
                    if p_oferta < cfg["min_price"]:
                        continue
                    seller_name = str(seller_info.get("sellerName") or "Easy").strip()
                    tipo_v = "Directo (1P)" if "easy" in seller_name.lower() else "Marketplace (3P)"
                    seen.add(sku)
                    rows.append({
                        "fecha": HOY,
                        "retailer": "Easy",
                        "marca": marca,
                        "sku": sku,
                        "nombre": nombre,
                        "cap": extraer_capacidad(nombre, cat),
                        "tecnologia": tech,
                        "precio_lista": max(p_lista, p_oferta),
                        "precio_oferta": p_oferta,
                        "tipo_vendedor": tipo_v,
                        "vendedor": seller_name,
                    })
                time.sleep(0.5)
            except Exception as e:
                print(f"[Easy][{cat}] Error en '{q}': {e}")
    return rows


def scrape_homecenter(session, cat, cfg, max_pages=15):
    rows = []
    seen = set()

    base_urls = list(cfg.get("homecenter_urls") or [])
    for q in cfg.get("homecenter_queries") or []:
        base_urls.append(f"https://www.homecenter.com.co/homecenter-co/search?Ntt={quote(q)}")

    for base_url in base_urls:
        sep = "&" if "?" in base_url else "?"
        for page in range(1, max_pages + 1):
            url = f"{base_url}{sep}currentpage={page}"
            try:
                resp = session.get(url, impersonate="chrome124", timeout=25)
                if resp.status_code != 200:
                    print(f"[Homecenter][{cat}] HTTP {resp.status_code} en pág {page} ({base_url})")
                    break
                m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', resp.text, re.DOTALL)
                if not m:
                    print(f"[Homecenter][{cat}] Sin __NEXT_DATA__ en pág {page}")
                    break
                nd = json.loads(m.group(1))
                props = nd.get("props", {}).get("pageProps", {})
                search_data = props.get("searchProps", {}).get("searchData", {})
                results = search_data.get("results") or props.get("results") or buscar_resultados_next_data(nd)
                if not results:
                    print(f"[Homecenter][{cat}] Sin resultados en pág {page}")
                    break

                nuevos_en_pagina = 0
                for item in results:
                    sku = limpiar_sku(item.get("skuId") or item.get("productId") or "")
                    if not sku or sku in seen:
                        continue
                    nombre = str(item.get("displayName") or item.get("name") or "").strip()
                    if es_excluido(nombre, cfg):
                        continue
                    if cat == "GAMING" and re.search(r"\b\d{2,4}\s*juegos\b", nombre.lower()):
                        continue
                    tech = inferir_tecnologia(nombre, cat, cfg["default_tech"])
                    if tech is None:
                        continue
                    marca = str(item.get("brand") or "Generica").strip() or "Generica"
                    prices = item.get("prices") or []
                    p_oferta, p_lista = 0, 0
                    for pr in prices:
                        val = limpiar_numero(pr.get("priceWithoutFormatting") or pr.get("price"))
                        if not val:
                            continue
                        pr_type = str(pr.get("type", "")).lower()
                        if "normal" in pr_type or "list" in pr_type:
                            p_lista = max(p_lista, val)
                        else:
                            if p_oferta == 0 or val < p_oferta:
                                p_oferta = val
                    if p_oferta == 0 and p_lista > 0:
                        p_oferta = p_lista
                    if p_oferta < cfg["min_price"]:
                        continue
                    seller_name = str(item.get("sellerName") or "Homecenter").strip()
                    tipo_v = "Directo (1P)" if ("homecenter" in seller_name.lower() or "sodimac" in seller_name.lower()) else "Marketplace (3P)"
                    seen.add(sku)
                    nuevos_en_pagina += 1
                    rows.append({
                        "fecha": HOY,
                        "retailer": "Homecenter",
                        "marca": marca,
                        "sku": sku,
                        "nombre": nombre,
                        "cap": extraer_capacidad(nombre, cat),
                        "tecnologia": tech,
                        "precio_lista": max(p_lista, p_oferta),
                        "precio_oferta": p_oferta,
                        "tipo_vendedor": tipo_v,
                        "vendedor": seller_name,
                    })

                if nuevos_en_pagina == 0:
                    break
                time.sleep(0.6)
            except Exception as e:
                print(f"[Homecenter][{cat}] Error en pág {page}: {e}")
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
                clean = {k.replace("\ufeff", "").strip(): v for k, v in r.items() if k}
                if "sku" in clean:
                    clean["sku"] = limpiar_sku(clean["sku"])
                existing.append(clean)

    if not fieldnames:
        fieldnames = [
            "fecha", "retailer", "marca", "sku", "nombre",
            cap_col, "tecnologia", "precio_lista", "precio_oferta",
            "tipo_vendedor", "vendedor",
        ]

    index = {}
    for r in existing:
        key = (str(r.get("fecha", "")).strip()[:10], str(r.get("retailer", "")).strip(), limpiar_sku(r.get("sku", "")))
        index[key] = r

    added = 0
    for nr in new_rows:
        row = {col: "" for col in fieldnames}
        row["fecha"] = nr["fecha"]
        row["retailer"] = nr["retailer"]
        row["marca"] = nr["marca"]
        row["sku"] = limpiar_sku(nr["sku"])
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
        key=lambda x: (str(x.get("fecha", "")), str(x.get("retailer", "")), limpiar_sku(x.get("sku", ""))),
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
        raw = f.read().replace(": NaN", ": null")
    data = json.loads(raw)

    hoy_list = data.get("precios_hoy") or []
    index = {(str(r.get("retailer", "")).strip(), limpiar_sku(r.get("sku", ""))): r for r in hoy_list}

    for nr in new_rows:
        sku_clean = limpiar_sku(nr["sku"])
        item = {
            "fecha": nr["fecha"],
            "retailer": nr["retailer"],
            "marca": nr["marca"],
            "sku": sku_clean,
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
    data["ultima_actualizacion"] = datetime.now(ZoneInfo("America/Bogota")).strftime("%Y-%m-%d %H:%M")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def main():
    session = requests.Session()
    print(f"=== Scraper Easy + Homecenter ({HOY}) ===")
    for cat, cfg in CATEGORIES_CONFIG.items():
        easy_rows = scrape_easy(session, cat, cfg)
        hc_rows = scrape_homecenter(session, cat, cfg)
        collected = easy_rows + hc_rows
        added = merge_into_csv(cfg["csv"], cfg["cap_col"], collected)
        merge_into_json(cfg["json"], cfg["cap_col"], collected)
        print(f"[{cat}] Easy: {len(easy_rows)} | Homecenter: {len(hc_rows)} | Nuevos en {cfg['csv']}: {added}")


if __name__ == "__main__":
    main()
