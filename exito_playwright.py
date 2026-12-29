import json
import os
import random
import re
import string
import time
from urllib.parse import quote, urlparse
from playwright.sync_api import sync_playwright

EXITO_SEARCH_API = "https://www.exito.com/io/api/catalog_system/pub/products/search"


def _gen_session_id(length: int = 8) -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=length))


def _build_playwright_proxy(proxy_url: str, session_id: str | None = None):
    """
    Convierte http://user:pass@host:port al dict que exige Playwright.
    Si se pasa session_id y el proxy es de IPRoyal, rota el token _session-...
    para obtener una IP residencial colombiana distinta sin imprimir credenciales.
    """
    if not proxy_url:
        return None
    p = urlparse(proxy_url)
    if not p.hostname or not p.port:
        return None

    password = p.password or ""
    if session_id and password:
        if re.search(r"_session-[A-Za-z0-9]+", password):
            password = re.sub(r"_session-[A-Za-z0-9]+", f"_session-{session_id}", password)
        elif "iproyal" in p.hostname.lower():
            password = f"{password}_session-{session_id}_lifetime-15m"

    proxy_cfg = {"server": f"{p.scheme}://{p.hostname}:{p.port}"}
    if p.username:
        proxy_cfg["username"] = p.username
    if password:
        proxy_cfg["password"] = password
    return proxy_cfg


def _es_challenge_cf(title: str, body_snippet: str = "") -> bool:
    t = (title or "").lower()
    b = (body_snippet or "").lower()
    marcadores_titulo = (
        "just a moment",
        "un momento",
        "attention required",
        "checking your browser",
    )
    marcadores_body = (
        "verificación de seguridad",
        "verificacion de seguridad",
        "verify you are human",
        "enable javascript and cookies",
    )
    return any(m in t for m in marcadores_titulo) or any(m in b for m in marcadores_body)


def _leer_body_seguro(page) -> str:
    try:
        return (page.evaluate("() => document.body ? document.body.innerText : ''") or "").strip()
    except Exception:
        return ""


def _extraer_json_pagina(page):
    """Intenta leer y parsear el JSON desde document.body.innerText."""
    raw_text = _leer_body_seguro(page)
    if raw_text.startswith("["):
        try:
            data = json.loads(raw_text)
            if isinstance(data, list):
                return data, raw_text
        except json.JSONDecodeError:
            pass
    return None, raw_text


def _esperar_challenge(page, label: str, contexto: str, max_wait_s: int = 24) -> bool:
    title = ""
    try:
        title = page.title() or ""
    except Exception:
        pass
    body = _leer_body_seguro(page)[:250]

    if not _es_challenge_cf(title, body):
        return True

    print(f"[{label}] Reto Cloudflare en {contexto}, esperando hasta {max_wait_s}s...")
    for _ in range(max_wait_s // 2):
        page.wait_for_timeout(2000)
        try:
            title = page.title() or ""
        except Exception:
            continue
        body = _leer_body_seguro(page)[:250]
        if body.startswith("[") or not _es_challenge_cf(title, body):
            return True
    return False


def _cerrar_browser(browser):
    if browser is not None:
        try:
            browser.close()
        except Exception:
            pass


def _abrir_sesion(p, proxy_url: str, use_headless: bool, label: str, session_id: str):
    """Abre un navegador Chromium limpio y realiza el warm-up en la portada."""
    proxy_cfg = _build_playwright_proxy(proxy_url, session_id if proxy_url else None)
    launch_args = [
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-infobars",
    ]
    browser = p.chromium.launch(headless=use_headless, args=launch_args)

    context_kwargs = {
        "proxy": proxy_cfg,
        "locale": "es-CO",
        "timezone_id": "America/Bogota",
        "viewport": {"width": 1366, "height": 768},
    }
    # En modo headed (xvfb-run o Windows local), NO se fuerza user_agent para que coincida
    # exactamente con el binario real de Chrome y no exponga "HeadlessChrome".
    if use_headless:
        context_kwargs["user_agent"] = (
            "Mozilla/5.0 (X11; Linux x86_64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        )

    context = browser.new_context(**context_kwargs)
    context.add_init_script(
        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
    )
    page = context.new_page()

    ok = False
    try:
        page.goto("https://www.exito.com/", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(random.randint(3500, 5500))
        _esperar_challenge(page, label, f"home (sesión={session_id})", max_wait_s=24)
        title = page.title() or ""
        body_head = _leer_body_seguro(page)[:250]
        print(f"[{label}] Página base cargada (sesión={session_id}): {title}")
        ok = not _es_challenge_cf(title, body_head)
    except Exception as e:
        print(f"[{label}] Aviso warm-up (sesión={session_id}): {e}")

    return browser, context, page, ok


def _obtener_sesion_valida(p, proxy_url: str, use_headless: bool, label: str, max_intentos: int):
    for i in range(max_intentos):
        sid = _gen_session_id() if proxy_url else "local"
        browser, context, page, ok = _abrir_sesion(p, proxy_url, use_headless, label, sid)
        if ok:
            return browser, context, page, sid
        _cerrar_browser(browser)
        if i + 1 < max_intentos:
            espera = random.uniform(3.0, 5.5)
            print(f"[{label}] Sesión {sid} retenida por Cloudflare. Rotando IP en {espera:.1f}s...")
            time.sleep(espera)
    return None, None, None, None


def scrape_exito_playwright(queries, label="Exito", max_pages=1, page_size=50):
    """
    Extrae items crudos de la API VTEX IO de Exito usando Chromium real (headed via xvfb-run),
    endpoint /io/api/..., rotación automática de sesión Sticky en IPRoyal y freno para no
    desperdiciar tráfico de proxy.
    """
    proxy_url = os.getenv("EXITO_PROXY_URL", "").strip()
    use_headless = (os.name != "nt") and (not os.getenv("DISPLAY"))
    modo = "headless (fallback)" if use_headless else "headed (DISPLAY/xvfb)"

    if proxy_url:
        print(f"[{label}] Usando proxy IPRoyal en Playwright ({modo}) con rotación de sesión")
    else:
        print(f"[{label}] Ejecutando Playwright sin proxy ({modo})")

    resultados = []
    vistos = set()
    browser = None
    context = None
    page = None
    sid = None
    rotaciones_usadas = 0
    max_rotaciones = 3
    consec_fallos = 0
    abortar = False

    with sync_playwright() as p:
        try:
            browser, context, page, sid = _obtener_sesion_valida(
                p, proxy_url, use_headless, label, max_intentos=3 if proxy_url else 1
            )
            if page is None:
                print(
                    f"[{label}] No se logró superar Cloudflare en portada tras rotar sesiones. "
                    "Abortando para ahorrar tráfico de proxy."
                )
                return resultados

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
                    api_url = f"{EXITO_SEARCH_API}?ft={quote(q)}&_from={_from}&_to={_to}"

                    items = None
                    ultimo_status = None
                    ultimo_titulo = ""
                    ultimo_snippet = ""

                    for intento in range(2):
                        if page is None:
                            break
                        try:
                            resp = page.goto(
                                api_url,
                                wait_until="domcontentloaded",
                                timeout=35000,
                                referer="https://www.exito.com/",
                            )
                            page.wait_for_timeout(random.randint(1500, 2600))
                            _esperar_challenge(page, label, f"{q} p.{pg}", max_wait_s=22)

                            ultimo_status = resp.status if resp else None
                            ultimo_titulo = page.title() or ""

                            items, raw_text = _extraer_json_pagina(page)
                            if items is not None:
                                break

                            if ultimo_status == 416:
                                items = []
                                break

                            ultimo_snippet = " ".join(raw_text.split())[:120]
                            if intento == 0 and rotaciones_usadas < max_rotaciones and proxy_url:
                                rotaciones_usadas += 1
                                espera = random.uniform(4.0, 6.5)
                                print(
                                    f"[{label}] {q} p.{pg} -> HTTP {ultimo_status} "
                                    f"(sesión={sid}, title='{ultimo_titulo[:40]}', body='{ultimo_snippet}'). "
                                    f"Rotando IP ({rotaciones_usadas}/{max_rotaciones}) en {espera:.1f}s..."
                                )
                                _cerrar_browser(browser)
                                browser = context = page = None
                                time.sleep(espera)
                                browser, context, page, sid = _obtener_sesion_valida(
                                    p, proxy_url, use_headless, label, max_intentos=1
                                )
                                if page is None:
                                    abortar = True
                                    break
                            else:
                                break
                        except Exception as e:
                            print(f"[{label}] Error en {q} p.{pg} (intento {intento + 1}): {e}")
                            break

                    if ultimo_status == 416 and items == []:
                        break

                    if items is None:
                        consec_fallos += 1
                        print(
                            f"[{label}] {q} p.{pg} -> HTTP {ultimo_status} definitivo "
                            f"(title='{ultimo_titulo[:40]}', consec={consec_fallos})"
                        )
                        if consec_fallos >= 3 or page is None:
                            print(
                                f"[{label}] Abortando resto de queries para no consumir tráfico de proxy."
                            )
                            abortar = True
                        break

                    consec_fallos = 0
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
                    time.sleep(random.uniform(3.0, 5.5))
        finally:
            _cerrar_browser(browser)

    return resultados
