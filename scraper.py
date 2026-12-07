from curl_cffi import requests
from playwright.sync_api import sync_playwright
import urllib3
import re
import json
import pandas as pd
from datetime import datetime
import pytz
import os
import time

urllib3.disable_warnings()

TZ_CO = pytz.timezone('America/Bogota')
FECHA_HOY = datetime.now(TZ_CO).strftime('%Y-%m-%d')

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-CO,es;q=0.9",
    "Referer": "https://www.google.com/"
}

MARCAS = [
    'SAMSUNG', 'LG', 'HACEB', 'MABE', 'CHALLENGER',
    'WHIRLPOOL', 'ELECTROLUX', 'CENTRALES', 'HISENSE', 'KALLEY', 'BOSCH', 'FRIGIDAIRE'
]

def extraer_litros(texto):
    """Extrae capacidad en litros desde el nombre o especificaciones."""
    if not texto:
        return None
    match = re.search(r'(\d{2,3})\s*(?:l\b|lt\b|lts\b|litros\b)', texto.lower())
    if match:
        val = int(match.group(1))
        if 80 <= val <= 850:
            return val
    return None

def normalizar_marca(marca_raw, titulo):
    texto = f"{marca_raw} {titulo}".upper()
    for m in MARCAS:
        if m in texto:
            return m if m == 'LG' else m.capitalize()
    return str(marca_raw).strip().capitalize() if marca_raw else 'Otra'

def clasificar_tech(titulo):
    t = titulo.lower()
    if any(k in t for k in ['nevecon', 'nevecón', 'side by side', 'french door', 'door in door']):
        return 'Nevecón'
    if 'no frost' in t or 'nofrost' in t:
        return 'No Frost'
    return 'Convencional'

def es_nevera_valida(titulo):
    t = titulo.lower()
    excluidos = ['filtro', 'vinera', 'mini bar', 'minibar', 'juguete', 'set ', 'repuesto', 'base ', 'protector']
    return not any(x in t for x in excluidos)

# ---------------------------------------------------------
# 1. JUMBO COLOMBIA (VTEX Legacy API)
# ---------------------------------------------------------
def scrape_jumbo():
    items_out = []
    for start in range(0, 150, 50):
        url = f"https://www.jumbocolombia.com/api/catalog_system/pub/products/search/nevera?_from={start}&_to={start+49}"
        try:
            r = requests.get(url, headers=HEADERS, impersonate="chrome124", verify=False, timeout=20)
            if r.status_code not in [200, 206]:
                break
            data = r.json()
            if not data:
                break
            for p in data:
                titulo = p.get('productName', '')
                if not es_nevera_valida(titulo):
                    continue
                litros = extraer_litros(titulo)
                if not litros:
                    continue
                offer = p['items'][0]['sellers'][0]['commertialOffer']
                p_of = int(offer.get('Price', 0))
                p_li = int(offer.get('ListPrice', p_of))
                if p_of > 450000 and offer.get('AvailableQuantity', 0) > 0:
                    items_out.append({
                        'fecha': FECHA_HOY,
                        'retailer': 'Jumbo',
                        'marca': normalizar_marca(p.get('brand', ''), titulo),
                        'sku': str(p.get('productReference') or p.get('productId')),
                        'nombre': titulo.strip(),
                        'litros': litros,
                        'tecnologia': clasificar_tech(titulo),
                        'precio_lista': p_li,
                        'precio_oferta': p_of
                    })
        except Exception as e:
            print(f"[Jumbo] Error: {e}")
    return items_out

# ---------------------------------------------------------
# 2. ÉXITO (Playwright Headless + Intercepción JSON / GraphQL)
# ---------------------------------------------------------
def _extraer_nodos_exito(obj, items_out):
    """Extrae productos desde respuestas GraphQL, Intelligent Search o Schema.org de Éxito."""
    if isinstance(obj, dict):
        # Caso A: Formato VTEX / Intelligent Search
        if 'productName' in obj and 'items' in obj and isinstance(obj['items'], list) and obj['items']:
            titulo = obj.get('productName', '')
            if es_nevera_valida(titulo):
                litros = extraer_litros(titulo)
                if litros:
                    sellers = obj['items'][0].get('sellers', [])
                    if sellers:
                        offer = sellers[0].get('commertialOffer', {})
                        p_of = int(offer.get('Price', 0))
                        p_li = int(offer.get('ListPrice', p_of))
                        if p_of > 450000:
                            items_out.append({
                                'fecha': FECHA_HOY,
                                'retailer': 'Exito',
                                'marca': normalizar_marca(obj.get('brand', ''), titulo),
                                'sku': str(obj.get('productReference') or obj.get('productId') or ''),
                                'nombre': titulo.strip(),
                                'litros': litros,
                                'tecnologia': clasificar_tech(titulo),
                                'precio_lista': p_li if p_li > 0 else p_of,
                                'precio_oferta': p_of
                            })

        # Caso B: Formato FastStore GraphQL (node con name y offers)
        elif 'name' in obj and 'offers' in obj and isinstance(obj['offers'], dict):
            titulo = obj.get('name', '')
            if es_nevera_valida(titulo):
                litros = extraer_litros(titulo)
                if litros:
                    offers = obj['offers']
                    p_of = int(float(offers.get('lowPrice') or offers.get('price') or 0))
                    p_li = int(float(offers.get('highPrice') or p_of))
                    marca_raw = obj.get('brand', {}).get('name', '') if isinstance(obj.get('brand'), dict) else str(obj.get('brand', ''))
                    sku_ref = str(obj.get('sku') or obj.get('gtin') or obj.get('id') or titulo[:20])
                    if p_of > 450000:
                        items_out.append({
                            'fecha': FECHA_HOY,
                            'retailer': 'Exito',
                            'marca': normalizar_marca(marca_raw, titulo),
                            'sku': sku_ref,
                            'nombre': titulo.strip(),
                            'litros': litros,
                            'tecnologia': clasificar_tech(titulo),
                            'precio_lista': p_li if p_li > 0 else p_of,
                            'precio_oferta': p_of
                        })

        for v in obj.values():
            _extraer_nodos_exito(v, items_out)
    elif isinstance(obj, list):
        for el in obj:
            _extraer_nodos_exito(el, items_out)

def scrape_exito():
    items_out = []
    urls = [
        "https://www.exito.com/electrodomesticos/refrigeracion/neveras",
        "https://www.exito.com/electrodomesticos/refrigeracion/neveras?page=2",
        "https://www.exito.com/electrodomesticos/refrigeracion/nevecones"
    ]
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"]
            )
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                locale="es-CO",
                viewport={"width": 1366, "height": 768}
            )
            page = context.new_page()

            # Interceptar todas las respuestas JSON de red mientras navega
            def handle_response(response):
                try:
                    ct = response.headers.get("content-type", "")
                    if "application/json" in ct and response.status in [200, 206, 406]:
                        if any(k in response.url for k in ["graphql", "intelligent-search", "product", "search"]):
                            data = response.json()
                            _extraer_nodos_exito(data, items_out)
                except Exception:
                    pass

            page.on("response", handle_response)

            for url in urls:
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=35000)
                    page.wait_for_timeout(4500)
                    # Hacer scroll para disparar carga perezosa
                    page.mouse.wheel(0, 2500)
                    page.wait_for_timeout(2000)

                    # También extraer scripts JSON-LD embebidos en el DOM
                    ld_scripts = page.locator('script[type="application/ld+json"]').all_inner_texts()
                    for raw_ld in ld_scripts:
                        try:
                            _extraer_nodos_exito(json.loads(raw_ld), items_out)
                        except Exception:
                            pass
                except Exception as e:
                    print(f"[Exito PW] Error navegando {url}: {e}")

            browser.close()
    except Exception as e:
        print(f"[Exito PW] Error general: {e}")

    # Deduplicar resultados de Éxito por SKU/nombre
    vistos = set()
    unicos = []
    for it in items_out:
        clave = (it['sku'], it['precio_oferta'])
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(it)
    return unicos

# ---------------------------------------------------------
# 3. ALKOSTO (Algolia Direct Index)
# ---------------------------------------------------------
def scrape_alkosto():
    items_out = []
    app_id = "QX5IPS1B1Q"
    api_key = "7a8800d62203ee3a9ff1cdf74f99b268"
    algolia_url = f"https://{app_id.lower()}-dsn.algolia.net/1/indexes/*/queries"
    algolia_headers = {
        "X-Algolia-Application-Id": app_id,
        "X-Algolia-API-Key": api_key,
        "Content-Type": "application/json",
        "Origin": "https://www.alkosto.com",
        "Referer": "https://www.alkosto.com/"
    }
    payload = {
        "requests": [
            {
                "indexName": "alkostoIndexAlgoliaPRD",
                "params": "query=nevera&hitsPerPage=120"
            }
        ]
    }
    try:
        r = requests.post(algolia_url, headers=algolia_headers, json=payload, verify=False, timeout=20)
        if r.status_code != 200:
            print(f"[Alkosto] Status {r.status_code}")
            return items_out
        results = r.json().get('results', [])
        hits = results[0].get('hits', []) if results else []
        for h in hits:
            titulo = h.get('name_text_es') or h.get('name') or ''
            if not es_nevera_valida(titulo):
                continue
            litros = extraer_litros(titulo)
            if not litros:
                continue
            p_of = int(float(h.get('lowestprice_double') or h.get('price_double') or 0))
            p_li = int(float(h.get('price_double') or p_of))
            if p_of > 450000:
                items_out.append({
                    'fecha': FECHA_HOY,
                    'retailer': 'Alkosto',
                    'marca': normalizar_marca(h.get('brand_text_es', ''), titulo),
                    'sku': str(h.get('code_string') or h.get('objectID')),
                    'nombre': titulo.strip(),
                    'litros': litros,
                    'tecnologia': clasificar_tech(titulo),
                    'precio_lista': p_li,
                    'precio_oferta': p_of
                })
    except Exception as e:
        print(f"[Alkosto] Error: {e}")
    return items_out

# ---------------------------------------------------------
# 4. FALABELLA COLOMBIA (__NEXT_DATA__ JSON Extraction)
# ---------------------------------------------------------
def scrape_falabella():
    items_out = []
    for page in range(1, 5):
        url = f"https://www.falabella.com.co/falabella-co/search?Ntt=nevera&page={page}"
        try:
            r = requests.get(url, impersonate="chrome124", verify=False, timeout=20)
            if r.status_code != 200:
                break
            m_next = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', r.text)
            if not m_next:
                break
            data_next = json.loads(m_next.group(1))
            results = data_next.get("props", {}).get("pageProps", {}).get("results", [])
            if not results:
                break
            for p in results:
                titulo = p.get('displayName', '')
                if not es_nevera_valida(titulo):
                    continue
                litros = extraer_litros(titulo)
                if not litros:
                    continue
                p_of, p_li = 0, 0
                for pr in p.get('prices', []):
                    raw_val = pr.get('price', ['0'])
                    val_str = raw_val[0] if isinstance(raw_val, list) else str(raw_val)
                    val = int(re.sub(r'[^\d]', '', val_str) or 0)
                    if pr.get('type') in ['cmrPrice', 'eventPrice', 'internetPrice']:
                        if p_of == 0 or val < p_of:
                            p_of = val
                    elif pr.get('type') == 'normalPrice':
                        p_li = val
                if p_of > 450000:
                    items_out.append({
                        'fecha': FECHA_HOY,
                        'retailer': 'Falabella',
                        'marca': normalizar_marca(p.get('brand', ''), titulo),
                        'sku': str(p.get('skuId') or p.get('productId')),
                        'nombre': titulo.strip(),
                        'litros': litros,
                        'tecnologia': clasificar_tech(titulo),
                        'precio_lista': p_li if p_li > 0 else p_of,
                        'precio_oferta': p_of
                    })
        except Exception as e:
            print(f"[Falabella] Error p.{page}: {e}")
            break
    return items_out

def main():
    print(f"=== Iniciando monitoreo de precios {FECHA_HOY} ===")
    datos_hoy = []
    for nombre, fn in [
        ('Jumbo', scrape_jumbo),
        ('Exito', scrape_exito),
        ('Alkosto', scrape_alkosto),
        ('Falabella', scrape_falabella)
    ]:
        res = fn()
        print(f"{nombre}: {len(res)} neveras extraídas")
        if res:
            print(f"   Ejemplo -> {res[0]['marca']} | {res[0]['litros']}L | ${res[0]['precio_oferta']:,}")
        datos_hoy.extend(res)
        time.sleep(1.5)

    if not datos_hoy:
        print("No se extrajeron registros hoy.")
        return

    df_hoy = pd.DataFrame(datos_hoy).drop_duplicates(subset=['fecha', 'retailer', 'sku'])

    archivo_csv = 'historico_neveras.csv'
    if os.path.exists(archivo_csv):
        df_hist = pd.read_csv(archivo_csv)
        df_hist = df_hist[df_hist['fecha'] != FECHA_HOY]
        df_total = pd.concat([df_hist, df_hoy], ignore_index=True)
    else:
        df_total = df_hoy

    df_total.to_csv(archivo_csv, index=False, encoding='utf-8-sig')
    print(f"\nCSV histórico guardado: {len(df_total)} registros totales ({len(df_hoy)} hoy).")

    df_hoy_clean = df_hoy.where(pd.notnull(df_hoy), None)
    df_total_clean = df_total.tail(6000).where(pd.notnull(df_total.tail(6000)), None)

    export_json = {
        'ultima_actualizacion': datetime.now(TZ_CO).strftime('%Y-%m-%d %H:%M:%S COT'),
        'fecha_corte': FECHA_HOY,
        'precios_hoy': df_hoy_clean.to_dict(orient='records'),
        'historico': df_total_clean.to_dict(orient='records')
    }
    with open('data_dashboard.json', 'w', encoding='utf-8') as f:
        json.dump(export_json, f, ensure_ascii=False, indent=2, allow_nan=False)
    print("JSON generado: data_dashboard.json listo para el dashboard.")

if __name__ == '__main__':
    main()
