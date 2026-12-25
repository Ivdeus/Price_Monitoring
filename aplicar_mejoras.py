import os
import re

SCRAPERS_VTEX = [
    "scraper_audio.py",
    "scraper_gaming.py",
    "scraper_home_care.py",
    "scraper_kitchen.py",
    "scraper_personal_care.py",
    "scraper_tv.py",
    "scraper_wm.py",
]

FUNC_NUEVA = '''def obtener_ofertas_vtex(sellers, retailer_nombre, precio_minimo=PRECIO_MINIMO):
    """
    Devuelve la mejor oferta 1P (si existe) y la mejor oferta 3P (si existe).
    No descarta productos con Price valido aunque AvailableQuantity venga en 0.
    """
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

def obtener_mejor_oferta_vtex(sellers, retailer_nombre, precio_minimo=PRECIO_MINIMO):
    # Fallback de compatibilidad: prioriza 1P sobre 3P
    ofertas = obtener_ofertas_vtex(sellers, retailer_nombre, precio_minimo)
    if ofertas:
        return ofertas[0]
    return None, None, 'Directo (1P)', retailer_nombre
'''

def patch_scraper(filename):
    if not os.path.exists(filename):
        print(f"[SKIP] No encontrado: {filename}")
        return

    with open(filename, "r", encoding="utf-8") as f:
        code = f.read()

    # 1. Reemplazar obtener_mejor_oferta_vtex por version 1P-prioritaria + sin filtro AvailableQuantity > 0
    patron_fn = r"def obtener_mejor_oferta_vtex\(sellers, retailer_nombre, precio_minimo=PRECIO_MINIMO\):.*?(?=\ndef )"
    if re.search(patron_fn, code, flags=re.DOTALL):
        code = re.sub(patron_fn, FUNC_NUEVA + "\n", code, flags=re.DOTALL)
        print(f"[OK] {filename}: actualizada logica VTEX (sin filtro stock 0, prioriza 1P)")

    # 2. En WM, TV y AUDIO: no descartar si no se detectan kg/pulgadas/watts (usar 1 como fallback)
    if filename == "scraper_wm.py":
        code = code.replace("kg = extraer_kg_vtex(p, titulo)\n                    if not kg:\n                        continue", "kg = extraer_kg_vtex(p, titulo) or 1")
        code = code.replace("kg = extraer_kg(titulo)\n                if not kg:\n                    continue", "kg = extraer_kg(titulo) or 1")
        code = code.replace("kg = extraer_kg(titulo)\n                    if not kg:\n                        continue", "kg = extraer_kg(titulo) or 1")
    elif filename == "scraper_tv.py":
        code = code.replace("cap = extraer_pulgadas_vtex(p, titulo)\n                    if not cap:\n                        continue", "cap = extraer_pulgadas_vtex(p, titulo) or 1")
        code = code.replace("cap = extraer_pulgadas(titulo)\n                if not cap:\n                    continue", "cap = extraer_pulgadas(titulo) or 1")
        code = code.replace("cap = extraer_pulgadas(titulo)\n                    if not cap:\n                        continue", "cap = extraer_pulgadas(titulo) or 1")
    elif filename == "scraper_audio.py":
        code = code.replace("watts = extraer_watts_vtex(p, titulo)\n                    if not watts:\n                        continue", "watts = extraer_watts_vtex(p, titulo) or 1")
        code = code.replace("watts = extraer_watts(titulo)\n                if not watts:\n                    continue", "watts = extraer_watts(titulo) or 1")
        code = code.replace("watts = extraer_watts(titulo)\n                    if not watts:\n                        continue", "watts = extraer_watts(titulo) or 1")

    # 3. Permitir deduplicado por (retailer, sku, tipo_vendedor) en main()
    code = code.replace(
        "drop_duplicates(subset=['fecha', 'retailer', 'sku'])",
        "drop_duplicates(subset=['fecha', 'retailer', 'sku', 'tipo_vendedor'])"
    )
    code = code.replace(
        "drop_duplicates(subset=['retailer', 'sku'])",
        "drop_duplicates(subset=['retailer', 'sku', 'tipo_vendedor'])"
    )

    with open(filename, "w", encoding="utf-8") as f:
        f.write(code)
    print(f"[GUARDADO] {filename}")

if __name__ == "__main__":
    for s in SCRAPERS_VTEX:
        patch_scraper(s)
    print("\nListo. Todos los scrapers fueron actualizados.")
