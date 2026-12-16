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

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-CO,es;q=0.9",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}

MARCAS = [
    'SAMSUNG', 'LG', 'SONY', 'HISENSE', 'TCL', 'CHALLENGER', 'KALLEY',
    'PANASONIC', 'PHILIPS', 'JBL', 'BOSE', 'SONOS', 'HARMAN KARDON',
    'AIWA', 'HYUNDAI', 'CAIXUN', 'IFFALCON', 'SANKEY', 'FLY'
]

EXCLUIDOS_ACCESORIOS = [
    'soporte', 'control remoto', 'control ', 'pedestal', 'pared', 'ruedas',
    'brazo ', 'base ', 'mesa tv', 'mueble', 'cable ', 'antena', 'decodificador',
    'chromecast', 'fire tv', 'roku', 'xiaomi tv stick', 'tv box', 'funda', 'forro',
    'protector', 'limpiador', 'audifonos', 'audífonos', 'microfono', 'micrófono',
    'proyector', 'camara', 'cámara', 'reloj', 'nevera', 'lavadora', 'secadora',
    'adaptador', 'conector', 'splitter', 'hdmi', 'bateria', 'batería', 'pila'
]

INICIO_TV = re.compile(r'^\s*(?:combo\s+)?(?:televisor|smart\s*tv|tv(?!\s*(?:box|stick))|pantalla(?!\s+para))\b')
INICIO_AUDIO = re.compile(r'^\s*(?:combo\s+)?(?:barra de sonido|soundbar|torre de sonido|minicomponente|equipo de sonido|teatro en casa)\b')

def es_accesorio(titulo):
    t = titulo.lower()
    if INICIO_TV.search(t) or INICIO_AUDIO.search(t):
        return False
    return any(x in t for x in EXCLUIDOS_ACCESORIOS)

def es_audio(titulo):
    t = titulo.lower()
    if INICIO_TV.search(t) or es_accesorio(t):
        return False
    return any(k in t for k in [
        'barra de sonido', 'soundbar', 'torre de sonido', 'minicomponente',
        'equipo de sonido', 'teatro en casa', 'subwoofer'
    ])

def es_tv_audio_valido(titulo, marca_raw=''):
    t = titulo.lower()
    m_raw = str(marca_raw or '').strip().upper()
    if m_raw in ['GENERICO', 'GENÉRICO', 'SIN MARCA', '']:
        return False
    if es_accesorio(t):
        return False
    es_tv = any(k in t for k in [
        'televisor', 'smart tv', 'qled', 'oled', 'qned', 'nanocell',
        'mini led', 'miniled', 'uled', 'crystal', 'uhd', 'full hd', 'fhd', 'pulgadas'
    ])
    return es_tv or es_audio(titulo)

def extraer_capacidad_tv_audio(texto):
    """Extrae pulgadas (24-105) para TV o Watts RMS (50-2500) para Audio."""
    if not texto:
        return None
    t = texto.lower()

    if es_audio(t):
        m_w = re.search(r'(\d{2,4})\s*(?:w\b|watts\b|vatios\b|rms\b)', t)
        if m_w:
            val = int(m_w.group(1))
            if 50 <= val <= 2500:
                return val
        return None

    m_in = re.search(r'(\d{2,3})(?:[.,]\d+)?\s*(?:"|\'\'|″|”|pulgadas\b|pulg\b|in\b)', t)
    if m_in:
        val = int(m_in.group(1))
        if 24 <= val <= 105:
            return val

    m_tv_num = re.search(r'(?:televisor|smart tv|tv)\s+(?:[a-z0-9]+\s+){0,2}(\d{2,3})\b', t)
    if m_tv_num:
        val = int(m_tv_num.group(1))
        if 24 <= val <= 105:
            return val

    m_code = re.search(r'\b(?:un|qn)?(24|32|40|42|43|48|50|55|58|60|65|70|75|77|83|85|98|100)(?=(?:qled|oled|qned|uled|uhd|fhd|hd|[a-z]{1,3}\d))', t)
    if m_code:
        return int(m_code.group(1))

    return None

def extraer_capacidad_exito(producto_dict, titulo):
    val = extraer_capacidad_tv_audio(titulo)
    if val:
        return val
    for item in producto_dict.get("items", []):
        val_item = extraer_capacidad_tv_audio(item.get("name", ""))
        if val_item:
            return val_item
    for spec_key in producto_dict.get("allSpecifications", []):
        if any(k in spec_key.lower() for k in ["pulgadas", "tamaño", "pantalla", "potencia", "watts"]):
            vals = producto_dict.get(spec_key, [])
            if vals:
                m_spec = re.search(r'(\d{2,4})', str(vals[0]))
                if m_spec:
                    val_spec = int(m_spec.group(1))
                    if (not es_audio(titulo) and 24 <= val_spec <= 105) or (es_audio(titulo) and 50 <= val_spec <= 2500):
                        return val_spec
    return None

def normalizar_marca(marca_raw, titulo):
    for texto in (str(marca_raw or '').upper(), str(titulo or '').upper()):
        for m in MARCAS:
            if re.search(rf'\b{re.escape(m)}\b', texto):
                return m if m in ['LG', 'TCL', 'JBL'] else m.title()
    return str(marca_raw).strip().title() if marca_raw else 'Otra'

def avisar_descarte(retailer, titulo, motivo):
    if 'hisense' in titulo.lower():
        print(f"   [descartado {retailer}] {motivo}: {titulo}")

def clasificar_tech_tv_audio(titulo):
    t = titulo.lower()
    if es_audio(t):
        return 'Audio / Soundbar'
    if 'oled' in t:
        return 'OLED'
    if any(k in t for k in ['mini led', 'miniled', 'qned', 'neo qled']):
        return 'Mini LED / QNED'
    if any(k in t for k in ['qled', 'uled']):
        return 'QLED'
    if any(k in t for k in ['4k', 'uhd', 'ultra hd', 'nanocell', 'crystal']):
        return '4K UHD'
    return 'HD / FHD'

def obtener_mejor_oferta_vtex(sellers, retailer_nombre, precio_minimo=350000):
    """Evalúa todos los sellers de VTEX y devuelve el ganador de Buy Box + si es Directo (1P) o Marketplace (3P)."""
    mejor_oferta = None
    mejor_lista = None
    tipo_vendedor = 'Directo (1P)'
    vendedor_nombre = retailer_nombre

    for s in sellers:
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
    for query in ['hisense', 'televisor', 'barra de sonido', 'torre de sonido']:
        for start in range(0, 150, 50):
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
                    if not es_tv_audio_valido(titulo, marca_raw):
                        avisar_descarte('Jumbo', titulo, 'filtro')
                        continue
                    cap = extraer_capacidad_tv_audio(titulo)
                    if not cap:
                        avisar_descarte('Jumbo', titulo, 'sin capacidad')
                        continue
                    for item in p.get('items', []):
                        p_of, p_li, tipo_v, vend_nom = obtener_mejor_oferta_vtex(item.get('sellers', []), 'Jumbo', 350000)
                        if p_of:
                            sku_val = str(p.get('productReference') or item.get('itemId') or p.get('productId'))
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
                                    'capacidad': cap,
                                    'tecnologia': clasificar_tech_tv_audio(titulo),
                                    'precio_lista': p_li,
                                    'precio_oferta': p_of
                                })
                            break
            except Exception as e:
                print(f"[Jumbo TV] Error: {e}")
    return items_out

# ---------------------------------------------------------
# 2. ÉXITO (Búsqueda VTEX ?ft= amplia para cubrir marcas como Hisense)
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
        print(f"[Exito TV] Aviso warm-up cookies: {e}")

    def procesar_productos_vtex(lista_productos):
        agregados = 0
        pasaron_filtro = 0
        pasaron_cap = 0
        for p in lista_productos:
            titulo = p.get("productName", "")
            marca_raw = p.get("brand", "")
            if not es_tv_audio_valido(titulo, marca_raw):
                avisar_descarte('Exito', titulo, 'filtro')
                continue
            pasaron_filtro += 1
            cap = extraer_capacidad_exito(p, titulo)
            if not cap:
                avisar_descarte('Exito', titulo, 'sin capacidad')
                continue
            pasaron_cap += 1

            marca = normalizar_marca(marca_raw, titulo)
            product_id = str(p.get("productId") or "")

            for item in p.get("items", []):
                p_of, p_li, tipo_v, vend_nom = obtener_mejor_oferta_vtex(item.get("sellers", []), "Exito", 350000)
                if p_of:
                    item_id = str(item.get("itemId") or "")
                    sku_val = item_id or str(p.get("productReference") or product_id)
                    dedup_key = f"{sku_val}_{tipo_v}"
                    if dedup_key not in seen_skus:
                        seen_skus.add(dedup_key)
                        items_out.append({
                            "fecha": FECHA_HOY,
                            "retailer": "Exito",
                            "tipo_vendedor": tipo_v,
                            "vendedor": vend_nom,
                            "marca": marca,
                            "sku": sku_val,
                            "nombre": titulo.strip(),
                            "capacidad": cap,
                            "tecnologia": clasificar_tech_tv_audio(titulo),
                            "precio_lista": p_li,
                            "precio_oferta": p_of
                        })
                        agregados += 1
                    break
        return agregados, pasaron_filtro, pasaron_cap

    base_url = "https://www.exito.com/api/catalog_system/pub/products/search"
    queries = [
        ("hisense", 3),
        ("televisor", 5),
        ("smart tv", 3),
        ("qled", 3),
        ("barra de sonido", 2),
        ("torre de sonido", 2),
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
                    print(f"[Exito TV] {q_term} p.{pagina} -> HTTP {r.status_code}")
                    break

                if not isinstance(data, list) or not data:
                    break

                n_ok, n_filt, n_cap = procesar_productos_vtex(data)
                print(f"[Exito TV] {q_term} p.{pagina} -> crudos={len(data)}, filtro={n_filt}, cap={n_cap}, precio_ok={n_ok}")
                if len(data) < page_size:
                    break
                time.sleep(1.0)
            except Exception as e:
                print(f"[Exito TV] Error en {q_term} p.{pagina}: {e}")
                break

    if items_out:
        marcas_cnt = pd.Series([x['marca'] for x in items_out]).value_counts().to_dict()
        print(f"[Exito TV] Marcas extraídas: {marcas_cnt}")

    return items_out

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
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=hisense&hitsPerPage=200"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=televisor&hitsPerPage=300"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=barra de sonido&hitsPerPage=60"}
        ]
    }
    try:
        r = requests.post(algolia_url, headers=algolia_headers, json=payload, verify=False, timeout=20)
        if r.status_code != 200:
            print(f"[Alkosto TV] Status {r.status_code}")
            return items_out
        for res_block in r.json().get('results', []):
            for h in res_block.get('hits', []):
                titulo = h.get('name_text_es') or h.get('name') or ''
                marca_raw = h.get('brand_text_es', '')
                if not es_tv_audio_valido(titulo, marca_raw):
                    avisar_descarte('Alkosto', titulo, 'filtro')
                    continue
                cap = extraer_capacidad_tv_audio(titulo)
                if not cap:
                    avisar_descarte('Alkosto', titulo, 'sin capacidad')
                    continue
                p_of = int(float(h.get('lowestprice_double') or h.get('price_double') or 0))
                p_li = int(float(h.get('price_double') or p_of))
                if p_of >= 350000:
                    items_out.append({
                        'fecha': FECHA_HOY,
                        'retailer': 'Alkosto',
                        'tipo_vendedor': 'Directo (1P)',
                        'vendedor': 'Alkosto',
                        'marca': normalizar_marca(marca_raw, titulo),
                        'sku': str(h.get('code_string') or h.get('objectID')),
                        'nombre': titulo.strip(),
                        'capacidad': cap,
                        'tecnologia': clasificar_tech_tv_audio(titulo),
                        'precio_lista': p_li,
                        'precio_oferta': p_of
                    })
    except Exception as e:
        print(f"[Alkosto TV] Error: {e}")
    return items_out

# ---------------------------------------------------------
# 4. FALABELLA COLOMBIA (__NEXT_DATA__ JSON Extraction)
# ---------------------------------------------------------
def scrape_falabella():
    items_out = []
    for query in ['televisor+hisense', 'televisor', 'barra+de+sonido']:
        max_pages = 2 if query == 'barra+de+sonido' else 5
        for page in range(1, max_pages + 1):
            url = f"https://www.falabella.com.co/falabella-co/search?Ntt={query}&page={page}"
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
                    marca_raw = p.get('brand', '')
                    if not es_tv_audio_valido(titulo, marca_raw):
                        avisar_descarte('Falabella', titulo, 'filtro')
                        continue
                    cap = extraer_capacidad_tv_audio(titulo)
                    if not cap:
                        avisar_descarte('Falabella', titulo, 'sin capacidad')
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
                    if p_of >= 350000:
                        items_out.append({
                            'fecha': FECHA_HOY,
                            'retailer': 'Falabella',
                            'tipo_vendedor': 'Directo (1P)' if es_directo else 'Marketplace (3P)',
                            'vendedor': 'Falabella' if es_directo else seller_fala,
                            'marca': normalizar_marca(marca_raw, titulo),
                            'sku': str(p.get('skuId') or p.get('productId')),
                            'nombre': titulo.strip(),
                            'capacidad': cap,
                            'tecnologia': clasificar_tech_tv_audio(titulo),
                            'precio_lista': p_li if p_li > 0 else p_of,
                            'precio_oferta': p_of
                        })
            except Exception as e:
                print(f"[Falabella TV] Error {query} p.{page}: {e}")
                break
    return items_out

def main():
    print(f"=== Iniciando monitoreo de precios TV & Audio {FECHA_HOY} ===")
    datos_hoy = []
    for nombre, fn in [
        ('Jumbo', scrape_jumbo),
        ('Exito', scrape_exito),
        ('Alkosto', scrape_alkosto),
        ('Falabella', scrape_falabella)
    ]:
        res = fn()
        print(f"{nombre}: {len(res)} TVs/Audio extraídos")
        if res:
            unit_lbl = 'W' if res[0]['tecnologia'] == 'Audio / Soundbar' else '"'
            print(f"   Ejemplo -> {res[0]['marca']} | {res[0]['capacidad']}{unit_lbl} | {res[0]['tecnologia']} | {res[0]['tipo_vendedor']} | ${res[0]['precio_oferta']:,}")
        datos_hoy.extend(res)
        time.sleep(1.5)

    if not datos_hoy:
        print("No se extrajeron registros TV hoy.")
        return

    df_hoy = pd.DataFrame(datos_hoy).drop_duplicates(subset=['fecha', 'retailer', 'sku'])

    archivo_csv = 'historico_tv.csv'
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

    df_total['marca'] = [normalizar_marca('', n) if normalizar_marca('', n) != 'Otra' else m
                         for n, m in zip(df_total['nombre'], df_total['marca'])]

    df_total.to_csv(archivo_csv, index=False, encoding='utf-8-sig')

    df_hoy_dashboard = df_total[df_total['fecha'] == FECHA_HOY].drop_duplicates(subset=['retailer', 'sku'])
    print(f"\nCSV histórico TV guardado: {len(df_total)} registros totales ({len(df_hoy_dashboard)} hoy).")

    df_hoy_clean = df_hoy_dashboard.where(pd.notnull(df_hoy_dashboard), None)
    df_total_clean = df_total.tail(6000).where(pd.notnull(df_total.tail(6000)), None)

    export_json = {
        'categoria': 'TV',
        'unidad': 'in',
        'ultima_actualizacion': datetime.now(TZ_CO).strftime('%Y-%m-%d %H:%M:%S COT'),
        'fecha_corte': FECHA_HOY,
        'precios_hoy': df_hoy_clean.to_dict(orient='records'),
        'historico': df_total_clean.to_dict(orient='records')
    }
    with open('data_dashboard_tv.json', 'w', encoding='utf-8') as f:
        json.dump(export_json, f, ensure_ascii=False, indent=2, allow_nan=False)
    print("JSON generado: data_dashboard_tv.json listo para el dashboard.")

if __name__ == '__main__':
    main()
