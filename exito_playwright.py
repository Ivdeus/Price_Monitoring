import json
import os
import random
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


def _es_challenge_cf(title: str) -> bool:
    t = (title or "").lower()
    return "just a moment" in t or "un momento" in t


def _esperar_challenge(page, label: str, contexto: str, max_wait_s: int = 20):
    if not _es_challenge_cf(page.title()):
        return True
    print(f"[{label}] Reto Cloudflare en {contexto}, esperando hasta {max_wait_s}s...")
    for _ in range(max_wait_s // 2):
        page.wait_for_timeout(2000)
        if not _es_challenge_cf(page.title()):
            return True
    return False


def _extraer_json_pagina(page):
    """Intenta leer y parsear el JSON desde document.body.innerText."""
    try:
        raw_text = (page.evaluate("() => document.body ? document.body.innerText : ''") or "").strip()
    except Exception:
        return None, ""
    if raw_text.startswith("[") or raw_text.startswith("{"):
        try:
            data = json.loads(raw_text)
            if isinstance(data, list):
                return data, raw_text
        except json.JSONDecodeError:
            pass
    return None, raw_text


def _warmup(page, label: str):
    try:
        page.goto("https://www.exito.com/", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(random.randint(4000, 6000))
        _esperar_challenge(page, label, "home", max_wait_s=20)
        print(f"[{label}] Página base cargada: {page.title()}")
    except Exception as e:
        print(f"[{label}] Aviso warm-up Playwright: {e}")


def scrape_exito_playwright(queries, label="Exito", max_pages=1, page_size=50):
    """
    Extrae items crudos de la API VTEX de Exito usando Chromium real (Playwright)
    con huella nativa, espera de retos Cloudflare, reintento con warm-up y freno
    automático ante bloqueos consecutivos.
    """
    proxy_url = os.getenv("EXITO_PROXY_URL", "").strip()
    proxy_cfg = _build_playwright_proxy(proxy_url)
    if proxy_cfg:
        print(f"[{label}] Usando proxy en Playwright (EXITO_PROXY_URL)")
        if "iproyal" in proxy_url.lower() and "_session-" not in proxy_url.lower():
            print(
                f"[{label}] AVISO: EXITO_PROXY_URL de IPRoyal no tiene _session-... "
                "(IP rotativa); cf_clearance se invalidará entre páginas."
            )
    else:
        print(f"[{label}] Ejecutando Playwright sin proxy")

    resultados = []
    vistos = set()
    consec_403 = 0
    abortar = False

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        )
        # Sin user_agent fijo para evitar desajuste con sec-ch-ua y plataforma real
        context = browser.new_context(
            proxy=proxy_cfg,
            locale="es-CO",
            timezone_id="America/Bogota",
            viewport={"width": 1366, "height": 768},
        )
        page = context.new_page()

        _warmup(page, label)

        for entry in queries:
            if abortar:
                break
            if isinstance(entry, (tuple, list)):
                q, q_max_pages = entry[0], int(entry[1])
            else:
                q, q_max_pages = entry, max_pages

            for pg in range(q_max_pages):
                if abortar:
                    break
                _from = pg * page_size
                _to = _from + page_size - 1
                api_url = (
                    f"https://www.exito.com/api/catalog_system/pub/products/search"
                    f"?ft={quote(q)}&_from={_from}&_to={_to}"
                )

                items = None
                ultimo_status = None
                ultimo_snippet = ""
                ultimo_titulo = ""

                for intento in range(2):
                    try:
                        resp = page.goto(
                            api_url,
                            wait_until="domcontentloaded",
                            timeout=35000,
                            referer="https://www.exito.com/",
                        )
                        page.wait_for_timeout(random.randint(1500, 2500))
                        _esperar_challenge(page, label, f"{q} p.{pg}", max_wait_s=20)

                        ultimo_status = resp.status if resp else None
                        ultimo_titulo = page.title() or ""

                        if ultimo_status == 416:
                            items = []
                            break

                        items, raw_text = _extraer_json_pagina(page)
                        if items is not None:
                            break

                        ultimo_snippet = " ".join(raw_text.split())[:120]
                        if intento == 0:
                            espera = random.uniform(5.0, 8.0)
                            print(
                                f"[{label}] {q} p.{pg} -> HTTP {ultimo_status} "
                                f"(title='{ultimo_titulo[:40]}', body='{ultimo_snippet}'). "
                                f"Reintento tras warm-up ({espera:.1f}s)..."
                            )
                            time.sleep(espera)
                            _warmup(page, label)
                    except Exception as e:
                        print(f"[{label}] Error en {q} p.{pg} (intento {intento + 1}): {e}")
                        if intento == 0:
                            time.sleep(4.0)
                            _warmup(page, label)

                if ultimo_status == 416:
                    break

                if items is None:
                    consec_403 += 1
                    print(
                        f"[{label}] {q} p.{pg} -> HTTP {ultimo_status} definitivo "
                        f"(title='{ultimo_titulo[:40]}', consec={consec_403})"
                    )
                    if consec_403 >= 3:
                        print(
                            f"[{label}] Abortando resto de queries por bloqueo consecutivo "
                            "para no consumir tráfico de proxy."
                        )
                        abortar = True
                    break

                consec_403 = 0
                if not items:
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
                time.sleep(random.uniform(2.5, 4.5))

        browser.close()

    return resultados
