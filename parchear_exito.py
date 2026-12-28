import re

PATCHES = {
    "scraper_audio.py": """def scrape_exito():
    from exito_playwright import scrape_exito_playwright
    items_out = []
    seen_skus = set()
    queries = [
        ("barra de sonido", 5),
        ("torre de sonido", 5),
        ("parlante", 8),
        ("minicomponente", 3),
        ("teatro en casa", 3),
        ("soundbar", 4),
    ]
    data = scrape_exito_playwright(queries, label="Exito AUDIO")
    for p in data:
        titulo = p.get("productName", "")
        marca_raw = p.get("brand", "")
        if not es_audio_valido(titulo, marca_raw):
            continue
        watts = extraer_watts_vtex(p, titulo)
        if not watts:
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
                        "capacidad": watts,
                        "tecnologia": clasificar_tipo_audio(titulo),
                        "precio_lista": p_li,
                        "precio_oferta": p_of
                    })
    return items_out""",

    "scraper_gaming.py": """def scrape_exito():
    from exito_playwright import scrape_exito_playwright
    items_out = []
    seen_keys = set()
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
    data = scrape_exito_playwright(queries, label="Exito GAMING")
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
    return items_out""",

    "scraper_home_care.py": """def scrape_exito():
    from exito_playwright import scrape_exito_playwright
    items_out = []
    seen_skus = set()
    queries = [("aspiradora", 6), ("hidrolavadora", 5), ("plancha vapor", 5), ("purificador aire", 4)]
    data = scrape_exito_playwright(queries, label="Exito Home Care")
    for p in data:
        titulo = p.get("productName", "")
        marca_raw = p.get("brand", "")
        if not es_home_care_valido(titulo, marca_raw):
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
                        "capacidad": extraer_capacidad_home_care(titulo),
                        "tecnologia": clasificar_subtipo_home_care(titulo),
                        "precio_lista": p_li,
                        "precio_oferta": p_of
                    })
    return items_out""",

    "scraper_kitchen.py": """def scrape_exito():
    from exito_playwright import scrape_exito_playwright
    items_out = []
    seen_skus = set()
    queries = [("freidora", 6), ("licuadora", 6), ("cafetera", 6), ("microondas", 5), ("batidora", 5), ("arrocera", 4)]
    data = scrape_exito_playwright(queries, label="Exito Kitchen")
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
    return items_out""",

    "scraper_personal_care.py": """def scrape_exito():
    from exito_playwright import scrape_exito_playwright
    items_out = []
    seen_skus = set()
    queries = [("afeitadora", 6), ("secador cabello", 5), ("plancha cabello", 5), ("trimmer", 4)]
    data = scrape_exito_playwright(queries, label="Exito Personal Care")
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
    return items_out""",

    "scraper_ref.py": """def scrape_exito():
    from exito_playwright import scrape_exito_playwright
    items_out = []
    seen_keys = set()
    queries = [
        ("nevera", 15),
        ("nevecon", 8),
        ("refrigerador", 8),
        ("congelador", 8),
        ("minibar", 4),
        ("side by side", 4),
        ("no frost", 6),
        ("inverter", 6),
        ("midea", 4),
        ("nevera midea", 4),
        ("nevecon midea", 3),
        ("nevera samsung", 4),
        ("nevera lg", 4),
        ("nevera haceb", 4),
        ("nevera mabe", 4),
        ("nevera challenger", 4),
        ("nevera whirlpool", 4),
        ("nevera electrolux", 4),
        ("nevera kalley", 3),
        ("nevera centrales", 3),
        ("nevera hisense", 3),
    ]
    data = scrape_exito_playwright(queries, label="Exito REF")
    for p in data:
        titulo = p.get("productName", "")
        marca_raw = p.get("brand", "")
        if not es_nevera_valida(titulo, marca_raw):
            continue
        litros = extraer_litros_vtex(p, titulo) or 1
        for item in p.get("items", []):
            ofertas = obtener_ofertas_vtex(item.get("sellers", []), "Exito")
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
                        "litros": litros,
                        "tecnologia": clasificar_tecnologia(titulo, litros if litros > 1 else None),
                        "precio_lista": p_li,
                        "precio_oferta": p_of
                    })
    return items_out""",

    "scraper_tv.py": """def scrape_exito():
    from exito_playwright import scrape_exito_playwright
    items_out = []
    seen_skus = set()
    queries = [
        ("televisor", 14),
        ("smart tv", 10),
        ("qled", 6),
        ("oled", 5),
        ("uhd", 6),
        ("hisense", 4),
    ]
    data = scrape_exito_playwright(queries, label="Exito TV")
    for p in data:
        titulo = p.get("productName", "")
        marca_raw = p.get("brand", "")
        if not es_tv_valido(titulo, marca_raw):
            continue
        cap = extraer_pulgadas_vtex(p, titulo)
        if not cap:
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
                        "capacidad": cap,
                        "tecnologia": clasificar_panel_tv(titulo),
                        "precio_lista": p_li,
                        "precio_oferta": p_of
                    })
    return items_out""",

    "scraper_wm.py": """def scrape_exito():
    from exito_playwright import scrape_exito_playwright
    items_out = []
    seen_skus = set()
    queries = [
        ("lavadora", 10),
        ("secadora", 6),
        ("lavaseca", 4),
        ("torre de lavado", 3),
        ("carga frontal", 4),
        ("carga superior", 4),
    ]
    data = scrape_exito_playwright(queries, label="Exito WM")
    for p in data:
        titulo = p.get("productName", "")
        marca_raw = p.get("brand", "")
        if not es_lavadora_valida(titulo, marca_raw):
            continue
        kg = extraer_kg_vtex(p, titulo)
        if not kg:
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
                        "kg": kg,
                        "carga": clasificar_carga(titulo),
                        "precio_lista": p_li,
                        "precio_oferta": p_of
                    })
    return items_out""",
}

pattern = re.compile(r"def scrape_exito\(\):.*?(?=\ndef scrape_alkosto\(\):)", re.DOTALL)

for filename, new_func in PATCHES.items():
    with open(filename, "r", encoding="utf-8") as f:
        content = f.read()
    new_content, count = pattern.subn(new_func + "\n\n", content, count=1)
    if count == 1:
        with open(filename, "w", encoding="utf-8") as f:
            f.write(new_content)
        print(f"[OK] Parcheado {filename}")
    else:
        print(f"[ERROR] No se encontró scrape_exito() en {filename}")
