import json
import os
import random
import re
import string
import tempfile
import time
from urllib.parse import quote, urlparse
from playwright.sync_api import sync_playwright

EXITO_SEARCH_API = "https://www.exito.com/io/api/catalog_system/pub/products/search"
STATE_DIR = os.path.join(tempfile.gettempdir(), "exito_pw_state")
STORAGE_STATE_PATH = os.path.join(STATE_DIR, "storage_state.json")
SESSION_META_PATH = os.path.join(STATE_DIR, "session_meta.json")


def _gen_session_id(length: int = 8) -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=length))


def _detectar_ttl_segundos(proxy_url: str) -> int:
    """Estima la vigencia segura del Sticky IP según _lifetime-... en la URL."""
    if not proxy_url:
        return 12 * 60
    p = urlparse(proxy_url)
    password = p.password or ""
    m = re.search(r"_lifetime-(\d+)([mhd])", password, flags=re.IGNORECASE)
    if m:
        val = int(m.group(1))
        unit = m.group(2).lower()
        secs = val * {"m": 60, "h": 3600, "d": 86400}[unit]
        return max(120, secs - 90)
    if "iproyal" in (p.hostname or "").lower():
        # Si no venía _lifetime- en el secret, este módulo agrega _lifetime-30m
        return 25 * 60
    return 12 * 60


def _build_playwright_proxy(proxy_url: str, session_id: str | None = None):
    """Convierte http://user:pass@host:port al dict que exige Playwright."""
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
            password = f"{password}_session-{session_id}"
            if not re.search(r"_lifetime-\d+[mhd]", password, flags=re.IGNORECASE):
                password = f"{password}_lifetime-30m"

    proxy_cfg = {"server": f"{p.scheme}://{p.hostname}:{p.port}"}
    if p.username:
        proxy_cfg["username"] = p.username
    if password:
        proxy_cfg["password"] = password
    return proxy_cfg


def _cargar_estado_compartido(proxy_url: str):
    if not (os.path.exists(STORAGE_STATE_PATH) and os.path.exists(SESSION_META_PATH)):
        return None
    try:
        with open(SESSION_META_PATH, "r", encoding="utf-8") as f:
            meta = json.load(f)
        sid = meta.get("session_id")
        saved_at = float(meta.get("saved_at") or 0)
        ttl = _detectar_ttl_segundos(proxy_url)
        if not sid or (time.time() - saved_at) > ttl:
            return None
        return sid
    except Exception:
        return None


def _guardar_estado_compartido(context, sid: str, label: str):
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        context.storage_state(path=STORAGE_STATE_PATH)
        with open(SESSION_META_PATH, "w", encoding="utf-8") as f:
            json.dump({"session_id": sid, "saved_at": time.time()}, f)
    except Exception as e:
        print(f"[{label}] Aviso guardando sesión compartida: {e}")


def _limpiar_estado_compartido():
    for path in (STORAGE_STATE_PATH, SESSION_META_PATH):
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception:
            pass


def _es_error_proxy(exc_msg: str) -> bool:
    m = (exc_msg or "").lower()
    marcadores = (
        "err_tunnel_connection_failed",
        "err_proxy_connection_failed",
        "err_no_supported_proxies",
        "err_socks_connection_failed",
        "err_proxy_auth_requested",
        "407 proxy authentication",
    )
    return any(k in m for k in marcadores)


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


def _configurar_ahorro_trafico(context):
    """Bloquea imágenes, video y fuentes para reducir consumo de proxy sin tocar Cloudflare."""
    def _handler(route):
        req = route.request
        url = (req.url or "").lower()
        if any(k in url for k in ("cloudflare", "cdn-cgi", "turnstile", "challenges.")):
            return route.continue_()
        if req.resource_type in ("image", "media", "font"):
            return route.abort()
        return route.continue_()

    context.route("**/*", _handler)


def _leer_body_seguro(page) -> str:
    try:
        return (page.evaluate("() => document.body ? document.body.innerText : ''") or "").strip()
    except Exception:
        return ""


def _extraer_json_pagina(page):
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


def _crear_contexto(browser, proxy_cfg, use_headless: bool, storage_state_path: str | None = None):
    context_kwargs = {
        "proxy": proxy_cfg,
        "locale": "es-CO",
        "timezone_id": "America/Bogota",
        "viewport": {"width": 1366, "height": 768},
    }
    if use_headless:
        context_kwargs["user_agent"] = (
            "Mozilla/5.0 (X11; Linux x86_64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        )
    if storage_state_path:
        context_kwargs["storage_state"] = storage_state_path

    context = browser.new_context(**context_kwargs)
    context.add_init_script(
        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
    )
    _configurar_ahorro_trafico(context)
    return context


def _warmup(page, label: str, session_id: str):
    """Carga portada de Éxito una sola vez para obtener cf_clearance. Devuelve (ok, motivo)."""
    try:
        page.goto("https://www.exito.com/", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(random.randint(3500, 5000))
        _esperar_challenge(page, label, f"home (sesión={session_id})", max_wait_s=24)
        title = page.title() or ""
        body_head = _leer_body_seguro(page)[:250]
        print(f"[{label}] Página base cargada (sesión={session_id}): {title}")
        if _es_challenge_cf(title, body_head):
            return False, "cloudflare"
        return True, "ok"
    except Exception as e:
        msg = str(e)
        primera_linea = msg.splitlines()[0] if msg else "error desconocido"
        print(f"[{label}] Aviso warm-up (sesión={session_id}): {primera_linea}")
        if _es_error_proxy(msg):
            return False, "proxy"
        return False, "error"


def _abrir_sesion(p, proxy_url: str, use_headless: bool, label: str, session_id: str, usar_estado: bool = False):
    proxy_cfg = _build_playwright_proxy(proxy_url, session_id if proxy_url else None)
    launch_args = [
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-infobars",
    ]
    browser = p.chromium.launch(headless=use_headless, args=launch_args)

    if usar_estado and os.path.exists(STORAGE_STATE_PATH):
        try:
            context = _crear_contexto(browser, proxy_cfg, use_headless, STORAGE_STATE_PATH)
            page = context.new_page()
            print(f"[{label}] Reutilizando sesión compartida (sesión={session_id}, sin recargar portada)")
            return browser, context, page, True, "reutilizada"
        except Exception as e:
            print(f"[{label}] No se pudo cargar sesión compartida ({e}); abriendo sesión limpia.")
            _limpiar_estado_compartido()

    context = _crear_contexto(browser, proxy_cfg, use_headless)
    page = context.new_page()
    ok, motivo = _warmup(page, label, session_id)
    if ok:
        _guardar_estado_compartido(context, session_id, label)
    return browser, context, page, ok, motivo


def _obtener_sesion_valida(p, proxy_url: str, use_headless: bool, label: str, max_intentos: int):
    intentos_proxy = 0
    for i in range(max_intentos):
        sid = _gen_session_id() if proxy_url else "local"
        browser, context, page, ok, motivo = _abrir_sesion(
            p, proxy_url, use_headless, label, sid, usar_estado=False
        )
        if ok:
            return browser, context, page, sid, "ok"

        _cerrar_browser(browser)
        if motivo == "proxy":
            intentos_proxy += 1
            if intentos_proxy >= 2 or i + 1 >= max_intentos:
                return None, None, None, None, "proxy"
            print(f"[{label}] Fallo de túnel/proxy en IPRoyal. Reintentando conexión en 5.0s...")
            time.sleep(5.0)
            continue

        if i + 1 < max_intentos:
            espera = random.uniform(3.0, 5.0)
            print(f"[{label}] Sesión {sid} retenida por Cloudflare ({motivo}). Rotando IP en {espera:.1f}s...")
            time.sleep(espera)
    return None, None, None, None, "cloudflare"


def scrape_exito_playwright(queries, label="Exito", max_pages=1, page_size=50):
    """
    Extrae items crudos de /io/api/catalog_system/pub/products/search de Éxito
    minimizando tráfico de IPRoyal: bloqueo de media/imágenes/fuentes, reutilización
    de sesión entre categorías, reintentos sin rotación en HTTP 5xx y corte ante duplicados.
    """
    proxy_url = os.getenv("EXITO_PROXY_URL", "").strip()
    use_headless = (os.name != "nt") and (not os.getenv("DISPLAY"))
    modo = "headless (fallback)" if use_headless else "headed (DISPLAY/xvfb)"

    if proxy_url:
        print(f"[{label}] Usando proxy IPRoyal en Playwright ({modo}, modo ahorro)")
    else:
        print(f"[{label}] Ejecutando Playwright sin proxy ({modo}, modo ahorro)")

    resultados = []
    vistos = set()
    browser = None
    context = None
    page = None
    sid = None
    estado_reutilizado = False
    rotaciones_usadas = 0
    max_rotaciones = 2
    consec_fallos = 0
    abortar = False

    with sync_playwright() as p:
        try:
            sid_guardado = _cargar_estado_compartido(proxy_url)
            if sid_guardado:
                browser, context, page, ok, motivo = _abrir_sesion(
                    p, proxy_url, use_headless, label, sid_guardado, usar_estado=True
                )
                if ok:
                    sid = sid_guardado
                    estado_reutilizado = (motivo == "reutilizada")
                else:
                    _cerrar_browser(browser)
                    browser = context = page = None
                    _limpiar_estado_compartido()

            if page is None:
                browser, context, page, sid, motivo = _obtener_sesion_valida(
                    p, proxy_url, use_headless, label, max_intentos=3 if proxy_url else 1
                )
                if page is None:
                    if motivo == "proxy":
                        print(
                            f"[{label}] Error de túnel/proxy en IPRoyal (posible saldo agotado "
                            "o caída temporal del gateway). Abortando."
                        )
                    else:
                        print(
                            f"[{label}] No se logró superar Cloudflare en portada tras rotar sesiones. "
                            "Abortando para ahorrar tráfico."
                        )
                    return resultados

            for entry in queries:
                if abortar:
                    break
                if isinstance(entry, (tuple, list)):
                    q, q_max_pages = entry[0], int(entry[1])
                else:
                    q, q_max_pages = entry, max_pages

                consec_sin_nuevos = 0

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
                    recalentada_misma_sesion = False

                    for intento in range(3):
                        if page is None or abortar:
                            break
                        try:
                            resp = page.goto(
                                api_url,
                                wait_until="domcontentloaded",
                                timeout=35000,
                                referer="https://www.exito.com/",
                            )
                            page.wait_for_timeout(random.randint(1200, 2200))
                            _esperar_challenge(page, label, f"{q} p.{pg}", max_wait_s=22)

                            ultimo_status = resp.status if resp else None
                            ultimo_titulo = page.title() or ""

                            items, raw_text = _extraer_json_pagina(page)
                            if items is not None:
                                estado_reutilizado = False
                                break

                            if ultimo_status == 416:
                                items = []
                                break

                            snippet_raw = raw_text[:250]
                            ultimo_snippet = " ".join(raw_text.split())[:120]
                            es_cf = _es_challenge_cf(ultimo_titulo, snippet_raw)

                            # Error temporal del backend VTEX: reintentar sin recargar portada ni rotar IP.
                            if ultimo_status in (500, 502, 503, 504) and not es_cf:
                                if intento < 2:
                                    espera = random.uniform(4.0, 6.5)
                                    print(
                                        f"[{label}] {q} p.{pg} -> HTTP {ultimo_status} temporal "
                                        f"(sin rotar IP, body='{ultimo_snippet}'). Reintento en {espera:.1f}s..."
                                    )
                                    time.sleep(espera)
                                    continue
                                break

                            # Si veníamos de sesión reutilizada, intentar un único warm-up antes de rotar IP.
                            if (es_cf or ultimo_status == 403) and estado_reutilizado and not recalentada_misma_sesion:
                                recalentada_misma_sesion = True
                                estado_reutilizado = False
                                print(f"[{label}] Sesión reutilizada expiró en {q} p.{pg}. Haciendo warm-up...")
                                ok_w, motivo_w = _warmup(page, label, sid)
                                if motivo_w == "proxy":
                                    print(f"[{label}] Error de túnel/proxy al recalentar sesión. Abortando.")
                                    _limpiar_estado_compartido()
                                    abortar = True
                                    break
                                if ok_w:
                                    _guardar_estado_compartido(context, sid, label)
                                    continue

                            # Bloqueo real de Cloudflare / 403: rotar IP si quedan rotaciones.
                            if (es_cf or ultimo_status == 403) and rotaciones_usadas < max_rotaciones and proxy_url:
                                rotaciones_usadas += 1
                                espera = random.uniform(4.0, 6.0)
                                print(
                                    f"[{label}] {q} p.{pg} -> HTTP {ultimo_status} "
                                    f"(sesión={sid}, title='{ultimo_titulo[:40]}', body='{ultimo_snippet}'). "
                                    f"Rotando IP ({rotaciones_usadas}/{max_rotaciones}) en {espera:.1f}s..."
                                )
                                _cerrar_browser(browser)
                                _limpiar_estado_compartido()
                                browser = context = page = None
                                time.sleep(espera)
                                browser, context, page, sid, motivo = _obtener_sesion_valida(
                                    p, proxy_url, use_headless, label, max_intentos=1
                                )
                                estado_reutilizado = False
                                if page is None:
                                    if motivo == "proxy":
                                        print(f"[{label}] Error de túnel/proxy al rotar IP. Abortando.")
                                    abortar = True
                                    break
                                continue

                            break
                        except Exception as e:
                            msg = str(e)
                            primera_linea = msg.splitlines()[0] if msg else "error"
                            if _es_error_proxy(msg):
                                print(
                                    f"[{label}] Error de túnel/proxy en {q} p.{pg}: {primera_linea}. "
                                    "Posible saldo agotado en IPRoyal o caída del gateway. Abortando."
                                )
                                _limpiar_estado_compartido()
                                abortar = True
                                break
                            print(f"[{label}] Error en {q} p.{pg} (intento {intento + 1}): {primera_linea}")
                            if intento < 2:
                                time.sleep(3.5)
                                continue
                            break

                    if ultimo_status == 416 and items == []:
                        break

                    if abortar:
                        break

                    if items is None:
                        consec_fallos += 1
                        print(
                            f"[{label}] {q} p.{pg} -> HTTP {ultimo_status} definitivo "
                            f"(title='{ultimo_titulo[:40]}', consec={consec_fallos})"
                        )
                        if consec_fallos >= 3 or page is None:
                            print(f"[{label}] Abortando resto de queries para no consumir tráfico.")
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

                    if nuevos == 0:
                        consec_sin_nuevos += 1
                        if consec_sin_nuevos >= 2:
                            print(f"[{label}] {q}: 2 páginas seguidas sin nuevos, saltando resto de la query.")
                            break
                    else:
                        consec_sin_nuevos = 0

                    if len(items) < page_size:
                        break
                    time.sleep(random.uniform(2.5, 4.5))
        finally:
            _cerrar_browser(browser)

    return resultados
