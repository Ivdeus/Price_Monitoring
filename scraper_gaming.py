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
PRECIO_MINIMO = 50000

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-CO,es;q=0.9",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}

MARCAS = [
    'SONY', 'PLAYSTATION', 'NINTENDO', 'MICROSOFT', 'XBOX', 'ASUS', 'ROG',
    'SAMSUNG', 'LG', 'ACER', 'MSI', 'HP', 'LENOVO', 'DELL', 'ALIENWARE',
    'HYPERX', 'LOGITECH', 'RAZER', 'STEELSERIES', 'CORSAIR', 'TURTLE BEACH',
    'ASTRO', 'REDRAGON', 'VSG', 'KRONOS', 'GIGABYTE', 'BENQ', 'AOC', 'VIEWSONIC',
    'PHILIPS', 'JBL', 'POWERA', 'HORI', 'SCUF', 'NUBWO', 'ONIKUMA', 'DOBE', 'IPEGA'
]

MARCAS_UPPER = {'LG', 'HP', 'MSI', 'AOC', 'VSG', 'JBL', 'ROG'}

EXCLUIDOS_GAMING = [
    'funda', 'forro', 'estuche', 'case ', 'carcasa', 'skin', 'sticker', 'calcomania',
    'protector de pantalla', 'protectores de pantalla', 'vidrio templado', 'mica ',
    'adaptador', 'soporte', 'stand ', 'brazo ', 'silla', 'escritorio', 'mesa ',
    'control remoto', 'control para tv', 'control universal',
    'alfombrilla', 'mousepad', 'teclado', 'mouse ', 'webcam', 'capturadora',
    'micrófono', 'microfono', 'streaming', 'camara', 'cámara', 'nevera', 'lavadora',
    'televisor', 'smart tv', 'repuesto', 'joystick grip', 'gomas', 'capuchon',
    'banana boat', 'sun pro', 'protector solar', 'bloqueador', 'locion', 'loción',
    'fps50', 'fps 50', 'control brillo', 'citofono', 'citófono', 'tripode', 'trípode',
    'multitoma', 'supresor de picos', 'powerbank', 'power bank', 'bateria extraible',
    'batería extraíble', 'bateria externa', 'batería externa', 'videojuego ',
    'juegos clasicos', 'juegos clásicos', 'mini consola', 'miniconsola',
    'remastered', 'far cry', 'immortals fenyx', 'paw patrol', 'big buck hunter',
    'brick games', 'parlante', 'parlantes', 'control plagas'
]


def limpiar_sku(val):
    return re.sub(r'\.0$', '', str(val or '').strip())


def es_estacion_carga(t):
    return any(k in t for k in [
        'estacion de carga', 'estación de carga', 'base de carga', 'base cargadora',
        'base cargador', 'dock de carga', 'cargador para control', 'cargador de controles',
        'estación cargadora', 'estacion cargadora', 'charging station', 'charging dock'
    ])


def es_consola_principal(t):
    if re.search(r'\b(consola|steam deck|rog ally|legion go)\b', t):
        if not re.search(r'\b(para|compatible con)\s+(la\s+)?consola\b', t):
            return True
    if any(k in t for k in [
        'ps5', 'playstation 5', 'playstation 4', 'ps4 pro',
        'xbox series x', 'xbox series s',
        'nintendo switch oled', 'nintendo switch lite', 'nintendo switch 2'
    ]):
        if not re.search(r'\b(para|compatible con|control|mando|estacion|estación|base|dock|funda|forro|cable|audifono|audífono)\b', t):
            return True
    return False


def clasificar_subcategoria_gaming(titulo):
    t = (titulo or '').lower()
    if es_consola_principal(t):
        return 'Consolas'
    if any(k in t for k in ['audifono', 'audífono', 'diadema', 'headset', 'casco gamer', 'auricular']):
        return 'Audífonos'
    if es_estacion_carga(t):
        return 'Estaciones de Carga'
    if any(k in t for k in ['control ', 'mando ', 'gamepad', 'dualsense', 'dualshock', 'joy con', 'joy-con', 'pro controller', 'joystick']):
        return 'Controles'
    if any(k in t for k in ['monitor', 'pantalla gamer']):
        return 'Monitores'
    return None


def es_gaming_valido(titulo, marca_raw=''):
    t = (titulo or '').lower()
    m_raw = str(marca_raw or '').strip().upper()
    if m_raw in ['GENERICO', 'GENÉRICO', 'SIN MARCA', 'BANANA BOAT', 'SUN PRO', 'LIGHTBEK']:
        return False
    if any(x in t for x in EXCLUIDOS_GAMING):
        return False
    if re.search(r'\b\d{2,4}\s*juegos\b', t):
        return False
    if re.search(r'\bpara\s+(consola|nintendo|switch|ps5|ps4|xbox)\b', t):
        if not (es_estacion_carga(t) or any(k in t for k in ['audifono', 'audífono', 'diadema', 'headset', 'control ', 'mando ', 'gamepad', 'dualsense', 'joy con', 'joy-con'])):
            return False
    if es_estacion_carga(t):
        return any(g in t for g in ['ps5', 'ps4', 'dualsense', 'dualshock', 'xbox', 'switch', 'joy con', 'joy-con', 'control', 'consola'])
    return clasificar_subcategoria_gaming(titulo) is not None


def extraer_capacidad_gaming(texto, subcat):
    if subcat != 'Monitores' or not texto:
        return 1
    t = str(texto).lower()
    m_in = re.search(r'(\d{2})(?:[.,]\d)?\s*(?:"|\'\'|″|pulgadas\b|pulg\b|in\b)', t)
    if m_in:
        val = int(m_in.group(1))
        if 21 <= val <= 49:
            return val
    return 1


def normalizar_marca(marca_raw, titulo=''):
    texto = f"{marca_raw or ''} {titulo or ''}".upper()
    for m in MARCAS:
        if re.search(r'\b' + re.escape(m) + r'\b', texto):
            return m if m in MARCAS_UPPER else m.title()
    return str(marca_raw).strip().title() if marca_raw else 'Otra'


def obtener_ofertas_vtex(sellers, retailer_nombre, precio_minimo=PRECIO_MINIMO):
    oferta_1p = None
    oferta_3p = None

    for s in sellers or []:
        oferta = s.get("commertialOffer", {})
        p_of = int(float(oferta.get("Price") or 0))
        p_li = int(float(oferta.get("ListPrice") or p_of))
        if p_of < precio_minimo:
            continue

        s_id = str(s.get("sellerId") or "1").strip()
        s_name = str(s.get("sellerName") or retailer_nombre).strip()
        es_1p = (s_id == "1") or any(k in s_name.lower() for k in ["exito", "éxito", "jumbo", "cencosud"])

        cand = (
            p_of,
            p_li if p_li > 0 else p_of,
            'Directo (1P)' if es_1p else 'Marketplace (3P)',
            retailer_nombre if es_1p else s_name
        )
        if es_1p:
            if oferta_1p is None or p_of < oferta_1p[0]:
                oferta_1p = cand
        else:
            if oferta_3p is None or p_of < oferta_3p[0]:
                oferta_3p = cand

    resultados = []
    if oferta_1p:
        resultados.append(oferta_1p)
    if oferta_3p:
        resultados.append(oferta_3p)
    return resultados


def df_a_records_limpios(df):
    return json.loads(df.to_json(orient='records'))


def scrape_jumbo():
    items_out = []
    seen_keys = set()
    queries = [
        'consola', 'playstation', 'playstation 5', 'ps5', 'xbox',
        'nintendo switch', 'monitor gamer', 'audifonos gamer',
        'control ps5', 'control xbox', 'base de carga ps5'
    ]
    for query in queries:
        for start in range(0, 150, 50):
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
                    if not es_gaming_valido(titulo, marca_raw):
                        continue
                    subcat = clasificar_subcategoria_gaming(titulo)
                    if not subcat:
                        continue
                    cap = extraer_capacidad_gaming(titulo, subcat)
                    for item in p.get('items', []):
                        ofertas = obtener_ofertas_vtex(item.get('sellers', []), 'Jumbo', PRECIO_MINIMO)
                        sku_val = limpiar_sku(item.get('itemId') or p.get('productReference') or p.get('productId'))
                        for p_of, p_li, tipo_v, vend_nom in ofertas:
                            key = (sku_val, tipo_v)
                            if sku_val and key not in seen_keys:
                                seen_keys.add(key)
                                items_out.append({
                                    'fecha': FECHA_HOY,
                                    'retailer': 'Jumbo',
                                    'tipo_vendedor': tipo_v,
                                    'vendedor': vend_nom,
                                    'marca': normalizar_marca(marca_raw, titulo),
                                    'sku': sku_val,
                                    'nombre': titulo.strip(),
                                    'capacidad': cap,
                                    'tecnologia': subcat,
                                    'precio_lista': p_li,
                                    'precio_oferta': p_of
                                })
                if len(data) < 50:
                    break
                time.sleep(0.6)
            except Exception as e:
                print(f"[Jumbo GAMING] Error en {query}: {e}")
                break
    return items_out


def scrape_exito():
    items_out = []
    seen_keys = set()

    proxy_url = os.environ.get("EXITO_PROXY_URL", "").strip()
    proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
    if proxies:
        print("[Exito GAMING] Usando proxy residencial rotativo (EXITO_PROXY_URL)")

    session = requests.Session(impersonate="chrome124", proxies=proxies)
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
        print(f"[Exito GAMING] Aviso warm-up cookies: {e}")

    base_url = "https://www.exito.com/api/catalog_system/pub/products/search"
    queries = [
        ("consola videojuegos", 4),
        ("playstation", 3),
        ("playstation 5", 3),
        ("ps5", 3),
        ("xbox series", 3),
        ("nintendo switch", 3),
        ("monitor gamer", 5),
        ("audifonos gamer", 5),
        ("control gamer", 4),
        ("dualsense", 2),
        ("estacion de carga ps5", 2),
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
                    print(f"[Exito GAMING] {q_term} p.{pagina} -> HTTP {r.status_code}")
                    break

                if not isinstance(data, list) or not data:
                    break

                agregados = 0
                for p in data:
                    titulo = p.get("productName", "")
                    marca_raw = p.get("brand", "")
                    if not es_gaming_valido(titulo, marca_raw):
                        continue
                    subcat = clasificar_subcategoria_gaming(titulo)
                    if not subcat:
                        continue
                    cap = extraer_capacidad_gaming(titulo, subcat)
                    for item in p.get("items", []):
                        ofertas = obtener_ofertas_vtex(item.get("sellers", []), "Exito", PRECIO_MINIMO)
                        sku_val = limpiar_sku(item.get("itemId") or p.get("productReference") or p.get("productId"))
                        for p_of, p_li, tipo_v, vend_nom in ofertas:
                            key = (sku_val, tipo_v)
                            if sku_val and key not in seen_keys:
                                seen_keys.add(key)
                                items_out.append({
                                    "fecha": FECHA_HOY,
                                    "retailer": "Exito",
                                    "tipo_vendedor": tipo_v,
                                    "vendedor": vend_nom,
                                    "marca": normalizar_marca(marca_raw, titulo),
                                    "sku": sku_val,
                                    "nombre": titulo.strip(),
                                    "capacidad": cap,
                                    "tecnologia": subcat,
                                    "precio_lista": p_li,
                                    "precio_oferta": p_of
                                })
                                agregados += 1
                print(f"[Exito GAMING] {q_term} p.{pagina} -> {len(data)} crudos, {agregados} nuevos")
                if len(data) < page_size:
                    break
                time.sleep(0.8)
            except Exception as e:
                print(f"[Exito GAMING] Error en {q_term} p.{pagina}: {e}")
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
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=consola&hitsPerPage=100"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=playstation&hitsPerPage=80"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=monitor gamer&hitsPerPage=100"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=diadema gamer&hitsPerPage=100"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=control ps5 xbox&hitsPerPage=100"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=estacion de carga ps5&hitsPerPage=50"}
        ]
    }
    try:
        r = requests.post(algolia_url, headers=algolia_headers, json=payload, verify=False, timeout=20)
        if r.status_code != 200:
            print(f"[Alkosto GAMING] Status {r.status_code}")
            return items_out
        for res_block in r.json().get('results', []):
            for h in res_block.get('hits', []):
                titulo = h.get('name_text_es') or h.get('name') or ''
                marca_raw = h.get('brand_text_es') or h.get('brand') or ''
                if not es_gaming_valido(titulo, marca_raw):
                    continue
                subcat = clasificar_subcategoria_gaming(titulo)
                if not subcat:
                    continue
                cap = extraer_capacidad_gaming(titulo, subcat)
                raw_precio = h.get('price_double') or h.get('lowestprice_double') or 0
                p_of = int(float(raw_precio or 0))
                p_li = int(float(h.get('price_double') or p_of))
                sku_val = limpiar_sku(h.get('code_string') or h.get('objectID'))
                if p_of >= PRECIO_MINIMO and sku_val and sku_val not in seen_skus:
                    seen_skus.add(sku_val)
                    items_out.append({
                        'fecha': FECHA_HOY,
                        'retailer': 'Alkosto',
                        'tipo_vendedor': 'Directo (1P)',
                        'vendedor': 'Alkosto',
                        'marca': normalizar_marca(marca_raw, titulo),
                        'sku': sku_val,
                        'nombre': titulo.strip(),
                        'capacidad': cap,
                        'tecnologia': subcat,
                        'precio_lista': p_li,
                        'precio_oferta': p_of
                    })
    except Exception as e:
        print(f"[Alkosto GAMING] Error: {e}")
    return items_out


def scrape_falabella():
    items_out = []
    seen_skus = set()
    queries = [
        ('consola+videojuegos', 6),
        ('playstation+5', 4),
        ('monitor+gamer', 6),
        ('audifonos+gamer', 6),
        ('control+ps5', 4),
        ('control+xbox', 4),
        ('base+carga+ps5', 2),
    ]
    for query, max_pages in queries:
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
                agregados_p = 0
                for p in results:
                    titulo = p.get('displayName', '')
                    marca_raw = p.get('brand', '')
                    if not es_gaming_valido(titulo, marca_raw):
                        continue
                    subcat = clasificar_subcategoria_gaming(titulo)
                    if not subcat:
                        continue
                    cap = extraer_capacidad_gaming(titulo, subcat)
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
                    sku_val = limpiar_sku(p.get('skuId') or p.get('productId'))
                    if p_of >= PRECIO_MINIMO and sku_val and sku_val not in seen_skus:
                        seen_skus.add(sku_val)
                        items_out.append({
                            'fecha': FECHA_HOY,
                            'retailer': 'Falabella',
                            'tipo_vendedor': 'Directo (1P)' if es_directo else 'Marketplace (3P)',
                            'vendedor': 'Falabella' if es_directo else seller_fala,
                            'marca': normalizar_marca(marca_raw, titulo),
                            'sku': sku_val,
                            'nombre': titulo.strip(),
                            'capacidad': cap,
                            'tecnologia': subcat,
                            'precio_lista': p_li if p_li > 0 else p_of,
                            'precio_oferta': p_of
                        })
                        agregados_p += 1
                if agregados_p == 0 and page > 2:
                    break
                time.sleep(0.6)
            except Exception as e:
                print(f"[Falabella GAMING] Error {query} p.{page}: {e}")
                break
    return items_out


def main():
    print(f"=== Iniciando monitoreo de precios Gaming {FECHA_HOY} ===")
    datos_hoy = []
    for nombre, fn in [
        ('Jumbo', scrape_jumbo),
        ('Exito', scrape_exito),
        ('Alkosto', scrape_alkosto),
        ('Falabella', scrape_falabella)
    ]:
        res = fn()
        print(f"{nombre}: {len(res)} ofertas Gaming extraídas")
        if res:
            print(f"   Ejemplo -> {res[0]['marca']} | {res[0]['tecnologia']} | {res[0]['tipo_vendedor']} | ${res[0]['precio_oferta']:,}")
        datos_hoy.extend(res)
        time.sleep(1.2)

    if not datos_hoy:
        print("No se extrajeron registros Gaming hoy.")
        return

    df_hoy = pd.DataFrame(datos_hoy).drop_duplicates(subset=['fecha', 'retailer', 'sku', 'tipo_vendedor'])

    archivo_csv = 'historico_gaming.csv'
    if os.path.exists(archivo_csv):
        df_hist = pd.read_csv(archivo_csv)
        df_hist['sku'] = df_hist['sku'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
        retailers_activos = df_hoy['retailer'].unique().tolist()
        df_hist = df_hist[~((df_hist['fecha'] == FECHA_HOY) & (df_hist['retailer'].isin(retailers_activos)))]
        df_total = pd.concat([df_hist, df_hoy], ignore_index=True)
    else:
        df_total = df_hoy

    df_total['sku'] = df_total['sku'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
    if 'tipo_vendedor' not in df_total.columns:
        df_total['tipo_vendedor'] = 'Directo (1P)'
    else:
        df_total['tipo_vendedor'] = df_total['tipo_vendedor'].fillna('Directo (1P)')

    if 'vendedor' not in df_total.columns:
        df_total['vendedor'] = df_total['retailer']
    else:
        df_total['vendedor'] = df_total['vendedor'].fillna(df_total['retailer'])

    df_total.to_csv(archivo_csv, index=False, encoding='utf-8-sig')

    df_hoy_dashboard = df_total[df_total['fecha'] == FECHA_HOY].drop_duplicates(subset=['retailer', 'sku', 'tipo_vendedor'])
    print(f"\nCSV histórico GAMING guardado: {len(df_total)} registros totales ({len(df_hoy_dashboard)} ofertas hoy).")

    export_json = {
        'categoria': 'GAMING',
        'unidad': 'u',
        'ultima_actualizacion': datetime.now(TZ_CO).strftime('%Y-%m-%d %H:%M:%S COT'),
        'fecha_corte': FECHA_HOY,
        'precios_hoy': df_a_records_limpios(df_hoy_dashboard),
        'historico': df_a_records_limpios(df_total.tail(6000))
    }
    with open('data_dashboard_gaming.json', 'w', encoding='utf-8') as f:
        json.dump(export_json, f, ensure_ascii=False, indent=2, allow_nan=False)
    print("JSON generado: data_dashboard_gaming.json listo para el dashboard.")


if __name__ == '__main__':
    main()
