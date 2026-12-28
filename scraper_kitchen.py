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
PRECIO_MINIMO = 45000

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-CO,es;q=0.9",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}

MARCAS = [
    'OSTER', 'IMUSA', 'KALLEY', 'SAMURAI', 'BLACK+DECKER', 'BLACK DECKER',
    'HAMILTON BEACH', 'CUISINART', 'KITCHENAID', 'NINJA', 'PHILIPS',
    'TEFAL', 'T-FAL', 'UNIVERSAL', 'HACEB', 'CHALLENGER', 'WHIRLPOOL',
    'MABE', 'LG', 'SAMSUNG', 'XIAOMI', 'NESPRESSO', 'DOLCE GUSTO',
    'KRUPS', 'DE LONGHI', 'DELONGHI', 'BREVILLE', 'JURA', 'THOMAS', 'RECCO'
]

EXCLUIDOS = [
    'nevera', 'nevecon', 'congelador', 'cava', 'lavadora', 'secadora',
    'televisor', 'smart tv', 'audifonos', 'audífonos', 'parlante', 'celular',
    'portatil', 'portátil', 'laptop', 'tablet', 'colchon', 'colchón',
    'silla', 'mesa de comedor', 'sarten', 'sartén', 'olla a presion',
    'olla a presión', 'caldero', 'cuchillo', 'tabla para picar', 'escurridor',
    'repuesto', 'vaso de repuesto', 'jarra de repuesto', 'filtro de agua',
    'capsula', 'cápsula', 'cafe molido', 'café molido', 'cafe en grano',
    'café en grano', 'accesorio', 'tapa ', 'rejilla'
]

KEYWORDS_INCLUSION = [
    'freidora', 'air fryer', 'licuadora', 'cafetera', 'espresso', 'microondas',
    'horno electrico', 'horno eléctrico', 'horno tostador', 'tostadora',
    'sanduchera', 'sandwichera', 'waflera', 'batidora', 'procesador de alimentos',
    'picadora', 'extractor', 'exprimidor', 'arrocera', 'olla multiusos',
    'olla electrica', 'olla eléctrica', 'hervidor', 'pava electrica', 'hervidora'
]

def es_kitchen_valido(titulo, marca_raw=''):
    t = (titulo or '').lower()
    m_raw = str(marca_raw or '').strip().upper()
    if m_raw in ['GENERICO', 'GENÉRICO', 'SIN MARCA']:
        return False
    if any(x in t for x in EXCLUIDOS):
        return False
    return any(k in t for k in KEYWORDS_INCLUSION)

def extraer_capacidad_kitchen(texto):
    if not texto:
        return 1
    t = str(texto).lower()
    m_l = re.search(r'(\d+(?:[.,]\d+)?)\s*(?:l\b|lt\b|lts\b|litro|litros)', t)
    if m_l:
        val = float(m_l.group(1).replace(',', '.'))
        if 0.2 <= val <= 120:
            return round(val, 1) if val % 1 else int(val)
    return 1

def normalizar_marca(marca_raw, titulo):
    texto = f"{marca_raw or ''} {titulo or ''}".upper()
    if 'BLACK+DECKER' in texto or 'BLACK DECKER' in texto:
        return 'Black+Decker'
    if 'HAMILTON BEACH' in texto:
        return 'Hamilton Beach'
    if 'DE LONGHI' in texto or 'DELONGHI' in texto:
        return "De'Longhi"
    if 'DOLCE GUSTO' in texto:
        return 'Dolce Gusto'
    for m in MARCAS:
        if m in texto:
            return m if m in ['LG', 'TCL', 'JVC'] else m.title()
    return str(marca_raw).strip().title() if marca_raw else 'Otra'

def clasificar_subtipo_kitchen(titulo):
    t = (titulo or '').lower()
    if 'freidora' in t or 'air fryer' in t:
        return 'Freidora de Aire'
    if 'licuadora' in t or 'extractor' in t or 'exprimidor' in t:
        return 'Licuadora / Extractor'
    if any(k in t for k in ['cafetera', 'espresso', 'dolce gusto', 'nespresso']):
        return 'Cafetera'
    if 'microondas' in t:
        return 'Microondas'
    if 'horno' in t or 'tostador' in t or 'sanduchera' in t or 'sandwichera' in t or 'waflera' in t:
        return 'Horno / Tostado'
    if 'batidora' in t or 'procesador' in t or 'picadora' in t:
        return 'Batidora / Procesador'
    if 'arrocera' in t or 'olla' in t or 'hervidor' in t or 'hervidora' in t:
        return 'Ollas / Hervidor'
    return 'Cocción / Preparación'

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
    for query in ['freidora de aire', 'licuadora', 'cafetera', 'microondas', 'batidora', 'arrocera']:
        for start in range(0, 300, 50):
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
                    if not es_kitchen_valido(titulo, marca_raw):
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
                                    'capacidad': extraer_capacidad_kitchen(titulo),
                                    'tecnologia': clasificar_subtipo_kitchen(titulo),
                                    'precio_lista': p_li,
                                    'precio_oferta': p_of
                                })
                if len(data) < 50:
                    break
                time.sleep(0.5)
            except Exception as e:
                print(f"[Jumbo Kitchen] Error en {query}: {e}")
                break
    return items_out

def scrape_exito():
    items_out = []
    seen_skus = set()

    proxy_url = os.environ.get("EXITO_PROXY_URL", "").strip()
    proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
    if proxies:
        print("[Exito Kitchen] Usando proxy residencial rotativo (EXITO_PROXY_URL)")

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
        print(f"[Exito Kitchen] Aviso warm-up: {e}")

    base_url = "https://www.exito.com/api/catalog_system/pub/products/search"
    queries = [("freidora", 6), ("licuadora", 6), ("cafetera", 6), ("microondas", 5), ("batidora", 5), ("arrocera", 4)]
    for q_term, max_pags in queries:
        for pagina in range(max_pags):
            desde = pagina * 50
            url = f"{base_url}?ft={q_term.replace(' ', '%20')}&_from={desde}&_to={desde+49}"
            try:
                r = session.get(url, headers=exito_headers, verify=False, timeout=25)
                if r.status_code in (200, 206):
                    data = r.json()
                else:
                    print(f"[Exito Kitchen] {q_term} p.{pagina} -> HTTP {r.status_code}")
                    break
                if not isinstance(data, list) or not data:
                    break
                for p in data:
                    titulo = p.get("productName", "")
                    marca_raw = p.get("brand", "")
                    if not es_kitchen_valido(titulo, marca_raw):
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
                                    "capacidad": extraer_capacidad_kitchen(titulo),
                                    "tecnologia": clasificar_subtipo_kitchen(titulo),
                                    "precio_lista": p_li,
                                    "precio_oferta": p_of
                                })
                if len(data) < 50:
                    break
                time.sleep(0.7)
            except Exception as e:
                print(f"[Exito Kitchen] Error en {q_term}: {e}")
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
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=freidora&hitsPerPage=150"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=licuadora&hitsPerPage=150"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=cafetera&hitsPerPage=150"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=microondas&hitsPerPage=150"}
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
                if not es_kitchen_valido(titulo, marca_raw):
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
                        'capacidad': extraer_capacidad_kitchen(titulo),
                        'tecnologia': clasificar_subtipo_kitchen(titulo),
                        'precio_lista': p_li,
                        'precio_oferta': p_of
                    })
    except Exception as e:
        print(f"[Alkosto Kitchen] Error: {e}")
    return items_out

def scrape_falabella():
    items_out = []
    seen_skus = set()
    urls_y_queries = [
        ("https://www.falabella.com.co/falabella-co/search?Ntt=freidora+de+aire&page={page}", 6),
        ("https://www.falabella.com.co/falabella-co/search?Ntt=licuadora&page={page}", 6),
        ("https://www.falabella.com.co/falabella-co/search?Ntt=cafetera&page={page}", 6),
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
                    if not es_kitchen_valido(titulo, marca_raw):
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
                            'capacidad': extraer_capacidad_kitchen(titulo),
                            'tecnologia': clasificar_subtipo_kitchen(titulo),
                            'precio_lista': p_li if p_li > 0 else p_of,
                            'precio_oferta': p_of
                        })
                time.sleep(0.6)
            except Exception as e:
                print(f"[Falabella Kitchen] Error p.{page}: {e}")
                break
    return items_out

def main():
    print(f"=== Iniciando monitoreo de precios Kitchen & Cooking {FECHA_HOY} ===")
    datos_hoy = []
    for nombre, fn in [('Jumbo', scrape_jumbo), ('Exito', scrape_exito), ('Alkosto', scrape_alkosto), ('Falabella', scrape_falabella)]:
        res = fn()
        print(f"{nombre}: {len(res)} productos Kitchen & Cooking extraídos")
        datos_hoy.extend(res)
        time.sleep(1.0)

    if not datos_hoy:
        print("No se extrajeron registros Kitchen hoy.")
        return

    df_hoy = pd.DataFrame(datos_hoy).drop_duplicates(subset=['fecha', 'retailer', 'sku'])
    archivo_csv = 'historico_kitchen.csv'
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
        'categoria': 'KITCHEN',
        'unidad': 'unit',
        'ultima_actualizacion': datetime.now(TZ_CO).strftime('%Y-%m-%d %H:%M:%S COT'),
        'fecha_corte': FECHA_HOY,
        'precios_hoy': df_a_records_limpios(df_hoy_dashboard),
        'historico': df_a_records_limpios(df_total.tail(6000))
    }
    with open('data_dashboard_kitchen.json', 'w', encoding='utf-8') as f:
        json.dump(export_json, f, ensure_ascii=False, indent=2, allow_nan=False)
    print("Guardados historico_kitchen.csv y data_dashboard_kitchen.json.")

if __name__ == '__main__':
    main()
