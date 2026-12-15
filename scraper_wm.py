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
    'SAMSUNG', 'LG', 'HACEB', 'MABE', 'CHALLENGER',
    'WHIRLPOOL', 'ELECTROLUX', 'CENTRALES', 'HISENSE', 'KALLEY', 'BOSCH', 'FRIGIDAIRE', 'DAEWOO', 'INDURAMA'
]

def extraer_kilos(texto):
    """Extrae capacidad en kilogramos desde el nombre (convierte libras a kg si aplica)."""
    if not texto:
        return None
    t = texto.lower()
    m_kg = re.search(r'(\d{1,2})(?:[.,]\d+)?\s*(?:kg\b|kilos\b|kilogramos\b)', t)
    if m_kg:
        val = int(m_kg.group(1))
        if 5 <= val <= 32:
            return val
    m_lb = re.search(r'(\d{2})\s*(?:lb\b|lbs\b|libras\b)', t)
    if m_lb:
        val_kg = round(int(m_lb.group(1)) / 2.2046)
        if 5 <= val_kg <= 32:
            return val_kg
    return None

def extraer_kilos_exito(producto_dict, titulo):
    """Busca los kg en título, nombre del SKU o especificaciones técnicas de VTEX."""
    val = extraer_kilos(titulo)
    if val:
        return val
    for item in producto_dict.get("items", []):
        val_item = extraer_kilos(item.get("name", ""))
        if val_item:
            return val_item
    for spec_key in producto_dict.get("allSpecifications", []):
        if any(k in spec_key.lower() for k in ["capacidad", "carga", "kilos", "peso"]):
            vals = producto_dict.get(spec_key, [])
            if vals:
                val_spec = extraer_kilos(str(vals[0]))
                if val_spec:
                    return val_spec
    return None

def normalizar_marca(marca_raw, titulo):
    texto = f"{marca_raw} {titulo}".upper()
    for m in MARCAS:
        if m in texto:
            return m if m == 'LG' else m.capitalize()
    return str(marca_raw).strip().capitalize() if marca_raw else 'Otra'

def clasificar_tipo_wm(titulo):
    """Clasifica el segmento de lavado equivalente a 'tecnologia' en neveras."""
    t = titulo.lower()
    if any(k in t for k in ['lavasecadora', 'lava y seca', 'lavadora secadora', 'washer dryer']):
        return 'Lavasecadora'
    if 'secadora' in t and 'lavadora' not in t:
        return 'Secadora'
    if any(k in t for k in ['carga frontal', 'front load']):
        return 'Carga Frontal'
    if any(k in t for k in ['dos tinas', '2 tinas', 'semiautomatica', 'semiautomática']):
        return 'Semiautomática'
    return 'Carga Superior'

def es_lavadora_valida(titulo):
    t = titulo.lower()
    excluidos = [
        'filtro', 'manguera', 'forro', 'funda', 'base ', 'pedestal',
        'repuesto', 'bomba ', 'juguete', 'mini lavadora portatil', 'detergente', 'suavizante'
    ]
    return not any(x in t for x in excluidos)

def obtener_mejor_oferta_vtex(sellers, retailer_nombre, precio_minimo=450000):
    """Evalúa todos los sellers de VTEX y devuelve el ganador de Buy Box + si es Directo (1P) o Marketplace (3P)."""
    mejor_oferta = None
    mejor_lista = None
    tipo_vendedor = 'Directo (1P)'
    vendedor_nombre = retailer_nombre

    for s in sellers:
        oferta = s.get("commertialOffer", {})
        p_of = int(oferta.get("Price") or 0)
        p_li = int(oferta.get("ListPrice") or p_of)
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
    for query in ['lavadora', 'secadora']:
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
                    if not es_lavadora_valida(titulo):
                        continue
                    kilos = extraer_kilos(titulo)
                    if not kilos:
                        continue
                    for item in p.get('items', []):
                        p_of, p_li, tipo_v, vend_nom = obtener_mejor_oferta_vtex(item.get('sellers', []), 'Jumbo', 450000)
                        if p_of:
                            sku_val = str(p.get('productReference') or item.get('itemId') or p.get('productId'))
                            if sku_val not in seen_skus:
                                seen_skus.add(sku_val)
                                items_out.append({
                                    'fecha': FECHA_HOY,
                                    'retailer': 'Jumbo',
                                    'tipo_vendedor': tipo_v,
                                    'vendedor': vend_nom,
                                    'marca': normalizar_marca(p.get('brand', ''), titulo),
                                    'sku': sku_val,
                                    'nombre': titulo.strip(),
                                    'capacidad': kilos,
                                    'tecnologia': clasificar_tipo_wm(titulo),
                                    'precio_lista': p_li,
                                    'precio_oferta': p_of
                                })
                            break
            except Exception as e:
                print(f"[Jumbo WM] Error: {e}")
    return items_out

# ---------------------------------------------------------
# 2. ÉXITO (Sesión VTEX + Fallback Intelligent Search)
# ---------------------------------------------------------
def scrape_exito():
    items_out = []
    seen_skus = set()

    session = requests.Session(impersonate="chrome")
    exito_headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "es-CO,es;q=0.9,en;q=0.8",
        "Referer": "https://www.exito.com/electrodomesticos/lavado-y-secado/lavadoras",
        "Origin": "https://www.exito.com",
    }

    try:
        session.get(
            "https://www.exito.com/electrodomesticos/lavado-y-secado/lavadoras",
            headers={"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"},
            verify=False,
            timeout=20
        )
        time.sleep(1.2)
    except Exception as e:
        print(f"[Exito WM] Aviso warm-up cookies: {e}")

    def procesar_productos_vtex(lista_productos):
        for p in lista_productos:
            titulo = p.get("productName", "")
            if not es_lavadora_valida(titulo):
                continue
            kilos = extraer_kilos_exito(p, titulo)
            if not kilos:
                continue

            marca = normalizar_marca(p.get("brand", ""), titulo)
            product_id = p.get("productId", "")

            for item in p.get("items", []):
                p_of, p_li, tipo_v, vend_nom = obtener_mejor_oferta_vtex(item.get("sellers", []), "Exito", 450000)
                if p_of:
                    sku_val = str(item.get("itemId") or p.get("productReference") or product_id)
                    if sku_val not in seen_skus:
                        seen_skus.add(sku_val)
                        items_out.append({
                            "fecha": FECHA_HOY,
                            "retailer": "Exito",
                            "tipo_vendedor": tipo_v,
                            "vendedor": vend_nom,
                            "marca": marca,
                            "sku": sku_val,
                            "nombre": titulo.strip(),
                            "capacidad": kilos,
                            "tecnologia": clasificar_tipo_wm(titulo),
                            "precio_lista": p_li,
                            "precio_oferta": p_of
                        })
                    break

    base_url = "https://www.exito.com/api/catalog_system/pub/products/search"
    categorias = [
        "electrodomesticos/lavado-y-secado/lavadoras",
        "electrodomesticos/lavado-y-secado/secadoras",
    ]
    page_size = 25
    bloqueado_classic = False

    for cat_path in categorias:
        for pagina in range(8):
            desde = pagina * page_size
            hasta = desde + page_size - 1
            url = f"{base_url}/{cat_path}?_from={desde}&_to={hasta}"
            try:
                r = session.get(url, headers=exito_headers, verify=False, timeout=20)
                if r.status_code in (200, 206):
                    data = r.json()
                elif r.status_code == 416:
                    break
                else:
                    if r.status_code == 403:
                        bloqueado_classic = True
                    break

                if not data:
                    break
                procesar_productos_vtex(data)
                if len(data) < page_size:
                    break
                time.sleep(1.5)
            except Exception as e:
                print(f"[Exito WM] Error en {cat_path}: {e}")
                break

    if bloqueado_classic and not items_out:
        print("[Exito WM] Activando fallback VTEX IO Intelligent Search...")
        is_base = "https://www.exito.com/api/io/_v/api/intelligent-search/product_search"
        for cat_path in categorias:
            for page in range(1, 9):
                url_is = f"{is_base}/{cat_path}?page={page}&count={page_size}&locale=es-CO"
                try:
                    r = session.get(url_is, headers=exito_headers, verify=False, timeout=20)
                    if r.status_code != 200:
                        break
                    productos = r.json().get("products", [])
                    if not productos:
                        break
                    procesar_productos_vtex(productos)
                    if len(productos) < page_size:
                        break
                    time.sleep(1.5)
                except Exception as e:
                    print(f"[Exito IS WM] Error en {cat_path}: {e}")
                    break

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
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=lavadora&hitsPerPage=120"},
            {"indexName": "alkostoIndexAlgoliaPRD", "params": "query=secadora&hitsPerPage=60"}
        ]
    }
    try:
        r = requests.post(algolia_url, headers=algolia_headers, json=payload, verify=False, timeout=20)
        if r.status_code != 200:
            print(f"[Alkosto WM] Status {r.status_code}")
            return items_out
        for res_block in r.json().get('results', []):
            for h in res_block.get('hits', []):
                titulo = h.get('name_text_es') or h.get('name') or ''
                if not es_lavadora_valida(titulo):
                    continue
                kilos = extraer_kilos(titulo)
                if not kilos:
                    continue
                p_of = int(float(h.get('lowestprice_double') or h.get('price_double') or 0))
                p_li = int(float(h.get('price_double') or p_of))
                if p_of >= 450000:
                    items_out.append({
                        'fecha': FECHA_HOY,
                        'retailer': 'Alkosto',
                        'tipo_vendedor': 'Directo (1P)',
                        'vendedor': 'Alkosto',
                        'marca': normalizar_marca(h.get('brand_text_es', ''), titulo),
                        'sku': str(h.get('code_string') or h.get('objectID')),
                        'nombre': titulo.strip(),
                        'capacidad': kilos,
                        'tecnologia': clasificar_tipo_wm(titulo),
                        'precio_lista': p_li,
                        'precio_oferta': p_of
                    })
    except Exception as e:
        print(f"[Alkosto WM] Error: {e}")
    return items_out

# ---------------------------------------------------------
# 4. FALABELLA COLOMBIA (__NEXT_DATA__ JSON Extraction)
# ---------------------------------------------------------
def scrape_falabella():
    items_out = []
    for page in range(1, 5):
        url = f"https://www.falabella.com.co/falabella-co/search?Ntt=lavadora&page={page}"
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
                if not es_lavadora_valida(titulo):
                    continue
                kilos = extraer_kilos(titulo)
                if not kilos:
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
                if p_of >= 450000:
                    items_out.append({
                        'fecha': FECHA_HOY,
                        'retailer': 'Falabella',
                        'tipo_vendedor': 'Directo (1P)' if es_directo else 'Marketplace (3P)',
                        'vendedor': 'Falabella' if es_directo else seller_fala,
                        'marca': normalizar_marca(p.get('brand', ''), titulo),
                        'sku': str(p.get('skuId') or p.get('productId')),
                        'nombre': titulo.strip(),
                        'capacidad': kilos,
                        'tecnologia': clasificar_tipo_wm(titulo),
                        'precio_lista': p_li if p_li > 0 else p_of,
                        'precio_oferta': p_of
                    })
        except Exception as e:
            print(f"[Falabella WM] Error p.{page}: {e}")
            break
    return items_out

def main():
    print(f"=== Iniciando monitoreo de precios WM (Lavadoras) {FECHA_HOY} ===")
    datos_hoy = []
    for nombre, fn in [
        ('Jumbo', scrape_jumbo),
        ('Exito', scrape_exito),
        ('Alkosto', scrape_alkosto),
        ('Falabella', scrape_falabella)
    ]:
        res = fn()
        print(f"{nombre}: {len(res)} lavadoras/secadoras extraídas")
        if res:
            print(f"   Ejemplo -> {res[0]['marca']} | {res[0]['capacidad']} kg | {res[0]['tipo_vendedor']} | ${res[0]['precio_oferta']:,}")
        datos_hoy.extend(res)
        time.sleep(1.5)

    if not datos_hoy:
        print("No se extrajeron registros WM hoy.")
        return

    df_hoy = pd.DataFrame(datos_hoy).drop_duplicates(subset=['fecha', 'retailer', 'sku'])

    archivo_csv = 'historico_lavadoras.csv'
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
    print(f"\nCSV histórico WM guardado: {len(df_total)} registros totales ({len(df_hoy_dashboard)} hoy).")

    df_hoy_clean = df_hoy_dashboard.where(pd.notnull(df_hoy_dashboard), None)
    df_total_clean = df_total.tail(6000).where(pd.notnull(df_total.tail(6000)), None)

    export_json = {
        'categoria': 'WM',
        'unidad': 'kg',
        'ultima_actualizacion': datetime.now(TZ_CO).strftime('%Y-%m-%d %H:%M:%S COT'),
        'fecha_corte': FECHA_HOY,
        'precios_hoy': df_hoy_clean.to_dict(orient='records'),
        'historico': df_total_clean.to_dict(orient='records')
    }
    with open('data_dashboard_wm.json', 'w', encoding='utf-8') as f:
        json.dump(export_json, f, ensure_ascii=False, indent=2, allow_nan=False)
    print("JSON generado: data_dashboard_wm.json listo para el dashboard.")

if __name__ == '__main__':
    main()
