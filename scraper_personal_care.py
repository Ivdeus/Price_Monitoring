from curl_cffi import requests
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
PRECIO_MINIMO = 35000

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-CO,es;q=0.9",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}

MARCAS = [
    'PHILIPS', 'BABYLISS', 'CONAIR', 'REMINGTON', 'BRAUN', 'WAHL',
    'GAMMA', 'GAMA', 'DYSON', 'XIAOMI', 'ORAL-B', 'ORAL B', 'FOREO',
    'REVLON', 'SAMURAI', 'OSTER', 'IMUSA', 'KALLEY', 'PANASONIC'
]

EXCLUIDOS = [
    'shampoo', 'acondicionador', 'crema', 'locion', 'loción', 'perfume',
    'desodorante', 'cuchilla de repuesto', 'cabezal de repuesto', 'repuesto',
    'esmalte', 'maquillaje', 'secador de ropa', 'plancha de ropa',
    'nevera', 'lavadora', 'televisor', 'smart tv', 'audifonos', 'audífonos'
]

KEYWORDS_INCLUSION = [
    'afeitadora', 'cortadora de cabello', 'cortacabello', 'patillera',
    'trimmer', 'rasuradora', 'depiladora', 'secador de cabello',
    'secador de pelo', 'plancha de cabello', 'plancha para cabello',
    'alisadora', 'rizador', 'ondulador', 'cepillo secador',
    'cepillo de dientes electrico', 'cepillo electrico'
]

def es_personal_care_valido(titulo, marca_raw=''):
    t = (titulo or '').lower()
    m_raw = str(marca_raw or '').strip().upper()
    if m_raw in ['GENERICO', 'GENÉRICO', 'SIN MARCA']:
        return False
    if any(x in t for x in EXCLUIDOS):
        return False
    return any(k in t for k in KEYWORDS_INCLUSION)

def extraer_capacidad_personal_care(texto):
    if not texto:
        return 1
    t = str(texto).lower()
    m_w = re.search(r'(\d{3,4})\s*w\b', t)
    if m_w:
        return int(m_w.group(1))
    m_min = re.search(r'(\d{2,3})\s*min\b', t)
    if m_min:
        return int(m_min.group(1))
    return 1

def normalizar_marca(marca_raw, titulo):
    texto = f"{marca_raw or ''} {titulo or ''}".upper()
    if 'ORAL-B' in texto or 'ORAL B' in texto:
        return 'Oral-B'
    if 'BABYLISS' in texto:
        return 'BaBylissPRO'
    for m in MARCAS:
        if m in texto:
            return m if m in ['LG', 'TCL', 'JVC'] else m.title()
    return str(marca_raw).strip().title() if marca_raw else 'Otra'

def clasificar_subtipo_personal_care(titulo):
    t = (titulo or '').lower()
    if any(k in t for k in ['afeitadora', 'rasuradora', 'trimmer', 'patillera', 'cortadora', 'cortacabello']):
        return 'Afeitado / Corte'
    if 'depiladora' in t:
        return 'Depilación'
    if 'secador' in t:
        return 'Secador Cabello'
    if any(k in t for k in ['plancha', 'alisadora', 'rizador', 'ondulador', 'cepillo secador']):
        return 'Alisado / Moldeado'
    if 'cepillo' in t:
        return 'Salud Bucal'
    return 'Cuidado Personal'

def obtener_mejor_oferta_vtex(sellers, retailer_nombre, precio_minimo=PRECIO_MINIMO):
    mejor_oferta = None
    mejor_lista = None
    tipo_vendedor = 'Directo (1P)'
    vendedor_nombre = retailer_nombre

    for s in sellers or []:
        oferta = s.get("commertialOffer", {})
        p_of = int(float(oferta.get("Price") or 0))
        p_li = int(float(oferta.get("ListPrice") or p_of))
        disponible = oferta.get("AvailableQuantity", 0)

        if p_of >= precio_minimo and disponible > 0:
            if mejor_oferta is None or p_of < mejor_oferta:
                mejor_oferta = p_of
                mejor_lista = p_li if p_li > 0 else p_of
                s_id = str(s.get("sellerId") or "1").strip()
                s_name = str(s.get("sellerName") or retailer_nombre).strip()
                if s_id == "1" or s_name.lower() in ["exito", "éxito", "jumbo", "jumbo colombia"]:
                    tipo_vendedor = 'Directo (1P)'
                    vendedor_nombre = retailer_nombre
                else:
                    tipo_vendedor = 'Marketplace (3P)'
                    vendedor_nombre = s_name

    return mejor_oferta, mejor_lista, tipo_vendedor, vendedor_nombre

def df_a_records_limpios(df):
    return json.loads(df.to_json(orient='records'))

def scrape_jumbo():
    items_out = []
    seen_skus = set()
    for query in ['afeitadora', 'secador de cabello', 'plancha de cabello', 'cortadora de cabello']:
        for start in range(0, 250, 50):
            url = f"https://www.jumbocolombia.com/api/catalog_system/pub/products/search/{query.replace(' ', '%20')}?_from={start}&_to={start+49}"
            try:
                r = requests.get(url, headers=HEADERS, impersonate="chrome124", verify=False, timeout=20)
                if r.status_code not in [200, 206]:
                    break
                data = r.json()
                if not data:
                    break
                for p in data:
                    titulo = p.get('productName', '')
                    marca_raw = p.get('brand', '')
                    if not es_personal_care_valido(titulo, marca_raw):
                        continue
                    for item in p.get('items', []):
                        p_of, p_li, tipo_v, vend_nom = obtener_mejor_oferta_vtex(item.get('sellers', []), 'Jumbo', PRECIO_MINIMO)
                        if p_of:
                            sku_val = str(item.get('itemId') or p.get('productReference') or p.get('productId'))
                            if sku_val not in seen_skus:
                                seen_skus.add(sku_val)
                                items_out.append({
                                    'fecha': FECHA_HOY,
                                    'retailer': 'Jumbo',
                                    'tipo_vendedor': tipo_v,
                                    'vendedor': vend_nom,
                                    'marca': normalizar_marca(marca_raw, titulo),
                                    'sku': sku_val,
                                    'nombre': titulo.strip(),
                                    'capacidad': extraer_capacidad_personal_care(titulo),
                                    'tecnologia': clasificar_subtipo_personal_care(titulo),
                                    'precio_lista': p_li,
                                    'precio_oferta': p_of
                                })
                if len(data) < 50:
                    break
                time.sleep(0.5)
            except Exception as e:
                print(f"[Jumbo Personal Care] Error en {query}: {e}")
                break
    return items_out

def scrape_exito():
    items_out = []
    seen_skus = set()

    proxy_url = os.environ.get("EXITO_PROXY_URL", "").strip()
    proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
    if proxies:
        print("[Exito Personal Care] Usando proxy residencial rotativo (EXITO_PROXY_URL)")

    session = requests.Session(impersonate="chrome124", proxies=proxies)
    exito_headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "es-CO,es;q=0.9,en;q=0.8",
        "Referer": "https://www.exito.com/",
        "Origin": "https://www.exito.com",
    }
    try:
        session.get("https://www.exito.com/", headers={"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}, verify=False, timeout=20)
        time.sleep(0.8)
    except Exception as e:
        print(f"[Exito Personal Care] Aviso warm-up: {e}")

    base_url = "https://www.exito.com/api/catalog_system/pub/products/search"
    queries = [("afeitadora", 6), ("secador cabello", 5), ("plancha cabello", 5), ("trimmer", 4)]
    for q_term, max_pags in queries:
        for pagina in range(max_pags):
            desde = pagina * 50
            url = f"{base_url}?ft={q_term.replace(' ', '%20')}&_from={desde}&_to={desde+49}"
            try:
                r = session.get(url, headers=exito_headers, verify=False, timeout=25)
                if r.status_code in (200, 206):
                    data = r.json()
                else:
                    print(f"[Exito Personal Care] {q_term} p.{pagina} -> HTTP {r.status_code}")
                    break
                if not isinstance(data, list) or not data:
                    break
                for p in data:
                    titulo = p.get("productName", "")
                    marca_raw = p.get("brand", "")
                    if not es_personal_care_valido(titulo, marca_raw):
                        continue
                    for item in p.get("items", []):
                        p_of, p_li, tipo_v, vend_nom = obtener_mejor_oferta_vtex(item.get("sellers", []), "Exito", PRECIO_MINIMO)
                        if p_of:
                            sku_val = str(item.get("itemId") or p.get("productReference") or p.get("productId"))
                            if sku_val not in seen_skus:
                                seen_skus.add(sku_val)
                                items_out.append({
                                    "fecha": FECHA_HOY,
                                    "retailer": "Exito",
                                    "tipo_vendedor": tipo_v,
                                    "vendedor": vend_nom,
                                    "marca": normalizar_marca(marca_raw, titulo),
                                    "sku": sku_val,
                                    "nombre": titulo.strip(),
                                    "capacidad": extraer_capacidad_personal_care(titulo),
                                    "tecnologia": clasificar_subtipo_personal_care(titulo),
                                    "precio_lista": p_li,
                                    "precio_oferta": p_of
                                })
                if len(data) < 50:
                    break
                time.sleep(0.7)
            except Exception as e:
                print(f"[Exito Personal Care] Error en {q_term}: {e}")
                break
    return items_out

def scrape_alkosto():
    items_out = []
    seen_skus = set()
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
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=afeitadora&hitsPerPage=150"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=secador&hitsPerPage=150"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=plancha cabello&hitsPerPage=150"}
        ]
    }
    try:
        r = requests.post(algolia_url, headers=algolia_headers, json=payload, verify=False, timeout=20)
        if r.status_code != 200:
            return items_out
        for res_block in r.json().get('results', []):
            for h in res_block.get('hits', []):
                titulo = h.get('name_text_es') or h.get('name') or ''
                marca_raw = h.get('brand_text_es') or h.get('brand') or ''
                if not es_personal_care_valido(titulo, marca_raw):
                    continue
                p_of = int(float(h.get('price_double') or h.get('lowestprice_double') or 0))
                p_li = int(float(h.get('price_double') or p_of))
                sku_val = str(h.get('code_string') or h.get('objectID'))
                if p_of >= PRECIO_MINIMO and sku_val not in seen_skus:
                    seen_skus.add(sku_val)
                    items_out.append({
                        'fecha': FECHA_HOY,
                        'retailer': 'Alkosto',
                        'tipo_vendedor': 'Directo (1P)',
                        'vendedor': 'Alkosto',
                        'marca': normalizar_marca(marca_raw, titulo),
                        'sku': sku_val,
                        'nombre': titulo.strip(),
                        'capacidad': extraer_capacidad_personal_care(titulo),
                        'tecnologia': clasificar_subtipo_personal_care(titulo),
                        'precio_lista': p_li,
                        'precio_oferta': p_of
                    })
    except Exception as e:
        print(f"[Alkosto Personal Care] Error: {e}")
    return items_out

def scrape_falabella():
    items_out = []
    seen_skus = set()
    urls_y_queries = [
        ("https://www.falabella.com.co/falabella-co/search?Ntt=afeitadora&page={page}", 6),
        ("https://www.falabella.com.co/falabella-co/search?Ntt=secador+cabello&page={page}", 5),
        ("https://www.falabella.com.co/falabella-co/search?Ntt=plancha+cabello&page={page}", 5),
    ]
    for url_tmpl, max_pages in urls_y_queries:
        for page in range(1, max_pages + 1):
            try:
                r = requests.get(url_tmpl.format(page=page), impersonate="chrome124", verify=False, timeout=20)
                if r.status_code != 200:
                    break
                m_next = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', r.text)
                if not m_next:
                    break
                results = json.loads(m_next.group(1)).get("props", {}).get("pageProps", {}).get("results", [])
                if not results:
                    break
                for p in results:
                    titulo = p.get('displayName', '')
                    marca_raw = p.get('brand', '')
                    if not es_personal_care_valido(titulo, marca_raw):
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
                    seller_fala = str(p.get('sellerName') or 'Falabella').strip()
                    es_directo = seller_fala.lower() in ['falabella', 'falabella colombia', '']
                    sku_val = str(p.get('skuId') or p.get('productId'))
                    if p_of >= PRECIO_MINIMO and sku_val not in seen_skus:
                        seen_skus.add(sku_val)
                        items_out.append({
                            'fecha': FECHA_HOY,
                            'retailer': 'Falabella',
                            'tipo_vendedor': 'Directo (1P)' if es_directo else 'Marketplace (3P)',
                            'vendedor': 'Falabella' if es_directo else seller_fala,
                            'marca': normalizar_marca(marca_raw, titulo),
                            'sku': sku_val,
                            'nombre': titulo.strip(),
                            'capacidad': extraer_capacidad_personal_care(titulo),
                            'tecnologia': clasificar_subtipo_personal_care(titulo),
                            'precio_lista': p_li if p_li > 0 else p_of,
                            'precio_oferta': p_of
                        })
                time.sleep(0.6)
            except Exception as e:
                print(f"[Falabella Personal Care] Error p.{page}: {e}")
                break
    return items_out

def main():
    print(f"=== Iniciando monitoreo de precios Personal Care {FECHA_HOY} ===")
    datos_hoy = []
    for nombre, fn in [('Jumbo', scrape_jumbo), ('Exito', scrape_exito), ('Alkosto', scrape_alkosto), ('Falabella', scrape_falabella)]:
        res = fn()
        print(f"{nombre}: {len(res)} productos Personal Care extraídos")
        datos_hoy.extend(res)
        time.sleep(1.0)

    if not datos_hoy:
        print("No se extrajeron registros Personal Care hoy.")
        return

    df_hoy = pd.DataFrame(datos_hoy).drop_duplicates(subset=['fecha', 'retailer', 'sku'])
    archivo_csv = 'historico_personal_care.csv'
    if os.path.exists(archivo_csv):
        df_hist = pd.read_csv(archivo_csv)
        retailers_activos = df_hoy['retailer'].unique().tolist()
        df_hist = df_hist[~((df_hist['fecha'] == FECHA_HOY) & (df_hist['retailer'].isin(retailers_activos)))]
        df_total = pd.concat([df_hist, df_hoy], ignore_index=True)
    else:
        df_total = df_hoy

    df_total.to_csv(archivo_csv, index=False, encoding='utf-8-sig')
    df_hoy_dashboard = df_total[df_total['fecha'] == FECHA_HOY].drop_duplicates(subset=['retailer', 'sku'])

    export_json = {
        'categoria': 'PERSONAL_CARE',
        'unidad': 'unit',
        'ultima_actualizacion': datetime.now(TZ_CO).strftime('%Y-%m-%d %H:%M:%S COT'),
        'fecha_corte': FECHA_HOY,
        'precios_hoy': df_a_records_limpios(df_hoy_dashboard),
        'historico': df_a_records_limpios(df_total.tail(6000))
    }
    with open('data_dashboard_personal_care.json', 'w', encoding='utf-8') as f:
        json.dump(export_json, f, ensure_ascii=False, indent=2, allow_nan=False)
    print("Guardados historico_personal_care.csv y data_dashboard_personal_care.json.")

if __name__ == '__main__':
    main()
