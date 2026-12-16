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
PRECIO_MINIMO = 450000

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-CO,es;q=0.9",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}

MARCAS = [
    'SAMSUNG', 'LG', 'HACEB', 'MABE', 'WHIRLPOOL', 'CHALLENGER', 'ELECTROLUX',
    'CENTRALES', 'HISENSE', 'KALLEY', 'FRIGIDAIRE', 'BOSCH', 'GENERAL ELECTRIC',
    'GE', 'INDURAMA', 'DAEWOO', 'PANASONIC', 'ABBA', 'HIBRIDO', 'TEKA', 'KITCHENAID'
]

EXCLUIDOS_ACCESORIOS = [
    'filtro', 'repuesto', 'base ', 'soporte', 'bandeja', 'cajon', 'cajón',
    'entrepaño', 'entrepano', 'puerta ', 'empaque', 'termostato', 'motor ',
    'compresor', 'tarjeta', 'bomba', 'ventilador', 'funda', 'forro', 'protector',
    'limpiador', 'lavadora', 'secadora', 'estufa', 'horno', 'microondas',
    'aire acondicionado', 'minisplit', 'dispensador de agua', 'organizador',
    'bolsa nevera', 'abrazadera'
]

def es_nevera_valida(titulo, marca_raw=''):
    t = (titulo or '').lower()
    m_raw = str(marca_raw or '').strip().upper()
    if m_raw in ['GENERICO', 'GENÉRICO', 'SIN MARCA']:
        return False
    if any(x in t for x in EXCLUIDOS_ACCESORIOS):
        return False
    return any(k in t for k in [
        'nevera', 'nevecon', 'nevecón', 'refrigerador', 'refrigeradora',
        'congelador', 'minibar', 'mini bar', 'cava', 'side by side', 'french door'
    ])

def extraer_litros(texto):
    if not texto:
        return None
    t = str(texto).lower()
    m = re.search(r'(\d{2,3})(?:[.,]\d+)?\s*(?:l\b|lt\b|lts\b|ltrs\b|ltros\b|litro\b|litros\b)', t)
    if m:
        val = int(m.group(1))
        if 40 <= val <= 900:
            return val
    m_pies = re.search(r'(\d{1,2}(?:[.,]\d+)?)\s*(?:pies|pie\b|cu\s*ft|ft3)', t)
    if m_pies:
        pies = float(m_pies.group(1).replace(',', '.'))
        val = int(round(pies * 28.3))
        if 40 <= val <= 900:
            return val
    m_code = re.search(r'\b(?:rt|rs|rf|rm|rb|rl|gs|ls|gm|lm|wt|wr|ww|cr|ne|nv|bc|bd|msl)(\d{2,3})\b', t)
    if m_code:
        val = int(m_code.group(1))
        if 40 <= val <= 900:
            return val
    return None

def extraer_litros_vtex(producto_dict, titulo):
    val = extraer_litros(titulo)
    if val:
        return val
    for item in producto_dict.get("items", []):
        val_i = extraer_litros(item.get("name", ""))
        if val_i:
            return val_i
    for spec_key in producto_dict.get("allSpecifications", []):
        if any(k in spec_key.lower() for k in ["capacidad", "litros", "volumen", "neto", "bruto"]):
            vals = producto_dict.get(spec_key, [])
            if vals:
                m_s = re.search(r'(\d{2,3})', str(vals[0]))
                if m_s:
                    val_s = int(m_s.group(1))
                    if 40 <= val_s <= 900:
                        return val_s
    return None

def normalizar_marca(marca_raw, titulo):
    texto = f"{marca_raw or ''} {titulo or ''}".upper()
    for m in MARCAS:
        if m in texto:
            return 'LG' if m == 'LG' else ('GE' if m == 'GE' else m.title())
    return str(marca_raw).strip().title() if marca_raw else 'Otra'

def clasificar_tecnologia(titulo, litros=None):
    t = (titulo or '').lower()
    if any(k in t for k in ['nevecon', 'nevecón', 'side by side', 'french door', 'multipuerta', '4 puertas', '3 puertas', 'europeo']):
        return 'Nevecón'
    if litros and litros >= 480:
        return 'Nevecón'
    if any(k in t for k in ['congelador', 'horizontal', 'vertical congelador']):
        return 'Congelador'
    if any(k in t for k in ['minibar', 'mini bar', 'cava']):
        return 'Minibar / Cava'
    if any(k in t for k in ['no frost', 'nofrost', 'sin escarcha', 'inverter']):
        return 'No Frost'
    return 'Convencional'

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

# ---------------------------------------------------------
# 1. JUMBO COLOMBIA (VTEX Legacy API)
# ---------------------------------------------------------
def scrape_jumbo():
    items_out = []
    seen_skus = set()
    queries = ['nevera', 'nevecon', 'congelador', 'minibar', 'refrigerador']
    for query in queries:
        for start in range(0, 250, 50):
            url = f"https://www.jumbocolombia.com/api/catalog_system/pub/products/search/{query}?_from={start}&_to={start+49}"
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
                    if not es_nevera_valida(titulo, marca_raw):
                        continue
                    litros = extraer_litros_vtex(p, titulo)
                    if not litros:
                        continue
                    for item in p.get('items', []):
                        p_of, p_li, tipo_v, vend_nom = obtener_mejor_oferta_vtex(item.get('sellers', []), 'Jumbo')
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
                                    'litros': litros,
                                    'tecnologia': clasificar_tecnologia(titulo, litros),
                                    'precio_lista': p_li,
                                    'precio_oferta': p_of
                                })
                if len(data) < 50:
                    break
                time.sleep(0.6)
            except Exception as e:
                print(f"[Jumbo REF] Error en {query}: {e}")
                break
    return items_out

# ---------------------------------------------------------
# 2. ÉXITO (Búsqueda VTEX ?ft= amplia)
# ---------------------------------------------------------
def scrape_exito():
    items_out = []
    seen_skus = set()

    session = requests.Session(impersonate="chrome")
    exito_headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "es-CO,es;q=0.9,en;q=0.8",
        "Referer": "https://www.exito.com/",
        "Origin": "https://www.exito.com",
    }

    try:
        session.get(
            "https://www.exito.com/",
            headers={"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"},
            verify=False,
            timeout=20
        )
        time.sleep(1.0)
    except Exception as e:
        print(f"[Exito REF] Aviso warm-up cookies: {e}")

    base_url = "https://www.exito.com/api/catalog_system/pub/products/search"
    queries = [
        ("nevera", 15),
        ("nevecon", 8),
        ("refrigerador", 8),
        ("congelador", 8),
        ("minibar", 4),
        ("side by side", 4),
        ("no frost", 6),
        ("inverter", 6),
    ]
    page_size = 50

    for q_term, max_pags in queries:
        q_enc = q_term.replace(" ", "%20")
        for pagina in range(max_pags):
            desde = pagina * page_size
            hasta = desde + page_size - 1
            url = f"{base_url}?ft={q_enc}&_from={desde}&_to={hasta}"
            try:
                r = session.get(url, headers=exito_headers, verify=False, timeout=25)
                if r.status_code in (200, 206):
                    data = r.json()
                elif r.status_code == 416:
                    break
                else:
                    print(f"[Exito REF] {q_term} p.{pagina} -> HTTP {r.status_code}")
                    break

                if not isinstance(data, list) or not data:
                    break

                agregados = 0
                for p in data:
                    titulo = p.get("productName", "")
                    marca_raw = p.get("brand", "")
                    if not es_nevera_valida(titulo, marca_raw):
                        continue
                    litros = extraer_litros_vtex(p, titulo)
                    if not litros:
                        continue
                    for item in p.get("items", []):
                        p_of, p_li, tipo_v, vend_nom = obtener_mejor_oferta_vtex(item.get("sellers", []), "Exito")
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
                                    "litros": litros,
                                    "tecnologia": clasificar_tecnologia(titulo, litros),
                                    "precio_lista": p_li,
                                    "precio_oferta": p_of
                                })
                                agregados += 1
                print(f"[Exito REF] {q_term} p.{pagina} -> {len(data)} crudos, {agregados} nuevos")
                if len(data) < page_size:
                    break
                time.sleep(0.8)
            except Exception as e:
                print(f"[Exito REF] Error en {q_term} p.{pagina}: {e}")
                break

    return items_out

# ---------------------------------------------------------
# 3. ALKOSTO (Algolia Direct Index)
# ---------------------------------------------------------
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
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=nevera&hitsPerPage=180"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=nevecon&hitsPerPage=140"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=congelador&hitsPerPage=100"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=minibar&hitsPerPage=80"}
        ]
    }
    try:
        r = requests.post(algolia_url, headers=algolia_headers, json=payload, verify=False, timeout=20)
        if r.status_code != 200:
            print(f"[Alkosto REF] Status {r.status_code}")
            return items_out
        for res_block in r.json().get('results', []):
            for h in res_block.get('hits', []):
                titulo = h.get('name_text_es') or h.get('name') or ''
                marca_raw = h.get('brand_text_es') or h.get('brand') or ''
                if not es_nevera_valida(titulo, marca_raw):
                    continue
                litros = extraer_litros(titulo)
                if not litros:
                    continue
                raw_precio = h.get('price_double') or h.get('lowestprice_double') or 0
                p_of = int(float(raw_precio or 0))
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
                        'litros': litros,
                        'tecnologia': clasificar_tecnologia(titulo, litros),
                        'precio_lista': p_li,
                        'precio_oferta': p_of
                    })
    except Exception as e:
        print(f"[Alkosto REF] Error: {e}")
    return items_out

# ---------------------------------------------------------
# 4. FALABELLA COLOMBIA (__NEXT_DATA__ JSON Extraction)
# ---------------------------------------------------------
def scrape_falabella():
    items_out = []
    seen_skus = set()
    urls_y_queries = [
        ("https://www.falabella.com.co/falabella-co/category/cat1040982/Neveras?page={page}", 20),
        ("https://www.falabella.com.co/falabella-co/search?Ntt=nevera&page={page}", 15),
        ("https://www.falabella.com.co/falabella-co/search?Ntt=nevecon&page={page}", 8),
        ("https://www.falabella.com.co/falabella-co/search?Ntt=congelador&page={page}", 6),
        ("https://www.falabella.com.co/falabella-co/search?Ntt=refrigerador&page={page}", 6),
    ]
    for url_tmpl, max_pages in urls_y_queries:
        for page in range(1, max_pages + 1):
            url = url_tmpl.format(page=page)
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
                agregados_p = 0
                for p in results:
                    titulo = p.get('displayName', '')
                    marca_raw = p.get('brand', '')
                    if not es_nevera_valida(titulo, marca_raw):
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
                            'litros': litros,
                            'tecnologia': clasificar_tecnologia(titulo, litros),
                            'precio_lista': p_li if p_li > 0 else p_of,
                            'precio_oferta': p_of
                        })
                        agregados_p += 1
                if agregados_p == 0 and page > 2:
                    break
                time.sleep(0.6)
            except Exception as e:
                print(f"[Falabella REF] Error p.{page}: {e}")
                break
    return items_out

def main():
    print(f"=== Iniciando monitoreo de precios Neveras (REF) {FECHA_HOY} ===")
    datos_hoy = []
    for nombre, fn in [
        ('Jumbo', scrape_jumbo),
        ('Exito', scrape_exito),
        ('Alkosto', scrape_alkosto),
        ('Falabella', scrape_falabella)
    ]:
        res = fn()
        print(f"{nombre}: {len(res)} Neveras/Nevecones extraídos")
        if res:
            print(f"   Ejemplo -> {res[0]['marca']} | {res[0]['litros']}L | {res[0]['tecnologia']} | {res[0]['tipo_vendedor']} | ${res[0]['precio_oferta']:,}")
        datos_hoy.extend(res)
        time.sleep(1.2)

    if not datos_hoy:
        print("No se extrajeron registros REF hoy.")
        return

    df_hoy = pd.DataFrame(datos_hoy).drop_duplicates(subset=['fecha', 'retailer', 'sku'])

    archivo_csv = 'historico_neveras.csv'
    if os.path.exists(archivo_csv):
        df_hist = pd.read_csv(archivo_csv)
        retailers_activos = df_hoy['retailer'].unique().tolist()
        df_hist = df_hist[~((df_hist['fecha'] == FECHA_HOY) & (df_hist['retailer'].isin(retailers_activos)))]
        df_total = pd.concat([df_hist, df_hoy], ignore_index=True)
    else:
        df_total = df_hoy

    if 'tipo_vendedor' not in df_total.columns:
        df_total['tipo_vendedor'] = 'Directo (1P)'
    else:
        df_total['tipo_vendedor'] = df_total['tipo_vendedor'].fillna('Directo (1P)')

    if 'vendedor' not in df_total.columns:
        df_total['vendedor'] = df_total['retailer']
    else:
        df_total['vendedor'] = df_total['vendedor'].fillna(df_total['retailer'])

    df_total.to_csv(archivo_csv, index=False, encoding='utf-8-sig')

    df_hoy_dashboard = df_total[df_total['fecha'] == FECHA_HOY].drop_duplicates(subset=['retailer', 'sku'])
    print(f"\nCSV histórico REF guardado: {len(df_total)} registros totales ({len(df_hoy_dashboard)} hoy).")

    df_hoy_clean = df_hoy_dashboard.where(pd.notnull(df_hoy_dashboard), None)
    df_total_clean = df_total.tail(6000).where(pd.notnull(df_total.tail(6000)), None)

    export_json = {
        'categoria': 'REF',
        'unidad': 'L',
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
