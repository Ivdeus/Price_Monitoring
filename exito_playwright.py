import json
import os
import time
from urllib.parse import quote, urlparse
from playwright.sync_api import sync_playwright


def _build_playwright_proxy(proxy_url: str):
    """Convierte http://user:pass@host:port al dict que exige Playwright."""
    if not proxy_url:
        return None
    p = urlparse(proxy_url)
    if not p.hostname or not p.port:
        return None
    proxy_cfg = {"server": f"{p.scheme}://{p.hostname}:{p.port}"}
    if p.username:
        proxy_cfg["username"] = p.username
    if p.password:
        proxy_cfg["password"] = p.password
    return proxy_cfg


def scrape_exito_playwright(queries, label="Exito", max_pages=1, page_size=50):
    """
    Extrae items crudos de la API VTEX de Exito usando un navegador Chromium real
    (Playwright) con page.goto() para resolver cualquier reto JS de Cloudflare
    en la ruta de la API.

    Acepta `queries` como lista de strings o lista de tuplas (termino, max_pags).
    """
    proxy_url = os.getenv("EXITO_PROXY_URL", "").strip()
    proxy_cfg = _build_playwright_proxy(proxy_url)
    if proxy_cfg:
        print(f"[{label}] Usando proxy en Playwright (EXITO_PROXY_URL)")
    else:
        print(f"[{label}] Ejecutando Playwright sin proxy")

    resultados = []
    vistos = set()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        )
        context = browser.new_context(
            proxy=proxy_cfg,
            locale="es-CO",
            timezone_id="America/Bogota",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()

        # 1. Warm-up para que Cloudflare resuelva el reto JS y guarde cf_clearance
        try:
            page.goto("https://www.exito.com/", wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(8000)
            if "just a moment" in (page.title() or "").lower():
                print(f"[{label}] Esperando 10s adicionales por reto Cloudflare...")
                page.wait_for_timeout(10000)
            print(f"[{label}] Página base cargada: {page.title()}")
        except Exception as e:
            print(f"[{label}] Aviso warm-up Playwright: {e}")

        # 2. Consultar la API VTEX navegando directamente con page.goto()
        for entry in queries:
            if isinstance(entry, (tuple, list)):
                q, q_max_pages = entry[0], int(entry[1])
            else:
                q, q_max_pages = entry, max_pages

            for pg in range(q_max_pages):
                _from = pg * page_size
                _to = _from + page_size - 1
                api_url = (
                    f"https://www.exito.com/api/catalog_system/pub/products/search"
                    f"?ft={quote(q)}&_from={_from}&_to={_to}"
                )
                try:
                    resp = page.goto(api_url, wait_until="domcontentloaded", timeout=35000)
                    page.wait_for_timeout(1500)

                    if "just a moment" in (page.title() or "").lower():
                        print(f"[{label}] Reto Cloudflare en {q} p.{pg}, esperando 8s...")
                        page.wait_for_timeout(8000)

                    status = resp.status if resp else None
                    raw_text = page.evaluate("() => document.body.innerText")

                    if status == 416:
                        break
                    if status not in (200, 206):
                        print(f"[{label}] {q} p.{pg} -> HTTP {status}")
                        break

                    items = json.loads(raw_text)
                    if not isinstance(items, list) or not items:
                        print(f"[{label}] {q} p.{pg} -> 0 crudos")
                        break

                    nuevos = 0
                    for item in items:
                        pid = str(item.get("productId", ""))
                        if pid and pid not in vistos:
                            vistos.add(pid)
                            resultados.append(item)
                            nuevos += 1
                    print(f"[{label}] {q} p.{pg} -> {len(items)} crudos, {nuevos} nuevos")
                    if len(items) < page_size:
                        break
                    time.sleep(1.2)
                except Exception as e:
                    print(f"[{label}] Error en {q} p.{pg}: {e}")
                    break

        browser.close()

    return resultados
