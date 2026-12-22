"""
Scrapers de cartelera para cines de arte de Buenos Aires (y, al final del
archivo, de Madrid).
Sala Lugones · Cacodelphia · Cine Lorca · Cine York · MALBA
"""

# El módulo usa `X | Y` en anotaciones, que en 3.9 explota al importar con un
# "unsupported operand type(s) for |" que no menciona versiones. Esto deja las
# anotaciones sin evaluar (PEP 563) y hace que importe también en 3.9 — útil
# porque el python3 que trae macOS de fábrica sigue siendo viejo. El CI corre
# 3.11 y no cambia nada para él.
from __future__ import annotations

import re
import os
import csv
import json
import shutil
import subprocess
import tempfile
import time
import base64
import imaplib
import email
import email.policy
import email.utils
import unicodedata
import ssl
import urllib.request
import urllib.parse
from dataclasses import dataclass, field, asdict, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from playwright.async_api import Page

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

MESES_ES = {
    "ene": 1, "enero": 1,   "feb": 2, "febrero": 2,
    "mar": 3, "marzo": 3,   "abr": 4, "abril": 4,
    "may": 5, "mayo": 5,    "jun": 6, "junio": 6,
    "jul": 7, "julio": 7,   "ago": 8, "agosto": 8,
    "sep": 9, "sept": 9, "septiembre": 9, "setiembre": 9,
    "oct": 10, "octubre": 10, "nov": 11, "noviembre": 11,
    "dic": 12, "diciembre": 12,
}

DIAS_ES = {
    "lunes": 0, "martes": 1, "miércoles": 2, "miercoles": 2,
    "jueves": 3, "viernes": 4,
    "sábados": 5, "sabados": 5, "sábado": 5, "sabado": 5,
    "domingos": 6, "domingo": 6,
}


@dataclass
class Screening:
    cine: str
    title: str          # título en español (del cine)
    fecha: str          # YYYY-MM-DD
    hora: str           # HH:MM
    ticket_url: str = ""
    ciclo: str = ""     # nombre del ciclo/programa (si aplica)
    # Metadata desde la fuente original del cine (preferido sobre Letterboxd):
    director: str = ""
    country: str = ""
    year: Optional[int] = None
    duration: Optional[int] = None  # minutos
    original_title: str = ""        # útil como hint para IMDb/Letterboxd


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

# Algunos sitios sirven mal la cadena TLS: mandan un intermedio que no es el
# que firmó su certificado, y sin ese eslabón no hay forma de validar. Es el
# caso de cea.mda.gob.ar desde que renovaron el certificado el 7/8/2026: el
# leaf lo firma "Sectigo Public Server Authentication CA DV R36" y el servidor
# adjunta otro intermedio distinto.
#
# En una Mac no se nota —el sistema cachea los intermedios que ya vio y
# completa la cadena solo—, pero el runner de Ubuntu arranca limpio y falla con
# CERTIFICATE_VERIFY_FAILED. Ese fue el "0 funciones" del CEA del 26/8/2026: el
# scraper andaba perfecto en casa y no bajaba nada en CI.
#
# Cuando pasa eso —y SÓLO cuando pasa— se reintenta sin verificar, avisando en
# el log. Es una cartelera pública que se lee sin credenciales ni cookies, así
# que lo que está en juego es que alguien nos mienta los horarios; quedarnos sin
# el cine es peor. Y si el día de mañana arreglan el servidor, vuelve solo a
# verificar: no hay ninguna lista de excepciones que envejezca.
_CTX_SIN_VERIFICAR = ssl._create_unverified_context()


def _cadena_tls_rota(e: Exception) -> bool:
    razon = getattr(e, "reason", None)
    return (isinstance(razon, ssl.SSLCertVerificationError)
            or isinstance(e, ssl.SSLCertVerificationError)
            or "CERTIFICATE_VERIFY_FAILED" in str(e))


def fetch_bytes(url: str, timeout: int = 20, intentos: int = 3) -> bytes:
    """GET con reintentos. Un timeout suelto no puede costar un cine entero.

    Los scrapers atrapan sus excepciones y devuelven [], y salvo comerciales y
    Borges nada preserva las funciones de la corrida anterior: un fetch que
    falla una vez borra la sala de la web hasta el día siguiente. Pasó con
    Amorina el 3/8/2026 (schedule.json tenía las tres funciones de La Flor y la
    web las perdió). Tres intentos con backoff cubren el hipo de red típico;
    una fuente realmente caída sigue fallando y eso lo levanta la auditoría.
    """
    ultimo: Exception | None = None
    contexto = None                     # None = verificación normal
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout, context=contexto) as r:
                return r.read()
        except Exception as e:
            ultimo = e
            if contexto is None and _cadena_tls_rota(e):
                contexto = _CTX_SIN_VERIFICAR
                host = urllib.parse.urlsplit(url).netloc
                print(f"  · ⚠️  [{host}] manda mal la cadena del certificado; "
                      f"se baja sin verificar TLS", flush=True)
                continue                # reintento inmediato, no cuenta como hipo de red
            if i < intentos - 1:
                time.sleep(2 ** i)      # 1s, 2s
    raise ultimo if ultimo else RuntimeError(f"fetch falló: {url}")


def fetch_html(url: str) -> BeautifulSoup:
    return BeautifulSoup(fetch_bytes(url).decode("utf-8", errors="replace"), "html.parser")


# Cines cuya fuente no se pudo leer en ESTA corrida, con el motivo. Existe
# porque un cine con la fuente caída no siempre queda en cero: el Borges vive
# del caché de la corrida anterior y la Casa del Bicentenario de un override
# a mano, así que los dos siguen publicando funciones y desde afuera parecen
# sanos. La cartelera no guardaba de dónde salía cada función, así que la
# auditoría no tenía cómo distinguir "se scrapeó hoy" de "hace cuatro días que
# no entra y está mostrando lo viejo". Se vuelca a data/cartelera.json.
FUENTES_CAIDAS: dict[str, str] = {}


def marcar_fuente_caida(cine: str, motivo: str) -> None:
    FUENTES_CAIDAS[cine] = motivo


# Cloudflare no siempre bloquea con un 403: el challenge ("Just a moment…")
# viene con 200 y su propio HTML, así que un fetch "exitoso" puede no traer una
# sola línea del sitio. Hay que mirar el cuerpo, no el status.
_CF_CHALLENGE_RE = re.compile(
    r"Just a moment|Performing security verification|challenge-platform|"
    r"cf-browser-verification|__cf_chl|Enable JavaScript and cookies to continue",
    re.IGNORECASE)


# El proxy contesta con SU propio status cuando el problema es la cuenta y no el
# sitio: 401 = token inválido o revocado, 402 = sin créditos. Reintentar no
# sirve —ni pedir otra geo—: hasta que no se renueve la key todas las bajadas
# por proxy van a fallar igual. Y el log tiene que decirlo, porque "no se pudo
# traer" a secas hace pensar que el que se puso duro es el cine.
#
# El 403 quedó AFUERA a propósito: desde que se prueba primero por IP de
# datacenter, un 403 es casi siempre el sitio rechazando esa IP —el proxy pasa
# el status del origen tal cual— y lo que corresponde ahí es escalar a
# residencial, no cortar.
def _credencial_del_proxy_caida(e: object) -> bool:
    return getattr(e, "code", None) in (401, 402)


# Cuánto se gastó en el proxy durante esta corrida. scrape.do devuelve el costo
# real de cada request en un header, así que no hay que estimarlo: el resumen
# sale impreso al final del scrape y se ve en el log de Actions.
PROXY_USO = {"requests": 0, "creditos": 0}


def _anotar_costo_proxy(resp) -> None:
    """Suma lo que cobró el proxy por esta respuesta (si lo informa)."""
    costo = (resp.headers.get("Scrape.do-Request-Cost")
             or resp.headers.get("scrape.do-request-cost"))
    if costo is None:
        return
    PROXY_USO["requests"] += 1
    try:
        PROXY_USO["creditos"] += int(costo)
    except (TypeError, ValueError):
        pass


def resumen_proxy() -> str:
    """Una línea para el final del scrape. Vacío si no se usó el proxy."""
    if not PROXY_USO["requests"]:
        return ""
    return (f"proxy: {PROXY_USO['requests']} requests cobrados, "
            f"{PROXY_USO['creditos']} créditos")


def _fetch_por_proxy(url: str, timeout: int = 120) -> str:
    """GET por el servicio de scraping, anotando lo que costó."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        _anotar_costo_proxy(r)
    return data.decode("utf-8", errors="replace")


def _pista_credencial(e: object) -> str:
    if not _credencial_del_proxy_caida(e):
        return ""
    return (" — el que rechaza es el PROXY, no el sitio: renová SCRAPER_KEY "
            "(o BORGES_SCRAPER_KEY) o fijate los créditos del plan")


def _scraper_proxy_url(target: str, pais: str = "", barato: bool = False) -> Optional[str]:
    """Envuelve la URL objetivo en un servicio de scraping con IPs residenciales
    para saltear el bloqueo de Cloudflare a la IP del runner. Requiere el secret
    SCRAPER_KEY (o BORGES_SCRAPER_KEY, el nombre viejo: es el que está cargado en
    el repo, de cuando esto lo usaba sólo el Borges). Por defecto usa el formato
    de ScraperAPI (ultra_premium = residencial + anti-Cloudflare); se puede
    cambiar de proveedor con SCRAPER_URL_TEMPLATE, p.ej. scrape.do:
        https://api.scrape.do/?token={key}&super=true&url={url}

    `pais` pide que la IP sea de ese país (ISO-2). Los sitios del Estado suelen
    bloquear por geografía además de por datacenter: palaciolibertad.gob.ar
    contesta normal desde una conexión argentina y con 403 desde el runner, y el
    proxy —que sale por EE.UU. por defecto— devolvía 502 al intentar bajarlo.
    Cada proveedor lo pide con su propio parámetro; se agregan sólo si el
    template no los trae ya, así un template propio sigue mandando.
    """
    # La key y el template se toman EN PAR, nunca cruzados: son de un proveedor
    # puntual. Una key nueva en SCRAPER_KEY combinada con el template viejo de
    # BORGES_SCRAPER_URL_TEMPLATE (otro proveedor) da 401 Unauthorized, que se
    # lee igual que una key vencida y manda a buscar el problema al lado
    # equivocado.
    key = os.environ.get("SCRAPER_KEY")
    tmpl = os.environ.get("SCRAPER_URL_TEMPLATE")
    if not key:
        key = os.environ.get("BORGES_SCRAPER_KEY")
        tmpl = os.environ.get("BORGES_SCRAPER_URL_TEMPLATE")
    if not key:
        return None
    tmpl = tmpl or "https://api.scraperapi.com/?api_key={key}&ultra_premium=true&url={url}"
    proxy = tmpl.format(key=urllib.parse.quote(key, safe=""),
                        url=urllib.parse.quote(target, safe=""))
    if barato:
        # Sin IPs residenciales. En scrape.do un request normal sale 1 crédito
        # y uno `super` sale 10; en ScraperAPI la diferencia es la misma con
        # ultra_premium. Y como el proveedor cobra SÓLO las respuestas
        # exitosas, probar barato primero es gratis cuando no alcanza: el 403
        # del sitio no se cobra y se escala a residencial.
        # Tampoco se pide geo: scrape.do exige `super` para geotargetear, así
        # que pedirla acá volvería a encarecer el request.
        proxy = re.sub(r"([?&])(?:super|ultra_premium|premium|render)=(?:true|1)&?",
                       r"\1", proxy)
        return proxy.replace("?&", "?").rstrip("&?")
    if pais:
        if "scraperapi" in proxy and "country_code=" not in proxy:
            proxy += f"&country_code={pais}"
        elif "scrape.do" in proxy and "geoCode=" not in proxy:
            proxy += f"&geoCode={pais}"
            if "super=" not in proxy:
                proxy += "&super=true"   # scrape.do exige super para geo
    return proxy


def fetch_html_cf(url: str, contexto: str = "") -> Optional[BeautifulSoup]:
    """fetch_html para los sitios que están detrás de Cloudflare.

    Primero va directo (desde una IP argentina normal alcanza). Si el sitio
    responde con error o con el challenge, reintenta por el servicio de scraping
    residencial. Devuelve None cuando no hay forma: el scraper que llama corta y
    el cine queda vacío, pero con un motivo impreso en el log en vez del cero
    mudo que había antes.
    """
    html_txt = ""
    directo_err: Optional[object] = None
    try:
        html_txt = fetch_bytes(url).decode("utf-8", errors="replace")
    except Exception as e:
        directo_err = e
    if html_txt and not _CF_CHALLENGE_RE.search(html_txt[:4000]):
        return BeautifulSoup(html_txt, "html.parser")

    motivo = directo_err or "Cloudflare contestó el challenge («Just a moment…»)"
    etiqueta = contexto or url
    if not _scraper_proxy_url(url):
        print(f"  · ❌ [{etiqueta}] bloqueado: {motivo} "
              f"(configurá SCRAPER_KEY para un proxy residencial)")
        return None
    # Escalera de más barato a más caro, porque el proxy cobra por modo y sólo
    # cobra los éxitos:
    #   1. datacenter          1 crédito   — alcanza cuando el bloqueo es a la
    #                                        IP del runner y no un challenge
    #   2. residencial + AR   10 créditos  — el 502 del 16/8/2026 contra
    #                                        palaciolibertad salía de pedirlo
    #                                        desde EE.UU.
    #   3. residencial        10 créditos  — lo único que anda si el plan no
    #                                        incluye geotargeting a la Argentina
    # Un rechazo del sitio no se cobra, así que empezar por el escalón barato
    # no cuesta nada cuando no alcanza. El servicio tarda 60-90s en resolver un
    # challenge, así que el timeout va amplio.
    proxy_err: Optional[object] = None
    pista = ""
    for etapa, pais, barato in (("datacenter", "", True),
                                ("residencial AR", "ar", False),
                                ("residencial", "", False)):
        proxy = _scraper_proxy_url(url, pais, barato)
        try:
            txt = _fetch_por_proxy(proxy, timeout=120)
        except Exception as e:
            proxy_err = f"{e} ({etapa})"
            if _credencial_del_proxy_caida(e):
                pista = _pista_credencial(e)
                break          # los escalones que siguen dan exactamente lo mismo
            continue
        if not _CF_CHALLENGE_RE.search(txt[:4000]):
            return BeautifulSoup(txt, "html.parser")
        proxy_err = f"el proxy también recibió el challenge ({etapa})"
    print(f"  · ❌ [{etiqueta}] no se pudo traer "
          f"(directo: {motivo}; proxy: {proxy_err}){pista}")
    return None


async def load_page(page: Page, url: str, wait_ms: int = 2500) -> BeautifulSoup:
    await page.goto(url, wait_until="networkidle", timeout=30000)
    await page.wait_for_timeout(wait_ms)
    return BeautifulSoup(await page.content(), "html.parser")


def future_weekday_dates(weekday: int, semanas: int = 2) -> list[date]:
    today = date.today()
    end = today + timedelta(weeks=semanas)
    result, d = [], today
    while d <= end:
        if d.weekday() == weekday:
            result.append(d)
        d += timedelta(days=1)
    return result


def parse_date_ddmm(text: str) -> Optional[str]:
    today = date.today()
    m = re.search(r"(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?", text)
    if not m:
        return None
    day, month = int(m.group(1)), int(m.group(2))
    year = today.year
    if m.group(3):
        y = int(m.group(3))
        year = y + 2000 if y < 100 else y
    try:
        d = date(year, month, day)
        if d < today - timedelta(days=60):
            d = date(year + 1, month, day)
        return d.isoformat()
    except ValueError:
        return None


def parse_time_str(text: str) -> Optional[str]:
    # "15:00 h." or "18:00" or "18.30 h"
    m = re.search(r"\b(\d{1,2})[:\.](\d{2})\s*h?", text)
    if m:
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    return None


# ---------------------------------------------------------------------------
# MALBA  (malba.org.ar — WordPress/Elementor, sin bot-check con requests)
# ---------------------------------------------------------------------------

# Mapeo de día de semana en MALBA → weekday() de date (Lunes=0)
MALBA_DOW = {
    "lunes": 0, "martes": 1, "miércoles": 2, "miercoles": 2,
    "jueves": 3, "viernes": 4, "sábado": 5, "sabado": 5, "domingo": 6,
    "lunes,": 0, "martes,": 1, "miércoles,": 2, "miercoles,": 2,
    "jueves,": 3, "viernes,": 4, "sábado,": 5, "sabado,": 5, "domingo,": 6,
}


# Ciclos MALBA conocidos — usados para detectar el ciclo desde la página de evento
MALBA_KNOWN_CICLOS = (
    "Cineclub Nocturna",
    "Revista Caligari",
    "Generación del 60",
)


def fetch_malba_evento_meta(url: str) -> dict:
    """
    Extrae {director, ciclo} desde una página /evento/ de malba.org.ar.

    Patrones observados (en el texto plano):
      Ciclos:       "...Películas → 2026 [Ciclo ]CICLO_NAME FILM De DIRECTOR DAY..."
                    "...Cineclub Nocturna FILM De DIRECTOR Sábado 16 de mayo..."
      Standalone:   "FILM De DIRECTOR Domingo a las 18:00 ..."

    Si la página no existe más (404), devuelve {"borrado": True}: el museo
    sacó esa función, aunque la agenda la siga listando.
    """
    if not url:
        return {}
    try:
        soup = fetch_html(url)
    except urllib.error.HTTPError as e:
        return {"borrado": True} if e.code in (404, 410) else {}
    except Exception:
        return {}
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))

    out: dict = {}

    # Director: "De NAME" antes de un día de semana (formato MALBA estándar).
    # MALBA repite el crédito N veces en algunas páginas ("De Christopher Nolan
    # De Christopher Nolan De Christopher Nolan Jueves…" en /evento/la-odisea/),
    # y el no-greedy se las tragaba todas. El (?:\s+De\s+\1)* consume esas
    # repeticiones FUERA del grupo: sólo colapsa si el crédito es idéntico, así
    # que un apellido con De propio ("Brian De Palma") sigue entero.
    md = re.search(
        r"\bDe\s+([A-ZÁÉÍÓÚÑ][^.\n]{2,60}?)(?:\s+De\s+\1)*\s+"
        r"(?:Lunes|Martes|Mi[ée]rcoles|Jueves|"
        r"Viernes|S[áa]bado|Domingo)",
        text,
    )
    if md:
        out["director"] = md.group(1).strip().rstrip(",")

    # Ciclo: dinámico — el <p> inmediatamente previo al <h1> del título contiene
    # el nombre del ciclo (ej. "Semana de cine portugués", "Cineclub Nocturna",
    # "Revista Caligari"). Esto evita tener que hardcodear nombres nuevos.
    h1 = soup.find("h1")
    title_text = h1.get_text(strip=True) if h1 else ""
    if h1:
        prev = h1
        for _ in range(12):
            prev = prev.find_previous()
            if prev is None:
                break
            if prev.name != "p":
                continue
            ct = prev.get_text(strip=True)
            # Filtros: no vacío, distinto del título, longitud razonable
            if not ct or ct == title_text or len(ct) > 80:
                continue
            out["ciclo"] = ct
            break

    # Fallback hardcoded (compat con flujo viejo, por si el HTML cambia)
    if "ciclo" not in out:
        for ciclo in MALBA_KNOWN_CICLOS:
            if title_text and re.search(re.escape(ciclo) + r"\s+" + re.escape(title_text), text):
                out["ciclo"] = ciclo
                break
            if "director" in out and re.search(
                re.escape(ciclo) + r"[^.]{0,200}\bDe\s+" + re.escape(out["director"]), text
            ):
                out["ciclo"] = ciclo
                break

    return out


def scrape_malba_ciclos() -> list[dict]:
    """
    Scrapea malba.org.ar/cine/ para extraer programas con su tipo y horario.
    Devuelve [{tipo, name, weekdays:[0-6], hora:"HH:MM"}, ...] sólo para entradas
    que tengan horario regular (Sábados/Domingos a las HH:MM).
    Tipos: "Ciclo", "Proyecciones" → name es el ciclo. "Continúa" → name es el film.
    """
    try:
        soup = fetch_html("https://malba.org.ar/cine/")
    except Exception:
        return []

    out: list[dict] = []
    for h in soup.find_all(["h2", "h3"]):
        name = h.get_text(strip=True)
        if not name or name.lower() == "cine":
            continue
        # Look at surrounding container text for type + schedule
        ctx = h
        for _ in range(5):
            ctx = ctx.parent
            if not ctx:
                break
        ctx_text = ctx.get_text(" ", strip=True)[:400] if ctx else ""

        # Type label (Ciclo / Proyecciones / Continúa) appears before the heading text in ctx
        tipo = ""
        for t in ("Ciclo", "Proyecciones", "Continúa", "Continua"):
            if t in ctx_text and ctx_text.find(t) < ctx_text.find(name) + 20:
                tipo = "Continúa" if t.startswith("Continu") else t
                break
        if not tipo:
            continue

        # Schedule: "Sábados a las 20:00" / "Domingos a las 18:00" / "Viernes a las 18:40"
        # Plural ("Sábados") or singular - both common
        sched = re.search(
            r"(Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[áa]bados?|Domingos?)\s+a\s+las\s+(\d{1,2}):?(\d{2})?",
            ctx_text, re.IGNORECASE,
        )
        if not sched:
            continue
        dow_word = sched.group(1).lower().rstrip("s")  # "sábados" → "sábado"
        if dow_word not in MALBA_DOW:
            continue
        weekday = MALBA_DOW[dow_word]
        hour = int(sched.group(2))
        minute = int(sched.group(3)) if sched.group(3) else 0
        hora = f"{hour:02d}:{minute:02d}"
        out.append({"tipo": tipo, "name": name, "weekday": weekday, "hora": hora})
    return out


# --- Ciclos de MALBA: páginas /evento/ con bloque "Programación" ------------
# La agenda día-a-día se pierde funciones de ciclos (Revista Caligari, etc.).
# Cada ciclo tiene una página /evento/ con un bloque "Programación" que lista
# "VIERNES 3 / 22:00 Family portrait, de Lucy Kerr". Lo parseamos aparte.
_MALBA_WD_RE = r"lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo"
_MALBA_WD = {"lun": 0, "mar": 1, "mie": 2, "jue": 3, "vie": 4, "sab": 5, "dom": 6}
_MALBA_ACCENTS = str.maketrans("áéíóú", "aeiou")
_MALBA_EVT_RE = re.compile(
    rf"({_MALBA_WD_RE})\s+(\d{{1,2}})\s+(\d{{1,2}}):(\d{{2}})\s+"
    rf"(.+?)(?:,\s*de\s+([^,]+?))?"
    rf"(?=\s+(?:{_MALBA_WD_RE})\s+\d{{1,2}}\s+\d{{1,2}}:\d{{2}}|$)",
    re.IGNORECASE,
)


def _malba_wd(w: str) -> Optional[int]:
    # .lower() ANTES de translate: la tabla de acentos es sólo minúsculas, así
    # que un "SÁBADO" en mayúsculas hay que bajarlo primero o la Á no se saca.
    return _MALBA_WD.get(w.lower().translate(_MALBA_ACCENTS)[:3])


def _malba_resolve_date(weekday: Optional[int], day: int,
                        today: date, cutoff: date) -> Optional[date]:
    """(díasemana, díadelmes) → fecha concreta: el mes cercano donde el weekday
    coincide y cae en la ventana (desambigua el cruce de mes)."""
    if weekday is None:
        return None
    y, m = today.year, today.month
    for _ in range(5):
        try:
            cand = date(y, m, day)
        except ValueError:
            cand = None
        if cand and cand.weekday() == weekday and today <= cand <= cutoff:
            return cand
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return None


# Header de día dentro de la Programación: "JUEVES 9" / "SÁBADO 1 de agosto".
_MALBA_DAY_HEAD_RE = re.compile(
    r"^(" + _MALBA_WD_RE + r")\s+(\d{1,2})(?:\s+de\s+\w+)?$", re.IGNORECASE)
# Línea de función: "18:30 Título, de Director" (director opcional).
_MALBA_FILM_LINE_RE = re.compile(r"^(\d{1,2}):(\d{2})\s+(.+)$")


def _malba_fecha_cercana(weekday: Optional[int], day: int, today: date) -> Optional[date]:
    """(díasemana, díadelmes) → la fecha más cercana a hoy, para atrás o para
    adelante y hasta medio año, que cae ese día. Sirve para saber si una
    Programación ya pasó entera, cosa que _malba_resolve_date (sólo mira la
    ventana que viene) no dice."""
    if weekday is None:
        return None
    candidatas = []
    for corrimiento in range(-6, 7):
        m = today.month - 1 + corrimiento
        try:
            c = date(today.year + m // 12, m % 12 + 1, day)
        except ValueError:
            continue
        if c.weekday() == weekday:
            candidatas.append(c)
    return min(candidatas, key=lambda c: abs((c - today).days), default=None)


def _malba_ciclo_clave(nombre: str) -> str:
    """Para comparar el ciclo que nombra la página de una película ("Ciclo El
    Romerazo") con el de la página del ciclo ("El Romerazo")."""
    return _norm_madrid(re.sub(r"^\s*ciclo\s+", "", nombre or "", flags=re.I))


def _parse_malba_evento(soup, url: str, today: date, cutoff: date,
                        ciclos: Optional[dict] = None) -> list[Screening]:
    """Parsea la página /evento/ de un ciclo de MALBA: nombre del ciclo + bloque
    'Programación'. La grilla lista por día una o VARIAS funciones; sólo la
    primera de cada día trae el encabezado "JUEVES 9", las siguientes son sólo
    "20:30 …", así que arrastramos el día actual entre líneas/párrafos.

    Si se pasa `ciclos`, anota ahí cada ciclo que tiene su Programación
    escrita, aunque ninguna función caiga en la ventana: su nombre, si le queda
    alguna fecha de hoy en adelante ("vigente") y sus (fecha, hora) de la
    ventana. Con eso scrape_malba contrasta la agenda.
    """
    text = soup.get_text(" ", strip=True)
    mc = re.search(r"Ciclo\s+(.+?)\s+(?:" + _MALBA_WD_RE + r")\s+a\s+las",
                   text, re.IGNORECASE)
    if mc:
        ciclo = mc.group(1).strip()
    else:
        # Sin "Ciclo X ... a las" (ej. "Trasnoches / Orson Welles x4"): usamos el
        # título del evento como nombre del ciclo ("Orson Welles x4", "Cineclub
        # Nocturna", "Lita Stantic: no habrá nadie igual").
        h1 = soup.find("h1")
        ciclo = h1.get_text(strip=True) if h1 else ""
    # Director del ciclo para retrospectivas de un solo autor (ej. "Orson Welles
    # x4"), donde la Programación lista la película SIN ", de Director". Se toma
    # del copete ("...la obra de NOMBRE...") o del título del ciclo ("NOMBRE xN").
    cycle_director = ""
    _cd = re.search(
        r"(?:(?:la\s+)?obra\s+de|retrospectiva(?:\s+de|\s+dedicad[oa]\s+a)|"
        r"homenaje\s+a|dedicad[oa]\s+a(?:\s+la\s+obra\s+de)?)\s+"
        r"([A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ'’.\-]*(?:\s+[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ'’.\-]*){0,3})",
        text,
    ) or re.search(
        r"([A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ'’.\-]*(?:\s+[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ'’.\-]*){0,3})\s+x\s*\d+\b",
        text,
    )
    if _cd:
        cycle_director = _cd.group(1).strip().rstrip(".,")

    h3 = next((h for h in soup.find_all(["h3", "h2"])
               if h.get_text(strip=True).lower().startswith("programaci")), None)
    if h3 is None:
        return []

    out: list[Screening] = []
    seen: set = set()
    programadas = 0      # las funciones de la Programación, caigan o no en la ventana
    vigente = False      # si alguna es de hoy en adelante
    cur: Optional[tuple[Optional[int], int]] = None  # (weekday, día del mes)
    for p in h3.find_all_next("p"):
        for br in p.find_all("br"):
            br.replace_with("\n")
        # \s+ → " ": el MALBA escribe a veces ", de&nbsp;Director" y el
        # split por ", de " no lo veía. Cineclub Nocturna del 28/11/2026 salió
        # dos veces: a las 24 con el título "¿Qué clase de joven…?, de Boom
        # Boom Kid y Zurita" y a las 23:50 desde la agenda, porque con ese
        # título la Programación no tapaba la tarjeta de la agenda.
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in p.get_text().split("\n")
                 if ln.strip()]
        if not lines:
            continue
        # ¿Primera línea es encabezado de día? (setea el día actual)
        dh = _MALBA_DAY_HEAD_RE.match(lines[0])
        start = 0
        if dh:
            cur = (_malba_wd(dh.group(1)), int(dh.group(2)))
            start = 1
        elif not _MALBA_FILM_LINE_RE.match(lines[0]):
            # <p> ajeno a la programación (botón "Comprar entradas" / pie):
            # si ya juntamos funciones, es el fin de la sección.
            if out or "Comprar entradas" in lines[0]:
                break
            continue
        for ln in lines[start:]:
            fm = _MALBA_FILM_LINE_RE.match(ln)
            if not fm or cur is None:
                continue
            programadas += 1
            cercana = _malba_fecha_cercana(cur[0], cur[1], today)
            vigente = vigente or bool(cercana and cercana >= today)
            d = _malba_resolve_date(cur[0], cur[1], today, cutoff)
            if not d:
                continue
            hora = f"{int(fm.group(1)):02d}:{fm.group(2)}"
            rest = fm.group(3).strip()
            if ", de " in rest:
                title, director = rest.rsplit(", de ", 1)
                title, director = title.strip().rstrip(","), director.strip().rstrip(".")
                # "de Diego Trerotola (*)": el asterisco remite a la nota al
                # pie "* Función gratuita" (Bazofi, nov. 2026), no al nombre.
                director = re.sub(r"\s*\(?\*+\)?$", "", director)
            else:
                title, director = rest.strip().rstrip(","), cycle_director
            key = (title, d.isoformat(), hora)
            if not title or key in seen:
                continue
            seen.add(key)
            out.append(Screening(cine="MALBA", title=title, fecha=d.isoformat(),
                                 hora=hora, ticket_url=url, ciclo=ciclo,
                                 director=director))
    if ciclos is not None and programadas:
        h1 = soup.find("h1")
        for nombre in (ciclo, h1.get_text(strip=True) if h1 else ""):
            if not _malba_ciclo_clave(nombre):
                continue
            info = ciclos.setdefault(_malba_ciclo_clave(nombre), {
                "nombre": ciclo or nombre, "vigente": False, "funciones": set()})
            info["vigente"] = info["vigente"] or vigente
            info["funciones"] |= {(s.fecha, s.hora) for s in out}
    return out


def scrape_malba_eventos(today: date, cutoff: date,
                         ciclos: Optional[dict] = None) -> list[Screening]:
    """Recorre los ciclos linkeados en malba.org.ar/cine/ y parsea el bloque
    'Programación' de cada página /evento/."""
    try:
        soup = fetch_html("https://malba.org.ar/cine/")
    except Exception:
        return []
    urls: list[str] = []
    seen_u: set[str] = set()
    for a in soup.find_all("a", href=re.compile(r"/evento/")):
        u = a.get("href", "")
        if not u:
            continue
        if not u.startswith("http"):
            u = "https://malba.org.ar" + ("" if u.startswith("/") else "/") + u
        u = u.split("?")[0].split("#")[0].rstrip("/")
        if u not in seen_u:
            seen_u.add(u)
            urls.append(u)
    out: list[Screening] = []
    for u in urls[:40]:
        try:
            esoup = fetch_html(u)
        except Exception:
            continue
        out.extend(_parse_malba_evento(esoup, u, today, cutoff, ciclos))
    return out


def scrape_malba(semanas: int = 2, hoy: Optional[date] = None) -> list[Screening]:
    today = hoy or date.today()
    end = today + timedelta(weeks=semanas)
    result: list[Screening] = []
    seen: set[tuple] = set()

    # Ciclos vía páginas /evento/ PRIMERO: traen título/director/ciclo limpios
    # del bloque "Programación". Son la fuente autoritativa para esas películas,
    # así que después la agenda día-a-día NO las vuelve a agregar (evita
    # duplicados tipo "Family Portrait" y directores sucios).
    covered_ciclo: set[tuple] = set()

    def _mnorm(t: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()

    # Los ciclos con Programación escrita (ver _parse_malba_evento), y qué
    # funciones salieron de la agenda y no de una de esas Programaciones.
    ciclos: dict = {}
    de_agenda: set = set()
    try:
        for s in scrape_malba_eventos(today, end, ciclos):
            key = (s.title, s.fecha, s.hora)
            if key in seen:
                continue
            seen.add(key)
            covered_ciclo.add((_mnorm(s.title), s.fecha))
            result.append(s)
    except Exception:
        pass

    # Build (weekday, hora) → ciclo_name map for cycles/series; standalone films
    # ("Continúa") populate it for completeness but we won't tag those as ciclo.
    ciclo_map: dict[tuple[int, str], str] = {}
    try:
        for entry in scrape_malba_ciclos():
            if entry["tipo"] in ("Ciclo", "Proyecciones"):
                ciclo_map[(entry["weekday"], entry["hora"])] = entry["name"]
    except Exception:
        pass

    d = today
    while d <= end:
        url = f"https://malba.org.ar/agenda/on/{d.year}/{d.month:02d}/{d.day:02d}/"
        try:
            soup = fetch_html(url)
        except Exception:
            d += timedelta(days=1)
            continue

        for span in soup.find_all("span", class_="elementor-post-info__item--type-custom"):
            text = span.get_text(strip=True)
            if "Cine" not in text:
                continue

            # Parse the time from the span text (e.g. "18:40 Cine")
            time_m = re.match(r"(\d{1,2}:\d{2})", text)
            hora = f"{int(time_m.group(1).split(':')[0]):02d}:{time_m.group(1).split(':')[1]}" if time_m else "??"

            # Card = el ancestro MÁS CERCANO que tiene un título. El link a
            # /evento/ es opcional: MALBA no lo pone en todas las funciones
            # (p.ej. "Cordero de Dios" no es clickeable) y antes ésas se
            # perdían por exigir link+título. Tomar el ancestro más cercano
            # evita agarrar un contenedor con varias cards (título equivocado).
            card = None
            node = span.parent
            for _ in range(15):
                if node is None:
                    break
                if node.find(class_=re.compile(r"post-title|page-title|entry-title")):
                    card = node
                    break
                node = node.parent

            if card is None:
                continue

            link = card.find("a", href=re.compile(r"/evento/"))
            title_el = card.find(class_=re.compile(r"post-title|page-title|entry-title"))
            ticket_url = link["href"] if link else "https://malba.org.ar/cine/"
            title = title_el.get_text(strip=True) if title_el else ""

            if not title:
                continue
            # Skip ciclo cards (ej "Generación del 60") — sus pelis individuales
            # aparecen por separado en otros cards
            if title in MALBA_KNOWN_CICLOS:
                continue
            # Ya la trajo (más limpia) el scrape de ciclos /evento/ ese día.
            if (_mnorm(title), d.isoformat()) in covered_ciclo:
                continue

            # Clave normalizada (case-insensitive) para que la misma función no
            # se duplique cuando la agenda y la Programación del ciclo la
            # escriben con distinto casing ("Family Portrait" vs "Family portrait").
            key = (re.sub(r"\s+", " ", title).strip().lower(), d.isoformat(), hora)
            if key not in seen:
                seen.add(key)
                # Fallback ciclo desde matching weekday+hora (cobertura inicial)
                ciclo = ciclo_map.get((d.weekday(), hora), "")
                result.append(Screening(
                    cine="MALBA",
                    title=title,
                    fecha=d.isoformat(),
                    hora=hora,
                    ticket_url=ticket_url,
                    ciclo=ciclo,
                ))
                de_agenda.add(id(result[-1]))

        d += timedelta(days=1)

    # Enriquecer cada función con director / ciclo desde su página de evento.
    # Múltiples funciones de un mismo título comparten ticket_url → cache por URL.
    meta_cache: dict[str, dict] = {}
    for s in result:
        if not s.ticket_url:
            continue
        if s.ticket_url not in meta_cache:
            meta_cache[s.ticket_url] = fetch_malba_evento_meta(s.ticket_url)
        meta = meta_cache[s.ticket_url]
        if meta.get("director") and not s.director:
            s.director = meta["director"]
        if meta.get("ciclo") and not s.ciclo:
            s.ciclo = meta["ciclo"]

    # La agenda día por día no se entera cuando el museo cambia la
    # programación de un ciclo. El Romerazo iba a seguir el 22, 23, 29 y 30 de
    # octubre de 2026; a principios de mes el MALBA le dio esos días al
    # festival Asterisco y cortó la Programación del ciclo el 16/10, pero dejó
    # en la agenda sus nueve películas de esos días (Elvira Fernández,
    # vendedora de tienda el 22 a las 23, entre funciones del festival en la
    # misma sala) y se publicaron hasta que el 22 borró sus páginas. Una
    # función de la agenda no se publica si:
    #   · su página dice que es de un ciclo cuya Programación ya terminó: la
    #     última fecha del Romerazo era el 16/10;
    #   · ese ciclo ya da otra función a la misma hora ese día: es la misma con
    #     otro título ("Retrospectiva RAM" a las 22 del 29/10 es la
    #     "Retrospectiva Rafael Maino" del Asterisco);
    #   · su página ya no existe: la sacó el museo.
    # Lo que la agenda tiene de más en un ciclo que sigue se deja: en julio la
    # Programación de Revista Caligari dejó de nombrar Family Portrait del
    # 10/7 y la agenda la mantuvo, y no hay cómo saber cuál tenía razón.
    sacadas = []
    for s in result:
        if id(s) not in de_agenda:
            continue
        meta = meta_cache.get(s.ticket_url) or {}
        ciclo = ciclos.get(_malba_ciclo_clave(meta.get("ciclo", "")))
        if meta.get("borrado"):
            sacadas.append((s, "su página ya no existe"))
        elif ciclo and not ciclo["vigente"]:
            sacadas.append((s, f"{ciclo['nombre']} ya terminó según su programación"))
        elif ciclo and (s.fecha, s.hora) in ciclo["funciones"]:
            sacadas.append((s, f"{ciclo['nombre']} ya tiene otra función a esa hora"))
    if sacadas:
        fuera = {id(s) for s, _ in sacadas}
        result = [s for s in result if id(s) not in fuera]
        print(f"[malba: {len(sacadas)} funciones de la agenda descartadas — "
              + "; ".join(f"{s.title} {s.fecha} {s.hora}: {motivo}" for s, motivo in sacadas)
              + "]", end=" ", flush=True)

    return result


# ---------------------------------------------------------------------------
# Sala Lugones  (complejoteatral.gob.ar → entradasba.buenosaires.gob.ar)
# ---------------------------------------------------------------------------

def _ctba_url(ver_url: str) -> str:
    """Las URLs de complejoteatral.gob.ar suelen tener ñ/ó/í/:/espacios en el
    path: hace falta percent-encoding antes de pedirlas."""
    parts = urllib.parse.urlsplit(ver_url)
    safe_path = urllib.parse.quote(parts.path, safe="/-:,%")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, safe_path, parts.query, parts.fragment))


def _ctba_texto(html: str) -> str:
    """El texto plano de una página del CTBA, un renglón por bloque."""
    soup = BeautifulSoup(html, "html.parser")
    # get_text con "\n" preserva la estructura por bloque/párrafo, que es lo
    # que parse_ctba_program_text espera.
    raw = soup.get_text("\n")
    return "\n".join(re.sub(r"\s+", " ", ln).strip() for ln in raw.splitlines() if ln.strip())


def _ctba_legible(texto: Optional[str], titulo: str) -> bool:
    """Que lo que se bajó sea la página del evento y no un error, un desafío
    anti-bots o una página a medio cargar: tiene que nombrar el evento."""
    if not texto or len(texto) < 300:
        return False
    return not titulo or titulo_norm(titulo) in titulo_norm(texto)


def fetch_ctba_ver_page_sync(ver_url: str) -> Optional[str]:
    """Carga la página del evento (/produccion/, antes /ver/) por HTTP y
    devuelve texto plano, o None si no se pudo.

    Va por urllib porque playwright headless se venía quedando sin contenido en
    los runners de GH Actions (~299B en vez de 90KB). Con reintentos: el
    15/11/2026 el runner no pudo leer ninguna página de ciclo, y como esto
    no reintentaba, el scraper publicó el nombre de cada ciclo como si fuera
    una película (ver scrape_lugones).
    """
    try:
        html = fetch_bytes(_ctba_url(ver_url), timeout=20, intentos=3)
    except Exception:
        return None
    return _ctba_texto(html.decode("utf-8", errors="replace"))
def is_ctba_estreno_page(text: str) -> bool:
    return bool(re.search(r"\bEstreno\s+exclusivo\b", text, re.IGNORECASE))

def parse_ctba_estreno_page(text: str) -> dict:
    """
    Parsea la página /ver/ de un estreno (no ciclo). Patrón típico del bloque
    de metadata:
      "Título original: Mo shi lu  Título internacional: Stranger Eyes
       Singapur, Taiwán, Francia, Estados Unidos  2024  Mandarín  Color  126'
       – DCP 2K  Dirección y guion: Yeo Siew Hua  Producción: ..."

    Estrategia: localizar el bloque metadata acotado entre "Título original:"
    (o el principio) y "Dirección" — todo lo importante está ahí.
    """
    out: dict = {}

    # Localizar el bloque metadata: entre "Título original" (o inicio) y "Dirección"
    dir_idx = re.search(r"Direcci[óo]n(?:\s+y\s+gui[óo]n)?\s*:", text)
    block_end = dir_idx.start() if dir_idx else len(text)
    to_idx = text.find("Título original")
    if to_idx < 0:
        to_idx = text.find("Titulo original")
    block_start = to_idx if to_idx >= 0 else max(0, block_end - 400)
    block = text[block_start:block_end]

    # Original / international titles (consumen su propio segmento)
    mo = re.search(r"T[íi]tulo original\s*:\s*([^\n]+?)\s+(?:T[íi]tulo internacional|[A-ZÁÉÍÓÚÑ])", block)
    if mo:
        out["original_title"] = mo.group(1).strip().rstrip(",;:.")
    # Quitamos esos labels del bloque para que no contaminen la detección de país
    cleaned = re.sub(r"T[íi]tulo (?:original|internacional)\s*:\s*[^\n]+?(?=\s+(?:T[íi]tulo|[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:,|\s+\d{4})))", "", block)

    # Year
    my = re.search(r"\b(19\d{2}|20\d{2})\b", cleaned)
    if my:
        out["year"] = int(my.group(1))
        # País: segmento inmediatamente antes del año — palabras Capitalizadas separadas por coma
        before = cleaned[max(0, my.start() - 120):my.start()].rstrip()
        # Capturar la lista de países al final (uno o más, separados por coma)
        cm = re.search(
            r"((?:[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ]+(?:\s+(?:de\s+)?[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ]+)*)"
            r"(?:\s*,\s*[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ]+(?:\s+(?:de\s+)?[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ]+)*)*)\s*$",
            before,
        )
        if cm:
            countries = [c.strip() for c in cm.group(1).split(",") if c.strip()]
            if 1 <= len(countries) <= 5:
                out["country"] = ", ".join(countries[:4])

    # Duración: "126'" o "126 min" dentro del bloque metadata (no en sinopsis)
    md_dur = re.search(r"\b(\d{2,3})\s*['′]\s*(?:–|-|\s|$)", cleaned) or \
             re.search(r"\b(\d{2,3})\s*min\b", cleaned)
    if md_dur:
        out["duration"] = int(md_dur.group(1))

    # Director (busca en todo el text, no sólo en el block)
    md = re.search(
        r"Direcci[óo]n(?:\s+y\s+gui[óo]n)?\s*:\s*([^\n.]+?)(?:\s+(?:Producci[óo]n|Gui[óo]n|Fotograf[íi]a|Con|Producido|Sonido|Montaje|Reparto|M[úu]sica|Edici[óo]n|$))",
        text,
    )
    if md:
        out["director"] = md.group(1).strip().rstrip(",")

    return out


def parse_ctba_grouped_dates_event(text: str) -> dict:
    """
    Maneja eventos del CTBA con formato:
        TITULO
        DIRECTOR(es)
        Estreno
        ...
        TITULO (AÑO)
        DíaSemana N[, día N]... [y día N,] HH(.MM|:MM)? horas
        ...

    Devuelve {director, year, country, dates: [(date, "HH:MM"), ...]} o {}.
    Útil para estrenos como 'La noche está marchándose ya' que no usan el
    bloque "Título original / Dirección" sino fechas agrupadas.
    """
    out: dict = {"dates": []}

    # Año y título: línea final "TÍTULO (YYYY)" antes de la lista de fechas
    ty = re.search(r"^([A-ZÁÉÍÓÚÑ][^\n(]+?)\s*\((\d{4})\)\s*$", text, re.MULTILINE)
    if ty:
        out["year"] = int(ty.group(2))

    # Director: línea inmediata previa al marcador "Estreno" (encabezado típico).
    # OJO: a veces esa línea es una nota del cupo ("Siete únicas funciones") y no
    # el director — la descartamos para no ensuciar el campo (el enrichment /
    # override lo completa bien).
    dm = re.search(r"\n([A-ZÁÉÍÓÚÑ][^\n]+?)\s*\nEstreno(?:\s|\n)", text)
    if dm:
        cand = re.sub(r"\s+", " ", dm.group(1)).strip()
        if not re.search(r"funci[óo]n|[úu]nicas?|estreno|presenta|exclusiv|anticipo|\bciclo\b",
                         cand, re.IGNORECASE):
            out["director"] = cand

    # Mes contextual: buscar "de MES" cerca del primer "Del N al N de MES" o
    # "a partir del DíaSemana N de MES".
    month: Optional[int] = None
    mm = re.search(
        r"(?:Del\s+\d+\s+al\s+\d+|a\s+partir\s+del\s+\w+\s+\d+)\s+de\s+"
        r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)",
        text, re.IGNORECASE,
    )
    if mm:
        month = MESES_ES.get(mm.group(1).lower())
    if month is None:
        # Fallback: primer "de MES" en todo el texto
        m2 = re.search(
            r"\bde\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)\b",
            text, re.IGNORECASE,
        )
        if m2:
            month = MESES_ES.get(m2.group(1).lower())
    if month is None:
        return out

    # Año contextual: si no salió del título-año, usar año actual y avanzar si el
    # mes contextual ya pasó este año
    year = out.get("year") or date.today().year
    today = date.today()
    if year < today.year:
        # Película de archivo: la programación es para el año actual o siguiente
        year = today.year
    if year == today.year and month < today.month:
        year += 1

    # Líneas tipo "Jueves 4, viernes 5 y sábado 6, 20.30 horas"
    date_line_re = re.compile(
        r"((?:Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[áa]bado|Domingo)\s+\d+"
        r"(?:\s*[,y]+\s*(?:Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[áa]bado|Domingo)\s+\d+)*)"
        r"\s*,?\s+(\d{1,2})(?:[.:](\d{2}))?\s+horas?",
        re.IGNORECASE,
    )
    for m in date_line_re.finditer(text):
        days_str = m.group(1)
        hour = int(m.group(2))
        minute = int(m.group(3) or 0)
        # Extraer todos los números de día del segmento
        day_nums = [int(d) for d in re.findall(r"\d+", days_str)]
        for dn in day_nums:
            try:
                d = date(year, month, dn)
                out["dates"].append((d, f"{hour:02d}:{minute:02d}"))
            except ValueError:
                pass

    return out


def parse_ctba_program_text(normalized: str) -> dict[tuple[int, str], list[dict]]:
    """
    Parsea texto plano de una página /ver/ de ciclo CTBA (Sala Lugones).
    Captura Título, Director y Duración (ej: 93').

    Devuelve {(día, hora): [película, ...]}: una MISMA función puede tener varias
    películas (p.ej. el Syncro Film Fest, donde cada programa son varios cortos),
    así que acumulamos una lista por horario en vez de pisar.
    """
    mapping: dict[tuple[int, str], list[dict]] = {}

    # Header de día: debe estar en su propia línea. Esto descarta las
    # menciones inline tipo "Del jueves 21 al martes 26 de mayo se proyecta..."
    # que aparecen en sinopsis y rompían el chunking.
    day_re = re.compile(
        r"\n(?:Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[aá]bado|Domingo)\s+(\d{1,2})(?=\s*\n)",
    )
    # Bloques horarios. Soporta:
    #   A las 15 horas
    #   A las 15 y 21 horas
    #   A las 20.30 horas
    #   A las 15:30 horas
    #   A las 20.30 hs. / hs / h      ← la página los mezcla y antes no matcheaban
    #
    # Que una cabecera NO matchee no deja la función afuera: las películas que
    # venían abajo se le suman al bloque horario ANTERIOR, o sea que aparecen en
    # cartelera con el horario de otra función. Por eso conviene ser generoso acá.
    hour_re = re.compile(
        r"A las (\d{1,2})(?:[.:](\d{2}))?(?:\s+y\s+(\d{1,2})(?:[.:](\d{2}))?)?"
        r"\s*(?:horas?|hs\.?|h)\b",
        re.IGNORECASE,
    )
    # Cabecera del bloque-peli: TITLE en su propia línea, luego (paren con meta).
    # Soporta:
    #   (Original; País; Año)                ← variante "3 segmentos"
    #   (Original; País/Co-producción, Año)  ← idem, coma antes del año
    #   (País; Año)                          ← variante "2 segmentos" (sin original)
    #   (País/Co-producción, Año)            ← idem 2 seg, coma antes del año
    # Y tolera saltos de línea dentro del paréntesis.
    film_head_re = re.compile(
        r"^([A-ZÁÉÍÓÚÑ0-9][^\n(]+?)\s*\n+\(([^)]+?)\)",
        re.MULTILINE,
    )
    # Director: captura hasta el fin de línea para no cortar en abreviaturas
    # ("F. W. Murnau", "A. W. Sandberg", "Joseph L. Mankiewicz")
    director_re = re.compile(r"Direcci[óo]n[:\s]+([^\n]+)", re.IGNORECASE)
    # Duración: "(84'; DM)" — apóstrofes U+0027 / U+2019 / U+2032
    duration_re = re.compile("\\((\\d{2,3})\\s*['’′]")

    def _parse_paren_meta(paren: str) -> Optional[dict]:
        """De `(Sparrows; EE:UU; 1926)` o `(País; 1972)` extrae year/country/original.
        Rechaza paréntesis que tienen SOLO año tipo `(1966)` — son menciones
        espurias en sinopsis, no headers reales de película.
        """
        s = re.sub(r"\s+", " ", paren).strip()
        ym = re.search(r"(?:^|[;,])\s*(\d{4})\s*$", s)
        if not ym:
            return None
        year = int(ym.group(1))
        pre = s[: ym.start()].strip().rstrip(",;").strip()
        parts = [p.strip() for p in re.split(r"\s*;\s*", pre) if p.strip()]
        if not parts:
            return None  # `(1966)` suelto → mención en sinopsis, no header de peli
        out: dict = {"year": year}
        if len(parts) >= 2:
            out["original_title"] = parts[0]
            out["country"] = "; ".join(parts[1:])
        else:
            out["original_title"] = ""
            out["country"] = parts[0]
        return out

    parts = day_re.split(normalized)
    for i in range(1, len(parts), 2):
        day_num = int(parts[i])
        chunk = parts[i + 1] if i + 1 < len(parts) else ""

        hour_matches = list(hour_re.finditer(chunk))
        for idx, hm in enumerate(hour_matches):
            # group(1)=hh1, group(2)=mm1, group(3)=hh2, group(4)=mm2
            hh_mm: list[tuple[int, int]] = [(int(hm.group(1)), int(hm.group(2) or 0))]
            if hm.group(3):
                hh_mm.append((int(hm.group(3)), int(hm.group(4) or 0)))

            sub_start = hm.end()
            sub_end = hour_matches[idx + 1].start() if idx + 1 < len(hour_matches) else len(chunk)
            sub = chunk[sub_start:sub_end]

            # Etiqueta del programa: la línea justo antes de "A las X horas"
            # (p.ej. "Programa de apertura" en un festival de cortos). Sirve para
            # distinguir a qué función pertenece cada corto.
            region = chunk[(hour_matches[idx - 1].end() if idx > 0 else 0):hm.start()]
            prog_label = ""
            for ln in reversed(region.splitlines()):
                ln = ln.strip()
                if not ln:
                    continue
                # Saltear líneas que parezcan película (terminan en "(...año)") o
                # sinopsis larga; quedarnos con una etiqueta corta tipo "Programa X".
                # También saltear notas de formato/duración sueltas tipo "(93';
                # DM)." y encabezados de día ("Miércoles 1°", "Lunes 5") — no son
                # un nombre de programa, sólo metadata/fechas residuales.
                is_film_year = re.search(r"\([^)]*\d{4}[^)]*\)", ln)
                is_format_note = ln.startswith("(") or re.search(r"\d{2,3}\s*['’′]", ln)
                is_day_header = re.match(
                    r"^(?:Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[áa]bado|Domingo)\b",
                    ln, re.IGNORECASE)
                if not is_film_year and not is_format_note and not is_day_header and len(ln) <= 60:
                    prog_label = ln
                break

            # Localizamos las cabeceras de peli; cada bloque horario suele
            # tener UNA peli, pero soportamos múltiples por las dudas.
            film_heads = list(film_head_re.finditer(sub))
            if not film_heads:
                continue
            for fi, fm in enumerate(film_heads):
                head_start = fm.start()
                head_end = (
                    film_heads[fi + 1].start() if fi + 1 < len(film_heads) else len(sub)
                )
                film_segment = sub[head_start:head_end]

                meta = _parse_paren_meta(fm.group(2))
                if not meta:
                    continue
                entry: dict = {
                    "title": fm.group(1).strip(),
                    "original_title": meta.get("original_title", ""),
                    "country": meta.get("country", ""),
                    "year": meta.get("year"),
                    "program": prog_label,
                }
                dm = director_re.search(film_segment)
                if dm:
                    d = re.sub(r"\s+", " ", dm.group(1)).strip()
                    # Quitar punto final y posibles "y guion: ..." final
                    d = re.sub(r"\s+y\s+gui[óo]n:.*$", "", d, flags=re.IGNORECASE)
                    entry["director"] = d.rstrip(".").strip()
                dur = duration_re.search(film_segment)
                if dur:
                    entry["duration"] = int(dur.group(1))

                for hh, mm in hh_mm:
                    mapping.setdefault((day_num, f"{hh:02d}:{mm:02d}"), []).append(entry)

    return mapping

# El listado de complejoteatral.gob.ar muestra los ciclos "próximos" y saca la
# tarjeta ANTES de que el ciclo termine. La Integral Pere Portabella se cayó el
# 1/9/2026 con funciones el 2 y el 3 todavía por delante, y como el scraper sólo
# conoce lo que el listado le muestra, esas cinco funciones se borraron de la
# cartelera. El merge de run.py preserva las de HOY, no las futuras, así que se
# perdieron sin que nada lo dijera: el jueves 3 el Lugones publicaba una sola
# función cuando tenía tres.
#
# La página /ver/ del ciclo, en cambio, sigue en pie: tres días después del
# final todavía servía el programa completo. Así que alcanza con acordarse de
# los eventos ya vistos y volver a leerlos aunque el listado los haya sacado.
# No es una lista escrita a mano —se llena sola con lo que publica el CTBA— y
# la fuente sigue siendo la misma página de siempre, no una copia nuestra.
#
# Un evento se olvida cuando su programa deja de tener funciones en la ventana
# (el ciclo terminó) o cuando hace CTBA_MEMORIA_DIAS que no aparece en el
# listado, lo que pase primero.
CTBA_EVENTOS_PATH = Path(__file__).parent / "data" / "ctba_eventos.json"
CTBA_MEMORIA_DIAS = 45


def _ctba_eventos_load() -> dict:
    try:
        d = json.loads(CTBA_EVENTOS_PATH.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _ctba_eventos_save(recordados: dict) -> None:
    try:
        CTBA_EVENTOS_PATH.parent.mkdir(parents=True, exist_ok=True)
        CTBA_EVENTOS_PATH.write_text(
            json.dumps(recordados, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8")
    except Exception as e:
        print(f"  · [Lugones] no se pudo guardar la memoria de eventos: {e}")


def _ctba_eventos_pendientes(events: list[dict], recordados: dict,
                             hoy: date) -> list[dict]:
    """Los eventos que el listado ya no muestra pero que todavía puede valer la
    pena releer. Anota de paso los que sí aparecieron hoy."""
    en_listado = {ev["ver_url"] for ev in events if ev.get("ver_url")}
    for ev in events:
        if ev.get("ver_url"):
            recordados[ev["ver_url"]] = {
                "titulo": ev.get("title", ""),
                "ticket_url": ev.get("ticket_url", ""),
                "visto": hoy.isoformat(),
            }
    pendientes = []
    for url, e in recordados.items():
        if url in en_listado or not isinstance(e, dict):
            continue
        try:
            visto = date.fromisoformat(e.get("visto", ""))
        except ValueError:
            continue
        if not 0 <= (hoy - visto).days <= CTBA_MEMORIA_DIAS:
            continue
        pendientes.append({"title": e.get("titulo", ""),
                           "ticket_url": e.get("ticket_url", ""),
                           "ver_url": url})
    return pendientes


# En octubre de 2026 el CTBA rehízo la web en WordPress: la página de la sala
# (/sala-leopoldo-lugones) da 404 y la de cada ciclo pasó de /ver/<Título> a
# /produccion/<slug>/, con el mismo texto de programa. Las tarjetas son las de
# siempre, pero ahora están en la home, mezcladas con las de las otras salas:
# se toman las de cine que dicen Lugones en el lugar.
CTBA_HOME = "https://complejoteatral.gob.ar/"


def _ctba_anio_del_mes(mes: int, hoy: date) -> int:
    """El año del mes con que arranca un ciclo, cuando el programa no lo dice:
    el que deja ese mes a menos de medio año de hoy, para atrás o para adelante.

    Para atrás, porque un ciclo que empezó hace poco sigue (Borzage, del 11 de
    septiembre al 14 de octubre, leído en octubre); para adelante, porque hay
    programación adelantada (enero, leído en diciembre). Hasta el 15/11/2026 la
    cuenta era (hoy.month - mes) % 12 > 6, y el módulo convertía "el mes que
    viene" en "hace once meses": un ciclo de diciembre leído en noviembre se
    iba a 2027, fuera de la cartelera, hasta que arrancaba diciembre. Así
    faltaban Lubitsch, Wajda bis y las actrices japonesas del 4 al 13/12.
    """
    atras = hoy.month - mes
    if atras > 6:
        return hoy.year + 1     # enero, leído en diciembre
    if atras < -6:
        return hoy.year - 1     # diciembre, leído en enero
    return hoy.year


def _ctba_partir_por_mes(texto: str) -> list[str]:
    """Corta el programa de un ciclo donde el número de día baja (empieza otro
    mes). Cada parte arranca en el encabezado de su primer día."""
    day_re = re.compile(
        r"\n(?:Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[aá]bado|Domingo)\s+(\d{1,2})(?=\s*\n)")
    partes, ini, prev = [], 0, None
    for m in day_re.finditer(texto):
        dia = int(m.group(1))
        if prev is not None and dia < prev:
            partes.append(texto[ini:m.start()])
            ini = m.start()
        prev = dia
    partes.append(texto[ini:])
    return partes


async def scrape_lugones(page: Page) -> list[Screening]:
    """
    1. Lista los eventos de cine de la Sala Lugones en la home del CTBA.
    2. Para cada evento, lee su página (/produccion/): si es un ciclo, de ahí
       salen las películas con su día y hora.
    3. Si es un estreno (una sola película), las fechas salen de la página o
       de entradasba.

    Nunca se publica el nombre de un ciclo como película. El 15/11/2026 el
    runner no pudo leer ninguna página de ciclo, y los respaldos de entonces
    publicaron cada fecha de entradasba con el título del evento ("Homenaje a
    John Huston", "Herzog-Kinski: enemigo mío") y ciclo "Estreno". Ahora, si
    la página no se puede leer (ni por HTTP ni con el navegador) o tiene forma
    de ciclo y el parser no la entiende, ese evento no sale y la fuente queda
    marcada como caída: con menos funciones que su mínimo, run.py publica las
    de la corrida anterior (CINES_CON_CACHE) y la auditoría lo avisa.
    """
    soup = None
    try:
        soup = fetch_html(CTBA_HOME)
    except Exception as e:
        print(f"  · [Lugones] home por HTTP: {e}", flush=True)
    if soup is None or not soup.select("div.list-item-programacion"):
        await page.goto(CTBA_HOME, wait_until="networkidle", timeout=30000)
        await page.wait_for_timeout(3000)
        soup = BeautifulSoup(await page.content(), "html.parser")
    events: list[dict] = []

    for card in soup.select("div.list-item-programacion"):
        cat_el = card.select_one("span.category")
        if not cat_el or "cine" not in cat_el.get_text(strip=True).lower():
            continue
        lugar = card.select_one("span.place")
        if not lugar or "lugones" not in lugar.get_text(" ", strip=True).lower():
            continue

        title_el = card.select_one("h2.mango-grotesque")
        if not title_el:
            continue
        title = title_el.get_text(strip=True)
        if not title:
            continue

        ver_link = card.select_one("a[href*='/produccion/'], a[href*='/ver/']")
        ver_url = ver_link["href"] if ver_link and ver_link.get("href") else ""
        if ver_url and not ver_url.startswith("http"):
            ver_url = "https://complejoteatral.gob.ar" + ver_url

        buy_link = card.select_one("a.button.buy")
        ticket_url = buy_link["href"] if buy_link and buy_link.get("href") else ""

        events.append({"title": title, "ticket_url": ticket_url, "ver_url": ver_url})

    result: list[Screening] = []
    today = date.today()
    cutoff = today + timedelta(days=60)

    # Los que el listado sacó pero que pueden seguir teniendo funciones: se
    # releen de su propia página /ver/, igual que los del listado.
    # Las /ver/ del sitio viejo redirigen a una /produccion/ que no existe: el
    # ciclo ya vuelve por la home con su dirección nueva.
    recordados = {u: e for u, e in _ctba_eventos_load().items() if "/ver/" not in u}
    pendientes = _ctba_eventos_pendientes(events, recordados, today)
    if pendientes:
        print(f"  · {len(pendientes)} evento(s) fuera del listado, "
              f"releídos de su /ver/: "
              + ", ".join(e["title"][:28] or e["ver_url"][-28:] for e in pendientes),
              flush=True)
    events += pendientes
    solo_recordados = {e["ver_url"] for e in pendientes}
    rindieron: set[str] = set()
    # Lo que no se pudo leer en esta corrida, para FUENTES_CAIDAS: los eventos
    # del listado de hoy cuyo programa no se entendió.
    problemas: list[str] = []

    for ev in events:
        cycle_name = ev["title"]
        ticket_url = ev["ticket_url"]
        ver_url = ev["ver_url"]
        n_antes = len(result)
        del_listado = ver_url not in solo_recordados

        # Fetch /ver/ page ONCE; try cycle-format parse, fallback to estreno parse
        program: dict[tuple[int, str], dict] = {}
        estreno_meta: dict = {}
        ver_text: Optional[str] = None
        looks_like_cycle: bool = False
        is_estreno: bool = False
        ver_text_len = 0
        n_hour_blocks = 0
        if ver_url:
            ver_text = fetch_ctba_ver_page_sync(ver_url)
            if not _ctba_legible(ver_text, cycle_name):
                # Segundo intento con el navegador, como la home.
                try:
                    await page.goto(_ctba_url(ver_url), wait_until="domcontentloaded",
                                    timeout=30000)
                    await page.wait_for_timeout(1500)
                    ver_text = _ctba_texto(await page.content())
                except Exception:
                    ver_text = None
            if not _ctba_legible(ver_text, cycle_name):
                ver_text = None
            if ver_text:
                ver_text_len = len(ver_text)
                hour_blocks = re.findall(
                    r"A las \d{1,2}(?:\s+y\s+\d{1,2})?\s+horas?",
                    ver_text, re.IGNORECASE,
                )
                n_hour_blocks = len(hour_blocks)
                # Si la página es de un ciclo, nunca se usa el nombre del
                # evento como título aunque el parser falle. Contar bloques
                # "A las X horas" no sirve para saberlo: el 15/11/2026 el
                # estreno El tren fluvial tenía dos y los ciclos de Lubitsch y
                # de Wajda uno solo. Lo que sí separa es que la página de un
                # ciclo se presenta como tal ("un ciclo denominado…", "El
                # ciclo está integrado por…"), y la de un estreno no.
                looks_like_cycle = bool(re.search(r"\bciclo\b", ver_text, re.IGNORECASE))
                # "Estreno exclusivo" aparece tanto en estrenos genuinos como
                # en ciclos que acompañan a un estreno (ej Teresa Villaverde →
                # Justa). Heurística confiable: intentar parser de ciclo
                # primero. Si extrae películas, es ciclo. Si no, es estreno.
                program = parse_ctba_program_text(ver_text)
                if program:
                    is_estreno = False
                else:
                    is_estreno = True
                    estreno_meta = parse_ctba_estreno_page(ver_text)

        # Diagnóstico — muy útil para debuggear en runners
        print(
            f"  · {cycle_name[:50]:<50}  "
            f"ver_text={ver_text_len:>5}B  "
            f"hour_blocks={n_hour_blocks:>2}  "
            f"program={len(program):>2}  "
            f"estreno={'sí' if estreno_meta else 'no'}  "
            f"ciclo_visible={looks_like_cycle}",
            flush=True,
        )

        # Sin la página del evento no se sabe si es un ciclo o un estreno, y
        # sin el programa de un ciclo no se sabe qué película va cada día: en
        # los dos casos lo único que habría para publicar es el nombre del
        # evento, que en un ciclo no es una película. No sale nada.
        if not ver_text or (looks_like_cycle and not program):
            if del_listado:
                motivo = ("no se pudo leer" if not ver_text
                          else "tiene forma de ciclo y el parser no entendió el programa de")
                problemas.append(f"{motivo} «{cycle_name}» ({ver_url or 'sin página'})")
                print(f"  · ⚠️  [Lugones] «{cycle_name}» queda afuera: {motivo} su página",
                      flush=True)
            continue

        # Para ciclos (múltiples películas): construir fechas directamente desde el
        # programa, sin depender del entradasba ticket URL (que sólo cubre 1 film).
        if program and ver_text and not is_estreno:
            # El encabezado del ciclo puede abarcar DOS meses, p.ej.
            #   "Del jueves 23 de julio al domingo 2 de agosto".
            # El código viejo tomaba SÓLO el mes final ("agosto") con el regex
            # `al ... de (mes)` y lo aplicaba a TODOS los días → las funciones de
            # julio (23-31) quedaban en agosto y desaparecían de la cartelera de
            # la semana en curso ("falta todo el ciclo"). Ahora anclamos en el mes
            # INICIAL y recorremos los encabezados de día en su orden cronológico,
            # avanzando de mes cada vez que el número de día baja (rollover
            # julio→agosto, o de fin de año diciembre→enero).
            MONTH_RE = (
                r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto"
                r"|septiembre|setiembre|octubre|noviembre|diciembre)"
            )
            # Preferimos el mes que sigue al día inicial ("Del <díaSem> 23 de
            # julio ..."). Si el encabezado no lo nombra (formato de un solo mes,
            # "Del miércoles 6 al 27 de mayo"), caemos al mes final.
            anchor = re.search(
                r"\b[Dd]el\s+\w+\s+\d{1,2}\s+de\s+" + MONTH_RE + r"(?:\s+de\s+(\d{4}))?",
                ver_text, re.IGNORECASE,
            ) or re.search(
                r"\bal\s+\w+\s+\d{1,2}\s+de\s+" + MONTH_RE + r"(?:\s+de\s+(\d{4}))?",
                ver_text, re.IGNORECASE,
            )
            cycle_month: Optional[int] = None
            cycle_year: int = today.year
            anio_resuelto = False   # el programa dice el año, o salió del día de la semana
            if anchor:
                cycle_month = MESES_ES.get(anchor.group(1).lower())
                if anchor.group(2):
                    cycle_year = int(anchor.group(2))
                    anio_resuelto = True
            # Sin "Del <día> de <mes>" (funciones sueltas: "Miércoles 28"),
            # el mes sale del día de la semana: el primer mes, desde el
            # pasado, en que ese número cae ese día. Buscar cualquier mes
            # nombrado en el texto agarraba el de una cita ("Radar. Agosto
            # 1999") y mandaba las funciones de Imamura a agosto.
            if not cycle_month:
                primero = re.search(
                    r"\n(Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[aá]bado|Domingo)\s+(\d{1,2})(?=\s*\n)",
                    ver_text)
                if primero:
                    dia_sem = ["lunes", "martes", "miercoles", "jueves", "viernes",
                               "sabado", "domingo"].index(
                        unicodedata.normalize("NFKD", primero.group(1).lower())
                        .encode("ascii", "ignore").decode())
                    for k in range(-1, 7):
                        mes = (today.month - 1 + k) % 12 + 1
                        anio = today.year + (today.month - 1 + k) // 12
                        try:
                            cand = date(anio, mes, int(primero.group(2)))
                        except ValueError:
                            continue
                        if cand.weekday() == dia_sem and cand >= today - timedelta(days=31):
                            cycle_month, cycle_year = mes, anio
                            anio_resuelto = True
                            break
            # Último recurso: cualquier mención de mes.
            if not cycle_month:
                for m_name, m_num in MESES_ES.items():
                    if len(m_name) > 3 and m_name in ver_text.lower():
                        cycle_month = m_num
                        break

            if cycle_month:
                if not anio_resuelto:
                    cycle_year = _ctba_anio_del_mes(cycle_month, today)

                # El programa se lee por mes: parse_ctba_program_text indexa
                # por (día, hora), y en un ciclo de más de un mes el 13 de
                # septiembre y el 13 de octubre a la misma hora se pisaban
                # (Borzage, del 11/9 al 14/10, perdía la función del 13/10).
                # Los encabezados de día están en orden cronológico, así que
                # cada vez que el número baja empieza el mes siguiente.
                funciones_ciclo = []
                cur_month, cur_year = cycle_month, cycle_year
                for k, parte in enumerate(_ctba_partir_por_mes(ver_text)):
                    if k:
                        cur_month += 1
                        if cur_month > 12:
                            cur_month, cur_year = 1, cur_year + 1
                    for (day_num, hora), entries in parse_ctba_program_text(parte).items():
                        funciones_ciclo.append(((cur_month, cur_year), day_num, hora, entries))

                for ym, day_num, hora, entries in funciones_ciclo:
                    try:
                        d = date(ym[1], ym[0], day_num)
                    except ValueError:
                        continue
                    if d < today or d > cutoff:
                        continue
                    # Una función puede tener varias películas (cortos del mismo
                    # programa): emitimos una fila por cada una, misma fecha/hora.
                    for entry in entries:
                        # Ciclo + nombre del programa (ej. "Syncro Film Fest -
                        # Programa de apertura") para distinguir cada función.
                        prog = entry.get("program", "")
                        ciclo_label = f"{cycle_name} - {prog}" if prog else cycle_name
                        result.append(Screening(
                            cine="Sala Lugones",
                            title=entry["title"],
                            fecha=d.isoformat(), hora=hora,
                            ticket_url=ticket_url,
                            ciclo=ciclo_label,
                            director=entry.get("director", ""),
                            country=entry.get("country", ""),
                            year=entry.get("year"),
                            duration=entry.get("duration"),
                            original_title=entry.get("original_title", ""),
                        ))
            continue  # siguiente evento — no ir a entradasba

        # Antes del fallback "Sin fecha", probar parser de fechas-agrupadas
        # (estrenos como "La noche está marchándose ya" que listan
        # "Jueves 4, viernes 5 y sábado 6, 20.30 horas" en el /ver/ y todavía
        # no tienen entradas en entradasba).
        if ver_text and not program:
            sp = parse_ctba_grouped_dates_event(ver_text)
            sp_dates = sp.get("dates", [])
            if sp_dates:
                for d, hora in sp_dates:
                    if d < today or d > cutoff:
                        continue
                    result.append(Screening(
                        cine="Sala Lugones",
                        title=cycle_name,
                        fecha=d.isoformat(),
                        hora=hora,
                        ticket_url=ticket_url,
                        ciclo="Estreno",
                        director=sp.get("director", ""),
                        year=sp.get("year"),
                    ))
                continue

        # Acá sólo llegan estrenos (una película, la del título del evento):
        # los ciclos ya salieron por su programa o quedaron afuera arriba.
        if not ticket_url or "entradasba" not in ticket_url:
            # Anunciado sin días ni entradas todavía. Antes salía como una
            # fila "Sin fecha", que la web no muestra.
            print(f"  · [Lugones] «{cycle_name}»: todavía sin fechas ni entradas", flush=True)
            continue

        try:
            await page.goto(ticket_url, wait_until="networkidle", timeout=20000)
            await page.wait_for_timeout(2500)
            ticket_soup = BeautifulSoup(await page.content(), "html.parser")

            for fecha_card in ticket_soup.select("div.fecha-card"):
                day_el = fecha_card.select_one("div.dia-numero")
                month_el = fecha_card.select_one("div.dia-nombre")
                time_el = fecha_card.select_one("div.horario-unico")

                if not (day_el and month_el and time_el):
                    continue

                day = int(re.sub(r"\D", "", day_el.get_text()))
                month_str = month_el.get_text(strip=True).lower()[:3]
                month = MESES_ES.get(month_str)
                hora_raw = time_el.get_text(strip=True)

                if not month:
                    continue

                hora = parse_time_str(hora_raw) or "??"

                try:
                    d = date(today.year, month, day)
                    if d < today - timedelta(days=1):
                        d = date(today.year + 1, month, day)
                    if d > cutoff:
                        continue

                    # Película individual (estreno): la metadata viene de su
                    # página y el ciclo es "Estreno".
                    result.append(Screening(
                        cine="Sala Lugones",
                        title=cycle_name,  # acá title==film_name
                        fecha=d.isoformat(), hora=hora,
                        ticket_url=ticket_url,
                        ciclo="Estreno",
                        director=estreno_meta.get("director", ""),
                        country=estreno_meta.get("country", ""),
                        year=estreno_meta.get("year"),
                        duration=estreno_meta.get("duration"),
                    ))
                except ValueError:
                    pass

        except Exception as e:
            if del_listado:
                problemas.append(f"entradasba no cargó las fechas de «{cycle_name}» ({e})")

        if ver_url and len(result) > n_antes:
            rindieron.add(ver_url)

    if problemas:
        marcar_fuente_caida("Sala Lugones", "; ".join(problemas))

    # Un evento que ya no está en el listado y que tampoco dio funciones se
    # olvida acá mismo: el ciclo terminó y no hay nada que releer mañana.
    for url in solo_recordados - rindieron:
        recordados.pop(url, None)
    for url, e in list(recordados.items()):
        try:
            if (today - date.fromisoformat(e.get("visto", ""))).days > CTBA_MEMORIA_DIAS:
                recordados.pop(url, None)
        except (ValueError, AttributeError, TypeError):
            recordados.pop(url, None)
    _ctba_eventos_save(recordados)

    # Deduplicar
    seen: set[tuple] = set()
    deduped = []
    for s in result:
        key = (s.title, s.fecha, s.hora)
        if key not in seen:
            seen.add(key)
            deduped.append(s)
    return deduped


# ---------------------------------------------------------------------------
# Cacodelphia  (newsletter semanal por mail; la SPA queda de fallback)
# ---------------------------------------------------------------------------
#
# El cine manda cada miércoles/jueves un newsletter con la programación de la
# semana, y ese mail es mejor fuente que la web: trae título, ciclo,
# clasificación, horarios y el link exacto a la ficha, ya tabulado. La SPA en
# cambio obliga a descubrir links, esperar a que hidrate Vue y clickear tab por
# tab de fecha.
#
# Tres cosas que salieron de leer el histórico de la casilla, y que explican por
# qué el parser hace lo que hace:
#
#   · Se parsea el HTML, NO el text/plain. Las dos partes del mail se generan
#     por separado y divergen. El plano del 11/6/2026 se comió la función
#     "Lunes 15, 15:10hs" de LETRAS ROBADAS, y en la fe de erratas del 6/8/2026
#     corrigieron el HTML ("6 al 12 Agosto") dejando el plano con el mes viejo
#     ("6 al 12 Julio"). El HTML es lo que ve el lector.
#
#   · Las fechas se anclan en el header Date: del mail, nunca en el texto. Ese
#     mismo mail del 6/8 salió con asunto "30 de Julio al 5 de Agosto" y cuerpo
#     "6 al 12 Julio": ni el asunto ni el encabezado sirven. Las líneas de
#     horario traen sólo día de semana + número ("Jue 6"), y resolver ese número
#     contra la fecha de envío alcanza para fijar mes y año.
#
#   · Un mail más nuevo pisa TODAS las fechas que menciona. Las fe de erratas
#     repiten la semana entera ya corregida; deduplicando sólo por (título,
#     fecha, hora) sobrevivirían justamente las funciones que la corrección
#     venía a sacar.
#
#   · Los rangos no incluyen los lunes. El cine abre de jueves a miércoles y
#     cierra los lunes salvo feriado, así que un "Jue 6 a Mié 12" son seis días,
#     no siete. Cuando sí abren un lunes feriado el mail lo nombra aparte
#     ("Lunes 15, 15:10hs" el 15/6/2026, Güemes movido al lunes), y de ahí sale
#     la regla: un lunes entra sólo si el mail lo nombra explícitamente.


_CACO_MAIL_FROM = "cineartecacodelphia.com.ar"
_CACO_HOME = "https://cineartecacodelphia.com.ar/"

# Argentina no tiene DST desde 2009, así que un offset fijo nos ahorra depender
# de que el runner tenga tzdata.
_ART = timezone(timedelta(hours=-3))

_CACO_DIAS_ABBR = {"lun": 0, "mar": 1, "mie": 2, "jue": 3,
                   "vie": 4, "sab": 5, "dom": 6}

# IMAP quiere "06-Aug-2026" y strftime("%b") depende del locale del runner.
_MESES_IMAP = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

_CACO_HORA_RE = re.compile(r"\b(\d{1,2}):(\d{2})")
_CACO_DIA_RE = re.compile(r"([A-Za-zÁÉÍÓÚÜáéíóúüñÑ]{3,10})\.?\s*(\d{1,2})\b")


def _sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if unicodedata.category(c) != "Mn")


def _caco_fecha(nombre: str, dia: int, enviado: date) -> Optional[date]:
    """Resuelve un "Jue 6" del mail a una fecha concreta.

    La ventana de 25 días es corta a propósito: en menos de 28 días un número de
    día aparece una sola vez, así que el número solo ya desambigua mes y año. El
    día de la semana se usa para confirmar, pero cuando no cierra gana el número
    — el cine se equivoca seguido con la abreviatura, y el número es lo que el
    lector usa para ir al cine.
    """
    wd = _CACO_DIAS_ABBR.get(_sin_acentos(nombre)[:3].lower())
    inicio = enviado - timedelta(days=2)
    cands = [d for d in (inicio + timedelta(days=i) for i in range(25))
             if d.day == dia]
    if not cands:
        return None
    if wd is not None:
        exactos = [d for d in cands if d.weekday() == wd]
        if exactos:
            return exactos[0]
    return cands[0]


def _caco_dias_nombrados(lineas: list[str], enviado: date) -> set[date]:
    """Fechas que el mail nombra explícitamente — día suelto o miembro de una
    lista, y también los extremos de un rango — a diferencia de las que quedan
    sólo implicadas por el interior de un rango.

    Se usa para decidir si un lunes está abierto: ver la nota del encabezado.
    """
    nombradas: set[date] = set()
    for linea in lineas:
        marcas = list(_CACO_HORA_RE.finditer(linea))
        if not marcas:
            continue
        for tramo in re.split(r"\s*-\s*", linea[:marcas[0].start()].rstrip(" ,")):
            for n, d in _CACO_DIA_RE.findall(tramo)[:2]:
                f = _caco_fecha(n, int(d), enviado)
                if f:
                    nombradas.add(f)
    return nombradas


def _caco_funciones(linea: str, enviado: date,
                    nombradas: Optional[set] = None) -> list[tuple[date, str]]:
    """Expande una línea de horarios a pares (fecha, "HH:MM").

    Formatos vistos, que además se combinan entre sí:
        Jue 6 a Mié 12, 18:00hs             rango
        Vie 7 - Sáb 8 - Mar 11, 18:40hs     lista
        Jue 2 - Sáb 4 a Mié 8, 19:00hs      lista con un rango adentro
        Miércoles 12, 19:00hs               día suelto, nombre completo
        Jue 6 a Mié 12, 16:20hs - 18:30hs   dos horarios para los mismos días

    El guión es ambiguo (separa días antes del primer horario y horarios
    después), así que cortamos en el primer horario en vez de partir por la
    coma, que a veces falta o viene despegada: "Vie 17 - Mié 22 , 16:40hs".
    """
    marcas = list(_CACO_HORA_RE.finditer(linea))
    if not marcas:
        return []
    horas = [f"{int(m.group(1)):02d}:{m.group(2)}"
             for m in marcas if int(m.group(1)) <= 23]
    if not horas:
        return []

    fechas: list[date] = []
    for tramo in re.split(r"\s*-\s*", linea[:marcas[0].start()].rstrip(" ,")):
        pares = _CACO_DIA_RE.findall(tramo)
        extremos = [f for f in (_caco_fecha(n, int(d), enviado)
                                for n, d in pares[:2]) if f]
        if not extremos:
            continue
        ini, fin = extremos[0], max(extremos[0], extremos[-1])
        # Un rango de más de dos semanas es basura del mail, no una temporada.
        d = ini
        while d <= fin and (d - ini).days <= 14:
            # Los lunes cierra, salvo feriado; y cuando abre, el mail lo nombra.
            if d.weekday() != 0 or nombradas is None or d in nombradas:
                fechas.append(d)
            d += timedelta(days=1)

    return [(f, h) for f in fechas for h in horas]


def _caco_ticket_url(a) -> str:
    """URL de la ficha desde el botón "Comprar Entradas".

    Mailjet envuelve el link en uno de tracking cuyo último segmento es la URL
    real en base64url. Si no desenvuelve a una URL del cine devolvemos el home,
    que es lo que hacía el scraper de la SPA.
    """
    href = (a.get("href") or "").strip() if a else ""
    if not href:
        return _CACO_HOME
    if _CACO_MAIL_FROM in href and "mjt.lu" not in href:
        return href
    seg = href.split("?")[0].rstrip("/").rsplit("/", 1)[-1]
    try:
        url = base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)).decode("utf-8")
    except Exception:
        return _CACO_HOME
    return url if url.startswith("http") and _CACO_MAIL_FROM in url else _CACO_HOME


def _caco_ciclo(celda) -> str:
    """Ciclo desde la banda roja que va arriba del poster ("CICLO LUIS ORTEGA").

    Sólo levantamos los ciclos de verdad: ESTRENO / REESTRENO / EXCLUSIVA /
    CLÁSICOS son etiquetas de marketing, no un programa, y ensuciarían el badge
    del sitio. Devolvemos el texto tal cual viene (en mayúsculas); run.py ya lo
    normaliza con _fix_caps.
    """
    bloque = celda.find_parent("table")
    if bloque is None:
        return ""
    for td in bloque.find_all("td"):
        if td.find("img"):
            break       # llegamos al poster: la banda del ciclo va antes
        txt = re.sub(r"\s+", " ", td.get_text(strip=True).replace("\xa0", " ")).strip()
        m = re.match(r"ciclo\s+(.+)$", txt, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return ""


def _caco_parse_mail(html: str, enviado: date) -> list[Screening]:
    """Saca las funciones de un newsletter. `enviado` es la fecha local del mail.

    Cada película es un <h3> con el título, seguido de <p>s: la clasificación,
    "Horarios:", una o más líneas de horarios, y "Sinopsis:". Nos quedamos con
    lo que hay entre "Horarios:" y "Sinopsis:".
    """
    soup = BeautifulSoup(html, "html.parser")
    bloques: list[tuple] = []

    for h3 in soup.find_all("h3"):
        celda = h3.parent
        title, ciclo_titulo = _caco_titulo_y_ciclo(h3.get_text(strip=True))
        if celda is None or not title:
            continue

        ps = celda.find_all("p", recursive=False)
        i_hor = i_sin = None
        for i, p in enumerate(ps):
            txt = _sin_acentos(p.get_text(" ", strip=True)).lower()
            if i_hor is None and txt.startswith("horarios"):
                i_hor = i
            elif i_hor is not None and txt.startswith("sinopsis"):
                i_sin = i
                break
        if i_hor is None:
            continue

        lineas = [p.get_text(" ", strip=True).replace("\xa0", " ")
                  for p in ps[i_hor + 1: i_sin if i_sin is not None else len(ps)]]
        # La banda roja manda; el sufijo del título es el respaldo (los
        # festivales no siempre traen banda propia).
        bloques.append((title, _caco_ciclo(celda) or ciclo_titulo,
                        _caco_ticket_url(celda.find("a")), lineas))

    # Los lunes hay que resolverlos mirando el mail entero: el "Lunes 15" que
    # avisa que ese feriado abren puede estar en la ficha de otra película.
    nombradas = _caco_dias_nombrados([l for b in bloques for l in b[3]], enviado)

    out: list[Screening] = []
    for title, ciclo, ticket, lineas in bloques:
        for linea in lineas:
            for fecha, hora in _caco_funciones(linea, enviado, nombradas):
                out.append(Screening(
                    cine="Cacodelphia", title=title,
                    fecha=fecha.isoformat(), hora=hora,
                    ticket_url=ticket, ciclo=ciclo,
                ))
    return out


def _caco_mails(dias: int = 30) -> list[tuple[datetime, str]]:
    """Baja los newsletters de la casilla por IMAP, del más nuevo al más viejo.

    Sin credenciales devuelve [] y el caller cae al scraping de la SPA, así que
    el repo sigue andando para cualquiera que lo clone sin secrets.
    """
    user = os.environ.get("GMAIL_USER", "").strip()
    # Google muestra la contraseña de aplicación en cuatro grupos de cuatro y
    # es normal pegarla con los espacios; el servidor no los quiere.
    pwd = re.sub(r"\s+", "", os.environ.get("GMAIL_APP_PASSWORD", ""))
    if not (user and pwd):
        return []

    desde = date.today() - timedelta(days=dias)
    since = f"{desde.day:02d}-{_MESES_IMAP[desde.month - 1]}-{desde.year}"

    mails: list[tuple[datetime, str]] = []
    M = imaplib.IMAP4_SSL(os.environ.get("GMAIL_IMAP_HOST", "imap.gmail.com"))
    try:
        M.login(user, pwd)
        # readonly: es la casilla personal del dueño, no se la marcamos leída.
        M.select("INBOX", readonly=True)
        typ, data = M.search(None, "FROM", f'"{_CACO_MAIL_FROM}"', "SINCE", since)
        if typ != "OK":
            return []
        for uid in (data[0] or b"").split():
            typ, raw = M.fetch(uid, "(RFC822)")
            if typ != "OK" or not raw or not isinstance(raw[0], tuple):
                continue
            msg = email.message_from_bytes(raw[0][1], policy=email.policy.default)
            parte = msg.get_body(preferencelist=("html",))
            if parte is None:
                continue
            try:
                enviado = email.utils.parsedate_to_datetime(msg["Date"])
            except Exception:
                continue
            if enviado.tzinfo is None:
                enviado = enviado.replace(tzinfo=timezone.utc)
            mails.append((enviado.astimezone(_ART), parte.get_content()))
    finally:
        try:
            M.logout()
        except Exception:
            pass

    # Por datetime, no por fecha: las fe de erratas salen el mismo día que el
    # mail que corrigen (6/8/2026: 11:04 y 11:14) y tienen que quedar primero.
    mails.sort(key=lambda t: t[0], reverse=True)
    return mails


# Festivales que el cine marca como sufijo del título ("Amora Mora - 8° FINCA").
# La sigla no le dice nada a nadie en la columna de ciclo, así que la mapeamos
# al nombre largo. Una sigla que no esté acá igual se separa del título.
_CACO_FESTIVALES = {
    "FINCA": "Festival Internacional de Cine Ambiental",
}

_CACO_FESTIVAL_RE = re.compile(r"\s*[-–—|:]\s*(\d{1,2})\s*[°º]\s*([^\-–—|:]{2,40})\s*$")

# Ciclos que el cine pega al final del título sin la palabra "Ciclo" y sin
# ordinal, así que no los agarra ninguno de los patrones de arriba: las cuatro
# funciones del DocBuenosAires entraron el 17/8/2026 como "Tu Rostro - Doc
# Bsas" con la columna de ciclo vacía. La clave es el sufijo normalizado (sin
# acentos ni espacios) porque el cine lo escribe distinto cada vez ("Doc Bsas",
# "DOC BSAS"), y el valor es cómo tiene que salir en la web.
#
# El nombre canónico va escrito EXACTAMENTE igual que en Lugones, que programa
# el mismo festival: si no coinciden carácter por carácter, la web los muestra
# como dos ciclos distintos y las funciones quedan separadas.
_CACO_CICLOS_PEGADOS = {
    "docbsas": "DocBuenosAires",
    "docbuenosaires": "DocBuenosAires",
    "docba": "DocBuenosAires",
}


def _caco_sufijo_conocido(sufijo: str) -> str:
    """Nombre canónico del ciclo si el sufijo es uno conocido, si no ''."""
    clave = re.sub(r"[^a-z0-9]+", "", _sin_acentos(sufijo).lower())
    return _CACO_CICLOS_PEGADOS.get(clave, "")


def _caco_titulo_y_ciclo(title: str) -> tuple[str, str]:
    """Separa del título el ciclo o festival que Cacodelphia le pega al final.

        "EL ÁNGEL - CICLO LUIS ORTEGA"  → ("EL ÁNGEL", "Luis Ortega")
        "Amora Mora - 8° FINCA"         → ("Amora Mora", "Festival Internacional…")
        "Tu Rostro - Doc Bsas"          → ("Tu Rostro", "DocBuenosAires")

    Dejar el sufijo adentro del título no sólo vacía la columna de ciclo:
    además rompe el enrichment. De las ocho películas del 8° FINCA que entraron
    el 7/8/2026 con el sufijo pegado, siete quedaron sin ficha de Letterboxd.
    """
    title = re.sub(r"\s+", " ", title).strip()

    m = re.search(r"\s*[-–—|:]\s*Ciclo\s+(.+)$", title, re.IGNORECASE)
    if m:
        return title[:m.start()].strip(), m.group(1).strip()

    m = re.match(r"^Ciclo\s+(.+?)\s*[-–—|:]\s*(.+)$", title, re.IGNORECASE)
    if m:
        return m.group(2).strip(), m.group(1).strip()

    m = _CACO_FESTIVAL_RE.search(title)
    if m:
        sigla = m.group(2).strip()
        # Un festival conocido manda su nombre canónico aunque venga con
        # ordinal ("40° DocBuenosAires"): así no se abre un ciclo nuevo por año.
        return (title[:m.start()].strip(),
                _caco_sufijo_conocido(sigla)
                or _CACO_FESTIVALES.get(sigla.upper(), f"{m.group(1)}° {sigla}"))

    # Sufijo pelado, sin "Ciclo" ni ordinal. Sólo se corta si es un ciclo que
    # conocemos: cortar cualquier cosa después de un guion se comería los
    # subtítulos que son parte del nombre de la película.
    m = re.search(r"\s*[-–—|:]\s*([^\-–—|:]{2,40})\s*$", title)
    if m:
        ciclo = _caco_sufijo_conocido(m.group(1))
        if ciclo:
            return title[:m.start()].strip(), ciclo

    return title, ""


def _caco_norm(title: str) -> str:
    """Título normalizado para cruzar mail contra web.

    Las dos fuentes escriben distinto la misma película ("LEVITICUS RITUAL DE
    SANGRE" vs "Leviticus: Ritual de sangre"), así que comparar los títulos
    crudos duplicaría en el sitio cada función que aparece en las dos.
    """
    return re.sub(r"[^a-z0-9]+", "", _sin_acentos(title).lower())


def _caco_clave(s: Screening) -> tuple:
    return (_caco_norm(s.title), s.fecha, s.hora)


def scrape_cacodelphia_mail(dias: int = 30) -> list[Screening]:
    """Funciones de los newsletters de los últimos `dias` días, sin la metadata
    que sólo está en la ficha del sitio."""
    hoy = date.today().isoformat()
    resultado: list[Screening] = []
    pisadas: set[str] = set()       # fechas ya cubiertas por un mail más nuevo
    vistas: set[tuple] = set()

    for enviado, html in _caco_mails(dias):
        try:
            funciones = _caco_parse_mail(html, enviado.date())
        except Exception as e:
            print(f"(mail del {enviado.date()} ilegible — {e})", end=" ", flush=True)
            continue
        for s in funciones:
            key = _caco_clave(s)
            if s.fecha in pisadas or s.fecha < hoy or key in vistas:
                continue
            vistas.add(key)
            resultado.append(s)
        pisadas |= {s.fecha for s in funciones}

    return resultado


async def scrape_cacodelphia(page: Page) -> list[Screening]:
    """Cartelera de Cacodelphia (mail + SPA), con la duración que agrega la API
    de fichas (ver _caco_completar)."""
    funciones = await _scrape_cacodelphia_funciones(page)
    try:
        _caco_completar(funciones)
    except Exception as e:
        # Es metadata: sin ella las funciones salen igual.
        print(f"(fichas por API fallaron — {e})", end=" ", flush=True)
    return funciones


async def _scrape_cacodelphia_funciones(page: Page) -> list[Screening]:
    """Cartelera de Cacodelphia: el newsletter manda sobre su semana, la SPA
    aporta el resto.

    El mail es la fuente confiable de la semana en curso (ver la nota del
    encabezado), pero no es toda la cartelera: la web publica además funciones
    sueltas más adelante — ciclos que se repiten, preestrenos — que el mail de
    esta semana no menciona. Así que las dos fuentes se suman, con el mail
    pisando su propia semana para que la SPA no reviva una función que una fe
    de erratas sacó.

    Si no hay credenciales IMAP o la casilla no tiene mails recientes, la SPA
    queda de fuente única (que es como venía funcionando esto).
    """
    funciones = scrape_cacodelphia_mail()
    if not funciones:
        print("(sin mails; sólo SPA)", end=" ", flush=True)
        return await scrape_cacodelphia_spa(page)

    # La SPA es la parte frágil y ya no es crítica para la cartelera: sin ella
    # se pierden las funciones de más adelante, pero la semana en curso sale
    # entera igual. Lo que sí se pierde son las duraciones, y sin director ni
    # año la duración es lo único que tiene el enrichment para elegir entre
    # homónimos: el 11/9/2026 la corrida de CI salió sin ninguna y Old Boy
    # quedó como 'Old Suffolk Boy'. Por eso tiene un segundo intento.
    spa: list[Screening] = []
    for intento in (1, 2):
        try:
            spa = await scrape_cacodelphia_spa(page)
        except Exception as e:
            print(f"(SPA falló, intento {intento} — {e})", end=" ", flush=True)
            continue
        if spa:
            break
        print(f"(SPA vacía, intento {intento})", end=" ", flush=True)
    if not spa:
        print("(seguimos sólo con el mail)", end=" ", flush=True)
        return funciones

    # El mail no trae duración/director/año/país, pero la pasada por la SPA ya
    # los sacó de cada ficha (y del trailer, vía oEmbed). Los copiamos por
    # título en vez de volver a visitar las fichas: sirven de hint para que el
    # enrichment de Letterboxd no matchee la película equivocada.
    meta = {}
    for s in spa:
        k = _caco_norm(s.title)
        if k not in meta and (s.duration or s.director or s.year):
            meta[k] = s
    for s in funciones:
        m = meta.get(_caco_norm(s.title))
        if m:
            s.duration, s.director = m.duration, m.director
            s.year, s.country = m.year, m.country

    # Unión, sin dejar que el mail pise la semana entera: la web tiene
    # trasnoches y funciones sueltas que el newsletter no publicita (p.ej.
    # "Totalmente Poseidos", jue 6/8/2026 23:15). A diferencia de un mail viejo
    # —que una fe de erratas deja obsoleto— la SPA es el propio sistema de
    # venta del cine, así que no vale la pena descartarla para blindarse contra
    # una función cancelada: perder una función es peor que mostrar una de más.
    vistas = {_caco_clave(s) for s in funciones}
    # Índice por (fecha, hora) para el caso en que los títulos no coinciden
    # exacto: el <h3> del mail viene truncado con puntos suspensivos
    # ("TANGALANGA CONTRAATACA...") mientras la web trae el título entero.
    por_horario: dict[tuple, list] = {}
    for s in funciones:
        por_horario.setdefault((s.fecha, s.hora), []).append(_caco_norm(s.title))

    for s in spa:
        key = _caco_clave(s)
        if key in vistas:
            continue
        n = _caco_norm(s.title)
        # Misma fecha y hora, y un título es prefijo del otro → es la misma
        # función. Sin esto se duplica en el sitio.
        if any(n.startswith(m) or m.startswith(n)
               for m in por_horario.get((s.fecha, s.hora), [])):
            continue
        vistas.add(key)
        por_horario.setdefault((s.fecha, s.hora), []).append(n)
        funciones.append(s)
    return funciones


# ---------------------------------------------------------------------------
# Cacodelphia — la duración por la API de fichas
# ---------------------------------------------------------------------------
#
# La SPA es una cáscara sobre la API de GAF, que es pública y contesta JSON:
# /nowPlaying/86 lista la cartelera y /movie/86/<pref> trae de cada película la
# duración, la sinopsis, el trailer y el poster. Director y año no los trae
# nunca ("datosTecnicos": "." en todas): están sólo impresos en el poster, y
# leerlo necesita un modelo con visión. Se probó con Claude (commit 0985fc8) y
# el 17/9/2026 se sacó a pedido de Mateo mientras no haya clave de Anthropic;
# sin director, el enrichment usa el desempate del cine (letterboxd._desempatar).
#
# La duración de la API sí sirve ya: no depende de que cargue la SPA. El
# 11/9/2026 la SPA falló en CI, el mail quedó sin duraciones y Old Boy salió
# como 'Old Suffolk Boy'.

_GAF_API = "https://apiv2.gaf.adro.studio"
_CACO_CINE_ID = 86
_CACO_PREF_RE = re.compile(r"/pelicula/\d+/([0-9a-f]{32})")


def _caco_api(path: str):
    """El `data` de una respuesta de la API de GAF, o None."""
    req = urllib.request.Request(
        f"{_GAF_API}/{path}",
        headers={"User-Agent": UA, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            resp = json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception:
        return None
    if not isinstance(resp, dict) or resp.get("status") != "ok":
        return None
    return resp.get("data")


def _caco_fichas_api() -> list[dict]:
    """Las películas en cartelera: pref, título y duración."""
    lista = _caco_api(f"nowPlaying/{_CACO_CINE_ID}")
    if not isinstance(lista, list):
        return []
    fichas: list[dict] = []
    for item in lista:
        pref = (item or {}).get("pref") if isinstance(item, dict) else None
        if not pref:
            continue
        data = _caco_api(f"movie/{_CACO_CINE_ID}/{pref}")
        movie = (data or {}).get("movie") if isinstance(data, dict) else None
        movie = movie or {}
        titulo, _ = _caco_titulo_y_ciclo(movie.get("nombre") or item.get("nombre") or "")
        try:
            duracion = int(movie.get("Duracion") or 0)
        except (TypeError, ValueError):
            duracion = 0
        fichas.append({
            "pref": pref,
            "titulo": titulo,
            "duracion": duracion if 20 <= duracion <= 600 else None,
        })
    return fichas


def _caco_ficha_de(s: Screening, fichas: list[dict]) -> Optional[dict]:
    """La ficha de una función: por el pref del link, que es exacto; si no,
    por título, aceptando el truncado del mail ("TANGALANGA CONTRAATACA...")
    sólo cuando una única ficha empieza así."""
    m = _CACO_PREF_RE.search(s.ticket_url or "")
    if m:
        for f in fichas:
            if f["pref"] == m.group(1):
                return f
    n = _caco_norm(s.title)
    if not n:
        return None
    exactas = [f for f in fichas if _caco_norm(f["titulo"]) == n]
    if len(exactas) == 1:
        return exactas[0]
    if exactas or len(n) < 8:
        return None
    prefijo = [f for f in fichas if _caco_norm(f["titulo"]).startswith(n)]
    return prefijo[0] if len(prefijo) == 1 else None


def _caco_completar(funciones: list[Screening], fichas: Optional[list[dict]] = None) -> None:
    """Completa la duración de las funciones con la API de fichas. Nunca pisa
    la que ya vino de la SPA."""
    if not funciones:
        return
    if fichas is None:
        fichas = _caco_fichas_api()
    if not fichas:
        print("(API de fichas sin respuesta)", end=" ", flush=True)
        return
    for s in funciones:
        f = _caco_ficha_de(s, fichas)
        if f and not s.duration and f["duracion"]:
            s.duration = f["duracion"]


# ---------------------------------------------------------------------------
# Cacodelphia — fallback: cineartecacodelphia.com.ar (Vue SPA)
# ---------------------------------------------------------------------------

_YT_ID_RE = re.compile(
    r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
_TRAILER_NOISE = ("trailer", "tráiler", "teaser", "oficial", "official", "hd", "4k", "min", "subt")


def _looks_like_person(s: str) -> bool:
    """Heurística para descartar basura del título del trailer: 1-4 palabras,
    alfabéticas, mayúscula inicial, sin términos de marketing."""
    if not s or len(s) > 50:
        return False
    if any(w in s.lower() for w in _TRAILER_NOISE):
        return False
    words = s.split()
    if not (1 <= len(words) <= 4):
        return False
    ok = sum(1 for w in words
             if w[:1].isupper() and re.fullmatch(r"[A-Za-zÁÉÍÓÚÑáéíóúñ'.\-]+", w))
    return ok >= max(1, len(words) - 1)


def _cacodelphia_trailer_meta(html: str) -> dict:
    """Extrae {director, year, country} del título del trailer de YouTube
    embebido en la ficha de Cacodelphia, vía oEmbed.

    La ficha NO expone director/año en texto, pero el trailer suele titularse
    "Título (trailer) · Director · AÑO · País · NN min". Es best-effort: si el
    formato no matchea (no hay separador "·" o no hay año plausible), devuelve
    {} y no agrega hints — preferimos no inventar a meter un dato erróneo.
    """
    m = _YT_ID_RE.search(html or "")
    if not m:
        return {}
    watch = f"https://www.youtube.com/watch?v={m.group(1)}"
    oembed = "https://www.youtube.com/oembed?url=" + urllib.parse.quote(watch, safe="") + "&format=json"
    try:
        req = urllib.request.Request(oembed, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception:
        return {}
    title_txt = data.get("title", "") or ""
    if "·" not in title_txt:
        return {}
    parts = [p.strip() for p in title_txt.split("·") if p.strip()]
    this_year = date.today().year
    out: dict = {}
    for i, p in enumerate(parts):
        if not re.fullmatch(r"(?:19|20)\d{2}", p):
            continue
        yr = int(p)
        if not (1920 <= yr <= this_year + 1):
            continue
        out["year"] = yr
        # Director = campo inmediatamente anterior (no el título en índice 0).
        if i >= 2 and _looks_like_person(parts[i - 1]):
            out["director"] = parts[i - 1]
        # País = campo siguiente, si parece un país (texto sin dígitos, corto).
        if i + 1 < len(parts):
            nxt = parts[i + 1]
            if nxt and not re.search(r"\d", nxt) and "min" not in nxt.lower() and len(nxt) <= 40:
                out["country"] = nxt
        break
    return out


async def scrape_cacodelphia_spa(page: Page) -> list[Screening]:
    """
    Página principal → links /pelicula/86/HASH → por cada película, click en
    cada tab de fecha y extraer horarios. La ficha no trae director/año en
    texto, así que los inferimos del título del trailer de YouTube (oEmbed)
    para que el enrichment valide bien y no matchee la película equivocada.

    Quedó de fallback: sólo corre si no hay newsletters en la casilla.
    """
    await page.goto("https://cineartecacodelphia.com.ar/", wait_until="networkidle")
    await page.wait_for_timeout(3000)

    html = await page.content()
    soup = BeautifulSoup(html, "html.parser")

    NON_TITLES = {"estreno", "cast", "subt", "2d", "3d", "subtitulado", "doblado"}
    seen_hrefs: set[str] = set()
    movie_links: list[tuple[str, str]] = []

    for a in soup.find_all("a", href=re.compile(r"^/pelicula/")):
        href = a["href"]
        if href in seen_hrefs:
            continue
        seen_hrefs.add(href)
        p_el = a.find("p", class_=lambda c: c and "truncate" in c.split())
        # El título suele traer el ciclo o el festival pegado ("El Jockey -
        # Ciclo Luis Ortega", "Amora Mora - 8° FINCA"): lo separamos.
        title, ciclo = _caco_titulo_y_ciclo(p_el.get_text(strip=True) if p_el else "")
        if title and len(title) > 1 and title.lower() not in NON_TITLES:
            movie_links.append((href, title, ciclo))

    result: list[Screening] = []
    seen_screenings: set[tuple] = set()

    for href, title, ciclo in movie_links:
        url = f"https://cineartecacodelphia.com.ar{href}"
        # Una ficha que no carga no puede llevarse puestas las demás: sin la
        # SPA el mail queda sin duraciones, y la duración es lo que usa el
        # enrichment para elegir entre homónimos.
        try:
            await page.goto(url, wait_until="networkidle")
            await page.wait_for_timeout(2000)
        except Exception as e:
            print(f"(la ficha de {title!r} no cargó — {e})", end=" ", flush=True)
            continue

        # Duración: la página muestra "NN MIN" justo debajo del título
        full_text = await page.evaluate("document.body.innerText")
        dur_match = re.search(r"\b(\d{1,3})\s*MIN\b", full_text)
        film_duration: Optional[int] = int(dur_match.group(1)) if dur_match else None

        # Director/año/país desde el trailer (la ficha no los trae en texto).
        detail_html = await page.content()
        tmeta = _cacodelphia_trailer_meta(detail_html)
        film_director = tmeta.get("director", "")
        film_year = tmeta.get("year")
        film_country = tmeta.get("country", "")

        date_tabs = await page.query_selector_all("div.date")
        if not date_tabs:
            continue

        for tab in date_tabs:
            tab_text = (await tab.inner_text()).strip()
            lines = [l.strip() for l in tab_text.split("\n") if l.strip()]
            fecha_str = lines[-1] if lines else ""
            fecha = parse_date_ddmm(fecha_str)

            if not fecha:
                continue
            try:
                if date.fromisoformat(fecha) < date.today():
                    continue
            except ValueError:
                pass

            try:
                await tab.click()
                await page.wait_for_timeout(600)
            except Exception:
                pass

            page_text = await page.evaluate("document.body.innerText")
            func_idx = page_text.lower().find("funciones para")
            segment = page_text[func_idx:func_idx + 400] if func_idx != -1 else page_text[:400]

            for t in re.findall(r"\b(\d{1,2}:\d{2})\b", segment):
                hora = f"{int(t.split(':')[0]):02d}:{t.split(':')[1]}"
                key = (title, fecha, hora)
                if key not in seen_screenings:
                    seen_screenings.add(key)
                    result.append(Screening(
                        cine="Cacodelphia", title=title,
                        fecha=fecha, hora=hora,
                        # `url` es la ficha de esta película, que es donde se
                        # compra; mandar al home obliga a buscarla de nuevo.
                        ticket_url=url,
                        ciclo=ciclo,
                        duration=film_duration,
                        director=film_director,
                        year=film_year,
                        country=film_country,
                    ))

    return result


# ---------------------------------------------------------------------------
# Cine Lorca  (Wix — la cartelera la suben como imagen, así que se carga
# manualmente desde data/lorca_manual.json)
# ---------------------------------------------------------------------------

import json
from pathlib import Path

LORCA_MANUAL_PATH = Path(__file__).parent / "data" / "lorca_manual.json"


LORCA_IMDB_BASE = (
    "https://www.imdb.com/showtimes/cinema/AR/ci1036356/AR/C1134/"
)


def _parse_lorca_imdb_text(text: str) -> list[dict]:
    """
    Parsea el innerText de la página de showtimes IMDb para Cine Lorca.

    Cada película aparece así (saltos de línea reales):

        El diablo viste a la moda 2
        20261h 59mPG-13
        6.7
         (42 k)
        Calificar
        Marcar como visto
        Estándar:
        4:00 PM
        8:20 PM

    Devuelve [{title, year, duration, times: ["HH:MM",...]}, ...].
    """
    lines = [ln.strip() for ln in text.splitlines()]
    out: list[dict] = []
    # Año + duración en una sola palabra: "20261h 59mPG-13" o "2026 1h 59m R"
    meta_re = re.compile(r"^(\d{4})(\d+)h(\d+)m", re.IGNORECASE)
    time_re = re.compile(r"^(\d{1,2}):(\d{2})\s+(AM|PM)$", re.IGNORECASE)

    i = 0
    while i < len(lines):
        compact = lines[i].replace(" ", "") if lines[i] else ""
        mm = meta_re.match(compact)
        if not mm:
            i += 1
            continue
        year = int(mm.group(1))
        duration = int(mm.group(2)) * 60 + int(mm.group(3))
        # La línea anterior no-vacía es el título
        title = ""
        k = i - 1
        while k >= 0 and not lines[k]:
            k -= 1
        if k >= 0:
            title = lines[k]
        # Recolectar horarios hasta el próximo meta o fin
        times: list[str] = []
        j = i + 1
        while j < len(lines):
            ln = lines[j]
            if not ln:
                j += 1
                continue
            if ln.startswith("Datos de horarios") or ln.startswith("Más para explorar"):
                break
            if meta_re.match(ln.replace(" ", "")):
                break
            tm = time_re.match(ln)
            if tm:
                h = int(tm.group(1))
                m = int(tm.group(2))
                ampm = tm.group(3).upper()
                if ampm == "PM" and h < 12:
                    h += 12
                elif ampm == "AM" and h == 12:
                    h = 0
                times.append(f"{h:02d}:{m:02d}")
            j += 1
        if title and times:
            out.append({"title": title, "year": year, "duration": duration, "times": times})
        i = j
    return out


async def _scrape_imdb_cinema(
    page: "Page",
    imdb_id: str,
    cine_name: str,
    ticket_url: str,
    semanas: int = 2,
    postal: str = "C1134",
) -> list[Screening]:
    """
    Scrapea IMDb showtimes para un cine genérico. imdb_id es el ID 'ciNNNNNN'.
    Cine_name se usa como discriminador para detectar el redirect/bot-block:
    la página debe contener el nombre.

    Si imdb_id está vacío, retorna inmediatamente lista vacía para que el
    caller caiga al fallback de La Nación.
    """
    if not imdb_id:
        return []
    today = date.today()
    end = today + timedelta(days=7 * semanas)
    result: list[Screening] = []
    seen: set[tuple] = set()

    base = f"https://www.imdb.com/showtimes/cinema/AR/{imdb_id}/AR/{postal}/"
    d = today
    while d <= end:
        url = f"{base}{d.isoformat()}/"
        text = ""
        for attempt in range(2):
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(3500 if attempt == 0 else 6000)
                text = await page.evaluate("document.body.innerText")
            except Exception:
                text = ""
            if cine_name in text:
                break

        if cine_name not in text:
            d += timedelta(days=1)
            continue

        for film in _parse_lorca_imdb_text(text):
            for hora in film["times"]:
                key = (film["title"], d.isoformat(), hora)
                if key in seen:
                    continue
                seen.add(key)
                result.append(Screening(
                    cine=cine_name,
                    title=film["title"],
                    fecha=d.isoformat(),
                    hora=hora,
                    ticket_url=ticket_url,
                    year=film.get("year"),
                    duration=film.get("duration"),
                ))
        d += timedelta(days=1)

    return result


# ───── Lanación: cartelera por sala ────────────────────────────────────
#
# IMDb dejó de servir la programación de Lorca (y de varias salas más).
# La Nación sí tiene una página por sala que lista las películas en cartel
# y desde el detail de cada peli sacamos los horarios en ESA sala.
# Solo trae el día actual — el cron diario lo va actualizando.

LANACION_BASE = "https://www.lanacion.com.ar"

def _parse_lanacion_film_funciones(text: str) -> dict[str, list[str]]:
    """
    Parsea el bloque 'FUNCIONES DE ...' del detail de una peli en lanacion
    y devuelve { sala_name: ["HH:MM", "HH:MM", ...], ... } juntando los
    horarios de TODOS los formatos (subtitulada, castellano, 3D, etc.)
    para esa sala.

    Estructura del texto:
        FUNCIONES DE
        EL DRAMA
        Lorca
        COMPRAR ENTRADAS
        subtitulada: 22:10
        Showcase Cinemas Norcenter
        COMPRAR ENTRADAS
        subtitulada: 16:50, 19:25, 21:50
        OTRAS PELÍCULAS
    """
    out: dict[str, list[str]] = {}
    start = text.find("FUNCIONES DE")
    end = text.find("OTRAS PELÍCULAS")
    if start < 0:
        return out
    block = text[start: end if end > start else len(text)]
    lines = [ln.strip() for ln in block.split("\n")]

    # La sala se identifica por POSICIÓN: cualquier línea que no sea
    # "Formato: HH:MM, HH:MM" abre una sala nueva y los horarios que siguen son
    # suyos. Antes el ancla era la línea "COMPRAR ENTRADAS" que iba debajo de
    # cada sala; La Nación la sacó (junto con "OTRAS PELÍCULAS") y sin ancla
    # current_sala nunca se seteaba: los siete cines comerciales quedaban en
    # cero. Sin ancla fija, un rediseño del botón ya no rompe el parseo.
    formato_re = re.compile(
        r"^[^:]{1,40}:\s*((?:\d{1,2}:\d{2})(?:\s*,\s*\d{1,2}:\d{2})*)\s*$")
    current_sala = ""
    for ln in lines:
        if not ln or ln == "COMPRAR ENTRADAS":
            continue
        m = formato_re.match(ln)
        if not m:
            current_sala = ln
            continue
        if not current_sala:
            continue
        for t in re.findall(r"\d{1,2}:\d{2}", m.group(1)):
            hh, mm = t.split(":")
            out.setdefault(current_sala, []).append(f"{int(hh):02d}:{mm}")
    # Dedup + sort
    for k in out:
        out[k] = sorted(set(out[k]))
    return out


def _scrape_lanacion_sala(slug: str, lanacion_name: str, cine_name: str,
                          ticket_url: str) -> list[Screening]:
    """
    Scrapea /cartelera-de-cine/sala/<slug> en lanacion.com.ar:
    1) Obtiene la lista de pelis en esa sala.
    2) Para cada peli, parsea su detail page y extrae los horarios de la
       sala (matcheando por `lanacion_name`).
    3) Devuelve Screenings con fecha=hoy (lanacion sólo muestra el día actual).
    """
    today = date.today().isoformat()
    sala_url = f"{LANACION_BASE}/cartelera-de-cine/sala/{slug}"
    try:
        sala_soup = fetch_html(sala_url)
    except Exception as e:
        print(f"[lanacion {slug}: no carga — {e}]", end=" ")
        return []

    film_paths: list[tuple[str, str]] = []  # (path, title-from-listing)
    seen: set[str] = set()
    for a in sala_soup.find_all("a", href=re.compile(r"^/cartelera-de-cine/pelicula/")):
        href = a["href"]
        if href in seen:
            continue
        seen.add(href)
        # El título de la listing es sólo un fallback — el bueno sale del h1 del
        # detalle. Desde ~julio de 2026 La Nación envuelve nada más que el
        # poster en el <a>, así que get_text() viene vacío: exigirlo dejaba la
        # listing en cero y con ella los siete cines comerciales.
        title = a.get_text(strip=True)
        if not title:
            img = a.find("img")
            title = re.sub(r"^P[óo]ster de\s+", "",
                           (img.get("alt") or "") if img else "").strip()
        film_paths.append((href, title))

    # Diagnóstico: si la listing no trae links de película, el sitio cambió de
    # estructura (o pasó a render por JS) y hay que rehacer el parser. Sin esto
    # el 0 es mudo y no se distingue de "hoy no hay funciones".
    if not film_paths:
        print(f"[lanacion {slug}: 0 links de película en la listing]", end=" ")

    result: list[Screening] = []
    for path, list_title in film_paths:
        try:
            det = fetch_html(LANACION_BASE + path)
        except Exception:
            continue
        text = det.get_text("\n", strip=True)
        # Título prolijo desde el h1 (la listing puede tener case raro)
        h1 = det.find("h1")
        title = (h1.get_text(strip=True) if h1 else list_title).strip()
        # Algunos h1 vienen en MAYÚSCULAS; preferimos sentence-case
        if title and title.isupper():
            title = title.capitalize()

        funciones = _parse_lanacion_film_funciones(text)
        horarios = funciones.get(lanacion_name, [])
        if not horarios:
            continue
        for hora in horarios:
            result.append(Screening(
                cine=cine_name,
                title=title,
                fecha=today,
                hora=hora,
                ticket_url=ticket_url,
            ))
    return result


# Cines que publican UNA grilla por semana, de jueves a miércoles: el mismo
# cuadro de horarios vale todos los días de esa franja. El Lorca lo dice en su
# propia cartelera —"PROGRAMACIÓN VÁLIDA DESDE EL 24/09 AL 30/09"—, pero esa
# cartelera es una imagen escaneada en un Wix y la fuente que se lee (La
# Nación) expone sólo el día de hoy. Resultado: la web mostraba las diez
# funciones de hoy y el resto de la semana en cero, cuando el cine ya había
# publicado los mismos horarios hasta el miércoles.
#
# Los multicines que también salen de La Nación (Cinépolis, Showcase) NO entran
# acá: cambian la grilla entre semana y fin de semana, así que repetirles el
# día de hoy sería inventarles funciones.
CINES_GRILLA_SEMANAL = {"Cine Lorca"}


def _cierre_de_la_semana(hoy: date) -> date:
    """El miércoles con el que termina la semana de programación en curso.
    Los estrenos entran los jueves, así que la franja va de jueves a
    miércoles; si hoy ES miércoles, la semana se termina hoy."""
    return hoy + timedelta(days=(2 - hoy.weekday()) % 7)


def proyectar_grilla_semanal(funciones: list[Screening],
                             hoy: Optional[date] = None) -> list[Screening]:
    """Completa hacia adelante las funciones de hoy de los cines que publican
    una grilla semanal, hasta el miércoles que cierra la franja.

    No pisa nada: si la fuente ya trajo esa función ese día, se deja la
    scrapeada. Y no se proyecta hacia atrás ni más allá del miércoles, que es
    donde la grilla publicada deja de valer."""
    hoy = hoy or date.today()
    hasta = _cierre_de_la_semana(hoy)
    if hasta <= hoy:
        return funciones
    vistas = {(s.cine, s.title, s.fecha, s.hora) for s in funciones}
    proyectadas: list[Screening] = []
    for s in funciones:
        if s.cine not in CINES_GRILLA_SEMANAL or s.fecha != hoy.isoformat():
            continue
        dia = hoy + timedelta(days=1)
        while dia <= hasta:
            k = (s.cine, s.title, dia.isoformat(), s.hora)
            if k not in vistas:
                vistas.add(k)
                proyectadas.append(replace(s, fecha=dia.isoformat()))
            dia += timedelta(days=1)
    return funciones + proyectadas


def scrape_lorca_lanacion() -> list[Screening]:
    """Cine Lorca via lanacion (fallback cuando IMDb no responde)."""
    return proyectar_grilla_semanal(_scrape_lanacion_sala(
        slug="lorca-sa110",
        lanacion_name="Lorca",
        cine_name="Cine Lorca",
        ticket_url="https://cinelorca.wixsite.com/cine-lorca",
    ))


# ───── IMDb + La Nación combinados ────────────────────────────────────
#
# IMDb servía la semana completa y La Nación sólo el día actual, así que la
# estrategia era IMDb primero con La Nación de fallback.
#
# Desde el 23/7/2026 IMDb dejó de servir showtimes: /showtimes/cinema/… devuelve
# 202 con el body vacío para todos los cines. Como el fallback también estaba
# roto, los siete comerciales pasaron diez días publicando la data preservada
# de la corrida del 23 (Cinemark Caballito llegó a mostrar UN título).
#
# IMDB_HABILITADO apaga esa primera pasada: son hasta 21 días × 4 cines de
# navegación con esperas de 3,5-6 s cada una — más de diez minutos de job para
# recibir páginas vacías. La Nación queda como fuente única. Se pierde la
# ventana a futuro (La Nación publica sólo hoy); si IMDb vuelve, alcanza con
# poner esto en True.
IMDB_HABILITADO = False

# Cine → (imdb_id, cine_display_name, ticket_url, lanacion_slug, lanacion_name)
# (imdb_id, cine_display_name, ticket_url, lanacion_slug, lanacion_name, imdb_postal)
IMDB_CINEMAS = [
    ("ci1036356", "Cine Lorca",             "https://cinelorca.wixsite.com/cine-lorca",
     "lorca-sa110",                           "Lorca",                       "C1134"),
    # Cinemark CABA (3 sucursales)
    ("ci1036344", "Cinemark Caballito",     "https://www.cinemark.com.ar/",
     "cinemark-caballito-sa130",              "Cinemark Caballito",          "C1134"),
    ("ci1036343", "Cinemark Palermo",       "https://www.cinemark.com.ar/",
     "cinemark-palermo-sa223",                "Cinemark Palermo",            "C1134"),
    ("",          "Cinemark Puerto Madero", "https://www.cinemark.com.ar/",
     "cinemark-puerto-madero-sa102",          "Cinemark Puerto Madero",      "C1134"),
    # Hoyts CABA (2 sucursales)
    ("ci1036354", "Hoyts Abasto",           "https://www.hoyts.com.ar/",
     "hoyts-abasto-de-buenos-aires-sa95",     "Hoyts Abasto de Buenos Aires","C1134"),
    ("",          "Hoyts Dot",              "https://www.hoyts.com.ar/",
     "hoyts-dot-sa520",                       "Hoyts Dot",                   "C1134"),
    # Cinépolis CABA (2 sucursales)
    ("ci1033339", "Cinépolis Houssay",      "https://www.cinepolis.com.ar/",
     "cinepolis-plaza-houssay-sa1225",        "Cinépolis Plaza Houssay",     "C1134"),
    ("ci1036368", "Cinépolis Recoleta",     "https://www.cinepolis.com.ar/",
     "cinepolis-recoleta-sa400",              "Cinépolis Recoleta",          "C1428"),
    # Showcase CABA (1 sucursal — Belgrano)
    ("",          "Showcase Belgrano",      "https://www.todoshowcase.com/",
     "showcase-cinemas-belgrano-sa170",       "Showcase Cinemas Belgrano",   "C1134"),
]


async def scrape_imdb_then_lanacion(page: Page, semanas: int = 2) -> list[Screening]:
    """
    Por cada cine en IMDB_CINEMAS:
      1) Intenta IMDb (multi-día, hasta `semanas` semanas)
      2) Si no devuelve nada, fallback a La Nación (solo hoy)
    Devuelve la unión deduplicada.
    """
    all_screenings: list[Screening] = []
    seen: set[tuple] = set()

    # IMDb se scrapea día por día, así que el costo crece linealmente con la
    # ventana. Lorca y los comerciales no publican funciones más allá de ~2-3
    # semanas, así que acotamos acá para no disparar el runtime del job (la
    # ventana larga de 2 meses solo tiene sentido para los cines de repertorio).
    imdb_semanas = min(semanas, 3)

    for imdb_id, cine_name, ticket_url, lan_slug, lan_name, postal in IMDB_CINEMAS:
        # Las salas del grupo Cinemark Hoyts van por su propia API, que trae
        # varios días y ficha técnica. Acá quedan Lorca, Cinépolis y Showcase.
        if cine_name in CINEMARKHOYTS_CINES:
            continue
        print(f"  · {cine_name}...", end=" ", flush=True)
        ss: list[Screening] = []
        # 1) IMDb (apagado: ver IMDB_HABILITADO)
        if IMDB_HABILITADO:
            try:
                ss = await _scrape_imdb_cinema(page, imdb_id, cine_name, ticket_url, imdb_semanas, postal=postal)
            except Exception as e:
                print(f"IMDb error — {e};", end=" ")
                ss = []
        # 2) Fallback La Nación si IMDb no devolvió nada (skipea si no hay slug)
        if not ss and lan_slug:
            try:
                ss = _scrape_lanacion_sala(lan_slug, lan_name, cine_name, ticket_url)
                print(f"fallback lanacion: {len(ss)} func.")
            except Exception as e:
                print(f"lanacion error — {e}")
                continue
        elif ss:
            print(f"{len(ss)} funciones (IMDb)")
        else:
            print("0 funciones")

        # El Lorca publica una grilla para toda la semana; La Nación, sólo hoy.
        for s in proyectar_grilla_semanal(ss):
            k = (s.cine, s.title, s.fecha, s.hora)
            if k in seen:
                continue
            seen.add(k)
            all_screenings.append(s)

    return all_screenings


# Cines comerciales de CABA scrapeados desde lanacion. Cada entry:
#   (sala_slug, lanacion_name, cine_display_name, ticket_url)
# Agregá más sucursales acá con la misma forma — el scraper las toma todas.
LANACION_COMMERCIAL_CINEMAS = [
    ("cinemark-caballito-sa130",            "Cinemark Caballito",         "Cinemark Caballito",     "https://www.cinemark.com.ar/"),
    ("cinemark-palermo-sa223",              "Cinemark Palermo",           "Cinemark Palermo",       "https://www.cinemark.com.ar/"),
    ("cinemark-puerto-madero-sa102",        "Cinemark Puerto Madero",     "Cinemark Puerto Madero", "https://www.cinemark.com.ar/"),
    ("hoyts-abasto-de-buenos-aires-sa95",   "Hoyts Abasto de Buenos Aires","Hoyts Abasto",          "https://www.hoyts.com.ar/"),
    ("hoyts-dot-sa520",                     "Hoyts Dot",                  "Hoyts Dot",              "https://www.hoyts.com.ar/"),
    ("cinepolis-plaza-houssay-sa1225",      "Cinépolis Plaza Houssay",    "Cinépolis Houssay",      "https://www.cinepolis.com.ar/"),
    ("showcase-cinemas-belgrano-sa170",     "Showcase Cinemas Belgrano",  "Showcase Belgrano",      "https://www.todoshowcase.com/"),
]


def scrape_commercial_lanacion() -> list[Screening]:
    """Itera la lista de salas comerciales en lanacion y dedup."""
    all_screenings: list[Screening] = []
    seen: set[tuple] = set()
    for slug, lan_name, cine_name, ticket_url in LANACION_COMMERCIAL_CINEMAS:
        print(f"  · {cine_name}...", end=" ", flush=True)
        try:
            ss = _scrape_lanacion_sala(slug, lan_name, cine_name, ticket_url)
        except Exception as e:
            print(f"error — {e}")
            continue
        added = 0
        for s in ss:
            k = (s.cine, s.title, s.fecha, s.hora)
            if k in seen:
                continue
            seen.add(k)
            all_screenings.append(s)
            added += 1
        print(f"{added} funciones")
    return all_screenings


# ───── Multiplex ──────────────────────────────────────────────────────
#
# La home sirve la grilla ENTERA en el HTML: ~1000 funciones (todas las salas ×
# todos los días × todas las pelis) como <span class="horario-btn"> con la data
# en atributos. El selector de fecha y el de complejo son filtros client-side
# que sólo agregan/sacan la clase `visible` — por eso elegir una fecha no
# dispara ningún request. Un solo GET trae toda la cartelera; no hace falta
# browser ni pedir la ficha de cada película.
#
# Se parsean los atributos y no el texto visible: son ISO-ish, sin ambigüedad
# de idioma, y sobreviven a cambios de CSS.
MULTIPLEX_BASE = "https://multiplex.com.ar"

# complejo_id → nombre de sala en sitedigo. Los IDs salen del <select id="complejo">
# de cualquier ficha (/peliculas/<slug>/).
#
# Las cuatro de AMBA. San Juan (190) queda afuera: es otra provincia, a 1.100 km.
# Para sumarla alcanza con descomentar — el resto del scraper la toma sola.
#
# El nombre de cada sala es el que usa la cadena, que es lo que la gente ve en
# la marquesina y en la web de Multiplex. "Canning" es el barrio (partido de
# Ezeiza); si algún día conviene, se cambia acá y sólo acá.
MULTIPLEX_COMPLEJOS = {
    "182": "Multiplex Belgrano",      # CABA
    "184": "Multiplex Lavalle",       # CABA
    "180": "Multiplex Canning",       # Canning, Ezeiza (GBA)
    "187": "Multiplex Pilar",         # Pilar (GBA)
    # "190": "Multiplex San Juan",    # provincia de San Juan
}

MULTIPLEX_TICKET_URL = f"{MULTIPLEX_BASE}/"


def _multiplex_fecha(dia: str) -> Optional[str]:
    """'08.13.2026' → '2026-08-13'.

    OJO: el orden es MM.DD.YYYY (americano), no DD.MM. Verificado contra el
    carrusel del sitio, que rotula ese mismo valor como "Jueves Ago 13".
    """
    m = re.fullmatch(r"\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\s*", dia or "")
    if not m:
        return None
    mes, day, anio = (int(x) for x in m.groups())
    try:
        return date(anio, mes, day).isoformat()
    except ValueError:
        return None


def _multiplex_card_info(card) -> tuple[str, str]:
    """(título, slug) de una tarjeta de película de la home.

    Las tarjetas las genera un loop de Elementor, así que el markup del título
    puede cambiar sin aviso: se prueban varias vías antes de rendirse.
    """
    slug = ""
    a = card.find("a", href=re.compile(r"/peliculas/[^/]+/?"))
    if a and a.get("href"):
        m = re.search(r"/peliculas/([^/?#]+)", a["href"])
        if m:
            slug = m.group(1)

    candidatos = []
    if a:
        candidatos.append(a.get_text(strip=True))
    for h in card.find_all(["h1", "h2", "h3", "h4", "h5"], limit=3):
        candidatos.append(h.get_text(strip=True))
    for el in card.select('[class*="titulo"], [class*="title"]')[:3]:
        candidatos.append(el.get_text(strip=True))
    img = card.find("img")
    if img:
        candidatos.append(re.sub(r"^(P[óo]ster|Afiche)\s+de\s+", "",
                                 img.get("alt") or "", flags=re.I).strip())

    for c in candidatos:
        # Descarta los CTA del propio botón ("Ver horarios", "Comprar entradas")
        if c and len(c) > 1 and not re.match(r"^(ver|comprar|m[áa]s)\b", c, re.I):
            return c.strip(), slug

    # Último recurso: el slug, que al menos es identificable a ojo en la web.
    return (slug.replace("-", " ").title() if slug else ""), slug


def scrape_multiplex(semanas: int = 2) -> list[Screening]:
    """Cartelera de Multiplex desde el HTML de la home (un solo GET)."""
    hoy = date.today()
    cutoff = (hoy + timedelta(weeks=semanas)).isoformat()
    hoy_str = hoy.isoformat()

    try:
        soup = fetch_html(MULTIPLEX_BASE + "/")
    except Exception as e:
        print(f"[multiplex: no carga — {e}]", end=" ")
        return []

    cards = soup.select("div.funcion-item")
    if not cards:
        # Diagnóstico explícito: sin esto un rediseño del sitio devuelve 0 y se
        # confunde con "hoy no hay funciones" (pasó con lanacion en julio).
        print("[multiplex: 0 tarjetas .funcion-item — cambió el markup]", end=" ")
        return []

    result: list[Screening] = []
    seen: set[tuple] = set()
    sin_titulo = 0
    desfasadas = 0

    for card in cards:
        titulo, slug = _multiplex_card_info(card)
        if not titulo:
            sin_titulo += 1
            continue
        ticket = f"{MULTIPLEX_BASE}/peliculas/{slug}/" if slug else MULTIPLEX_TICKET_URL

        for span in card.select("[data-hora][data-complejo][data-dia]"):
            cine = MULTIPLEX_COMPLEJOS.get(str(span.get("data-complejo", "")).strip())
            if not cine:
                continue                      # sucursal fuera de scope
            fecha = _multiplex_fecha(span.get("data-dia", ""))
            if not fecha or fecha < hoy_str or fecha > cutoff:
                continue
            hora = str(span.get("data-hora", "")).strip()
            if not re.fullmatch(r"\d{1,2}:\d{2}", hora):
                continue
            hora = f"{int(hora.split(':')[0]):02d}:{hora.split(':')[1]}"

            # data-dia-real existe por si una trasnoche se agrupa bajo el día
            # anterior. Hoy coincide siempre con data-dia; si algún día deja de
            # coincidir lo queremos saber antes de que la función aparezca en el
            # día equivocado.
            real = _multiplex_fecha(span.get("data-dia-real", "") or "")
            if real and real != fecha:
                desfasadas += 1

            k = (cine, titulo, fecha, hora)
            if k in seen:
                continue                      # misma función en 2D y COMFORT PLUS
            seen.add(k)
            result.append(Screening(
                cine=cine,
                title=titulo,
                fecha=fecha,
                hora=hora,
                ticket_url=ticket,
            ))

    if sin_titulo:
        print(f"[multiplex: {sin_titulo} tarjetas sin título]", end=" ")
    if desfasadas:
        print(f"[multiplex: {desfasadas} con data-dia-real ≠ data-dia]", end=" ")
    return result


# ───── Cines Pixel (Adrogué) ──────────────────────────────────────────
#
# Un solo complejo, en Francisco Seguí 677, Adrogué. La web es una boletería
# .NET: /cartelera/cartelera lista las películas (cartelera y preventas) como
# links /Peliculas?codPelicula=N, y los horarios los trae la ficha por JS de
# dos endpoints JSON:
#   GetFechasDisponibles?codComplejo=331&codPelicula=N → ["2026-11-16T00:00:00", …]
#   GetCacheFuncionesComplejoPeliculaFecha?complejoId=331&codPelicula=N&fecha=AAAA-MM-DD
#     → [{tecnologiaNombre, funciones: [{horaComienzoOriginal, doblada, subtitulada, …}]}]
# La grilla es semanal (jueves a miércoles): las fechas no pasan del miércoles.
#
# Va como comercial (detrás de "+ Comerciales", fuera de IG): es un multicine
# de estrenos. El director de la ficha no se usa: Clayface figuraba con
# "Christopher Nolan, James Watkins", y mejor vacía que equivocada.
PIXEL_BASE = "https://www.cinespixel.com.ar"
PIXEL_COMPLEJO = "331"
PIXEL_CINE = "Cines Pixel"


def _pixel_json(path: str):
    return json.loads(fetch_bytes(PIXEL_BASE + path, timeout=20).decode("utf-8"))


def _pixel_peliculas(soup) -> dict[str, dict]:
    """codPelicula → {title, duration} desde las tarjetas de la cartelera."""
    pelis: dict[str, dict] = {}
    for card in soup.select("div.movie"):
        a = card.find("a", href=re.compile(r"codPelicula=\d+"))
        if not a:
            continue
        cod = re.search(r"codPelicula=(\d+)", a["href"]).group(1)
        nombre = card.select_one(".movie-name")
        img = card.find("img")
        titulo = (nombre.get_text(" ", strip=True) if nombre else "") or \
                 (img.get("alt", "").strip() if img else "")
        if not titulo:
            continue
        dur = None
        m = re.search(r"(\d{2,3})\s*min", card.get_text(" ", strip=True))
        if m:
            dur = int(m.group(1))
        pelis.setdefault(cod, {"title": titulo, "duration": dur})
    return pelis


def scrape_pixel(semanas: int = 2) -> list[Screening]:
    """Cartelera de Cines Pixel (Adrogué) por los endpoints JSON de la ficha."""
    hoy = date.today()
    hoy_str = hoy.isoformat()
    cutoff = (hoy + timedelta(weeks=semanas)).isoformat()

    try:
        soup = fetch_html(PIXEL_BASE + "/cartelera/cartelera")
    except Exception as e:
        marcar_fuente_caida(PIXEL_CINE, f"la cartelera no carga: {e}")
        print(f"[pixel: no carga — {e}]", end=" ")
        return []

    pelis = _pixel_peliculas(soup)
    if not pelis:
        marcar_fuente_caida(PIXEL_CINE, "0 tarjetas div.movie: cambió el markup")
        print("[pixel: 0 películas en la cartelera — cambió el markup]", end=" ")
        return []

    result: list[Screening] = []
    seen: set[tuple] = set()
    errores = 0
    for cod, p in pelis.items():
        try:
            fechas = _pixel_json(f"/Peliculas/GetFechasDisponibles"
                                 f"?codComplejo={PIXEL_COMPLEJO}&codPelicula={cod}")
        except Exception:
            errores += 1
            continue
        for f in fechas or []:
            fecha = str(f)[:10]
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha) or not (hoy_str <= fecha <= cutoff):
                continue
            try:
                grupos = _pixel_json(f"/Peliculas/GetCacheFuncionesComplejoPeliculaFecha"
                                     f"?complejoId={PIXEL_COMPLEJO}&codPelicula={cod}&fecha={fecha}")
            except Exception:
                errores += 1
                continue
            for g in grupos or []:
                for fn in g.get("funciones") or []:
                    hora = str(fn.get("horaComienzoOriginal") or "").strip()
                    if not re.fullmatch(r"\d{1,2}:\d{2}", hora):
                        continue
                    hora = f"{int(hora.split(':')[0]):02d}:{hora.split(':')[1]}"
                    k = (p["title"], fecha, hora)
                    if k in seen:
                        continue          # la misma función doblada y subtitulada
                    seen.add(k)
                    result.append(Screening(
                        cine=PIXEL_CINE,
                        title=p["title"],
                        fecha=fecha,
                        hora=hora,
                        ticket_url=f"{PIXEL_BASE}/Peliculas?codPelicula={cod}",
                        duration=p["duration"],
                    ))
    if errores:
        print(f"[pixel: {errores} pedidos fallaron]", end=" ")
    return result


def scrape_lorca() -> list[Screening]:
    """
    Fallback manual cuando IMDb falla. Lee data/lorca_manual.json con shape:
      {"period_start": "...", "period_end": "...",
       "films": [{"title": "...", "times": ["HH:MM", ...],
                  "days": ["jueves", "sábado", ...]}, ...]}
    "days" es opcional: va cuando el cartel aclara que la película se da sólo
    algunos días (dos películas que se turnan el mismo horario y sala).
    """
    if not LORCA_MANUAL_PATH.exists():
        print("[Lorca] no existe data/lorca_manual.json", flush=True)
        return []
    try:
        data = json.loads(LORCA_MANUAL_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[Lorca] lorca_manual.json ilegible: {e}", flush=True)
        return []

    try:
        start = date.fromisoformat(data["period_start"])
        end = date.fromisoformat(data["period_end"])
    except (KeyError, ValueError) as e:
        print(f"[Lorca] período inválido en lorca_manual.json: {e}", flush=True)
        return []

    today = date.today()
    # El rango se vence solo cuando cambia la programación semanal. Sin este
    # aviso el scrape devolvía 0 funciones en silencio y la sala desaparecía
    # de la web sin que nada lo señalara.
    if end < today:
        print(f"[Lorca] lorca_manual VENCIDO (period_end={end}, hoy={today}) — "
              f"actualizá la programación de la semana", flush=True)
        return []
    dias_por_film: dict = {}
    for i, film in enumerate(data.get("films", [])):
        if film.get("days"):
            dias = _lorca_dias("(" + ", ".join(film["days"]) + ")")
            if not dias:
                print(f"[Lorca] días ilegibles en lorca_manual.json para "
                      f"{film.get('title')!r}: {film['days']} — no se publica", flush=True)
            dias_por_film[i] = dias or ()
    result: list[Screening] = []
    d = max(start, today)
    while d <= end:
        for i, film in enumerate(data.get("films", [])):
            title = film.get("title", "").strip()
            if not title:
                continue
            if i in dias_por_film and d.weekday() not in dias_por_film[i]:
                continue
            for t in film.get("times", []):
                m = re.match(r"^(\d{1,2}):(\d{2})$", t.strip())
                if not m:
                    continue
                hora = f"{int(m.group(1)):02d}:{m.group(2)}"
                result.append(Screening(
                    cine="Cine Lorca", title=title,
                    fecha=d.isoformat(), hora=hora,
                    ticket_url="https://cinelorca.wixsite.com/cine-lorca",
                ))
        d += timedelta(days=1)

    return result


# ---------------------------------------------------------------------------
# Cine Gaumont  (cinegaumont.ar — API de Cinexo)
# ---------------------------------------------------------------------------
# En octubre de 2026 la web pasó a ser una app de Next.js hecha por Cinexo, y
# las páginas viejas (/Default, /pelicula.aspx, la API /films/ID/tree de
# cinegaumont.com.ar) dejaron de existir. Los horarios los pide el navegador a
# la API de Cinexo, que es pública y no pide headers:
#
#   apifront.cinexo.com.ar/mobile/consultas/peliculas/
#     PeliculasConFuncionesYHorarios?idComplejo=372001&fecha=DD/MM/AAAA
#
# Devuelve `datos` (todas las películas en cartel, con director, duración y
# género) y `funciones` (las de ESA fecha: codPelicula + hora). La fecha va
# como DD/MM/AAAA; en ISO contesta 500. La web publica una semana, de jueves
# a miércoles: después de eso la API contesta éxito con cero funciones.
#
# El país no viene en la API: está en la página de cada película
# (/es-AR/programacion/<código>), en el JSON que Next.js mete en el HTML.

GAUMONT_WEB = "https://www.cinegaumont.ar/es-AR"
GAUMONT_API = ("https://apifront.cinexo.com.ar/mobile/consultas/peliculas/"
               "PeliculasConFuncionesYHorarios?idComplejo=372001&fecha={fecha}")

# Países de más de una palabra: el Gaumont los escribe separados por espacios
# y en mayúsculas ("ESPAÑA FRANCIA"), así que hay que saber dónde cortar.
_PAISES_COMPUESTOS = [
    "estados unidos", "reino unido", "corea del sur", "corea del norte",
    "nueva zelanda", "republica checa", "república checa", "paises bajos",
    "países bajos", "hong kong", "arabia saudita", "costa rica", "puerto rico",
    "republica dominicana", "república dominicana", "el salvador", "sri lanka",
    "bosnia y herzegovina", "macedonia del norte", "emiratos arabes unidos",
    "emiratos árabes unidos",
]


def _gaumont_paises(texto: str) -> str:
    """'ESPAÑA FRANCIA' → 'ESPAÑA, FRANCIA'; 'ESTADOS UNIDOS' queda entero."""
    texto = re.sub(r"\s+", " ", (texto or "").strip())
    # Un "-" suelto es un país que la ficha dejó vacío ("ARGENTINA, -, ESPAÑA").
    texto = ", ".join(x.strip() for x in texto.split(",") if x.strip(" -"))
    if not texto or "," in texto:
        return texto
    palabras = texto.split(" ")
    partes, i = [], 0
    while i < len(palabras):
        for compuesto in sorted(_PAISES_COMPUESTOS, key=lambda c: -len(c.split())):
            n = len(compuesto.split())
            if " ".join(palabras[i:i + n]).lower() == compuesto:
                partes.append(" ".join(palabras[i:i + n]))
                i += n
                break
        else:
            partes.append(palabras[i])
            i += 1
    # Algunas fichas lo escriben en minúscula ("argentina"); las mayúsculas las
    # arregla run.py como en todos los cines.
    return ", ".join(" ".join(w if w in ("y", "del", "de") else w.capitalize() for w in x.split())
                     if x.islower() else x for x in partes)


# "CICLO CALIGARI NOVIEMBRE 2026 - JEANNE DIELMAN,23,QUAI DU COMMERCE,1080
# BRUXELLES": el Gaumont carga las películas de un ciclo con el ciclo adelante
# (a veces lo llama festival) y el mes atrás. Así salía todo como título, sin
# ciclo y sin ficha: "Ciclo Caligari Noviembre 2026 - la Conversacion" el 11/11.
# A veces con la edición adelante: "41° Festival Internacional MDQ en Gaumont -
# BORGES AND ME" (noviembre de 2026) no entraba y salía entero como título.
_GAUMONT_CICLO_RE = re.compile(
    r"^((?:\d{1,3}\s*[°ºª.]{0,2}\s*)?(?:ciclo|festival|muestra|semana|retrospectiva|foco)\b"
    r"[^-–—]{2,60}?)\s+[-–—]\s+(\S.*)$",
    re.IGNORECASE)
_GAUMONT_MES_RE = re.compile(
    r"\s+(?:de\s+)?(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|sep?tiembre|octubre|"
    r"noviembre|diciembre)(?:\s+(?:de\s+)?20\d{2})?\s*$", re.IGNORECASE)


def _gaumont_titulo_y_ciclo(nombre: str) -> tuple[str, str]:
    """(título, ciclo). Además le pone el espacio a las comas pegadas
    ("RETRATO,ELOGIO AL DUELO"), salvo entre dos números ("10,5")."""
    t = re.sub(r"\s+", " ", nombre or "").strip()
    ciclo = ""
    m = _GAUMONT_CICLO_RE.match(t)
    if m:
        ciclo = _GAUMONT_MES_RE.sub("", m.group(1)).strip()
        ciclo = _title_case_ciclo(ciclo) if ciclo.isupper() else ciclo
        t = m.group(2).strip()
    t = re.sub(r",(?=\S)(?!(?<=\d,)\d)", ", ", t)
    return t, ciclo


def _gaumont_json(url: str, intentos: int = 3) -> Optional[dict]:
    # La API a veces tarda más de 20 s en contestar un día y al siguiente
    # intento contesta enseguida.
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read())
        except Exception as e:
            if i == intentos - 1:
                print(f"[gaumont] {url}: {e}", flush=True)
            else:
                time.sleep(2)
    return None


def _gaumont_ficha(html: str) -> dict:
    """País, director y duración de la página de una película, del JSON que
    Next.js mete en el HTML (con las comillas escapadas). El relleno ("XX" en el
    elenco, campos vacíos) no cuenta."""
    i = html.find('\\"film\\":{')
    trozo = html[i:i + 3000] if i >= 0 else html
    out = {}
    for campo in ("paisOrigen", "director", "duracion"):
        m = re.search(rf'\\"{campo}\\":\\"([^"\\]*)\\"', trozo)
        if m and re.search(r"[A-Za-zÀ-ÿ0-9]", m.group(1)) and m.group(1).strip().upper() != "XX":
            out[campo] = m.group(1).strip()
    return out


MDQ_PATH = Path(__file__).parent / "data" / "festival-mar-del-plata.json"


def _gaumont_ficha_mdq(titulo: str, director: str, pais: str = "") -> Optional[dict]:
    """La ficha oficial del Festival de Mar del Plata de una película que el
    Gaumont da en su muestra del festival. El Gaumont escribe mal los nombres
    ("MARC TURTLEAUB", "LUIS FERNADEZ", "MURIEL DANSEMBOURG"), deja afuera
    codirectores y repite la duración del paquete; la web del festival, que ya
    está bajada en el repo, los trae bien. Tiene que coincidir el apellido del
    director y, si el festival tiene más de una película suya, también el
    título; con una sola, el país de la ficha del Gaumont. El apellido solo no
    alcanza: con la tolerancia a errores de tipeo, "Chantal Akerman" daba
    British Pool, de Gidi Herman."""
    if not director:
        return None
    try:
        filas = json.loads(MDQ_PATH.read_text(encoding="utf-8")).get("screenings") or []
    except Exception:
        return None
    from letterboxd import _ascii, _name_overlap
    def norm(t: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", _ascii(t or "")).strip()
    pelis: dict[str, dict] = {}
    for r in filas:
        if r.get("director") and _name_overlap(director, r["director"]):
            pelis.setdefault(norm(r.get("original_title") or r.get("title_es")), r)
    t = norm(titulo)
    if len(pelis) == 1:
        r = next(iter(pelis.values()))
        if t in {norm(r.get(k, "")) for k in ("title_es", "title_en", "original_title")}:
            return r
        p = norm(pais)
        return r if p and p in norm(r.get("country", "")) else None
    for r in pelis.values():
        if t in {norm(r.get(k, "")) for k in ("title_es", "title_en", "original_title")}:
            return r
    return None


def scrape_gaumont(semanas: int = 2) -> list[Screening]:
    today = date.today()
    # Un festival puede ser UNA película de la API (codPelicula) con una
    # película por función (id_sub_pelicula): las siete del 41° Mar del Plata en
    # el Gaumont comparten el 6426. Con la clave sólo por codPelicula, las siete
    # funciones salían con el nombre de la primera ("BORGES AND ME", del 2/12).
    pelis: dict[tuple[str, str], dict] = {}
    por_cod: dict[str, dict] = {}
    subs: dict[str, set] = {}
    funciones: list[tuple[str, str, str, str]] = []   # (codPelicula, sub, fecha ISO, hora)
    vacios = 0
    for k in range(semanas * 7):
        d = today + timedelta(days=k)
        data = _gaumont_json(GAUMONT_API.format(fecha=d.strftime("%d/%m/%Y")))
        if data is None or not data.get("success"):
            # Un día que no contesta se saltea: cortar ahí perdía el resto de
            # la semana. No cuenta como vacío.
            FUENTES_CAIDAS.setdefault("Cine Gaumont", f"la API no contestó el {d:%d/%m}")
            continue
        cuerpo = data.get("data") or {}
        if not isinstance(cuerpo, dict):
            cuerpo = {}
        for p in cuerpo.get("datos") or []:
            cod, sub = str(p.get("peliculas_codigo")), str(p.get("id_sub_pelicula") or "")
            pelis.setdefault((cod, sub), p)
            por_cod.setdefault(cod, p)
            if sub:
                subs.setdefault(cod, set()).add(sub)
        del_dia = cuerpo.get("funciones") or []
        for f in del_dia:
            m = re.match(r"(\d{1,2}):(\d{2})", f.get("hora") or "")
            if m:
                funciones.append((str(f.get("codPelicula")), str(f.get("id_sub_pelicula") or ""),
                                  d.isoformat(), f"{int(m.group(1)):02d}:{m.group(2)}"))
        # Pasada la semana publicada, la API contesta vacío: con dos días
        # seguidos sin funciones ya no hay más.
        vacios = 0 if del_dia else vacios + 1
        if vacios >= 2:
            break

    # Cada función con su película y la página de donde sale su ficha. Un
    # paquete de varias películas (o uno sin director, como el MDQ el último
    # día, cuando queda una sola) se lee de la página de cada sub, que es la
    # que enlaza la portada. El Ciclo Caligari también trae un sub (6408/6407)
    # pero es una sola película, y ahí la ficha buena es la del cod: la del sub
    # dice ESTADOS UNIDOS y 120 minutos, contra los 202 de Jeanne Dielman.
    armadas = []
    for cod, sub, fecha, hora in funciones:
        p = pelis.get((cod, sub)) or por_cod.get(cod)
        if not p:
            continue
        paquete = bool(sub) and (len(subs.get(cod, ())) > 1
                                 or not (p.get("director") or "").strip())
        armadas.append((p, sub if paquete else cod, paquete, fecha, hora))

    fichas: dict[str, dict] = {}
    for pagina in {a[1] for a in armadas}:
        try:
            html = urllib.request.urlopen(urllib.request.Request(
                f"{GAUMONT_WEB}/programacion/{pagina}", headers={"User-Agent": UA}), timeout=20
            ).read().decode("utf-8", "replace")
            fichas[pagina] = _gaumont_ficha(html)
        except Exception:
            pass

    result: list[Screening] = []
    for p, pagina, paquete, fecha, hora in armadas:
        titulo, ciclo = _gaumont_titulo_y_ciclo(p.get("peliculas_nombre") or "")
        if not titulo:
            continue
        ficha = fichas.get(pagina, {})
        dur = str(p.get("peliculas_duracion") or "").strip()
        director = (p.get("director") or "").strip()
        if paquete:
            # Cada película del paquete hereda la duración del paquete (120) y
            # casi ninguna la corrige: sólo vale si su ficha dice otra. Con 120
            # de más, el enrichment rechaza la ficha buena por duración.
            propia = ficha.get("duracion", "")
            dur = propia if propia.isdigit() and propia != dur else ""
            director = director or ficha.get("director", "")
        sc = Screening(
            cine="Cine Gaumont",
            title=titulo,
            fecha=fecha,
            hora=hora,
            ticket_url=f"{GAUMONT_WEB}/programacion/{pagina}",
            director=re.sub(r"\s+", " ", director).strip(),
            country=_gaumont_paises(ficha.get("paisOrigen", "")),
            duration=int(dur) if dur.isdigit() and int(dur) > 0 else None,
            ciclo=ciclo,
        )
        if paquete and re.search(r"\bmdq\b|mar del plata", ciclo, re.IGNORECASE):
            mdq = _gaumont_ficha_mdq(titulo, sc.director, ficha.get("paisOrigen", ""))
            if mdq:
                sc.director = mdq["director"]
                sc.country = mdq.get("country") or sc.country
                sc.year = mdq.get("year") or sc.year
                sc.duration = mdq.get("duration") or sc.duration
                sc.original_title = mdq.get("original_title") or ""
        result.append(sc)
    return result


# ---------------------------------------------------------------------------
# CCK  (palaciolibertad.gob.ar — events con JSON-LD que detalla la programación)
# ---------------------------------------------------------------------------

CCK_MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}


# La descripción de cada ciclo del CCK trae la ficha de las películas, en dos
# formatos distintos, y hasta ahora no se usaba ninguno: la cartelera publicaba
# las funciones del CCK sin director.
#
#   1. Bloque "Programación", el más completo:
#        Hijo mayor "Cecilia Kang. Argentina, Francia, 2025. 118'. Drama."
#   2. Enumeración del ciclo, con el año y a veces la co-dirección:
#        Se proyectan diez títulos: El hombre robado (2007), …,
#        Sycorax (Matías Piñeiro y Lois Patiño, 2021), …
#   3. Y para las retrospectivas de un solo autor, el copete lo nombra:
#        "un recorrido por la obra de Matías Piñeiro"
#      Eso cubre los programas dobles ("Rosalinda + Sycorax"), que no matchean
#      contra ninguna de las dos listas.
_CCK_NOMBRE = r"[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ'’.\-]*(?:\s+[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ'’.\-]*){0,3}"
_CCK_AUTOR_RE = re.compile(
    rf"(?:(?:la\s+)?obra\s+de|[Rr]etrospectiva\s+(?:de\s+)?|[Hh]omenaje\s+a)\s+({_CCK_NOMBRE})")
# Va anclado al título y NO exige comillas: el sitio las escribe, pero se
# pierden al desescapar el JSON-LD, así que el texto que ve el scraper es
# «Hijo mayor Cecilia Kang. Argentina, Francia, 2025. 118'.» pelado.
_CCK_FICHA_RE = re.compile(
    r"\s*[\"“]?\s*([^\".]{3,60})\.\s*(?:([^\".]{0,70}?),\s*)?"
    r"((?:19|20)\d{2})\.\s*(\d{2,3})\s*[’\'′]")
# El CCK presenta la enumeración de títulos de dos maneras («Se proyectan diez
# títulos: …» y «La programación incluye nueve títulos: …»). Con sólo la
# primera, el festival Cortar y Contar quedaba sin enumeración y sus nueve
# películas dependían enteramente del bloque "Programación".
_CCK_LISTA_RE = re.compile(
    r"(?:[Ss]e\s+proyectan|[Ll]a\s+programaci[óo]n\s+incluye)[^:]{0,40}:\s*(.+?)\.\s")

# Un slot puede tener varias películas unidas con « + », y el CCK cuelga ahí
# mismo las actividades que NO son películas:
#     19 h: Desde el principio hasta el final + El sonido de antes
#           + charlas con Valeria Racioppi Gómez y Laura Búa
# Todo eso entraba como UN título. Además de leerse mal, rompía la ficha
# entera: ningún título compuesto matchea contra el bloque "Programación" ni
# contra Letterboxd, así que la función salía sin director, sin año y sin
# link — que es exactamente lo que se veía en la grilla del 6/9.
_CCK_NO_PELICULA_RE = re.compile(
    r"^(?:charlas?|conversatorio|mesa\s+redonda|mesa\b|debate|entrevista|"
    r"coloquio|presentaci[óo]n|q\s*&\s*a|encuentro)\b", re.IGNORECASE)


# Un horario de la agenda y todo lo que cuelga de él hasta el próximo horario.
# El \d* después de la "h" cubre los typos del CCK ("18:30 h1:" en la
# retrospectiva de Piñeiro). Sin eso el horario no se reconoce como slot nuevo
# y la película se pega al título de la función anterior.
_CCK_SLOT_RE = re.compile(
    r"(\d{1,2})(?::(\d{2}))?\s*h(?:s|oras)?\d*\s*[:.\-–]\s*"
    r"(.+?)"
    r"(?=\s+\d{1,2}(?::\d{2})?\s*h(?:s|oras)?\d*\s*[:.\-–]|\Z)",
    re.IGNORECASE | re.DOTALL,
)


def _cck_split_titulos(chunk: str) -> list[str]:
    """Un slot de la agenda → los títulos de película que contiene.

    Se corta por « + » con espacios a los lados, que es como el CCK une un
    programa doble; un '+' pegado a las letras se deja quieto por si alguna vez
    forma parte de un título. Los tramos que son actividades (charlas,
    presentaciones) se descartan: no son funciones y ensucian la fila.
    """
    partes = re.split(r"\s+\+\s+", chunk) if re.search(r"\s\+\s", chunk) else [chunk]
    out = []
    for p in partes:
        p = p.strip(" -–:.,;")
        if not p or len(p) < 2 or _CCK_NO_PELICULA_RE.match(p):
            continue
        out.append(_cck_sacar_sala(p))
    return out


def _cck_norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower().translate(_MALBA_ACCENTS)).strip()


def _cck_fichas(texto: str) -> dict:
    """{título normalizado: {director, country, year, duration}} desde el
    bloque "Programación" y desde la enumeración del ciclo."""
    out: dict = {}

    ml = _CCK_LISTA_RE.search(texto)
    if ml:
        # Cortamos por comas que NO estén dentro de un paréntesis, para no
        # partir "Sycorax (Matías Piñeiro y Lois Patiño, 2021)" al medio.
        for item in re.split(r",\s*(?![^()]*\))", ml.group(1)):
            mm = re.match(r"\s*(.+?)\s*\(([^)]*)\)\s*$", item)
            if not mm:
                continue
            datos: dict = {}
            my = re.search(r"(?:19|20)\d{2}", mm.group(2))
            if my:
                datos["year"] = int(my.group(0))
            resto = re.sub(r",?\s*(?:19|20)\d{2}\s*$", "", mm.group(2)).strip()
            if resto:
                datos["director"] = resto
            if datos:
                out[_cck_norm(mm.group(1))] = datos
    return out


def _cck_titulos_declarados(texto: str) -> list[str]:
    """Las películas que el evento declara, en el orden en que aparecen.

    Es la lista contra la que se lee la agenda. Un evento del CCK nombra sus
    películas dos veces —la enumeración del copete y las cabeceras del bloque
    "Programación"— y esa redundancia es lo que permite no adivinar: en vez de
    inventar por dónde cortar «A + B + charlas con Fulano», se buscan adentro
    los títulos que ya sabemos que existen.
    """
    titulos: list[str] = []

    ml = _CCK_LISTA_RE.search(texto)
    if ml:
        for item in re.split(r",\s*(?![^()]*\))", ml.group(1)):
            mm = re.match(r"\s*(.+?)\s*\(([^)]*)\)\s*$", item)
            if mm and mm.group(1).strip():
                titulos.append(mm.group(1).strip())

    # Cabeceras del bloque "Programación". Suelto, _CCK_FICHA_RE se come
    # «Título Director» en un solo grupo («Tres tiempos Marlene Grinberg»), y
    # dónde termina uno y empieza el otro no se puede decidir por la forma: los
    # dos son palabras capitalizadas.
    #
    # Lo que sí los distingue es que el título está escrito DOS veces en la
    # página —arriba en la agenda y acá— y el director una sola. Así que se
    # prueban los prefijos de más largo a más corto y gana el primero que
    # aparezca repetido: eso es el título, y lo que sobra es el director.
    desde = texto.find("Programación")
    if desde >= 0:
        for m in _CCK_FICHA_RE.finditer(texto, desde):
            crudo = re.sub(r"^\s*(?:Programaci[óo]n)\s*", "", m.group(1)).strip()
            palabras = crudo.split()
            for corte in range(len(palabras) - 1, 0, -1):
                cand = " ".join(palabras[:corte]).strip(" -–:.,;")
                if not (2 < len(cand) <= 70):
                    continue
                if len(_cck_titulo_re(cand).findall(texto)) >= 2:
                    titulos.append(cand)
                    break

    # Únicos, conservando el orden y la primera grafía vista.
    vistos, out = set(), []
    for t in titulos:
        k = _cck_norm(t)
        if k and k not in vistos:
            vistos.add(k)
            out.append(t)
    return out


def _cck_titulos_en_slot(chunk: str, declarados: list[str]) -> list[str]:
    """Los títulos declarados que aparecen dentro de un slot de la agenda.

    Esto es lo que hace robusto el parseo de los programas dobles: no depende
    de con qué los una el CCK. « + », « y », « / », una coma o nada — mientras
    los títulos estén declarados, se encuentran igual, y todo lo que sobra
    («charlas con Fulano», el nombre de la sala) simplemente no matchea y se
    cae solo. Cortar por el separador, en cambio, hay que salir a arreglarlo
    cada vez que cambian de signo.
    """
    hits: list[tuple[int, int, str]] = []
    for t in declarados:
        for m in _cck_titulo_re(t).finditer(chunk):
            hits.append((m.start(), m.end(), t))
    hits.sort(key=lambda h: (h[0], -(h[1] - h[0])))

    # Sin solaparse, y con el más largo ganando: si un título es prefijo de
    # otro ("Romería" y "Romería en Vigo"), gana el largo.
    out: list[str] = []
    fin_previo = -1
    for ini, fin, t in hits:
        if ini < fin_previo:
            continue
        out.append(t)
        fin_previo = fin
    return out


def _cck_titulo_re(titulo: str) -> "re.Pattern":
    """El mismo título con los espacios sueltos.

    La agenda y el bloque "Programación" no escriben igual el mismo título:
    arriba «16:30 h: Borges/Santiago: Variaciones sobre un guion» y abajo
    «Borges / Santiago: Variaciones sobre un guion Alejo Moguillansky. 2008.
    76'.». Buscando el string literal no matcheaba ninguna de las dos y la
    función salía a la cartelera sin director, sin año y sin duración.
    """
    tokens = re.findall(r"\w+|[^\w\s]", titulo)
    return re.compile(r"\s*".join(re.escape(t) for t in tokens), re.IGNORECASE)


def _cck_ficha_programacion(texto: str, titulo: str) -> dict:
    """Ficha del bloque "Programación" para un título puntual.

    Se busca desde el marcador "Programación" en adelante porque el título
    también aparece más arriba, en la agenda ("19 h: Hijo mayor"), donde no
    tiene ficha detrás.
    """
    if not re.search(r"\w", titulo):     # un título sin letras matchearía cualquier cosa
        return {}
    desde = texto.find("Programación")
    for tm in _cck_titulo_re(titulo).finditer(texto, desde if desde >= 0 else 0):
        m = _CCK_FICHA_RE.match(texto, tm.end())
        if m:
            return {"director": m.group(1).strip(),
                    # El país es opcional: unas fichas van "Director. País,
                    # Año. NN'." y otras directo "Director. Año. NN'."
                    "country": (m.group(2) or "").strip(),
                    "year": int(m.group(3)),
                    "duration": int(m.group(4))}
    return {}


_CCK_SALA_RE = re.compile(
    r"^(?:Auditorio|Sala|Microcine|Cine)\s+[^:]{1,30}:\s*", re.IGNORECASE)

# La sala también aparece DESPUÉS del título y sin dos puntos que la delimiten
# («17:30 h: Deuses de pedra Sala Manuel Antin»), y ahí queda pegada al título.
# Es el mismo daño que un programa doble sin partir: el título deja de matchear
# contra el bloque "Programación" y contra Letterboxd, y la función sale sin
# director, sin año y sin link.
#
# Va conservador a propósito: el nombre de sala tiene que ser 1-4 palabras
# capitalizadas al final del título, y sólo se saca si queda algo antes. Un
# título que termine de verdad en «… Sala algo» es mucho menos probable que
# esta pifia, pero el requisito de capitalización evita comerse un «… en la
# sala de espera».
_CCK_SALA_FINAL_RE = re.compile(
    r"\s+(?:Sala|Auditorio|Microcine)"
    r"(?:\s+[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ.'’-]*|\s+\d{1,4}){1,4}\s*$")


def _cck_sacar_sala(titulo: str) -> str:
    limpio = _CCK_SALA_FINAL_RE.sub("", titulo).strip(" -–:.,;")
    return limpio if len(limpio) >= 2 else titulo


def _json_ld_loads(raw: Optional[str]):
    """json.loads tolerante para los bloques JSON-LD de los sitios.

    El CCK escribe las duraciones como «118\\'» dentro de la description: `\\'`
    es un escape válido en JavaScript pero NO en JSON, así que json.loads
    explota y el evento entero se descartaba en silencio. Desde julio de 2026
    los dos ciclos de palaciolibertad.gob.ar caían por esto y el cine quedaba
    en cero. Reintentamos sacando ese escape (el lookbehind evita romper un
    backslash escapado de verdad).
    """
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        pass
    try:
        return json.loads(re.sub(r"(?<!\\)\\'", "'", raw))
    except Exception:
        return None


# La agenda de cada ciclo del CCK se escribe una vez por mes y no se toca más,
# pero cada corrida bajaba las cuatro fichas de nuevo: 5 requests por corrida
# (el listado + un evento por ciclo), 10 por día, a 10 créditos cada uno. Eso
# fue lo que fundió el plan del proxy el 21/8/2026.
#
# Con esta caché la corrida de la mañana refresca (TTL < 24 h) y todo lo que
# venga después en el mismo día —el pase de la tarde, un dispatch a mano para
# probar algo— sale gratis. El día que se debuggeó el fix del geo fueron seis
# corridas: 210 créditos, el 21% del mes.
#
# Se guardan las funciones ya parseadas y no el HTML: son 200 bytes por función
# contra 150 KB por página, y el archivo lo commitea el workflow en cada
# corrida. El listado NUNCA se cachea: es el que dice qué ciclos hay, y es la
# única forma de enterarse de uno nuevo.
CCK_CACHE_PATH = Path(__file__).parent / "data" / "cck_eventos.json"
CCK_CACHE_HORAS = 20

# Y justamente porque se guarda lo PARSEADO, arreglar el parser no alcanza para
# arreglar la cartelera: las funciones mal parseadas siguen sirviéndose de la
# caché hasta que expiren solas. Peor todavía para el que trabaja en el
# scraper: con la caché caliente el fix parece no hacer nada, y lo que se está
# leyendo es la salida del código viejo.
#
# Subir esta versión invalida todas las entradas de una. Hay que tocarla cada
# vez que cambie CÓMO se parsea un evento (títulos, fechas, ficha), no cuando
# cambia cómo se baja.
#   2 — 2/9/2026: los programas dobles pasan a ser una función por
#       película, matcheando contra los títulos que el evento declara.
CCK_PARSER_VERSION = 2


def _cck_cache_load() -> dict:
    try:
        return json.loads(CCK_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _cck_cache_get(cache: dict, url: str, semanas: int,
                   hoy: date, fin: date) -> Optional[list[Screening]]:
    """Funciones cacheadas de este evento, o None si hay que bajarlo."""
    e = cache.get(url)
    if not isinstance(e, dict):
        return None
    if e.get("v") != CCK_PARSER_VERSION:
        return None                      # parseada con otro código: no sirve
    try:
        edad = datetime.now() - datetime.fromisoformat(e["ts"])
    except Exception:
        return None
    if edad > timedelta(hours=CCK_CACHE_HORAS) or edad < timedelta(0):
        return None
    # La ventana se calculó con las `semanas` de aquella corrida: si ahora se
    # pide más lejos, la caché se queda corta y no sirve.
    if e.get("semanas", 0) < semanas:
        return None
    # Y se refiltra por fecha, porque la ventana se corrió desde entonces.
    return [Screening(**f) for f in e.get("funciones", [])
            if hoy.isoformat() <= f.get("fecha", "") <= fin.isoformat()]


def _cck_cache_put(cache: dict, url: str, semanas: int,
                   funciones: list[Screening]) -> None:
    cache[url] = {"ts": datetime.now().isoformat(timespec="seconds"),
                  "v": CCK_PARSER_VERSION,
                  "semanas": semanas,
                  "funciones": [asdict(s) for s in funciones]}


def _cck_cache_save(cache: dict, urls_vigentes: list[str]) -> None:
    """Guarda, tirando los ciclos que ya no están en la agenda."""
    vivos = {u: e for u, e in cache.items() if u in set(urls_vigentes)}
    try:
        CCK_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CCK_CACHE_PATH.write_text(json.dumps(vivos, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
    except Exception as e:
        print(f"  · [CCK] no se pudo guardar la caché de eventos: {e}")


def scrape_cck(semanas: int = 2) -> list[Screening]:
    """
    1. Lista events desde palaciolibertad.gob.ar/cine/
    2. Cada event tiene JSON-LD con "description" en HTML que detalla
       fecha + hora + título de cada función dentro del ciclo.
    
    Manejo especial para eventos con múltiples películas por horario:
    Ejemplo: "19 h: El castillo  Nancy"
    Se parsea como DOS películas separadas.

    El 14/8/2026 palaciolibertad.gob.ar empezó a devolverle a la IP del runner
    el challenge de Cloudflare (200 + "Just a moment…", el sitio entero: /cine/,
    los events, el sitemap y el wp-json). Como el HTML del challenge no tiene
    links /events/, el scraper no fallaba: devolvía [] y el cine desaparecía de
    la cartelera sin un solo error en el log. Por eso ahora las dos bajadas van
    por fetch_html_cf, que cae al proxy residencial —el mismo que ya usa el
    Borges— cuando aparece el challenge.
    """
    BASE = "https://palaciolibertad.gob.ar"
    soup = fetch_html_cf(f"{BASE}/cine/", "CCK: la agenda de cine")
    if soup is None:
        marcar_fuente_caida("CCK", "no se pudo leer palaciolibertad.gob.ar/cine/")
        return []

    event_urls: list[str] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=re.compile(r"/events/")):
        u = a["href"]
        if not u.startswith("http"):
            u = BASE + u
        if u not in seen:
            seen.add(u)
            event_urls.append(u)

    result: list[Screening] = []
    today = date.today()
    end = today + timedelta(weeks=semanas)

    import json as _json
    import html as _html

    cache = _cck_cache_load()

    for event_url in event_urls:
        cacheado = _cck_cache_get(cache, event_url, semanas, today, end)
        if cacheado is not None:
            result.extend(cacheado)
            continue
        desde = len(result)
        ev_soup = fetch_html_cf(event_url, f"CCK: {event_url}")
        if ev_soup is None:
            continue
        h1 = ev_soup.find("h1")
        cycle_name = h1.get_text(strip=True) if h1 else ""

        # JSON-LD trae startDate/endDate y description con HTML.
        description_html = ""
        start_iso = end_iso = ""
        for sc in ev_soup.find_all("script", type="application/ld+json"):
            d = _json_ld_loads(sc.string)
            if not isinstance(d, dict) or d.get("@type") != "Event":
                continue
            description_html = _html.unescape(d.get("description") or "")
            start_iso = (d.get("startDate") or "")[:10]
            end_iso = (d.get("endDate") or "")[:10]
            break
        if not description_html:
            continue

        try:
            ev_start = date.fromisoformat(start_iso) if start_iso else None
            ev_end = date.fromisoformat(end_iso) if end_iso else ev_start
        except ValueError:
            ev_start = ev_end = None

        # Si el evento entero queda fuera de la ventana, skip
        if ev_end and ev_end < today:
            continue
        if ev_start and ev_start > end:
            continue

        # Mes/año por defecto para fechas que no los explicitan en el texto
        default_month = ev_start.month if ev_start else today.month
        default_year = ev_start.year if ev_start else today.year

        desc_soup = BeautifulSoup(description_html, "html.parser")
        # Patrones soportados dentro de la descripción:
        #   "Sábado 2 de mayo  19 h: TITLE"            (día + mes explícito)
        #   "Viernes 22  17 h: TITLE  19:30 h: TITLE"  (día sin "de mes")
        #   "15 h: TITLE"                              (solo hora — usa ev_start)
        # date_re intenta capturar día con o sin "de mes"
        date_re = re.compile(
            r"(?:Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[áa]bado|Domingo)\s+"
            r"(\d{1,2})(?:\s+de\s+(\w+)(?:\s+(?:de\s+)?(\d{4}))?)?",
            re.IGNORECASE,
        )
        slot_re = _CCK_SLOT_RE

        # Procesamos la descripción entera y agrupamos por header de fecha.
        # Si nunca aparece un header de fecha, los slots se asignan a ev_start.
        full_text = desc_soup.get_text(" ", strip=True)
        full_text = re.sub(r"\s+", " ", full_text)

        # Fichas de este ciclo: la enumeración de títulos y, para las
        # retrospectivas de un solo autor, el director del ciclo entero.
        fichas_ciclo = _cck_fichas(full_text)
        declarados = _cck_titulos_declarados(full_text)
        ma = _CCK_AUTOR_RE.search(full_text)
        autor_ciclo = ma.group(1).strip() if ma else ""

        # Encontrar headers de fecha + sus rangos en el texto
        date_anchors: list[tuple[int, int, date]] = []  # (start, end, fecha resuelta)
        for dm in date_re.finditer(full_text):
            day_num = int(dm.group(1))
            month_name = (dm.group(2) or "").lower()
            year = int(dm.group(3)) if dm.group(3) else default_year
            month = CCK_MONTHS.get(month_name, default_month)
            try:
                d_resolved = date(year, month, day_num)
            except ValueError:
                continue
            # Si la fecha quedó en el pasado lejano y el evento es a futuro, +1 año
            if d_resolved < today - timedelta(days=30) and not month_name:
                try:
                    d_resolved = date(year + 1, month, day_num)
                except ValueError:
                    continue
            date_anchors.append((dm.start(), dm.end(), d_resolved))

        # Construir secciones (start_idx, end_idx, fecha). Sin anchors, una
        # sola sección que cubre todo el texto y asocia a ev_start.
        sections: list[tuple[int, int, date]] = []
        if date_anchors:
            for i, (a_start, a_end, a_date) in enumerate(date_anchors):
                next_start = date_anchors[i + 1][0] if i + 1 < len(date_anchors) else len(full_text)
                sections.append((a_end, next_start, a_date))
        elif ev_start:
            sections.append((0, len(full_text), ev_start))

        for sec_start, sec_end, sec_date in sections:
            if sec_date < today or sec_date > end:
                continue
            chunk = full_text[sec_start:sec_end]
            for sm in slot_re.finditer(chunk):
                hour = int(sm.group(1))
                minute = int(sm.group(2)) if sm.group(2) else 0
                raw_title_chunk = sm.group(3).strip(" -–:.,;\n")
                # Cortar en frases típicas de pie de página del CCK
                raw_title_chunk = re.split(
                    r"\s+(?:Las\s+proyecciones|Programaci[óo]n\b|Funciones\b)",
                    raw_title_chunk, maxsplit=1, flags=re.IGNORECASE,
                )[0]
                # A veces el CCK repite la sala después de la hora ("16:30 h -
                # Auditorio 511: La princesa de Francia"): el guion cuenta como
                # separador de slot y la sala termina pegada al título.
                raw_title_chunk = _CCK_SALA_RE.sub("", raw_title_chunk, count=1)
                # El doble espacio ya no separa nada: full_text viene colapsado
                # con re.sub(r"\s+", " "), así que un programa doble entraba
                # entero como un solo título.
                # Primero contra lo que el evento declara —no depende de con
                # qué una el CCK sus programas dobles— y sólo si el evento no
                # declaró nada se cae al corte por separador.
                titulos_slot = _cck_titulos_en_slot(raw_title_chunk, declarados)
                if not titulos_slot:
                    titulos_slot = _cck_split_titulos(raw_title_chunk)
                    if declarados:
                        # El evento sí declaró películas y este horario no
                        # matcheó ninguna: o cambió el formato de la agenda, o
                        # la función no es una película. Antes esto salía a la
                        # cartelera como una fila muda, sin director ni año, y
                        # no había forma de enterarse.
                        print(f"  · ⚠️ [CCK] «{raw_title_chunk[:70]}» no matchea "
                              f"ninguna de las {len(declarados)} películas que "
                              f"declara {cycle_name!r} — revisar el parseo",
                              flush=True)
                for raw_title in titulos_slot:
                    hora = f"{hour:02d}:{minute:02d}"
                    # Ficha: primero la del bloque "Programación" (trae país y
                    # duración), después la enumeración, y de última el autor
                    # del ciclo — que es lo que cubre los programas dobles.
                    ficha = _cck_ficha_programacion(full_text, raw_title)
                    if not ficha:
                        ficha = dict(fichas_ciclo.get(_cck_norm(raw_title), {}))
                    if not ficha.get("director") and autor_ciclo:
                        ficha["director"] = autor_ciclo
                    result.append(Screening(
                        cine="CCK",
                        title=raw_title,
                        fecha=sec_date.isoformat(),
                        hora=hora,
                        ticket_url=event_url,
                        ciclo=cycle_name,
                        director=ficha.get("director", ""),
                        country=ficha.get("country", ""),
                        year=ficha.get("year"),
                        duration=ficha.get("duration"),
                    ))

        _cck_cache_put(cache, event_url, semanas, result[desde:])

    _cck_cache_save(cache, event_urls)

    # Deduplicar (cycle pages a veces repiten fechas)
    seen_keys: set[tuple] = set()
    deduped: list[Screening] = []
    for s in result:
        key = (s.title.lower(), s.fecha, s.hora)
        if key not in seen_keys:
            seen_keys.add(key)
            deduped.append(s)
    return deduped


# ---------------------------------------------------------------------------
# Cine Cosmos UBA  (cosmos.uba.ar — la home ya trae la cartelera completa)
# ---------------------------------------------------------------------------
# Cada película de la home es una card autocontenida, y ahí está todo:
#
#   <div class="card">
#     <a href="/pelicula?idPelicula=408"><img alt="Letras robadas"></a>
#     <div class="card-body">
#       <h4 class="card-title">Letras robadas</h4>
#       <p class="direccion">Dirección: John Carney</p>
#       <p class="lightText">Irlanda / 98m</p>
#     </div>
#     <div class="card-footer"><p>Vi Sá Do Lu Ma Mi | 15:00</p></div>
#   </div>
#
# El footer es el que manda: o trae los días con sus horarios, o dice
# "Próximamente" — y ahí la película todavía NO tiene funciones, así que no va
# a la cartelera. Ese es el caso de todo el ciclo de cine francés de agosto de
# 2026, que se publicó con la ficha completa semanas antes de tener horarios.
#
# Antes esto salía de una página de detalle por película
# (`/?c=main&a=Detalle&idPelicula=NNN`). Esa ruta ya no existe: el sitio
# contesta la home entera para CUALQUIER id. Como el scraper aplanaba ese HTML
# y buscaba bloques "días | horarios" en todo el texto, cada película se
# quedaba con los horarios de todas — 843 funciones fantasma en la cartelera
# del 15/8/2026, las "Próximamente" incluidas, con el país lleno de restos del
# aplanado ("ximamente Trailer Letras robadas Irlanda") y el director de la
# primera peli repetido en el resto. Leyendo la card no hace falta ninguna
# heurística para saber de quién es cada horario: está en su propio nodo.
#
# Lo único que se pierde es el año (la ficha de la card no lo trae): lo
# completa el enriquecimiento por Letterboxd/TMDB, que además lo traía bien
# cuando el detalle lo daba mal. El detalle nuevo (/pelicula?idPelicula=NNN)
# sólo se usa como ticket_url.
# ---------------------------------------------------------------------------

COSMOS_DAY_ABBREV = {
    "lu": 0, "lun": 0,
    "ma": 1, "mar": 1,
    "mi": 2, "mie": 2, "mié": 2, "mier": 2,
    "ju": 3, "jue": 3,
    "vi": 4, "vie": 4,
    "sa": 5, "sab": 5, "sá": 5, "sáb": 5,
    "do": 6, "dom": 6,
}

# "Vi Sá Do Lu Ma Mi | 15:00" y también "Sá Do Lu Ma Mi | 18:50 - 20:50": los
# días valen para todos los horarios del bloque. El grupo de horarios captura
# sólo dígitos/":"/separadores, así que corta solo si aparece otro bloque.
_COSMOS_SLOT_RE = re.compile(
    r"((?:(?:Lu|Ma|Mi|Mié|Mier|Ju|Vi|S[áa]|Do)\b\s*-?\s*)+)\|\s*([\d:\s\-–—,]+)",
    re.IGNORECASE,
)


def _cosmos_slots(footer_text: str) -> list[tuple[set[int], str]]:
    """(días de la semana, hora) del footer de una card.

    Devuelve [] cuando el footer dice "Próximamente" — que es justamente cómo
    se distingue una película anunciada de una programada.
    """
    slots: list[tuple[set[int], str]] = []
    for m in _COSMOS_SLOT_RE.finditer(footer_text or ""):
        weekdays = {COSMOS_DAY_ABBREV[t]
                    for t in re.findall(r"[a-záéí]+", m.group(1).lower())
                    if t in COSMOS_DAY_ABBREV}
        if not weekdays:
            continue
        for hh, mm in re.findall(r"(\d{1,2}):(\d{2})", m.group(2)):
            slots.append((weekdays, f"{int(hh):02d}:{mm}"))
    return slots


# Cuando el Cosmos arma un ciclo, la card de la home queda ROTA: el CMS la
# publica con el título en ".", la ficha vacía y el footer en "Ju Vi Sá Do Lu Ma
# Mi | 00:00" — los siete días a las cero horas. No es una película: es el
# afiche del ciclo, y la programación de verdad está en su página de detalle,
# escrita en prosa adentro de la descripción:
#
#     PROGRAMACIÓN POR DÍA
#     Jueves 20
#     15:00
#     Azur y Asmar
#     16:55
#     El odio
#     …
#
# Descartar esa card —que es lo que se hacía— deja al cine en cero toda la
# semana del ciclo, con el log avisando "1 cards en la home pero 0 funciones".
# Pasó del 21 al 26 de agosto de 2026 con la Semana del Cine Francés. Ahora, si
# una card no da funciones pero linkea a un detalle, se mira el detalle: si
# tiene el bloque de programación, sale de ahí.
_COSMOS_DIA_RE = re.compile(
    r"^(?:lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo)\s+(\d{1,2})$",
    re.IGNORECASE)
_COSMOS_HORA_RE = re.compile(r"^(\d{1,2}):(\d{2})$")
# "Llega la Semana del Cine Francés en el Cine Cosmos UBA" → "Semana del Cine
# Francés". El nombre del ciclo no está en ningún título de la página (el CMS
# los deja en "."), así que sale del copete.
_COSMOS_CICLO_RE = re.compile(
    r"\b((?:Semana|Ciclo|Festival|Muestra|Retrospectiva|Foco)\b[^.,;:]{0,50}?)"
    r"(?=\s+en\s+(?:el|la|los|las)\b|[.,;:]|$)")


def _cosmos_ciclo_nombre(texto: str) -> str:
    m = _COSMOS_CICLO_RE.search(texto or "")
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def _cosmos_programacion(det, today: date, end: date) -> list[tuple[date, str, str]]:
    """(fecha, hora, título) del bloque "PROGRAMACIÓN POR DÍA" de un ciclo.

    Devuelve [] si la página no es un ciclo — que es como se distingue del
    detalle de una película común.

    OJO con lo que NO devuelve: la página del ciclo no trae ficha, así que estas
    funciones salen sin director ni año y el enrichment de Letterboxd busca a
    ciegas. Con títulos comunes se cuelga del homónimo más nuevo: en la Semana
    del Cine Francés de agosto de 2026, "La Jetée" matcheó un corto chileno de
    2024 y "Los amos del tiempo" una mexicana de 2025. Cuando pase, se corrige
    en data/metadata_overrides.json — que es exactamente para esto.
    """
    desc = det.select_one(".peliculaDescp") or det
    texto = desc.get_text("\n")
    lineas = [re.sub(r"\s+", " ", l).strip() for l in texto.split("\n")]

    # El mes lo da el copete ("Del 20 al 26 de agosto"); los encabezados de día
    # sólo traen el número.
    mm = re.search(r"\bde\s+(" + "|".join(MESES_ES) + r")\b", texto, re.IGNORECASE)
    mes = MESES_ES[mm.group(1).lower()] if mm else today.month

    out: list[tuple[date, str, str]] = []
    fecha = None
    hora = ""
    empezo = False
    for linea in lineas:
        if not linea:
            continue
        if not empezo:
            empezo = bool(re.search(r"programaci[óo]n\s+por\s+d[íi]a", linea, re.IGNORECASE))
            continue
        md = _COSMOS_DIA_RE.match(linea)
        if md:
            fecha, hora = None, ""
            for anio in (today.year, today.year + 1):
                try:
                    d = date(anio, mes, int(md.group(1)))
                except ValueError:
                    break
                if d >= today - timedelta(days=45):
                    fecha = d
                    break
            continue
        mh = _COSMOS_HORA_RE.match(linea)
        if mh:
            hora = f"{int(mh.group(1)):02d}:{mh.group(2)}"
            continue
        # Cualquier otro renglón con letras es un título. Los programas dobles
        # vienen como dos renglones bajo el mismo horario, a veces separados
        # por un "-" suelto: van como dos funciones, que es como se publica el
        # resto de la cartelera.
        if fecha and hora and re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2}", linea):
            if today <= fecha <= end:
                out.append((fecha, hora, linea.strip(" -–·")))
    return out


def scrape_cosmos(semanas: int = 2) -> list[Screening]:
    """Scrapea la cartelera de cosmos.uba.ar desde las cards de la home.

    Si la web no da ninguna función, la semana sale del post de cartelera de
    Instagram (scrape_cosmos_instagram)."""
    # El sitio se mudó: www.cinecosmos.uba.ar redirige 301 a cosmos.uba.ar.
    # Se apunta al dominio nuevo para que los ticket_url no salgan redirigidos.
    BASE = "https://cosmos.uba.ar"
    try:
        home = fetch_html(f"{BASE}/")
    except Exception as e:
        return _cosmos_por_instagram(semanas, f"cosmos.uba.ar no contesta ({e})")

    today = date.today()
    # La cartelera de Cosmos va Jueves → Miércoles y se actualiza cada Jueves.
    # No tiene sentido expandir más allá del próximo Miércoles porque después
    # el sitio publica una programación nueva. weekday(): Mon=0 ... Wed=2 ... Sun=6
    days_to_wed = (2 - today.weekday()) % 7
    end = today + timedelta(days=days_to_wed)

    cards = home.select("div.card")
    result: list[Screening] = []
    proximamente = 0
    a_revisar: list[str] = []      # cards sin funciones que linkean a un detalle

    def _detalle(card) -> str:
        link = card.find("a", href=re.compile(r"idPelicula=\d+"))
        m = re.search(r"idPelicula=(\d+)", link["href"]) if link else None
        return f"{BASE}/pelicula?idPelicula={m.group(1)}" if m else ""

    for card in cards:
        titulo_el = card.select_one(".card-title")
        title = re.sub(r"\s+", " ", titulo_el.get_text(" ", strip=True)) if titulo_el else ""
        # El afiche del ciclo también entra como card, con el título en "." y la
        # ficha vacía. Sin dos letras seguidas no es un título de película —
        # pero puede ser un ciclo, así que su detalle se revisa después.
        if not re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2}", title):
            u = _detalle(card)
            if u:
                a_revisar.append(u)
            continue

        footer = card.select_one(".card-footer")
        slots = _cosmos_slots(footer.get_text(" ", strip=True) if footer else "")
        if not slots:
            proximamente += 1
            u = _detalle(card)
            if u:
                a_revisar.append(u)
            continue

        ticket_url = _detalle(card) or f"{BASE}/"

        director = ""
        dir_el = card.select_one("p.direccion")
        if dir_el:
            director = re.sub(r"^\s*Direcci[óo]n\s*:\s*", "",
                              re.sub(r"\s+", " ", dir_el.get_text(" ", strip=True))).strip(" .,-")

        # "Irlanda / 98m" — el país es lo que va antes de la duración.
        country, duration = "", None
        ficha_el = card.select_one("p.lightText")
        if ficha_el:
            ficha = re.sub(r"\s+", " ", ficha_el.get_text(" ", strip=True))
            md = re.search(r"(\d{2,3})\s*m\b", ficha)
            if md:
                duration = int(md.group(1))
            # El punto NO se saca: "EE.UU." lo lleva adentro y al final.
            country = re.sub(r"\s*/?\s*\d{2,3}\s*m\b.*$", "", ficha).strip(" /,-")

        d = today
        while d <= end:
            for weekdays, hora in slots:
                if d.weekday() in weekdays:
                    result.append(Screening(
                        cine="Cine Cosmos",
                        title=title,
                        fecha=d.isoformat(),
                        hora=hora,
                        ticket_url=ticket_url,
                        director=director,
                        country=country,
                        duration=duration,
                    ))
            d += timedelta(days=1)

    # Las cards que no dieron ninguna función pueden ser el afiche de un ciclo:
    # ahí la programación está en el detalle. Se miran pocas a propósito —una
    # bajada por card— y sólo cuentan si traen el bloque de programación.
    ciclos = 0
    for url in list(dict.fromkeys(a_revisar))[:4]:
        try:
            det = fetch_html(url)
        except Exception:
            continue
        funciones = _cosmos_programacion(det, today, end)
        if not funciones:
            continue
        ciclos += 1
        desc = det.select_one(".peliculaDescp")
        nombre = _cosmos_ciclo_nombre(desc.get_text(" ", strip=True) if desc else "")
        for f, hora, titulo in funciones:
            result.append(Screening(
                cine="Cine Cosmos",
                title=titulo,
                fecha=f.isoformat(),
                hora=hora,
                ticket_url=url,
                ciclo=nombre,
            ))

    # Dedup por si el sitio vuelve a renderizar la misma card dos veces (el
    # template anterior repetía el bloque de horarios y duplicaba funciones).
    seen: set[tuple] = set()
    deduped: list[Screening] = []
    for s in result:
        key = (s.title, s.fecha, s.hora)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(s)

    # Diagnóstico explícito: sin esto un rediseño del sitio devuelve 0 (o datos
    # raros) y se confunde con "esta semana no hay funciones".
    if cards and not deduped:
        print(f"[cosmos: {len(cards)} cards en la home pero 0 funciones — "
              f"revisar el markup]", end=" ")
    elif ciclos:
        print(f"[cosmos: {ciclos} ciclo(s) leídos del detalle]", end=" ")
    elif proximamente:
        print(f"[cosmos: {proximamente} anunciadas sin horario]", end=" ")
    if not deduped:
        return _cosmos_por_instagram(semanas, "cosmos.uba.ar no trae funciones")
    return deduped


# ---------------------------------------------------------------------------
# Cine Cosmos por Instagram (@cinecosmos.uba), cuando la web no da nada
# ---------------------------------------------------------------------------
# Desde el 22/10/2026 cosmos.uba.ar contesta 503 "Sitio en mantenimiento" y el
# Cosmos quedó en cero. El cine sigue publicando cada semana un post con la
# cartelera entera en la caption:
#
#     🗓️ ¡Agendá la nueva #CarteleraCosmosUBA! Semana del 22 al 28 de septiembre
#
#     🎬 HANGAR ROJO
#     🇨🇱 Chile, 2023 | 🎥 82 min (R-13)
#     Dir. Juan Pablo Sallato
#     🕒 15:25 | Sala 1
#     🕒 20:55 | Sala 2
#
# Se lee con la Business Discovery API de Meta y el mismo IG_ACCESS_TOKEN que
# postea las stories (el Page token de "Si te digo cine"). instagram.com no:
# pide login, va contra sus términos y pone en riesgo esa cuenta.
#
# Lo que no se puede creer al pie de la letra:
# - El mes del encabezado. Ese post es del 21/10 y dice "septiembre" (la imagen
#   dice octubre). El mes sale de la fecha del post, que se publica la víspera
#   de la semana; el del texto sólo se compara.
# - Los días. Un horario sin aclaración vale para toda la semana: así coinciden
#   el post y la web en todas las semanas que se pudieron comparar, de julio a
#   octubre de 2026. Cuando no, el renglón lo aclara ("20:55 |
#   Sala 2 — Jue, Vie, Sáb, Dom y Lun", "— Funciones especiales: lunes 12 y
#   martes 13"); si la aclaración no se entiende, ese horario no sale, en vez
#   de repartirlo por toda la semana.
# - Las aclaraciones. La semana del 8/10 ponía El amor que permanece el "Lun" y
#   Una canción para mi tierra el "lunes 12", las dos a las 20:55 en la Sala 2
#   (según la web, El amor que permanece iba el miércoles). Una sala no da dos
#   películas a la vez: gana la aclaración más precisa (la fecha con número) y,
#   si empatan, ese día no sale ninguna.
# - El renglón del título. Desde el post de la semana del 12/11/2026 la bandera
#   del país va también al lado del nombre ("🎬 🇷🇴 KONTINENTAL '25"), y salió
#   así a la web y a las stories. Se saca con sin_banderas, como en run.py.
# ---------------------------------------------------------------------------

COSMOS_IG_USUARIO = "cinecosmos.uba"
# Quién consulta: el IG de "Si te digo cine", dueño del token (secret IG_USER_ID).
COSMOS_IG_CONSULTA = "17841418915611224"
GRAPH_API = "https://graph.facebook.com/v21.0"

_COSMOS_IG_SEMANA_RE = re.compile(
    r"Semana\s+del\s+(\d{1,2})(?:\s+de\s+([a-záéíóú]+))?\s+al\s+(\d{1,2})\s+de\s+([a-záéíóú]+)",
    re.IGNORECASE)
# "🇺🇸 Estados Unidos, 2026 | 🎥 108 min (R-17)"
_COSMOS_IG_FICHA_RE = re.compile(r"^(.*?)[,\s]+(\d{4})\s*\|\D*?(\d{2,3})\s*min", re.IGNORECASE)
_COSMOS_IG_DIR_RE = re.compile(r"^(?:Dir\.|Direcci[óo]n:|Directora?:|Dirigida por)\s*(.+)$",
                               re.IGNORECASE)
# "🕒 20:55 | Sala 2 — Jue, Vie, Sáb, Dom y Lun": lo que sigue a la sala es la
# aclaración de los días.
_COSMOS_IG_HORA_RE = re.compile(
    r"^\W*?(\d{1,2})[:.](\d{2})\s*(?:hs?\.?)?\s*(?:\|\s*Sala\s*(\d+))?(.*)$", re.IGNORECASE)
_COSMOS_IG_DIAS = {**COSMOS_DAY_ABBREV, **DIAS_ES}
_COSMOS_IG_CONECTORES = {"y", "e", "a", "al", "de", "del", "el", "los", "las"}
# Un aviso que saca días de la semana: "⚠️ El martes 29 el cine permanecerá cerrado."
_COSMOS_IG_AVISO_RE = re.compile(
    r"⚠|cerrad|suspend|sin funciones|no hay funciones|no habr[áa] funci", re.IGNORECASE)
_COSMOS_IG_DIA_AVISO_RE = re.compile(
    r"\b(lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bados?|domingos?)\b(?:\s+(\d{1,2})\b)?",
    re.IGNORECASE)


def _cosmos_ig_dias(aclaracion: str, semana: list[date]) -> list[date] | None:
    """Los días de un renglón de horario. Sin aclaración, toda la semana; None
    si la aclaración no se entiende (y entonces ese horario no se publica)."""
    texto = re.sub(r"funci[óo]n(?:es)?\s+especial(?:es)?|s[óo]lo|[úu]nicamente", " ",
                   aclaracion.lower())
    if re.fullmatch(r"\W*(?:todos\s+los\s+d[íi]as)?\W*", texto):
        return list(semana)
    tokens = re.findall(r"[a-záéíóúü]+|\d{1,2}", texto)
    if not tokens or any(not t.isdigit() and t not in _COSMOS_IG_DIAS
                         and t not in _COSMOS_IG_CONECTORES for t in tokens):
        return None

    if any(t.isdigit() for t in tokens):
        # "lunes 12 y martes 13": cada número es una fecha de la semana, y el
        # día que lo acompaña tiene que coincidir. Un día suelto entre fechas
        # con número no se sabe a cuál se refiere.
        fechas = []
        for i, t in enumerate(tokens):
            siguiente = tokens[i + 1] if i + 1 < len(tokens) else ""
            if t in _COSMOS_IG_DIAS and not siguiente.isdigit():
                return None
            if not t.isdigit():
                continue
            cand = [d for d in semana if d.day == int(t)]
            previo = tokens[i - 1] if i else ""
            if len(cand) != 1 or (previo in _COSMOS_IG_DIAS
                                  and _COSMOS_IG_DIAS[previo] != cand[0].weekday()):
                return None
            fechas.append(cand[0])
        return sorted(set(fechas))

    dias = {_COSMOS_IG_DIAS[t] for t in tokens if t in _COSMOS_IG_DIAS}
    if not dias:
        return None
    # "de jueves a domingo"
    for i in range(1, len(tokens) - 1):
        if tokens[i] in ("a", "al") and tokens[i - 1] in _COSMOS_IG_DIAS \
                and tokens[i + 1] in _COSMOS_IG_DIAS:
            d, hasta = _COSMOS_IG_DIAS[tokens[i - 1]], _COSMOS_IG_DIAS[tokens[i + 1]]
            while d != hasta:
                dias.add(d)
                d = (d + 1) % 7
    return [d for d in semana if d.weekday() in dias]


def _cosmos_ig_parse(caption: str, publicado: date, url: str = ""
                     ) -> tuple[date, date, list[Screening]] | None:
    """(inicio, fin, funciones) de un post de cartelera semanal del Cosmos, o
    None si el post no es una cartelera o no se le entiende la semana.

    `publicado` es la fecha del post en Buenos Aires: de ahí sale el mes.
    Devuelve la semana entera, sin mirar qué día es hoy.
    """
    m = _COSMOS_IG_SEMANA_RE.search(caption or "")
    if not m:
        return None
    d1, mes1, d2, mes2 = int(m.group(1)), m.group(2), int(m.group(3)), m.group(4)

    # El inicio es el día d1 pegado a la fecha del post, que sale la víspera de
    # la semana (o el mismo jueves). Con un mes de diferencia no hay dos.
    candidatos = []
    for delta in (-1, 0, 1):
        anio, mes = publicado.year, publicado.month + delta
        anio, mes = (anio - 1, 12) if mes < 1 else (anio + 1, 1) if mes > 12 else (anio, mes)
        try:
            c = date(anio, mes, d1)
        except ValueError:
            continue
        if -3 <= (c - publicado).days <= 7:
            candidatos.append(c)
    if len(candidatos) != 1:
        return None
    inicio = candidatos[0]
    fin = next((inicio + timedelta(days=i) for i in range(14)
                if (inicio + timedelta(days=i)).day == d2), None)
    if fin is None:
        return None
    if (MESES_ES.get(mes2.lower()) != fin.month
            or (mes1 and MESES_ES.get(mes1.lower()) != inicio.month)):
        print(f"  ⚠️ [Cosmos IG] el post del {publicado:%d/%m} dice «{m.group(0)}»: "
              f"por la fecha del post es del {inicio:%d/%m} al {fin:%d/%m}", flush=True)

    semana = [inicio + timedelta(days=i) for i in range((fin - inicio).days + 1)]
    lineas = [l.strip() for l in caption.split("\n")]

    cerrados: set[date] = set()
    for linea in lineas:
        if _COSMOS_IG_AVISO_RE.search(linea):
            for md in _COSMOS_IG_DIA_AVISO_RE.finditer(linea):
                wd, n = DIAS_ES[md.group(1).lower()], md.group(2)
                cerrados |= {d for d in semana if d.weekday() == wd and (not n or d.day == int(n))}

    peliculas: list[dict] = []
    actual = None
    for linea in lineas:
        if linea.startswith("🎬"):
            actual = {"title": sin_banderas(linea.lstrip("🎬")).strip(" ️\"'“”"), "director": "",
                      "country": "", "year": None, "duration": None, "horarios": []}
            peliculas.append(actual)
            continue
        if not linea:
            actual = None
            continue
        if actual is None:
            continue
        mh = _COSMOS_IG_HORA_RE.match(linea)
        if mh and int(mh.group(1)) < 24 and int(mh.group(2)) < 60:
            hora = f"{int(mh.group(1)):02d}:{mh.group(2)}"
            aclaracion = mh.group(4).strip(" —–-|:,.")
            fechas = _cosmos_ig_dias(aclaracion, semana)
            if fechas is None:
                print(f"  ⚠️ [Cosmos IG] {actual['title']} {hora}: no se entiende "
                      f"«{aclaracion}»; ese horario queda afuera", flush=True)
                continue
            precision = 2 if re.search(r"\d", aclaracion) else 1 if aclaracion else 0
            actual["horarios"].append((hora, mh.group(3), fechas, precision))
            continue
        mf = _COSMOS_IG_FICHA_RE.match(linea)
        if mf and not actual["year"]:
            actual["country"] = re.sub(r"\s+", " ", re.sub(
                r"[\U0001F1E6-\U0001F1FF️‍]", "", mf.group(1))).strip(" ,|/")
            actual["year"], actual["duration"] = int(mf.group(2)), int(mf.group(3))
            continue
        md = _COSMOS_IG_DIR_RE.match(linea)
        if md and not actual["director"]:
            actual["director"] = md.group(1).strip(" .")

    # Quién da cada función: (fecha, hora, sala) → [(precisión, película)].
    reclamos: dict[tuple, list] = {}
    for p in peliculas:
        for hora, sala, fechas, precision in p["horarios"]:
            for f in fechas:
                if f not in cerrados:
                    clave = (f, hora, sala or f"?{id(p)}")
                    reclamos.setdefault(clave, []).append((precision, p))

    funciones: list[Screening] = []
    vistas: set[tuple] = set()
    for (f, hora, _), quienes in reclamos.items():
        mejor = max(q for q, _ in quienes)
        ganadoras = {p["title"]: p for q, p in quienes if q == mejor}
        if len({p["title"] for _, p in quienes}) > 1:
            titulos = " / ".join(sorted({p["title"] for _, p in quienes}))
            if len(ganadoras) > 1:
                print(f"  ⚠️ [Cosmos IG] {f:%d/%m} {hora}: {titulos} en la misma sala; "
                      f"ese día no sale ninguna", flush=True)
                continue
            print(f"  ⚠️ [Cosmos IG] {f:%d/%m} {hora}: {titulos} en la misma sala; "
                  f"va {next(iter(ganadoras))}, la de la aclaración más precisa", flush=True)
        p = next(iter(ganadoras.values()))
        if (p["title"], f, hora) in vistas:
            continue
        vistas.add((p["title"], f, hora))
        funciones.append(Screening(
            cine="Cine Cosmos",
            title=p["title"],
            fecha=f.isoformat(),
            hora=hora,
            ticket_url=url,
            director=p["director"],
            country=p["country"],
            year=p["year"],
            duration=p["duration"],
        ))
    funciones.sort(key=lambda s: (s.fecha, s.hora, s.title))
    return inicio, fin, funciones


def _graph_get(path: str, params: dict, timeout: int = 30) -> dict:
    """GET a la Graph API de Meta. Si falla, la excepción trae el error de Meta
    (mensaje y código) y nunca la URL, que lleva el token."""
    url = f"{GRAPH_API}/{path}?{urllib.parse.urlencode(params)}"
    for intento in range(2):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read().decode("utf-8")).get("error", {})
            except Exception:
                err = {}
            raise RuntimeError(f"Graph API {e.code}: {err.get('message', '')} "
                               f"(code {err.get('code')})") from None
        except urllib.error.URLError as e:
            # Los runners de Actions a veces resuelven graph.facebook.com a IPv6
            # sin salida IPv6 (scripts/post_to_instagram.py): se reintenta una
            # vez por IPv4.
            if intento or "unreachable" not in str(e.reason).lower():
                raise RuntimeError(f"Graph API no contesta: {e.reason}") from None
            import socket
            orig = socket.getaddrinfo
            socket.getaddrinfo = lambda h, p, f=0, t=0, pr=0, fl=0: orig(h, p, socket.AF_INET, t, pr, fl)
            try:
                with urllib.request.urlopen(url, timeout=timeout) as r:
                    return json.loads(r.read().decode("utf-8"))
            finally:
                socket.getaddrinfo = orig
    raise RuntimeError("Graph API no contesta")


def scrape_cosmos_instagram(semanas: int = 2, today: date | None = None) -> list[Screening]:
    """La cartelera del Cosmos desde sus posts de Instagram (Business Discovery).

    Cada día sale del post más nuevo que lo cubre: el miércoles, el post de la
    semana que arranca el jueves no pisa al de la semana en curso.
    """
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        raise RuntimeError("falta IG_ACCESS_TOKEN")
    consulta = os.environ.get("IG_USER_ID", "").strip() or COSMOS_IG_CONSULTA
    campos = (f"business_discovery.username({COSMOS_IG_USUARIO})"
              "{media.limit(12){caption,timestamp,permalink}}")
    data = _graph_get(consulta, {"fields": campos, "access_token": token})
    posts = data.get("business_discovery", {}).get("media", {}).get("data", [])

    today = today or date.today()
    hasta = today + timedelta(days=7 * semanas)
    cubiertas: set[date] = set()
    result: list[Screening] = []
    for p in sorted(posts, key=lambda p: p.get("timestamp", ""), reverse=True):
        try:
            publicado = datetime.strptime(p["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(_ART).date()
        except (KeyError, ValueError):
            continue
        semana = _cosmos_ig_parse(p.get("caption") or "", publicado, p.get("permalink", ""))
        if not semana:
            continue
        inicio, fin, funciones = semana
        nuevas = {inicio + timedelta(days=i) for i in range((fin - inicio).days + 1)} - cubiertas
        cubiertas |= nuevas
        result += [s for s in funciones
                   if date.fromisoformat(s.fecha) in nuevas
                   and today <= date.fromisoformat(s.fecha) <= hasta]
        if fin < today:
            break       # de acá para atrás son semanas que ya pasaron
    return result


def _cosmos_por_instagram(semanas: int, motivo_web: str) -> list[Screening]:
    """El plan B de scrape_cosmos. La fuente queda marcada como caída igual:
    la web es la que manda, y así la auditoría ve que se está viviendo del
    post de Instagram."""
    try:
        funciones = scrape_cosmos_instagram(semanas)
    except Exception as e:
        marcar_fuente_caida("Cine Cosmos", f"{motivo_web}; Instagram tampoco: {e}")
        print(f"[cosmos: {motivo_web}; Instagram tampoco: {e}]", end=" ")
        return []
    if not funciones:
        marcar_fuente_caida("Cine Cosmos", f"{motivo_web}; en Instagram no hay "
                                           f"cartelera de esta semana")
        print(f"[cosmos: {motivo_web}; en Instagram no hay cartelera de esta semana]", end=" ")
        return []
    marcar_fuente_caida("Cine Cosmos", f"{motivo_web}; la cartelera sale de "
                                       f"Instagram (@{COSMOS_IG_USUARIO})")
    print(f"[cosmos: {motivo_web}; {len(funciones)} desde Instagram]", end=" ")
    return funciones


# ---------------------------------------------------------------------------
# Lumiton  (lumiton.ar/agenda-presencial/) — devuelve funciones de los 3
# venues de la fundación Lumiton: Cine York, Centro Cultural Munro y Lumiton.
# ---------------------------------------------------------------------------

# Slug en data-locations → nombre visible que usamos como `cine`
LUMITON_VENUES: dict[str, str] = {
    "cine-york": "Cine York",
    "centro-cultural-munro": "Centro Cultural Munro",
    "lumiton": "Lumiton",
}


# Los programas de cortos ("CONVOCATORIA DE CORTOS: PROGRAMA I") traen un
# párrafo por corto en el cuerpo del evento:
#
#     <p><strong>La continuidad de los patios</strong>
#        (Dir. Luciano Scarcia | Arg. / 2025 / 2’ / +13)<br>sinopsis…</p>
#
# Sin desagregar, la cartelera publica una fila sola con el nombre del programa,
# sin director y sin poder buscarse por película — que es justo lo que alguien
# busca cuando quiere ver un corto.
_LUMITON_DIR_RE = re.compile(r"\(\s*Dir(?:ecci[oó]n)?\.?\s*:?\s*", re.IGNORECASE)
# La duración va con prima tipográfica o con "min": 2’ / 19′ / 15 min.
_LUMITON_DUR_RE = re.compile(r"\b(\d{1,3})\s*(?:['′’´]|min\b)")


def _lumiton_cortos(soup) -> list[dict]:
    """Cortos de un programa de Lumiton: cada <strong> con ficha "(Dir. …)".

    Devuelve [] si el evento no es un programa: hace falta más de un corto para
    considerarlo tal, así que la ficha suelta de una película normal —o el
    párrafo de la sala, que también va en <strong>— no dispara nada.
    """
    cuerpo = soup.select_one("div.prose")
    if cuerpo is None:
        return []

    cortos: list[dict] = []
    for p in cuerpo.find_all("p"):
        # OJO: un párrafo puede traer VARIOS cortos. Lumiton a veces separa las
        # fichas con <br><br> en vez de abrir un <p> nuevo, y así se perdió
        # "Hipótesis sobre mis dos huevos" del Programa III (12/9/2026): el
        # párrafo abría con Duende y el segundo <strong> no lo miraba nadie.
        # Por eso se recorren TODOS los <strong> del párrafo y cada uno se queda
        # con el texto que va hasta el título siguiente.
        titulos = [re.sub(r"\s+", " ", st.get_text(" ", strip=True)).strip(" .,:")
                   for st in p.find_all(["strong", "b"])]
        if not titulos:
            continue
        texto = re.sub(r"\s+", " ", p.get_text(" ", strip=True))
        for i, titulo in enumerate(titulos):
            if not titulo:
                continue
            cola = texto.split(titulo, 1)[-1]
            texto = cola                 # el próximo título se busca más adelante
            siguiente = titulos[i + 1] if i + 1 < len(titulos) else None
            if siguiente and siguiente in cola:
                cola = cola.split(siguiente, 1)[0]
            # El "(Dir." que vale es el que sigue al título: las sinopsis también
            # llevan paréntesis (nombres de actores, años).
            m = _LUMITON_DIR_RE.search(cola)
            if not m:
                continue
            ficha = cola[m.end():]

            # "Luciano Scarcia | Arg. / 2025 / 2’ / +13) sinopsis…". El paréntesis
            # de cierre no sirve de límite —"Vir Zone (Virginia Tassone)" lo abre
            # y lo cierra adentro, y a veces la página se olvida de cerrarlo—, así
            # que se corta por el pipe y después por las barras.
            partes = ficha.split("|", 1)
            director = partes[0].split(")")[0].strip(" .,;") if len(partes) == 1 \
                else partes[0].strip(" .,;")
            campos = partes[1].split("/") if len(partes) > 1 else []
            pais = campos[0].split(")")[0].strip(" .,;") if campos else ""
            # Sólo los dos campos siguientes al país: más allá empieza la sinopsis,
            # que tiene años y números propios.
            resto_ficha = " / ".join(campos[1:3])
            my = re.search(r"\b(19\d{2}|20\d{2})\b", resto_ficha)
            md = _LUMITON_DUR_RE.search(resto_ficha)
            cortos.append({
                "title": titulo,
                "director": director,
                "country": pais,
                "year": int(my.group(1)) if my else None,
                "duration": int(md.group(1)) if md else None,
            })

    return cortos if len(cortos) > 1 else []


# Lumiton escribe los títulos TODO EN MAYÚSCULAS. run.py title-casea lo que le
# llega gritado, pero de paso le baja el numeral romano ("PROGRAMA II" →
# "Programa Ii"), así que el nombre del programa se arma acá y llega presentable.
_LUMITON_ROMANO_RE = re.compile(r"^[IVXLCDM]{1,4}$")
_LUMITON_MINUSCULAS = {"de", "del", "la", "el", "los", "las", "y", "e", "en",
                       "a", "con", "para", "por", "sin"}


def _lumiton_ciclo(titulo: str) -> str:
    """"CONVOCATORIA DE CORTOS: PROGRAMA II" → "Convocatoria de Cortos: Programa II"."""
    if not titulo.isupper():
        return titulo
    palabras = []
    for i, w in enumerate(titulo.split()):
        if _LUMITON_ROMANO_RE.match(w.strip(":,.;")):
            palabras.append(w)
        elif i and w.lower() in _LUMITON_MINUSCULAS:
            palabras.append(w.lower())
        else:
            palabras.append(w[:1] + w[1:].lower())
    return " ".join(palabras)


def fetch_lumiton_evento_meta(url: str) -> dict:
    """
    Extrae director / país / duración / año / título original desde una página
    /evento/ de Lumiton. La ficha tiene esta estructura:
      <div class="mb-4 uppercase">
        <b>Dirección</b> NAME(s)
        <b>Título Original</b> ORIGINAL  (opcional)
        <div class="text-sm">COUNTRY. NN min. YYYY.</div>
      </div>
    """
    if not url:
        return {}
    try:
        soup = fetch_html(url)
    except Exception:
        return {}

    out: dict = {}

    cortos = _lumiton_cortos(soup)
    if cortos:
        out["cortos"] = cortos

    # Director: text after <b>Dirección</b>, until next <br>/<b>/<div>
    for b in soup.find_all("b"):
        label = b.get_text(strip=True)
        if label.lower() == "dirección":
            # Take next sibling text
            sib = b.next_sibling
            if sib and isinstance(sib, str):
                out["director"] = re.sub(r"\s+", " ", sib).strip()
        elif label.lower() == "título original":
            sib = b.next_sibling
            if sib and isinstance(sib, str):
                out["original_title"] = re.sub(r"\s+", " ", sib).strip()

    # Country / duration / year: live in <div class="text-sm">
    # Format variations:
    #   "Argentina. 103 min. 2004."
    #   "EE.UU.. 101 min. 1939."
    #   "Argentina, España. 87 min. Ficción. 2023."   ← género extra entre min y year
    #   "Singapur, Taiwán. 126'. 2024."               ← apóstrofe en vez de "min"
    text_sm = soup.select_one("div.text-sm")
    if text_sm:
        line = re.sub(r"\s+", " ", text_sm.get_text(" ", strip=True))

        # Duración: el primer "NN min" o "NN'" en la línea
        md = re.search(r"\b(\d{1,3})\s*(?:min\b|['′])", line)
        if md:
            out["duration"] = int(md.group(1))

        # Año: ÚLTIMO 19XX/20XX en la línea (suele venir al final)
        years = re.findall(r"\b(19\d{2}|20\d{2})\b", line)
        if years:
            out["year"] = int(years[-1])

        # País: lo que está antes de "NN min" (o "NN'")
        if md:
            country_chunk = line[: md.start()].rstrip()
            country_chunk = country_chunk.rstrip(".").strip()
            if country_chunk:
                out["country"] = country_chunk

    return out

# Una línea de función: día(s) + "de" mes + hora. Arthaus la escribe de muchas
# maneras y la hora va UNA sola vez al final, para todos los días de la línea:
#
#   "jueves 18 de junio, 20 H"            "jueves 25 de junio 20 H"
#   "Viernes 13 y 27 de noviembre, 20.30 H"
#   "domingo 6, jueves 10 y 17 de diciembre · 20 H"
#   "Jueves 19 y 26 de noviembre, domingo 29 de noviembre, 20 H"
#   "domingo 11 de octubre, 19.30 H / sábado 31 de octubre, 20 H"
#   "viernes 4.12 · 21:30 H"              ← día.mes, en la agenda
#
# La versión anterior sólo entendía "N y N de mes, H": con un día de la semana
# en el medio o con dos grupos de mes en la misma línea se quedaba con el
# último, y con "·" o "–" antes de la hora no leía nada. Recen por mí daba el
# 19, el 26 y el 29 de noviembre y salió publicada sólo el 29.
_ARTHAUS_MONTHS = "|".join(sorted(MESES_ES, key=len, reverse=True))
_ARTHAUS_WD = r"(?:lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bados?|domingos?)"
_ARTHAUS_DIAS = (rf"(?:{_ARTHAUS_WD}\s+)?\b\d{{1,2}}\b"
                 rf"(?:\s*(?:,|y)\s*(?:{_ARTHAUS_WD}\s+)?\d{{1,2}}\b)*")
_ARTHAUS_GRUPO = rf"{_ARTHAUS_DIAS}\s+de\s+(?:{_ARTHAUS_MONTHS})\b"
_ARTHAUS_GRUPO_RE = re.compile(rf"({_ARTHAUS_DIAS})\s+de\s+({_ARTHAUS_MONTHS})\b", re.IGNORECASE)
_ARTHAUS_DIA_MES_RE = re.compile(rf"^(?:{_ARTHAUS_WD}\s+)?(\d{{1,2}})[./](\d{{1,2}})$", re.IGNORECASE)
_ARTHAUS_DATE_RE = re.compile(
    rf"({_ARTHAUS_GRUPO}(?:\s*(?:,|y|/)\s*{_ARTHAUS_GRUPO})*"
    rf"|(?:{_ARTHAUS_WD}\s+)?\b\d{{1,2}}[./]\d{{1,2}}\b)"
    # Entre el mes y la hora puede no haber nada, o una coma, "·" o una raya.
    rf"\s*[,·•–—/-]?\s*"
    # La hora va con dos puntos o con punto: la web escribe "19.30 H".
    rf"(\d{{1,2}})(?:[.:](\d{{2}}))?\s*(?:h|hs|horas?)\b",
    re.IGNORECASE,
)

ARTHAUS_CINE_URL = "https://arthaus.ar/cine/"
# Bloque de película en arthaus.ar/cine/. El ancla es la línea "Dir. NOMBRE":
#
#     LO QUE TRAJO LA TORMENTA          ← título (la línea anterior)
#     Dir. Miguel de Zuviría
#     Sábados 8 y 29 de agosto, 20 H    ← puede traer varias fechas
#     + Q&A
#     <sinopsis> (duración: 120’)
#     entradas                          ← link a la boletería
#
_ARTHAUS_DIR_RE = re.compile(r"^dir\.\s*(.+)$", re.IGNORECASE)
_ARTHAUS_DUR_RE = re.compile(r"duraci[óo]n\s*:\s*(\d{1,3})", re.IGNORECASE)
_ARTHAUS_LINK_RE = re.compile(r"^(?:entradas|inscripci[óo]n\b.*)$", re.IGNORECASE)
# "¡estreno!" viene como prefijo del título o en su propia línea.
_ARTHAUS_ESTRENO_RE = re.compile(r"^\s*[¡!]*\s*estreno\s*!*\s*", re.IGNORECASE)

# Las jornadas de festival ("día 3", "día 4") no traen una fecha por película:
# la fecha está UNA sola vez, en la cabecera del día, y cada función arranca con
# su propia línea de hora. Tal cual sale del innerText (la web parte el <strong>
# de la hora del <em> del título, así que son dos líneas):
#
#     día 3
#     Sábado 12 de septiembre, 18 H      ← cabecera: fecha de toda la jornada
#     Conversación (entrada libre y gratuita) …
#     +
#     19.15 H –                          ← hora de la función
#     LOS CRUCES
#     Dir. Julián Galay
#     (duración: 71’)
#     +
#     20.45 H –
#     RAMÓN VÁZQUEZ
#     Dir. Gustavo Fontán
#     (duración: 68’)
#     ENTRADAS                           ← un botón por jornada, no por película
#
# Hora suelta al principio de una línea: "19.30 H –", "20.45 H – RAMÓN VÁZQUEZ".
# No matchea una línea de fecha ("12 de septiembre, 18 H") porque después del
# número del día viene " de ", no la "H".
_ARTHAUS_HORA_RE = re.compile(
    r"^(\d{1,2})(?:[.:](\d{2}))?\s*(?:h|hs)\b\s*[–—\-:.]*\s*", re.IGNORECASE)
# El rótulo de la jornada, que va pegado arriba de su cabecera de fecha.
_ARTHAUS_DIA_RE = re.compile(r"^d[ií]a\s+\d+\b", re.IGNORECASE)
# Las jornadas abren con una charla que no es una función de cine.
_ARTHAUS_NO_PELICULA_RE = re.compile(
    r"^(?:conversaci[óo]n|conversatorio|charlas?|mesa\b|debate|entrevista|"
    r"coloquio|presentaci[óo]n|q\s*&\s*a|encuentro)\b", re.IGNORECASE)


def _arthaus_dias(linea: str) -> list[tuple[int, int, str]]:
    """(día, mes, "HH:MM") de cada función que trae una línea, sin año."""
    out: list[tuple[int, int, str]] = []
    for m in _ARTHAUS_DATE_RE.finditer(linea):
        hh, mm = int(m.group(2)), int(m.group(3) or 0)
        if hh > 23 or mm > 59:
            continue
        hora = f"{hh:02d}:{mm:02d}"
        dm = _ARTHAUS_DIA_MES_RE.match(m.group(1).strip())
        if dm:
            if 1 <= int(dm.group(2)) <= 12:
                out.append((int(dm.group(1)), int(dm.group(2)), hora))
            continue
        for g in _ARTHAUS_GRUPO_RE.finditer(m.group(1)):
            month = MESES_ES[g.group(2).lower()]
            out += [(int(x), month, hora) for x in re.findall(r"\d{1,2}", g.group(1))]
    return out


def _arthaus_fechas(linea: str, today: date, cutoff: date,
                    ancla: Optional[date] = None) -> list[tuple[str, str]]:
    """Fechas de función (YYYY-MM-DD, HH:MM) que trae una línea, ya filtradas
    por la ventana [today, cutoff].

    La web no pone el año. Sin `ancla` es el de hoy o el que viene; con
    `ancla` (el día en que se publicó el evento) es el primero que no deja la
    función más de un mes antes de esa fecha, así un evento viejo que quedó
    publicado no vuelve como si fuera de este año."""
    out: list[tuple[str, str]] = []
    for day, month, hora in _arthaus_dias(linea):
        base = ancla or today
        for y in (base.year, base.year + 1):
            try:
                d = date(y, month, day)
            except ValueError:
                continue
            if ancla:
                if d < ancla - timedelta(days=31):
                    continue
                if today <= d <= cutoff:
                    out.append((d.isoformat(), hora))
                break
            if today <= d <= cutoff:
                out.append((d.isoformat(), hora))
                break
    return out


def _arthaus_hora(linea: str) -> Optional[tuple[str, str]]:
    """("HH:MM", resto de la línea) si arranca con una hora suelta; si no, None."""
    m = _ARTHAUS_HORA_RE.match(linea)
    if not m:
        return None
    return f"{int(m.group(1)):02d}:{m.group(2) or '00'}", linea[m.end():].strip()


def _parse_arthaus_seccion(lineas: list[str], hrefs: list[str], ciclo_seccion: str,
                           today: date, cutoff: date) -> list[Screening]:
    """Funciones de una sección de arthaus.ar/cine/.

    Hay dos formas de escribir una función y hasta acá sólo se leía una:

      · Ficha suelta — "TÍTULO / Dir. NOMBRE / Sábados 8 y 29 de agosto, 20 H".
        La fecha va DESPUÉS del "Dir." y es de esa película.
      · Jornada de festival — una cabecera con la fecha del día y abajo varias
        películas, cada una con su línea de hora. La fecha va ANTES del "Dir."
        y es de todas las películas del día.

    Leerlo todo como fichas sueltas es lo que rompió la programación del
    festival del 12 y 13/9: el bloque de cada película se estiraba hasta el
    próximo "Dir.", o sea que se comía la cabecera del día siguiente, y la
    primera fecha que encontraba ahí adentro era la de OTRA jornada. Ramón
    Vázquez —sábado 12 a las 20.45— salió publicada el domingo 13 a las 18 H,
    que es el horario de la charla de apertura del domingo. Y las otras tres
    películas del fin de semana no salieron: la suya se quedaba sin ninguna
    línea de fecha adentro del bloque y se descartaban en silencio.

    Lo que distingue una cabecera de día de la fecha propia de una ficha es la
    posición: si viene una línea de fecha y hay una ficha "abierta" arriba
    (un "Dir." al que todavía no le asignamos fecha), la fecha es de esa ficha;
    si no hay ninguna ficha esperando, la fecha encabeza la jornada que sigue.
    """
    fichas = {i for i, l in enumerate(lineas) if _ARTHAUS_DIR_RE.match(l)}

    # El botón de entradas: la k-ésima línea "ENTRADAS" es el k-ésimo <a>.
    entradas = [j for j, l in enumerate(lineas) if _ARTHAUS_LINK_RE.match(l)]
    href_de = {j: hrefs[k] for k, j in enumerate(entradas) if k < len(hrefs)}

    # 1) Cabeceras de día vs. fechas propias de cada ficha.
    cabeceras: list[int] = []
    dia_de: dict[int, int] = {}   # línea del "Dir." -> línea de su cabecera
    dia_vigente: Optional[int] = None
    ficha_abierta = False
    for j, l in enumerate(lineas):
        if j in fichas:
            if dia_vigente is None:
                ficha_abierta = True
            else:
                dia_de[j] = dia_vigente
                ficha_abierta = False
        elif not ficha_abierta and _ARTHAUS_DATE_RE.search(l):
            cabeceras.append(j)
            dia_vigente = j

    def fin_jornada(j: int) -> int:
        """Dónde termina la jornada que empieza en la línea j."""
        for h in cabeceras:
            if h > j:
                # El rótulo "día N" va pegado arriba de su cabecera.
                return h - 1 if _ARTHAUS_DIA_RE.match(lineas[h - 1]) else h
        return len(lineas)

    def ticket_desde(desde: int, hasta: int) -> str:
        for j in range(desde, hasta):
            if j in href_de:
                return href_de[j]
        return ARTHAUS_CINE_URL

    result: list[Screening] = []

    # 2) Jornadas de festival: la fecha la pone la cabecera y cada función
    #    arranca con su línea de hora ("19.30 H – Cortos II").
    cubiertas: set[int] = set()   # fichas que ya publicó este camino
    for h in cabeceras:
        fechas = sorted({f for f, _ in _arthaus_fechas(lineas[h], today, cutoff)})
        fin = fin_jornada(h)
        horas = [j for j in range(h + 1, fin) if _arthaus_hora(lineas[j])]

        for k, desde in enumerate(horas):
            hasta = horas[k + 1] if k + 1 < len(horas) else fin
            bloque = lineas[desde:hasta]
            # Marcadas aunque la jornada esté fuera de la ventana: la fecha de
            # estas fichas es la de su día, no la del día que venga después.
            cubiertas |= {j for j in range(desde, hasta) if j in fichas}
            if not fechas:
                continue

            hora, resto = _arthaus_hora(bloque[0])
            title = _ARTHAUS_ESTRENO_RE.sub("", resto).strip()
            if not title:
                # La web parte el <strong> de la hora del <em> del título, así
                # que el título suele caer en la línea siguiente.
                for l in bloque[1:]:
                    cand = _ARTHAUS_ESTRENO_RE.sub("", l).strip()
                    if cand and not _ARTHAUS_DIR_RE.match(cand):
                        title = cand
                        break
            if not title or _ARTHAUS_NO_PELICULA_RE.match(title):
                continue

            director = ""
            duration: Optional[int] = None
            for l in bloque:
                md = _ARTHAUS_DIR_RE.match(l)
                if md and not director:
                    director = md.group(1).strip(" .,")
                mdur = _ARTHAUS_DUR_RE.search(l)
                if mdur and duration is None:
                    duration = int(mdur.group(1))

            # El botón de entradas es uno por jornada y va al final, así que se
            # busca hasta el cierre del día y no sólo adentro de este tramo.
            ticket = ticket_desde(desde, fin)
            for fecha in fechas:
                result.append(Screening(
                    cine="Arthaus", title=title, fecha=fecha, hora=hora,
                    ticket_url=ticket, director=director, duration=duration,
                    ciclo=ciclo_seccion,
                ))

    # 3) Fichas sueltas: título, "Dir." y abajo sus propias líneas de fecha.
    orden = sorted(fichas)
    fin_anterior = -1
    for n, i in enumerate(orden):
        fin_bloque = orden[n + 1] - 1 if n + 1 < len(orden) else len(lineas)
        bloque = lineas[i + 1:fin_bloque]
        anterior, fin_anterior = fin_anterior, fin_bloque - 1
        if i in cubiertas:
            continue

        director = _ARTHAUS_DIR_RE.match(lineas[i]).group(1).strip(" .,")
        title = _ARTHAUS_ESTRENO_RE.sub("", lineas[i - 1]).strip() if i else ""
        if not title:
            continue

        # Dos encabezados antes de la ficha → el primero es el ciclo. Se
        # saltea el "¡estreno!", que también viene en su propia línea y si
        # no se filtra termina publicado como si fuera el nombre del ciclo.
        # Tampoco son ciclo el rótulo de la jornada ni su línea de fecha.
        ciclo = ciclo_seccion
        for j in range(anterior + 1, i - 1):
            cand = _ARTHAUS_ESTRENO_RE.sub("", lineas[j]).strip()
            if (not cand or j in cabeceras or _ARTHAUS_DIA_RE.match(cand)
                    or _arthaus_hora(cand)):
                continue
            ciclo = cand
            break

        duration = None
        funcs: set = set()
        for l in bloque:
            mdur = _ARTHAUS_DUR_RE.search(l)
            if mdur:
                duration = int(mdur.group(1))
            funcs.update(_arthaus_fechas(l, today, cutoff))
        # Ninguna fecha abajo del "Dir." y la ficha cuelga de una cabecera: la
        # fecha estaba arriba del título, con el horario de la cabecera.
        if not funcs and i in dia_de:
            funcs.update(_arthaus_fechas(lineas[dia_de[i]], today, cutoff))

        ticket = ticket_desde(i + 1, fin_bloque)
        for fecha, hora in sorted(funcs):
            result.append(Screening(
                cine="Arthaus", title=title, fecha=fecha, hora=hora,
                ticket_url=ticket, director=director, duration=duration,
                ciclo=ciclo,
            ))
    return result


# La agenda de Arthaus son eventos de WordPress (Modern Events Calendar) y
# publica el mes que viene antes que /cine/: el 30/11/2026 las funciones de
# diciembre ya estaban como eventos de la categoría Cine y /cine/ seguía con
# noviembre (su última edición era del 17/11), así que la sala quedó en cero.
# Se leen por la API REST del sitio, sin abrir cada evento: los 50 más nuevos
# de todas las categorías alcanzan para cuatro meses.
ARTHAUS_EVENTOS_API = ("https://arthaus.ar/wp-json/wp/v2/mec-events?per_page=50"
                       "&orderby=date&order=desc&_fields=id,date,link,title,content,class_list")
# "CICLO: CINE EN ASAMBLEA. Por el dinero" → ciclo y película.
_ARTHAUS_CICLO_TITULO_RE = re.compile(r"^\s*ciclo\s*:\s*(.+?)\.\s+(.+)$", re.IGNORECASE)
# "CINE. RECEN POR MÍ" / "CINE ARTHAUS. Luciano": el rótulo va afuera.
_ARTHAUS_ROTULO_CINE_RE = re.compile(r"^\s*cine(?:\s+arthaus)?\s*[.:]\s*", re.IGNORECASE)
# Las viñetas de las listas de fechas: "– SÁBADO 4 DE JULIO, 20H".
_ARTHAUS_VINETA_RE = re.compile(r"^[\s–—•·-]+")
# La duración suelta de los programas: "65 minutos.", "Duración total 52 minutos."
_ARTHAUS_MINUTOS_RE = re.compile(
    r"^(?:duraci[óo]n(?:\s+total)?\s*:?\s*)?(\d{1,3})\s*(?:min|minutos)\b\.?$", re.IGNORECASE)


def _arthaus_director(raw: str) -> str:
    """"por Pablo Weber, 2024" → "Pablo Weber": la agenda a veces le pega el
    "por" y el año a la línea del director."""
    d = re.sub(r"[\u200b\xa0]", " ", raw or "")
    d = re.sub(r"^\s*por\s+", "", d, flags=re.IGNORECASE)
    d = re.sub(r"[\s,]+(?:19|20)\d{2}\W*$", "", d)
    return re.sub(r"\s+", " ", d).strip(" .,")


def _arthaus_solo_fecha(linea: str) -> bool:
    """¿La línea es una fecha con hora y nada más? ("sábado 19.12 · 20 H")."""
    l = _ARTHAUS_VINETA_RE.sub("", linea).strip()
    m = _ARTHAUS_DATE_RE.match(l)
    return bool(m) and not l[m.end():].strip(" .")


def _arthaus_es_titulo(linea: str) -> bool:
    """¿La línea puede ser el título de la película que va abajo de la fecha?

    Arthaus escribe los títulos en mayúsculas ("LOS DÍAS LIBRES", "CORTOS III:
    Distopías"); abajo de una fecha también van avisos en minúscula ("Con
    presencia de su director", "Sinopsis", "Duración total: 105 minutos") y
    eso no es una película."""
    primera = re.search(r"[^\W\d_]{2,}", linea)
    return (3 <= len(linea) <= 100 and bool(primera) and primera.group(0).isupper()
            and not linea.rstrip().endswith(".") and not linea.startswith(("+", "[", "("))
            and not _ARTHAUS_DIR_RE.match(linea) and not _ARTHAUS_LINK_RE.match(linea)
            and not _arthaus_dias(linea) and not _ARTHAUS_NO_PELICULA_RE.match(linea))


def _arthaus_programa(lineas: list[str], hrefs: list[str], ciclo: str,
                      today: date, cutoff: date, link: str = ARTHAUS_CINE_URL,
                      ancla: Optional[date] = None) -> Optional[list[Screening]]:
    """Funciones escritas con la fecha ARRIBA del título, una por bloque:

        viernes 4/12 - 21:30 H        (en la agenda: "viernes 4.12 · 21:30 H")
        PEDRO EN EL PAÍS
        dir. María Alché y Benjamín Naishtat
        <sinopsis>
        65 minutos.
        entradas

    Así llegó diciembre de 2026, a la agenda y a /cine/. Las fichas de
    _parse_arthaus_seccion tienen la fecha ABAJO del "Dir." y, leído con
    ellas, este bloque tomaba la fecha de la película siguiente: Pedro en el
    país salía el sábado 5 a las 21, con "CORTOS III" de ciclo.

    None si las líneas no tienen esta forma. Una fecha que viene justo después
    de un "Dir." es la de esa ficha y no abre un bloque.
    """
    entradas = [j for j, l in enumerate(lineas) if _ARTHAUS_LINK_RE.match(l)]
    href_de = {j: hrefs[k] for k, j in enumerate(entradas) if k < len(hrefs)}
    fechas = [j for j, l in enumerate(lineas) if _arthaus_solo_fecha(l)]

    def despues_de_dir(j: int) -> bool:
        # Salteando los "+" y las rayas que separan las fechas de una ficha.
        k = j - 1
        while k >= 0 and not re.search(r"\w", lineas[k]):
            k -= 1
        return k >= 0 and bool(_ARTHAUS_DIR_RE.match(lineas[k]))

    cabezas = [j for j in fechas
               if j + 1 < len(lineas) and _arthaus_es_titulo(lineas[j + 1])
               and not despues_de_dir(j)]
    if not cabezas:
        return None

    result: list[Screening] = []
    for j in cabezas:
        # El bloque termina en la próxima línea de fecha, sea o no de otra película.
        fin = next((k for k in fechas if k > j), len(lineas))
        director, duration, ticket = "", None, link
        for k in range(fin - 1, j, -1):   # de abajo para arriba: gana el primero
            md = _ARTHAUS_DIR_RE.match(lineas[k])
            if md:
                director = _arthaus_director(md.group(1))
            mdur = _ARTHAUS_DUR_RE.search(lineas[k]) or _ARTHAUS_MINUTOS_RE.match(lineas[k])
            if mdur:
                duration = int(mdur.group(1))
            if k in href_de:
                ticket = href_de[k]
        title = _ARTHAUS_ESTRENO_RE.sub("", lineas[j + 1]).strip()
        for fecha, hora in _arthaus_fechas(lineas[j], today, cutoff, ancla):
            result.append(Screening(
                cine="Arthaus", title=title, fecha=fecha, hora=hora,
                ticket_url=ticket, director=director, duration=duration, ciclo=ciclo,
            ))
    return result


def _arthaus_evento_es_cine(ev: dict) -> bool:
    """Sólo los eventos que son de cine y de nada más: la Noche de los Museos o
    las vacaciones de invierno también llevan la categoría Cine, junto con
    todas las demás."""
    cats = [c[len("mec_category-"):] for c in ev.get("class_list") or []
            if isinstance(c, str) and c.startswith("mec_category-")]
    return "cine" in cats and all(c.startswith("cine") for c in cats)


def _parse_arthaus_evento(ev: dict, today: date, cutoff: date) -> list[Screening]:
    """Funciones de un evento de cine de la agenda. Hay dos formas:

      · Programa — el evento es un ciclo o un festival y cada función lleva la
        fecha arriba del título (ver _arthaus_programa). El nombre del evento
        es el ciclo ("2001: ODISEA DE LA CRISIS").
      · Película — el evento es la película, con UN solo "dir." y sus fechas
        en líneas que arrancan con la fecha:
            dir. Facundo Bartucci
            domingo 6, jueves 10 y 17 de diciembre · 20 H

    Lo que no tiene ninguna de las dos formas no sale: en la categoría Cine
    también cayó una fiesta ("SÉPTIMO | Noche #3 Varese On Demand"), que no
    tiene director ni una fecha con una película abajo, y los formatos viejos
    de varias películas (las jornadas de festival, Caligari Autores) se dejan
    para /cine/ antes que adivinarlos.
    """
    soup = BeautifulSoup((ev.get("content") or {}).get("rendered") or "", "html.parser")
    hrefs = [a["href"] for a in soup.find_all("a", href=True)
             if _ARTHAUS_LINK_RE.match(a.get_text(" ", strip=True))]
    lineas = [l for l in _inner_text(soup).split("\n") if l]
    link = ev.get("link") or ARTHAUS_CINE_URL
    try:
        ancla: Optional[date] = date.fromisoformat(str(ev.get("date") or "")[:10])
    except ValueError:
        ancla = None

    titulo_ev = BeautifulSoup((ev.get("title") or {}).get("rendered") or "",
                              "html.parser").get_text(" ", strip=True)
    titulo = _ARTHAUS_ESTRENO_RE.sub("", _ARTHAUS_ROTULO_CINE_RE.sub("", titulo_ev)).strip()
    ciclo = ""
    # "CICLO: CINE EN ASAMBLEA. Por el dinero", "¡CINE FRI – Una película
    # gratis por mes! Tiempo de pagar": el ciclo adelante, la película después.
    mc = _ARTHAUS_CICLO_TITULO_RE.match(titulo) or re.match(r"^¡([^!]+)!\s+(.+)$", titulo)
    if mc:
        ciclo, titulo = mc.group(1).strip(), mc.group(2).strip()

    programa = _arthaus_programa(lineas, hrefs, ciclo or titulo, today, cutoff, link, ancla)
    if programa is not None:
        return programa

    directores = {_arthaus_director(_ARTHAUS_DIR_RE.match(l).group(1))
                  for l in lineas if _ARTHAUS_DIR_RE.match(l)}
    if len(directores) != 1 or not titulo or _ARTHAUS_NO_PELICULA_RE.match(titulo):
        return []
    director, duration = directores.pop(), None
    ticket = hrefs[0] if hrefs else link
    funcs: set[tuple[str, str]] = set()
    for l in lineas:
        mdur = _ARTHAUS_DUR_RE.search(l)
        if mdur and duration is None:
            duration = int(mdur.group(1))
        l = _ARTHAUS_VINETA_RE.sub("", l)
        if _ARTHAUS_DATE_RE.match(l):
            funcs.update(_arthaus_fechas(l, today, cutoff, ancla))
    return [Screening(cine="Arthaus", title=titulo, fecha=fecha, hora=hora,
                      ticket_url=ticket, director=director, duration=duration,
                      ciclo=ciclo)
            for fecha, hora in sorted(funcs)]


def _arthaus_eventos(eventos: list, today: date, cutoff: date) -> list[Screening]:
    """Las funciones de cine de la respuesta de la API de eventos, una por
    fecha y hora (la sala es una sola; gana el evento más nuevo)."""
    result: list[Screening] = []
    vistas: set[tuple[str, str]] = set()
    for ev in eventos:
        if not isinstance(ev, dict) or not _arthaus_evento_es_cine(ev):
            continue
        for s in _parse_arthaus_evento(ev, today, cutoff):
            if (s.fecha, s.hora) not in vistas:
                vistas.add((s.fecha, s.hora))
                result.append(s)
    return result


def _arthaus_unir(cine: list[Screening], agenda: list[Screening]) -> list[Screening]:
    """/cine/ más lo que sólo está en la agenda.

    /cine/ manda: una función de la agenda que cae en el mismo horario que una
    de /cine/, o que es la misma película el mismo día (le cambiaron la hora
    en un lado y no en el otro), no se agrega; a lo sumo le presta a la de
    /cine/ el ciclo, el director o la duración que le falten. Tampoco alcanza
    con que /cine/ ya tenga el mes: lo actualizan de a partes, y la noche del
    30/11/2026 tenía la Semana de Cine Latinoamericano pero no Recen por mí
    ni el ciclo 2001, que ya estaban en la agenda.
    """
    result = list(cine)
    for s in agenda:
        par = next((i for i, c in enumerate(result)
                    if c.fecha == s.fecha and (c.hora == s.hora
                                               or titulo_norm(c.title) == titulo_norm(s.title))),
                   None)
        if par is None:
            result.append(s)
            continue
        c = result[par]
        result[par] = replace(c, ciclo=c.ciclo or s.ciclo, director=c.director or s.director,
                              duration=c.duration or s.duration)
    return result


def scrape_arthaus(semanas: int = 3) -> list[Screening]:
    """Scrapea arthaus.ar/cine/ — la programación de cine del mes.

    Antes leía /agenda/ buscando tarjetas con "VER DETALLE". Esa agenda dejó de
    listar cine (hoy no devuelve ni un link /agenda/<slug>/), así que la sala
    venía con 3 funciones sueltas mientras la web publicaba diez películas.
    /cine/ las tiene todas, en HTML servido: sin playwright y sin abrir un
    detalle por película.

    Se recorre sección por sección (las de Elementor) porque ahí está la única
    señal confiable de a qué ciclo pertenece cada película. Hay dos formas:

      · Carátula de ciclo — una sección con el nombre del ciclo y la línea
        "Ciclo de cine", sin ninguna ficha. El ciclo se aplica a la sección
        SIGUIENTE, que es la que trae sus películas ("Quizás, quizás, quizás"
        y sus tres films).
      · Ciclo de una sola película — el nombre del ciclo y la película comparten
        sección, y se reconocen porque quedan DOS encabezados antes del "Dir."
        en vez de uno ("Cine Fri: la película gratuita del mes" → "1982").

    Antes esto se resolvía por texto plano y el nombre del ciclo terminaba
    publicado como si fuera una película.

    Los meses que /cine/ todavía no tiene salen de la agenda (los eventos de
    la categoría Cine, por la API de WordPress): ver _arthaus_unir.
    """
    today = date.today()
    # Arthaus reparte cada película en 2 funciones separadas por semanas
    # (p.ej. sábados 8 y 29), así que la ventana va más ancha que la global.
    cutoff = today + timedelta(weeks=max(semanas, 6))

    try:
        eventos = json.loads(fetch_bytes(ARTHAUS_EVENTOS_API).decode("utf-8", errors="replace"))
        agenda = _arthaus_eventos(eventos if isinstance(eventos, list) else [], today, cutoff)
    except Exception as e:
        print(f"[arthaus: la agenda no contestó — {e}]", end=" ", flush=True)
        agenda = []

    try:
        soup = fetch_html(ARTHAUS_CINE_URL)
    except Exception as e:
        print(f"[arthaus: /cine/ no carga — {e}]", end=" ", flush=True)
        return agenda

    result: list[Screening] = []
    ciclo_pendiente = ""

    for sec in soup.find_all("section", class_="elementor-top-section"):
        hrefs = [a["href"] for a in sec.find_all("a", href=True)
                 if _ARTHAUS_LINK_RE.match(a.get_text(" ", strip=True))]
        lineas = [l for l in _inner_text(sec).split("\n") if l]
        if not lineas:
            continue

        # Fecha arriba del título (diciembre de 2026): puede no tener ningún
        # "Dir." (el ciclo 2001 no lo trae), así que va antes del filtro de abajo.
        programa = _arthaus_programa(lineas, hrefs, ciclo_pendiente, today, cutoff)
        if programa is not None:
            ciclo_pendiente = ""
            result += programa
            continue

        # Una sección tiene funciones si trae fichas ("Dir. NOMBRE") o si es una
        # jornada de festival: una fecha arriba de todo y funciones con su hora.
        hay_fichas = any(_ARTHAUS_DIR_RE.match(l) for l in lineas)
        hay_jornada = any(
            _ARTHAUS_DATE_RE.search(l)
            and any(_arthaus_hora(p) for p in lineas[j + 1:])
            for j, l in enumerate(lineas))
        if not hay_fichas and not hay_jornada:
            if any(l.lower() == "ciclo de cine" for l in lineas):
                ciclo_pendiente = lineas[0].strip()
            continue

        # El ciclo pendiente vale para esta sección y se consume acá.
        ciclo_seccion, ciclo_pendiente = ciclo_pendiente, ""
        result += _parse_arthaus_seccion(lineas, hrefs, ciclo_seccion, today, cutoff)

    return _arthaus_unir(result, agenda)


# ---------------------------------------------------------------------------
# Centro Cultural 25 de Mayo — cc25.org/cine (Cine Urquiza, Villa Urquiza)
# WordPress: /cine/ lista cards con "Ver detalle" → /eventos/<slug>/ con
# FECHA / HORA / CATEGORÍA (Cine) + director/año/duración. Igual que Arthaus.
# ---------------------------------------------------------------------------

CC25_CINE_URL = "https://cc25.org/cine/"
_CC25_MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}


def _parse_cc25_detail(h1: str, body: str, url: str,
                       today: date, cutoff: date) -> list[Screening]:
    """Parsea una página /eventos/ de cc25.org. Sólo si CATEGORÍA incluye 'cine'."""
    flat = re.sub(r"[ \t]+", " ", body or "")
    low = flat.lower()
    mcat = re.search(r"categor[ií]a\s*(.{0,40})", low, re.DOTALL)
    if not (mcat and "cine" in mcat.group(1)):
        return []
    mf = re.search(r"fecha\s+(\d{1,2})\s+([a-záéíóú]{3})[a-záéíóú.]*\s+(\d{4})", low)
    if not mf:
        return []
    day, mon, yr = int(mf.group(1)), _CC25_MONTHS.get(mf.group(2)), int(mf.group(3))
    if not mon:
        return []
    mh = re.search(r"hora\s+(\d{1,2}:\d{2})", low)
    hora = mh.group(1) if mh else "20:00"

    h1 = (h1 or "").strip()
    # Director: CC25 lo pone en el H1 como "Título – de Director" (limpio);
    # fallback al cuerpo "dirigido por ...".
    director = ""
    # El "de …" corta en el siguiente guión largo: el H1 encadena subtítulos
    # ("LA IMAGEN SANTA – de Pablo Montllau – Homenaje. 30 años del
    # fallecimiento de Gilda") y hasta acá el director se llevaba puesto todo
    # lo que venía después. Los guiones ASCII no cortan: se los comen los
    # nombres compuestos (Jean-Pierre).
    md2 = re.search(r"[–—-]\s*de\s+([^–—\n]+?)\s*(?:[–—]|$)", h1, re.IGNORECASE)
    if md2:
        director = md2.group(1).strip()
    else:
        md = re.search(r"dirigid[oa]\s+por\s+([^,\n.]+?)(?:\s+y\s+(?:protagoniz|producid)|\s*[,.]|$)",
                       flat, re.IGNORECASE)
        if md:
            director = md.group(1).strip()
    title = re.sub(r"\s*[–-]\s*de\s+.*$", "", h1, flags=re.IGNORECASE).strip()
    if director:
        title = re.sub(r"\s*[–-]?\s*de\s+" + re.escape(director) + r"\s*$", "", title,
                       flags=re.IGNORECASE).strip()
    if not title:
        return []

    film_year: Optional[int] = None
    country = ""
    my = re.search(r"\b([A-ZÁÉÍÓÚ][a-záéíóúñ]+(?:\s*/\s*[A-ZÁÉÍÓÚ][a-záéíóúñ]+)?)\s*,\s*((?:19|20)\d{2})\b", flat)
    if my:
        country, film_year = my.group(1).strip(), int(my.group(2))
    else:
        ym = re.search(r"\b((?:19|20)\d{2})\b", flat)
        if ym:
            film_year = int(ym.group(1))
    mdur = re.search(r"duraci[óo]n:?\s*(\d{1,3})", low)
    duration = int(mdur.group(1)) if mdur else None

    try:
        d = date(yr, mon, day)
    except ValueError:
        return []
    if not (today <= d <= cutoff):
        return []
    return [Screening(
        cine="Centro Cultural 25 de Mayo", title=title,
        fecha=d.isoformat(), hora=hora, ticket_url=url,
        director=director, country=country, year=film_year, duration=duration,
    )]


def _inner_text(soup) -> str:
    """Equivalente a document.body.innerText sobre HTML servido: un salto de
    línea por nodo y sin el contenido de script/style/noscript, que get_text()
    incluiría y ensuciaría los regex de fecha/hora."""
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    lines = (re.sub(r"[ \t]+", " ", l).strip() for l in soup.get_text("\n").splitlines())
    return "\n".join(l for l in lines if l)


def scrape_cc25(semanas: int = 3) -> list[Screening]:
    """Scrapea cc25.org/cine: junta los links de eventos (/eventos/) y entra a
    cada uno a sacar fecha/hora/título/director (filtrando CATEGORÍA = Cine).

    Sin playwright: el HTML servido ya trae la listing completa y las fichas de
    cada evento. Con browser el scrape venía devolviendo 0 desde mediados de
    julio (el goto se colgaba en el runner sobre una página de ~460 KB), y
    encima el parser andaba perfecto — se perdían las funciones por el
    transporte, no por el parseo.

    Ojo: /cine/ mezcla eventos vigentes con un archivo de funciones viejas
    (marcadas "¡Caducado!"). El filtro por ventana de fechas ya las descarta.
    """
    today = date.today()
    cutoff = today + timedelta(weeks=max(semanas, 6))
    try:
        listing = fetch_html(CC25_CINE_URL)
    except Exception as e:
        print(f"[cc25: listing no carga — {e}]", end=" ", flush=True)
        return []

    links: list[str] = []
    for a in listing.find_all("a", href=re.compile(r"/eventos/")):
        u = a["href"]
        if not u.startswith("http"):
            u = "https://cc25.org" + ("" if u.startswith("/") else "/") + u
        u = u.split("?")[0].split("#")[0]
        if u not in links:
            links.append(u)
    if not links:
        print("[cc25: 0 links de evento en la listing]", end=" ", flush=True)

    result: list[Screening] = []
    for url in links[:40]:
        try:
            soup = fetch_html(url)
        except Exception:
            continue
        h1 = soup.find("h1")
        result.extend(_parse_cc25_detail(
            h1.get_text(" ", strip=True) if h1 else "",
            _inner_text(soup), url, today, cutoff))
    return result


# ---------------------------------------------------------------------------
# Sala Lúcida — portal.salalucida.org
# La sala no publica cartelera en una web propia: la programación vive en su
# ticketera, un portal de EventoSimple servido entero desde el servidor. No
# hace falta navegador. La home lista una tarjeta por función —cada fecha es un
# evento aparte, con su /eventos/<slug>-e<id>— y la ficha trae fecha, hora y
# una descripción en HTML con el ciclo, la película y el "Dir: Fulana (NN min)".
#
# Dos cosas que el parser tiene que respetar:
#
#   · El portal NO es sólo cine. Entre las funciones hay ciclos de charlas
#     ("Detrás de la primicia", que en vez de dirección declara "Autor:") y
#     música. Lo que distingue una película del resto es la línea de dirección,
#     así que un evento sin "Dir:" no entra. El filtro es por lo que la ficha
#     afirma, no por una lista de títulos que envejece.
#
#   · Algunas funciones son programas de cortos: la misma ficha lista varios
#     "TÍTULO Dir: Fulana (7:00 min)". Sale una fila por corto, igual que los
#     programas dobles del CCK — un título compuesto no matchea contra nada
#     (ni Letterboxd ni TMDb) y termina publicado sin ficha.
# ---------------------------------------------------------------------------

LUCIDA_CINE = "Sala Lúcida"
LUCIDA_BASE = "https://portal.salalucida.org"

# "2.SEP.2026 20:00hs"
_LUCIDA_FECHA_RE = re.compile(
    r"(\d{1,2})\.([A-Za-zÁÉÍÓÚáéíóú]{3,10})\.((?:19|20)\d{2})"
    r"(?:\s+(\d{1,2}):(\d{2}))?")

# "Dir: Fulano (65 min)". El sitio escribe siempre "Dir:", pero las variantes
# salen gratis y no abren la puerta a falsos positivos.
_LUCIDA_DIR_RE = re.compile(
    r"\bDir(?:ecci[óo]n|ector[ae]?s?)?\s*[:.]\s*(.+)$", re.IGNORECASE)

# "(65 min)", y en los cortos "(16:36 min)", que es mm:ss — nos quedamos con
# los minutos.
_LUCIDA_DUR_RE = re.compile(r"\(\s*(\d{1,3})(?::\d{2})?\s*(?:min|')", re.IGNORECASE)
_LUCIDA_ANIO_RE = re.compile(r"\(((?:19|20)\d{2})\)")

# La ficha en una línea, después de "Dir.:": "Konstanze Binder, Lilly Grote,
# Ulrike Herdin y Julia Kunert. Alemania, 1991, 86 min." El país no lleva
# puntos, así un director con iniciales ("F. W. Murnau. Alemania, 1927") no
# se corta en la primera.
_LUCIDA_FICHA_RE = re.compile(
    r"^(?P<dir>.+?)\.\s+(?P<pais>[A-ZÁÉÍÓÚÑ][^\d.]*?),\s*(?P<anio>(?:19|20)\d{2})"
    r"(?:,\s*(?P<dur>\d{1,3})\s*min)?")

# "BERLÍN, ESTACIÓN DE FRIEDRICHSTRASSE 1990 (Berlin, Bahnhof Friedrichstraße
# 1990)": el título en mayúsculas y el original entre paréntesis, en su caja.
# Sólo así se separa: "Videofilia (y otros síndromes virales)" es un título
# con paréntesis, no un original.
_LUCIDA_ORIGINAL_RE = re.compile(r"^(?P<titulo>[^()]*[A-ZÁÉÍÓÚÑ][^()]*?)\s*\((?P<orig>[A-ZÁÉÍÓÚÑ][^()]+)\)$")

# Encabezados que rotulan la sección y no nombran ninguna película.
_LUCIDA_ROTULOS = {"cine", "estrenos", "descripcion", "sinopsis", "ciclo",
                   "programa", "funcion", "funciones"}

# Los ciclos, escritos como se escriben. La sala los titula en mayúsculas y sin
# tildes ("GALERIA NOCTURNA", "TRASNOCHE LUCIDA"); _title_case_ciclo le saca el
# grito, pero un acento que la fuente no trae no hay función que lo reponga, y
# en la cartelera no hay un solo ciclo sin tildar.
#
# Va palabra por palabra y no por nombre completo: la primera versión de esto
# mapeaba "trasnoche lucida" entero y duró un día — la sala renombró el ciclo a
# "Noche Lucida" y volvió a salir sin tilde. Las palabras, en cambio, son
# siempre las mismas: la sala se llama Lúcida y bautiza sus ciclos con eso.
# Cualquier "Medianoche Lúcida" que inventen mañana ya entra sola.
#
# Se compara sin acentos, así que una palabra que la sala escriba bien pasa
# igual. Y lo que no esté acá pasa tal cual: la lista corrige, nunca filtra.
_LUCIDA_PALABRAS = {
    "lucida": "Lúcida", "lucidas": "Lúcidas",
    "galeria": "Galería", "galerias": "Galerías",
}


def _lucida_tildar(ciclo: str) -> str:
    """Repone los acentos que la sala se come al escribir en mayúsculas."""
    out = []
    for palabra in ciclo.split(" "):
        buena = _LUCIDA_PALABRAS.get(_sin_acentos(palabra).lower())
        if not buena:
            out.append(palabra)
        elif palabra[:1].islower():
            out.append(buena[:1].lower() + buena[1:])
        else:
            out.append(buena)
    return " ".join(out)


def _lucida_texto(nodo) -> str:
    """Texto de un nodo, con los &nbsp; que deja el editor pasados a espacio."""
    return re.sub(r"\s+", " ", nodo.get_text(" ", strip=True).replace("\xa0", " ")).strip()


def _lucida_norm(s: str) -> str:
    """Clave para comparar títulos: sin acentos, sin puntuación, en minúscula."""
    return re.sub(r"[^a-z0-9]+", " ", _sin_acentos(s or "").lower()).strip()


def _lucida_fecha_hora(texto: str) -> "tuple[Optional[date], str]":
    """"2.SEP.2026 20:00hs" → (date(2026, 9, 2), "20:00")."""
    m = _LUCIDA_FECHA_RE.search(texto or "")
    if not m:
        return None, ""
    tok = m.group(2).lower()
    # "set" por "septiembre" no está en MESES_ES y el portal podría usarlo.
    mes = MESES_ES.get(tok) or MESES_ES.get(tok[:3]) or (9 if tok.startswith("set") else None)
    if not mes:
        return None, ""
    try:
        d = date(int(m.group(3)), mes, int(m.group(1)))
    except ValueError:
        return None, ""
    hora = f"{int(m.group(4)):02d}:{m.group(5)}" if m.group(4) else ""
    return d, hora


def _lucida_limpiar_titulo(t: str) -> str:
    """Saca del encabezado los paréntesis de ficha: "(1984)", "(73 min)"."""
    t = re.sub(r"\(\s*(?:19|20)\d{2}\s*\)", " ", t)
    t = re.sub(r"\([^()]*\bmin\b[^()]*\)", " ", t, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", t).strip(" .,;:–—-·")


def _lucida_es_encabezado_de_peli(tag: str, texto: str) -> bool:
    """¿Este encabezado nombra una película, o es el copete del ciclo?

    Los copetes son frases —terminan en punto y son largos—; los títulos, no.
    Sin esta distinción, una función cuyo encabezado de película falte se
    publicaría con el eslogan del ciclo de título.
    """
    if tag not in ("h1", "h2", "h3", "h4", "h5", "h6"):
        return False
    if _lucida_norm(texto) in _LUCIDA_ROTULOS:
        return False
    if _LUCIDA_DIR_RE.search(texto):
        return False
    return len(texto) <= 90 and not texto.endswith(".")


def _lucida_peliculas(desc, titulos_evento: list[str]) -> list[dict]:
    """Las películas que declara la descripción de una ficha.

    Una fila por película: las funciones sueltas traen una y los programas de
    cortos, todas las que listan. La línea de dirección es la que manda —cada
    "Dir:" es una película—, y el título sale de la misma línea (los cortos se
    escriben "TÍTULO Dir: Fulana (7:00 min)") o, si no está ahí, del encabezado
    más cercano hacia arriba.
    """
    lineas: list[tuple[str, str]] = []
    for nodo in desc.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li"]):
        t = _lucida_texto(nodo)
        if t:
            lineas.append((nodo.name, t))

    pelis: list[dict] = []
    for i, (_tag, texto) in enumerate(lineas):
        m = _LUCIDA_DIR_RE.search(texto)
        if not m:
            continue

        # El director llega hasta el paréntesis de la duración: lo que sigue en
        # la misma línea es la sinopsis (así se escriben los cortos).
        director = re.split(r"[(•]", m.group(1))[0].strip(" .,;:–—-·")
        pais = anio_ficha = dur_ficha = None
        fm = _LUCIDA_FICHA_RE.match(m.group(1).strip())
        if fm:
            director = fm.group("dir").strip(" .,;:–—-·")
            pais = fm.group("pais").strip()
            anio_ficha = int(fm.group("anio"))
            dur_ficha = int(fm.group("dur")) if fm.group("dur") else None
        else:
            # Las fichas del festival de arquitectura (FICAD, noviembre de 2026)
            # van con guiones: "Dir: Teresa Eça y Pedro Gorski - Brasil - 82 min
            # - 2026". Sin esto todo eso quedaba de director.
            partes = [x.strip(" .,;:") for x in re.split(r"\s+[-–—]\s+", m.group(1).strip())]
            if len(partes) >= 3:
                resto = {"pais": None, "anio": None, "dur": None}
                for x in partes[1:]:
                    if re.fullmatch(r"(?:19|20)\d{2}", x) and not resto["anio"]:
                        resto["anio"] = int(x)
                    elif re.fullmatch(r"(\d{1,3})\s*(?:min|')\.?", x, re.IGNORECASE) and not resto["dur"]:
                        resto["dur"] = int(re.match(r"\d+", x).group())
                    elif (re.fullmatch(r"[A-ZÁÉÍÓÚÑ][^\d]{2,60}", x) and not resto["pais"]
                          # Un país, no un género ni una frase de la sinopsis.
                          and all(len(y.split()) <= 3 for y in re.split(r",|/|\s+y\s+", x))
                          and not re.search(r"(?i)\b(?:documental|ficci[oó]n|animaci[oó]n|"
                                            r"experimental|drama|comedia|thriller|"
                                            r"cortometraje|largometraje)\b", x)):
                        resto["pais"] = x
                    else:
                        resto = None
                        break
                if resto and (resto["anio"] or resto["dur"]):
                    director = partes[0].strip(" .,;:–—-·")
                    pais, anio_ficha, dur_ficha = resto["pais"], resto["anio"], resto["dur"]
        if len(director) > 80:      # es una frase, no un nombre
            director = ""

        titulo = _lucida_limpiar_titulo(texto[:m.start()])
        contexto = texto
        if not titulo:
            for tag_prev, texto_prev in reversed(lineas[:i]):
                if _lucida_es_encabezado_de_peli(tag_prev, texto_prev):
                    titulo = _lucida_limpiar_titulo(texto_prev)
                    contexto = f"{texto_prev} {texto}"
                    break
        if not titulo:
            continue

        original = ""
        om = _LUCIDA_ORIGINAL_RE.match(titulo)
        if om and om.group("titulo") == om.group("titulo").upper():
            titulo, original = om.group("titulo").strip(" .,;:–—-·"), om.group("orig").strip()

        # El h2 del evento trae el título con la tipografía cuidada ("Una
        # canción para mi tierra"); la descripción lo repite en mayúsculas y a
        # veces sin tildes. Cuando son la misma película gana el h2, porque el
        # acento decide el match contra TMDb y Letterboxd.
        for variante in titulos_evento:
            if variante and _lucida_norm(variante) == _lucida_norm(titulo):
                titulo = variante
                break

        dur = _LUCIDA_DUR_RE.search(contexto)
        anio = _LUCIDA_ANIO_RE.search(contexto)
        pelis.append({
            "title": titulo,
            "director": director,
            "duration": int(dur.group(1)) if dur else dur_ficha,
            "year": int(anio.group(1)) if anio else anio_ficha,
            "country": pais or "",
            "original_title": original,
        })
    return pelis


def _lucida_parse_evento(soup, url: str, today: date, cutoff: date) -> list[Screening]:
    """Una ficha de /eventos/ → sus funciones. Vacío si no es cine."""
    art = soup.select_one("main article")
    if not art:
        return []
    h2 = art.find("h2")
    titulo_evento = _lucida_texto(h2) if h2 else ""
    fecha_nodo = art.select_one(".fecha h4")
    d, hora = _lucida_fecha_hora(_lucida_texto(fecha_nodo) if fecha_nodo else "")
    if not d or not (today <= d <= cutoff):
        return []

    desc = soup.select_one(".e-evento.descripcion")
    if not desc:
        return []

    # "GALERIA NOCTURNA: Si muero antes de despertar" → el prefijo es el ciclo,
    # no parte del título. Se prueban las dos formas contra la descripción.
    variantes = [titulo_evento]
    if ":" in titulo_evento:
        resto = titulo_evento.split(":", 1)[1].strip()
        if resto:
            variantes.append(resto)

    # El ciclo es el primer encabezado de la descripción cuando no es el rótulo
    # "CINE" ni el título de la película. La comparación va contra el título ya
    # limpio: el encabezado suele traer la ficha pegada ("SUERTE JOSEFA (2025)")
    # y sin sacarla no coincide con el nombre del evento, así que el título de
    # la película terminaba publicado como si fuera un ciclo.
    ciclo = ""
    for nodo in desc.find_all(["h2", "h3"]):
        t = _lucida_texto(nodo)
        if not t or _lucida_norm(t) in _LUCIDA_ROTULOS:
            continue
        limpio = _lucida_norm(_lucida_limpiar_titulo(t))
        if limpio not in {_lucida_norm(v) for v in variantes}:
            ciclo = _title_case_ciclo(t) if t.isupper() else t
            ciclo = _lucida_tildar(ciclo)
        break

    pelis = _lucida_peliculas(desc, variantes)
    # En un programa de cortos el nombre del evento no es ninguna de las
    # películas: es el programa que las junta, y como ciclo es lo único que
    # después las muestra juntas en la cartelera.
    if len(pelis) > 1 and not ciclo:
        ciclo = titulo_evento

    return [Screening(
        cine=LUCIDA_CINE, title=p["title"], fecha=d.isoformat(),
        hora=hora or "20:00", ticket_url=url, ciclo=ciclo,
        director=p["director"], year=p["year"], duration=p["duration"],
        country=p["country"], original_title=p["original_title"],
    ) for p in pelis]


def scrape_sala_lucida(semanas: int = 9) -> list[Screening]:
    """Scrapea portal.salalucida.org: junta los links de /eventos/ de la home y
    entra a cada ficha.

    La home lista sólo lo que está por venir, así que no hay archivo viejo que
    filtrar; la ventana de fechas está igual porque un evento sin fecha
    parseable no tiene por qué entrar a la cartelera.
    """
    today = date.today()
    cutoff = today + timedelta(weeks=max(semanas, 6))
    try:
        listing = fetch_html(LUCIDA_BASE + "/")
    except Exception as e:
        print(f"[lucida: listing no carga — {e}]", end=" ", flush=True)
        return []

    links: list[str] = []
    for a in listing.find_all("a", href=re.compile(r"/eventos/")):
        u = a["href"]
        if not u.startswith("http"):
            u = LUCIDA_BASE + ("" if u.startswith("/") else "/") + u
        u = u.split("?")[0].split("#")[0]
        if u not in links:
            links.append(u)
    if not links:
        print("[lucida: 0 links de evento en la home]", end=" ", flush=True)

    result: list[Screening] = []
    for url in links[:60]:
        try:
            soup = fetch_html(url)
        except Exception:
            continue
        result.extend(_lucida_parse_evento(soup, url, today, cutoff))
    return result


# ---------------------------------------------------------------------------
# Centro Cultural Borges — centroculturalborges.gob.ar
# Consume la API pública del sitio eliminando la necesidad de automatizar el
# navegador. Combina los datos de la cartelera general con los detalles de
# cada evento para estructurar películas, directores, fechas y horarios.
# ---------------------------------------------------------------------------

BORGES_API_LIST = "https://centroculturalborges.gob.ar/api/public/eventos-destacados?disciplina=cine"
BORGES_API_DETAIL = "https://centroculturalborges.gob.ar/api/public/evento-detalle?id="

_BORGES_MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}
_BORGES_WD = {"lun": 0, "mar": 1, "mie": 2, "jue": 3, "vie": 4, "sab": 5, "dom": 6}
_BORGES_ACCENTS = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")

_BORGES_DATE_RE = re.compile(
    r"\b(\d{1,2})\s+(ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)[a-z]*\.?\s+(20\d{2})\b",
    re.IGNORECASE,
)
_BORGES_RANGE_RE = re.compile(
    r"\bde\s+(lun|mar|mi[ée]|jue|vie|s[áa]b|dom)\w*\s+a\s+(lun|mar|mi[ée]|jue|vie|s[áa]b|dom)\w*",
    re.IGNORECASE,
)

def _borges_wd(tok: str) -> Optional[int]:
    return _BORGES_WD.get(tok.translate(_BORGES_ACCENTS).lower()[:3])

def _borges_dates_from_label(label: str, today: date, cutoff: date) -> list[date]:
    """Convierte el encabezado de fecha de la API en fechas concretas."""
    out: list[date] = []
    m = _BORGES_DATE_RE.search(label)
    if m:
        mon = _BORGES_MONTHS.get(m.group(2).lower()[:3])
        if mon:
            try:
                d = date(int(m.group(3)), mon, int(m.group(1)))
                if today <= d <= cutoff:
                    out.append(d)
            except ValueError:
                pass
        return out
    mr = _BORGES_RANGE_RE.search(label)
    if mr:
        a, b = _borges_wd(mr.group(1)), _borges_wd(mr.group(2))
        if a is None or b is None:
            return out
        wanted, i = set(), a
        for _ in range(7):
            wanted.add(i)
            if i == b:
                break
            i = (i + 1) % 7
        rng_cut = min(cutoff, today + timedelta(days=8))
        d = today
        while d <= rng_cut:
            if d.weekday() in wanted:
                out.append(d)
            d += timedelta(days=1)
    return out

def _borges_http_json(url: str, browser_headers: bool = True, timeout: int = 45):
    """GET + parseo JSON. Con headers de navegador para el intento directo, o
    mínimos cuando va por el servicio de scraping (que pone los suyos)."""
    headers = {"Accept": "application/json, text/plain, */*"}
    if browser_headers:
        headers.update({
            "User-Agent": ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) "
                           "AppleWebKit/605.1.15 (KHTML, like Gecko) "
                           "Version/18.5 Mobile/15E148 Safari/604.1"),
            "Accept-Language": "es-AR,es;q=0.9,en;q=0.7",
            "Referer": "https://centroculturalborges.gob.ar/disciplinas?d=cine",
            "sec-ch-ua": '"Google Chrome";v="149", "Chromium";v="149", "Not)A;Brand";v="24"',
            "sec-ch-ua-mobile": "?1",
            "sec-ch-ua-platform": '"iOS"',
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
        })
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        crudo = r.read()
        _anotar_costo_proxy(r)      # sólo las respuestas del proxy traen el header
    return json.loads(crudo.decode("utf-8", errors="replace"))


def fetch_borges_json(url: str, *, critical: bool = True,
                      context: str = "") -> Optional[dict | list]:
    """Trae un JSON de la API del Borges. Primero prueba directo (headers de
    navegador). Si Cloudflare bloquea la IP del runner, reintenta a través de un
    servicio de scraping con IPs residenciales — sólo si está configurado el
    secret SCRAPER_KEY. Si todo falla, devuelve None (Borges queda vacío
    sin romper el resto del scrapeo).

    `critical` controla el logueo, no el comportamiento:
      · listado  → crítico: si falla, Borges queda en 0 → se loguea como error.
      · detalle  → NO crítico: la función igual se arma con los datos del
                   listado, así que su fallo es silencioso (el llamador lo
                   resume al final). Antes se imprimía un "[Borges API Error]"
                   por cada detalle caído y hacía parecer roto un scrape sano.
    `context` es la etiqueta legible del recurso ("el listado de cine")."""
    try:
        return _borges_http_json(url, browser_headers=True)
    except Exception as direct_err:
        proxy = _scraper_proxy_url(url)
        if not proxy:
            if critical:
                print(f"  · ❌ [Borges] No se pudo traer {context or 'el recurso'}: "
                      f"{direct_err} (configurá SCRAPER_KEY para un proxy residencial)")
            return None
        # El servicio de scraping (residencial + anti-Cloudflare) suele tardar
        # 60-90s en resolver el challenge de CF: timeout amplio + un reintento
        # (a veces la 1ra pasada falla transitoriamente).
        # Igual que fetch_html_cf: primero el escalón barato (datacenter, 1
        # crédito) y recién si no alcanza el residencial (10), que es el que
        # resuelve el challenge. El residencial va dos veces porque a veces la
        # primera pasada falla sola.
        proxy_err: Optional[Exception] = None
        for barato in (True, False, False):
            try:
                return _borges_http_json(_scraper_proxy_url(url, "", barato) or proxy,
                                         browser_headers=False, timeout=120)
            except Exception as e:
                proxy_err = e
                if _credencial_del_proxy_caida(e):
                    break      # no es transitorio: reintentar sólo quema tiempo
        if critical:
            print(f"  · ❌ [Borges] No se pudo traer {context or 'el recurso'} "
                  f"(directo: {direct_err}; proxy: {proxy_err})"
                  f"{_pista_credencial(proxy_err)}")
        return None

def _borges_times_from_rep(rep: str, sig_hora: str) -> list[str]:
    """Horarios de un evento desde fechasRepeticiones — SÓLO la parte a la
    derecha del guión (p.ej. '15, 17 y 19 h' o '14:50, 16:20, 17:50, 19:20 h').
    NO se parsea la descripción larga porque ahí las duraciones de los cortos
    ('(00:08:00)') se colarían como horarios falsos. Fallback: horarioSiguiente."""
    tail = re.split(r"\s*[-–—]\s*", rep or "", maxsplit=1)
    tail = tail[1] if len(tail) > 1 else ""
    times: list[str] = []
    for hh, mm in re.findall(r"(\d{1,2})(?::(\d{2}))?", tail):
        if 0 <= int(hh) <= 23:
            times.append(f"{int(hh):02d}:{mm or '00'}")
    if not times and sig_hora:
        m = re.match(r"(\d{1,2}):(\d{2})", sig_hora)
        if m:
            times.append(f"{int(m.group(1)):02d}:{m.group(2)}")
    return list(dict.fromkeys(times))


def _borges_dates_from_rep(rep: str, display: str, sig_iso: str,
                           today: date, cutoff: date) -> list[date]:
    """Fechas de un evento, por prioridad:
      1) día(s)+mes explícitos en fechasRepeticiones ('Mie 1 / 8 / 15 jul …') →
         captura festivales con varias fechas.
      2) fechaDisplay ('01 JUL 2026' puntual o 'DE MIE A DOM' rango semanal).
      3) fechaSiguienteRepeticion (ISO)."""
    left = re.split(r"\s*[-–—]\s*", rep or "", maxsplit=1)[0]
    mm = re.search(r"(ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)", left, re.IGNORECASE)
    days = [int(x) for x in re.findall(r"\b(\d{1,2})\b", left)]
    if mm and days:
        mon = _BORGES_MONTHS.get(mm.group(1).lower()[:3])
        ym = re.search(r"(20\d{2})", display or "")
        yr = int(ym.group(1)) if ym else today.year + (1 if mon and mon < today.month else 0)
        out = []
        for d in days:
            try:
                dt = date(yr, mon, d)
            except (ValueError, TypeError):
                continue
            if today <= dt <= cutoff:
                out.append(dt)
        if out:
            return out
    lab = _borges_dates_from_label(display or "", today, cutoff)
    if lab:
        return lab
    if sig_iso:
        try:
            d = date.fromisoformat(sig_iso[:10])
            if today <= d <= cutoff:
                return [d]
        except ValueError:
            pass
    return []


# Un tramo de fechasRepeticiones con sus propios horarios: "Mie 28 oct - 19 y
# 20 h", "Mie 1 / 8 / 15 jul - 19 h", "Sab 31 oct - 15, 16, 17 y 18 h".
# Los festivales traen varios tramos, uno por renglón ("Mie 28 oct - 19 y 20 h
# / Jue 29 oct - 18 y 19 h / Vie 30 oct - 19 y 20 h"), y cada uno vale sólo
# para sus días. _borges_dates_from_rep y _borges_times_from_rep cortan en el
# PRIMER guion: el Festival Bitbang (oct. 2026) salía con las seis funciones
# el miércoles 28 a las 18, 19 y 20, y sin el jueves ni el viernes.
_BORGES_DIA_TOK = r"(?:lun|mar|mi[eé]|jue|vie|s[aá]b|dom)[a-záéíóú]*\.?"
_BORGES_TRAMO_RE = re.compile(
    rf"(?P<dias>(?:{_BORGES_DIA_TOK}\s+)?\d{{1,2}}"
    rf"(?:\s*(?:/|,|y)\s*(?:{_BORGES_DIA_TOK}\s+)?\d{{1,2}})*)"
    r"\s+(?P<mes>ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)[a-z]*\.?"
    r"(?:\s+(?P<anio>20\d{2}))?\s*[-–—]\s*"
    r"(?P<horas>\d{1,2}(?:[:.]\d{2})?(?:\s*(?:,|y|/)\s*\d{1,2}(?:[:.]\d{2})?)*)\s*h",
    re.IGNORECASE)


def _borges_funciones_from_rep(rep: str, display: str, sig_iso: str, sig_hora: str,
                               today: date, cutoff: date) -> list[tuple[date, str]]:
    """(fecha, hora) de un evento. Cada tramo de fechasRepeticiones con sus
    horarios; si no hay ninguno con día, mes y hora, lo de siempre: todas las
    fechas por todos los horarios."""
    out: list[tuple[date, str]] = []
    tramos = list(_BORGES_TRAMO_RE.finditer(rep or ""))
    for m in tramos:
        mon = _BORGES_MONTHS.get(m.group("mes").lower()[:3])
        ym = m.group("anio") or (re.search(r"(20\d{2})", display or "") or [None, None])[1]
        yr = int(ym) if ym else today.year + (1 if mon < today.month else 0)
        horas = [f"{int(hh):02d}:{mm or '00'}"
                 for hh, mm in re.findall(r"(\d{1,2})(?:[:.](\d{2}))?", m.group("horas"))
                 if 0 <= int(hh) <= 23]
        dias = re.sub(_BORGES_DIA_TOK, " ", m.group("dias"), flags=re.IGNORECASE)
        for dia in re.findall(r"\d{1,2}", dias):
            try:
                d = date(yr, mon, int(dia))
            except ValueError:
                continue
            if today <= d <= cutoff:
                out.extend((d, h) for h in horas)
    if tramos:
        return list(dict.fromkeys(out))
    times = _borges_times_from_rep(rep, sig_hora) or ["19:00"]
    dates = _borges_dates_from_rep(rep, display, sig_iso, today, cutoff)
    return [(d, t) for d in dates for t in times]


# "FESTIVAL BITBANG: PROYECCIÓN de Cortos Latinoamericanos": el Borges pone el
# festival adelante del título. Va al ciclo, que es lo que la web agrupa en
# Festivales (data/festivales.json), y el título queda con lo que se pasa.
_BORGES_FESTIVAL_RE = re.compile(r"^(festival\s+[^:]{2,60}?)\s*:\s*(.{2,})$", re.IGNORECASE)


# Los ciclos también vienen pegados adelante del título, de dos maneras
# (noviembre de 2026):
#   "Ciclo Cuadro a Cuadro: Ánima Buenos Aires"  → "Ciclo …" y dos puntos o punto
#   "Ingmar Bergman: seis ensayos. PERSONA"      → el título, en mayúsculas,
#                                                   después del último punto
# El segundo caso exige que lo de después del punto esté entero en mayúsculas y
# lo de antes no: así "Dr. Strangelove" o una sinopsis con puntos no se parten.
_BORGES_CICLO_RE = re.compile(r"^(ciclo\s+[^:.]{2,60}?)\s*[:.]\s+(.{2,})$", re.IGNORECASE)
_BORGES_CICLO_PUNTO_RE = re.compile(r"^(.{4,80})\.\s+([^.]{2,})$")


def _borges_ciclo_pegado(titulo: str) -> Optional[tuple[str, str]]:
    m = _BORGES_CICLO_RE.match(titulo)
    if m:
        return m.group(2).strip(), m.group(1).strip()
    m = _BORGES_CICLO_PUNTO_RE.match(titulo)
    if m and m.group(2).isupper() and not m.group(1).isupper() and " " in m.group(1):
        return m.group(2).strip(), m.group(1).strip()
    return None


def _borges_titulo_y_ciclo(titulo: str) -> tuple[str, str]:
    m = _BORGES_FESTIVAL_RE.match(titulo or "")
    if not m:
        partido = _borges_ciclo_pegado((titulo or "").strip())
        return partido if partido else (titulo, "")
    ciclo = m.group(1).strip()
    if ciclo.isupper():
        ciclo = " ".join(w.capitalize() for w in ciclo.lower().split())
    resto = re.sub(r"^proyecci[oó]n\s+de\s+", "", m.group(2).strip(), flags=re.IGNORECASE)
    # "(PROYECCIÓN + Q&A)" dice qué es la función, no cómo se llama la película.
    resto = re.sub(r"\s*\((?:\s*(?:proyecci[oó]n|q\s*&\s*a|charla|debate|\+|y)\s*)+\)\s*$",
                   "", resto, flags=re.IGNORECASE)
    resto = resto[:1].upper() + resto[1:]
    return (resto or titulo), ciclo


# El programa de cada función, del texto del evento:
#   MIÉRCOLES 28 DE OCTUBRE
#   19 h: Cortos Latinoamericanos I
#   20 h: Cortos Latinoamericanos II
_BORGES_PROG_DIA_RE = re.compile(
    r"^(?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo)\s+(\d{1,2})\s+de\s+"
    r"([a-záéíóú]+)\b", re.IGNORECASE)
_BORGES_PROG_HORA_RE = re.compile(
    r"^(\d{1,2})(?:[:.](\d{2}))?\s*(?:h|hs|horas)\.?\s*[:\-–—]\s*(.{2,120})$", re.IGNORECASE)


def _borges_programa(detalle: dict, today: date, cutoff: date) -> dict:
    """{(fecha ISO, hora): nombre del programa} desde el texto del evento.

    No se sabe en qué campo viene la descripción (la API no está documentada
    y bloquea fuera de Argentina), así que se lee cualquier texto del detalle:
    sólo cuentan los renglones con la forma exacta de día y de "19 h: …".
    """
    textos = []
    for v in (detalle or {}).values():
        if isinstance(v, str) and len(v) > 20:
            textos.append(BeautifulSoup(v, "html.parser").get_text("\n"))
    out: dict = {}
    dia: Optional[date] = None
    for linea in "\n".join(textos).split("\n"):
        linea = re.sub(r"\s+", " ", linea).strip()
        md = _BORGES_PROG_DIA_RE.match(linea)
        if md:
            mes = MESES_ES.get(md.group(2).lower())
            dia = _fecha_en_ventana(int(md.group(1)), mes, today, cutoff) if mes else None
            continue
        mh = _BORGES_PROG_HORA_RE.match(linea)
        if mh and dia:
            out.setdefault((dia.isoformat(), f"{int(mh.group(1)):02d}:{mh.group(2) or '00'}"),
                           mh.group(3).strip(" .:"))
    return out


async def scrape_borges(page: Page, semanas: int = 3) -> list[Screening]:
    """Scrapea centroculturalborges.gob.ar consumiendo sus endpoints JSON
    públicos (el HTML está detrás de un challenge anti-bots, pero la API no).
    Conserva `page` intacto para no romper el contrato de run.py."""
    today = date.today()
    cutoff = today + timedelta(weeks=max(semanas, 6))
    print("  · Conectando a la API del Centro Cultural Borges...", flush=True)
    events_list = fetch_borges_json(BORGES_API_LIST, critical=True,
                                    context="el listado de cine")
    if not events_list or not isinstance(events_list, list):
        # Único fallo realmente fatal: sin listado no hay nada. run.py detecta
        # que Borges vino con <3 funciones y restaura las futuras del caché.
        print("  · [Borges] Listado inaccesible → se conserva la programación "
              "de la corrida anterior (caché).")
        marcar_fuente_caida("Centro Cultural Borges",
                            "la API no contesta; se publica el caché de la "
                            "última corrida buena")
        return []

    result: list[Screening] = []
    seen: set = set()
    detail_missing = 0  # detalles caídos (no crítico) — se resumen al final
    for ev in events_list:
        if not isinstance(ev, dict):
            continue
        ev_id = ev.get("id")
        title = re.sub(r'["“”]', "", ev.get("titulo", "") or "")
        title = re.sub(r"\s+", " ", title).strip()
        if not ev_id or not title:
            continue

        # El detalle sólo aporta algo que el listado no tiene cuando el evento
        # tiene rango de fechas ("DE MIE A DOM") o es un festival con varias
        # fechas/horarios. Para las funciones de fecha única, el listado ya trae
        # fecha + horario, así ahorramos llamadas al servicio de scraping.
        display = ev.get("fechaDisplay", "") or ""
        needs_detail = bool(_BORGES_RANGE_RE.search(display)
                            or re.search(r"festival|ciclo", title, re.IGNORECASE))
        detail: dict = {}
        if needs_detail:
            detail_json = fetch_borges_json(
                f"{BORGES_API_DETAIL}{ev_id}", critical=False,
                context=f"el detalle del evento {ev_id}")
            if detail_json is None:
                detail_missing += 1  # no crítico: seguimos con datos del listado
            elif isinstance(detail_json, dict):
                detail = detail_json
        rep = detail.get("fechasRepeticiones", "") or ""

        director = (ev.get("artistaDestacado") or "").strip()
        duration = detail.get("duracion")
        if not isinstance(duration, int) or duration <= 0:
            duration = None

        funciones = _borges_funciones_from_rep(
            rep, ev.get("fechaDisplay", "") or "",
            ev.get("fechaSiguienteRepeticion") or "",
            ev.get("horarioSiguienteRepeticion") or "", today, cutoff)
        if not funciones:
            continue

        titulo, ciclo = _borges_titulo_y_ciclo(title)
        programa = _borges_programa(detail, today, cutoff)
        ticket_url = f"https://centroculturalborges.gob.ar/evento/{ev_id}"
        for d, t in funciones:
            # Si el texto dice qué programa va en esta función ("Cortos
            # Latinoamericanos III"), ése es el título y el evento, el ciclo.
            nombre = programa.get((d.isoformat(), t))
            key = (nombre or titulo, d.isoformat(), t)
            if key in seen:
                continue
            seen.add(key)
            result.append(Screening(
                cine="Centro Cultural Borges",
                title=nombre or titulo,
                fecha=d.isoformat(),
                hora=t,
                ticket_url=ticket_url,
                ciclo=ciclo or (titulo if nombre else ""),
                director=director,
                duration=duration,
            ))

    if detail_missing:
        # Aviso tranquilo, NO error: el detalle sólo aporta fechas extra a
        # festivales/ciclos; sin él, cada función igual queda con la fecha/hora
        # del listado.
        print(f"  · ⚠️  [Borges] {detail_missing} evento(s) sin detalle "
              "(no crítico: se usó la fecha/hora del listado).")
    print(f"  · ✅ [Borges] {len(result)} funciones procesadas.")
    return result


def scrape_lumiton_agenda() -> list[Screening]:
    """
    Scrapea https://lumiton.ar/agenda-presencial/ — un único endpoint estático
    (urllib, sin playwright) que lista TODAS las funciones próximas para los
    3 venues. Cada <article.evento> tiene `data-date`, `data-locations`,
    título en <h3> y link al evento. Entradas siempre son gratuitas (orden de
    llegada), así que `ticket_url` apunta a la página del evento.
    """
    try:
        soup = fetch_html("https://lumiton.ar/agenda-presencial/")
    except Exception:
        return []

    result: list[Screening] = []
    seen: set[tuple] = set()

    for art in soup.select("article.evento"):
        # Date — directly from the data-date attribute (YYYY-MM-DD)
        fecha = art.get("data-date") or ""
        try:
            date.fromisoformat(fecha)
        except ValueError:
            continue

        # Venue — first slug in data-locations
        locations_raw = art.get("data-locations", "")
        venue_slug = ""
        m = re.search(r'"([a-z0-9-]+)"', locations_raw)
        if m:
            venue_slug = m.group(1)
        cine = LUMITON_VENUES.get(venue_slug)
        if not cine:
            continue  # skip unknown venues (workshops at other locations)

        # Time — find a "HH:MMhs" token in the date header
        hora = "??"
        for div in art.find_all("div"):
            t = div.get_text(strip=True)
            tm = re.match(r"^(\d{1,2}):(\d{2})hs$", t)
            if tm:
                hora = f"{int(tm.group(1)):02d}:{tm.group(2)}"
                break

        # Title
        title_el = art.find("h3")
        if not title_el:
            continue
        title = re.sub(r"\s+", " ", title_el.get_text(strip=True))
        if not title:
            continue

        # Event link (free entry — link goes to the event page with details)
        link_el = art.find("a", href=re.compile(r"/evento/"))
        ticket_url = link_el["href"] if link_el and link_el.get("href") else ""

        key = (cine, title, fecha, hora)
        if key in seen:
            continue
        seen.add(key)
        result.append(Screening(
            cine=cine, title=title, fecha=fecha, hora=hora,
            ticket_url=ticket_url,
        ))

    # Enrich each screening with director / país / duración from its evento page.
    # Multiple screenings can share the same ticket_url (e.g. weekly cycle), so cache per URL.
    meta_cache: dict[str, dict] = {}
    enriquecidas: list[Screening] = []
    for s in result:
        if not s.ticket_url:
            enriquecidas.append(s)
            continue
        if s.ticket_url not in meta_cache:
            meta_cache[s.ticket_url] = fetch_lumiton_evento_meta(s.ticket_url)
        meta = meta_cache[s.ticket_url]

        # Programa de cortos: una fila por corto, con el programa de ciclo. El
        # orden de la página es el de proyección, y run.py ordena por (fecha,
        # hora) de forma estable, así que se publican en ese mismo orden.
        cortos = meta.get("cortos")
        if cortos:
            for c in cortos:
                enriquecidas.append(Screening(
                    cine=s.cine, title=c["title"], fecha=s.fecha, hora=s.hora,
                    ticket_url=s.ticket_url, ciclo=_lumiton_ciclo(s.title),
                    director=c["director"], country=c["country"],
                    year=c["year"], duration=c["duration"],
                ))
            continue

        s.director = meta.get("director", "")
        s.country = meta.get("country", "")
        s.year = meta.get("year")
        s.duration = meta.get("duration")
        enriquecidas.append(s)

    return enriquecidas


# ---------------------------------------------------------------------------
# Museo del Cine Pablo Ducrós Hicken
#   index → /gcaba_historico/cultura/museos/museodelcine
#   por mes → /gcaba_historico/noticias/<MES>-en-el-museo-del-cine[-N]
# Cada nota lista las funciones con este patrón:
#   Sábado 2 a las 16 h | Cineclub Infantil
#   El héroe del río de Buster Keaton y Charles Reisner (1928, Steamboat Bill, Jr.)
# ---------------------------------------------------------------------------

MUSEOCINE_BASE = "https://buenosaires.gob.ar"
MUSEOCINE_INDEX = MUSEOCINE_BASE + "/gcaba_historico/cultura/museos/museodelcine"
MUSEO_MANUAL_PATH = Path(__file__).parent / "data" / "museo_manual.json"


def _museo_manual(today: date, cutoff: date) -> list[Screening]:
    """Override manual (data/museo_manual.json). Se mergea con el scrape y se
    filtra a la ventana; las funciones de meses pasados se caen solas."""
    if not MUSEO_MANUAL_PATH.exists():
        return []
    try:
        data = json.loads(MUSEO_MANUAL_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []
    out: list[Screening] = []
    for s in data.get("screenings", []):
        title = (s.get("title") or "").strip()
        try:
            d = date.fromisoformat(s["fecha"])
        except (KeyError, ValueError):
            continue
        if not title or not (today <= d <= cutoff):
            continue
        out.append(Screening(
            cine="Museo del Cine", title=title,
            fecha=s["fecha"], hora=s.get("hora", "??"),
            ticket_url=MUSEOCINE_INDEX, ciclo=s.get("ciclo", ""),
            director=s.get("director", ""), year=s.get("year"),
            original_title=s.get("original_title", ""),
        ))
    return out

_MUSEOCINE_MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}


# El slug de la nota mensual NO es estable. Arrancó como "<mes>-en-el-museo-del-
# cine", pasó por "<mes>-en-nuestro-auditorio" y el 11/9/2026 el museo publicó
# "programacion-del-mes", sin mes ni nada: atarse al nombre del mes dejó
# septiembre entero afuera de la cartelera. Ahora se toman TODAS las noticias
# linkeadas desde el índice del museo y se las parsea; la que no tenga funciones
# devuelve [] y se cae sola. El slug con mes se sigue mirando, pero sólo como
# pista para desempatar el mes (_museocine_slug_month), nunca como filtro.
_MUSEOCINE_SLUG_MES_RE = re.compile(
    r"/noticias/(?P<mes>" + "|".join(_MUSEOCINE_MONTHS) + r")-", re.IGNORECASE
)

# Tope de notas a abrir por corrida: el índice muestra 3 y el museo nunca tuvo
# más de un puñado. Es un cinturón de seguridad por si algún día el bloque de
# noticias se llena de notas ajenas al museo.
_MUSEOCINE_MAX_NOTAS = 8


def _museocine_month_pages() -> list[str]:
    """URLs absolutas de las noticias linkeadas desde el índice del museo.

    No filtra por slug: el museo le cambia el nombre a la nota cada tanto. Lo
    que decide si una nota sirve es si tiene funciones adentro, y eso lo
    resuelve _parse_museocine_page.
    """
    try:
        soup = fetch_html(MUSEOCINE_INDEX)
    except Exception:
        return []
    urls: list[str] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        h = a["href"]
        if "/noticias/" not in h:
            continue
        if h.startswith("/"):
            h = MUSEOCINE_BASE + h
        h = h.split("#")[0]
        if h in seen:
            continue
        seen.add(h)
        urls.append(h)
        if len(urls) >= _MUSEOCINE_MAX_NOTAS:
            break
    return urls


def _museocine_slug_month(url: str) -> Optional[int]:
    """Mes del slug, si lo tiene ("agosto-en-el-museo-del-cine" → 8)."""
    m = _MUSEOCINE_SLUG_MES_RE.search(url)
    return _MUSEOCINE_MONTHS.get(m.group("mes").lower()) if m else None


# "Título de Director (1946)" — el paréntesis con el año NO tiene por qué cerrar
# la línea: el museo le agrega coletillas ("… (1942) en conversación con Iván
# Morales."), y con el ancla en $ esas funciones salían con el título entero
# como nombre de película y sin director. Se exige que el paréntesis tenga un
# año adentro, así los paréntesis de las sinopsis ("(Anthony Quinn)") no
# disparan nada, y que lo de adelante sea corto, para no tomar media sinopsis.
_MUSEO_PAREN_RE = re.compile(
    r"^(?P<prefix>.{3,140}?)\s+\((?P<paren>[^)]*\b(?:19|20)\d{2}\b[^)]*)\)")


def _museo_film_parts(cand: str):
    """De "Título de Director (...año...)" devuelve (title, director, year, original).

    El split título/director es ambiguo cuando hay varios " de " (títulos con
    "de": El mago de Oz; o directores con "de": Alberto de Zavalía). Probamos
    todos los " de " donde el director arranca en mayúscula y elegimos el que
    deja un director con forma de nombre (2-3 palabras; desempate: más palabras).
    Devuelve None si no parece una línea de película.
    """
    m = _MUSEO_PAREN_RE.match(cand)
    if not m:
        return None
    prefix, paren = m.group("prefix"), m.group("paren")
    ym = re.search(r"\b((?:19|20)\d{2})\b", paren)
    if not ym:
        return None
    year = int(ym.group(1))
    original = re.sub(r"\b(?:19|20)\d{2}\b", "", paren).strip(" ,").strip()

    best = None  # (score, title, director)
    for mde in re.finditer(r"\sde\s", prefix):
        title = prefix[:mde.start()].strip()
        director = prefix[mde.end():].strip()
        if not title or not director or not director[:1].isupper():
            continue
        w = len(director.split())
        score = (-abs(w - 2), w)  # preferir 2-3 palabras; desempate: más palabras
        if best is None or score > best[0]:
            best = (score, title, director)
    if not best:
        return None
    return best[1], re.sub(r"\s+", " ", best[2]).strip(), year, original


def _museo_fichas_del_segmento(seg_lines: list) -> list:
    """Todas las fichas "Título de Director (año…)" de un segmento, en orden.

    Una ficha ocupa una línea o dos: el museo parte "El corazón de la lengua de
    Yanina Gruden" / "(2025, Argentina, 7 min.): sinopsis…".
    """
    fichas = []
    i = 0
    while i < len(seg_lines):
        parts = _museo_film_parts(seg_lines[i])
        if parts:
            fichas.append(parts)
            i += 1
            continue
        if i + 1 < len(seg_lines):
            parts = _museo_film_parts(" ".join(seg_lines[i:i + 2]))
            if parts:
                fichas.append(parts)
                i += 2
                continue
        i += 1
    return fichas


def _museo_mes_de_la_nota(text: str, meses_headers: list) -> Optional[int]:
    """Mes de una nota que no lo trae en el slug (caso "programacion-del-mes").

    En orden: el mes que más repiten los headers de función, después la bajada
    ("…del 1 al 15 de septiembre") y, último recurso, el primer mes nombrado en
    el texto. Ese último era el único criterio y es frágil: alcanza una sinopsis
    que mencione "agosto" para correrle un mes a toda una nota de septiembre.
    """
    tally: dict = {}
    for nombre in meses_headers:
        if not nombre:
            continue
        n = _MUSEOCINE_MONTHS.get(nombre.lower())
        if n:
            tally[n] = tally.get(n, 0) + 1
    if tally:
        return max(tally, key=lambda n: tally[n])
    bajada = re.search(
        r"\b(?:al|del)\s+\d{1,2}\s+de\s+(" + "|".join(_MUSEOCINE_MONTHS) + r")\b",
        text, re.IGNORECASE)
    if bajada:
        return _MUSEOCINE_MONTHS.get(bajada.group(1).lower())
    bajo = text.lower()
    for m_name, m_num in _MUSEOCINE_MONTHS.items():
        if m_name in bajo:
            return m_num
    return None


# "Muestra especial: Arder en la frontera" — una cabecera de sección sin horario
# que le da ciclo a las funciones que vienen abajo.
_MUSEO_MUESTRA_RE = re.compile(
    r"^\s*(?:Muestra especial|Muestra|Ciclo|Foco)\s*:\s*(?P<nombre>.{3,80})\s*$",
    re.IGNORECASE | re.MULTILINE)


def _parse_museocine_page(text: str, slug_month: Optional[int],
                          today: Optional[date] = None) -> list[dict]:
    """
    Parsea texto plano de una nota mensual del Museo del Cine.
    Devuelve [{fecha, hora, title, ciclo, director, year, original_title}, ...].
    """
    today = today or date.today()
    out: list[dict] = []

    # La nota termina donde el portal arranca su bloque "Últimas noticias": de
    # ahí para abajo hay titulares de Deportes o Cultos, no funciones.
    corte = re.search(r"(?im)^[ \t]*[ÚU]ltimas noticias[ \t]*$", text)
    if corte:
        text = text[:corte.start()]

    # Fecha de publicación: "Viernes 11 de Septiembre de 2026", arriba de todo.
    # Da el año y, sobre todo, el mes en que se escribió la nota, que es con lo
    # que después se decide si la programación cae en el año siguiente.
    year = date.today().year
    pub_month: Optional[int] = None
    pub = re.search(
        r"\b\d{1,2}\s+de\s+(?P<mon>" + "|".join(_MUSEOCINE_MONTHS) +
        r")\s+de\s+(?P<yy>20\d{2})\b", text, re.IGNORECASE)
    if pub:
        year = int(pub.group("yy"))
        pub_month = _MUSEOCINE_MONTHS.get(pub.group("mon").lower())
    else:
        ym = re.search(r"\bde\s+(20\d{2})\b", text)
        if ym:
            year = int(ym.group(1))

    # Mes: el del slug manda; si la nota no lo trae, se decide con los headers
    # (ver _museo_mes_de_la_nota), ya con los matches en la mano.
    month = slug_month

    # Header de función. El museo MEZCLA formatos en la misma nota:
    #   "Sábado 6 a las 16 h"                              (sin mes)
    #   "Sábado 20 de junio a las 16 h | Comunidad ..."    (con "de mes")
    #   "Domingo 21 de junio | a partir de las 16 h"       ("| a partir de las")
    #   "Domingo 21 y domingo 28 de junio a las 18 h | ..."(rango de 2 días)
    #   "Domingo 7 a las 18 h I Cine argentino en video"   (separador "I")
    _wd = r"(?:Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[áa]bado|Domingo)"
    _mon = "|".join(_MUSEOCINE_MONTHS)
    header_re = re.compile(
        _wd + r"\s+(?P<d1>\d{1,2})"
        r"(?:\s+y\s+(?:" + _wd + r"\s+)?(?P<d2>\d{1,2}))?"     # rango opcional "21 y (domingo) 28"
        r"(?:\s+de\s+(?P<mon>" + _mon + r"))?"                 # "de junio" opcional
        r"\s*\|?\s*"                                            # "|" opcional antes del horario
        r"a\s+(?:las|partir\s+de\s+las)\s+"                     # "a las" / "a partir de las"
        r"(?P<hh>\d{1,2})(?:[.:](?P<mm>\d{2}))?\s*h(?:s|oras)?"
        r"(?:\s*[|I¦]\s*(?P<ciclo>[^\n]+))?",
        re.IGNORECASE,
    )
    # "Título de Director (...)" — non-greedy en title, pero requiere que el
    # director empiece con mayúscula para no cortar en preposiciones internas
    # del título ("de las ostras", "de la calle"). El paréntesis se captura
    # entero porque el museo escribe tanto "(AÑO)" / "(AÑO, Original)" como
    # "(Original, AÑO)"; el año se extrae después, esté donde esté.
    # Iteramos por cada match de header y escaneamos las líneas del segmento
    # (hasta el próximo header) buscando la primera que sea una línea de película.
    matches = list(header_re.finditer(text))
    if month is None:
        month = _museo_mes_de_la_nota(text, [hm.group("mon") for hm in matches])
    if month is None:
        return []

    # Nota de fin de año que programa el mes siguiente: la de diciembre que
    # anuncia enero se publica en diciembre, así que el año de publicación le
    # daría a esas funciones doce meses de atraso. Se detecta por el salto hacia
    # atrás contra el mes de publicación, no por "está en el pasado": las notas
    # viejas TIENEN que quedar en el pasado para que el filtro las descarte.
    if pub_month and month < pub_month - 6:
        year += 1
    # Agrupamos matches contiguos de la MISMA línea de fecha (separados sólo por
    # " y [díasemana] "): comparten la película que viene después, y cada uno
    # aporta su propio horario → soporta "día X a las Hh y día Y a las Kh".
    groups: list[list] = []
    for hm in matches:
        if groups and re.fullmatch(rf"\s*y\s*(?:{_wd}\s*)?",
                                   text[groups[-1][-1].end():hm.start()], re.IGNORECASE):
            groups[-1].append(hm)
        else:
            groups.append([hm])

    muestra = ""          # ciclo declarado por una cabecera "Muestra especial: …"
    for gi, group in enumerate(groups):
        # Slots (día, mes, hora, minuto) de todo el grupo + ciclo.
        slots: list[tuple] = []
        ciclo = ""

        # Entre el grupo anterior y éste puede haber una cabecera de sección
        # ("Domingo 13 de septiembre" + "Muestra especial: Arder en la
        # frontera"): no tiene horario, así que no es un header de función, pero
        # sí es el ciclo de lo que viene abajo.
        pre_ini = groups[gi - 1][-1].end() if gi else 0
        mm = None
        for mm in _MUSEO_MUESTRA_RE.finditer(text[pre_ini:group[0].start()]):
            pass
        if mm:
            muestra = mm.group("nombre").strip().rstrip(".,;")
        for hm in group:
            hmonth = _MUSEOCINE_MONTHS.get(hm.group("mon").lower()) if hm.group("mon") else month
            hour = int(hm.group("hh"))
            minute = int(hm.group("mm") or 0)
            days = [int(hm.group("d1"))]
            if hm.group("d2"):
                days.append(int(hm.group("d2")))
            for dn in days:
                slots.append((dn, hmonth, hour, minute))
            if hm.group("ciclo"):
                ciclo = hm.group("ciclo").strip().rstrip(".,;")
                # El museo redacta "NOMBRE DEL CICLO presenta" — nos quedamos
                # sólo con el nombre del ciclo.
                ciclo = re.sub(r"\s+presenta$", "", ciclo, flags=re.IGNORECASE).strip()

        title = director = original = ""
        film_year: Optional[int] = None

        # A veces la película va INLINE en el header, después del "|":
        #   "Domingo 13 de septiembre a las 16 h | Deserto vértigo de Rocío
        #    Barbenza (2025)"
        # Eso no es un ciclo. Si el texto del "|" parsea como ficha, es la
        # película: sin esto, el 13/9/2026 se perdieron las dos funciones de la
        # muestra, porque abajo del header sólo había sinopsis.
        inline = _museo_film_parts(ciclo) if ciclo else None
        if inline:
            title, director, film_year, original = inline
            ciclo = muestra
        elif ciclo:
            muestra = ""       # un ciclo propio cierra la sección anterior
        else:
            ciclo = muestra

        # Película: segmento desde el fin del grupo hasta el próximo grupo.
        seg_start = group[-1].end()
        seg_end = groups[gi + 1][0].start() if gi + 1 < len(groups) else len(text)
        # El título y el "de Director (año)" a veces quedan en la MISMA línea y a
        # veces partidos (un <strong> los separa en get_text), así que probamos
        # uniendo hasta 4 líneas consecutivas desde el inicio del segmento.
        seg_lines = [ln.strip() for ln in text[seg_start:seg_end].splitlines() if ln.strip()]

        # Programa de cortos: el segmento abre con el nombre del programa
        # ("Futuras: Ciclo de cortos hecho por mujeres y disidencias") y abajo
        # van las fichas, una por corto. Se publica UNA FILA POR CORTO, el mismo
        # criterio que en Lumiton: resumir la función en el primer corto —o en
        # el nombre del programa— esconde a los demás, que después no se
        # encuentran buscando ni el título ni a quien los dirigió.
        fichas_cortos: list = []
        if not title and seg_lines and not _museo_film_parts(seg_lines[0]):
            candidatas = _museo_fichas_del_segmento(seg_lines[1:])
            if len(candidatas) > 1:
                fichas_cortos = candidatas
                programa = seg_lines[0].strip().rstrip(".,;")
                if 3 <= len(programa) <= 90:
                    ciclo = programa

        if not title and not fichas_cortos:
            for span in range(1, 5):
                for start in range(min(5, len(seg_lines))):
                    parts = _museo_film_parts(" ".join(seg_lines[start:start + span]))
                    if parts:
                        title, director, film_year, original = parts
                        break
                if title:
                    break
        if not title and not fichas_cortos and seg_lines:
            # Sin "Título de Director (año)": p.ej. un ciclo de cortos
            # ("Futuras: …") o un film cuyo director no está en la línea
            # ("Tambores apaches (Apache Drums, 1951, EE.UU.)"). Limpiamos el
            # paréntesis final y sacamos año/título original si están.
            first = seg_lines[0]
            pm = re.search(r"\(([^)]*)\)\s*$", first)
            if pm:
                py = re.search(r"\b((?:19|20)\d{2})\b", pm.group(1))
                if py:
                    film_year = int(py.group(1))
                orig = re.sub(r"\b(?:19|20)\d{2}\b|EE\.?\s*UU\.?", " ", pm.group(1))
                orig = re.sub(r"\s+", " ", orig).strip(" ,.")
                if orig:
                    original = orig
                first = first[:pm.start()].strip()
            if 3 <= len(first) <= 100 and (first[:1].isupper() or first[:1] in "¡¿"):
                title = first
        # Una película, o varias si el segmento era un programa de cortos.
        peliculas = fichas_cortos or (
            [(title, director, film_year, original)] if title else [])
        if not peliculas:
            continue

        for dn, hmonth, hour, minute in slots:
            # Corrección de typo de mes: el museo a veces escribe "de junio" en
            # la nota de julio. Si el mes explícito manda la fecha al pasado
            # pero el mes del slug la deja a futuro, usamos el del slug.
            d: Optional[date] = None
            try:
                d = date(year, hmonth, dn)
            except (ValueError, TypeError):
                pass
            if slug_month and hmonth != slug_month and (d is None or d < today):
                try:
                    ds = date(year, slug_month, dn)
                    if ds >= today:
                        d = ds
                except ValueError:
                    pass
            if d is None:
                continue
            for p_title, p_director, p_year, p_original in peliculas:
                out.append({
                    "fecha": d.isoformat(),
                    "hora": f"{hour:02d}:{minute:02d}",
                    "title": p_title,
                    "director": p_director,
                    "year": p_year,
                    "original_title": p_original,
                    "ciclo": ciclo,
                })
    return out


def scrape_museo_cine(semanas: int = 4) -> list[Screening]:
    """
    Scrapea el index del Museo del Cine, descarga las notas mensuales
    linkeadas y extrae las funciones dentro de la ventana (hoy → hoy+semanas).
    """
    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    page_urls = _museocine_month_pages()
    result: list[Screening] = []
    seen: set[tuple] = set()

    for url in page_urls:
        # Mes desde el slug, si la nota lo trae ("agosto-en-el-museo-del-cine").
        # Las notas nuevas ("programacion-del-mes") no lo traen y el mes sale
        # del cuerpo.
        slug_month = _museocine_slug_month(url)

        try:
            soup = fetch_html(url)
        except Exception:
            continue
        # Acotar al contenido principal — saca menú/footer
        main = soup.find("article") or soup.find("main") or soup
        text = main.get_text("\n", strip=True)

        for ev in _parse_museocine_page(text, slug_month, today):
            try:
                d = date.fromisoformat(ev["fecha"])
            except ValueError:
                continue
            if d < today or d > cutoff:
                continue
            key = (ev["title"], ev["fecha"], ev["hora"])
            if key in seen:
                continue
            seen.add(key)
            result.append(Screening(
                cine="Museo del Cine",
                title=ev["title"],
                fecha=ev["fecha"],
                hora=ev["hora"],
                ticket_url=url,
                ciclo=ev.get("ciclo", ""),
                director=ev.get("director", ""),
                year=ev.get("year"),
                original_title=ev.get("original_title", ""),
            ))

    # Override manual (stopgap) — dedup contra lo scrapeado.
    for s in _museo_manual(today, cutoff):
        key = (s.title, s.fecha, s.hora)
        if key not in seen:
            seen.add(key)
            result.append(s)
    return result


# ---------------------------------------------------------------------------
# Centro Cultural Recoleta (CCR) — categoria=9 = Cine
#   Index → /agenda?categoria=9
#   Cada link es un evento individual o un ciclo con "Actividades" hijas.
#   Formato de fechas: "Sáb. 02.05 y Sáb. 30.05 | 18 h | Cine"
# ---------------------------------------------------------------------------

CCR_BASE = "http://centroculturalrecoleta.org"
CCR_INDEX = CCR_BASE + "/agenda?categoria=9"

# "Sáb. 03.10", "Dom 11.10" (a veces sin el punto), "Sab 17.10".
_CCR_FECHA_RE = re.compile(
    r"\b(Lun|Mar|Mi[ée]|Jue|Vie|S[áa]b|Dom)\.?\s+(\d{1,2})\.(\d{1,2})\b",
    re.IGNORECASE,
)
# "Vie. 02.10 y 30.10": la segunda fecha va sin el día de la semana.
_CCR_FECHA_SIGUE_RE = re.compile(r"\s*(?:,|y)\s*(\d{1,2})\.(\d{1,2})\b(?![.:]?\d|\s*h\b)")
# "Jueves de octubre | 18 h" (Buscando a Shakespeare): todos los jueves del mes.
_CCR_RECURRENTE_RE = re.compile(
    r"^(Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[áa]bados?|Domingos?)\s+de\s+"
    r"([A-Za-zé]+)\b",
    re.IGNORECASE,
)
_CCR_HOUR_RE = re.compile(r"\b(\d{1,2})(?:[.:](\d{2}))?\s*h\b", re.IGNORECASE)
_CCR_DIAS = {"lun": 0, "mar": 1, "mie": 2, "mié": 2, "jue": 3, "vie": 4,
             "sab": 5, "sáb": 5, "dom": 6}
_CCR_GENERICOS = {"actividades", "horarios", "cine"}
# La ficha de la página de cada película, después de la sinopsis:
#   "La tiendita del horror, dirigida por Frank Oz. EE.UU., 1986. Duración: 100'. + 13"
#   "Casino Royale dirigida por John Huston, Robert Parrish, …. EE.UU./Gran Bretaña, 1967. 137 ‘. +13."
# El país admite puntos ("EE.UU.") pero no ". ": así un director con inicial
# ("Richard C. Sarafian") no corta antes de tiempo. La duración no se toma: es
# un redondeo (90' para La hora del espanto, que dura 107), y como dato del
# cine pisa a la de Letterboxd y le hace descartar la película correcta.
_CCR_FICHA_RE = re.compile(
    r"^(?P<titulo>.+?),?\s+dirigid[ao]\s+por\s+(?P<director>.+?)\.\s+"
    r"(?P<pais>(?:[^,.]|\.(?!\s))+?),\s*(?P<year>(?:19|20)\d{2})\b",
    re.IGNORECASE,
)
_CCR_HREF_RE = re.compile(r"^(?:https?://(?:www\.)?centroculturalrecoleta\.org)?(/agenda/[^?#]+)")
# Lo que sigue a la hora en las grillas en prosa: “Título”, de Director (País)
_CCR_INLINE_RE = re.compile(
    r"^[“\"«]\s*(?P<titulo>[^”\"»]+?)\s*[”\"»]\s*,?"
    r"(?:\s*de\s+(?P<director>[^()]+?))?"
    r"\s*(?:\((?P<pais>[^)]*)\))?\s*\.?$"
)


def _ccr_es_sinopsis(linea: str) -> bool:
    """Prosa de sinopsis, no un título: una oración larga."""
    palabras = len(linea.split())
    return palabras >= 15 or (palabras >= 9 and linea.rstrip().endswith((".", "!", "?", "…")))


def _ccr_es_titulo(linea: str) -> bool:
    if not linea or linea.startswith("#") or len(linea) < 2:
        return False
    if _CCR_FECHA_RE.search(linea) or linea.lower() in _CCR_GENERICOS:
        return False
    return not _ccr_es_sinopsis(linea)


def _ccr_directores(texto: str) -> str:
    """'Lenny y Harpo Guit' → 'Lenny Guit, Harpo Guit'; separa con coma como
    el resto de la cartelera."""
    partes = [p.strip() for p in re.split(r",\s*|\s+y\s+", texto.strip()) if p.strip()]
    if len(partes) > 1 and len(partes[-1].split()) >= 2:
        apellido = partes[-1].split()[-1]
        partes = [p if len(p.split()) > 1 else f"{p} {apellido}" for p in partes]
    return ", ".join(partes)


def _ccr_fecha(dia: str, day: int, month: int, today: date) -> Optional[date]:
    """
    Año de un "Sáb. 10.01": el que hace caer ese día de la semana. Los ciclos
    listan todas las funciones del año, y con la regla de "mes pasado → año
    que viene" el Robin Hood del sábado 10/1/2026 iba a aparecer como función
    del 10/1/2027 (domingo) en cuanto entrara en la ventana. Si el día no
    coincide con ningún año (error de tipeo del sitio), vale la regla vieja.
    """
    candidatas = []
    for y in (today.year, today.year + 1):
        try:
            candidatas.append(date(y, month, day))
        except ValueError:
            pass
    wd = _CCR_DIAS.get(dia.lower())
    coinciden = [d for d in candidatas if d.weekday() == wd]
    if coinciden:
        return coinciden[0]
    year = today.year + (1 if month < today.month else 0)
    return next((d for d in candidatas if d.year == year), None)


def _ccr_fechas(line: str, today: date, recurrentes: bool) -> tuple[list[date], int]:
    """Las fechas de un renglón y dónde termina la última (ahí se busca la
    hora). Una fecha sin día de la semana ("Vie. 02.10 y 30.10") toma el de
    la anterior para elegir el año. Con `recurrentes`, "Jueves de octubre" son
    todos los jueves de octubre."""
    fechas: list[date] = []
    fin = 0
    for fm in _CCR_FECHA_RE.finditer(line):
        dia = fm.group(1)
        sueltas = [(int(fm.group(2)), int(fm.group(3)))]
        fin = fm.end()
        while sm := _CCR_FECHA_SIGUE_RE.match(line, fin):
            sueltas.append((int(sm.group(1)), int(sm.group(2))))
            fin = sm.end()
        for day, month in sueltas:
            d = _ccr_fecha(dia, day, month, today)
            if d:
                fechas.append(d)
    if fechas or not recurrentes:
        return fechas, fin
    rm = _CCR_RECURRENTE_RE.match(line)
    month = MESES_ES.get(rm.group(2).lower()) if rm else None
    if not month:
        return [], 0
    wd = _CCR_DIAS[unicodedata.normalize("NFKD", rm.group(1).lower())
                   .encode("ascii", "ignore").decode()[:3]]
    year = today.year + (1 if month < today.month else 0)
    d = date(year, month, 1)
    while d.month == month:
        if d.weekday() == wd:
            fechas.append(d)
        d += timedelta(days=1)
    return fechas, rm.end()


def _ccr_norm(titulo: str) -> str:
    t = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def _ccr_fichas(lines: list[str]) -> dict[str, dict]:
    """Las fichas técnicas de una página ("Título, dirigida por …"), por
    título normalizado."""
    fichas: dict[str, dict] = {}
    for line in lines:
        fm = _CCR_FICHA_RE.match(line.strip())
        if not fm:
            continue
        fichas[_ccr_norm(fm.group("titulo"))] = {
            "director": _ccr_directores(fm.group("director")),
            # "EE.UU./Gran Bretaña": run.py normaliza los países separados por coma.
            "country": ", ".join(p.strip() for p in fm.group("pais").split("/") if p.strip()),
            "year": int(fm.group("year")),
        }
    return fichas


def _ccr_completar(sc: Screening, ficha: dict) -> None:
    sc.director = sc.director or ficha.get("director", "")
    sc.country = sc.country or ficha.get("country", "")
    sc.year = sc.year or ficha.get("year")


def _ccr_parse_lineas(lines: list[str], url: str, today: date) -> list[Screening]:
    """
    Funciones de una página de evento del CCR, a partir de su texto en renglones.

    El sitio escribe la función de dos maneras:
      · título → fecha: los ciclos ("Cine | La hora del espanto" y abajo
        "Vie. 09.10 | 18 h | Cine"; las "Actividades" de un ciclo, con el
        link a la película y la fecha al lado).
      · todo en la línea de la fecha, y la sinopsis abajo: la grilla en prosa
        del Encuentro de Cine Europeo ("Sáb. 03.10 | 16 h: “Long Good
        Thursday”, de Mika Kaurismäki (Finlandia)"). Leer ahí el renglón de
        arriba como título publicaba la sinopsis de la función anterior.
    Un renglón de arriba que es prosa nunca es el título: la función se
    descarta antes que publicar una sinopsis como película.

    "Jueves de octubre | 18 h" sin una sola fecha (Buscando a Shakespeare)
    son todos los jueves de octubre: así lo vende Entradas BA. Vale sólo si la
    página no trae nada más preciso y no es un ciclo: en Comedias de terror,
    "Viernes de octubre | 18 h" va debajo del nombre del ciclo, y cada
    película tiene su fecha en "Actividades".
    """
    cutoff = today + timedelta(days=90)
    lines = [ln.strip() for ln in lines if ln and ln.strip()]
    fichas = _ccr_fichas(lines)

    def leer(recurrentes: bool) -> list[Screening]:
        result: list[Screening] = []
        seen_keys: set[tuple] = set()
        for i, line in enumerate(lines):
            fechas, fin = _ccr_fechas(line, today, recurrentes)
            if not fechas:
                continue
            hm = _CCR_HOUR_RE.search(line, fin)
            if not hm:
                continue  # "Sáb. 03.10 al Dom. 01.11": el rango del ciclo, no una función
            hora = f"{int(hm.group(1)):02d}:{int(hm.group(2) or 0):02d}"

            title, director, country = "", "", ""
            resto = re.sub(r"^[\s:|\-–—]+", "", line[hm.end():]).strip()
            if resto:
                im = _CCR_INLINE_RE.match(resto)
                if im:
                    title = im.group("titulo").strip()
                    director = _ccr_directores(im.group("director") or "")
                    country = (im.group("pais") or "").strip()
                elif re.fullmatch(r"[A-Za-zÁÉÍÓÚáéíóúñ ]{3,}", resto) and \
                        not _ccr_es_sinopsis(resto):
                    # "| 18 h | Cine" / "| 18 h | Taller": la categoría.
                    if "cine" not in resto.lower():
                        continue
                else:
                    continue  # algo distinto a la grilla conocida: no adivinar
            if not title:
                j = i - 1
                while j >= 0 and _CCR_FECHA_RE.search(lines[j]):
                    j -= 1
                if j < 0 or not _ccr_es_titulo(lines[j]):
                    continue
                title = lines[j]
                # El título viene prefijado con la categoría ("Cine | …", "Taller |
                # …", "Música | …"). Sólo cine; se saca el prefijo.
                pm = re.match(r"^([A-Za-zÁÉÍÓÚáéíóúñ]+)\s*\|\s*(.+)$", title)
                if pm:
                    if pm.group(1).strip().lower() != "cine":
                        continue
                    title = pm.group(2).strip()

            for d in fechas:
                if d < today or d > cutoff:
                    continue
                key = (title, d.isoformat(), hora)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                sc = Screening(
                    cine="Centro Cultural Recoleta",
                    title=title,
                    fecha=d.isoformat(),
                    hora=hora,
                    ticket_url=url,
                    director=director,
                    country=country,
                )
                _ccr_completar(sc, fichas.get(_ccr_norm(title), {}))
                result.append(sc)
        return result

    result = leer(recurrentes=False)
    if not result and "Actividades" not in lines:
        result = leer(recurrentes=True)
    return result


def _ccr_lineas(soup: BeautifulSoup) -> list[str]:
    """Texto de la página en renglones, sin partir un renglón en las negritas
    o cursivas (get_text("\n") separa cada tag, y un “Título” en <strong>
    dejaría la fecha en un renglón y el título en otro)."""
    for t in soup.find_all(["strong", "b", "em", "i", "u"]):
        t.unwrap()
    soup.smooth()
    return soup.get_text("\n", strip=True).splitlines()


def _ccr_actividades(soup: BeautifulSoup) -> list[tuple[str, str]]:
    """(título, url) de las "Actividades" de un ciclo. Sábados de superacción
    linkea cada película; Comedias de terror pone el título en un <strong> sin
    link, pero la página existe igual, con el título como slug
    (/agenda/la-tiendita-del-horror). Va antes de _ccr_lineas, que desarma
    los <strong>."""
    h2 = soup.find(lambda t: t.name in ("h2", "h3")
                   and t.get_text(strip=True).lower() == "actividades")
    ul = h2.find_next("ul") if h2 else None
    out: list[tuple[str, str]] = []
    for li in (ul.find_all("li") if ul else []):
        a = li.find("a", href=True)
        el = a or li.find(["strong", "b"])
        title = el.get_text(" ", strip=True) if el else ""
        if not title:
            continue
        m = _CCR_HREF_RE.match(a["href"]) if a else None
        if m:
            out.append((title, CCR_BASE + m.group(1)))
        else:
            slug = re.sub(r"[^a-z0-9]+", "-", _ccr_norm(title)).strip("-")
            out.append((title, f"{CCR_BASE}/agenda/{slug}"))
    return out


def scrape_ccr(today: Optional[date] = None) -> list[Screening]:
    today = today or date.today()
    try:
        idx_soup = fetch_html(CCR_INDEX)
    except Exception:
        return []

    event_urls: list[str] = []
    seen_urls: set[str] = set()
    for a in idx_soup.find_all("a", href=True):
        m = _CCR_HREF_RE.match(a["href"])
        if not m:
            continue
        u = CCR_BASE + m.group(1)
        if u not in seen_urls:
            seen_urls.add(u)
            event_urls.append(u)

    result: list[Screening] = []
    seen_keys: set[tuple] = set()
    for url in event_urls:
        try:
            soup = fetch_html(url)
        except Exception:
            continue
        actividades = _ccr_actividades(soup)
        funciones = _ccr_parse_lineas(_ccr_lineas(soup), url, today)
        # La página de un ciclo da sólo título y fecha; director, país y año
        # están en la ficha de la página de cada película. Sin eso el
        # enrichment no se anima a elegir entre homónimos (La tiendita del
        # horror de Corman o la de Frank Oz) y la función queda sin ficha.
        for title, film_url in actividades:
            propias = [sc for sc in funciones
                       if _ccr_norm(sc.title) == _ccr_norm(title) and not sc.director]
            if not propias:
                continue  # ya pasó, o no es cine
            try:
                fichas = _ccr_fichas(_ccr_lineas(fetch_html(film_url)))
            except Exception:
                continue
            ficha = fichas.get(_ccr_norm(title))
            if ficha is None and len(fichas) == 1:
                ficha = next(iter(fichas.values()))
            for sc in propias:
                _ccr_completar(sc, ficha or {})
        for sc in funciones:
            key = (sc.title, sc.fecha, sc.hora)
            if key not in seen_keys:
                seen_keys.add(key)
                result.append(sc)
    return result


# ---------------------------------------------------------------------------
# Amorina Cine Bar  (amorina.club — JSON API pública con schedule completo)
# ---------------------------------------------------------------------------

def scrape_amorina() -> list[Screening]:
    """
    Lee https://www.amorina.club/schedule.json — array con una entrada por
    función. Cada item tiene title, showtime (ISO con TZ), director, year,
    runtime_mins, nationality, imdbid, overview, poster, etc.
    """
    import json as _json
    url = "https://www.amorina.club/schedule.json"
    try:
        data = _json.loads(fetch_bytes(url).decode("utf-8", errors="replace"))
    except Exception as e:
        print(f"[amorina: {type(e).__name__} — {e}]", end=" ", flush=True)
        return []

    if not isinstance(data, list):
        return []

    result: list[Screening] = []
    today = date.today()
    for item in data:
        if not isinstance(item, dict):
            continue
        title = (item.get("title") or "").strip()
        showtime = (item.get("showtime") or "").strip()
        if not title or not showtime:
            continue
        # Parsear ISO: "2026-05-24T21:00:00-03:00"
        try:
            from datetime import datetime as _dt
            dt = _dt.fromisoformat(showtime)
        except Exception:
            continue
        # Filtrar pasado
        if dt.date() < today:
            continue
        fecha = dt.date().isoformat()
        hora = f"{dt.hour:02d}:{dt.minute:02d}"

        director = (item.get("director") or "").strip()
        nationality = (item.get("nationality") or "").strip()
        year = item.get("year")
        try:
            year = int(year) if year else None
        except (TypeError, ValueError):
            year = None
        duration = item.get("runtime_mins")
        try:
            duration = int(duration) if duration else None
        except (TypeError, ValueError):
            duration = None
        ciclo = (item.get("genre") or "").strip()

        result.append(Screening(
            cine="Amorina",
            title=title,
            fecha=fecha,
            hora=hora,
            ticket_url="https://www.amorina.club/peliculas",
            ciclo=ciclo if ciclo and ciclo.lower() != "amorina elige" else "",
            director=director,
            country=nationality,
            year=year,
            duration=duration,
        ))
    return result


# ---------------------------------------------------------------------------
# CEA — Centro de Experimentación Audiovisual (Avellaneda)
# ---------------------------------------------------------------------------
# cea.mda.gob.ar es, desde octubre de 2026, una aplicación de reservas: la
# portada es un cascarón de 1 KB y la programación la pide por JavaScript a su
# propia API, sin token:
#
#   GET /api/screenings →
#   [{"id": 5, "startsAt": "2026-11-19T21:00:00.000Z", "room": "Sala de Cine CEA",
#     "capacity": 110, "taken": 12, "isOpen": true, "closedManually": false,
#     "movie": {"title": "Fantasmas en la Patagonia", "director": "Claudio Remedi",
#               "year": 1996, "duration": 84, "format": "35mm", …}}, …]
#
# Antes la programación venía en el HTML de la home, en cards marcadas con
# `data-field`, y antes de eso se bajaba con playwright. El scraper del HTML
# dejó de encontrar cards el 17/10/2026 y la sala estuvo un mes en cero: la
# página cargaba bien, sólo que ya no traía nada adentro.
#
# La hora viene en UTC y se pasa a la de Buenos Aires. El link de cada función
# es su página de reserva, /funcion/<id>.

CEA_CINE = "CEA"
CEA_URL = "https://cea.mda.gob.ar/"
CEA_API = CEA_URL + "api/screenings"
CEA_FUNCION = CEA_URL + "funcion/{id}"
_CEA_TZ = ZoneInfo("America/Argentina/Buenos_Aires")


def _cea_inicio(valor) -> Optional[datetime]:
    """"2026-11-19T21:00:00.000Z" → el 19/11 a las 18:00 de Buenos Aires."""
    try:
        dt = datetime.fromisoformat(str(valor).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_CEA_TZ)


def _cea_entero(valor) -> Optional[int]:
    try:
        n = int(valor)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _cea_funciones(items: list) -> list[Screening]:
    """Las funciones de la respuesta de /api/screenings, sin filtrar por fecha."""
    validas = []
    for it in items:
        if not isinstance(it, dict):
            continue
        inicio = _cea_inicio(it.get("startsAt"))
        movie = it.get("movie") if isinstance(it.get("movie"), dict) else {}
        titulo = re.sub(r"\s+", " ", str(movie.get("title") or "")).strip()
        if inicio and titulo:
            validas.append((it, inicio, movie, titulo))

    # Una función que cerraron a mano sin una sola reserva, en la misma sala y
    # a la misma hora que otra que sí está abierta, es la que reemplazaron: el
    # 21/11/2026 figuraban juntas "El exilio de Gardel" (cerrada, 0 reservas) y
    # "Un cuento chino" (abierta). Cerrada sola no se saca: puede estar llena.
    abiertas = {(it.get("room"), inicio) for it, inicio, _, _ in validas if it.get("isOpen")}

    result: list[Screening] = []
    vistas: set[tuple] = set()
    for it, inicio, movie, titulo in validas:
        reemplazada = (it.get("closedManually") and not it.get("isOpen")
                       and not _cea_entero(it.get("taken"))
                       and (it.get("room"), inicio) in abiertas)
        clave = (inicio, titulo.lower())
        if reemplazada or clave in vistas:
            continue
        vistas.add(clave)
        result.append(Screening(
            cine=CEA_CINE, title=titulo,
            fecha=inicio.date().isoformat(), hora=inicio.strftime("%H:%M"),
            ticket_url=CEA_FUNCION.format(id=it["id"]) if it.get("id") is not None else CEA_URL,
            director=re.sub(r"\s+", " ", str(movie.get("director") or "")).strip(),
            year=_cea_entero(movie.get("year")),
            duration=_cea_entero(movie.get("duration")),
        ))
    return result


def scrape_cea(semanas: int = 9) -> list[Screening]:
    """Las funciones del CEA, de la API de su sitio de reservas."""
    try:
        items = json.loads(fetch_bytes(CEA_API).decode("utf-8", errors="replace"))
    except Exception as e:
        print(f"[cea: la API no contestó — {e}]", end=" ", flush=True)
        marcar_fuente_caida(CEA_CINE, f"la API de cea.mda.gob.ar no contestó ({type(e).__name__})")
        return []
    if not isinstance(items, list):
        marcar_fuente_caida(CEA_CINE, "la API de cea.mda.gob.ar ya no devuelve la lista de funciones")
        return []

    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    result = [s for s in _cea_funciones(items)
              if today <= date.fromisoformat(s.fecha) <= cutoff]
    if items and not _cea_funciones(items):
        # La API contesta pero con otra forma: que quede dicho, no un cero mudo.
        marcar_fuente_caida(CEA_CINE, f"la API de cea.mda.gob.ar devolvió {len(items)} "
                                      f"funciones que el scraper no supo leer")
    return result


# ---------------------------------------------------------------------------
# Filo Cine — Microcine de la Facultad de Filosofía y Letras (UBA)
# filo.uba.ar/cines-en-filo — listado HTML estático (Drupal), detalle por film
# con director, país, año y duración.
# ---------------------------------------------------------------------------

FILO_BASE = "https://www.filo.uba.ar"


def _fetch_filo_film_meta(url: str) -> dict:
    """
    Extrae {director, country, year, duration, ciclo} desde la página de
    detalle de una película de Filo Cine. La ficha técnica está renderizada
    como un <p> por campo (ej. "Director: ...", "Duración : 56 min").
    """
    try:
        soup = fetch_html(url)
    except Exception:
        return {}

    out: dict = {}
    for p in soup.find_all("p"):
        txt = p.get_text(" ", strip=True)
        if len(txt) > 300:
            continue
        # "Director: X" o "Dirección: X y Z" (Naza, 10/12/2026).
        m = re.match(r"^(?:Director(?:a|es|as)?|Direcci[oó]n)\s*:\s*(.+)$", txt, re.I)
        if m and "director" not in out:
            out["director"] = re.sub(r"\s+y\s+", ", ", m.group(1).strip().rstrip("."))
            continue
        m = re.match(r"^Duración\s*:?\s*(\d{1,3})", txt, re.I)
        if m:
            out["duration"] = int(m.group(1))
            continue
        m = re.match(r"^País\s*(?:y\s+año)?\s*(?:de\s+producción)?\s*:?\s*(.+)$", txt, re.I)
        if m:
            rest = m.group(1)
            ym = re.search(r"(19\d{2}|20\d{2})", rest)
            if ym:
                out["year"] = int(ym.group(1))
            country = re.sub(r"[,\-–·•]?\s*(19\d{2}|20\d{2}).*$", "", rest).strip().rstrip(",").strip()
            if country:
                out["country"] = country
            continue
        m = re.match(r"^Año\s*(?:de\s+producción)?\s*:?\s*(\d{4})", txt, re.I)
        if m and "year" not in out:
            out["year"] = int(m.group(1))
            continue
        m = re.match(r"^Género\s*:?\s*(.+)$", txt, re.I)
        if m:
            out["ciclo"] = m.group(1).strip().rstrip(".")
            continue

    return out


# Cuando una película se da dos veces, Filo publica cada función como un
# evento aparte y le cuelga el número al título: "Naza | Segunda función".
_FILO_SUFIJO = re.compile(
    r"\s*[|\-–]\s*(?:primera|segunda|tercera|cuarta|[uú]ltima|nueva|otra)\s+funci[oó]n\s*$",
    re.I)


def _filo_titulo(titulo: str) -> str:
    return _FILO_SUFIJO.sub("", titulo).strip()


def scrape_filo() -> list[Screening]:
    """
    Scrapea filo.uba.ar/cines-en-filo. El listado tiene un .left-agenda-grid
    por función con día, mes corto en español, título (link al detalle),
    horario, sede ("Microcine") y categoría.

    La página NO trae el año: lo inferimos asumiendo "más cercano en el futuro"
    (si el día/mes ya pasó este año, es del siguiente).
    """
    try:
        soup = fetch_html(f"{FILO_BASE}/cines-en-filo")
    except Exception:
        return []

    today = date.today()
    cutoff = today + timedelta(days=120)
    result: list[Screening] = []
    meta_cache: dict[str, dict] = {}

    for row in soup.select(".left-agenda-grid.agenda-grid"):
        day_el = row.select_one(".agenda-day")
        month_el = row.select_one(".agenda-month")
        title_link = row.select_one(".card-title a")
        if not (day_el and month_el and title_link):
            continue

        try:
            day_num = int(re.sub(r"\D", "", day_el.get_text(strip=True)))
        except ValueError:
            continue

        month_text = month_el.get_text(strip=True).lower().rstrip(".")
        month = MESES_ES.get(month_text)
        if not month:
            # Probar prefijos más largos / cortos
            for k, v in MESES_ES.items():
                if month_text.startswith(k) or k.startswith(month_text):
                    month = v
                    break
        if not month:
            continue

        # Año: el más cercano que no sea pasado
        year = today.year
        try:
            d = date(year, month, day_num)
        except ValueError:
            continue
        if d < today:
            try:
                d = date(year + 1, month, day_num)
            except ValueError:
                continue
        if d > cutoff:
            continue

        title = _filo_titulo(title_link.get_text(" ", strip=True))
        href = title_link.get("href", "")
        detail_url = href if href.startswith("http") else f"{FILO_BASE}{href}"

        # Horario: primer .event-info con la imagen clock.png
        hora = ""
        for info in row.select(".event-info"):
            img = info.find("img")
            if img and "clock" in (img.get("src") or "").lower():
                hm = re.search(r"(\d{1,2}):(\d{2})", info.get_text(" ", strip=True))
                if hm:
                    hora = f"{int(hm.group(1)):02d}:{hm.group(2)}"
                break
        if not hora:
            continue

        # Categoría (Ficción / Documental) — la usamos como ciclo si no hay
        # género más específico en el detalle.
        cat_el = row.select_one(".event-category")
        categoria = cat_el.get_text(" ", strip=True) if cat_el else ""

        # Enriquecer con metadata del detalle (director / país / año / duración)
        if detail_url not in meta_cache:
            meta_cache[detail_url] = _fetch_filo_film_meta(detail_url)
        meta = meta_cache[detail_url]

        result.append(Screening(
            cine="Filo Cine",
            title=title,
            fecha=d.isoformat(),
            hora=hora,
            ticket_url=detail_url,
            ciclo=meta.get("ciclo") or categoria,
            director=meta.get("director", ""),
            country=meta.get("country", ""),
            year=meta.get("year"),
            duration=meta.get("duration"),
        ))

    return result


# ---------------------------------------------------------------------------
# Biblioteca Nacional — Auditorio Jorge Luis Borges
# bn.gov.ar/agenda-cultural?categoria=cine lista los ciclos de cine. Cada evento
# tiene un bloque "Programación"/"Programa" con un patrón que se repite por
# función:
#     <p><b>{Día} {n} de {mes} | {hora} hs.</b></p>     ← fecha + horario
#     <p>[prefijo de] <i>Título</i> de Director (Año)</p> ← película
# El parser detecta cada línea de fecha y toma el <p> siguiente como película.
# El título sale del <i>/<em> si existe; si no, del texto: se saca el prefijo
# ("Preestreno de", "Función especial de"...) y se corta por el último " de "
# (que separa título de director, incluso cuando el título lleva " de ").
# ---------------------------------------------------------------------------

BN_BASE = "https://www.bn.gov.ar"
BN_INDEX = "https://www.bn.gov.ar/agenda-cultural?categoria=cine"

_BN_MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}
_BN_DATE_RE = re.compile(
    r"(?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[áa]bado|domingo)?\s*"
    r"(\d{1,2})\s+de\s+(" + "|".join(_BN_MESES) + r")\s*\|\s*"
    r"(\d{1,2})(?::(\d{2}))?\s*h", re.IGNORECASE)
_BN_PREFIX_RE = re.compile(
    r"^\s*(?:preestreno|funci[oó]n\s+especial|funci[oó]n|proyecci[oó]n|"
    r"estreno|presentaci[oó]n|charla)\s+(?:de|del)\s+", re.IGNORECASE)


_BN_DDMMYY_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{2})\b")


def _bn_cabecera(soup):
    """El <time> de la cabecera del evento: " 1/12/26 - 15/12/26 18:30 - 18:30
    hs." (rango y horario) o "10/12/26 18:30 - 18:00 hs." (un solo día)."""
    td = soup.find(class_="title-description")
    return (td or soup).find("time")


def _bn_event_range(soup) -> "Optional[tuple[date, date]]":
    """Rango de fechas del evento (D/MM/YY - DD/MM/YY) → para resolver el año.

    Se lee de la cabecera, no del texto entero de la página. Y el día va con
    uno o dos dígitos: la BN escribe " 1/12/26", y con \\d{2} ese inicio no
    entraba y el rango quedaba reducido al último día del ciclo.
    """
    t = _bn_cabecera(soup)
    ds = _BN_DDMMYY_RE.findall((t or soup).get_text(" ", strip=True))
    dts = []
    for dd, mm, yy in ds[:2]:
        try:
            dts.append(date(2000 + int(yy), int(mm), int(dd)))
        except ValueError:
            pass
    return (min(dts), max(dts)) if dts else None


def _bn_resolve_year(day: int, month: int, rng) -> int:
    if rng:
        start, end = rng
        for y in {start.year, end.year}:
            try:
                d = date(y, month, day)
            except ValueError:
                continue
            if start <= d <= end:
                return y
    today = date.today()
    return today.year + 1 if month < today.month else today.year


_BN_GENERICO_RE = re.compile(
    r"^(?:proyecci[óo]n|funci[óo]n|presentaci[óo]n|charla|cine|estreno|encuentro)$",
    re.IGNORECASE)


def _bn_parse_film(text: str, italic: str) -> "tuple[str, str, Optional[int]]":
    text = re.sub(r"\s+", " ", text).strip()
    year = None
    ym = re.search(r"\((\d{4})\)", text)
    if ym:
        year = int(ym.group(1))
    director = ""
    if italic and italic.strip(" .,"):
        title = italic.strip(" .,")
        after = text.split(title, 1)[-1] if title in text else text
        dm = re.search(r"\bde\s+(.+)", after, re.IGNORECASE)
        if dm:
            director = re.sub(r"\(\d{4}\).*", "", dm.group(1)).strip(" .,")
    else:
        t = _BN_PREFIX_RE.sub("", text)
        t = re.sub(r"\(\d{4}\).*", "", t).strip(" .,")
        parts = re.split(r"\s+de\s+", t)
        if len(parts) >= 2:
            director = parts[-1].strip(" .,")
            title = " de ".join(parts[:-1]).strip(" .,")
        else:
            title = t.strip(" .,")

    # "Proyección de Invasión de Hugo Santiago. Charla con especialistas": la BN
    # a veces pone una etiqueta genérica donde va el título y mete la película
    # adentro del "de …". Sin esto la cartelera publica una función que se
    # llama "Proyección" y un director que es media oración.
    if title and _BN_GENERICO_RE.match(title.strip(" .,")) and director:
        resto = re.split(r"[.;]", director, 1)[0].strip()
        partes = re.split(r"\s+de\s+", resto)
        if len(partes) >= 2:
            # El último "de" separa director de título ("Invasión de los
            # ultracuerpos de Philip Kaufman" → título / director).
            title = " de ".join(partes[:-1]).strip(" .,")
            director = partes[-1].strip(" .,")
        elif resto:
            title, director = resto, ""
    return title, director, year


# La bajada de un evento que ES una película: "Proyección del documental de Luz
# Ruciello." / "Preestreno del documental de Valeria Sampedro y Daniel
# Raichijk. Participa: …". El tipo (documental, película...) es obligatorio:
# "Proyección de X" a secas puede ser el título y no el director, y "Proyección
# de dos películas que…" es un programa, no una película.
_BN_BAJADA_RE = re.compile(
    r"^(?:proyecci[oó]n|preestreno|estreno|presentaci[oó]n|funci[oó]n(?:\s+especial)?)\s+"
    r"(?:del|de\s+la|de\s+el|de)\s+"
    r"(?:documental|pel[ií]cula|film|largometraje|mediometraje|cortometraje)\s+"
    r"de\s+(?P<resto>.+)$", re.IGNORECASE)
_BN_NOMBRE_PALABRA_RE = re.compile(r"^[A-ZÁÉÍÓÚÑÜ][\w'’.-]*$")
_BN_NOMBRE_NEXO = {"y", "e", "de", "del", "la", "van", "von", "da", "dos"}


def _bn_director_de_bajada(resto: str) -> str:
    """"Adolfo García Videla en el marco de la exposición…" → "Adolfo García
    Videla": las palabras de nombre hasta la primera que no lo es. Con menos de
    dos palabras en mayúscula no es un nombre que se pueda afirmar."""
    resto = re.split(r"[.;:,()]", resto, 1)[0]
    nombre: list[str] = []
    for w in resto.split():
        if _BN_NOMBRE_PALABRA_RE.match(w) or (nombre and w in _BN_NOMBRE_NEXO):
            nombre.append(w)
        else:
            break
    while nombre and nombre[-1] in _BN_NOMBRE_NEXO:
        nombre.pop()
    if sum(1 for w in nombre if w not in _BN_NOMBRE_NEXO) < 2:
        return ""
    return " ".join(nombre)


def _bn_funcion_unica(soup, ticket_url: str) -> list[Screening]:
    """Un evento que es UNA película, sin bloque de programación.

    "Un cine en concreto" (10/12/2026) no trae renglones "Martes 1 de
    diciembre | 18:30 hs": la fecha y la hora están sólo en la cabecera, la
    película es el título del evento y la bajada dice qué es y de quién
    ("Proyección del documental de Luz Ruciello."). El parser de ciclos no veía
    nada y la función no salía.

    Se publica sólo si es un día solo y la bajada dice que es una proyección y
    de quién. Un evento de un día sin eso puede ser una charla o un programa
    de cortos, y su título no es una película; uno de varios días sin programa
    no dice qué se da cada día.
    """
    td = soup.find(class_="title-description")
    t = _bn_cabecera(soup)
    h1 = td.find("h1") if td else None
    bajada = td.find("p") if td else None
    if not (t and h1 and bajada):
        return []
    cab = t.get_text(" ", strip=True)
    dias = _BN_DDMMYY_RE.findall(cab)
    hm = re.search(r"\b(\d{1,2}):(\d{2})\b", cab)
    mb = _BN_BAJADA_RE.match(re.sub(r"\s+", " ", bajada.get_text(" ", strip=True)))
    if len(dias) != 1 or not hm or not mb:
        return []
    director = _bn_director_de_bajada(mb.group("resto"))
    if not director:
        return []
    title = re.sub(r"\s+", " ", h1.get_text(" ", strip=True)).strip(" .")
    dd, mm, yy = (int(x) for x in dias[0])
    try:
        d = date(2000 + yy, mm, dd)
    except ValueError:
        return []
    if not title or d < date.today():
        return []
    return [Screening(
        cine="Biblioteca Nacional",
        title=title,
        fecha=d.isoformat(),
        # "18:30 - 18:00 hs.": el primero es el comienzo (el segundo, que
        # termina antes de empezar, es un error de carga de la BN).
        hora=f"{int(hm.group(1)):02d}:{hm.group(2)}",
        ticket_url=ticket_url,
        ciclo="",
        director=director,
        country="",
        year=None,
    )]


def _bn_parse_event(soup, ciclo: str, ticket_url: str) -> list[Screening]:
    rng = _bn_event_range(soup)
    # Párrafos "hoja" (sin <p> anidado), en orden de aparición.
    ps = [p for p in soup.find_all("p") if not p.find("p")]
    today = date.today()
    out: list[Screening] = []
    seen: set[tuple] = set()
    hay_programa = False

    for i, p in enumerate(ps):
        m = _BN_DATE_RE.search(p.get_text(" ", strip=True))
        if not m:
            continue
        hay_programa = True
        day, month = int(m.group(1)), _BN_MESES[m.group(2).lower()]
        hora = f"{int(m.group(3)):02d}:{int(m.group(4) or 0):02d}"

        # La película es el siguiente <p> no vacío que no sea otra fecha.
        film_p = None
        for q in ps[i + 1:]:
            qt = q.get_text(" ", strip=True)
            if not qt:
                continue
            if _BN_DATE_RE.search(qt):
                break
            film_p = q
            break
        if film_p is None:
            continue

        it = film_p.find(["i", "em"])
        title, director, year = _bn_parse_film(
            film_p.get_text(" ", strip=True),
            it.get_text(" ", strip=True) if it else "")
        if not title or len(title) < 2:
            continue

        try:
            d = date(_bn_resolve_year(day, month, rng), month, day)
        except ValueError:
            continue
        if d < today:
            continue

        key = (title, d.isoformat(), hora)
        if key in seen:
            continue
        seen.add(key)
        out.append(Screening(
            cine="Biblioteca Nacional",
            title=title,
            fecha=d.isoformat(),
            hora=hora,
            ticket_url=ticket_url,
            ciclo=ciclo,
            director=director,
            country="",
            year=year,
        ))
    if not hay_programa:
        return _bn_funcion_unica(soup, ticket_url)
    return out


def scrape_bn() -> list[Screening]:
    """
    Scrapea los ciclos de cine de la Biblioteca Nacional. Descubre los eventos
    desde bn.gov.ar/agenda-cultural?categoria=cine y parsea el bloque de
    programación de cada uno (ver patrón en el comentario de arriba). Un
    evento sin programación que es una sola película sale de su cabecera
    (_bn_funcion_unica).

    Si la BN no contesta, lo dice: el 29 y el 30/11/2026 el scrape de CI dio
    cero cuatro veces seguidas, sin una línea en el log, con La Nave de los
    Sueños publicada para el 1 y el 15/12. Este scraper se tragaba la excepción
    y un sitio caído se veía igual que un mes sin cine.
    """
    cine = "Biblioteca Nacional"
    try:
        idx = fetch_html(BN_INDEX)
    except Exception as e:
        print(f"[bn: la agenda no contestó — {e}]", end=" ", flush=True)
        marcar_fuente_caida(cine, f"bn.gov.ar no contestó ({type(e).__name__})")
        return []

    event_urls: list[str] = []
    seen: set[str] = set()
    for a in idx.find_all("a", href=re.compile(r"/agenda-cultural/[^?#]")):
        h = a["href"]
        u = h if h.startswith("http") else BN_BASE + ("" if h.startswith("/") else "/") + h
        if u not in seen:
            seen.add(u)
            event_urls.append(u)
    # Sin cine, la agenda lo escribe ("No se encontraron resultados que
    # cumplan con los filtros seleccionados"). Sin eventos y sin ese cartel no
    # es un mes vacío: es otra página (un bloqueo, o cambió el sitio).
    if not event_urls and not re.search(r"No se encontraron resultados",
                                        idx.get_text(" ", strip=True)):
        marcar_fuente_caida(cine, "la agenda de bn.gov.ar no trae ni eventos ni el "
                                  "cartel de «no se encontraron resultados»")
        return []

    result: list[Screening] = []
    sin_leer: list[str] = []
    for url in event_urls:
        try:
            soup = fetch_html(url)
        except Exception as e:
            print(f"[bn: no se pudo leer {url} — {e}]", end=" ", flush=True)
            sin_leer.append(url.rsplit("/", 1)[-1])
            continue
        og = soup.find("meta", property="og:title")
        ciclo = (og["content"].strip() if og and og.get("content") else "")
        result.extend(_bn_parse_event(soup, ciclo, url))
    if sin_leer:
        marcar_fuente_caida(cine, f"no se pudo leer {len(sin_leer)} de "
                                  f"{len(event_urls)} eventos: {', '.join(sin_leer)}")
    return result


# ---------------------------------------------------------------------------
# Centro Cultural de la Cooperación  (centrocultural.coop — Drupal)
# ---------------------------------------------------------------------------
# La cartelera de cine vive en /cartelera-mes/1436/YYYY-MM (1436 = categoría
# "Cine", estable entre meses). Cada evento trae una línea de fecha en
# lenguaje natural; los formatos vistos:
#   "Martes 2 y 9 de Junio 19:00"                  → días sueltos
#   "Miércoles de Junio 20:00"                     → todos los miércoles del mes
#   "Funciones: Miércoles de Marzo y Abril 20:30"  → recurrente en varios meses

CCD_BASE = "https://www.centrocultural.coop"
CCD_CINE_CAT = 1436

_CCD_MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}
_CCD_DIAS = {
    "lunes": 0, "martes": 1, "miércoles": 2, "miercoles": 2, "jueves": 3,
    "viernes": 4, "sábado": 5, "sabado": 5, "domingo": 6,
}
_CCD_MES_RE = re.compile(r"\b(" + "|".join(_CCD_MESES) + r")\b", re.IGNORECASE)
_CCD_DIA_RE = re.compile(r"\b(" + "|".join(_CCD_DIAS) + r")s?\b", re.IGNORECASE)


def _ccd_month_urls(meses: int) -> list[tuple[str, int]]:
    """URLs de cartelera (mes actual + próximos) junto al año de referencia."""
    today = date.today()
    out: list[tuple[str, int]] = []
    y, m = today.year, today.month
    for _ in range(max(1, meses)):
        out.append((f"{CCD_BASE}/cartelera-mes/{CCD_CINE_CAT}/{y:04d}-{m:02d}", y))
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return out


def _ccd_month_year(base_year: int, month: int, today: date) -> int:
    """Resuelve el año real de un mes nombrado (cruce diciembre→enero)."""
    if date(base_year, month, 28) < today - timedelta(days=40):
        return base_year + 1
    return base_year


def _ccd_expand_fecha(fecha_text: str, base_year: int,
                      today: date) -> list[tuple[str, str]]:
    """Expande la línea de fecha en lenguaje natural a [(YYYY-MM-DD, HH:MM)]."""
    tm = re.search(r"\b(\d{1,2})[:.](\d{2})\b", fecha_text)
    if not tm:
        return []
    hora = f"{int(tm.group(1)):02d}:{tm.group(2)}"
    # Quitamos la hora para no confundir sus dígitos con números de día.
    body = fecha_text[:tm.start()] + fecha_text[tm.end():]

    months = [_CCD_MESES[m.group(1).lower()] for m in _CCD_MES_RE.finditer(body)]
    days = [int(n) for n in re.findall(r"\b(\d{1,2})\b", body) if 1 <= int(n) <= 31]
    dm = _CCD_DIA_RE.search(body)
    weekday = _CCD_DIAS[dm.group(1).lower()] if dm else None

    out: list[tuple[str, str]] = []
    if days:
        # Días sueltos: "Martes 2 y 9 de Junio 19:00".
        if not months:
            return []
        month = months[0]
        yr = _ccd_month_year(base_year, month, today)
        for day in days:
            try:
                d = date(yr, month, day)
            except ValueError:
                continue
            out.append((d.isoformat(), hora))
    elif weekday is not None and months:
        # Recurrente: "Miércoles de Junio 20:00" → todos los miércoles del mes.
        for month in months:
            yr = _ccd_month_year(base_year, month, today)
            d = date(yr, month, 1)
            while d.month == month:
                if d.weekday() == weekday:
                    out.append((d.isoformat(), hora))
                d += timedelta(days=1)
    return out


# El bloque del evento en sí. La página repite la misma estructura de campos
# más abajo, en "eventos relacionados", así que hay que quedarse con este div o
# se mezcla la ficha de OTRA película.
CCD_DETALLE_SEL = "div.view-display-id-pane_agenda_detalle"


def _ccd_meta(texto: str, titulo: str = "") -> tuple[str, Optional[int]]:
    """Extrae (director, duración_min) de la ficha del evento.

    `texto` es el cuerpo de la página, donde cada campo va en su propio párrafo
    ("Dirección: John Dickinson" / "Duración: 52 minutos"). La meta-descripción
    sirve de respaldo, pero es peor fuente: el Drupal del CCC la arma pegando
    los párrafos SIN separador, así que el nombre del director queda soldado a
    la sinopsis ("John Dickinson Hornos sin fronteras retrata a esta agrupación
    solidaria…") y encima suele cortarse antes de la duración. Como la sinopsis
    empieza casi siempre repitiendo el título, `titulo` alcanza para cortar.
    """
    director = ""
    m = re.search(r"(?:Gui[oó]n y direcci[oó]n|Direcci[oó]n|Dirige)\s*:?\s*"
                  r"([^\n.]+)", texto, re.IGNORECASE)
    if m:
        director = re.split(
            r"\b(?:Duraci|Elenco|G[eé]nero|Guion|Pa[ií]s|A[ñn]o|Productor|Reparto)",
            m.group(1))[0].strip(" .,")
    else:
        m = re.match(r"\s*De\s+(.+?)\.", texto)
        if m:
            director = m.group(1).strip(" .,")
    if titulo and titulo.lower() in director.lower():
        i = director.lower().index(titulo.lower())
        director = director[:i].strip(" .,")
    dm = re.search(r"(\d{1,3})\s*minutos", texto, re.IGNORECASE)
    duration = int(dm.group(1)) if dm else None
    return director, duration


def scrape_ccd(meses: int = 3) -> list[Screening]:
    """
    Scrapea la cartelera de cine del Centro Cultural de la Cooperación.
    Recorre el mes actual y los próximos (`meses`), expandiendo la línea de
    fecha en lenguaje natural de cada evento a funciones concretas.
    """
    today = date.today()
    result: list[Screening] = []
    seen: set[tuple] = set()
    meta_cache: dict[str, tuple[str, Optional[int]]] = {}

    for url, year in _ccd_month_urls(meses):
        try:
            soup = fetch_html(url)
        except Exception:
            continue

        for div in soup.find_all("div", class_="info-evento"):
            a = div.find("a", href=re.compile(r"/eventos/"))
            if not a:
                continue
            title = a.get_text(strip=True)
            href = a.get("href", "")
            ev_url = href if href.startswith("http") else CCD_BASE + href

            # La línea de fecha es el nodo de texto suelto dentro de info-evento
            # ("Martes 2 y 9 de Junio 19:00"). Fallback: el span dd/mm/aaaa.
            fecha_text = " ".join(
                t.strip() for t in div.find_all(string=True, recursive=False)
                if t.strip())
            if not fecha_text:
                sp = div.find("span", class_="date-display-single")
                fecha_text = sp.get_text(strip=True) if sp else ""

            dates = _ccd_expand_fecha(fecha_text, year, today)
            if not dates:
                continue

            if ev_url not in meta_cache:
                director, duration = "", None
                try:
                    dsoup = fetch_html(ev_url)
                    detalle = dsoup.select_one(CCD_DETALLE_SEL)
                    if detalle is not None:
                        director, duration = _ccd_meta(_inner_text(detalle), title)
                    else:
                        dm = dsoup.find("meta", attrs={"name": "description"})
                        if dm and dm.get("content"):
                            director, duration = _ccd_meta(dm["content"], title)
                except Exception:
                    pass
                meta_cache[ev_url] = (director, duration)
            director, duration = meta_cache[ev_url]

            for fecha, hora in dates:
                if fecha < today.isoformat():
                    continue
                key = (title, fecha, hora)
                if key in seen:
                    continue
                seen.add(key)
                result.append(Screening(
                    cine="Centro Cultural de la Cooperación",
                    title=title,
                    fecha=fecha,
                    hora=hora,
                    ticket_url=ev_url,
                    director=director,
                    duration=duration,
                ))
    return result


# ---------------------------------------------------------------------------
# Casa Nacional del Bicentenario  (casadelbicentenario.cultura.gob.ar)
# ---------------------------------------------------------------------------
# Las actividades de cine están taggeadas con badge "Cine" en /actividades/.
# El cuerpo de cada una se lee renglón por renglón (un párrafo o un <br>) y
# conviven tres formatos:
#
#   - La película en el renglón de la fecha (los ciclos de 2026 hasta agosto):
#       "Domingo 7. 19HS Muña Muña (2025) Dur. 67 min. Guion y dirección: ..."
#       "Domingo 5 de julio, 19HS Cinéfilos (2024) Dir. Arnaud Desplechin. 88 min"
#   - La fecha como encabezado y abajo varias películas, cada una en renglones
#     "Director: / Año: / País: / Duración:" (OFFNI CINE FEST, octubre de 2026),
#     o "Director · País · 2026 · 30 min". Un encabezado vale hasta el próximo.
#   - Prosa, con el título en <em>: "El sábado 7 de noviembre a las 18.30,
#     proyectamos el documental <em>Noche adentro</em>, de Francisco Olivero."
#
# El mes/año se toma del bloque "Cuándo" (rango de fechas) y la hora del
# bloque "Horario" si la línea de función no la trae.
#
# Desde septiembre de 2026 el sitio pone a todo lo que no es un navegador un
# desafío de Cloudflare (403 con cf-mitigated: challenge), desde GitHub y
# desde una IP común. No se intenta pasarlo: lo que se publica sale de
# data/cb_manual.json, que se carga a mano con lo que publica la Casa.

CB_BASE = "https://casadelbicentenario.cultura.gob.ar"
CB_LISTING = CB_BASE + "/actividades/"

_CB_MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}
# El sitio escribe los meses completos ("2 agosto 2026") o abreviados con
# punto ("2 Ago. 2026"). Aceptamos ambos y resolvemos por prefijo.
_CB_MES_RE = r"[a-záéíóúñ]{3,10}\.?"


def _cb_mes_num(token: str) -> "Optional[int]":
    t = token.strip().rstrip(".").lower()
    for name, num in _CB_MESES.items():
        if name.startswith(t) or t.startswith(name[:3]):
            return num
    return None


_CB_DOW = r"lunes|martes|mi[eé]rcoles|jueves|viernes|s[áa]bado|domingo"
# Formatos de fecha vistos en las fichas:
#   "Domingo 7. 19HS"            → día suelto (el mes sale del rango "Cuándo")
#   "Domingo 5 de julio, 19HS"   → día + mes en palabras
#   "Domingo 2/8. 19HS"          → día/mes numérico
_CB_FUNC_RE = re.compile(
    r"(?:^|\b)(?:" + _CB_DOW + r")\s+(\d{1,2})"
    r"(?:\s*/\s*(\d{1,2})|\s+de\s+(" + _CB_MES_RE + r"))?"
    r"[.,:]?\s*(?:(\d{1,2})(?::(\d{2}))?\s*HS\b|a\s+las\s+(\d{1,2})(?:[.:](\d{2}))?)?",
    re.IGNORECASE)
_CB_RANGE_RE = re.compile(
    r"(\d{1,2})\s+(" + _CB_MES_RE + r")\s+(\d{4})", re.IGNORECASE)
# La primera función del ciclo suele venir precedida por el rótulo de la
# sección, que rompe el ancla de inicio de línea.
_CB_PREFIX_RE = re.compile(
    r"^\s*(?:PROGRAMACI[ÓO]N|PROGRAMA|FUNCIONES)\s*[:.\-]?\s*", re.IGNORECASE)
# Funciones dadas de baja — no las publicamos.
_CB_CANCEL_RE = re.compile(r"\b(?:SUSPENDID|CANCELAD|REPROGRAMAD)", re.IGNORECASE)


def _cb_section(soup, label: str) -> str:
    """Texto de una sección del sidebar (Cuándo / Horario / Entrada)."""
    for h in soup.find_all(["h4", "h3"]):
        if h.get_text(strip=True).lower() == label:
            parts = []
            for sib in h.next_siblings:
                if getattr(sib, "name", None) in ("h4", "h3"):
                    break
                t = sib.get_text(" ", strip=True) if hasattr(sib, "get_text") else ""
                if t:
                    parts.append(t)
            return " ".join(parts)
    return ""


def _cb_cuando(soup) -> "tuple[Optional[date], Optional[date]]":
    txt = _cb_section(soup, "cuándo")
    ds = []
    for d, mes, y in _CB_RANGE_RE.findall(txt):
        num = _cb_mes_num(mes)
        if not num:
            continue
        try:
            ds.append(date(int(y), num, int(d)))
        except ValueError:
            pass
    return (min(ds), max(ds)) if ds else (None, None)


def _cb_horario(soup) -> str:
    m = re.search(r"(\d{1,2}):(\d{2})", _cb_section(soup, "horario"))
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else "19:00"


def _cb_resolve_date(day: int, month: int, start: "Optional[date]",
                     end: "Optional[date]") -> "Optional[date]":
    years = {start.year, end.year} if start and end else (
        {start.year} if start else {date.today().year})
    for y in years:
        try:
            d = date(y, month, day)
        except ValueError:
            continue
        if start and end and start - timedelta(days=3) <= d <= end + timedelta(days=3):
            return d
    try:
        return date(min(years), month, day)
    except ValueError:
        return None


def _cb_parse_film(rest: str) -> "tuple[str, Optional[int], str, Optional[int], str]":
    """De la cola de una función saca (título, año, director, duración, original).

    Las fichas traen la metadata entre paréntesis después del título, en
    variantes como:
        "Escenas en el mar (1991, 101m. Dir. Takeshi Kitano) *(Ano Natsu…)"
        "La tumba de las luciérnagas (animación, 1988, 88m. Dir. Isao Takahata)"
        "Cinéfilos (2024) Dir. Arnaud Desplechin. 88 min"
    """
    rest = re.sub(r"^(PRE\s*ESTRENO|ESTRENO|FUNCI[ÓO]N\s+ESPECIAL)[\s:.\-]*",
                  "", rest, flags=re.IGNORECASE).strip()
    # El título es todo lo anterior al bloque de metadata (primer paréntesis
    # o el primer marcador Dir./Dur.).
    cut = re.search(r"\s*\(|\s+(?:Dir\b|Direcci|Guion|Dur\.)", rest, re.IGNORECASE)
    title = (rest[:cut.start()] if cut else rest).strip(" .,:–-")
    # El año puede no estar solo entre paréntesis: lo buscamos en la metadata.
    ym = re.search(r"\b(?:19|20)\d{2}\b", rest[cut.start():] if cut else "")
    year = int(ym.group(0)) if ym else None
    director = ""
    dm = re.search(r"(?:Guion y direcci[oó]n|Direcci[oó]n|Dir)\.?\s*:?\s*([^.()\n]+)",
                   rest, re.IGNORECASE)
    if dm:
        cand = re.split(r"\b\d+\s*min", dm.group(1))[0].strip(" .,")
        # Sin delimitador claro la sinopsis se pega al nombre: si es largo, lo
        # dejamos vacío y que Letterboxd complete el director.
        if len(cand) <= 40 and len(cand.split()) <= 5:
            director = cand
    # Duración: "88 min", "124min", "101m."
    durm = re.search(r"(\d{1,3})\s*(?:m\b|min\b|minutos\b)", rest, re.IGNORECASE)
    duration = int(durm.group(1)) if durm else None
    # Título original: el sitio lo marca con asterisco, "*(Hotaru no Haka)"
    # o "(*Osaka Monogatari)". Sirve de hint para el match en Letterboxd.
    om = re.search(r"\*\s*\(([^)]+)\)|\(\s*\*([^)]+)\)", rest)
    original = (om.group(1) or om.group(2)).strip() if om else ""
    return title, year, director, duration, original


# Renglones de una película del formato nuevo ("Director: Chedey Reyes").
_CB_CAMPO_RE = re.compile(
    r"^(Director(?:a|es|as)?|Direcci[óo]n|A[ñn]o|Pa[íi]s(?:es)?|Duraci[óo]n)\s*:\s*(.+)$",
    re.IGNORECASE)
# La ficha en un solo renglón: "Jonathan Rodríguez · Argentina · 2026 · 30 min".
_CB_FICHA_PUNTOS_RE = re.compile(
    r"^([^·]+?)\s*·\s*([^·]+?)\s*·\s*((?:19|20)\d{2})\s*·\s*(.+)$")
# Lo que distingue una película en prosa de cualquier otra frase con fecha
# ("El sábado 8 de agosto a las 19, la Casa recibe al Festival <em>X</em>").
_CB_PROSA_RE = re.compile(
    r"\b(?:proyect\w*|exhib\w*|pel[íi]cula|documental|film\w*|largometraje|cortometraje)\b",
    re.IGNORECASE)
# Una película en el renglón de la fecha trae su metadata entre paréntesis o
# con Dir./Dur. ("Cinéfilos (2024) Dir. Arnaud Desplechin. 88 min").
_CB_EN_LINEA_RE = re.compile(r"\(|\b(?:Dir|Direcci|Guion|Dur)\b", re.IGNORECASE)


def _cb_duracion(texto: str) -> "Optional[int]":
    """'1 h 23 min', '4 min 36 s', '2 h 4 min 55 s', '30 min' → minutos."""
    h = re.search(r"(\d{1,2})\s*h\b", texto, re.IGNORECASE)
    m = re.search(r"(\d{1,3})\s*min", texto, re.IGNORECASE)
    if not h and not m:
        return None
    return (int(h.group(1)) * 60 if h else 0) + (int(m.group(1)) if m else 0)


def _cb_renglones(art) -> list:
    """El cuerpo partido en renglones (un párrafo o un <br>), cada uno con su
    texto y su HTML, que hace falta para ver el título en <em> de la prosa."""
    out = []
    for el in art.find_all(["p", "li"]):
        if el.find(["p", "li"]):        # un contenedor: sus hijos ya se recorren
            continue
        for pedazo in re.split(r"<br\s*/?>", el.decode_contents()):
            frag = BeautifulSoup(pedazo, "html.parser")
            texto = re.sub(r"\s+", " ", frag.get_text(" ").replace("\xa0", " ")).strip()
            if texto:
                out.append((texto, frag))
    return out


def _cb_fecha_hora(m, start: "Optional[date]", end: "Optional[date]",
                   hora_default: str) -> "Optional[tuple[date, str]]":
    """La fecha y la hora de un renglón que matcheó _CB_FUNC_RE."""
    day = int(m.group(1))
    if m.group(2):                                    # "2/8"
        month = int(m.group(2))
    elif m.group(3):                                  # "2 de agosto"
        month = _cb_mes_num(m.group(3))
    else:                                             # sólo el día
        month = start.month if start else None
    if not month or not 1 <= month <= 12:
        return None
    hh, mm = (m.group(4), m.group(5)) if m.group(4) else (m.group(6), m.group(7))
    if hh and int(hh) <= 23:                          # "19HS", "a las 18.30"
        hora = f"{int(hh):02d}:{int(mm or 0):02d}"
    else:
        hora = hora_default
    d = _cb_resolve_date(day, month, start, end)
    return (d, hora) if d else None


def _cb_en_prosa(texto: str, frag) -> "Optional[tuple[str, str]]":
    """(título, director) de "proyectamos el documental <em>X</em>, de Y"."""
    for em in frag.find_all("em"):
        titulo = re.sub(r"\s+", " ", em.get_text(" ")).strip(" .,:;")
        pos = texto.find(titulo) if titulo else -1
        if pos < 0 or not _CB_PROSA_RE.search(texto[:pos]):
            continue
        dm = re.match(r"^\s*,?\s*(?:de|dirigid[oa] por)\s+([A-ZÁÉÍÓÚÑ][^,.;()]{2,60})",
                      texto[pos + len(titulo):])
        return titulo, (dm.group(1).strip() if dm else "")
    return None


def _cb_parse_detail(soup, url: str) -> list[Screening]:
    h1 = soup.find(["h1", "h2"])
    title_full = h1.get_text(" ", strip=True) if h1 else ""
    ciclo = title_full.split("|", 1)[1].strip() if "|" in title_full else title_full
    start, end = _cb_cuando(soup)
    hora_default = _cb_horario(soup)
    art = soup.find("div", class_="article") or soup

    out: list[Screening] = []
    seen: set[tuple] = set()

    def agregar(cuando: tuple, titulo: str, director: str = "", year=None,
                duration=None, original: str = "", country: str = "") -> None:
        titulo = titulo.strip(" .,:;–-")
        # Ningún título de película llega a esa extensión: es prosa.
        if not titulo or len(titulo) > 80 or _CB_CANCEL_RE.search(titulo):
            return
        d, hora = cuando
        key = (titulo, d.isoformat(), hora)
        if key in seen:
            return
        seen.add(key)
        out.append(Screening(
            cine="Casa del Bicentenario", title=titulo, fecha=d.isoformat(),
            hora=hora, ticket_url=url,
            # "CINE | Noche adentro": la actividad es la película, no un ciclo.
            ciclo="" if titulo_norm(ciclo) == titulo_norm(titulo) else ciclo,
            director=director, country=country, year=year, duration=duration,
            original_title=original,
        ))

    dia = None      # (fecha, hora) del último encabezado de día
    peli = None     # la película del formato nuevo que se está armando

    def cerrar() -> None:
        nonlocal peli
        # Un título sin director ni año no es una película publicable: puede
        # ser una "Proyección oculta" o la bajada de un día especial.
        if peli and dia and (peli.get("director") or peli.get("year")):
            agregar(dia, peli["titulo"], peli.get("director", ""), peli.get("year"),
                    peli.get("duration"), country=peli.get("country", ""))
        peli = None

    for texto, frag in _cb_renglones(art):
        t = _CB_PREFIX_RE.sub("", texto)
        # La fecha tiene que estar cerca del inicio del renglón para no tomar
        # fechas sueltas dentro de una sinopsis.
        m = _CB_FUNC_RE.search(t)
        cuando = _cb_fecha_hora(m, start, end, hora_default) if m and m.start() <= 40 else None
        if cuando:
            cerrar()
            dia = cuando
            rest = t[m.end():].strip()
            prosa = _cb_en_prosa(t, frag)
            if rest and _CB_EN_LINEA_RE.search(rest) and not _CB_CANCEL_RE.search(rest):
                title, year, director, duration, original = _cb_parse_film(rest)
                # Una función real declara al menos año, dirección o duración.
                if year or director or duration:
                    agregar(cuando, title, director, year, duration, original)
            elif prosa:
                agregar(cuando, prosa[0], prosa[1])
            # Si no, es el encabezado del día y las películas vienen abajo.
            continue
        if not dia:
            continue
        campo = _CB_CAMPO_RE.match(t)
        if campo:
            if peli:
                nombre, valor = _sin_acentos(campo.group(1)).lower(), campo.group(2).strip()
                if nombre.startswith("direc"):
                    peli["director"] = valor
                elif nombre == "ano" and re.fullmatch(r"(?:19|20)\d{2}", valor):
                    peli["year"] = int(valor)
                elif nombre.startswith("pais"):
                    peli["country"] = valor
                elif nombre.startswith("durac"):
                    peli["duration"] = _cb_duracion(valor)
            continue
        puntos = _CB_FICHA_PUNTOS_RE.match(t)
        if puntos and peli and len(peli) == 1:
            peli.update(director=puntos.group(1), country=puntos.group(2),
                        year=int(puntos.group(3)), duration=_cb_duracion(puntos.group(4)))
            continue
        if _CB_EN_LINEA_RE.search(t) and not _CB_CANCEL_RE.search(t):
            # Formato viejo con la fecha sola en su párrafo y la película abajo.
            cerrar()
            title, year, director, duration, original = _cb_parse_film(t)
            if (year or director or duration) and len(title) <= 55:
                agregar(dia, title, director, year, duration, original)
            continue
        cerrar()
        peli = {"titulo": t}
    cerrar()

    # Una actividad de un solo día sin película legible es la película misma
    # ("CINE | Noche adentro"). En un ciclo de varias fechas, el nombre del
    # ciclo en su primera fecha sería una función inventada: mejor nada.
    if not out and start and (end is None or end == start):
        agregar((start, hora_default), ciclo)
    elif not out:
        print(f"[CB] {url}: ninguna función legible", flush=True)
    return out


def _cb_cine_urls(max_pages: int = 3) -> list[str]:
    """Descubre URLs de actividades con badge 'Cine' desde /actividades/."""
    urls: list[str] = []
    seen: set[str] = set()
    for page in range(1, max_pages + 1):
        u = CB_LISTING if page == 1 else f"{CB_LISTING}?page={page}"
        try:
            soup = fetch_html(u)
        except Exception as e:
            # Silenciar esto hacía que el runner reportara "0 funciones" sin
            # causa, indistinguible de "no hay cine programado".
            print(f"[CB] falló el listado {u}: {e}", flush=True)
            marcar_fuente_caida("Casa del Bicentenario",
                                f"el listado no contesta ({e}); sólo queda lo "
                                f"que haya en data/cb_manual.json")
            break
        cards = soup.select("div.agenda div.card")
        if not cards:
            if page == 1:
                print(f"[CB] el listado no devolvió tarjetas — ¿cambió el "
                      f"markup o nos bloquearon? ({u})", flush=True)
            break
        for card in cards:
            badge = card.find("span", class_="badge")
            if not badge or badge.get_text(strip=True).lower() != "cine":
                continue
            a = (card.select_one("h4.card-title a[href]")
                 or card.find("a", href=re.compile(r"/actividad/")))
            if not a:
                continue
            href = a["href"]
            if href.startswith("//"):
                href = "https:" + href
            elif href.startswith("/"):
                href = CB_BASE + href
            href = href.split("?")[0]
            if href not in seen:
                seen.add(href)
                urls.append(href)
    return urls


CB_MANUAL_PATH = Path(__file__).parent / "data" / "cb_manual.json"


def _cb_manual(today: date) -> list[Screening]:
    """Override manual (data/cb_manual.json). Se mergea con el scrape y se
    filtra a partir de hoy, así que las funciones pasadas se caen solas."""
    if not CB_MANUAL_PATH.exists():
        return []
    try:
        data = json.loads(CB_MANUAL_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[CB] override manual ilegible: {e}", flush=True)
        return []
    out: list[Screening] = []
    for s in data.get("screenings", []):
        title = (s.get("title") or "").strip()
        try:
            d = date.fromisoformat(s["fecha"])
        except (KeyError, ValueError):
            continue
        if not title or d < today:
            continue
        out.append(Screening(
            cine="Casa del Bicentenario", title=title,
            fecha=s["fecha"], hora=s.get("hora", "19:00"),
            ticket_url=s.get("ticket_url", CB_LISTING), ciclo=s.get("ciclo", ""),
            director=s.get("director", ""), country=s.get("country", ""),
            year=s.get("year"), duration=s.get("duration"),
            original_title=s.get("original_title", ""),
        ))
    return out


def scrape_cb(max_pages: int = 3) -> list[Screening]:
    """
    Scrapea la cartelera de cine de la Casa Nacional del Bicentenario.
    Descubre las actividades de cine y parsea cada ciclo en funciones
    individuales (una película por fecha).

    Se mergea con data/cb_manual.json (dedup por título+fecha+hora): el sitio
    responde distinto desde los runners de GitHub que desde una IP local, así
    que el override es la red de contención cuando el listado viene vacío.
    """
    today = date.today()
    result: list[Screening] = []
    seen: set[tuple] = set()
    for url in _cb_cine_urls(max_pages):
        try:
            soup = fetch_html(url)
        except Exception:
            continue
        for s in _cb_parse_detail(soup, url):
            if s.fecha < today.isoformat():
                continue
            key = (s.title, s.fecha, s.hora)
            if key in seen:
                continue
            seen.add(key)
            result.append(s)

    manual = _cb_manual(today)
    added = 0
    for s in manual:
        key = (s.title, s.fecha, s.hora)
        if key in seen:
            continue
        seen.add(key)
        result.append(s)
        added += 1
    if added:
        print(f"[CB] +{added} función(es) desde el override manual", flush=True)
    return result


# ---------------------------------------------------------------------------
# Biblioteca del Congreso — Auditorio Leonardo Favio  (bcn.gob.ar)
# ---------------------------------------------------------------------------
# bcn.gob.ar/agenda/cine lista una card por función (martes y jueves, 18:30).
# Cada card trae:
#     <h3 class="titulo_padre">Ciclo de cine: {ciclo}</h3>
#     <h2 class="titulo_miniatura">{Título español} ({Título original})</h2>
#     <div class="descripcion_corta">{Director}, {Año}, {Duración}’</div>
#     ... "2 de julio" + "18:30 h"
# La card no dice el año, así que abrimos la página de detalle, que trae la
# fecha completa (DD/MM/YYYY), la ficha técnica y el link de reserva
# (Eventbrite). Si el detalle falla, se cae a la card y se infiere el año.
# ---------------------------------------------------------------------------

BCN_BASE = "https://bcn.gob.ar"
BCN_AGENDA = "https://bcn.gob.ar/agenda/cine"

_BCN_CICLO_RE = re.compile(r"^\s*ciclo\s*(?:de\s*cine)?\s*:\s*", re.IGNORECASE)
_BCN_FICHA_RE = {
    "director": re.compile(r"Direcci[oó]n\s*:\s*([^\n]+)"),
    "country": re.compile(r"Pa[ií]s(?:es)?\s*:\s*([^\n]+)"),
    "year": re.compile(r"A[ñn]o\s*:\s*(\d{4})"),
    "duration": re.compile(r"Duraci[oó]n\s*:\s*(\d{1,3})"),
}


def _bcn_split_title(raw: str) -> "tuple[str, str]":
    """
    "Perfectos desconocidos (Perfetti sconosciuti)" → título + título original.
    Solo separa si el paréntesis final parece un título (no un año ni "1ª parte").
    """
    t = re.sub(r"\s+", " ", raw).strip()
    m = re.search(r"^(.+?)\s*\(([^()]+)\)\s*$", t)
    if not m:
        return t, ""
    title, paren = m.group(1).strip(" .,"), m.group(2).strip(" .,")
    if not title or len(paren) < 2 or re.fullmatch(r"[\d\s\-–/]+", paren):
        return t, ""
    if re.search(r"\b(parte|temporada|episodio|versi[oó]n|copia|restaurad)", paren, re.IGNORECASE):
        return t, ""
    return title, paren


def _bcn_parse_ficha(text: str) -> dict:
    """Ficha técnica de la página de detalle: Dirección / Año / Duración / País."""
    out: dict = {}
    for key, rx in _BCN_FICHA_RE.items():
        m = rx.search(text)
        if not m:
            continue
        val = re.sub(r"\s+", " ", m.group(1)).strip(" .,;")
        if key == "director":
            # Algunas fichas van todas en un renglón ("Dirección: Hugo Santiago.
            # 1969. 123´"): cortamos donde arranca el año/duración para no
            # publicar un director con la ficha entera pegada.
            val = re.split(r"[.,;]\s*(?=\d)", val)[0].strip(" .,;")
        if not val:
            continue
        out[key] = int(val) if key in ("year", "duration") else val
    return out


def _bcn_parse_corta(text: str) -> dict:
    """De "Steven Spielberg, 1987, 152’" saca director / año / duración."""
    out: dict = {}
    t = re.sub(r"\s+", " ", text).strip(" .,")
    if not t:
        return out
    # El director es lo que va antes del año. El separador es coma
    # ("Steven Spielberg, 1987, 152’") o punto ("Hugo Santiago. 1969. 123´"):
    # cortar sólo por coma dejaba la ficha entera como nombre del director.
    partes = re.split(r"[.,;]\s*(?=\d)", t)
    # Sin año/duración después, la bajada no es una ficha sino una frase
    # ("La BCN será nuevamente sede del Festival."): nada de director.
    cabeza = partes[0].strip(" .,") if len(partes) > 1 else ""
    # "Proyección película de Ridley Scott" / "Película de César González".
    cabeza = re.sub(r"^(?:proyecci[oó]n\s+(?:de\s+(?:la\s+)?)?)?pel[ií]cula\s+de\s+",
                    "", cabeza, flags=re.IGNORECASE).strip(" .,")
    if cabeza and not re.fullmatch(r"[\d\s’'´`\-–]+", cabeza):
        out["director"] = cabeza
    ym = re.search(r"\b(19|20)\d{2}\b", t)
    if ym:
        out["year"] = int(ym.group(0))
    dm = re.search(r"\b(\d{2,3})\s*[’'´`]", t)
    if dm:
        out["duration"] = int(dm.group(1))
    return out


# Cronograma de un ciclo/festival de la BCN. La agenda muestra una card por
# FECHA con un título de relleno ("Proyección de cortometrajes", o el nombre del
# festival) y la bajada institucional donde debería ir el director ("Dentro del
# marco del 21.° Festival…"); las películas de verdad, con ficha técnica, están
# en el bloque "Cronograma" de la página del ciclo. Dos formas vistas:
#
#     calendar_clock                      Cronograma:
#     Martes 18 de agosto -               Proyección de cortometrajes:
#     18.30 h                             calendar_clock
#     Cortometraje:                       Jueves 8 de octubre -
#     The Fortunate                       18.30 h
#     Dirección: Habtamu Gebrehiwot,      place / Auditorio… / Entradas
#     Año: 2026                           7 minutos
#     Duración: 15´                       Dirección: Pablo Panaro
#                                         Año: 2026
#                                         Duración: 08´ 35’’ + sinopsis
#
# En las dos, el título es la línea de arriba de "Dirección:" (sin la etiqueta
# "Cortometraje:" si la trae). Cada película es una función propia y las cards
# de la agenda que caen en esa fecha+hora se ignoran.
_BCN_CRONO_DIA_RE = re.compile(
    r"^(?:lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo)\s+"
    r"(\d{1,2})\s+de\s+([a-záéíóúñ]+)", re.IGNORECASE)
_BCN_CRONO_HORA_RE = re.compile(r"(?:^|[\s\-–])(\d{1,2})[.:](\d{2})\s*h?\b")
_BCN_CRONO_LABEL_RE = re.compile(
    r"^(?:corto|largo)metrajes?\s*:\s*", re.IGNORECASE)
_BCN_CRONO_DIR_RE = re.compile(r"^Direcci[oó]n\s*:", re.IGNORECASE)
_BCN_CRONO_FIN_RE = re.compile(
    r"^(?:contenido relacionado|compart[ií])$", re.IGNORECASE)
# "La Reina, el Buda y Buñuel (México)": el paréntesis es el país, no el
# título original.
_BCN_PAISES = {
    "argentina", "méxico", "mexico", "chile", "uruguay", "brasil", "perú",
    "peru", "colombia", "bolivia", "paraguay", "venezuela", "ecuador", "cuba",
    "españa", "portugal", "francia", "italia", "alemania", "reino unido",
    "estados unidos", "eeuu", "ee.uu", "canadá", "japón", "china", "corea del sur",
    "india", "irán",
}


def _bcn_cronograma(soup, ciclo: str, ticket_url: str,
                    today: date) -> list[Screening]:
    """Una Screening por película del bloque "Cronograma". [] si no hay."""
    lines = [re.sub(r"[ \t\xa0]+", " ", l).strip()
             for l in soup.get_text("\n").splitlines()]
    lines = [l for l in lines if l]
    try:
        inicio = next(i for i, l in enumerate(lines)
                      if l.lower().rstrip(" :") == "cronograma")
    except StopIteration:
        return []

    # Un botón "Entradas" por fecha, en el mismo orden que los días.
    entradas = [a["href"] for a in soup.find_all("a", href=True)
                if a.get_text(strip=True).lower() == "entradas"
                and a["href"].startswith("http")]

    out: list[Screening] = []
    d: Optional[date] = None
    hora = "18:30"
    ticket = ticket_url
    for i in range(inicio + 1, len(lines)):
        ln = lines[i]
        if _BCN_CRONO_FIN_RE.match(ln):
            break

        md = _BCN_CRONO_DIA_RE.match(ln)
        if md:
            mes = MESES_ES.get(md.group(2).lower())
            d = None
            if mes:
                dia = int(md.group(1))
                # La agenda sólo publica funciones futuras: si el mes ya pasó,
                # es del año que viene.
                anio = today.year + 1 if mes < today.month else today.year
                try:
                    d = date(anio, mes, dia)
                except ValueError:
                    d = None
            # La hora va en la misma línea ("Jueves 15 de octubre - 18.30 h")
            # o en la siguiente.
            for cand in [ln[md.end():]] + lines[i + 1:i + 3]:
                mh = _BCN_CRONO_HORA_RE.search(cand)
                if mh:
                    hora = f"{int(mh.group(1)):02d}:{mh.group(2)}"
                    break
            ticket = ticket_url
            continue

        if ln.lower() == "entradas":
            if entradas:
                ticket = entradas.pop(0)
            continue

        if not _BCN_CRONO_DIR_RE.match(ln) or d is None or i == inicio + 1:
            continue

        titulo = _BCN_CRONO_LABEL_RE.sub("", lines[i - 1]).strip(" .,:")
        if (not titulo or _BCN_CRONO_DIA_RE.match(titulo)
                or _BCN_CRONO_HORA_RE.match(titulo)):
            continue
        # Ficha técnica: Dirección/Año/Duración/País, hasta la próxima
        # película o el próximo día.
        ficha: dict = {}
        for j in range(i, min(i + 5, len(lines))):
            if j > i and (_BCN_CRONO_DIR_RE.match(lines[j])
                          or _BCN_CRONO_DIA_RE.match(lines[j])):
                break
            for k, v in _bcn_parse_ficha(lines[j]).items():
                ficha.setdefault(k, v)

        if today <= d:
            titulo, original = _bcn_split_title(titulo)
            country = ficha.get("country", "")
            if original.lower() in _BCN_PAISES:
                country = country or original
                original = ""
            out.append(Screening(
                cine="Biblioteca del Congreso",
                title=titulo,
                fecha=d.isoformat(),
                hora=hora,
                ticket_url=ticket,
                ciclo=ciclo,
                director=ficha.get("director", ""),
                country=country,
                year=ficha.get("year"),
                duration=ficha.get("duration"),
                original_title=original,
            ))
    return out


def _bcn_fetch(url: str):
    """
    fetch_html que sigue el redirect por JavaScript de la BCN: las páginas de
    las películas de un festival ("/21-festival-…/cielomoto") son un cascarón
    con `window.location.href = '<página del festival>'`.
    """
    soup = fetch_html(url)
    body = soup.find("body")
    # Sólo el cascarón: el resto de las páginas también tienen un
    # `window.location = …` (el buscador del catálogo), pero con contenido.
    if body is None or any(t.strip() for t in body.find_all(string=True)
                           if t.parent.name != "script"):
        return soup
    for sc in body.find_all("script"):
        m = re.search(r"window\.location(?:\.href)?\s*=\s*['\"]([^'\"]+)['\"]",
                      sc.string or "")
        if m:
            dest = m.group(1)
            if dest.startswith("/"):
                dest = BCN_BASE + dest
            if dest != url and "bcn.gob.ar" in dest:
                return fetch_html(dest)
    return soup


def _bcn_detail_meta(url: str, soup=None) -> dict:
    """
    Página de detalle de una película: fecha exacta (DD/MM/YYYY), horario,
    link de reserva y ficha técnica.
    """
    out: dict = {}
    if soup is None:
        try:
            soup = fetch_html(url)
        except Exception:
            return out

    body = soup.find("div", class_="row-same-height") or soup
    text = body.get_text("\n", strip=True)

    fechas: list[date] = []
    for dd, mm, yy in re.findall(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", text):
        try:
            fechas.append(date(int(yy), int(mm), int(dd)))
        except ValueError:
            pass
    if fechas:
        out["fechas"] = fechas

    hora = parse_time_str(text)
    if hora:
        out["hora"] = hora

    a = soup.find("a", string=re.compile(r"reserv", re.IGNORECASE))
    if a and a.get("href", "").startswith("http"):
        out["ticket_url"] = a["href"]

    out.update(_bcn_parse_ficha(text))
    return out


def _bcn_card_date(card, day_hint: Optional[int]) -> "tuple[Optional[int], Optional[int]]":
    """Día y mes de la card: del badge (02 / Jul) o del texto ("2 de julio")."""
    badge = card.find("div", class_="agenda-fecha-nueva-content")
    if badge:
        num = badge.find("div", class_="numero")
        mes = badge.find("div", class_="mes")
        if num and mes:
            try:
                day = int(re.sub(r"\D", "", num.get_text(strip=True)))
            except ValueError:
                day = None
            month = MESES_ES.get(mes.get_text(strip=True).strip(". ").lower())
            if day and month:
                return day, month
    m = re.search(r"(\d{1,2})\s+de\s+([a-záéíóú]+)",
                  card.get_text(" ", strip=True), re.IGNORECASE)
    if m:
        month = MESES_ES.get(m.group(2).lower())
        if month:
            return int(m.group(1)), month
    return day_hint, None


def _bcn_resolve_year(day: int, month: int, fechas: list) -> Optional[int]:
    """Año de la función: el de la fecha del detalle que matchea día+mes."""
    for d in fechas:
        if d.day == day and d.month == month:
            return d.year
    today = date.today()
    # Sin detalle: la agenda solo publica funciones futuras → si el mes ya pasó,
    # es del año que viene.
    return today.year + 1 if month < today.month else today.year


def scrape_bcn() -> list[Screening]:
    """
    Scrapea la cartelera del Auditorio Leonardo Favio de la Biblioteca del
    Congreso. Toma cada card de bcn.gob.ar/agenda/cine y la completa con la
    página de detalle (fecha exacta, ficha técnica y link de reserva).
    """
    try:
        soup = fetch_html(BCN_AGENDA)
    except Exception:
        return []

    today = date.today()
    result: list[Screening] = []
    seen: set[tuple] = set()
    # Varias cards de la agenda apuntan a la misma página de ciclo: cacheamos
    # el soup para no bajarla una vez por fecha.
    detalles: dict[str, tuple] = {}
    # Fecha+hora ya resueltas por un cronograma. Las cards de la agenda que
    # caen ahí son las de relleno ("Proyección de X y Z") que el cronograma ya
    # desglosó en películas: se descartan.
    cubiertas: set[tuple] = set()
    pendientes: list[tuple] = []

    for h3 in soup.find_all("h3", class_="titulo_padre"):
        card = h3.find_parent("div", class_="same-height") or h3.find_parent("div")
        if card is None:
            continue

        h2 = card.find("h2", class_="titulo_miniatura")
        if not h2:
            continue
        title, original = _bcn_split_title(h2.get_text(" ", strip=True))
        if not title:
            continue

        ciclo = _BCN_CICLO_RE.sub("", h3.get_text(" ", strip=True)).strip(" .,")

        corta = card.find("div", class_="descripcion_corta")
        meta = _bcn_parse_corta(corta.get_text(" ", strip=True)) if corta else {}

        a = h2.find_parent("a") or card.find("a", href=re.compile(r"bcn\.gob\.ar/"))
        detail_url = a["href"] if a and a.get("href") else BCN_AGENDA
        if detail_url.startswith("/"):
            detail_url = BCN_BASE + detail_url

        if detail_url not in detalles:
            dsoup = None
            if detail_url != BCN_AGENDA:
                try:
                    dsoup = _bcn_fetch(detail_url)
                except Exception:
                    dsoup = None
            detalles[detail_url] = (
                dsoup, _bcn_detail_meta(detail_url, dsoup) if dsoup is not None else {})
        dsoup, detail = detalles[detail_url]

        # Si la página del ciclo trae Cronograma, la card de la agenda no aporta
        # nada: su título es de relleno y su bajada es institucional. Cada
        # película del cronograma es una función propia.
        if dsoup is not None:
            h1 = dsoup.find("h1")
            crono = _bcn_cronograma(
                dsoup,
                (h1.get_text(" ", strip=True) if h1 else "") or ciclo,
                detail.get("ticket_url") or detail_url,
                today,
            )
            if crono:
                for s in crono:
                    k = (s.title, s.fecha, s.hora)
                    if k in seen:
                        continue
                    seen.add(k)
                    result.append(s)
                    cubiertas.add((s.fecha, s.hora))
                continue

        for k in ("director", "country", "year", "duration"):
            if detail.get(k):
                meta[k] = detail[k]

        day, month = _bcn_card_date(card, None)
        if not day or not month:
            continue
        year = _bcn_resolve_year(day, month, detail.get("fechas", []))
        try:
            d = date(year, month, day)
        except ValueError:
            continue
        if d < today:
            continue

        hora = detail.get("hora") or parse_time_str(card.get_text(" ", strip=True)) or "18:30"

        key = (title, d.isoformat(), hora)
        if key in seen:
            continue
        seen.add(key)
        pendientes.append((d.isoformat(), hora, Screening(
            cine="Biblioteca del Congreso",
            title=title,
            fecha=d.isoformat(),
            hora=hora,
            ticket_url=detail.get("ticket_url") or detail_url,
            ciclo=ciclo,
            director=meta.get("director", ""),
            country=meta.get("country", ""),
            year=meta.get("year"),
            duration=meta.get("duration"),
            original_title=original,
        )))

    # Las cards se emiten al final: recién ahí sabemos qué fechas cubrió algún
    # cronograma (el orden de la agenda no garantiza verlo primero).
    for fecha, hora, s in pendientes:
        if (fecha, hora) not in cubiertas:
            result.append(s)
    return result


# ---------------------------------------------------------------------------
# Archivo General de la Nación  (argentina.gob.ar — Drupal)
# ---------------------------------------------------------------------------
# El AGN no tiene agenda ni ficha por película: hay UNA sola landing que
# reescriben cada mes con el ciclo vigente, y la grilla vive en prosa. Cada
# función es un <p> con esta forma:
#
#     <p><strong>Los Corroboradores</strong><br>
#        Jueves 6 de agosto | 70 min. | Ficción / Documental<br>
#        Dirección: Luis Bernardez</p>
#
# Lo que ese párrafo NO dice —hora y año— está una sola vez al pie, en un
# bloque "Información General" que vale para todo el ciclo. Sin hora no se
# puede publicar una función, así que si ese bloque desaparece preferimos
# devolver [] antes que inventar un horario: la auditoría lo levanta como cine
# caído, que es exactamente lo que pasó.
#
# Ojo con dos cosas de la página:
#   - el bloque de abajo se contradice con los párrafos ("Fecha: 8, 13 y 20 de
#     agosto" cuando las funciones son jueves 6, 13 y 20). Mandan los párrafos:
#     son por película, el otro es un resumen escrito a mano.
#   - los botones "Reservá tu lugar" apuntan todos al MISMO formulario de
#     Microsoft, sin distinguir función, y encima con el href roto
#     ("blank:#https://…", un desliz del editor de Drupal). Como link de la
#     cartelera mandamos la landing del AGN: es lo que le sirve a alguien que
#     quiere ir (tiene ficha, sede y el formulario a un click), y no se pudre
#     cuando el ciclo siguiente cambia de formulario.
# ---------------------------------------------------------------------------

AGN_URL = ("https://www.argentina.gob.ar/interior/archivo-general-de-la-nacion/"
           "cine-en-el-archivo-general-de-la-nacion")

_AGN_FECHA_RE = re.compile(
    r"(?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[áa]bados?|domingos?)?\s*"
    r"(\d{1,2}(?:\s*(?:,|y)\s*\d{1,2})*)\s+de\s+(" + "|".join(MESES_ES) + r")\b",
    re.IGNORECASE)
_AGN_HORA_RE = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*h(?:s|oras)?\b", re.IGNORECASE)
_AGN_DUR_RE = re.compile(r"\b(\d{2,3})\s*min", re.IGNORECASE)
_AGN_DIR_RE = re.compile(r"Direcci[oó]n\s*:\s*([^|]+)", re.IGNORECASE)


def _agn_hora(body_text: str) -> Optional[str]:
    """Horario del ciclo, desde "Horario: A las 18 h" (o "18:30 h")."""
    m = re.search(r"Horario\s*:\s*(?:a\s+las\s+)?(\d{1,2})(?::(\d{2}))?\s*h",
                  body_text, re.IGNORECASE)
    if not m:
        return None
    return f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}"


def _agn_year(body_text: str, month: int) -> int:
    """Año del ciclo. Sale de "Fecha: … de agosto de 2026"; si ese renglón no
    está, se infiere: un mes que ya pasó hace rato es del año que viene (la
    página se publica con un mes de anticipación, no con once de atraso)."""
    m = re.search(r"Fecha\s*:[^\n]*?\bde\s+(20\d{2})", body_text, re.IGNORECASE)
    if m:
        return int(m.group(1))
    today = date.today()
    return today.year + 1 if month < today.month - 1 else today.year


def scrape_agn(semanas: int = 9) -> list[Screening]:
    """Scrapea el ciclo de cine del Archivo General de la Nación."""
    try:
        soup = fetch_html(AGN_URL)
    except Exception:
        return []

    body = soup.find("div", class_="field-name-body") or soup
    body_text = body.get_text("\n", strip=True)

    hora = _agn_hora(body_text)
    if not hora:
        return []

    # Ciclo: el primer <h4> del cuerpo es el nombre ("Arquitectura, archivos e
    # historia"); los que siguen son separadores de sección ("Programación de
    # agosto:", "Subte", "Colectivos").
    ciclo = ""
    for h in body.find_all(["h2", "h3", "h4"]):
        t = re.sub(r"\s+", " ", h.get_text(" ", strip=True)).strip()
        if t and not re.match(r"^(programaci[oó]n|informaci[oó]n|c[oó]mo llegar)",
                              t, re.IGNORECASE):
            ciclo = t
            break

    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    result: list[Screening] = []
    seen: set[tuple] = set()

    for p in body.find_all("p"):
        strong = p.find("strong")
        if not strong:
            continue
        crudo = re.sub(r"\s+", " ", strong.get_text(" ", strip=True)).strip()
        # "Fecha: 8, 13 y 20 de agosto de 2026" — el resumen del pie también es
        # negrita + fecha, y sin este corte entra a la cartelera como una
        # película llamada "Fecha". La negrita terminada en ":" es una etiqueta,
        # nunca un título.
        if crudo.endswith(":") or p.find_parent("li"):
            continue
        title = crudo.strip(" .")
        if len(title) < 2:
            continue

        # El resto del párrafo (sin el título) es la línea de datos. Sólo es una
        # función si ahí hay una fecha; así se descartan los otros párrafos en
        # negrita ("Entrada libre y gratuita…", la dirección de la sede).
        resto = p.get_text(" ", strip=True)
        resto = resto.replace(strong.get_text(" ", strip=True), " ", 1)
        m = _AGN_FECHA_RE.search(resto)
        if not m:
            continue

        month = MESES_ES[m.group(2).lower()]
        year = _agn_year(body_text, month)
        # La ficha puede traer su propio horario; si no, manda el del ciclo.
        hm = _AGN_HORA_RE.search(_AGN_DUR_RE.sub(" ", resto))
        hora_f = (f"{int(hm.group(1)):02d}:{int(hm.group(2) or 0):02d}"
                  if hm else hora)

        dm = _AGN_DUR_RE.search(resto)
        duration = int(dm.group(1)) if dm else None
        dirm = _AGN_DIR_RE.search(resto)
        director = re.sub(r"\s+", " ", dirm.group(1)).strip(" .,") if dirm else ""

        for dtxt in re.split(r"\s*(?:,|y)\s*", m.group(1)):
            try:
                d = date(year, month, int(dtxt))
            except ValueError:
                continue
            if d < today or d > cutoff:
                continue
            key = (title, d.isoformat(), hora_f)
            if key in seen:
                continue
            seen.add(key)
            result.append(Screening(
                cine="Archivo General de la Nación",
                title=title,
                fecha=d.isoformat(),
                hora=hora_f,
                ticket_url=AGN_URL,
                ciclo=ciclo,
                director=director,
                duration=duration,
            ))
    return result


# ---------------------------------------------------------------------------
# Bellas Artes  (bellasartes.gob.ar — agenda del MNBA)
# ---------------------------------------------------------------------------
# "Bellas Artes Cine" proyecta viernes y sábados a las 18 en el Auditorio de
# Amigos del Bellas Artes (Figueroa Alcorta 2270). La programación vive
# repartida en dos webs y ninguna alcanza sola:
#
#   · amigosdelbellasartes.org.ar/cine/ es la landing del ciclo VIGENTE, armada
#     a mano en Elementor: trae la grilla completa del ciclo (cada película con
#     todas sus fechas) pero se saltea las funciones especiales. Las entradas
#     son productos de WooCommerce en la categoría "Bellas Artes Cine" (id 129,
#     con una categoría espejo "(pasado)" a donde los mueven cuando la función
#     ya pasó) y se pueden listar sin credenciales por
#     /wp-json/wc/store/v1/products?category=129: la descripción del producto
#     tiene la ficha técnica, pero NO la fecha. Por eso una función especial
#     —el festival La Mujer y el Cine— tiene producto y link de reserva que
#     funciona y sin embargo no figura en /cine/: nadie la agregó a esa página.
#
#   · la agenda del museo (la que scrapeamos acá) sí las lista TODAS. Cada
#     tarjeta lleva un badge con el tipo de actividad y "Bellas Artes Cine" es
#     exactamente el criterio que buscábamos: las otras ~50 tarjetas son
#     visitas guiadas, talleres, horarios de sala y presentaciones de libros.
#
# De la agenda sacamos qué eventos son de cine; de la página del evento, las
# fechas (con su hora), el link de reserva —que ya apunta al producto de
# Amigos— y la ficha técnica de CADA película. Esa ficha viene en bloques
# país/año + duración + dirección, así que un programa doble ("La sonriente
# Madame Beudet" y "París 1900") sale como dos filas y no como una sola.

BA_CINE = "Bellas Artes"
BA_BASE = "https://www.bellasartes.gob.ar"
BA_BADGE = "bellas artes cine"
BA_AMIGOS = "https://amigosdelbellasartes.org.ar"
BA_AMIGOS_CAT = 129   # categoría "Bellas Artes Cine" de la tienda (la de las
                      # funciones vigentes; la 69 es el espejo "(pasado)")

_BA_FECHA_RE = re.compile(r"(\d{1,2})\s+de\s+([A-Za-zÁÉÍÓÚáéíóúñ]+)\s+de\s+(\d{4})")
_BA_HORA_RE = re.compile(r"a\s+las\s+(\d{1,2})(?:[.:](\d{2}))?", re.IGNORECASE)
# Ficha técnica: "Francia, 1923" / "EE. UU., 1964"
_BA_PAIS_ANIO_RE = re.compile(r"^(?P<pais>[^,]{2,40}),\s*(?P<anio>(?:19|20)\d{2})\.?$")
_BA_DUR_RE = re.compile(r"Duraci[óo]n:\s*(\d{1,3})")
_BA_DIR_RE = re.compile(r"Direcci[óo]n:\s*(.+)$")
# Título arriba de la ficha: “Título” (“Título original”)
_BA_TITULO_RE = re.compile(
    r"^[“\"«](?P<t>[^”\"»]{2,120})[”\"»]\s*"
    r"(?:\(\s*[“\"«](?P<orig>[^”\"»]{2,120})[”\"»]\s*\))?\.?$")
# El h1 es CICLO: “PELÍCULA”, y el ciclo puede traer comillas y dos puntos
# propios ("Festival “La Mujer y el Cine”: …", "Poe, Corman y Price: Gótico
# americano: …"), así que el corte va en el ÚLTIMO ": “, no en el primero.
_BA_CORTE_RE = re.compile(r":\s*(?=[“\"«])")


def _ba_dia(texto: str) -> Optional[date]:
    m = _BA_FECHA_RE.search(texto or "")
    if not m:
        return None
    mes = MESES_ES.get(m.group(2).lower())
    if not mes:
        return None
    try:
        return date(int(m.group(3)), mes, int(m.group(1)))
    except ValueError:
        return None


def _ba_hora(texto: str) -> str:
    m = _BA_HORA_RE.search(texto or "")
    return f"{int(m.group(1)):02d}:{m.group(2) or '00'}" if m else "??"


def _ba_ciclo_y_titulos(h1: str) -> tuple[str, list[str]]:
    """'Festival “La Mujer y el Cine”: “La sonriente Madame Beudet” y “París
    1900”' → ('La Mujer y el Cine', ['La sonriente Madame Beudet', 'París
    1900'])."""
    cortes = [m.start() for m in _BA_CORTE_RE.finditer(h1 or "")]
    if not cortes:
        return "", []
    ciclo = h1[:cortes[-1]].strip()
    ciclo = re.sub(r"^Festival\s+", "", ciclo).strip(" “”\"«».:")
    titulos = [t.strip() for t in
               re.findall(r"[“\"«]([^”\"»]{2,120})[”\"»]", h1[cortes[-1]:])]
    return ciclo, titulos


def _ba_fichas(ps: list[str], titulos_h1: list[str]) -> list[dict]:
    """Bloques de ficha técnica de la página del evento → una peli por bloque.

    Dos formatos conviven: el programa doble escribe el título arriba de cada
    ficha, y la función simple no lo escribe (el título está sólo en el h1).
    """
    fichas: list[dict] = []
    for i, t in enumerate(ps):
        m = _BA_PAIS_ANIO_RE.match(t)
        if not m:
            continue
        dur: Optional[int] = None
        director = ""
        for sig in ps[i + 1:i + 4]:
            md = _BA_DUR_RE.search(sig)
            if md and dur is None:
                dur = int(md.group(1))
            mdir = _BA_DIR_RE.search(sig)
            if mdir and not director:
                director = mdir.group(1).strip(" .")
        # Sin dirección no es una ficha: "Buenos Aires, 2026" de un copete no
        # tiene por qué convertirse en una función.
        if not director:
            continue
        titulo = original = ""
        if i:
            mt = _BA_TITULO_RE.match(ps[i - 1])
            if mt:
                titulo = mt.group("t").strip()
                original = (mt.group("orig") or "").strip()
        fichas.append({"title": titulo, "original_title": original,
                       "country": m.group("pais").strip(), "year": int(m.group("anio")),
                       "duration": dur, "director": director})
    # Las fichas sin título propio se completan con los títulos del h1, en orden.
    sin_titulo = [f for f in fichas if not f["title"]]
    if sin_titulo and len(sin_titulo) == len(titulos_h1):
        for f, t in zip(sin_titulo, titulos_h1):
            f["title"] = t
    elif len(sin_titulo) == 1 and titulos_h1:
        sin_titulo[0]["title"] = titulos_h1[0]
    return [f for f in fichas if f["title"]]


def _parse_ba_evento(soup, url: str, hoy: date, fin: date) -> list[Screening]:
    h1 = soup.find("h1")
    ciclo, titulos_h1 = _ba_ciclo_y_titulos(h1.get_text(" ", strip=True) if h1 else "")

    # Fechas: el evento las lista todas (las pasadas quedan en el HTML detrás de
    # un "Mostrar fechas pasadas", pero la ventana las descarta sola).
    fechas: list[tuple[date, str]] = []
    for li in soup.find_all("li", class_="list-group-item"):
        pf = li.find("p", class_="fecha")
        tm = li.find("time")
        if not pf or not tm:
            continue
        d = _ba_dia(pf.get_text(" ", strip=True))
        if d and hoy <= d <= fin:
            fechas.append((d, _ba_hora(tm.get_text(" ", strip=True))))
    if not fechas:
        return []

    # La reserva es un producto de Amigos; si el evento no lo linkea, queda la
    # ficha del museo, que igual explica cómo reservar.
    a = soup.find("a", href=re.compile(r"amigosdelbellasartes\.org\.ar/producto/"))
    ticket_url = a["href"].split("?")[0] if a else url

    fichas = _ba_fichas([p.get_text(" ", strip=True) for p in soup.find_all("p")],
                        titulos_h1)
    if not fichas:
        # Sin ficha técnica igual publicamos la función: el título del h1 es lo
        # mínimo que le sirve a alguien que quiere ir.
        fichas = [{"title": t, "original_title": "", "country": "", "year": None,
                   "duration": None, "director": ""} for t in titulos_h1]

    out: list[Screening] = []
    for d, hora in fechas:
        for f in fichas:
            out.append(Screening(
                cine=BA_CINE, title=f["title"], fecha=d.isoformat(), hora=hora,
                ticket_url=ticket_url, ciclo=ciclo, director=f["director"],
                country=f["country"], year=f["year"], duration=f["duration"],
                original_title=f["original_title"],
            ))
    return out


# "Viernes 21 de agosto, 18h y sábado 12 de septiembre, 18h" — la línea de
# fechas de cada película en la grilla de Amigos. Sin año: lo resolvemos contra
# la ventana, como el resto de los cines que publican "día de mes" pelado.
_BA_FUNCION_RE = re.compile(
    r"(?:lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo)\s+(\d{1,2})\s+de\s+"
    r"([a-záéíóúñ]+)\s*,?\s*(?:a\s+las\s+)?(\d{1,2})(?:[.:](\d{2}))?\s*h",
    re.IGNORECASE)


def _ba_fichas_productos() -> dict:
    """slug de producto → fichas técnicas, desde la tienda de Amigos.

    La Store API de WooCommerce es pública (sin credenciales) y la descripción
    del producto trae la ficha en el mismo formato que la página del museo, así
    que la parsea el mismo código. Lo que el producto NO tiene es la fecha.
    """
    url = f"{BA_AMIGOS}/wp-json/wc/store/v1/products?category={BA_AMIGOS_CAT}&per_page=100"
    try:
        data = json.loads(fetch_bytes(url).decode("utf-8", errors="replace"))
    except Exception:
        return {}
    out: dict = {}
    for p in data or []:
        soup = BeautifulSoup(p.get("description") or "", "html.parser")
        # La ficha va como UN párrafo con <br> entre líneas ("EE. UU., 1964<br>
        # Duración: 81′<br>Dirección: Roger Corman"), así que el corte es el <br>
        # y no el <p> como en la página del museo.
        for br in soup.find_all("br"):
            br.replace_with("\n")
        lineas = [l.strip() for l in soup.get_text("\n").split("\n") if l.strip()]
        out[p.get("slug", "")] = _ba_fichas(lineas, [p.get("name", "")])
    return out


def _scrape_ba_amigos(hoy: date, fin: date) -> list[Screening]:
    """La landing del ciclo vigente en Amigos del Bellas Artes.

    Es la única fuente que tiene el ciclo COMPLETO en una sola página —cada
    película con todas sus fechas—, así que sirve de red por si la agenda del
    museo no contesta (las dos están detrás de Cloudflare y la IP del runner no
    siempre pasa). No cubre las funciones especiales: ésas están sólo en la
    agenda del museo.

    Si la landing no contesta, la excepción sube: scrape_bellasartes la anota
    como motivo.
    """
    soup = fetch_html(f"{BA_AMIGOS}/cine/")
    fichas = _ba_fichas_productos()

    out: list[Screening] = []
    vistos: set = set()
    for a in soup.find_all("a", href=re.compile(r"/producto/")):
        href = a["href"].split("?")[0]
        slug = href.rstrip("/").rsplit("/", 1)[-1]
        if slug in vistos:
            continue
        vistos.add(slug)
        # La tarjeta: el ciclo en mayúsculas, el título, y la línea de fechas.
        card = a
        for _ in range(8):
            card = card.parent
            if card is None:
                break
            if len(card.get_text(" ", strip=True)) > 120:
                break
        if card is None:
            continue
        texto = re.sub(r"\s+", " ", card.get_text(" ", strip=True))
        funciones = _BA_FUNCION_RE.findall(texto)
        if not funciones:
            continue
        for f in fichas.get(slug, []):
            for dia, mes_txt, hh, mm in funciones:
                mes = MESES_ES.get(mes_txt.lower())
                if not mes:
                    continue
                d = _fecha_en_ventana(int(dia), mes, hoy, fin)
                if not d:
                    continue
                out.append(Screening(
                    cine=BA_CINE, title=f["title"], fecha=d.isoformat(),
                    hora=f"{int(hh):02d}:{mm or '00'}", ticket_url=href,
                    ciclo=_ba_ciclo_de_tarjeta(texto), director=f["director"],
                    country=f["country"], year=f["year"], duration=f["duration"],
                    original_title=f["original_title"]))
    return out


def _ba_ciclo_de_tarjeta(texto: str) -> str:
    """La tarjeta abre con el ciclo en mayúsculas ("POE, CORMAN Y PRICE: GÓTICO
    AMERICANO") y sigue con el título de la película."""
    m = re.match(r"^([A-ZÁÉÍÓÚÑÜ0-9][^a-z]{6,80}?)\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]", texto)
    if not m:
        return ""
    return _title_case_ciclo(m.group(1).strip(" :·-"))


def _title_case_ciclo(s: str) -> str:
    """"POE, CORMAN Y PRICE: GÓTICO AMERICANO" → "Poe, Corman y Price: Gótico
    americano", que es como lo escribe el museo.

    Antes de los dos puntos va el nombre del ciclo (nombres propios, cada
    palabra en mayúscula); después va un subtítulo, que se escribe como una
    frase. Sin esto las dos fuentes abrirían dos ciclos distintos en la web.
    """
    chicas = {"y", "de", "del", "la", "el", "los", "las", "en", "a", "con"}

    def cap(w):
        return w[:1].upper() + w[1:]

    partes = []
    for n, parte in enumerate(s.lower().split(":")):
        ws = parte.split()
        if not ws:
            continue
        if n == 0:
            partes.append(" ".join(w if i and w in chicas else cap(w)
                                   for i, w in enumerate(ws)))
        else:
            partes.append(" ".join([cap(ws[0])] + ws[1:]))
    return ": ".join(partes)


def _fecha_en_ventana(dia: int, mes: int, hoy: date, fin: date) -> Optional[date]:
    """(día, mes) sin año → la fecha concreta que cae en la ventana."""
    for anio in (hoy.year, hoy.year + 1):
        try:
            cand = date(anio, mes, dia)
        except ValueError:
            continue
        if hoy <= cand <= fin:
            return cand
    return None


def scrape_bellasartes(semanas: int = 9) -> list[Screening]:
    hoy = date.today()
    fin = hoy + timedelta(weeks=semanas)

    # /agenda/AAAA/M/D/ es una vista "desde esa fecha": devuelve las próximas
    # ~45 actividades, no las de ese día. Con un salto semanal se barre toda la
    # ventana sin depender de que la home de la agenda llegue tan lejos.
    #
    # Las dos fuentes están detrás de Cloudflare y cualquiera puede no
    # contestar. Antes eso no dejaba rastro: el cero de un ciclo terminado y el
    # de una agenda bloqueada se veían igual en el log. Ahora lo que no se pudo
    # leer queda en FUENTES_CAIDAS con el motivo.
    urls: list[str] = []
    vistos: set[str] = set()
    agenda_leida = 0
    motivo_agenda = ""
    d = hoy
    while d <= fin:
        try:
            soup = fetch_html(f"{BA_BASE}/agenda/{d.year}/{d.month}/{d.day}/")
        except Exception as e:
            motivo_agenda = motivo_agenda or _ba_motivo(e)
            d += timedelta(days=14)
            continue
        if _CF_CHALLENGE_RE.search(str(soup)[:4000]):
            motivo_agenda = motivo_agenda or "challenge de Cloudflare"
            d += timedelta(days=14)
            continue
        agenda_leida += 1
        for card in soup.find_all("article", class_="card"):
            badge = card.find("span", class_="badge")
            if not badge or badge.get_text(strip=True).lower() != BA_BADGE:
                continue
            a = card.find("a", href=True)
            if not a:
                continue
            u = a["href"]
            if not u.startswith("http"):
                u = BA_BASE + ("" if u.startswith("/") else "/") + u
            u = u.split("?")[0].split("#")[0]
            if u not in vistos:
                vistos.add(u)
                urls.append(u)
        d += timedelta(days=14)

    out: list[Screening] = []
    seen: set = set()
    for u in urls[:40]:
        try:
            esoup = fetch_html(u)
        except Exception:
            continue
        for s in _parse_ba_evento(esoup, u, hoy, fin):
            key = (s.title.lower(), s.fecha, s.hora)
            if key in seen:
                continue
            seen.add(key)
            out.append(s)

    problemas: list[str] = []
    if not agenda_leida:
        problemas.append(f"la agenda del museo no contestó ({motivo_agenda})")

    # Red de la grilla de Amigos: agrega lo que la agenda del museo no haya
    # devuelto (una tarjeta que todavía no publicaron, o un día que Cloudflare
    # no nos dejó ver). La agenda manda: acá sólo entra lo que falta.
    try:
        for s in _scrape_ba_amigos(hoy, fin):
            key = (s.title.lower(), s.fecha, s.hora)
            if key in seen:
                continue
            seen.add(key)
            out.append(s)
    except Exception as e:
        problemas.append(f"la grilla de Amigos no contestó ({_ba_motivo(e)})")
    if problemas:
        print(f"[bellas artes: {'; '.join(problemas)}]", end=" ", flush=True)
        marcar_fuente_caida(BA_CINE, "; ".join(problemas))
    return out


def _ba_motivo(e: Exception) -> str:
    """"HTTP 403" para un rechazo (el challenge de Cloudflare viene así), el
    tipo de error para lo demás (timeout, DNS)."""
    code = getattr(e, "code", None)
    return f"HTTP {code}" if code else type(e).__name__


# ---------------------------------------------------------------------------
# Museo Moderno: museomoderno.org/agenda (WordPress + JetEngine)
# ---------------------------------------------------------------------------
# El Moderno no tiene cartelera fija: proyecta en su Auditorio (Av. San Juan
# 350) cuando arma un ciclo, como "El cine es otra cosa" (23 al 25/10/2026).
# Todo sale de la agenda del museo, que mezcla cine con visitas guiadas,
# talleres y música; cada tarjeta trae su "Tipo de evento" y "Cine" es el
# criterio, igual que el badge del Bellas Artes.
#
# Qué sale de dónde:
#   - La agenda (/agenda/) lista sólo lo vigente, de a 10 tarjetas. Las páginas
#     siguientes se piden con ?jsf=jet-engine:aplicarbusqueda&pagenum=N (es el
#     "Cargar más" de JetSmartFilters). Se recorre entera y se filtra por la
#     etiqueta de la tarjeta, y además se pide la vista ya filtrada por "Cine":
#     son dos caminos distintos, así que si el museo toca uno queda el otro.
#   - La página del evento trae las fechas en un campo estructurado ("Fechas
#     recurrentes: Viernes 23/10/26 19:00"). Es lo único con fecha Y hora que
#     no está escrito a mano, así que manda.
#   - El texto del evento, escrito a mano, dice qué se pasa cada día: un
#     encabezado "Sábado 24 de octubre de 2026" y abajo la ficha ("–Los cruces",
#     "2025", ..., "83 min", "Dirección: Julián Galay").
#
# Lo que no se puede leer con seguridad NO se publica. Una película es un
# título con el año en la línea de abajo y, cerca, la duración o la dirección.
# Un día sin película (la charla de Silvia Rivas del 23/10, que recorre sus
# videoinstalaciones: tienen año pero no duración ni director) queda afuera, y
# también varias películas en varias fechas sin decir cuál va cuándo. Todo eso
# sale avisado en el log. Si el museo publica una función en otro formato, va
# a data/manual_screenings.json.
#
# Antes de este ciclo el museo cargaba sus proyecciones como "Programas
# públicos" y en prosa (Mirko Stopar en abril de 2026, Painlevé y Prouvost en
# agosto), sin ficha ni etiqueta de cine: ésas no las levanta el scraper.

MODERNO_CINE = "Museo Moderno"
MODERNO_BASE = "https://museomoderno.org"
MODERNO_AGENDA = f"{MODERNO_BASE}/agenda/"
MODERNO_TIPO = "cine"
_MODERNO_JSF = "jsf=jet-engine:aplicarbusqueda"
_MODERNO_MAX_PAGINAS = 10

# "Viernes 23/10/26 19:00", el campo "Fechas recurrentes" del evento.
_MODERNO_FECHA_HORA_RE = re.compile(
    r"(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})\s+(\d{1,2})[:.](\d{2})")
# Encabezado de un día en el texto: "Sábado 24 de octubre de 2026". Anclado a
# la línea entera: "Viernes 23 y sábado 24 de octubre, 19 h" es el resumen
# del copete, no el comienzo del programa de un día.
_MODERNO_DIA_RE = re.compile(
    r"^(?:(?:lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo),?\s+)?"
    r"(\d{1,2})\s+de\s+([a-záéíóúñ]+)(?:,?\s+(?:de\s+)?(\d{4}))?\.?$", re.IGNORECASE)
# La hora suelta abajo del encabezado: "19 h", "18.30 h", "19:00 hs".
_MODERNO_HORA_RE = re.compile(
    r"^(\d{1,2})(?:[:.](\d{2}))?\s*(?:h|hs|horas)\.?$", re.IGNORECASE)
_MODERNO_ANIO_RE = re.compile(r"^((?:18|19|20)\d{2})\.?$")
_MODERNO_DUR_RE = re.compile(r"\b(\d{1,3})\s*(?:min\b|minutos\b|['′’])", re.IGNORECASE)
# "Dirección: Gustavo Fontán", "Dirección, textos y diseño sonoro: Julián Galay"
_MODERNO_DIR_RE = re.compile(
    r"^(?:Direcci[óo]n|Dirigida\s+por|Realizaci[óo]n)\b[^:]{0,60}:\s*(.+)$", re.IGNORECASE)
# Líneas que son un rótulo de la ficha y no un título: "Presenta: Fulano",
# "Sinopsis:", "Producción: …".
_MODERNO_ROTULO_RE = re.compile(
    r"^(?:presenta|sinopsis|introducci[óo]n|direcci[óo]n|producci[óo]n|guion|"
    r"gui[óo]n|fotograf[íi]a|montaje|edici[óo]n|sonido|m[úu]sica|imagen|c[áa]mara|"
    r"elenco|int[ée]rpretes|curadur[íi]a|entradas?)\b", re.IGNORECASE)
_MODERNO_TICKET_RE = re.compile(
    r"entradasba|entradas?\b|ticket|passline|eventbrite|alternativateatral",
    re.IGNORECASE)


def _moderno_agenda_url(pagina: int, solo_cine: bool) -> str:
    params = []
    if pagina > 1 or solo_cine:
        params.append(_MODERNO_JSF)
    if solo_cine:
        params.append("meta=tipo-de-evento:Cine")
    if pagina > 1:
        params.append(f"pagenum={pagina}")
    return MODERNO_AGENDA + ("?" + "&".join(params) if params else "")


def _moderno_tarjetas(soup) -> tuple[list[dict], int]:
    """Las tarjetas de una página de la agenda y cuántas páginas hay."""
    grilla = soup.find(attrs={"data-pages": True})
    try:
        paginas = int(grilla["data-pages"]) if grilla else 1
    except (TypeError, ValueError):
        paginas = 1
    out = []
    for item in soup.select("div.jet-listing-grid__item[data-post-id]"):
        etiqueta = item.select_one(".jet-listing-dynamic-field__content")
        a = item.select_one("h2 a[href]") or item.find(
            "a", href=re.compile(r"/agenda/[^/?#]+/?$"))
        if not a:
            continue
        out.append({
            "id": item["data-post-id"],
            "tipo": etiqueta.get_text(" ", strip=True) if etiqueta else "",
            "url": a["href"].split("?")[0].split("#")[0],
            "titulo": a.get_text(" ", strip=True),
        })
    return out, paginas


def _moderno_eventos_de_cine() -> Optional[list[str]]:
    """URLs de los eventos vigentes de tipo Cine. None si la agenda no contesta."""
    urls: list[str] = []
    vistos: set = set()
    contesto = False
    for solo_cine in (False, True):
        pagina, paginas = 1, 1
        while pagina <= min(paginas, _MODERNO_MAX_PAGINAS):
            try:
                soup = fetch_html(_moderno_agenda_url(pagina, solo_cine))
            except Exception:
                break
            tarjetas, paginas = _moderno_tarjetas(soup)
            contesto = contesto or bool(tarjetas) or soup.find(
                attrs={"data-pages": True}) is not None
            for t in tarjetas:
                if t["tipo"].strip().lower() != MODERNO_TIPO or t["id"] in vistos:
                    continue
                vistos.add(t["id"])
                urls.append(t["url"])
            pagina += 1
    return urls if contesto else None


def _moderno_lineas(el) -> list[str]:
    """El texto de un bloque partido por sus <br>, una línea por renglón.

    Se arma con get_text(""): el guion de la ficha viene en otro <span> pegado
    al título ("–" + "Los cruces") y con un separador quedaría "– Los cruces"
    en unas fichas y "–Los cruces" en otras. Los <br> se marcan antes de leer
    y se desenvuelven sin borrarlos, porque html.parser a veces mete adentro
    del <br> lo que sigue (<br><strong>Presenta…</strong></br>).
    """
    for br in el.find_all("br"):
        br.insert_before("\n")
        br.unwrap()
    texto = el.get_text("").replace("\xa0", " ")
    return [re.sub(r"\s+", " ", l).strip() for l in texto.split("\n") if l.strip()]


_MODERNO_BLOQUES = ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li")


def _moderno_es_bloque(el) -> bool:
    """Los pedazos del texto del evento, en orden: títulos, párrafos, ítems,
    los botones de Elementor ("¡Conseguí tus entradas!", que van sueltos y no
    adentro de un párrafo) y los cuadros de texto de Elementor sin <p>."""
    if el.name in _MODERNO_BLOQUES:
        return el.find_parent(["p", "li"]) is None
    if el.name == "a":
        return el.has_attr("href") and el.find_parent(list(_MODERNO_BLOQUES)) is None
    if el.name == "div" and "elementor-widget-container" in (el.get("class") or []):
        widget = el.parent
        return (widget is not None
                and "elementor-widget-text-editor" in (widget.get("class") or [])
                and el.find(list(_MODERNO_BLOQUES)) is None)
    return False


def _moderno_dia(linea: str, hoy: date, fin: date) -> Optional[date]:
    m = _MODERNO_DIA_RE.match(linea)
    if not m:
        return None
    mes = MESES_ES.get(m.group(2).lower())
    if not mes:
        return None
    if m.group(3):
        try:
            return date(int(m.group(3)), mes, int(m.group(1)))
        except ValueError:
            return None
    return _fecha_en_ventana(int(m.group(1)), mes, hoy, fin)


def _moderno_titulo_ficha(linea: str) -> str:
    """'–Los cruces' → 'Los cruces'. Vacío si la línea no puede ser un título."""
    t = re.sub(r"^[\s–—\-•·]+", "", linea).strip().rstrip(",;:").strip()
    if not t or len(t) > 120 or linea.rstrip().endswith(":"):
        return ""
    if _MODERNO_ROTULO_RE.match(t) or _MODERNO_HORA_RE.match(t) or _MODERNO_ANIO_RE.match(t):
        return ""
    if _MODERNO_DIA_RE.match(t) or _MODERNO_DUR_RE.search(t):
        return ""
    return t


def _moderno_fichas(lineas: list[str]) -> list[dict]:
    """Las películas de un tramo de texto.

    Una ficha empieza con el título y, en la línea de abajo, el año sólo
    ("–La orilla que se abisma" / "2008"). Es película si además trae la
    duración ("64 min") o la dirección: las videoinstalaciones de una charla
    de artista también tienen título y año, y no son funciones.
    """
    inicios = [i for i in range(1, len(lineas))
               if _MODERNO_ANIO_RE.match(lineas[i]) and _moderno_titulo_ficha(lineas[i - 1])]
    fichas = []
    for n, i in enumerate(inicios):
        hasta = inicios[n + 1] - 1 if n + 1 < len(inicios) else len(lineas)
        duracion: Optional[int] = None
        director = ""
        for j, l in enumerate(lineas[i + 1:hasta]):
            md = _MODERNO_DUR_RE.search(l)
            if md and duracion is None and j < 8 and 1 <= int(md.group(1)) <= 600:
                duracion = int(md.group(1))
            mdir = _MODERNO_DIR_RE.match(l)
            if mdir and not director:
                director = mdir.group(1).strip(" .")
        if duracion is None and not director:
            continue
        fichas.append({"title": _moderno_titulo_ficha(lineas[i - 1]),
                       "year": int(_MODERNO_ANIO_RE.match(lineas[i]).group(1)),
                       "duration": duracion, "director": director})
    return fichas


def _moderno_programa(contenido, hoy: date, fin: date) -> tuple[list[dict], dict]:
    """El texto del evento en tramos: lo de antes del primer día y uno por día.

    Devuelve (fichas sin día, {fecha: {"hora", "fichas", "ticket"}}). Un
    encabezado que no es un día ("El paisaje que piensa", "Créditos") cierra
    el día en curso si es del mismo nivel o más grande, para que las fichas de
    un apéndice no se le peguen al último día; uno más chico (un h5 con el
    título de la película adentro de un día en h4) no lo cierra.
    """
    tramos: list[dict] = [{"fecha": None, "nivel": 0, "lineas": [], "ticket": ""}]
    nivel_dia = 0
    for el in contenido.find_all(_moderno_es_bloque):
        anclas = [el] if el.name == "a" else el.find_all("a", href=True)
        links = [a["href"] for a in anclas
                 if _MODERNO_TICKET_RE.search(a.get_text(" ", strip=True) + " " + a["href"])]
        if el.name == "a":
            if links and not tramos[-1]["ticket"]:
                tramos[-1]["ticket"] = links[0]
            continue
        lineas = _moderno_lineas(el)
        es_titulo = el.name[0] == "h"
        nivel = int(el.name[1]) if es_titulo else 0
        d = _moderno_dia(lineas[0], hoy, fin) if len(lineas) == 1 else None
        if d:
            nivel_dia = nivel
            tramos.append({"fecha": d, "nivel": nivel, "lineas": [], "ticket": ""})
        elif es_titulo and tramos[-1]["fecha"] and nivel_dia and nivel <= nivel_dia:
            tramos.append({"fecha": None, "nivel": nivel, "lineas": lineas, "ticket": ""})
        else:
            tramos[-1]["lineas"].extend(lineas)
        if links and not tramos[-1]["ticket"]:
            tramos[-1]["ticket"] = links[0]

    sin_dia: list[dict] = []
    dias: dict = {}
    for t in tramos:
        if t["fecha"] is None:
            sin_dia.extend(_moderno_fichas(t["lineas"]))
            continue
        hora = ""
        for l in t["lineas"][:3]:
            mh = _MODERNO_HORA_RE.match(l)
            if mh:
                hora = f"{int(mh.group(1)):02d}:{mh.group(2) or '00'}"
                break
        dias[t["fecha"]] = {"hora": hora, "fichas": _moderno_fichas(t["lineas"]),
                            "ticket": t["ticket"]}
    return sin_dia, dias


def _moderno_fechas(soup) -> list[tuple[date, str]]:
    """Las fechas con hora del campo "Fechas recurrentes" de la página."""
    out = []
    for item in soup.select(".jet-listing-dynamic-repeater__item"):
        m = _MODERNO_FECHA_HORA_RE.search(item.get_text(" ", strip=True))
        if not m:
            continue
        dia, mes, anio, hh, mm = m.groups()
        anio = int(anio) + (2000 if len(anio) == 2 else 0)
        try:
            out.append((date(anio, int(mes), int(dia)), f"{int(hh):02d}:{mm}"))
        except ValueError:
            continue
    return sorted(set(out))


def _moderno_ciclo(titulo: str) -> str:
    """'El cine es otra cosa 2026' → 'El cine es otra cosa'."""
    return re.sub(r"\s+(?:19|20)\d{2}$", "", re.sub(r"\s+", " ", titulo or "")).strip()


def _moderno_ciclo_de(ciclo: str, pelicula: str) -> str:
    """Sin ciclo cuando el evento es la película misma: "Zama" o "Proyección:
    Zama" no son un ciclo."""
    c, t = titulo_norm(ciclo), titulo_norm(pelicula)
    return "" if t and (c == t or c.endswith(" " + t)) else ciclo


def _parse_moderno_evento(soup, url: str, hoy: date, fin: date) -> list[Screening]:
    h1 = soup.find("h1")
    titulo = h1.get_text(" ", strip=True) if h1 else ""
    ciclo = _moderno_ciclo(titulo)
    contenido = soup.select_one(".elementor-widget-theme-post-content") or soup
    sin_dia, dias = _moderno_programa(contenido, hoy, fin)
    # El link de entradas de un día manda; si el día no tiene, el primero del
    # evento (suele ser uno solo para todo el ciclo); si no hay, la página.
    ticket_evento = next(
        (a["href"] for a in contenido.find_all("a", href=True)
         if _MODERNO_TICKET_RE.search(a.get_text(" ", strip=True) + " " + a["href"])), "")

    # Fecha y hora: las del campo estructurado. Si el evento no lo tiene (los
    # de rango, "De 18/7 a 2/8"), las de los encabezados con su "19 h".
    fechas = _moderno_fechas(soup)
    if not fechas:
        fechas = sorted((d, p["hora"]) for d, p in dias.items() if p["hora"])

    avisos = []
    out: list[Screening] = []
    for d, hora in fechas:
        if not (hoy <= d <= fin):
            continue
        if dias:
            programa = dias.get(d)
            if programa is None:
                avisos.append(f"{d.isoformat()} no aparece en el texto")
                continue
            fichas, ticket = programa["fichas"], programa["ticket"]
            if not fichas:
                avisos.append(f"{d.isoformat()} {hora} sin película (¿charla?)")
                continue
        else:
            # Sin un programa por día, las películas del texto valen para todas
            # las fechas sólo si no hay que adivinar: una película (que se
            # repite) o un programa en una sola fecha.
            fichas, ticket = sin_dia, ""
            if not fichas:
                avisos.append(f"{d.isoformat()} {hora} sin ficha de película")
                continue
            if len(fichas) > 1 and len(fechas) > 1:
                avisos.append(f"{len(fichas)} películas en {len(fechas)} fechas "
                              f"sin decir cuál va cuándo")
                break
        for f in fichas:
            out.append(Screening(
                cine=MODERNO_CINE, title=f["title"], fecha=d.isoformat(), hora=hora,
                ticket_url=ticket or ticket_evento or url,
                ciclo=_moderno_ciclo_de(ciclo, f["title"]),
                director=f["director"], year=f["year"], duration=f["duration"]))
    for a in avisos:
        print(f"  · [Moderno] «{titulo}»: {a}, queda afuera", flush=True)
    return out


def scrape_moderno(semanas: int = 9) -> list[Screening]:
    hoy = date.today()
    fin = hoy + timedelta(weeks=semanas)
    urls = _moderno_eventos_de_cine()
    if urls is None:
        marcar_fuente_caida(MODERNO_CINE, "la agenda no contesta")
        return []
    out: list[Screening] = []
    vistas: set = set()
    for u in urls[:20]:
        try:
            soup = fetch_html(u)
        except Exception:
            marcar_fuente_caida(MODERNO_CINE, f"no se pudo leer {u}")
            continue
        for s in _parse_moderno_evento(soup, u, hoy, fin):
            key = (s.title.lower(), s.fecha, s.hora)
            if key not in vistas:
                vistas.add(key)
                out.append(s)
    return out


# ---------------------------------------------------------------------------
# Funciones manuales — data/manual_screenings.json
# ---------------------------------------------------------------------------
# Escape genérico para lo que ningún scraper puede sacar solo: festivales que
# publican la grilla en prosa (los cortos de Bendita Tú viven dentro de un
# párrafo, no en cards), programas dobles que el sitio escribe como un único
# título, o un cine que rompió justo antes de una función importante.
#
# Ya existían overrides por cine (lorca_manual, museo_manual, cb_manual); éste
# sirve para CUALQUIER sala y además puede DESCARTAR funciones mal scrapeadas,
# que es lo que los otros no saben hacer.
#
# Shape:
#   {"screenings": [ {cine, title, fecha, hora, ...campos de Screening} ],
#    "descartar":  [ {cine, fecha, hora?, title_contiene} ]}
#
# El Letterboxd de estas funciones va en data/metadata_overrides.json, que es
# donde vive ese dato para todo el resto de la cartelera.

MANUAL_PATH = Path(__file__).parent / "data" / "manual_screenings.json"


def _load_manual() -> dict:
    if not MANUAL_PATH.exists():
        return {}
    try:
        return json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[manual] manual_screenings.json ilegible: {e}", flush=True)
        return {}


def scrape_manual(semanas: int = 9) -> list[Screening]:
    """Funciones cargadas a mano, filtradas a [hoy, hoy+semanas]. Las viejas se
    caen solas: no hace falta limpiar el archivo cada mes."""
    data = _load_manual()
    today = date.today()
    end = today + timedelta(weeks=semanas)

    result: list[Screening] = []
    for item in data.get("screenings", []):
        try:
            d = date.fromisoformat(item["fecha"])
        except (KeyError, ValueError):
            continue
        if not (today <= d <= end):
            continue
        result.append(Screening(
            cine=item.get("cine", ""),
            title=item.get("title", ""),
            fecha=item["fecha"],
            hora=item.get("hora", "??"),
            ticket_url=item.get("ticket_url", ""),
            ciclo=item.get("ciclo", ""),
            director=item.get("director", ""),
            country=item.get("country", ""),
            year=item.get("year"),
            duration=item.get("duration"),
            original_title=item.get("original_title", ""),
        ))
    return [s for s in result if s.cine and s.title]


def descartar_manual(screenings: list) -> tuple[list, int]:
    """Saca de la lista las funciones marcadas en `descartar`. Devuelve
    (lista filtrada, cuántas se sacaron).

    Matchea por cine + fecha + substring del título (case-insensitive), con
    hora opcional. Es para funciones que el scraper trae MAL — p.ej. el Museo
    del Cine mete un programa doble en un solo título — y que se reemplazan por
    entradas correctas en `screenings`.
    """
    reglas = _load_manual().get("descartar", [])
    if not reglas:
        return screenings, 0

    def descartada(s) -> bool:
        cine = s.cine if hasattr(s, "cine") else s.get("cine", "")
        fecha = s.fecha if hasattr(s, "fecha") else s.get("fecha", "")
        hora = s.hora if hasattr(s, "hora") else s.get("hora", "")
        title = s.title if hasattr(s, "title") else s.get("title_es", "")
        for r in reglas:
            if r.get("cine") and r["cine"] != cine:
                continue
            if r.get("fecha") and r["fecha"] != fecha:
                continue
            if r.get("hora") and r["hora"] != hora:
                continue
            frag = (r.get("title_contiene") or "").lower()
            if frag and frag not in (title or "").lower():
                continue
            return True
        return False

    filtradas = [s for s in screenings if not descartada(s)]
    return filtradas, len(screenings) - len(filtradas)


def titulo_norm(t: str) -> str:
    """Título para comparar: sin tildes, caja ni puntuación.

    El apóstrofo se borra en vez de separar: el curvo ("d’une") no pasa a
    ASCII y el recto ("d'une") partiría la palabra en dos."""
    t = re.sub(r"['’‘`´]", "", t or "")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", t.lower()))


def misma_pelicula(a: str, b: str) -> bool:
    """¿Dos títulos ya normalizados (titulo_norm) son la misma película?

    Alcanza con que uno contenga al otro: la guía de FIC.UBA escribe "La perra"
    y el CTBA "La Perra"; Cacodelphia le pega el festival al título. El mínimo
    de largo es para que un título corto ("Oca") no se coma a otro que lo
    contenga de casualidad."""
    if a == b:
        return True
    corto, largo = sorted((a, b), key=len)
    return len(corto) >= 8 and f" {corto} " in f" {largo} "


# Ninguna bandera en la web, venga del cine que venga: Mateo nunca las pidió
# ("sacar las banderas siempre que haya", 12/11/2026). El post del Cosmos de la
# semana del 12/11 se las pegó a los títulos ("🎬 🇷🇴 KONTINENTAL '25") y
# salieron a la web y a las stories. Además, como la bandera quedaba de primera
# palabra, el artículo que seguía salía en minúscula ("🇦🇷 la Casa") y la
# búsqueda en TMDb y Letterboxd se hacía con la bandera adentro.
_BANDERAS_RE = re.compile(
    "\U0001F3F4[\U000E0020-\U000E007F]+"                   # 🏴 con letras de etiqueta: Escocia, Gales, Inglaterra
    "|[\U0001F1E6-\U0001F1FF]\uFE0F?"                      # 🇦🇷: dos letras regionales
    "|[\U0001F3F3\U0001F3F4]\uFE0F?(?:\u200D[\u2620\u26A7\U0001F308]\uFE0F?)?"  # 🏳️ 🏴 🏳️‍🌈 🏳️‍⚧️ 🏴‍☠️
    "|[\U0001F3C1\U0001F6A9\U0001F38C]\uFE0F?"             # 🏁 🚩 🎌
)
# Los campos de texto que se publican, de un Screening o de una fila de
# cartelera.json.
_CAMPOS_SIN_BANDERAS = ("title", "title_es", "title_en", "original_title",
                        "director", "country", "ciclo")


def sin_banderas(texto: str) -> str:
    """Saca las banderas: "🇷🇴 KONTINENTAL '25" → "KONTINENTAL '25".

    Sin banderas devuelve el texto tal cual. Con, se lleva también lo que
    quedó colgando en las puntas (el espacio, un "|" o un guion que la
    separaba del título) y un paréntesis que quedó vacío. Otros emojis no son
    banderas y no se tocan."""
    if not texto or not _BANDERAS_RE.search(texto):
        return texto
    limpio = re.sub(r"\(\s*\)|\[\s*\]", " ", _BANDERAS_RE.sub(" ", texto))
    return re.sub(r"\s+", " ", limpio).strip(" |·,/-–—")


def limpiar_banderas(funcion) -> bool:
    """Le saca las banderas a los campos de texto de una función, sea un
    Screening o una fila de cartelera.json. Devuelve si cambió algo."""
    cambio = False
    for campo in _CAMPOS_SIN_BANDERAS:
        es_fila = isinstance(funcion, dict)
        valor = funcion.get(campo) if es_fila else getattr(funcion, campo, None)
        if not isinstance(valor, str) or sin_banderas(valor) == valor:
            continue
        if es_fila:
            funcion[campo] = sin_banderas(valor)
        else:
            setattr(funcion, campo, sin_banderas(valor))
        cambio = True
    return cambio


def aplicar_festivales(screenings: list, data: Optional[dict] = None) -> tuple[list, int]:
    """Durante un festival cargado a mano, la grilla manual manda en sus salas.

    Cada entrada de `festivales` (manual_screenings.json) dice un festival,
    un rango de fechas y las salas. Las funciones del festival son las de la
    grilla manual cuyo ciclo es el festival o "<festival> - <sección>"
    ("FICUBA - Foco Yasujiro Ozu"). En esas salas y fechas, cualquier
    función que NO sea de la grilla manual se va si cae en un horario de la
    grilla —la sala está con el festival— o si es una película del festival
    en esa sala —la fecha y la hora son las de la guía, no las de la sala—.

    Hace falta porque las salas publican el festival a su manera. El Cosmos
    arma la cartelera de jueves a lunes con el mismo horario todos los días
    ("Ju Vi Sá Do Lu | 18:30"), así que una película que da una sola vez
    aparecería cinco. El CTBA puso La hija cóndor en el Lugones el 30/9 a
    las 15, cuando la guía la da el 1/10 (el 30 a esa hora la sala está con
    Imperium, de 176'). Y Cacodelphia suele pegarle el festival al título.
    Lo que la sala programa por fuera del festival, en otro horario y con
    otra película, queda. Y el link de compra de lo que se va pasa a la
    función de la grilla que no tenía (mismo horario, o misma película ese
    día).
    """
    data = _load_manual() if data is None else data
    festivales = data.get("festivales", [])
    if not festivales:
        return screenings, 0

    def campo(s, attr, key):
        return getattr(s, attr) if hasattr(s, attr) else s.get(key, "")

    def del_festival(ciclo: str, fest: dict) -> bool:
        return ciclo == fest["ciclo"] or ciclo.startswith(fest["ciclo"] + " - ")

    reglas = []
    for fest in festivales:
        grilla = [m for m in data.get("screenings", []) if del_festival(m.get("ciclo", ""), fest)]
        titulos: dict[str, list[str]] = {}
        for m in grilla:
            titulos.setdefault(m["cine"], []).append(titulo_norm(m.get("title", "")))
        reglas.append((fest, titulos,
                       {(m["cine"], m["fecha"], m["hora"]) for m in grilla},
                       {(m["cine"], m["title"], m["fecha"], m["hora"], m["ciclo"]) for m in grilla}))

    def clave(s) -> tuple:
        return (campo(s, "cine", "cine"), campo(s, "title", "title_es"),
                campo(s, "fecha", "fecha"), campo(s, "hora", "hora"), campo(s, "ciclo", "ciclo"))

    def afuera(s) -> str:
        """"" si queda; "horario" o "pelicula" según por qué se va."""
        cine, title, fecha, hora, ciclo = clave(s)
        for fest, titulos, slots, propias in reglas:
            if cine not in fest["cines"] or not (fest["desde"] <= fecha <= fest["hasta"]):
                continue
            if (cine, title, fecha, hora, ciclo) in propias:
                return ""
            if (cine, fecha, hora) in slots:
                return "horario"
            t = titulo_norm(title)
            if any(misma_pelicula(t, p) for p in titulos.get(cine, [])):
                return "pelicula"
        return ""

    # Las funciones de la grilla que vinieron en la lista, por sala y día.
    de_la_grilla: dict[tuple, list] = {}
    for s in screenings:
        k = clave(s)
        if any(k in propias for _, _, _, propias in reglas):
            de_la_grilla.setdefault((k[0], k[2]), []).append(s)

    def poner_link(s, link: str) -> None:
        if hasattr(s, "ticket_url"):
            s.ticket_url = link
        else:
            s["ticket_url"] = link

    quedan = []
    for s in screenings:
        motivo = afuera(s)
        if not motivo:
            quedan.append(s)
            continue
        # La grilla se carga antes de que las salas abran la venta (MADO, en
        # diciembre para enero): si la sala publica la misma función con su
        # link y la de la grilla no lo tiene, se lo pasa. A todas las de ese
        # horario, que en una función doble es la misma entrada.
        link = campo(s, "ticket_url", "ticket_url")
        if not link:
            continue
        cine, title, fecha, hora, _ = clave(s)
        t = titulo_norm(title)
        for m in de_la_grilla.get((cine, fecha), []):
            if campo(m, "ticket_url", "ticket_url"):
                continue
            if motivo == "horario":
                if campo(m, "hora", "hora") == hora:
                    poner_link(m, link)
            elif misma_pelicula(t, titulo_norm(campo(m, "title", "title_es"))):
                poner_link(m, link)
    return quedan, len(screenings) - len(quedan)


# ---------------------------------------------------------------------------
# Festivales — un solo nombre de ciclo por festival (data/festivales.json)
# ---------------------------------------------------------------------------
# En la web, un festival de Buenos Aires es una búsqueda en la cartelera por el
# nombre literal de su ciclo ("Asterisco Festival Internacional de Cine
# LGBTIQ+"). Eso es exhaustivo sólo si todas las salas que lo pasan lo escriben
# igual, y cada una lo escribe a su manera: el MALBA con el nombre largo, otra
# sala "Asterisco" a secas, Cacodelphia pegado al título. Acá cada ciclo que
# matchee un `alias` del festival pasa a ser su `ciclo`, y la sección, si la
# hay, se conserva ("Asterisco - Competencia" → "<ciclo> - Competencia").
#
# El alias matchea por palabras enteras, sin caja ni tildes (titulo_norm), así
# que tiene que ser específico: un alias que aparezca en el ciclo de otra cosa
# le pondría a esa función el nombre del festival.

FESTIVALES_PATH = Path(__file__).parent / "data" / "festivales.json"
_SECCION_RE = re.compile(r"^(.+?)\s+[-–—]\s+(.+)$")


def _cargar_festivales() -> list:
    if not FESTIVALES_PATH.exists():
        return []
    try:
        return json.loads(FESTIVALES_PATH.read_text(encoding="utf-8")).get("festivales", [])
    except Exception as e:
        print(f"[festivales] festivales.json ilegible: {e}", flush=True)
        return []


def unificar_ciclos_festivales(screenings: list, festivales: Optional[list] = None) -> tuple[list, int]:
    """Le pone a cada función de un festival el nombre de ciclo del registro.
    Sirve para objetos Screening y para dicts. Devuelve (lista, cuántas cambió)."""
    festivales = _cargar_festivales() if festivales is None else festivales
    reglas = []
    for f in festivales:
        canonico = (f.get("ciclo") or "").strip()
        if not canonico or f.get("archivo"):
            continue
        claves = [titulo_norm(x) for x in [canonico] + list(f.get("alias", []))]
        reglas.append((canonico, [c for c in claves if c]))

    def es_de(texto: str, claves: list) -> bool:
        n = f" {titulo_norm(texto)} "
        return any(f" {c} " in n for c in claves)

    cambiadas = 0
    for s in screenings:
        ciclo = (getattr(s, "ciclo", None) if not isinstance(s, dict) else s.get("ciclo")) or ""
        if not ciclo:
            continue
        # Ya tiene el nombre del registro, con o sin sección. Hace falta
        # mirarlo antes: un nombre con guion ("Bitbang - Festival Internacional
        # de Animación") se leería como festival + sección y en cada corrida
        # sumaría otra vez la segunda mitad.
        if any(ciclo == c or ciclo.startswith(c + " - ") for c, _ in reglas):
            continue
        m = _SECCION_RE.match(ciclo)
        nuevo = None
        for canonico, claves in reglas:
            if m and es_de(m.group(1), claves):
                nuevo = f"{canonico} - {m.group(2)}"
            elif es_de(ciclo, claves):
                nuevo = canonico
            if nuevo:
                break
        if nuevo and nuevo != ciclo:
            if isinstance(s, dict):
                s["ciclo"] = nuevo
            else:
                s.ciclo = nuevo
            cambiadas += 1
    return screenings, cambiadas


# ---------------------------------------------------------------------------
# Una sola ficha por película
# ---------------------------------------------------------------------------
# Cada sala escribe la misma película a su manera, y como la ficha de la sala
# manda sobre la de Letterboxd, la misma película salía distinta según dónde
# se diera. En Madrid, La bola negra (271 funciones, un solo Letterboxd)
# aparecía como "La bola negra" y "La Bola Negra", con tres formas de escribir
# a los directores, dos países y dos duraciones.
#
# El criterio: las funciones que comparten Letterboxd son la misma película y
# muestran la misma ficha; en cada dato gana lo que dice la mayoría de las
# salas, escrito de la mejor forma en que alguna lo escribió. Los datos vacíos
# no votan y se completan con el que gane. Va por
# ciudad (el título con que se estrena cambia entre países) y al final, sobre
# la lista que se publica, para que también alcance a los overrides.

_FICHA_TEXTO = ("title_es", "title_en", "original_title", "genre")
_FICHA_LISTA = ("director", "country")     # nombres: ni el orden ni el separador cuentan
_FICHA_NUMERO = ("year", "duration")
_NUMERO_FINAL = re.compile(r"(?:^| )(\d{1,2}|i{1,3}|iv|v|vi{0,3}|ix|x)$")
_SEPARA_NOMBRES = re.compile(r"\s*(?:,|/|&|\by\b|\band\b)\s*", re.IGNORECASE)


def _ficha_clave(campo: str, valor) -> object:
    if campo in _FICHA_NUMERO:
        return valor
    if campo in _FICHA_LISTA:
        return frozenset(n for n in (titulo_norm(x) for x in _SEPARA_NOMBRES.split(str(valor))) if n)
    return titulo_norm(str(valor))


def _ficha_calidad(campo: str, valor) -> int:
    """Qué tan bien escrito está: las cadenas publican "Hope:el Primer
    Impacto" y "La Vida Es Asi", y tienen tantas funciones que por cantidad
    ganarían siempre."""
    v = str(valor)
    q = sum(1 for c in v if unicodedata.normalize("NFD", c)[0] != c)   # tildes y eñes
    if re.search(r"[:;,.]\S", v):          # sin espacio después del signo
        q -= 2
    if v.isupper():
        q -= 2
    if campo in _FICHA_LISTA and re.search(r"\by\b", v):   # "A y B" en vez de "A, B"
        q -= 1
    return q


def _ficha_ganadora(campo: str, votos: list):
    """El valor de la ficha. `votos` son pares (valor, sala): cada sala vota
    una vez, así una cadena con cien funciones no pesa más que una sala con
    dos. Entre las formas de escribir lo que ganó ("La Bola Negra" / "La bola
    negra") va la mejor escrita, después la más usada y, si empatan, la que
    tiene menos mayúsculas."""
    votos = [(v, c) for v, c in votos if v not in ("", None)]
    if not votos:
        return None
    por_clave: dict = {}
    for v, cine in votos:
        por_clave.setdefault(_ficha_clave(campo, v), []).append((v, cine))

    def peso(clave):
        pares = por_clave[clave]
        return (len({c for _, c in pares}), len(pares))

    if campo in _FICHA_NUMERO:
        return max(por_clave, key=lambda k: (peso(k), k))
    formas = [v for v, _ in por_clave[max(por_clave, key=lambda k: (peso(k), str(sorted(map(str, k)) if isinstance(k, frozenset) else k)))]]
    usos: dict = {}
    for v in formas:
        usos[v] = usos.get(v, 0) + 1
    if campo in _FICHA_LISTA:
        return max(usos, key=lambda v: (_ficha_calidad(campo, v), usos[v], str(v)))
    # En los títulos, escrito como oración ("La bola negra") antes que la forma
    # más usada: las que ponen cada palabra en mayúscula son las cadenas.
    return max(usos, key=lambda v: (_ficha_calidad(campo, v), -sum(c.isupper() for c in str(v)),
                                    usos[v], str(v)))


def unificar_fichas(screenings: list) -> int:
    """Deja una sola ficha por película entre las funciones (dicts) que
    comparten Letterboxd. Devuelve cuántas funciones cambió."""
    grupos: dict = {}
    for s in screenings:
        if s.get("letterboxd"):
            grupos.setdefault(s["letterboxd"], []).append(s)
    cambiadas = 0
    for funciones in grupos.values():
        if len(funciones) < 2:
            continue
        ficha = {c: _ficha_ganadora(c, [(f.get(c), f.get("cine")) for f in funciones])
                 for c in _FICHA_TEXTO + _FICHA_LISTA + _FICHA_NUMERO}
        # Dos títulos que sólo cambian en el número del final ("Sesión I" /
        # "Sesión II", "Parte 1" / "Parte 2") son programas distintos con el
        # mismo Letterboxd, no dos formas de escribir una película.
        finales = {m.group(1) for m in (_NUMERO_FINAL.search(titulo_norm(f.get("title_es") or ""))
                                        for f in funciones) if m}
        if len(finales) > 1:
            for c in ("title_es", "title_en", "original_title", "duration"):
                ficha[c] = None
        for f in funciones:
            tocada = False
            for campo, valor in ficha.items():
                if valor is not None and f.get(campo) != valor:
                    f[campo] = valor
                    tocada = True
            cambiadas += tocada
    return cambiadas


# ---------------------------------------------------------------------------
# Cinemark / Hoyts — API propia (bff.cinemark.com.ar)
# ---------------------------------------------------------------------------
# Cinemark y Hoyts son la misma empresa en Argentina (Cinemark Hoyts) y comparten
# backend, así que una sola API cubre las cinco salas del grupo en CABA.
#
# Reemplaza a La Nación para esas salas: trae varios días en vez de sólo hoy,
# más títulos (incluye el cine-evento: recitales, ATEEZ, Katy Perry) y ficha
# propia con director, duración y género. Cinépolis, Showcase y el Lorca no son
# del grupo y siguen por La Nación.
#
# El header `country: AR` es obligatorio — sin él la API responde 500
# "Country undefined not implemented". Y va en MAYÚSCULAS: "ar" también falla.

CINEMARKHOYTS_BFF = "https://bff.cinemark.com.ar/api"
# (theaterId, nombre en la cartelera, ticket_url)
CINEMARKHOYTS_SALAS = [
    (103, "Hoyts Abasto",           "https://www.hoyts.com.ar/"),
    (111, "Hoyts Dot",              "https://www.hoyts.com.ar/"),
    (730, "Cinemark Puerto Madero", "https://www.cinemark.com.ar/"),
    (733, "Cinemark Palermo",       "https://www.cinemark.com.ar/"),
    (734, "Cinemark Caballito",     "https://www.cinemark.com.ar/"),
]
CINEMARKHOYTS_CINES = {nombre for _, nombre, _ in CINEMARKHOYTS_SALAS}


def _cmh_get(path: str) -> Optional[dict]:
    try:
        req = urllib.request.Request(
            f"{CINEMARKHOYTS_BFF}/{path}",
            headers={"User-Agent": UA, "Accept": "application/json", "country": "AR"},
        )
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception as e:
        print(f"[cmh {path}: {type(e).__name__}]", end=" ", flush=True)
        return None


def _cmh_meta(slug: str, cache: dict) -> dict:
    """Ficha de una película: director, duración, género. Cacheada por slug."""
    if slug in cache:
        return cache[slug]
    out: dict = {}
    d = _cmh_get(f"cinema/movies/slug/{urllib.parse.quote(slug)}")
    m = (d or {}).get("data") or {}
    if m:
        for p in m.get("filmPersons") or []:
            if (p.get("personType") or "").lower() == "director":
                out["director"] = f"{p.get('firstName','')} {p.get('lastName','')}".strip()
                break
        if m.get("runTime"):
            out["duration"] = int(m["runTime"])
    cache[slug] = out
    return out


def scrape_cinemark_hoyts(semanas: int = 2) -> list[Screening]:
    today = date.today()
    end = today + timedelta(weeks=semanas)
    meta_cache: dict = {}
    result: list[Screening] = []

    for theater_id, cine, ticket_url in CINEMARKHOYTS_SALAS:
        sesiones = (_cmh_get(f"cinema/showtimes?theater={theater_id}") or {}).get("data") or []
        if not sesiones:
            print(f"[cmh {cine}: 0 funciones]", end=" ", flush=True)
            continue

        # corporateId → slug, para poder pedir la ficha de cada película.
        slugs = {
            str(m.get("corporateId")): m.get("slug", "")
            for m in ((_cmh_get(f"cinema/movies?theater={theater_id}") or {}).get("data") or [])
        }

        seen: set[tuple] = set()
        for s in sesiones:
            fecha = s.get("sessionDisplayDate") or ""
            # OJO: sessionDateTime termina en "Z" pero la hora ya viene en horario
            # de Buenos Aires (verificado contra la cartelera publicada). Convertir
            # desde UTC correría todas las funciones tres horas.
            hora = (s.get("sessionDateTime") or "")[11:16]
            title = (s.get("movieName") or "").strip()
            if not (fecha and re.fullmatch(r"\d{2}:\d{2}", hora) and title):
                continue
            try:
                d = date.fromisoformat(fecha)
            except ValueError:
                continue
            if not (today <= d <= end):
                continue
            # La misma película a la misma hora en dos salas es una sola función
            # para la cartelera.
            key = (title, fecha, hora)
            if key in seen:
                continue
            seen.add(key)

            meta = _cmh_meta(slugs.get(str(s.get("corporateId")), ""), meta_cache) \
                if slugs.get(str(s.get("corporateId"))) else {}
            result.append(Screening(
                cine=cine,
                title=title,
                fecha=fecha,
                hora=hora,
                ticket_url=ticket_url,
                director=meta.get("director", ""),
                duration=meta.get("duration"),
            ))
    return result


# ---------------------------------------------------------------------------
# Peña sin cadenas — Hasta Trilce (vía alternativateatral.com)
# ---------------------------------------------------------------------------
# Fernando Martín Peña proyecta en fílmico todos los martes en Hasta Trilce.
# La gracia del ciclo es que NO se anuncia qué se da: son dos películas sorpresa
# por noche. Por eso el título, el director y el año son fijos — no hay nada que
# scrapear ahí, y ponerle un título real sería inventarlo.
#
# Las funciones salen del endpoint que usa el propio formulario de compra, que
# devuelve JSON limpio con las que están A LA VENTA:
#     {"funciones": [{"descripcion": "martes 04/08/2026 - 19:00 hs",
#                     "fecha": "04/08/2026", "id": "130899"}, ...]}
# La ficha del espectáculo también publica la grilla ("Martes - 19:00 hs y 21:00
# hs - Del 04/08 al 22/12"), pero de ahí saldrían martes hasta diciembre que
# todavía no existen. El endpoint dice lo que se puede comprar hoy.

PENA_OBRA_ID = "75124"
PENA_API = ("https://publico1.alternativateatral.com/api/formulario-localidades.asp"
            f"?id={PENA_OBRA_ID}&o=14&m=&c=&_=1")
PENA_ENTRADAS = (f"https://publico.alternativateatral.com/"
                 f"entradas{PENA_OBRA_ID}-pena-sin-cadenas?o=14")
PENA_CINE = "Hasta Trilce"
PENA_CICLO = "Peña sin cadenas"
PENA_TITULO = "Película sorpresa"


def scrape_pena_sin_cadenas(semanas: int = 9) -> list[Screening]:
    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    try:
        crudo = fetch_bytes(PENA_API).decode("utf-8", errors="replace").strip()
    except Exception as e:
        print(f"[peña: no carga — {e}]", end=" ", flush=True)
        return []

    # La respuesta viene envuelta en paréntesis (es un JSONP sin nombre de
    # callback), así que hay que pelarla antes de parsear.
    if crudo.startswith("(") and crudo.endswith(")"):
        crudo = crudo[1:-1]
    try:
        data = json.loads(crudo)
    except Exception:
        print("[peña: respuesta ilegible]", end=" ", flush=True)
        return []

    result: list[Screening] = []
    seen: set = set()
    for f in data.get("funciones") or []:
        md = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", (f.get("fecha") or "").strip())
        mh = re.search(r"(\d{1,2}):(\d{2})", f.get("descripcion") or "")
        if not (md and mh):
            continue
        try:
            d = date(int(md.group(3)), int(md.group(2)), int(md.group(1)))
        except ValueError:
            continue
        if not (today <= d <= cutoff):
            continue
        hora = f"{int(mh.group(1)):02d}:{mh.group(2)}"
        if (d, hora) in seen:
            continue
        seen.add((d, hora))
        result.append(Screening(
            cine=PENA_CINE,
            title=PENA_TITULO,
            fecha=d.isoformat(),
            hora=hora,
            ticket_url=PENA_ENTRADAS,
            ciclo=PENA_CICLO,
            director="Desconocido",
            duration=120,
        ))
    if not result:
        print("[peña: 0 funciones a la venta]", end=" ", flush=True)
    return result


# ---------------------------------------------------------------------------
# Cineclub Farus — Paradiso Cultural (vía Central Ticket)
# ---------------------------------------------------------------------------
# Farus proyecta clásicos en Paradiso Cultural (Venezuela 932) y vende por
# Central Ticket, que no tiene un endpoint público con los eventos de una
# productora (api/group/2025 da 403): hay que descubrirlos.
#
# DESCUBRIMIENTO. Se juntan TODAS estas fuentes en cada corrida, y alcanza con
# que ande una:
#
#   · El link de la bio de su Instagram, por Business Discovery (el token de
#     Cosmos). Es el link que el cineclub manda a mirar, así que un cambio de
#     link se sigue solo.
#   · Los taplinks: el fijo (cineclubfarus.taplink.bio) y los del mes, que van
#     y vienen: cineclubfarusseptiembre.taplink.ws en septiembre de 2026, el
#     fijo en octubre, cineclubfarusnoviembre.taplink.bio en noviembre. Se
#     prueban el mes de hace una semana, éste y el de dentro de 24 días, en los
#     dos dominios; un perfil que no existe redirige a la home de Taplink, que
#     no linkea a Central Ticket.
#   · La búsqueda de Central Ticket (?q=farus): las tarjetas del resultado y el
#     catálogo de eventos que viene embebido en la página ({id:"11190",
#     eventURL:"2211CineclubFarus", title:"Cineclub Farus", …}), filtrado por
#     "farus" en la dirección, el título o los artistas.
#
# Por qué todas y no "la primera que dé algo": del 29/10 al 15/11/2026 Farus
# no salió en la web. Habían vuelto al taplink por mes y el fijo se quedó con
# los eventos de octubre, que la API ya no devuelve. Como el fijo "daba algo",
# la búsqueda —que listaba los tres eventos de noviembre— no se consultaba. Y
# no habría alcanzado: el respaldo pasaba los slugs a minúsculas y la API los
# quiere como vienen ("2211CineclubFarus" anda, "2211cineclubfarus" devuelve
# vacío). Ahora las minúsculas son sólo para comparar.
#
# Cada evento se valida contra /api/event/getOne/<id-o-slug>, que devuelve el
# JSON de la página: tiene que ser del grupo 2025 o decir Farus en el nombre o
# en el line-up, porque desde una bio se puede linkear cualquier cosa.
#
# LAS PELÍCULAS salen de las ENTRADAS y no del nombre del evento, que es
# genérico ("Cineclub Farus", "Cineclub Farus - Doble Función"). Cada película
# tiene la suya, con la hora: "TRAINSPOTTING 8 PM + CONSUMISIÓN", "Batman 7 PM
# + CONSUMICIÓN", "Le bonheur 20h + Consumición". La combinada de una doble
# función se saltea —no es una función más—: se reconoce porque nombra dos
# películas separadas por "/" o "|" ("Evil Dead | La Masacre de Texas (8PM) +
# 2 CONSUMICIONES"). La hora de la entrada manda sobre la descripción y el
# taplink: el 20/9/2026 la descripción y el taplink decían La Haine a las 22 y
# la entrada y el flyer, 22:15.
#
# Si ninguna entrada nombra una película, salen de los renglones de la
# descripción. La triple del Ciclo Giallo (27/11/2026) vende "1 Pelicula a
# elección", "2 peliculas a elección" y "La Noche Completa", y las películas
# están sólo ahí: "- Blood and Black Lace (19h)", "- Deep Red (22.45h)". Del
# taplink no se toman horarios: para esa triple decía 20, 22 y 00 h, la
# descripción 19, 20:40 y 22:45, y el flyer 19, 20:45 y 22:40. Lo que el
# flyer corrige se carga a mano (data/manual_screenings.json).
#
# Un evento por venir del que no se pueden leer las películas, o que la
# búsqueda anuncia y la API no devuelve, marca la fuente como caída con el
# motivo: así la auditoría lo levanta aunque el resto de Farus salga bien.
#
# Director, año y duración están sólo en el flyer ("ROMAN POLANSKI | 1968 | 137
# MIN"), que es una imagen: el enrichment trabaja con el título solo.

FARUS_CINE = "Cineclub Farus"
FARUS_IG = "cineclubfarus"
FARUS_TAPLINK = "https://cineclubfarus.taplink.bio/"
FARUS_TAPLINK_MES = ("https://cineclubfarus{mes}.taplink.bio/",
                     "https://cineclubfarus{mes}.taplink.ws/")
FARUS_BUSQUEDA = "https://centralticket.net/search?q=farus"
FARUS_API = "https://centralticket.net/api/event/getOne/{slug}"
FARUS_EVENTO = "https://centralticket.net/event/{slug}"
# El grupo de Farus en Central Ticket. Desde una bio o un taplink cualquiera
# puede linkear un evento ajeno; esto y el nombre del evento son el filtro.
FARUS_GRUPO = "2025"
_FARUS_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
                "agosto", "septiembre", "octubre", "noviembre", "diciembre")
# El 28/9/2026 la búsqueda devolvía el sitio entero. Si vuelve a pasar, sus
# tarjetas no sirven (serían cien eventos ajenos que validar uno por uno) y
# queda el catálogo filtrado por "farus".
_FARUS_MAX_TARJETAS = 12

# En el taplink los eventos son centralticket.net/10737?refer=2504; en la
# búsqueda, /event/<slug>. La API acepta las dos formas.
_FARUS_ID_RE = re.compile(r"centralticket\.net/(?:event/)?([A-Za-z0-9][A-Za-z0-9\-]{1,60})")
_FARUS_NO_EVENTO = {"search", "api", "event", "events", "login", "register",
                    "category", "categories"}
_FARUS_SLUG_RE = re.compile(
    r'href="(?:https://centralticket\.net)?/event/([A-Za-z0-9\-]*farus[A-Za-z0-9\-]*)"', re.I)
_FARUS_TARJETA_RE = re.compile(r'<a\b[^>]*\bid="search-card-(\d+)"')
_FARUS_CATALOGO_RE = re.compile(r'\{id:"(\d+)",')
# "ROSEMARY´S BABY 9 PM", "LA HAINE 10:15 PM", "HEAT 20HS", "Le bonheur 20h"
_FARUS_ENTRADA_RE = re.compile(
    r"^(?P<titulo>.+?)\s+(?P<h>\d{1,2})(?:[:.](?P<m>\d{2}))?\s*(?P<sufijo>AM|PM|HRS?|HS|H)?\.?$",
    re.I,
)
# La hora entre paréntesis ("Deep Red (22.45h)", "Evil Dead (8PM)") se saca
# de los paréntesis para leerla igual. Con minutos o con unidad: "(1)" no es
# una hora.
_FARUS_HORA_PAREN_RE = re.compile(
    r"\(\s*(\d{1,2}(?:[:.]\d{2})?\s*(?:AM|PM|HRS?|HS|H)\.?|\d{1,2}[:.]\d{2})\s*\)", re.I)
# Un renglón de lista en la descripción: "- Blood and Black Lace (19h)".
_FARUS_RENGLON_RE = re.compile(r"^[ \t]*[-–—•*·][ \t]*(?P<linea>.+?)\s*$", re.M)
# Los renglones de la descripción que hablan de las entradas, no de películas.
_FARUS_NO_PELICULA_RE = re.compile(r"[+$]|consumici|entrada|pel[ií]cula|bebida|combo", re.I)
# "CICLO GIALLO! El Viernes 27 de Noviembre…": el ciclo, si la descripción
# arranca con él.
_FARUS_CICLO_RE = re.compile(r"^\W*(ciclo\s+[^\n!¡.:]{2,40}?)\s*[!.:\n]", re.I)


def _farus_funcion(nombre: str) -> Optional[tuple[str, str]]:
    """(título, "HH:MM") de una entrada de Farus o de un renglón de la
    descripción, o None si no es de una película."""
    base = re.split(r"\s\+\s|\s\+|\+\s", nombre or "", maxsplit=1)[0]
    base = _FARUS_HORA_PAREN_RE.sub(lambda m: f" {m.group(1)}", base)
    base = re.sub(r"[´`’‘]", "'", re.sub(r"\s+", " ", base)).strip()
    m = _FARUS_ENTRADA_RE.match(base)
    if not m:
        return None
    titulo = m.group("titulo").strip(" -–")
    # La combinada de una doble función nombra las dos películas.
    if not titulo or "/" in titulo or "|" in titulo:
        return None
    h, mins = int(m.group("h")), int(m.group("m") or 0)
    sufijo = (m.group("sufijo") or "").upper()
    if sufijo == "AM":
        h = 0 if h == 12 else h
    elif 0 < h < 12:
        # "PM", o sin sufijo: un cineclub a las 8 es a la noche. Las 00 son
        # medianoche: "Deep Red (00h)" no es al mediodía.
        h += 12
    if not (0 <= h <= 23 and 0 <= mins <= 59):
        return None
    return titulo, f"{h:02d}:{mins:02d}"


def _farus_peliculas(data: dict) -> list[tuple[str, str]]:
    """(título, "HH:MM") de cada película de un evento: las de las entradas
    o, si ninguna entrada nombra una, las de los renglones de la descripción."""
    out: list[tuple[str, str]] = []
    for item in data.get("items") or []:
        f = _farus_funcion((item or {}).get("name", ""))
        if f and f not in out:
            out.append(f)
    if out:
        return out
    for m in _FARUS_RENGLON_RE.finditer(data.get("description") or ""):
        f = _farus_funcion(m.group("linea"))
        if f and f not in out and not _FARUS_NO_PELICULA_RE.search(f[0]):
            out.append(f)
    return out


def _farus_ciclo(descripcion: str) -> str:
    m = _FARUS_CICLO_RE.match(descripcion or "")
    return _title_case_ciclo(m.group(1).strip()) if m else ""


def _farus_inicio(data: dict) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(str(data["date"]).replace("Z", "+00:00")).astimezone(_ART)
    except (KeyError, ValueError):
        return None


def _farus_evento(data: dict, slug: str) -> list[Screening]:
    """Las funciones de un evento de Central Ticket (el JSON de getOne)."""
    inicio = _farus_inicio(data)
    if not inicio:
        return []
    ciclo = _farus_ciclo(data.get("description") or "")
    out: list[Screening] = []
    for titulo, hora in _farus_peliculas(data):
        fecha = inicio.date()
        # Una película de madrugada en un evento de noche es del día siguiente,
        # como guarda la cartelera las trasnoches de todos los cines: "Deep Red
        # (00h)" en una triple que arranca a las 19 del 27 es el 28 a las 00.
        if int(hora[:2]) < 6 and inicio.hour >= 12:
            fecha += timedelta(days=1)
        out.append(Screening(
            cine=FARUS_CINE, title=titulo, fecha=fecha.isoformat(), hora=hora,
            ticket_url=FARUS_EVENTO.format(slug=slug), ciclo=ciclo,
        ))
    return out


def _farus_es_de_farus(data: dict) -> bool:
    nombres = [data.get("name") or "", *(data.get("lineUpsString") or [])]
    return (any("farus" in str(n).lower() for n in nombres)
            or str(data.get("groupId") or "") == FARUS_GRUPO)


def _farus_link_bio() -> str:
    """El link de la bio del Instagram de Farus, por Business Discovery. Vacío
    sin token (corridas locales, tests)."""
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        return ""
    consulta = os.environ.get("IG_USER_ID", "").strip() or COSMOS_IG_CONSULTA
    data = _graph_get(consulta, {
        "fields": f"business_discovery.username({FARUS_IG}){{website}}",
        "access_token": token,
    })
    link = str((data.get("business_discovery") or {}).get("website") or "").strip()
    return link if link.startswith(("http://", "https://")) else ""


def _farus_taplinks(today: date) -> list[str]:
    """El taplink fijo y los del mes: el de hace una semana (la programación
    cruza el cambio de mes), el de hoy y el de dentro de 24 días."""
    meses: list[str] = []
    for d in (today - timedelta(days=7), today, today + timedelta(days=24)):
        mes = _FARUS_MESES[d.month - 1]
        for m in ((mes, "setiembre") if mes == "septiembre" else (mes,)):
            if m not in meses:
                meses.append(m)
    return [FARUS_TAPLINK] + [t.format(mes=m) for m in meses for t in FARUS_TAPLINK_MES]


def _farus_catalogo(html: str) -> list[dict]:
    """Los eventos del catálogo que la página de Central Ticket trae embebido:
    id, dirección, un texto con dirección + título + artistas, y la última
    fecha ("" si no la dice)."""
    marcas = list(_FARUS_CATALOGO_RE.finditer(html))
    out = []
    for i, m in enumerate(marcas):
        fin = marcas[i + 1].start() if i + 1 < len(marcas) else len(html)
        trozo = html[m.end():min(fin, m.end() + 3000)]

        def campo(nombre: str) -> str:
            c = re.search(r"(?<![\w$])" + nombre + r':"((?:[^"\\]|\\.)*)"', trozo)
            return c.group(1) if c else ""

        artistas = re.search(r"(?<![\w$])artists:\[([^\]]*)\]", trozo)
        out.append({
            "id": m.group(1),
            "slug": campo("eventURL"),
            "texto": " ".join((campo("eventURL"), campo("title"),
                               artistas.group(1) if artistas else "")),
            "hasta": campo("dateEndKey") or campo("dateStartKey"),
        })
    return out


def _farus_eventos(today: date) -> tuple[list[str], set[str], int]:
    """Los eventos de Central Ticket a mirar, de todas las fuentes juntas.

    Devuelve (ids o slugs sin repetir y tal como vinieron, los ids que la
    búsqueda da por venir, cuántas fuentes contestaron)."""
    ids: dict[str, str] = {}            # en minúsculas → como vino
    contestaron = 0

    def sumar(encontrados) -> None:
        for i in encontrados:
            if i.lower() not in _FARUS_NO_EVENTO:
                ids.setdefault(i.lower(), i)

    try:
        bio = _farus_link_bio()
    except Exception as e:
        bio = ""
        print(f"[farus: Instagram no contesta — {e}]", end=" ", flush=True)
    for url in dict.fromkeys(([bio] if bio else []) + _farus_taplinks(today)):
        sumar(_FARUS_ID_RE.findall(url))    # la bio puede ir directo a un evento
        fija = url in (bio, FARUS_TAPLINK)
        try:
            # Los taplinks del mes son tiros al aire: un solo intento y sin log.
            html = fetch_bytes(url, intentos=3 if fija else 1).decode("utf-8", errors="replace")
        except Exception as e:
            if fija:
                print(f"[farus: {url} no carga — {e}]", end=" ", flush=True)
            continue
        contestaron += 1
        sumar(_FARUS_ID_RE.findall(html))

    proximos: set[str] = set()
    try:
        html = fetch_bytes(FARUS_BUSQUEDA).decode("utf-8", errors="replace")
    except Exception as e:
        print(f"[farus: la búsqueda no carga — {e}]", end=" ", flush=True)
    else:
        contestaron += 1
        catalogo = _farus_catalogo(html)
        for o in catalogo:
            if "farus" in o["texto"].lower():
                sumar([o["id"]])
                if o["hasta"] >= today.isoformat():
                    proximos.add(o["id"])
        tarjetas = _FARUS_TARJETA_RE.findall(html)
        if len(tarjetas) <= _FARUS_MAX_TARJETAS:
            sumar(tarjetas)
        # Los slugs que dicen "farus", por el id si el catálogo lo da: así el
        # mismo evento no se pide dos veces.
        por_slug = {o["slug"].lower(): o["id"] for o in catalogo if o["slug"]}
        sumar(por_slug.get(s.lower(), s) for s in _FARUS_SLUG_RE.findall(html))
    return list(ids.values()), proximos, contestaron


def scrape_farus(semanas: int = 9) -> list[Screening]:
    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    eventos, proximos, contestaron = _farus_eventos(today)
    if not contestaron:
        marcar_fuente_caida(FARUS_CINE, "no contestó ninguna de sus fuentes "
                                        "(taplinks y búsqueda de Central Ticket)")
        return []
    if not eventos:
        print("[farus: no se encontraron eventos]", end=" ", flush=True)
        return []

    result: list[Screening] = []
    vistos: set[str] = set()
    problemas: list[str] = []
    for slug in eventos:
        try:
            data = json.loads(fetch_bytes(FARUS_API.format(slug=slug)).decode("utf-8", errors="replace"))
        except Exception:
            data = None
        if not isinstance(data, dict) or not data.get("items"):
            # Los eventos viejos que quedan en un taplink vuelven vacíos: es un
            # problema sólo si la búsqueda lo anuncia por venir.
            if slug in proximos:
                problemas.append(f"Central Ticket no devuelve el evento {FARUS_EVENTO.format(slug=slug)}")
            continue
        eid = str(data.get("id") or slug)
        if eid in vistos:
            continue
        vistos.add(eid)
        if not _farus_es_de_farus(data) or data.get("published") is False:
            continue
        funciones = _farus_evento(data, eid)
        inicio = _farus_inicio(data)
        if not funciones and inicio and inicio.date() >= today:
            print(f"[farus: {eid} sin películas]", end=" ", flush=True)
            problemas.append(f"el evento {FARUS_EVENTO.format(slug=eid)} del "
                             f"{inicio:%d/%m} no dice qué películas da (ni las "
                             f"entradas ni la descripción)")
        result.extend(s for s in funciones if today <= date.fromisoformat(s.fecha) <= cutoff)
    if problemas:
        marcar_fuente_caida(FARUS_CINE, "; ".join(problemas))
    return result


# ---------------------------------------------------------------------------
# Club Lucero (clublucero.com)
# ---------------------------------------------------------------------------
# El bar de Nicaragua 6048 tiene una sala de cine en el primer piso, el "Cine
# Club Lucero", de miércoles a viernes, y cada tanto proyecta en el patio.
# Hasta el 18/11/2026 la sala no tenía scraper: había entrado a mano una sola
# vez, con las funciones del Bitbang, y desde el 30/10 figuraba en cero con un
# mes entero de ciclos publicado en su sitio.
#
# La portada trae toda la agenda en un arreglo de JavaScript, una entrada por
# función o por noche:
#
#   {"iso":"2026-11-18","cycle":"Video Láser · Mes del Orgullo",
#    "title":"Happy Together",
#    "meta":"21h · Wong Kar-wai, Hong Kong, 1997 · Filmada en Buenos Aires ·
#            Sala del primer piso · Gratis con reserva",
#    "link":"entradas.html?slug=happy-together"}
#
# Es un GET pelado y trae director, país y año. La página de entradas arma la
# misma lista con la API de eventos de Wix, que pide un token de visitante y
# no trae la ficha: no se usa.
#
# En el mismo arreglo vienen los DJ de viernes y sábado, un curso de impro y
# charlas de cine. Una función se reconoce por la hora: la que dice "21h" es
# una película, la que dice "22 a 03h" o "19 a 21h" es otra cosa.

LUCERO_CINE = "Club Lucero"
LUCERO_URL = "https://www.clublucero.com/"

# "21h", "22:15h", "19 hs": una hora sola, con lo que venga atrás ("21h
# Videodrome (Cronenberg, 1983)"). "22 a 03h" no entra: es un rango.
_LUCERO_HORA_RE = re.compile(r"^(\d{1,2})(?:[:.](\d{2}))?\s*hs?\b\.?\s*(.*)$", re.IGNORECASE)
# Lo que no es una función aunque tenga una hora sola. Se mira en el ciclo y en
# el título, no en la bajada: "Charla con el equipo después" acompaña a una
# película.
_LUCERO_NO_CINE_RE = re.compile(
    r"\b(djs?|charlas?|cursos?|taller(?:es)?|clases?|impro|stand\s*up|karaoke|bingo|"
    r"trivia|recital|en\s+vivo|fiesta|feria)\b", re.IGNORECASE)
# Dónde proyecta. Sirve para dejar pasar una función que no trae ficha ("El
# lado oscuro de Oz": El mago de Oz con el disco de Pink Floyd).
_LUCERO_SALA_RE = re.compile(r"sala del primer piso|proyecci[oó]n|\bVHS\b|\b(?:16|35)\s*mm\b",
                             re.IGNORECASE)
# "Sidney Lumet, Estados Unidos, 1975" / "de Toshiya Shinohara, Japón, 2002"
_LUCERO_FICHA_RE = re.compile(
    r"^(?:de\s+)?(?P<director>[^,]+),\s*(?P<pais>[^,]+),\s*(?P<anio>(?:18|19|20)\d{2})$",
    re.IGNORECASE)
# "Videodrome (Cronenberg, 1983)"
_LUCERO_PARENTESIS_RE = re.compile(
    r"^(?P<titulo>.+?)\s*\((?P<director>[^()]*?),?\s*(?P<anio>(?:18|19|20)\d{2})\)$")


def _lucero_agenda(html: str) -> Optional[list]:
    """El arreglo de la agenda, o None si la portada ya no lo trae."""
    m = re.search(r'\[\s*\{\s*"iso"\s*:', html)
    if not m:
        return None
    try:
        agenda, _ = json.JSONDecoder().raw_decode(html, m.start())
    except ValueError:
        return None
    return agenda if isinstance(agenda, list) else None


def _lucero_ciclo(cycle: str) -> str:
    """"Video Láser · Mes del Orgullo" → "Video Láser". Lo que sigue al punto
    medio es el paraguas del mes o quién presenta ("con Peliculero").

    Un ciclo gritado se baja: "VHS ANIMÉ" → "VHS Animé". Las siglas de hasta
    tres letras quedan como están."""
    ciclo = re.split(r"\s+·\s+", (cycle or "").strip(), maxsplit=1)[0].strip()
    if ciclo.isupper():
        ciclo = " ".join(w if len(w) <= 3 else w[0] + w[1:].lower() for w in ciclo.split())
    return ciclo


def _lucero_funciones(e: dict) -> list[Screening]:
    """Las funciones de una entrada de la agenda. Lista vacía si no es cine."""
    iso = str(e.get("iso") or "")
    title = re.sub(r"\s+", " ", str(e.get("title") or "")).strip()
    cycle = str(e.get("cycle") or "")
    try:
        dia = date.fromisoformat(iso)
    except ValueError:
        return []
    if not title or _LUCERO_NO_CINE_RE.search(f"{cycle} {title}"):
        return []
    # Los festivales publican la noche entera en una entrada ("19h
    # Internacionales I · 20h II · 21h III"): se cargan de su catálogo, película
    # por película (ver Bitbang en manual_screenings.json).
    if re.match(r"\s*festival\b", cycle, re.IGNORECASE):
        return []

    partes = [p.strip() for p in str(e.get("meta") or "").split("·") if p.strip()]
    link = str(e.get("link") or "")
    url = urllib.parse.urljoin(LUCERO_URL, link) if link else LUCERO_URL
    ciclo = _lucero_ciclo(cycle)

    def funcion(titulo: str, hh: str, mm: Optional[str], **ficha) -> Screening:
        fecha = dia
        # Las trasnoches van al día siguiente, como en el resto de la cartelera.
        if int(hh) < 6:
            fecha += timedelta(days=1)
        return Screening(cine=LUCERO_CINE, title=titulo, fecha=fecha.isoformat(),
                         hora=f"{int(hh):02d}:{mm or '00'}", ticket_url=url,
                         ciclo=ciclo, **ficha)

    # Varias películas en una noche: cada tramo trae su hora y su título.
    # "21h Videodrome (Cronenberg, 1983) · 23h Onibaba (Shindō, 1964)"
    varias = [m for m in map(_LUCERO_HORA_RE.match, partes) if m and m.group(3)]
    if varias:
        out = []
        for m in varias:
            mp = _LUCERO_PARENTESIS_RE.match(m.group(3))
            if mp:
                out.append(funcion(mp.group("titulo").strip(), m.group(1), m.group(2),
                                   director=mp.group("director").strip(),
                                   year=int(mp.group("anio"))))
            else:
                out.append(funcion(m.group(3).strip(), m.group(1), m.group(2)))
        return out

    # Una película: la hora sola y, atrás, la ficha.
    mh = _LUCERO_HORA_RE.match(partes[0]) if partes else None
    if not mh:
        return []
    ficha_txt = partes[1] if len(partes) > 1 else ""
    ficha: dict = {}
    mf = _LUCERO_FICHA_RE.match(ficha_txt)
    if mf:
        ficha = {"director": mf.group("director").strip(),
                 "country": mf.group("pais").strip(), "year": int(mf.group("anio"))}
    elif re.match(r"de\s+\S", ficha_txt):
        # "de Laura Casabé, basada en cuentos de Mariana Enríquez"
        ficha = {"director": re.sub(r"^de\s+", "", ficha_txt).split(",")[0].strip()}

    # "Programa doble: Blow Job + Pink Narcissus" con "Andy Warhol + James
    # Bidgood": una función por película, a la misma hora.
    md = re.match(r"programa\s+doble\s*:\s*(.+)$", title, re.IGNORECASE)
    if md:
        titulos = [t.strip() for t in re.split(r"\s+\+\s+", md.group(1)) if t.strip()]
        directores = [d.strip() for d in re.split(r"\s+\+\s+", ficha_txt)]
        if len(titulos) > 1:
            con_director = len(directores) == len(titulos) and not ficha
            return [funcion(t, mh.group(1), mh.group(2),
                            **({"director": directores[i]} if con_director else {}))
                    for i, t in enumerate(titulos)]

    if not ficha and not _LUCERO_SALA_RE.search(" ".join(partes[1:])):
        return []
    return [funcion(title, mh.group(1), mh.group(2), **ficha)]


def scrape_lucero(semanas: int = 9) -> list[Screening]:
    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    try:
        html = fetch_bytes(LUCERO_URL).decode("utf-8", errors="replace")
    except Exception as e:
        marcar_fuente_caida(LUCERO_CINE, f"clublucero.com no contestó ({type(e).__name__})")
        return []
    agenda = _lucero_agenda(html)
    if agenda is None:
        marcar_fuente_caida(LUCERO_CINE, "la portada de clublucero.com ya no trae la agenda")
        return []

    result: list[Screening] = []
    vistas: set[tuple] = set()
    for e in agenda:
        if not isinstance(e, dict):
            continue
        for s in _lucero_funciones(e):
            clave = (s.title.lower(), s.fecha, s.hora)
            if clave in vistas or not (today <= date.fromisoformat(s.fecha) <= cutoff):
                continue
            vistas.add(clave)
            result.append(s)
    return result


# ---------------------------------------------------------------------------
# Cine Helios (El Palomar) — cinehelios.adro.studio
# ---------------------------------------------------------------------------
# El Cine Teatro Helios de Ciudad Jardín vende por la boletería de adro.studio
# ("gaf-webapp"): la página es un cascarón y todo sale de su API, sin token.
#
#   GET /nowPlaying/45        → las películas en cartel (nombre y `pref`)
#   GET /movie/45/<pref>      → la ficha y sus funciones:
#       "movie": {"nombre": "I Wanna Hold Your Hand de Robert Zemeckis",
#                 "descripcion": "…", "Duracion": "104", …},
#       "showtimes": [{"fechaHora": {"date": "2026-11-24 20:30:00.000000", …},
#                      "mostrar": "1", "expired": false, "theaterPlay": 0}]
#
# La hora dice "timezone: UTC" pero es la de acá: el afiche de esa función
# dice "martes 24/11 20.30hs".
#
# La sala tiene dos programaciones, y cuál es cuál sólo lo dice el afiche
# ("CINECLUB" / "CINE INCAA"). En los datos se distinguen por cómo cargan cada
# una:
#   - El cineclub pone al director en el nombre ("Yellow Submarine de George
#     Dunning") y repite en la descripción "Yellow Submarine, de George Dunning
#     (1968)". De ahí salen título, director y año.
#   - Lo demás es el Espacio INCAA, con su ficha en la descripción ("Origen:
#     Argentina", "Dirección: Teresa Martino") y el título en mayúsculas y sin
#     tildes; el bien escrito es el primer renglón de la descripción.
# Pedido de Mateo (18/11/2026): el ciclo es "Cineclub Helios" o, si no, "Cine
# INCAA".

HELIOS_CINE = "Cine Helios"
HELIOS_ID = 45
HELIOS_API = "https://apiv2.gaf.adro.studio"
HELIOS_PELICULA = "https://cinehelios.adro.studio/pelicula/{id}/{pref}"
HELIOS_CINECLUB = "Cineclub Helios"
HELIOS_INCAA = "Cine INCAA"

_HELIOS_FICHA_RE = {
    "director": re.compile(r"^\s*Direcci[óo]n\s*:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE),
    "country": re.compile(r"^\s*Origen\s*:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE),
}


def _helios_ficha(movie: dict) -> dict:
    """{title, director, year, country, duration, ciclo} de una película."""
    nombre = re.sub(r"\s+", " ", str(movie.get("nombre") or "")).strip()
    desc = str(movie.get("descripcion") or "").replace("\r", "")
    try:
        duracion = int(movie.get("Duracion")) or None
    except (TypeError, ValueError):
        duracion = None
    out = {"title": nombre, "director": "", "year": None, "country": "",
           "duration": duracion, "ciclo": HELIOS_INCAA}

    # Cineclub: "Título de Director" en el nombre y "Título, de Director (año)"
    # en la descripción. Sin esa segunda línea no se parte nada: "El secreto de
    # sus ojos" también tiene un " de " en el medio.
    for m in re.finditer(r"\s+de\s+", nombre):
        titulo, director = nombre[:m.start()].strip(), nombre[m.end():].strip()
        if not titulo or not director:
            continue
        linea = re.search(rf"^\s*{re.escape(titulo)}\s*,\s*de\s+{re.escape(director)}"
                          rf"\s*\(((?:18|19|20)\d{{2}})\)", desc, re.IGNORECASE | re.MULTILINE)
        if linea:
            out.update(title=titulo, director=director, year=int(linea.group(1)),
                       ciclo=HELIOS_CINECLUB)
            return out

    # Espacio INCAA: la ficha, y el título como lo escribe la descripción.
    for campo, patron in _HELIOS_FICHA_RE.items():
        m = patron.search(desc)
        if m:
            out[campo] = m.group(1).strip().rstrip(".")
    primera = next((l.strip() for l in desc.split("\n") if l.strip()), "")
    if primera and titulo_norm(primera) == titulo_norm(nombre):
        out["title"] = primera
    return out


def _helios_funciones(data: dict, pref: str) -> list[Screening]:
    """Las funciones de la respuesta de /movie/<cine>/<pref>, sin filtrar por fecha."""
    movie = data.get("movie") if isinstance(data.get("movie"), dict) else {}
    ficha = _helios_ficha(movie)
    if not ficha["title"]:
        return []
    out: list[Screening] = []
    vistas: set[tuple] = set()
    for st in data.get("showtimes") or []:
        if not isinstance(st, dict) or st.get("theaterPlay") or str(st.get("mostrar", "1")) == "0":
            continue
        cuando = (st.get("fechaHora") or {}).get("date") if isinstance(st.get("fechaHora"), dict) else ""
        m = re.match(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2})", str(cuando or ""))
        if not m or (m.group(1), m.group(2), m.group(3)) in vistas:
            continue
        vistas.add((m.group(1), m.group(2), m.group(3)))
        out.append(Screening(
            cine=HELIOS_CINE, title=ficha["title"], fecha=m.group(1),
            hora=f"{m.group(2)}:{m.group(3)}",
            ticket_url=HELIOS_PELICULA.format(id=HELIOS_ID, pref=pref),
            ciclo=ficha["ciclo"], director=ficha["director"], country=ficha["country"],
            year=ficha["year"], duration=ficha["duration"],
        ))
    return out


def scrape_helios(semanas: int = 9) -> list[Screening]:
    today = date.today()
    cutoff = today + timedelta(weeks=semanas)

    def pedir(ruta: str):
        d = json.loads(fetch_bytes(HELIOS_API + ruta).decode("utf-8", errors="replace"))
        return d.get("data") if isinstance(d, dict) and d.get("status") == "ok" else None

    try:
        cartel = pedir(f"/nowPlaying/{HELIOS_ID}")
    except Exception as e:
        marcar_fuente_caida(HELIOS_CINE, f"la boletería (adro.studio) no contestó ({type(e).__name__})")
        return []
    if not isinstance(cartel, list):
        marcar_fuente_caida(HELIOS_CINE, "la boletería (adro.studio) ya no devuelve la cartelera")
        return []

    result: list[Screening] = []
    sin_leer: list[str] = []
    for item in cartel:
        if not isinstance(item, dict) or item.get("theaterPlay") or not item.get("pref"):
            continue          # teatro: no es una función de cine
        pref = str(item["pref"])
        try:
            data = pedir(f"/movie/{HELIOS_ID}/{pref}")
        except Exception:
            data = None
        if not isinstance(data, dict):
            sin_leer.append(str(item.get("nombre") or pref))
            continue
        result.extend(s for s in _helios_funciones(data, pref)
                      if today <= date.fromisoformat(s.fecha) <= cutoff)
    if sin_leer:
        marcar_fuente_caida(HELIOS_CINE, "la boletería no devolvió las funciones de: "
                                         + ", ".join(sin_leer))
    return result


# ---------------------------------------------------------------------------
# The Cinema Club Company — Palermo, Recoleta y Lomas de Zamora
# ---------------------------------------------------------------------------
# Proyecta en tres bares, cada uno con su grilla. cinemaclubcompany.com es una
# marca blanca de la ticketera Fanz: la portada trae las primeras 12 funciones
# y el botón "Load more" pide el resto a la API pública de Fanz, sin token:
#
#   GET backend.fanz.com.ar/public/events?offset=0&limit=12&hostname=www.cinemaclubcompany.com
#   → {"count": 34, "events": [
#        {"id": 183984, "slug": "183984-beetlejuice-1988-miercoles-1811-1945hs",
#         "title": "BEETLEJUICE (1988) - MIERCOLES  18/11 - 19:45hs",
#         "Dates": [{"start": "2026-11-18T22:45:00.000Z", …}],
#         "Location": {"locationName": "AURA SKY BAR - RECOLETA"}, …}]}
#
# Cada sede es una sala de la cartelera, como las dos de Renoir: así cada
# función sale con la dirección del bar donde se da. El título trae el año
# entre paréntesis y, atrás, el día y la hora, que se descartan: la fecha
# buena es la de `Dates`, en UTC.

CCC_API = "https://backend.fanz.com.ar/public/events"
CCC_HOST = "www.cinemaclubcompany.com"
CCC_EVENTO = "https://www.cinemaclubcompany.com/event/{slug}"
# Por la palabra del barrio que trae el nombre del lugar.
CCC_SEDES = {
    "palermo": "Cinema Club Palermo",
    "recoleta": "Cinema Club Recoleta",
    "lomas": "Cinema Club Lomas de Zamora",
}
CCC_PAGINA = 12
_CCC_TZ = ZoneInfo("America/Argentina/Buenos_Aires")
# " - MIERCOLES  18/11 - 19:45hs": la cola del título.
_CCC_COLA_RE = re.compile(
    r"\s+-\s+(?:lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo)\b.*$", re.IGNORECASE)
_CCC_ANIO_RE = re.compile(r"\s*\(((?:18|19|20)\d{2})\)\s*$")


def _ccc_sede(evento: dict) -> str:
    lugar = " ".join(str((evento.get(k) or {}).get(c) or "")
                     for k, c in (("Location", "locationName"), ("Category", "name")))
    lugar = _sin_acentos(lugar).lower()
    for clave, cine in CCC_SEDES.items():
        if clave in lugar:
            return cine
    return ""


_CCC_CHICAS = {"y", "de", "del", "la", "el", "los", "las", "en", "a", "con", "sin", "un", "una",
               "que", "al", "por", "para", "of", "the", "and"}


def _ccc_caja(t: str) -> str:
    """El título viene gritado y es el que usa la sala ("EL EXTRAÑO MUNDO DE
    JACK"): se baja acá, palabra por palabra, para que run.py lo respete. Si
    llegara en mayúsculas, run.py lo cambiaría por el de TMDb, que es el de
    España ("Pesadilla antes de Navidad"). Un conector repetido no se achica:
    "LA LA LAND" es "La La Land"."""
    if not t.isupper():
        return t
    out: list[str] = []
    for w in t.lower().split():
        if out and w in _CCC_CHICAS and out[-1].lower() != w:
            out.append(w)
        else:
            m = re.search(r"[^\W\d_]", w)
            out.append(w[:m.start()] + w[m.start()].upper() + w[m.start() + 1:] if m else w)
    return " ".join(out)


def _ccc_titulo(title: str) -> tuple[str, Optional[int]]:
    """"BEETLEJUICE (1988) - MIERCOLES  18/11 - 19:45hs" → ("Beetlejuice", 1988).
    Un título cortado ("ETERNO RESPLANDOR DE UNA MENTE..") pierde los puntos."""
    t = _CCC_COLA_RE.sub("", re.sub(r"\s+", " ", title or "")).strip()
    anio = None
    m = _CCC_ANIO_RE.search(t)
    if m:
        anio, t = int(m.group(1)), t[:m.start()]
    return _ccc_caja(re.sub(r"\s*(?:\.{2,}|…)$", "", t).strip()), anio


def _ccc_funciones(eventos: list) -> tuple[list[Screening], list[str]]:
    """(funciones, lugares que no se reconocieron), sin filtrar por fecha."""
    crudas = []
    sin_sede: list[str] = []
    for ev in eventos:
        if not isinstance(ev, dict) or ev.get("isExternal"):
            continue
        titulo, anio = _ccc_titulo(str(ev.get("title") or ""))
        if not titulo:
            continue
        cine = _ccc_sede(ev)
        if not cine:
            lugar = str((ev.get("Location") or {}).get("locationName") or "sin lugar")
            if lugar not in sin_sede:
                sin_sede.append(lugar)
            continue
        url = CCC_EVENTO.format(slug=ev["slug"]) if ev.get("slug") else f"https://{CCC_HOST}/"
        for d in ev.get("Dates") or []:
            try:
                inicio = datetime.fromisoformat(str(d.get("start")).replace("Z", "+00:00")).astimezone(_CCC_TZ)
            except (AttributeError, ValueError):
                continue
            crudas.append((cine, titulo, anio, inicio, url))

    # El mismo título a veces va con año y a veces sin ("ETERNO RESPLANDOR DE
    # UNA MENTE.." el sábado, con "(2004)" el domingo): se completa.
    anios = {titulo_norm(t): a for _, t, a, _, _ in crudas if a}
    result: list[Screening] = []
    vistas: set[tuple] = set()
    for cine, titulo, anio, inicio, url in crudas:
        clave = (cine, titulo_norm(titulo), inicio)
        if clave in vistas:
            continue
        vistas.add(clave)
        result.append(Screening(
            cine=cine, title=titulo, fecha=inicio.date().isoformat(),
            hora=inicio.strftime("%H:%M"), ticket_url=url,
            year=anio or anios.get(titulo_norm(titulo)),
        ))
    return result, sin_sede


def scrape_cinema_club(semanas: int = 9) -> list[Screening]:
    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    eventos: list = []
    total = None
    try:
        # Tope de 25 páginas: 300 funciones, diez veces lo que publican.
        for pagina in range(25):
            url = (f"{CCC_API}?offset={len(eventos)}&limit={CCC_PAGINA}"
                   f"&hostname={CCC_HOST}")
            d = json.loads(fetch_bytes(url).decode("utf-8", errors="replace"))
            tanda = d.get("events") if isinstance(d, dict) else None
            if not isinstance(tanda, list):
                raise ValueError("la respuesta no trae la lista de eventos")
            eventos.extend(tanda)
            total = d.get("count") if isinstance(d.get("count"), int) else total
            if not tanda or (total is not None and len(eventos) >= total):
                break
    except Exception as e:
        # Sin la lista entera no se publica media grilla.
        for cine in CCC_SEDES.values():
            marcar_fuente_caida(cine, f"la ticketera (Fanz) no contestó ({type(e).__name__})")
        return []

    funciones, sin_sede = _ccc_funciones(eventos)
    if sin_sede:
        aviso = "hay funciones en un lugar que el scraper no conoce: " + ", ".join(sin_sede)
        for cine in CCC_SEDES.values():
            marcar_fuente_caida(cine, aviso)
    return [s for s in funciones if today <= date.fromisoformat(s.fecha) <= cutoff]


# ---------------------------------------------------------------------------
# Espacio INCAA Morón — Teatro Municipal Gregorio de Laferrere
# ---------------------------------------------------------------------------
# El teatro publica la programación del mes en una nota de su web que va
# reescribiendo (la dirección dice 2024/08/16, la última edición es de este
# mes). Un <h1> con el mes, un <h2> por sección y un párrafo por película:
#
#   <h1>Noviembre</h1>
#   <h2>Mirada documental</h2>
#   <p><strong><mark>Jueves 19, 20hs</mark></strong><br>
#      <strong>Militante</strong>, de Federico Sosa | Argentina | 2025 |
#      Documental | Duración 61 minutos | G | Con Pablo Ayala.</p>
#
# Lo resaltado son los días y las horas (uno o varios, separados por "|"); el
# resto, título, director y una ficha de campos sueltos de la que salen el
# año, la duración y el país.
#
# La nota no dice el año. Sale de la fecha de edición de la nota y se confirma
# con el día de la semana: "Jueves 19" tiene que caer jueves. Si no coincide
# en ningún año cercano, esa función no sale: es un mes viejo o un error de
# tipeo, y no hay forma de saber cuál.

MORON_CINE = "Espacio INCAA Morón"
MORON_URL = "https://ellaferrere.com.ar/2024/08/16/agenda-espacio-incaa-moron-programacion/"
_MORON_DIAS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4,
               "sabado": 5, "domingo": 6}
_MORON_CUANDO_RE = re.compile(
    r"(lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo)\s+(\d{1,2})\s*,?\s*"
    r"(\d{1,2})(?:[:.](\d{2}))?\s*hs?\b", re.IGNORECASE)
_MORON_DUR_RE = re.compile(r"(?:Duraci[óo]n\s+)?(\d{2,3})\s*min(?:utos?|s|\.)?", re.IGNORECASE)
_MORON_PAISES = {"argentina", "uruguay", "chile", "brasil", "paraguay", "bolivia", "peru",
                 "colombia", "mexico", "venezuela", "ecuador", "cuba", "espana", "francia",
                 "italia", "alemania", "estados unidos", "portugal"}
# Secciones que no son un ciclo: lo que se estrena, a secas.
_MORON_NO_CICLO = {"estrenos", "estreno"}


def _moron_fecha(mes: int, dia: int, dia_semana: int, referencia: date) -> Optional[date]:
    """El día `dia` del `mes` que cae en `dia_semana`, en el año de la edición
    de la nota o en los de al lado. None si en ninguno."""
    for anio in (referencia.year, referencia.year + 1, referencia.year - 1):
        try:
            d = date(anio, mes, dia)
        except ValueError:
            continue
        if d.weekday() == dia_semana and abs((d - referencia).days) <= 200:
            return d
    return None


def _moron_ficha(resto: str) -> dict:
    """", de Federico Sosa | Argentina | 2025 | Documental | Duración 61 minutos | G"
    → {director, country, year, duration}."""
    campos = [c.strip() for c in resto.split("|")]
    out: dict = {"director": "", "country": "", "year": None, "duration": None}
    cabeza = re.sub(r"^[\s,]+", "", campos[0]) if campos else ""
    m = re.match(r"de\s+(.+)$", cabeza, re.IGNORECASE)
    if m:
        out["director"] = m.group(1).strip().rstrip(",.")
    for c in campos[1:]:
        if re.fullmatch(r"(?:19|20)\d{2}", c):
            out["year"] = out["year"] or int(c)
        elif _MORON_DUR_RE.fullmatch(c):
            out["duration"] = out["duration"] or int(_MORON_DUR_RE.fullmatch(c).group(1))
        elif c and not out["country"]:
            partes = [p.strip() for p in re.split(r"\s*[,/–-]\s*|\s+y\s+", c) if p.strip()]
            if partes and all(_sin_acentos(p).lower() in _MORON_PAISES for p in partes):
                out["country"] = ", ".join(partes)
    return out


def _moron_funciones(html: str, hoy: Optional[date] = None) -> list[Screening]:
    """Las funciones de la nota, sin filtrar por fecha."""
    soup = BeautifulSoup(html, "html.parser")
    cont = soup.select_one(".entry-content") or soup
    referencia = hoy or date.today()
    edit = soup.find("meta", attrs={"property": "article:modified_time"})
    if edit and edit.get("content"):
        try:
            referencia = date.fromisoformat(edit["content"][:10])
        except ValueError:
            pass

    mes = None
    ciclo = ""
    result: list[Screening] = []
    vistas: set[tuple] = set()
    for el in cont.find_all(["h1", "h2", "h3", "p"]):
        texto = re.sub(r"\s+", " ", el.get_text(" ", strip=True))
        if el.name == "h1":
            mes = MESES_ES.get(_sin_acentos(texto).lower().strip(" .:")) or mes
            ciclo = ""
            continue
        if el.name in ("h2", "h3"):
            ciclo = "" if _sin_acentos(texto).lower() in _MORON_NO_CICLO else texto
            continue
        marca = el.find("mark")
        if not marca or not mes:
            continue
        # Las horas, del resaltado entero y sin espacios de más ("20h s").
        cuando = re.sub(r"\s+", " ", marca.get_text("", strip=False))
        cuando = re.sub(r"(\d)\s*h\s*s\b", r"\1hs", cuando)
        horarios = _MORON_CUANDO_RE.findall(cuando)
        # El título es la primera negrita que no está dentro del resaltado.
        fuerte = next((s for s in el.find_all("strong")
                       if not s.find("mark") and not s.find_parent("mark")
                       and s.get_text(strip=True)), None)
        if not horarios or fuerte is None:
            continue
        titulo = re.sub(r"\s+", " ", fuerte.get_text(" ", strip=True)).strip(" ,")
        resto = "".join(str(t) for t in fuerte.next_siblings
                        if not getattr(t, "name", None)) if titulo else ""
        ficha = _moron_ficha(re.sub(r"\s+", " ", resto))
        if not titulo:
            continue
        for nombre_dia, dia, hh, mm in horarios:
            fecha = _moron_fecha(mes, int(dia), _MORON_DIAS[_sin_acentos(nombre_dia).lower()],
                                 referencia)
            if not fecha or not (0 <= int(hh) <= 23):
                continue
            clave = (titulo.lower(), fecha, hh, mm)
            if clave in vistas:
                continue
            vistas.add(clave)
            result.append(Screening(
                cine=MORON_CINE, title=titulo, fecha=fecha.isoformat(),
                hora=f"{int(hh):02d}:{mm or '00'}", ticket_url=MORON_URL, ciclo=ciclo,
                director=ficha["director"], country=ficha["country"],
                year=ficha["year"], duration=ficha["duration"],
            ))
    return result


def scrape_moron(semanas: int = 9) -> list[Screening]:
    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    try:
        html = fetch_bytes(MORON_URL).decode("utf-8", errors="replace")
    except Exception as e:
        marcar_fuente_caida(MORON_CINE, f"ellaferrere.com.ar no contestó ({type(e).__name__})")
        return []
    funciones = _moron_funciones(html, today)
    if not funciones:
        marcar_fuente_caida(MORON_CINE, "la nota de la programación no trae ninguna función "
                                        "que el scraper sepa leer")
        return []
    return [s for s in funciones if today <= date.fromisoformat(s.fecha) <= cutoff]


# ---------------------------------------------------------------------------
# Casa de la Lectura y la Escritura — Cine para Lectores (agendacultural15.com)
# ---------------------------------------------------------------------------
# La biblioteca de la Red porteña (Lavalleja 924, Villa Crespo) da todos los
# jueves a las 18 el ciclo "Cine para Lectores": introducción, película y
# debate, gratis. Ni buenosaires.gob.ar ni la biblioteca publican la grilla; la
# agenda cultural de la Comuna 15 sube un post por mes con el programa entero,
# siempre armado igual:
#
#   La Red de Bibliotecas presenta el último ciclo del año de Cine para
#   Lectores: Muestra de cine argentino reciente. Desde el 5 de noviembre …
#   Noviembre
#   Jueves 19 a las 18hs: “Mixtape La Pampa” (Argentina-Chile, 2023, 104´), de Andrés Di Tella.
#   Diciembre
#   Jueves 3 a las 18hs: “La gruta continua” (Argentina, 2023, 85´), de Julián D’Angiolillo.
#
# Se lee por la API de WordPress del sitio (/wp-json/wp/v2/posts?search=…).
#
# El mes no siempre está: a veces hay un renglón "Noviembre", a veces no
# (agosto de 2026 arrancó el 6/8 y siguió el 3/9 sin decirlo). Se resuelve
# como en Morón: el primer mes, desde el del post, en que "Jueves 3" cae
# jueves, y nunca antes de la función anterior. Si no cae en ninguno, no sale.
#
# Entre paréntesis viene el título original (si es extranjera), el país, el
# año y la duración, en el orden que se le ocurra a quien carga ("2018, Chile,
# 75´"; "Chile, Argentina, España, Francia-2024, 77´"; "Citizen Langlois, 1995,
# 69´").
#
# El ciclo es "Cine para Lectores - <lo que va después de los dos puntos>",
# como en el flyer ("Cine para Lectores: Muestra de cine argentino reciente" →
# "Cine para Lectores - Cine argentino reciente"). Pedido de Mateo, 19/11/2026,
# con la story de Andrés Di Tella.

LECTORES_CINE = "Casa de la Lectura y la Escritura"
LECTORES_PROGRAMA = "Cine para Lectores"
LECTORES_API = ("https://agendacultural15.com/wp-json/wp/v2/posts?search=cine%20para%20lectores"
                "&per_page=4&_fields=date,modified,link,title,content")
_LECTORES_FUNCION_RE = re.compile(
    r"(lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo)\s+(\d{1,2})\s+a\s+las\s+"
    r"(\d{1,2})(?:[:.](\d{2}))?\s*(?:hs?|horas)?\.?\s*:\s*[“\"«](.+?)[”\"»]\s*"
    r"(?:\(([^)]*)\))?\s*,?\s*(?:de\s+(.+?))?\s*\.?\s*$", re.IGNORECASE)
_LECTORES_CICLO_RE = re.compile(r"Cine\s+para\s+Lectores\s*:\s*([^.,:\n]+)", re.IGNORECASE)
_LECTORES_DUR_RE = re.compile(r"(\d{2,3})\s*(?:[´'’′]|min(?:utos?|s|\.)?)\s*$", re.IGNORECASE)
_LECTORES_PAISES = _MORON_PAISES | {
    "peru", "reino unido", "japon", "corea del sur", "china", "rusia", "suecia", "dinamarca",
    "noruega", "finlandia", "polonia", "hungria", "grecia", "belgica", "holanda", "paises bajos",
    "suiza", "austria", "irlanda", "canada", "iran", "india", "israel", "turquia", "taiwan",
    "rumania", "senegal", "egipto", "marruecos", "luxemburgo", "republica dominicana",
    "guatemala", "costa rica", "panama", "nicaragua", "el salvador", "honduras", "uruguay",
}


def _lectores_ciclo(texto: str) -> str:
    """"Cine para Lectores: Muestra de cine argentino reciente" →
    "Cine para Lectores - Cine argentino reciente"."""
    m = _LECTORES_CICLO_RE.search(texto)
    if not m:
        return LECTORES_PROGRAMA
    sub = re.sub(r"^(?:muestra|ciclo|selecci[óo]n)\s+de\s+", "", m.group(1).strip(), flags=re.IGNORECASE)
    sub = re.sub(r"\s+", " ", sub).strip(" .")
    if not sub:
        return LECTORES_PROGRAMA
    return f"{LECTORES_PROGRAMA} - {sub[0].upper()}{sub[1:]}"


def _lectores_es_pais(txt: str) -> list[str]:
    partes = [p.strip() for p in re.split(r"\s*[/–-]\s*|\s+y\s+", txt) if p.strip()]
    if partes and all(_sin_acentos(p).lower() in _LECTORES_PAISES for p in partes):
        return partes
    return []


def _lectores_ficha(parentesis: str) -> dict:
    """"Le beau Serge, Francia, 1959, 99´" → {original_title, country, year, duration}."""
    out: dict = {"original_title": "", "country": "", "year": None, "duration": None}
    paises: list[str] = []
    resto: list[str] = []
    for item in (c.strip() for c in (parentesis or "").split(",")):
        if not item:
            continue
        # "Francia-2024": el país y el año pegados.
        pegado = re.fullmatch(r"(.+?)\s*[-–]\s*((?:18|19|20)\d{2})", item)
        if pegado and _lectores_es_pais(pegado.group(1)):
            paises += _lectores_es_pais(pegado.group(1))
            out["year"] = out["year"] or int(pegado.group(2))
        elif re.fullmatch(r"(?:18|19|20)\d{2}", item):
            out["year"] = out["year"] or int(item)
        elif _LECTORES_DUR_RE.fullmatch(item):
            out["duration"] = out["duration"] or int(_LECTORES_DUR_RE.fullmatch(item).group(1))
        elif _lectores_es_pais(item):
            paises += _lectores_es_pais(item)
        else:
            resto.append(item)
    out["country"] = ", ".join(dict.fromkeys(paises))
    # Lo que no es país, año ni duración y va adelante es el título original.
    if resto:
        out["original_title"] = ", ".join(resto)
    return out


def _lectores_fecha(mes_desde: int, anio_desde: int, dia: int, dia_semana: int,
                    no_antes: date) -> Optional[date]:
    """El primer `dia` desde `mes_desde` (ese mes y los dos siguientes) que cae
    en `dia_semana` y no es anterior a `no_antes`."""
    for k in range(3):
        mes = (mes_desde - 1 + k) % 12 + 1
        anio = anio_desde + (mes_desde - 1 + k) // 12
        try:
            d = date(anio, mes, dia)
        except ValueError:
            continue
        if d.weekday() == dia_semana and d >= no_antes:
            return d
    return None


def _lectores_funciones(post: dict) -> list[Screening]:
    """Las funciones de un post de la agenda, sin filtrar por fecha."""
    cuerpo = str((post.get("content") or {}).get("rendered") or "")
    # Un renglón por párrafo o <br>: las negritas parten la línea por la mitad
    # ("<strong>Jueves 5 a las 18hs</strong>: “Los ríos” …").
    cuerpo = re.sub(r"(?i)<br\s*/?>|</(?:p|h\d|li|div)\s*>", "\n", cuerpo)
    texto = BeautifulSoup(cuerpo, "html.parser").get_text("")
    try:
        publicado = date.fromisoformat(str(post.get("date") or "")[:10])
    except ValueError:
        return []
    link = str(post.get("link") or "")

    # El post sale a fin del mes anterior o en los primeros días del mes.
    mes, anio = publicado.month, publicado.year
    no_antes = publicado - timedelta(days=10)
    ciclo = LECTORES_PROGRAMA
    out: list[Screening] = []
    for renglon in texto.split("\n"):
        renglon = re.sub(r"\s+", " ", renglon).strip()
        if not renglon:
            continue
        if _LECTORES_CICLO_RE.search(renglon):
            ciclo = _lectores_ciclo(renglon)
            continue
        solo_mes = MESES_ES.get(_sin_acentos(renglon).lower().strip(" .:"))
        if solo_mes and len(renglon) > 3:
            # Un renglón "Diciembre": de acá en adelante, ese mes.
            anio += 1 if solo_mes < mes else 0
            mes = solo_mes
            continue
        m = _LECTORES_FUNCION_RE.match(renglon)
        if not m:
            continue
        nombre_dia, dia, hh, mm, titulo, parentesis, director = m.groups()
        titulo = re.sub(r"\s+", " ", titulo).strip(" ,.")
        if not titulo or not (0 <= int(hh) <= 23):
            continue
        # Desde el mes del renglón o, si la función anterior ya es más tarde, desde el de ésa.
        desde = max((anio, mes), (no_antes.year, no_antes.month))
        fecha = _lectores_fecha(desde[1], desde[0], int(dia),
                                DIAS_ES[_sin_acentos(nombre_dia).lower()], no_antes)
        if not fecha:
            continue
        no_antes = fecha
        ficha = _lectores_ficha(parentesis or "")
        out.append(Screening(
            cine=LECTORES_CINE, title=titulo, fecha=fecha.isoformat(),
            hora=f"{int(hh):02d}:{mm or '00'}", ticket_url=link, ciclo=ciclo,
            director=(director or "").strip(" .,"), country=ficha["country"],
            year=ficha["year"], duration=ficha["duration"],
            original_title=ficha["original_title"],
        ))
    return out


def _lectores_posts(data) -> list[dict]:
    """Los posts del ciclo en la Casa de la Lectura, del más nuevo al más viejo."""
    if not isinstance(data, list):
        return []
    posts = []
    for p in data:
        if not isinstance(p, dict):
            continue
        titulo = _sin_acentos(str((p.get("title") or {}).get("rendered") or "")).lower()
        if "cine para lectores" in titulo and "casa de la lectura" in titulo:
            posts.append(p)
    return sorted(posts, key=lambda p: str(p.get("date") or ""), reverse=True)


def scrape_lectores(semanas: int = 9) -> list[Screening]:
    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    try:
        data = json.loads(fetch_bytes(LECTORES_API).decode("utf-8", errors="replace"))
    except Exception as e:
        marcar_fuente_caida(LECTORES_CINE, f"agendacultural15.com no contestó ({type(e).__name__})")
        return []
    posts = _lectores_posts(data)
    if not posts:
        marcar_fuente_caida(LECTORES_CINE, "la agenda de la Comuna 15 ya no trae los posts "
                                           "de Cine para Lectores")
        return []
    if not _lectores_funciones(posts[0]):
        marcar_fuente_caida(LECTORES_CINE, "el último post de Cine para Lectores no trae "
                                           "ninguna función que el scraper sepa leer")
    # Del post más nuevo al más viejo: si dos dicen otra cosa para el mismo
    # día y hora, vale el último que salió.
    result: list[Screening] = []
    vistas: set[tuple] = set()
    for p in posts:
        for s in _lectores_funciones(p):
            if (s.fecha, s.hora) in vistas or not (today <= date.fromisoformat(s.fecha) <= cutoff):
                continue
            vistas.add((s.fecha, s.hora))
            result.append(s)
    return sorted(result, key=lambda s: (s.fecha, s.hora))


# ---------------------------------------------------------------------------
# Cineclub Turdera — por Instagram (@cineclubturdera)
# ---------------------------------------------------------------------------
# Proyecta los viernes en el Rotary Club de Turdera y no tiene web ni
# boletería: todo lo anuncia en Instagram. Se lee con la Business Discovery
# API de Meta y el token de las stories, igual que el plan B del Cosmos
# (instagram.com no: pide login y arriesga esa cuenta).
#
# Publican dos clases de post, siempre con el mismo armado (sonda del
# 18/11/2026, dos meses de posts):
#
#   El de la semana:                    El del mes:
#     VIERNES 20/11                       : Noviembre en CiNe Club TurDeRa
#                                         Viernes 6/11: Bad Apples (Jonatan
#     Stéphane (Timothée Hochet y         Etzler, Inglaterra, 2025). Thriller.
#     Lucas Pastor, Francia, 2023,        Viernes 13/11: Milán, calibre 9 (…
#     78min). Comedia negra.              …
#     …                                   21hs BUFFET / 22hs PELÍCULA
#     21hs buffet
#     22hs proyección
#
# El paréntesis es la ficha: director, país y año, a veces con el título
# original adelante ('"A bucket of blood", Roger Corman, EEUU, 1959') y la
# duración atrás. La hora de la función es la de "proyección" o "película",
# no la del buffet.
#
# Suben cada post tres o cuatro veces, y el del mes repite lo del semanal: por
# cada viernes manda el post más nuevo que lo nombra. El año sale de la fecha
# del post y se confirma con el día de la semana.

TURDERA_CINE = "Cineclub Turdera"
TURDERA_IG = "cineclubturdera"
_TURDERA_DIA_RE = re.compile(
    r"^\s*(lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo)\s+(\d{1,2})/(\d{1,2})"
    r"\s*:?\s*(.*)$", re.IGNORECASE)
_TURDERA_PELI_RE = re.compile(r"^(?P<titulo>[^()]+?)\s*\((?P<ficha>[^()]+)\)")
_TURDERA_HORA_RE = re.compile(
    r"(\d{1,2})(?:[:.](\d{2}))?\s*hs?\.?\s*(?:proyecci[óo]n|pel[íi]cula)", re.IGNORECASE)


def _turdera_ficha(ficha: str) -> Optional[dict]:
    """"Timothée Hochet y Lucas Pastor, Francia, 2023, 78min" →
    {director, country, year, duration, original_title}. None si no termina en
    director, país y año: sin eso no se sabe qué es cada campo."""
    campos = [c.strip() for c in ficha.split(",") if c.strip()]
    duracion = None
    if campos:
        m = re.fullmatch(r"(\d{2,3})\s*min(?:utos?|s|\.)?", campos[-1], re.IGNORECASE)
        if m:
            duracion = int(m.group(1))
            campos.pop()
    if len(campos) < 3 or not re.fullmatch(r"(?:18|19|20)\d{2}", campos[-1]):
        return None
    return {"year": int(campos[-1]), "country": campos[-2], "director": campos[-3],
            "duration": duracion,
            "original_title": ", ".join(campos[:-3]).strip(' "“”«»\'')}


def _turdera_post(caption: str, publicado: date, permalink: str = "") -> list[Screening]:
    """Las funciones que anuncia un post."""
    lineas = [l.strip() for l in (caption or "").split("\n")]
    hora = _TURDERA_HORA_RE.search(caption or "")
    if not hora or not (0 <= int(hora.group(1)) <= 23):
        return []              # sin la hora de la proyección no se publica
    hh = f"{int(hora.group(1)):02d}:{hora.group(2) or '00'}"
    out: list[Screening] = []
    for i, linea in enumerate(lineas):
        m = _TURDERA_DIA_RE.match(linea)
        if not m:
            continue
        # La película va en el mismo renglón (post del mes) o en el primero
        # con texto que le sigue (post de la semana).
        resto = m.group(4).strip() or next((l for l in lineas[i + 1:i + 4] if l), "")
        peli = _TURDERA_PELI_RE.match(resto)
        ficha = _turdera_ficha(peli.group("ficha")) if peli else None
        if not ficha:
            continue
        dia, mes = int(m.group(2)), int(m.group(3))
        fecha = _moron_fecha(mes, dia, _MORON_DIAS[_sin_acentos(m.group(1)).lower()], publicado)
        if not fecha:
            continue           # el día de la semana no coincide: error de tipeo
        out.append(Screening(
            cine=TURDERA_CINE, title=peli.group("titulo").strip(), fecha=fecha.isoformat(),
            hora=hh, ticket_url=permalink, director=ficha["director"],
            country=ficha["country"], year=ficha["year"], duration=ficha["duration"],
            original_title=ficha["original_title"],
        ))
    return out


def _turdera_anunciados(caption: str, publicado: date) -> set[str]:
    """Las fechas que nombra un post con su día ("VIERNES 4/12", "Viernes
    11/12: …"), se lean o no sus películas."""
    out: set[str] = set()
    for linea in (caption or "").split("\n"):
        m = _TURDERA_DIA_RE.match(linea.strip())
        if m:
            fecha = _moron_fecha(int(m.group(3)), int(m.group(2)),
                                 _MORON_DIAS[_sin_acentos(m.group(1)).lower()], publicado)
            if fecha:
                out.add(fecha.isoformat())
    return out


def _turdera_publicado(p: dict) -> Optional[date]:
    try:
        return datetime.strptime(p["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(_ART).date()
    except (KeyError, TypeError, ValueError):
        return None


def _turdera_funciones(posts: list) -> list[Screening]:
    """De todos los posts, una función por viernes: la del post más nuevo."""
    cubiertas: set[str] = set()
    result: list[Screening] = []
    for p in sorted((p for p in posts if isinstance(p, dict)),
                    key=lambda p: str(p.get("timestamp", "")), reverse=True):
        publicado = _turdera_publicado(p)
        if not publicado:
            continue
        funciones = _turdera_post(p.get("caption") or "", publicado, p.get("permalink", ""))
        nuevas = {s.fecha for s in funciones} - cubiertas
        cubiertas |= nuevas
        result += [s for s in funciones if s.fecha in nuevas]
    result.sort(key=lambda s: (s.fecha, s.hora))
    return result


def scrape_turdera(semanas: int = 9) -> list[Screening]:
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        marcar_fuente_caida(TURDERA_CINE, "falta IG_ACCESS_TOKEN para leer su Instagram")
        return []
    consulta = os.environ.get("IG_USER_ID", "").strip() or COSMOS_IG_CONSULTA
    campos = (f"business_discovery.username({TURDERA_IG})"
              "{media.limit(30){caption,timestamp,permalink}}")
    try:
        data = _graph_get(consulta, {"fields": campos, "access_token": token})
    except Exception as e:
        marcar_fuente_caida(TURDERA_CINE, f"Instagram no contestó: {e}")
        return []
    posts = [p for p in data.get("business_discovery", {}).get("media", {}).get("data", [])
             if isinstance(p, dict)]
    if not posts:
        marcar_fuente_caida(TURDERA_CINE, f"Instagram no devolvió ningún post de @{TURDERA_IG}")
        return []
    funciones = _turdera_funciones(posts)
    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    if not funciones:
        marcar_fuente_caida(TURDERA_CINE, f"ninguno de sus {len(posts)} posts trae una función "
                                          f"con el formato de siempre")
    else:
        # Un post nuevo con otro armado no se notaba: los viejos se seguían
        # leyendo y la sala quedaba en cero como si no hubiera programado. Una
        # fecha por venir que un post nombra ("VIERNES 4/12") y que no dio
        # función es un formato que no se entiende, no una sala sin funciones.
        leidas = {s.fecha for s in funciones}
        sin_leer = sorted({f for p in posts if _turdera_publicado(p)
                           for f in _turdera_anunciados(p.get("caption") or "", _turdera_publicado(p))
                           if f >= today.isoformat() and f not in leidas})
        if sin_leer:
            fechas = ", ".join(f"{date.fromisoformat(f):%d/%m}" for f in sin_leer)
            print(f"[turdera: anuncian el {fechas} y no se lee]", end=" ", flush=True)
            marcar_fuente_caida(TURDERA_CINE, f"anuncian el {fechas} pero el post no tiene el "
                                              f"formato de siempre (película con director, país "
                                              f"y año, y la hora de la proyección)")
    result = [s for s in funciones if today <= date.fromisoformat(s.fecha) <= cutoff]
    if not result:
        # Sin esto, un cero en el log no dice si la sala no programó o si no se
        # pudo leer: el último post y la última función que dieron los posts.
        ultimo = max((d for d in map(_turdera_publicado, posts) if d), default=None)
        ultima = max((s.fecha for s in funciones), default="")
        print(f"[turdera: {len(posts)} post{'s' if len(posts) != 1 else ''}"
              + (f", el último del {ultimo:%d/%m}" if ultimo else "")
              + (f"; la última función anunciada, el {date.fromisoformat(ultima):%d/%m}" if ultima else "")
              + "]", end=" ", flush=True)
    return result


# ---------------------------------------------------------------------------
# Videoclub Ichi — por Instagram (@videoclub.ichi)
# ---------------------------------------------------------------------------
# La videoteca de Yoichiro Higa (el del videoclub Aliens, que cerró en octubre
# de 2026) pasa una película por mes en Club Lupín, Honduras 4137, con feria de
# películas antes. Entrada libre. No tiene web: todo sale en su Instagram, que
# se lee con la Business Discovery API como el de Turdera.
#
# Un post por función, siempre con el mismo armado (sonda del 8/12/2026, posts
# de septiembre a diciembre):
#
#   🎬Vamos a proyectar “Nazareno Cruz y el lobo” (1975) de Leonardo Favio, …
#   📅Viernes 18 de diciembre
#   🕣HORARIO: 20hs (feria) y 21hs (proyección)
#   🎬Duración: 92min
#
# La película es la primera entre comillas, con el año entre paréntesis y "de
# Director" detrás cuando están (a veces falta uno o los dos). La hora es la
# de "(proyección)"; si el horario trae una sola hora, ésa. El año de la fecha
# sale del post y se confirma con el día de la semana. Por cada fecha manda el
# post más nuevo.

ICHI_CINE = "Videoclub Ichi"
ICHI_IG = "videoclub.ichi"
_ICHI_FECHA_RE = re.compile(
    r"(lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo)\s+(\d{1,2})\s+de\s+"
    r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|"
    r"noviembre|diciembre)", re.IGNORECASE)
_ICHI_HORARIO_RE = re.compile(r"HORARIO\s*:?\s*(.+)", re.IGNORECASE)
_ICHI_HORA_RE = re.compile(r"(\d{1,2})(?:[:.](\d{2}))?\s*hs?\b\.?\s*(\([^)]*\))?", re.IGNORECASE)
_ICHI_PELI_RE = re.compile(
    r"[“\"«](?P<titulo>[^”\"»\n]{2,80})[”\"»]\s*(?:\((?P<anio>(?:18|19|20)\d{2})\))?"
    r"(?:\s*de\s+(?P<director>[A-ZÁÉÍÓÚÑ][^,.;:!?\n(]{2,60}?)\s*(?=[,.;:!?\n(]|$))?")
_ICHI_DUR_RE = re.compile(r"Duraci[óo]n\s*:?\s*(\d{2,3})\s*m", re.IGNORECASE)


def _ichi_hora(caption: str) -> Optional[str]:
    """La hora de la proyección: la marcada "(proyección)" o, si el horario
    trae una sola hora, ésa."""
    m = _ICHI_HORARIO_RE.search(caption or "")
    if not m:
        return None
    horas = [h for h in _ICHI_HORA_RE.finditer(m.group(1)) if 0 <= int(h.group(1)) <= 23]
    elegida = next((h for h in horas if h.group(3) and re.search(r"proyec", h.group(3), re.I)), None)
    if not elegida and len(horas) == 1 and not horas[0].group(3):
        elegida = horas[0]
    if not elegida:
        return None
    return f"{int(elegida.group(1)):02d}:{elegida.group(2) or '00'}"


def _ichi_post(caption: str, publicado: date, permalink: str = "") -> list[Screening]:
    """La función que anuncia un post, o nada si le falta fecha, hora o título."""
    caption = caption or ""
    hora = _ichi_hora(caption)
    peli = _ICHI_PELI_RE.search(caption)
    if not hora or not peli:
        return []
    fechas = []
    for m in _ICHI_FECHA_RE.finditer(caption):
        fecha = _moron_fecha(MESES_ES[_sin_acentos(m.group(3)).lower()], int(m.group(2)),
                             _MORON_DIAS[_sin_acentos(m.group(1)).lower()], publicado)
        if fecha and fecha not in fechas:
            fechas.append(fecha)
    if len(fechas) != 1:
        return []              # sin fecha, o el día no coincide, o dos fechas distintas
    dur = _ICHI_DUR_RE.search(caption)
    return [Screening(
        cine=ICHI_CINE, title=peli.group("titulo").strip(), fecha=fechas[0].isoformat(),
        hora=hora, ticket_url=permalink,
        director=(peli.group("director") or "").strip(),
        year=int(peli.group("anio")) if peli.group("anio") else None,
        duration=int(dur.group(1)) if dur else None,
    )]


def _ichi_funciones(posts: list) -> list[Screening]:
    """De todos los posts, una función por fecha: la del post más nuevo."""
    cubiertas: set[str] = set()
    result: list[Screening] = []
    for p in sorted((p for p in posts if isinstance(p, dict)),
                    key=lambda p: str(p.get("timestamp", "")), reverse=True):
        publicado = _turdera_publicado(p)
        if not publicado:
            continue
        for s in _ichi_post(p.get("caption") or "", publicado, p.get("permalink", "")):
            if s.fecha not in cubiertas:
                cubiertas.add(s.fecha)
                result.append(s)
    result.sort(key=lambda s: (s.fecha, s.hora))
    return result


def scrape_ichi(semanas: int = 9) -> list[Screening]:
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        marcar_fuente_caida(ICHI_CINE, "falta IG_ACCESS_TOKEN para leer su Instagram")
        return []
    consulta = os.environ.get("IG_USER_ID", "").strip() or COSMOS_IG_CONSULTA
    campos = (f"business_discovery.username({ICHI_IG})"
              "{media.limit(30){caption,timestamp,permalink}}")
    try:
        data = _graph_get(consulta, {"fields": campos, "access_token": token})
    except Exception as e:
        marcar_fuente_caida(ICHI_CINE, f"Instagram no contestó: {e}")
        return []
    posts = [p for p in data.get("business_discovery", {}).get("media", {}).get("data", [])
             if isinstance(p, dict)]
    if not posts:
        marcar_fuente_caida(ICHI_CINE, f"Instagram no devolvió ningún post de @{ICHI_IG}")
        return []
    funciones = _ichi_funciones(posts)
    if not funciones:
        marcar_fuente_caida(ICHI_CINE, f"ninguno de sus {len(posts)} posts trae una función "
                                       f"con el formato de siempre (película entre comillas, "
                                       f"fecha con el día y hora de la proyección)")
    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    result = [s for s in funciones if today <= date.fromisoformat(s.fecha) <= cutoff]
    if not result:
        ultimo = max((d for d in map(_turdera_publicado, posts) if d), default=None)
        ultima = max((s.fecha for s in funciones), default="")
        print(f"[ichi: {len(posts)} posts"
              + (f", el último del {ultimo:%d/%m}" if ultimo else "")
              + (f"; la última función anunciada, el {date.fromisoformat(ultima):%d/%m}" if ultima else "")
              + "]", end=" ", flush=True)
    return result


# ---------------------------------------------------------------------------
# La Mula Club de Cine — su sitio en Passline
# ---------------------------------------------------------------------------
# La Mula vende por Passline y su página lista lo que viene, una tarjeta por
# evento. La arma el servidor: no hay API ni pedido aparte que traiga los
# datos (los únicos pedidos de la página son de medición).
#
#   <div class="masonry-item">
#     <a href="https://www.passline.com/sitio-evento/cortos-en-la-mula-2211-a-las-1830hs">…</a>
#     <div class="descripcion-evento">
#       <span class="h4" title="Cortos en La Mula - 22/11 a las 18.30hs">…</span>
#       <li class="fecha-site">22 de Noviembre 2026 a las 18:30</li>
#       <li class="lugar-site"><div>Metauro Espacio Cultural</div></li>
#
# OJO: no está dada de alta en run.py ni en la web. Passline está detrás de
# Cloudflare y le contesta 403 con el control anti-bots ("Just a moment…") a
# todo pedido que no venga de un navegador, desde la Mac y desde el runner:
# scrape_mula() hoy devuelve cero y dice por qué. El parser sí está probado,
# contra la página que Mateo guardó desde su Chrome el 18/11/2026
# (test_mula.py). Pasar ese control es saltear una detección de bots; quedó
# como decisión de Mateo, igual que con la Casa del Bicentenario.

MULA_CINE = "La Mula Club de Cine"
MULA_URL = "https://www.passline.com/sitio/la-mula-club-de-cine-849412648"
# "22 de Noviembre 2026 a las 18:30"
_MULA_FECHA_RE = re.compile(
    r"(\d{1,2})\s+de\s+([a-záéíóú]+)\s+(?:de\s+)?(\d{4})\s+a\s+las\s+(\d{1,2})[:.](\d{2})",
    re.IGNORECASE)
# El nombre del evento trae el día y la hora atrás: " - 22/11 a las 18.30hs".
_MULA_COLA_RE = re.compile(
    r"\s*[-–—]\s*\d{1,2}/\d{1,2}(?:/\d{2,4})?"
    r"(?:\s+a\s+las\s+\d{1,2}(?:[.:]\d{2})?\s*(?:hs?\.?)?)?\s*$", re.IGNORECASE)
# Lo que una sala de cine también vende por la ticketera y no es una función.
_MULA_NO_CINE_RE = re.compile(r"\b(taller(?:es)?|cursos?|seminarios?|clases?|charlas?)\b",
                              re.IGNORECASE)


def _mula_funciones(html: str) -> list[Screening]:
    """Las funciones de la página de La Mula en Passline, sin filtrar por fecha."""
    soup = BeautifulSoup(html, "html.parser")
    result: list[Screening] = []
    vistas: set[tuple] = set()
    for desc in soup.select(".descripcion-evento"):
        tarjeta = desc.find_parent(class_="masonry-item") or desc.parent
        h = desc.select_one(".h4") or desc.find(["h3", "h4"])
        nombre = re.sub(r"\s+", " ", (h.get("title") or h.get_text(" ", strip=True))
                        if h else "").strip()
        cuando = desc.select_one(".fecha-site")
        m = _MULA_FECHA_RE.search(re.sub(r"\s+", " ", cuando.get_text(" ", strip=True))
                                  if cuando else "")
        if not nombre or not m:
            continue           # sin nombre o sin una fecha sola no hay función
        mes = MESES_ES.get(_sin_acentos(m.group(2)).lower())
        try:
            dia = date(int(m.group(3)), mes or 0, int(m.group(1)))
        except ValueError:
            continue
        hh, mm = int(m.group(4)), m.group(5)
        if hh > 23 or int(mm) > 59:
            continue
        titulo = _MULA_COLA_RE.sub("", nombre).strip() or nombre
        if _MULA_NO_CINE_RE.search(titulo):
            continue
        a = tarjeta.select_one('a[href*="sitio-evento/"]') if tarjeta is not None else None
        clave = (titulo.lower(), dia, hh, mm)
        if clave in vistas:
            continue
        vistas.add(clave)
        result.append(Screening(
            cine=MULA_CINE, title=titulo, fecha=dia.isoformat(), hora=f"{hh:02d}:{mm}",
            ticket_url=urllib.parse.urljoin(MULA_URL, a["href"]) if a else MULA_URL,
        ))
    return result


def scrape_mula(semanas: int = 9) -> list[Screening]:
    today = date.today()
    cutoff = today + timedelta(weeks=semanas)
    try:
        # Un solo intento: si Passline dice que no, insistir no cambia nada.
        html = fetch_bytes(MULA_URL, intentos=1).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        marcar_fuente_caida(MULA_CINE, f"Passline rechazó el pedido (HTTP {e.code}): su página "
                                       f"pide el control anti-bots de Cloudflare")
        return []
    except Exception as e:
        marcar_fuente_caida(MULA_CINE, f"Passline no contestó ({type(e).__name__})")
        return []
    if _CF_CHALLENGE_RE.search(html[:4000]):
        marcar_fuente_caida(MULA_CINE, "Passline contestó con el control anti-bots de "
                                       "Cloudflare en vez de la página")
        return []
    funciones = _mula_funciones(html)
    if not funciones and "mt-eventos-home" not in html and "descripcion-evento" not in html:
        # Sin eventos la página trae igual el bloque vacío; si no está, cambió.
        marcar_fuente_caida(MULA_CINE, "la página de La Mula en Passline cambió de armado")
        return []
    return [s for s in funciones if today <= date.fromisoformat(s.fecha) <= cutoff]


# ---------------------------------------------------------------------------
# Caligari Autores — caligari.com.ar/autores
# ---------------------------------------------------------------------------
# Caligari no es una sala: programa en las de otros (el Gaumont desde 2026; el
# Multiplex Belgrano desde enero de 2027, el Lorca y Cacodelphia desde febrero).
# Cada sala lo anuncia a su manera ("Festival Caligari" en el Gaumont) o no lo
# anuncia, así que lo que es de Caligari sale de su página, un bloque por
# función:
#
#   <div class="lp2-title">Citizen Kane</div>
#   <div class="lp2-dir">Orson Welles, 1941</div>
#   <div class="lp2-date">Miércoles 30 de Diciembre · 19.30 hs</div>
#   <div class="lp2-venue">CINE GAUMONT · Buenos Aires</div>
#   <a class="lp2-btn" href="…">Entradas a la venta próximamente→</a>
#
# Más abajo está el calendario del mes, que arma el navegador: los datos van en
# un <script>, un objeto por renglón. Ahí estaba todo enero de 2027 (los martes
# del Multiplex y un ciclo Hitchcock en el Gaumont) y no en los bloques:
#
#   var CAL = { anio: 2027, mes: 1, …
#     funciones: [
#       // JUEVES: { dia: 7, hora: '20 hs', cine: 'Cine Lorca', … },
#       { dia: 5, hora: '21 hs', cine: 'Cine Multiplex Belgrano', ciclo: 'martes',
#         titulo: 'Serpico', director: 'Sidney Lumet', anio: '1973', … },
#
# Los renglones comentados son borradores que la página no muestra: no salen.
# El calendario de la portada está más atrasado que éste (12 Angry Men el 20 en
# vez del 13); se lee sólo el de /autores/.
#
# No entra a run.py como una sala más. Una función del Gaumont que viniera de
# acá contaría como traída por el Gaumont el día que el Gaumont se cae, y
# taparía la falla. Se suma al final, sobre la lista ya armada (sumar_caligari):
# si la sala ya tiene la película, sólo le pone el ciclo; si no, la agrega.

CALIGARI_URL = "https://caligari.com.ar/autores/"
CALIGARI_CICLO = "Caligari Autores"          # el `ciclo` de data/festivales.json
CALIGARI_MANUAL_PATH = Path(__file__).parent / "data" / "caligari_manual.json"
_CALIGARI_SALAS = {"gaumont": "Cine Gaumont", "multiplex belgrano": "Multiplex Belgrano",
                   "lorca": "Cine Lorca", "cacodelphia": "Cacodelphia"}
_CALIGARI_CUANDO_RE = re.compile(
    r"(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\s+(\d{1,2})\s+de\s+([a-z]+)"
    r"\D*?(\d{1,2})(?:[.:](\d{2}))?\s*h", re.IGNORECASE)


def _caligari_funciones(soup: BeautifulSoup, hoy: date) -> list[Screening]:
    """Las funciones de la página, sin filtrar por fecha. La que no tiene
    título, sala conocida o una fecha que coincida con su día no sale."""
    result: list[Screening] = []
    for h in soup.select(".lp2-title"):
        bloque = h.find_parent(lambda x: x.select_one(".lp2-date") and x.select_one(".lp2-btn"))
        titulo = re.sub(r"\s+", " ", h.get_text(" ", strip=True))
        if not titulo or bloque is None or len(bloque.select(".lp2-title")) != 1:
            continue

        def texto(sel: str) -> str:
            e = bloque.select_one(sel)
            return re.sub(r"\s+", " ", e.get_text(" ", strip=True)) if e else ""

        cine = _caligari_sala(texto(".lp2-venue"))
        m = _CALIGARI_CUANDO_RE.search(_sin_acentos(texto(".lp2-date")))
        mes = MESES_ES.get(m.group(3).lower()) if m else None
        dia = _moron_fecha(mes, int(m.group(2)), _MORON_DIAS[m.group(1).lower()], hoy) if mes else None
        if not cine or not dia or int(m.group(4)) > 23:
            print(f"[caligari: no se entiende «{titulo}»: {texto('.lp2-date')}, "
                  f"{texto('.lp2-venue')}]", end=" ", flush=True)
            continue
        # "Frank Capra, 1946"
        ficha = re.match(r"(.+?)(?:,\s*((?:18|19|20)\d{2}))?$", texto(".lp2-dir"))
        # Mientras no hay venta el botón queda con el link de otra película (el
        # de Citizen Kane era el de Jeanne Dielman), y agotada no lleva a nada.
        boton = bloque.select_one(".lp2-btn")
        link = boton.get("href") or ""
        if not link.startswith("http") or re.search(r"proximamente|agotad",
                                                    _sin_acentos(boton.get_text()), re.I):
            link = CALIGARI_URL
        result.append(Screening(
            cine=cine, title=titulo, fecha=dia.isoformat(),
            hora=f"{int(m.group(4)):02d}:{m.group(5) or '00'}",
            ticket_url=link, ciclo=CALIGARI_CICLO,
            director=ficha.group(1).strip() if ficha else "",
            year=int(ficha.group(2)) if ficha and ficha.group(2) else None))
    return result


def _caligari_sala(lugar: str) -> str:
    lugar = f" {titulo_norm(lugar)} "
    return next((c for clave, c in _CALIGARI_SALAS.items() if f" {clave} " in lugar), "")


def _caligari_calendario(js: str) -> list[Screening]:
    """Las funciones del calendario del mes, sin las comentadas."""
    # Sólo el comentario que ocupa el renglón: "//" también está en los links.
    js = re.sub(r"(?m)^\s*//.*$", "", re.sub(r"(?s)/\*.*?\*/", "", js))
    anio, mes = (re.search(rf"\b{c}:\s*(\d+)", js) for c in ("anio", "mes"))
    ini = js.find("funciones:")
    if not anio or not mes or ini < 0:
        return []

    def campos(objeto: str) -> dict:
        return {k: (d or a or c).replace("\\'", "'").replace('\\"', '"').strip()
                for k, a, c, d in re.findall(
                    r"""\b(\w+):\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)"|(\d+))""", objeto)}

    # Un ciclo adentro de Caligari ("Ciclo Hitchcock") va como sección; los
    # otros nombres son el día o la línea de siempre y no agregan nada.
    nombres = dict(re.findall(r"(\w+):\s*\{\s*nombre:\s*'([^']+)'", js[:ini]))
    result: list[Screening] = []
    cadena = r"""'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*\""""
    for m in re.finditer(r"\{\s*dia:(?:" + cadena + r"|[^{}'\"])*\}", js[ini:]):
        f = campos(m.group(0))
        cine = _caligari_sala(f.get("cine", ""))
        hora = re.match(r"(\d{1,2})(?:[.:](\d{2}))?\s*h", f.get("hora", ""), re.IGNORECASE)
        try:
            dia = date(int(anio.group(1)), int(mes.group(1)), int(f["dia"]))
        except (KeyError, ValueError):
            dia = None
        if not cine or not dia or not hora or int(hora.group(1)) > 23 or not f.get("titulo"):
            print(f"[caligari: no se entiende «{f.get('titulo', '')}» del calendario: "
                  f"{f.get('dia')}, {f.get('hora')}, {f.get('cine')}]", end=" ", flush=True)
            continue
        ciclo = nombres.get(f.get("ciclo", ""), "")
        result.append(Screening(
            cine=cine, title=f["titulo"], fecha=dia.isoformat(),
            hora=f"{int(hora.group(1)):02d}:{hora.group(2) or '00'}",
            ticket_url=f["link"] if f.get("link", "").startswith("http") else CALIGARI_URL,
            ciclo=f"{CALIGARI_CICLO} - {ciclo}" if ciclo.lower().startswith("ciclo ") else CALIGARI_CICLO,
            director=f.get("director", ""),
            year=int(f["anio"]) if re.fullmatch(r"(?:18|19|20)\d{2}", f.get("anio", "")) else None))
    return result


def _sumar_caligari_manual(funciones: list[Screening], del_mes: list[Screening]) -> list[Screening]:
    """Agrega lo cargado a mano (data/caligari_manual.json) que la página ya no
    muestra: el calendario es de un mes solo, y cuando pasen a febrero lo que
    quede de enero desaparece de ahí. En el mes que el calendario sí muestra
    manda la página, así una función que muevan o levanten no queda fantasma."""
    if not CALIGARI_MANUAL_PATH.exists():
        return funciones
    try:
        filas = json.loads(CALIGARI_MANUAL_PATH.read_text(encoding="utf-8"))["screenings"]
    except Exception as e:
        print(f"[caligari_manual.json ilegible: {e}]", end=" ", flush=True)
        return funciones
    meses = {s.fecha[:7] for s in del_mes}
    en_pagina = {(s.cine, titulo_norm(s.title)) for s in funciones if s not in del_mes}
    return funciones + [
        Screening(ticket_url=f.get("ticket_url") or CALIGARI_URL,
                  **{k: v for k, v in f.items() if k != "ticket_url"})
        for f in filas
        if f["fecha"][:7] not in meses and (f["cine"], titulo_norm(f["title"])) not in en_pagina]


def scrape_caligari(semanas: int = 9) -> Optional[list[Screening]]:
    """Lo que viene de Caligari, o None si la página no se pudo leer."""
    try:
        soup = fetch_html(CALIGARI_URL)
    except Exception as e:
        print(f"[caligari: la página no contestó: {e}]", end=" ", flush=True)
        return None
    hoy = date.today()
    funciones = _caligari_funciones(soup, hoy)
    calendario = next((x.string for x in soup.find_all("script")
                       if x.string and "var CAL" in x.string and "funciones:" in x.string), "")
    del_mes = _caligari_calendario(calendario)
    if not del_mes:
        print("[caligari: sin calendario del mes]", end=" ", flush=True)
    # La que está en los dos lados, la del bloque: trae el link de las entradas.
    vistas = {(s.cine, s.fecha, s.hora) for s in funciones}
    funciones += [s for s in del_mes if (s.cine, s.fecha, s.hora) not in vistas]
    if not funciones:
        print("[caligari: ninguna función con el formato de siempre]", end=" ", flush=True)
        return None
    funciones = _sumar_caligari_manual(funciones, del_mes)
    hasta = hoy + timedelta(weeks=semanas)
    return [s for s in funciones if hoy <= date.fromisoformat(s.fecha) <= hasta]


def _misma_ficha(a: dict, b: dict) -> bool:
    """¿Dos filas de la cartelera son la misma película? Por Letterboxd, por
    cualquiera de sus títulos ("El ciudadano" y "Citizen Kane" comparten el
    original) o, a la misma hora, por director y año: Hitchcock estrenó dos en
    1954 y un mismo día pueden estar las dos."""
    if a.get("letterboxd") and a.get("letterboxd") == b.get("letterboxd"):
        return True
    ta, tb = ({titulo_norm(s.get(c) or "") for c in ("title_es", "title_en", "original_title")} - {""}
              for s in (a, b))
    if any(misma_pelicula(x, y) for x in ta for y in tb):
        return True
    da, db = (titulo_norm(s.get("director") or "") for s in (a, b))
    return bool(a["hora"] == b["hora"] and da and da == db and a.get("year") and b.get("year")
                and abs(int(a["year"]) - int(b["year"])) <= 1)


def sumar_caligari(screenings: list[dict], de_caligari: list[dict]) -> tuple[int, int]:
    """Pone el ciclo a las funciones que la sala ya tiene y agrega las que no.
    Modifica `screenings`. Devuelve (marcadas, agregadas)."""
    marcadas = agregadas = 0
    for c in de_caligari:
        mismas = [s for s in screenings
                  if s["cine"] == c["cine"] and s["fecha"] == c["fecha"] and _misma_ficha(s, c)]
        # Si difieren en la hora manda la sala, siempre que no haya duda de cuál es.
        elegida = next((s for s in mismas if s["hora"] == c["hora"]),
                       mismas[0] if len(mismas) == 1 else None)
        if elegida:
            elegida["ciclo"] = c["ciclo"]
            marcadas += 1
        elif not mismas:
            screenings.append(dict(c))
            agregadas += 1
    return marcadas, agregadas


# ---------------------------------------------------------------------------
# Madrid
# ---------------------------------------------------------------------------
# La web tiene una cartelera por ciudad (la perilla de arriba a la derecha de
# index.html). Las funciones de Madrid se publican en data/cartelera-madrid.json
# y NO en data/cartelera.json, que es lo que leen las stories y el feed de
# Instagram, el newsletter y la auditoría: todo eso sigue siendo sólo de Buenos
# Aires sin tener que filtrar nada en ningún lado. run.py reparte por este set,
# así que un cine nuevo de Madrid tiene que entrar acá.
CINES_MADRID = {"Cine Doré", "Cines Ideal", "Cineteca Madrid",
                "Cines Princesa", "Renoir Plaza de España", "Renoir Retiro",
                "Golem Madrid", "Embajadores Glorieta", "Embajadores Ercilla",
                "Artistic Metropol", "Cine Estudio", "Cines Callao",
                "Museo Reina Sofía", "Sala Equis"}

_MADRID = ZoneInfo("Europe/Madrid")


def hoy_madrid() -> date:
    """El día de hoy en Madrid. El runner corre en UTC y el pase de la noche
    de Buenos Aires (23:15 UTC) ya es el día siguiente allá: con date.today()
    se publicarían como de hoy las funciones que ya pasaron."""
    return datetime.now(_MADRID).date()


def _norm_madrid(s: str) -> str:
    """Clave para comparar títulos y nombres entre dos fuentes: sin acentos,
    sin mayúsculas y sin nada que no sea letra o número ("GOODBYE, DRAGON
    INN" y "Goodbye Dragon Inn" son lo mismo)."""
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s.lower())


# Marcas de formato que los cines de Madrid le pegan al título: no son parte
# del nombre de la película y, si quedan, la misma peli sale dos veces (una por
# versión) y las dos veces sin ficha, porque Letterboxd no la encuentra.
_MADRID_VERSION = (r"V\.?O\.?S\.?[EI]?\.?|VOSE|VOSI|V\.?E\.?|"
                   r"DOBLADA(?:\s+AL\s+ESPA[ÑN]OL)?|SUBTITULADA|3D|2D|ATMOS|OCAP|DIGITAL")
_MADRID_FORMATO_RE = re.compile(
    rf"\s*[\(\[]\s*(?:{_MADRID_VERSION})\s*[\)\]]\s*$", re.I)
# Los mismos marcadores pero sueltos al final, como los escribe Artistic
# Metropol ("PATRICK (1978) V.O.S.E."). Van aparte para no comerse un título
# que termine en una palabra parecida: acá se pide la marca entera.
_MADRID_FORMATO_SUELTO_RE = re.compile(
    rf"\s+(?:{_MADRID_VERSION})\s*$", re.I)
# Ciclos que van pegados al título, adelante con dos puntos o atrás entre
# corchetes. Es una lista a mano a propósito: partir por cualquier ":" se
# llevaría puesto "Spider-Man: Brand New Day".
_MADRID_CICLOS = (
    "domingo de clásicos", "domingos de clásicos", "clásicos al detalle",
    "cine en clave de piano", "sesión teta", "wilder cinema", "docs del mes",
    "martes cultural", "miércoles cultural", "aula renoir", "cine en familia",
)


# Lo que las salas proyectan pero no es cine: ópera, ballet y conciertos en
# directo o en diferido. Se filtran como en el Ideal (allá lo dice el propio
# JSON con ProjectionType); acá hay que mirar el título.
_MADRID_NO_CINE_RE = re.compile(
    r"(?:\b(?:[óo]pera|ballet)\b.{0,40}\ben\s+(?:directo|diferido)\b"
    r"|\blive\s+viewing\b|^concierto\b)", re.I)


def _madrid_es_cine(titulo: str) -> bool:
    return not _MADRID_NO_CINE_RE.search(titulo or "")


def _madrid_titulo_y_ciclo(titulo: str, ciclo: str = "") -> tuple[str, str]:
    """Saca del título la versión ('(VOSE)') y el ciclo ('Domingo de clásicos:
    El hombre tranquilo', 'Suspiria [wilder Cinema]'), que van a su columna."""
    t = re.sub(r"\s+", " ", titulo or "").strip()
    anterior = None
    while anterior != t:
        anterior = t
        t = _MADRID_FORMATO_RE.sub("", t).strip()
        t = _MADRID_FORMATO_SUELTO_RE.sub("", t).strip()
    for nombre in _MADRID_CICLOS:
        pref = re.match(rf"^\s*{re.escape(nombre)}\s*[:\-–]\s*(.+)$", t, re.I)
        if pref:
            return pref.group(1).strip(), ciclo or nombre.capitalize()
        suf = re.match(rf"^(.+?)\s*[\(\[]\s*{re.escape(nombre)}\s*[\)\]]\s*$", t, re.I)
        if suf:
            return suf.group(1).strip(), ciclo or nombre.capitalize()
    return t, ciclo


# ---------------------------------------------------------------------------
# Cine Doré — Filmoteca Española (Madrid)
# ---------------------------------------------------------------------------
# Dos fuentes, porque ninguna alcanza sola:
#
#   · La boletería (entradasfilmoteca.sacatuentrada.es) lista cada sesión con
#     título, año, director, sala y ciclo, y el link de compra. Es HTML armado
#     en el server y paginado (/es/busqueda?&pagina=N).
#   · El programa del mes en PDF, que se linkea desde la página de
#     proyecciones de la Filmoteca ("fe202609-programa.pdf").
#
# Manda el PDF en la HORA. La boletería carga las sesiones antes de abrir la
# venta y en esas el horario es un texto a mano que no siempre es el bueno: el
# 22/9/2026 decía 20:00 para My Heart is That Eternal Rose (27/9) y Goodbye
# Dragon Inn (29/9), y el programa las da a las 21:00. La del 29 no podía ser:
# La tierra de la gran promesa empieza a las 17:30 en la misma sala y dura
# 179'. Todas las diferencias eran de sesiones sin venta abierta.
#
# Del PDF sale además la duración, y las sesiones que la boletería todavía no
# cargó. El texto del PDF viene en mayúsculas y con el kerning roto ("V ARIETY",
# "REV ANCHA"), así que cuando la sesión está en la boletería el título sale de
# ahí. Si el PDF no se puede leer, se publica sólo lo que ya está a la venta:
# mejor una sesión menos que una a la hora equivocada.

DORE_CINE = "Cine Doré"
DORE_PROYECCIONES = ("https://www.cultura.gob.es/cultura/areas/cine/mc/fe/"
                     "programacion-actividades/proyecciones.html")
DORE_BOLETERIA = "https://entradasfilmoteca.sacatuentrada.es/es/busqueda?&pagina={n}"

# "/dam/jcr:…/fe202609-programa.pdf", y desde noviembre de 2026
# "/dam/jcr:…/programa-noviembre.pdf"; la página en inglés los linkea con /en
# adelante y alguno puede venir con el dominio.
_DORE_PDF_RE = re.compile(
    r'href="((?:https?://www\.cultura\.gob\.es)?(?:/[a-z]{2})?/dam/jcr:[^"]*?programa[^"]*?\.pdf)"',
    re.I)
_DORE_MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}
_DORE_MES_ANIO_RE = re.compile(
    r"\b(" + "|".join(_DORE_MESES) + r")\s+(?:de\s+)?(20\d{2})\b", re.I)
_DORE_DIA_RE = re.compile(
    r"^(?:LUNES|MARTES|MI[EÉ]RCOLES|JUEVES|VIERNES|S[AÁ]BADO|DOMINGO)\s+(\d{1,2})$")
# "17:30 H · SALA 1 · 127’", " 17:30 H             ·SALA 1 · 127", "19:00 H · SALA2 · 80’"
_DORE_HORA_RE = re.compile(r"^(\d{1,2}):(\d{2})\s*H\s*·\s*SALA\s*(\d+)\s*·?\s*(.*)$")
# "ANDRZEJ WAJDA, 1969", "RINGO LAM, TSUI HARK, 1992", "BARBARA HAMMER, 2026;"
_DORE_FICHA_RE = re.compile(r"^(?P<dir>.+?)\s*,\s*(?P<anio>(?:18|19|20)\d{2})\s*;?$")
# Notas al pie del calendario: "M1. Sesión con presentación", "X30. Cortometraje…"
_DORE_NOTA_RE = re.compile(r"^[A-Z]\d{1,2}\.\s")
_DORE_TARJETA_HORA_RE = re.compile(r"a las\s+(\d{1,2})[:.](\d{2})", re.I)
_DORE_TARJETA_SALA_RE = re.compile(r"\(\s*Sala\s*\d+\s*\.\s*(.+?)\s*\)\s*$", re.I)


def _dore_arreglar_kerning(t: str) -> str:
    """'V ARIETY' → 'VARIETY', 'RETRATOS F ANTASMA' → 'RETRATOS FANTASMA'.
    El texto del PDF parte la palabra donde el diseño le achicó el espacio a
    un par de letras. Sólo se pega el caso inequívoco, una consonante suelta:
    en castellano y en inglés no hay palabras de una consonante. 'REV ANCHA'
    queda como está, porque pegar cualquier palabra terminada en V o F a una
    que empieza con A rompería títulos de verdad ('WOLF AT THE DOOR')."""
    return re.sub(r"\b([B-DF-HJ-NP-TV-XZÑ]) (?=[A-ZÁÉÍÓÚÑ])", r"\1", t)


def _dore_programa(texto: str, anio: int, mes: int) -> list[dict]:
    """Sesiones del programa mensual en PDF (el texto que devuelve pypdf).

    Cada día es un bloque "MARTES 22" + una o dos líneas con los ciclos de las
    columnas, y cada sesión termina en su línea de hora:

        EVERYTHING FOR SALE
        ANDRZEJ WAJDA, 1969
        17:30 H · SALA 1 · 105’
        DCP. VOSE*. COLOR

    El título es lo que queda arriba de la ficha. En la primera sesión del día
    no se sabe dónde terminan los ciclos y dónde empieza un título de dos
    líneas, así que ahí el título queda vacío si es ambiguo (lo completa la
    boletería o la sesión no entra)."""
    dias: list[tuple[int, list[str]]] = []
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("PROGRAMA") or _DORE_NOTA_RE.match(linea):
            continue
        m = _DORE_DIA_RE.match(linea)
        if m:
            dias.append((int(m.group(1)), []))
        elif dias:
            dias[-1][1].append(linea)

    sesiones: list[dict] = []
    for dia, lineas in dias:
        try:
            fecha = date(anio, mes, dia)
        except ValueError:
            continue
        # Dónde empieza lo de cada sesión: después del formato de la anterior
        # (la línea que sigue a su hora). Para la primera, después de los ciclos.
        desde = 0
        primera = True
        for i, linea in enumerate(lineas):
            m = _DORE_HORA_RE.match(linea)
            if not m:
                continue
            previas = lineas[desde:i]
            fichas: list[tuple[str, int]] = []
            while previas and _DORE_FICHA_RE.match(previas[-1]):
                f = _DORE_FICHA_RE.match(previas.pop())
                fichas.insert(0, (f.group("dir").strip(), int(f.group("anio"))))
            if primera:
                # Al menos una línea es de los ciclos; si quedan dos, la otra
                # es el título. Con tres o más no se sabe cuál es cuál.
                previas = previas[1:] if len(previas) == 2 else []
            titulo = _dore_arreglar_kerning(" ".join(previas)).strip()
            minutos = [int(x) for x in re.findall(r"(\d{1,3})\s*['’]", m.group(4))]
            sesiones.append({
                "fecha": fecha.isoformat(),
                "hora": f"{int(m.group(1)):02d}:{m.group(2)}",
                "titulo": titulo,
                "fichas": fichas,
                "duracion": sum(minutos) or None,
            })
            desde = i + 2      # la hora + la línea del formato (DCP. VOSE. COLOR)
            primera = False
    return sesiones


def _dore_tarjetas(html: str) -> list[dict]:
    """Las sesiones de una página de la boletería."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for c in soup.select("div[data-fecha]"):
        h2 = c.select_one("h2.titulo")
        desc = c.select_one(".descripcion")
        if not h2 or not desc:
            continue
        texto = desc.get_text(" ", strip=True)
        hora = _DORE_TARJETA_HORA_RE.search(texto)
        if not hora:
            continue                      # bonos y abonos: no son sesiones
        titulo = h2.get_text(" ", strip=True)
        anio = None
        m = re.search(r"\s*\((\d{4})\)\s*$", titulo)
        if m:
            anio = int(m.group(1))
            titulo = titulo[:m.start()].strip()
        sub = c.select_one("h3.subtitulo")
        # Hasta la hora: lo de después es el aviso de la taquilla.
        fecha_hora = texto.split("*")[0].strip()
        ciclo = _DORE_TARJETA_SALA_RE.search(fecha_hora)
        compra = [a["href"].strip() for a in c.find_all("a", href=True)
                  if "/entradas/" in a["href"]]
        info = [a["href"].strip() for a in c.find_all("a", href=True)
                if "/productos/descripcion/" in a["href"]]
        out.append({
            "fecha": c["data-fecha"],
            "hora": f"{int(hora.group(1)):02d}:{hora.group(2)}",
            "titulo": titulo,
            "anio": anio,
            "director": sub.get_text(" ", strip=True) if sub else "",
            "ciclo": ciclo.group(1) if ciclo else "",
            "a_la_venta": bool(compra),
            "url": (compra or info or [""])[0],
        })
    return out


def _dore_misma_sesion(t: dict, p: dict) -> bool:
    """¿La tarjeta de la boletería `t` y la sesión del PDF `p` son la misma
    película? Por título (sin acentos ni puntuación, uno adentro del otro, que
    cubre los programas dobles: "Shirin" es "AUDIENCE + SHIRIN") o por
    director y año, que sobreviven a las erratas de un lado o del otro."""
    nt, np_ = _norm_madrid(t["titulo"]), _norm_madrid(p["titulo"])
    if nt and np_ and (nt in np_ or np_ in nt):
        return True
    nd = _norm_madrid(t["director"])
    for director, anio in p["fichas"]:
        if t["anio"] == anio and nd and (nd in _norm_madrid(director)
                                          or _norm_madrid(director) in nd):
            return True
    return False


def _dore_combinar(tarjetas: list[dict], programa: list[dict],
                   meses_con_programa: set[tuple[int, int]]) -> list[Screening]:
    result: list[Screening] = []
    usadas: set[int] = set()
    for t in tarjetas:
        y, m = int(t["fecha"][:4]), int(t["fecha"][5:7])
        candidatas = [i for i, p in enumerate(programa)
                      if p["fecha"] == t["fecha"] and i not in usadas
                      and _dore_misma_sesion(t, p)]
        # Si hay más de una (la misma película dos veces el mismo día), la de
        # la misma hora; si no, la única.
        misma_hora = [i for i in candidatas if programa[i]["hora"] == t["hora"]]
        elegida = (misma_hora or candidatas)[0] if (misma_hora or len(candidatas) == 1) else None
        hora, duracion = t["hora"], None
        if elegida is not None:
            usadas.add(elegida)
            p = programa[elegida]
            if p["hora"] != t["hora"]:
                print(f"[doré: {t['titulo']} {t['fecha']}: la boletería dice "
                      f"{t['hora']} y el programa {p['hora']} → {p['hora']}]",
                      end=" ", flush=True)
            hora, duracion = p["hora"], p["duracion"]
        elif (y, m) not in meses_con_programa and not t["a_la_venta"]:
            # Sin programa contra el cual chequear, la hora de una sesión que
            # todavía no está a la venta no es confiable (ver arriba).
            continue
        result.append(Screening(
            cine=DORE_CINE, title=t["titulo"], fecha=t["fecha"], hora=hora,
            ticket_url=t["url"] or DORE_PROYECCIONES, ciclo=t["ciclo"],
            director=t["director"], year=t["anio"], duration=duracion,
        ))
    # Las del programa que la boletería todavía no cargó.
    for i, p in enumerate(programa):
        if i in usadas or not p["titulo"]:
            continue
        director = ", ".join(d for d, _ in p["fichas"])
        anio = p["fichas"][0][1] if len(p["fichas"]) == 1 else None
        result.append(Screening(
            cine=DORE_CINE, title=p["titulo"], fecha=p["fecha"], hora=p["hora"],
            ticket_url=DORE_PROYECCIONES, director=director, year=anio,
            duration=p["duracion"],
        ))
    return result


def _dore_programas() -> tuple[list[dict], set[tuple[int, int]]]:
    """Las sesiones de los programas en PDF que estén linkeados hoy (a fin de
    mes suele haber dos: el que termina y el que viene)."""
    try:
        from pypdf import PdfReader
    except ImportError:
        print("[doré: falta pypdf, sin programa en PDF]", end=" ", flush=True)
        return [], set()
    import io
    try:
        html = fetch_bytes(DORE_PROYECCIONES).decode("utf-8", errors="replace")
    except Exception as e:
        print(f"[doré: la página de proyecciones no carga — {e}]", end=" ", flush=True)
        return [], set()
    sesiones: list[dict] = []
    meses: set[tuple[int, int]] = set()
    rutas = list(dict.fromkeys(_DORE_PDF_RE.findall(html)))
    if not rutas:
        print("[doré: la página de proyecciones no linkea ningún programa en PDF]",
              end=" ", flush=True)
    for ruta in rutas:
        archivo = ruta.rsplit("/", 1)[-1]
        url = ruta if ruta.startswith("http") else "https://www.cultura.gob.es" + ruta
        try:
            pdf = PdfReader(io.BytesIO(fetch_bytes(url, timeout=60)))
            texto = "\n".join(p.extract_text() or "" for p in pdf.pages)
        except Exception as e:
            print(f"[doré: el programa {archivo} no se pudo leer — {e}]",
                  end=" ", flush=True)
            continue
        cuando = _dore_mes_del_programa(archivo, texto, hoy_madrid())
        if not cuando:
            print(f"[doré: no se sabe de qué mes es {archivo}]", end=" ", flush=True)
            continue
        anio, mes = cuando
        del_mes = _dore_programa(texto, anio, mes)
        if del_mes:
            sesiones.extend(del_mes)
            meses.add((anio, mes))
        else:
            print(f"[doré: el programa {archivo} ({anio}-{mes:02d}) no trajo sesiones]",
                  end=" ", flush=True)
    return sesiones, meses


def _dore_mes_del_programa(archivo: str, texto: str, hoy: date) -> Optional[tuple[int, int]]:
    """De qué mes es un programa en PDF.

    Hasta octubre de 2026 el archivo lo decía con números ("fe202609-programa.pdf");
    desde noviembre se llama "programa-noviembre.pdf", sin año, y el scraper
    lo salteaba: el Doré quedó publicando sólo lo que ya estaba a la venta.
    Primero los números del archivo; después "NOVIEMBRE 2026" en el texto; por
    último el nombre del mes en el archivo, con el año que lo deja más cerca de
    hoy (el programa de enero se publica en diciembre)."""
    m = re.search(r"(20\d{2})(0[1-9]|1[0-2])", archivo)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = _DORE_MES_ANIO_RE.search(texto[:3000])
    if m:
        return int(m.group(2)), _DORE_MESES[m.group(1).lower()]
    nombre = unicodedata.normalize("NFD", archivo).encode("ascii", "ignore").decode().lower()
    for palabra, mes in _DORE_MESES.items():
        if re.search(rf"(?<![a-z]){palabra}(?![a-z])", nombre):
            anio = hoy.year
            if mes - hoy.month > 6:
                anio -= 1
            elif hoy.month - mes > 6:
                anio += 1
            return anio, mes
    return None


def scrape_dore(semanas: int = 9) -> list[Screening]:
    hoy = hoy_madrid()
    cutoff = hoy + timedelta(weeks=semanas)
    tarjetas: list[dict] = []
    for n in range(1, 16):
        try:
            html = fetch_bytes(DORE_BOLETERIA.format(n=n)).decode("utf-8", errors="replace")
        except Exception as e:
            print(f"[doré: la boletería no carga (página {n}) — {e}]", end=" ", flush=True)
            break
        pagina = _dore_tarjetas(html)
        if not pagina:
            break
        tarjetas.extend(pagina)
    programa, meses = _dore_programas()
    if not tarjetas and not programa:
        marcar_fuente_caida(DORE_CINE, "no cargan ni la boletería ni el programa")
        return []
    funciones = _dore_combinar(tarjetas, programa, meses)
    vistas: set[tuple] = set()
    result = []
    for s in funciones:
        k = (s.title, s.fecha, s.hora)
        if k in vistas or not (hoy <= date.fromisoformat(s.fecha) <= cutoff):
            continue
        vistas.add(k)
        result.append(s)
    return result


# ---------------------------------------------------------------------------
# Cines Ideal — Yelmo (Madrid)
# ---------------------------------------------------------------------------
# yelmocines.es está detrás de Cloudflare y bloquea todo lo que no sea un
# navegador: curl y urllib reciben el "Sorry, you have been blocked" hasta
# desde una IP española. Con Playwright la página carga y ella misma pide la
# cartelera de TODOS los Yelmo de la ciudad a now-playing.aspx/GetNowPlaying,
# un JSON con cine → días → películas → formatos → sesiones. Se lee esa
# respuesta: pedirla aparte con las cookies del contexto también da 403.
#
# Trae director, duración y el id de cada sesión, que es lo que arma el link
# directo a la compra. Las óperas, el teatro y los conciertos que el cine
# proyecta (MET, Teatro Real, BTS) quedan afuera: la cartelera es de cine.

IDEAL_CINE = "Cines Ideal"
IDEAL_URL = "https://www.yelmocines.es/cartelera/madrid/ideal"
IDEAL_COMPRA = "https://compra.yelmocines.es/?cinemaVistaId={cine}&showtimeVistaId={sesion}"
_IDEAL_TIPOS = {"Movie", "Eventos Especiales"}
_IDEAL_DIA_RE = re.compile(r"(\d{1,2})\s+([a-záéíóú]+)", re.I)


def _ideal_funciones(data: dict, hoy: date, cutoff: date) -> list[Screening]:
    d = data.get("d", data) if isinstance(data, dict) else {}
    result: list[Screening] = []
    vistas: set[tuple] = set()
    for cine in d.get("Cinemas") or []:
        if cine.get("Key") != "ideal":
            continue
        vista = cine.get("VistaId") or ""
        for dia in cine.get("Dates") or []:
            m = _IDEAL_DIA_RE.search(dia.get("ShowtimeDate") or "")
            mes = MESES_ES.get((m.group(2) if m else "").lower())
            if not mes:
                continue
            # "22 septiembre", sin año: los días publicados llegan hasta junio
            # del año siguiente.
            anio = hoy.year + (1 if mes < hoy.month - 1 else 0)
            try:
                fecha = date(anio, mes, int(m.group(1)))
            except ValueError:
                continue
            if not (hoy <= fecha <= cutoff):
                continue
            for peli in dia.get("Movies") or []:
                if peli.get("ProjectionType") not in _IDEAL_TIPOS:
                    continue
                titulo = re.sub(r"\s+", " ", peli.get("Title") or "").strip()
                if not titulo:
                    continue
                dur = str(peli.get("RunTime") or "")
                for formato in peli.get("Formats") or []:
                    for ses in formato.get("Showtimes") or []:
                        hora = ses.get("Time") or ""
                        if not re.fullmatch(r"\d{2}:\d{2}", hora):
                            continue
                        k = (titulo, fecha, hora)
                        if k in vistas:
                            continue
                        vistas.add(k)
                        result.append(Screening(
                            cine=IDEAL_CINE, title=titulo, fecha=fecha.isoformat(),
                            hora=hora,
                            ticket_url=IDEAL_COMPRA.format(
                                cine=ses.get("VistaCinemaId") or vista,
                                sesion=ses.get("ShowtimeId") or ""),
                            director=re.sub(r"\s+", " ", peli.get("Director") or "").strip(),
                            duration=int(dur) if dur.isdigit() else None,
                        ))
    return result


async def scrape_ideal(page: Page, semanas: int = 9) -> list[Screening]:
    hoy = hoy_madrid()
    try:
        async with page.expect_response(
                lambda r: "GetNowPlaying" in r.url, timeout=45000) as info:
            await page.goto(IDEAL_URL, wait_until="domcontentloaded", timeout=45000)
        resp = await info.value
        data = await resp.json()
    except Exception as e:
        print(f"[ideal: la cartelera de Yelmo no cargó — {e}]", end=" ", flush=True)
        marcar_fuente_caida(IDEAL_CINE, "yelmocines.es no devolvió la cartelera "
                                        "(¿Cloudflare?)")
        return []
    return _ideal_funciones(data, hoy, hoy + timedelta(weeks=semanas))


# ---------------------------------------------------------------------------
# Cineteca Madrid (Matadero)
# ---------------------------------------------------------------------------
# El Drupal del cine publica la programación en /programacion, con dos filtros
# de fecha cuyos nombres están al revés de lo que parece: `to` es el DESDE y
# `since` el HASTA. Sin filtros la lista arranca por lo que ya pasó.
#
# El listado alcanza para enumerar las actividades y poco más —el alt de la
# foto es casi siempre el título pelado—, así que la ficha sale de la página de
# cada actividad, que trae título original, director, países, año, duración y
# los pases con su sala. Son ~70 páginas por corrida: es la única forma de
# tener director y año, que es lo que evita que el enrichment le encaje la
# ficha de otra película (letterboxd._decidir_sin_hints).

CINETECA_CINE = "Cineteca Madrid"
CINETECA_BASE = "https://www.cinetecamadrid.com"
CINETECA_LISTADO = CINETECA_BASE + "/programacion?to={desde}&since={hasta}&page={page}"

_CINETECA_DIA_RE = re.compile(r"(\d{1,2})\s*$")
_CINETECA_HORA_RE = re.compile(r"(\d{1,2})[:.](\d{2})")
_CINETECA_DUR_RE = re.compile(r"(\d{1,4})\s*['’]")


def _cineteca_texto(soup, selector: str) -> str:
    el = soup.select_one(selector)
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def _cineteca_ficha(html: str, url: str, hoy: date, cutoff: date) -> list[Screening]:
    """Las funciones de una página de actividad de la Cineteca."""
    soup = BeautifulSoup(html, "html.parser")
    titulo = _cineteca_texto(soup, ".field-name-node-title h2.title") or \
        _cineteca_texto(soup, "h2.title")
    if not titulo:
        return []
    original = _cineteca_texto(soup, ".field--name-field-original-title").strip("() ")
    director = _cineteca_texto(soup, ".field--name-field-director")
    pais = _cineteca_texto(soup, ".field--name-field-pais")
    anio = _cineteca_texto(soup, ".field--name-field-ano-filmacion")
    dur = _CINETECA_DUR_RE.search(_cineteca_texto(soup, ".field-name-field-duration"))
    ciclo = _cineteca_texto(soup, ".field-name-dynamic-token-fieldnode-ciclo-copia a") or \
        _cineteca_texto(soup, ".field-name-field-program a")

    result: list[Screening] = []
    mes = None
    dia = None
    for el in soup.select(".sb-sessions__items h2, .sb-sessions__items h4, "
                          ".sb-sessions__items ul"):
        clases = el.get("class") or []
        texto = el.get_text(" ", strip=True)
        if "sb-sessions__date-month" in clases:
            mes = MESES_ES.get(_sin_acentos(texto).lower())
            dia = None
        elif "sb-sessions__date-day" in clases:
            m = _CINETECA_DIA_RE.search(texto)
            dia = int(m.group(1)) if m else None
        elif "sb-sessions__date-hours" in clases and mes and dia:
            # Un mismo día puede tener varios pases: cada <li> de hora es uno.
            for li in el.select("li.sb-sessions__date-hours-hour"):
                h = _CINETECA_HORA_RE.search(li.get_text(" ", strip=True))
                if not h:
                    continue
                # Los pases no dicen el año: el de diciembre visto en enero es
                # del año pasado, no del que viene.
                anio_pase = hoy.year + (1 if mes < hoy.month - 1 else 0)
                try:
                    fecha = date(anio_pase, mes, dia)
                except ValueError:
                    continue
                if not (hoy <= fecha <= cutoff):
                    continue
                result.append(Screening(
                    cine=CINETECA_CINE, title=titulo, fecha=fecha.isoformat(),
                    hora=f"{int(h.group(1)):02d}:{h.group(2)}",
                    ticket_url=url, ciclo=ciclo, director=director, country=pais,
                    year=int(anio) if anio.isdigit() else None,
                    duration=int(dur.group(1)) if dur else None,
                    original_title=original,
                ))
    return result


def _cineteca_actividades(desde: date, hasta: date, paginas: int = 12) -> list[str]:
    """Las URLs de las actividades programadas entre las dos fechas."""
    urls: list[str] = []
    for page in range(paginas):
        try:
            html = fetch_bytes(CINETECA_LISTADO.format(
                desde=desde.isoformat(), hasta=hasta.isoformat(), page=page)
            ).decode("utf-8", errors="replace")
        except Exception as e:
            print(f"[cineteca: el listado no carga (página {page}) — {e}]",
                  end=" ", flush=True)
            break
        soup = BeautifulSoup(html, "html.parser")
        filas = soup.select(".views-row")
        if not filas:
            break
        for f in filas:
            a = f.select_one("h2.title a[href]")
            if a and a["href"] not in urls:
                urls.append(a["href"])
    return urls


def scrape_cineteca(semanas: int = 9) -> list[Screening]:
    hoy = hoy_madrid()
    cutoff = hoy + timedelta(weeks=semanas)
    urls = _cineteca_actividades(hoy, cutoff)
    if not urls:
        marcar_fuente_caida(CINETECA_CINE, "el listado de programación no contesta")
        return []
    result: list[Screening] = []
    caidas = 0
    for ruta in urls:
        url = ruta if ruta.startswith("http") else CINETECA_BASE + ruta
        try:
            html = fetch_bytes(url).decode("utf-8", errors="replace")
        except Exception:
            caidas += 1
            continue
        result.extend(_cineteca_ficha(html, url, hoy, cutoff))
    if caidas:
        print(f"[cineteca: {caidas} de {len(urls)} actividades no cargaron]",
              end=" ", flush=True)
    return result


# ---------------------------------------------------------------------------
# Renoir — Princesa, Plaza de España y Retiro (Madrid)
# ---------------------------------------------------------------------------
# Las tres salas de versión original del grupo. La web las publica en HTML
# hecho en el server, una página por cine y día (?fecha=YYYY-MM-DD), con el
# director, la duración y la sala de cada pase, y el link directo a la butaca
# en pillalas.com. Sólo publican cuatro días: es la ventana del cine, no un
# scrape a medias.
#
# Cada pase aparece dos veces en el HTML (el bloque de escritorio y el de
# móvil). Se deduplica por el id del pase, que es único y además es el link de
# la entrada; agrupar por hora y sala tropezaría con las funciones repetidas.

RENOIR_BASE = "https://www.cinesrenoir.com"
RENOIR_CARTELERA = RENOIR_BASE + "/cine/{slug}/cartelera/"
RENOIR_CINES = {
    "cines-princesa": "Cines Princesa",
    "renoir-plaza-de-espana": "Renoir Plaza de España",
    "renoir-retiro": "Renoir Retiro",
}

# El id del pase es el último tramo numérico del link a la butaca. Hasta
# mediados de noviembre de 2026 venía pegado ("/pase/1089142/"); desde entonces
# pillalas.com mete en el medio la ciudad, el cine y la película
# ("/pase/madrid/cines-princesa/wildwood/1096523/"), y con el patrón viejo las
# tres salas de Renoir estuvieron cuatro días en cero.
_RENOIR_PASE_RE = re.compile(r"/pase/(?:[^?#]*/)?(\d+)/?(?:[?#]|$)")
_RENOIR_DUR_RE = re.compile(r"Duraci[óo]n\s+(\d{1,3})\s*minutos", re.I)
_RENOIR_DIR_RE = re.compile(r"^de\s+(.+)$", re.I)


def _renoir_funciones(html: str, cine: str, fecha: str) -> list[Screening]:
    soup = BeautifulSoup(html, "html.parser")
    result: list[Screening] = []
    vistos: set[str] = set()
    for pase in soup.select(".pase-cartelera"):
        a = pase.select_one('a[href*="/pase/"]')
        if not a:
            continue
        m = _RENOIR_PASE_RE.search(a["href"])
        hora = parse_time_str(a.get_text(" ", strip=True))
        if not m or not hora or m.group(1) in vistos:
            continue
        vistos.add(m.group(1))
        # La ficha de la película es el ancestro más cercano que la linkea.
        fila = pase
        while fila is not None and not fila.select_one('a[href^="/pelicula/"]'):
            fila = fila.parent
        peli = fila.select_one('a[href^="/pelicula/"]') if fila else None
        if not peli:
            continue
        director = ""
        duracion = None
        for small in (fila.select("small") if fila else []):
            texto = small.get_text(" ", strip=True)
            d = _RENOIR_DIR_RE.match(texto)
            if d and not director:
                director = d.group(1).strip()
            dur = _RENOIR_DUR_RE.search(texto)
            if dur and not duracion:
                duracion = int(dur.group(1))
        titulo, ciclo = _madrid_titulo_y_ciclo(peli.get_text(" ", strip=True))
        if not _madrid_es_cine(titulo):
            continue
        result.append(Screening(
            cine=cine, title=titulo, fecha=fecha, hora=hora, ciclo=ciclo,
            ticket_url=a["href"], director=director, duration=duracion,
        ))
    return result


def scrape_renoir(semanas: int = 9) -> list[Screening]:
    hoy = hoy_madrid()
    cutoff = hoy + timedelta(weeks=semanas)
    result: list[Screening] = []
    for slug, cine in RENOIR_CINES.items():
        base = RENOIR_CARTELERA.format(slug=slug)
        try:
            html = fetch_bytes(base).decode("utf-8", errors="replace")
        except Exception as e:
            print(f"[renoir: {slug} no carga — {e}]", end=" ", flush=True)
            marcar_fuente_caida(cine, "la cartelera no contesta")
            continue
        soup = BeautifulSoup(html, "html.parser")
        dias: dict[str, str] = {}
        for op in soup.select('option[value*="fecha="]'):
            f = op["value"].rsplit("fecha=", 1)[-1]
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", f):
                dias[f] = RENOIR_BASE + op["value"] if op["value"].startswith("/") else op["value"]
        for fecha, url in sorted(dias.items()):
            if not (hoy.isoformat() <= fecha <= cutoff.isoformat()):
                continue
            try:
                # El primer día ya lo bajamos: la página sin ?fecha es la de hoy.
                pagina = html if fecha == min(dias) else fetch_bytes(url).decode("utf-8", errors="replace")
            except Exception:
                continue
            result.extend(_renoir_funciones(pagina, cine, fecha))
    return result


# ---------------------------------------------------------------------------
# Cines Embajadores — Glorieta y Ercilla (Madrid)
# ---------------------------------------------------------------------------
# Una sola página (/madrid/) con las dos salas de la ciudad. Cada pase es un
# <p> con todo en atributos —data-dia, data-hora y data-direccion, que es lo
# que dice a qué sala va— y adentro el link a la butaca en reservaentradas.com.
# La ficha de la película (duración y dirección) está en el <li class="movie">
# que los contiene.

EMBAJADORES_URL = "https://cinesembajadores.es/madrid/"
EMBAJADORES_CINES = {
    "ercilla": "Embajadores Ercilla",
    "cabeza": "Embajadores Glorieta",
}
_EMB_DIR_RE = re.compile(r"Direcci[óo]n\s*:?\s*(.+)$", re.I)
_EMB_DUR_RE = re.compile(r"(\d{1,3})\s*min", re.I)


def _embajadores_cine(direccion: str) -> str:
    d = _sin_acentos(direccion or "").lower()
    for clave, cine in EMBAJADORES_CINES.items():
        if clave in d:
            return cine
    return ""


def _embajadores_funciones(html: str, hoy: date, cutoff: date) -> list[Screening]:
    soup = BeautifulSoup(html, "html.parser")
    result: list[Screening] = []
    vistos: set[tuple] = set()
    for peli in soup.select("li.movie"):
        a = peli.select_one(".info h2 a")
        if not a:
            continue
        titulo, ciclo = _madrid_titulo_y_ciclo(a.get_text(" ", strip=True))
        if not _madrid_es_cine(titulo):
            continue
        director = ""
        for h5 in peli.select(".more h5"):
            m = _EMB_DIR_RE.search(h5.get_text(" ", strip=True))
            if m:
                director = m.group(1).strip()
                break
        dur = _EMB_DUR_RE.search(
            peli.select_one("li.minutos").get_text(" ", strip=True)
            if peli.select_one("li.minutos") else "")
        for pase in peli.select("p[data-hora]"):
            hora = parse_time_str(pase.get("data-hora") or "")
            dia = (pase.get("data-dia") or "").split("/")
            cine = _embajadores_cine(pase.get("data-direccion") or "")
            if not hora or len(dia) != 2 or not cine:
                continue
            try:
                d, mes = int(dia[0]), int(dia[1])
                # El día viene sin año: diciembre visto en enero es del año
                # pasado, no del que viene.
                fecha = date(hoy.year + (1 if mes < hoy.month - 1 else 0), mes, d)
            except ValueError:
                continue
            if not (hoy <= fecha <= cutoff):
                continue
            k = (cine, titulo, fecha, hora)
            if k in vistos:
                continue
            vistos.add(k)
            compra = pase.select_one("a.compraTicket[href]")
            result.append(Screening(
                cine=cine, title=titulo, fecha=fecha.isoformat(), hora=hora,
                ciclo=ciclo, ticket_url=compra["href"] if compra else EMBAJADORES_URL,
                director=director,
                duration=int(dur.group(1)) if dur else None,
            ))
    return result


def scrape_embajadores(semanas: int = 9) -> list[Screening]:
    hoy = hoy_madrid()
    try:
        html = fetch_bytes(EMBAJADORES_URL).decode("utf-8", errors="replace")
    except Exception as e:
        print(f"[embajadores: la cartelera no carga — {e}]", end=" ", flush=True)
        for cine in EMBAJADORES_CINES.values():
            marcar_fuente_caida(cine, "la cartelera no contesta")
        return []
    return _embajadores_funciones(html, hoy, hoy + timedelta(weeks=semanas))


# ---------------------------------------------------------------------------
# Golem Madrid
# ---------------------------------------------------------------------------
# HTML de tablas anidadas, sin una clase por función: lo que sí es estable son
# las clases del enlace del título (txtNegXXL) y las de cada hora (horaXXXL,
# que además es el link de compra). Se recorre el documento en orden y cada
# hora se le cuelga al último título que apareció.
#
# La ficha —título original, dirección, duración, nacionalidad— está en la
# página de cada película, que se baja una sola vez por corrida aunque la peli
# se dé los cinco días.

GOLEM_BASE = "https://www.golem.es"
GOLEM_CINE = "Golem Madrid"
GOLEM_CARTELERA = GOLEM_BASE + "/golem/golem-madrid"

_GOLEM_DIA_RE = re.compile(r"/golem/golem-madrid/(\d{8})$")
_GOLEM_FICHA_RE = {
    "original_title": re.compile(r"T[ií]tulo original:\s*(.+)"),
    "director": re.compile(r"Dirigida por:\s*(.+)"),
    "duration": re.compile(r"Duraci[óo]n:\s*(\d{1,3})\s*min"),
    "country": re.compile(r"Nacionalidad:\s*(.+)"),
}


def _golem_ficha(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    for sc in soup(["script", "style"]):
        sc.decompose()
    texto = soup.get_text("\n", strip=True)
    out: dict = {}
    for campo, rx in _GOLEM_FICHA_RE.items():
        m = rx.search(texto)
        if not m:
            continue
        valor = m.group(1).strip()
        out[campo] = int(valor) if campo == "duration" else valor
    if out.get("country"):
        out["country"] = out["country"].title()
    return out


def _golem_funciones(html: str, fecha: str) -> list[tuple[str, Screening]]:
    """(slug de la película, función) de una página de día."""
    soup = BeautifulSoup(html, "html.parser")
    result: list[tuple[str, Screening]] = []
    titulo = slug = ciclo = ""
    for a in soup.select("a.txtNegXXL, a.horaXXXL"):
        clases = a.get("class") or []
        href = a.get("href") or ""
        if "txtNegXXL" in clases:
            titulo, ciclo = _madrid_titulo_y_ciclo(a.get_text(" ", strip=True))
            slug = href
            if not _madrid_es_cine(titulo):
                titulo = ""
        elif titulo:
            hora = parse_time_str(a.get_text(" ", strip=True))
            if not hora:
                continue
            result.append((slug, Screening(
                cine=GOLEM_CINE, title=titulo, fecha=fecha, hora=hora, ciclo=ciclo,
                ticket_url=GOLEM_BASE + href if href.startswith("/") else href,
            )))
    return result


def scrape_golem(semanas: int = 9) -> list[Screening]:
    hoy = hoy_madrid()
    cutoff = hoy + timedelta(weeks=semanas)
    try:
        primera = fetch_bytes(GOLEM_CARTELERA).decode("utf-8", errors="replace")
    except Exception as e:
        print(f"[golem: la cartelera no carga — {e}]", end=" ", flush=True)
        marcar_fuente_caida(GOLEM_CINE, "la cartelera no contesta")
        return []
    dias: dict[str, str] = {}
    for a in BeautifulSoup(primera, "html.parser").select('a[href*="/golem/golem-madrid/"]'):
        m = _GOLEM_DIA_RE.search(a["href"])
        if not m:
            continue
        try:
            f = datetime.strptime(m.group(1), "%Y%m%d").date()
        except ValueError:
            continue
        if hoy <= f <= cutoff:
            dias[f.isoformat()] = GOLEM_BASE + a["href"]

    # La tira de días linkea a los que vienen: el de hoy es la página que ya
    # bajamos (el día en curso no es un enlace).
    funciones = _golem_funciones(primera, hoy.isoformat())
    for fecha, url in sorted(dias.items()):
        if fecha == hoy.isoformat():
            continue
        try:
            html = fetch_bytes(url).decode("utf-8", errors="replace")
        except Exception:
            continue
        funciones.extend(_golem_funciones(html, fecha))

    fichas: dict[str, dict] = {}
    for slug, _ in funciones:
        if slug and slug not in fichas:
            # Los títulos van en la URL tal cual, con acentos y paréntesis:
            # sin escapar, el server contesta una página sin ficha.
            url = GOLEM_BASE + slug if slug.startswith("/") else slug
            url = urllib.parse.quote(url, safe=":/?&=%")
            try:
                fichas[slug] = _golem_ficha(fetch_bytes(url).decode("utf-8", errors="replace"))
            except Exception:
                fichas[slug] = {}
    result = []
    for slug, s in funciones:
        for campo, valor in (fichas.get(slug) or {}).items():
            setattr(s, campo, valor)
        result.append(s)
    return result


# ---------------------------------------------------------------------------
# Artistic Metropol (Madrid)
# ---------------------------------------------------------------------------
# WordPress con The Events Calendar, que trae su API pública: una sesión por
# evento, con la fecha y hora ya resueltas. El título dice sala, película, año
# y versión ("SALA 1: PALESTINA 36 (2025) Doblada al español"). Los pases
# privados (la sala alquilada) no son cartelera.

METROPOL_CINE = "Artistic Metropol"
METROPOL_API = ("https://artisticmetropol.es/wp-json/tribe/events/v1/events"
                "?per_page=50&start_date={desde}&end_date={hasta}&page={page}")
_METROPOL_SALA_RE = re.compile(r"^\s*SALA\s*\d+\s*:\s*", re.I)
_METROPOL_ANIO_RE = re.compile(r"\s*\((\d{4})\)\s*")
_METROPOL_PRIVADO_RE = re.compile(r"pase\s+privado|alquiler", re.I)


def _metropol_funciones(eventos: list, hoy: date, cutoff: date) -> list[Screening]:
    result: list[Screening] = []
    for ev in eventos:
        if not isinstance(ev, dict):
            continue
        titulo = _METROPOL_SALA_RE.sub("", (ev.get("title") or "").strip())
        if not titulo or _METROPOL_PRIVADO_RE.search(titulo):
            continue
        anio = None
        m = _METROPOL_ANIO_RE.search(titulo)
        if m:
            anio = int(m.group(1))
            titulo = (titulo[:m.start()] + " " + titulo[m.end():]).strip()
        titulo, ciclo = _madrid_titulo_y_ciclo(titulo)
        if not titulo or not _madrid_es_cine(titulo):
            continue
        inicio = (ev.get("start_date") or "").split(" ")
        if len(inicio) != 2:
            continue
        try:
            fecha = date.fromisoformat(inicio[0])
        except ValueError:
            continue
        hora = parse_time_str(inicio[1][:5])
        if not hora or not (hoy <= fecha <= cutoff):
            continue
        result.append(Screening(
            cine=METROPOL_CINE, title=titulo, fecha=fecha.isoformat(), hora=hora,
            ticket_url=ev.get("url") or "", ciclo=ciclo, year=anio,
        ))
    return result


def scrape_metropol(semanas: int = 9) -> list[Screening]:
    hoy = hoy_madrid()
    cutoff = hoy + timedelta(weeks=semanas)
    eventos: list = []
    for page in range(1, 8):
        url = METROPOL_API.format(desde=hoy.isoformat(), hasta=cutoff.isoformat(), page=page)
        try:
            data = json.loads(fetch_bytes(url).decode("utf-8", errors="replace"))
        except Exception as e:
            if page == 1:
                print(f"[metropol: la API no contesta — {e}]", end=" ", flush=True)
                marcar_fuente_caida(METROPOL_CINE, "la API de eventos no contesta")
            break
        pagina = data.get("events") or []
        eventos.extend(pagina)
        if len(pagina) < 50 or page >= (data.get("total_pages") or 1):
            break
    return _metropol_funciones(eventos, hoy, cutoff)


# ---------------------------------------------------------------------------
# Cine Estudio — Círculo de Bellas Artes (Madrid)
# ---------------------------------------------------------------------------
# El índice lista las películas en cartel y cada ficha trae el director, el
# ciclo al que pertenece y una tabla de sesiones ("Mié 23/09, 17:00"), que es
# de donde salen las funciones. Son ~30 fichas por corrida.

CBA_CINE = "Cine Estudio"
CBA_BASE = "https://www.circulobellasartes.com"
CBA_INDICE = CBA_BASE + "/ciclos-cine/peliculas/"
_CBA_SESION_RE = re.compile(r"(\d{1,2})/(\d{1,2}).{0,4}?(\d{1,2})[:.](\d{2})")


def _cba_funciones(html: str, url: str, hoy: date, cutoff: date) -> list[Screening]:
    soup = BeautifulSoup(html, "html.parser")
    # El h1 de la película es el último: los primeros son los del encabezado
    # del Círculo ("Círculo de Bellas Artes de Madrid", "Casa Europa").
    titulos = soup.select("h1.fl-heading .fl-heading-text") or soup.select("h1")
    if not titulos:
        return []
    h1 = titulos[-1]
    titulo = h1.get_text(" ", strip=True)
    # El director es el subtítulo que va pegado abajo del título.
    director = ""
    cabecera = h1.find_parent("div", class_="fl-col-content")
    if cabecera:
        h3 = cabecera.select_one("h3.fl-heading .fl-heading-text")
        if h3:
            director = h3.get_text(" ", strip=True)
    ciclo_link = soup.select_one('a[href*="/ciclos-de-cine/"]')
    ciclo = ciclo_link.get_text(" ", strip=True) if ciclo_link else ""
    result: list[Screening] = []
    for td in soup.select("table.cba_tabla_sesiones td"):
        m = _CBA_SESION_RE.search(td.get_text(" ", strip=True))
        if not m:
            continue
        mes = int(m.group(2))
        try:
            fecha = date(hoy.year + (1 if mes < hoy.month - 1 else 0), mes, int(m.group(1)))
        except ValueError:
            continue
        if not (hoy <= fecha <= cutoff):
            continue
        result.append(Screening(
            cine=CBA_CINE, title=titulo, fecha=fecha.isoformat(),
            hora=f"{int(m.group(3)):02d}:{m.group(4)}",
            ticket_url=url, ciclo=ciclo, director=director,
        ))
    return result


def scrape_cine_estudio(semanas: int = 9) -> list[Screening]:
    hoy = hoy_madrid()
    cutoff = hoy + timedelta(weeks=semanas)
    try:
        indice = fetch_bytes(CBA_INDICE).decode("utf-8", errors="replace")
    except Exception as e:
        print(f"[cine estudio: el índice no carga — {e}]", end=" ", flush=True)
        marcar_fuente_caida(CBA_CINE, "el índice de películas no contesta")
        return []
    urls: list[str] = []
    for a in BeautifulSoup(indice, "html.parser").select('a[href*="/ciclos-cine/peliculas/"]'):
        url = a["href"]
        if url.rstrip("/").endswith("/peliculas") or url in urls:
            continue
        urls.append(url if url.startswith("http") else CBA_BASE + url)
    result: list[Screening] = []
    for url in urls:
        try:
            result.extend(_cba_funciones(
                fetch_bytes(url).decode("utf-8", errors="replace"), url, hoy, cutoff))
        except Exception:
            continue
    return result


# ---------------------------------------------------------------------------
# Cines Callao (Madrid)
# ---------------------------------------------------------------------------
# La cartelera es una fila de columnas escritas a mano en el maquetador: el
# título en negrita y, debajo, una línea por día ("Lunes 28/09 16:00, 19:00,
# 22:00", o "---" cuando no hay función). Se leen sólo las líneas con forma de
# día y horas: cualquier otra cosa que escriban no entra.

CALLAO_CINE = "Cines Callao"
CALLAO_URL = "https://cinescallao.es/"
_CALLAO_DIA_RE = re.compile(r"(\d{1,2})\s*/\s*(\d{1,2})\s*(.*)$")
_CALLAO_HORA_RE = re.compile(r"\b(\d{1,2})[:.](\d{2})\b")
_CALLAO_NO_TITULO_RE = re.compile(r"\d{1,2}[:.]\d{2}|\d{1,2}/\d{1,2}|^[_\-\s]+$")


def _callao_funciones(html: str, hoy: date, cutoff: date) -> list[Screening]:
    soup = BeautifulSoup(html, "html.parser")
    result: list[Screening] = []
    vistos: set[tuple] = set()
    for col in soup.select(".et_pb_column"):
        titulos = [x.get_text(" ", strip=True) for x in col.select("strong")]
        titulos = [t for t in titulos if t and not _CALLAO_NO_TITULO_RE.search(t)]
        if not titulos:
            continue
        titulo, ciclo = _madrid_titulo_y_ciclo(titulos[0])
        if not _madrid_es_cine(titulo):
            continue
        compra = col.select_one('a[href*="reservaentradas"], a[href*="entradas"]')
        for p in col.select("p"):
            m = _CALLAO_DIA_RE.search(re.sub(r"\s+", " ", p.get_text(" ", strip=True)))
            if not m:
                continue
            try:
                mes = int(m.group(2))
                fecha = date(hoy.year + (1 if mes < hoy.month - 1 else 0), mes, int(m.group(1)))
            except ValueError:
                continue
            if not (hoy <= fecha <= cutoff):
                continue
            for h in _CALLAO_HORA_RE.finditer(m.group(3)):
                hora = f"{int(h.group(1)):02d}:{h.group(2)}"
                k = (titulo, fecha, hora)
                if k in vistos:
                    continue
                vistos.add(k)
                result.append(Screening(
                    cine=CALLAO_CINE, title=titulo, fecha=fecha.isoformat(), hora=hora,
                    ticket_url=compra["href"] if compra else CALLAO_URL, ciclo=ciclo,
                ))
    return result


def scrape_callao(semanas: int = 9) -> list[Screening]:
    hoy = hoy_madrid()
    try:
        html = fetch_bytes(CALLAO_URL).decode("utf-8", errors="replace")
    except Exception as e:
        print(f"[callao: la cartelera no carga — {e}]", end=" ", flush=True)
        marcar_fuente_caida(CALLAO_CINE, "la cartelera no contesta")
        return []
    return _callao_funciones(html, hoy, hoy + timedelta(weeks=semanas))


# ---------------------------------------------------------------------------
# Museo Reina Sofía (Madrid)
# ---------------------------------------------------------------------------
# El museo proyecta en el cine del Edificio Sabatini (y en verano en el jardín)
# por ciclos: "El presente en escena. Cine argentino del siglo XXI", las
# Residencias Joaquim Jordà, Proyector de luna para chicos. Cada sesión es una
# "actividad" de la categoría Cine y vídeo, y las dos fuentes son JSON:
#
#   - El buscador de la web (buscador.museoreinasofia.es/api/search) filtrado
#     por esa categoría y por año. Es lo que pinta /busqueda/?categories=31 en
#     el navegador; trae la ruta de cada actividad y sus fechas.
#   - La ficha de cada actividad, que la web arma con Gatsby y sirve también
#     como page-data.json. Ahí está la agenda: las fechas exactas (events) y el
#     programa (schedule), una película por párrafo:
#
#         <p><strong>Pere Portabella.</strong> <em>Die Stille vor Bach</em>
#            <strong>[El silencio antes de Bach]</strong><br>
#            España, 2007, DCP, color, sonido, versión original..., 102’</p>
#
#     A veces el renglón técnico va en el párrafo siguiente, y en las sesiones
#     de una sola película el director y el título van en el título del ítem.
#
# Un programa de varias películas sale como una fila por película, como en el
# CCK o en los cortos de Lumiton. Lo que no tiene programa no se publica y
# queda en el log: las presentaciones de proyectos de las residencias, o
# sesiones como las de Eli Cortiñas, cuyo ítem decía sólo "Primer pase".
#
# El link de la entrada arranca siendo la ficha del museo, y después
# links_reina_sofia lo cambia por el de compra de esa función en la boletería
# (Clorian, entradas.museoreinasofia.es). No se usa el botón ENTRADAS de la
# ficha: casi siempre lleva a la lista del ciclo y no a la función, y a veces
# a otra sesión (el 25/10/2026 el de la sesión 12 de El presente en escena
# abría la de Clarisa Navas). La boletería arma la lista de funciones en el
# navegador, así que se abre con Playwright, como el Ideal, y se lee la
# respuesta de events/views/available, que trae el id, la fecha y el nombre de
# cada función. Una función se linkea sólo si hay una sola a esa hora en el
# ciclo y su nombre coincide con la película o la actividad; si no, o si la
# boletería no carga, queda la ficha.

REINA_CINE = "Museo Reina Sofía"
REINA_BASE = "https://www.museoreinasofia.es"
REINA_BUSCADOR = ("https://buscador.museoreinasofia.es/api/search?q=&bundle=activity"
                  "&categories=31&langcode=es&year={anio}&pageSize=50&page={page}")
REINA_FICHA = REINA_BASE + "/page-data{ruta}/page-data.json"
_REINA_ANIO_RE = re.compile(r"\b(1[89]\d{2}|20\d{2})\b")
_REINA_DUR_RE = re.compile(r"(\d{1,3})\s*['’′´]")
_REINA_TRADUCCION_RE = re.compile(r"^\s*\[([^\]]+)\]")
REINA_ENTRADAS = "https://entradas.museoreinasofia.es"
# /es/143-web-individual/14655-el-presente-en-escena.../(info | 18371042-...)
_REINA_PRODUCTO_RE = re.compile(
    r"entradas\.museoreinasofia\.es/(?:[a-z]{2}/)?(\d+-[^/?#]+)/(\d+)-([^/?#]+)")
# Ficha del museo → su ciclo en la boletería y el nombre de la actividad. Lo
# llena scrape_reina_sofia y lo usa links_reina_sofia.
REINA_BOLETERIA: dict[str, dict] = {}


def _reina_texto(nodo) -> str:
    """El texto de un pedazo de HTML del CMS, con los &nbsp; como espacios.
    Sin separador entre etiquetas: el museo corta los nombres en varios
    <strong> y <em> y el espacio, si va, ya está escrito."""
    texto = nodo.get_text("") if hasattr(nodo, "get_text") else str(nodo or "")
    return re.sub(r"\s+", " ", texto.replace("\xa0", " ")).strip()


def _reina_ficha_tecnica(texto: str) -> Optional[dict]:
    """'Argentina y Alemania, 2020, DCP, color, ..., 120’' → país, año y
    duración. Tiene que arrancar por el país y traer año y duración: así no
    se confunde con la sinopsis que a veces va abajo."""
    m = _REINA_ANIO_RE.search(texto)
    dur = _REINA_DUR_RE.search(texto[m.end():]) if m else None
    if not m or not dur or m.start() > 80:
        return None
    pais = texto[:m.start()].strip(" ,.;")
    if not pais or re.search(r"\d", pais):
        return None
    return {"country": pais, "year": int(m.group(1)), "duration": int(dur.group(1))}


def _reina_cabecera(renglon) -> Optional[dict]:
    """'Clarisa Navas. <em>Las mil y una</em>' → director y título. El título
    es lo que va en <em> (la traducción, si hay, viene después entre
    corchetes)."""
    texto = _reina_texto(renglon)
    ems = [re.sub(r"^[\s.:,]+|[\s.:,]+$", "", _reina_texto(em))
           for em in renglon.find_all("em")]
    ems = [e for e in ems if re.search(r"\w", e)]
    if not ems:
        return None
    inicio = texto.find(ems[0])
    fin = texto.rfind(ems[-1])
    if inicio < 0 or fin < inicio:
        return None
    fin += len(ems[-1])
    titulo = texto[inicio:fin].strip(" .")
    resto = texto[fin:].strip(" .")
    traduccion = ""
    t = _REINA_TRADUCCION_RE.match(resto)
    if t and not re.search(r"\d|versi[óo]n|restaurad|fragmento", t.group(1), re.I):
        traduccion = t.group(1).strip()
    if t:
        resto = resto[t.end():].strip(" .,")
    return {"director": texto[:inicio].strip(" .:,"), "titulo": titulo,
            "traduccion": traduccion, "resto": resto}


def _reina_programa(html: str) -> list[dict]:
    """Las películas de un ítem de la agenda, en orden. Cada una es una
    cabecera (director y título) seguida de su ficha técnica, en el mismo
    renglón, en el de abajo (después de un <br>) o en el párrafo siguiente."""
    soup = BeautifulSoup(html or "", "html.parser")
    renglones = []
    for p in soup.find_all("p") or [soup]:
        for pedazo in re.split(r"<br\s*/?>", p.decode_contents()):
            renglon = BeautifulSoup(pedazo, "html.parser")
            if _reina_texto(renglon):
                renglones.append(renglon)
    pelis: list[dict] = []
    pendiente = None
    for renglon in renglones:
        cabecera = _reina_cabecera(renglon)
        tecnica = None if cabecera else _reina_ficha_tecnica(_reina_texto(renglon))
        if cabecera:
            pendiente = None
            junta = _reina_ficha_tecnica(cabecera["resto"]) if cabecera["resto"] else None
            if junta:
                pelis.append({**cabecera, **junta})
            else:
                pendiente = cabecera
        elif tecnica and pendiente:
            pelis.append({**pendiente, **tecnica})
            pendiente = None
        else:
            pendiente = None
    return pelis


def _reina_funciones(contenido: dict, url: str, hoy: date, cutoff: date) -> list[Screening]:
    """Las funciones de una actividad, a partir del 'content' de su page-data."""
    padre = ((contenido.get("parent") or {}).get("entity") or {})
    ciclo = _reina_texto(BeautifulSoup((padre.get("title") or {}).get("value") or "",
                                       "html.parser"))
    # Las fechas de la sesión. Si hay varias y el programa no cambia, la misma
    # película va en todas (los ciclos que se repiten una semana después).
    fechas: list[int] = []
    for ev in contenido.get("events") or []:
        for d in ((ev or {}).get("entity") or {}).get("dates") or []:
            ts = ((d or {}).get("entity") or {}).get("date")
            if isinstance(ts, int) and ts not in fechas:
                fechas.append(ts)
    grupos: list[tuple] = []
    for item in contenido.get("schedule") or []:
        item = (item or {}).get("entity") or {}
        html = ((item.get("titleHtml") or {}).get("value") or "") + \
            ((item.get("descriptionHtml") or {}).get("value") or "")
        pelis = _reina_programa(html)
        if pelis:
            grupos.append((item.get("date"), pelis))
    if not grupos:
        return []
    horas_items = {ts for ts, _ in grupos if isinstance(ts, int)}
    if len(grupos) > 1 and len(horas_items) == len(grupos):
        # Cada ítem con su hora: una maratón o pases con películas distintas.
        pases = grupos
    else:
        todas: list[dict] = []
        for _, pelis in grupos:
            todas.extend(p for p in pelis if p["titulo"] not in {t["titulo"] for t in todas})
        pases = [(ts, todas) for ts in (fechas or sorted(horas_items))]
    result: list[Screening] = []
    for ts, pelis in pases:
        if not isinstance(ts, int):
            continue
        cuando = datetime.fromtimestamp(ts, _MADRID)
        if not (hoy <= cuando.date() <= cutoff) or (cuando.hour, cuando.minute) == (0, 0):
            continue
        for p in pelis:
            result.append(Screening(
                cine=REINA_CINE, title=p["traduccion"] or p["titulo"],
                fecha=cuando.date().isoformat(), hora=cuando.strftime("%H:%M"),
                ticket_url=url, ciclo=ciclo, director=p["director"],
                country=p["country"], year=p["year"], duration=p["duration"],
                original_title=p["titulo"] if p["traduccion"] else "",
            ))
    return result


def _reina_actividades(resultados: list, hoy: date, cutoff: date) -> list[str]:
    """Las rutas de las actividades del buscador con alguna fecha en la ventana."""
    rutas: list[str] = []
    for r in resultados:
        if not isinstance(r, dict) or r.get("hidden"):
            continue
        ruta = ((r.get("url") or {}).get("path") or "").rstrip("/")
        dias = []
        for d in r.get("processedDates") or []:
            try:
                dias.append(date.fromisoformat(((d or {}).get("value") or "")[:10]))
            except ValueError:
                continue
        if ruta and ruta not in rutas and any(hoy <= d <= cutoff for d in dias):
            rutas.append(ruta)
    return rutas


def scrape_reina_sofia(semanas: int = 9) -> list[Screening]:
    hoy = hoy_madrid()
    cutoff = hoy + timedelta(weeks=semanas)
    resultados: list = []
    for anio in sorted({hoy.year, cutoff.year}):
        for page in range(1, 10):
            try:
                data = json.loads(fetch_bytes(REINA_BUSCADOR.format(anio=anio, page=page))
                                  .decode("utf-8", errors="replace"))
            except Exception as e:
                print(f"[reina sofía: el buscador no contesta ({anio}, página {page}): {e}]",
                      end=" ", flush=True)
                marcar_fuente_caida(REINA_CINE, "el buscador de actividades no contesta")
                return []
            resultados.extend(data.get("results") or [])
            if page >= ((data.get("metadata") or {}).get("totalPages") or 1):
                break
    result: list[Screening] = []
    caidas, sin_programa = 0, []
    for ruta in _reina_actividades(resultados, hoy, cutoff):
        try:
            contenido = json.loads(fetch_bytes(REINA_FICHA.format(ruta=ruta))
                                   .decode("utf-8", errors="replace"))
            contenido = contenido["result"]["pageContext"]["node"]["data"]["content"]
        except Exception:
            caidas += 1
            continue
        ficha = REINA_BASE + ruta + "/"
        funciones = _reina_funciones(contenido, ficha, hoy, cutoff)
        if not funciones:
            sin_programa.append(ruta.rsplit("/", 1)[-1])
        ciclo = _reina_ciclo_en_boleteria(contenido)
        if ciclo and funciones:
            REINA_BOLETERIA[ficha] = ciclo
        result.extend(funciones)
    if caidas:
        print(f"[reina sofía: {caidas} fichas no cargaron]", end=" ", flush=True)
    if sin_programa:
        # Lo que no trae películas en la agenda: charlas, presentaciones, o un
        # formato nuevo de la ficha. Que se vea en el log.
        print(f"[reina sofía: sin programa: {', '.join(sin_programa)}]", end=" ", flush=True)
    return result


def _reina_ciclo_en_boleteria(contenido: dict) -> Optional[dict]:
    """El ciclo de la boletería al que apunta el botón ENTRADAS de la ficha
    (sólo el ciclo: la función a la que apunta no siempre es la de la ficha)."""
    for t in contenido.get("tickets") or []:
        url = (((((t or {}).get("entity") or {}).get("url") or {}).get("url") or {})
               .get("path") or "")
        m = _REINA_PRODUCTO_RE.search(url)
        if m:
            titulo = BeautifulSoup((contenido.get("title") or {}).get("value") or "",
                                   "html.parser")
            return {"grupo": m.group(1), "producto": m.group(2), "slug": m.group(3),
                    "titulo": _reina_texto(titulo)}
    return None


def _reina_links_de_compra(screenings: list, fichas: dict, eventos: dict) -> int:
    """Cambia la ficha por el link de compra de cada función. `fichas` es
    REINA_BOLETERIA y `eventos`, producto → lo que devolvió la boletería."""
    cambiadas = 0
    for s in screenings:
        f = fichas.get(s.ticket_url) if s.cine == REINA_CINE else None
        if not f:
            continue
        a_esa_hora = [e for e in eventos.get(f["producto"]) or []
                      if isinstance(e, dict)
                      and (e.get("startDatetime") or "")[:16] == f"{s.fecha}T{s.hora}"]
        if len(a_esa_hora) != 1:
            continue
        ev = a_esa_hora[0]
        # La boletería escribe los nombres a su manera ("Benjamin Naishatat",
        # "Roselli"), pero el título de la película o el de la actividad están.
        nombre = _norm_madrid(ev.get("name"))
        claves = [_norm_madrid(x) for x in (s.title, s.original_title, f.get("titulo"))]
        if not nombre or not any(k and (k in nombre or nombre in k) for k in claves):
            continue
        if not ev.get("eventId") or not ev.get("slug"):
            continue
        s.ticket_url = (f"{REINA_ENTRADAS}/es/{f['grupo']}/{f['producto']}-{f['slug']}/"
                        f"{ev['eventId']}-{ev['slug']}")
        cambiadas += 1
    return cambiadas


async def links_reina_sofia(page: Page, screenings: list) -> tuple[int, int]:
    """Abre la boletería de cada ciclo y linkea cada función a su compra.
    Devuelve (linkeadas, total del Reina Sofía)."""
    del_museo = [s for s in screenings if s.cine == REINA_CINE]
    fichas = {s.ticket_url: REINA_BOLETERIA[s.ticket_url]
              for s in del_museo if s.ticket_url in REINA_BOLETERIA}
    eventos: dict[str, list] = {}
    for f in {f["producto"]: f for f in fichas.values()}.values():
        url = f"{REINA_ENTRADAS}/es/{f['grupo']}/{f['producto']}-{f['slug']}/info"
        try:
            async with page.expect_response(
                    lambda r: "events/views/available" in r.url, timeout=45000) as info:
                await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            data = await (await info.value).json()
            eventos[f["producto"]] = data if isinstance(data, list) else []
        except Exception as e:
            print(f"[reina sofía: la boletería del ciclo {f['producto']} no cargó: {e}]",
                  end=" ", flush=True)
    return _reina_links_de_compra(del_museo, fichas, eventos), len(del_museo)


# ---------------------------------------------------------------------------
# Sala Equis (Madrid)
# ---------------------------------------------------------------------------
# La sala publica la programación de cada mes en un PDF que sube a su
# WordPress ("PROGRAMACIÓN-NOV-OK.pdf") y linkea desde la home: el del mes en
# el menú y, a fin de mes, también el que viene en el banner. El nombre del
# archivo cambia todos los meses, así que no se arma: se buscan en la home
# todos los PDF de /wp-content/uploads/ y de cada uno se lee el mes que dice
# adentro ("11/2026"), no el del nombre ni el de la carpeta (el de noviembre
# se subió a 2026/10).
#
# El texto que da pypdf es limpio, un día por bloque:
#
#     05 JUEVES
#     19:30h: CINE POR MUJERES: VIDAS
#     PASADAS
#     Celine Song, 2023 - VOSE- 106’
#     21:45h: LA BOLA NEGRA
#     Javier Calvo y Javier Ambrossi, 2026 - VO-
#     155’
#
# La ficha es la primera línea con minúsculas y un año después de una coma;
# lo de arriba es el título, que puede ocupar dos líneas y cortar palabras con
# guion ("SEGUN-" / "DO G.H.B"). Antes de los dos puntos puede ir un ciclo o
# festival, pero no siempre: "BACKROOMS: LIQUIDACIÓN TOTAL" es la película.
# Para separar se usa la taquilla de la web, que lista cada película con su
# ficha: si lo de después de los dos puntos está ahí, lo de antes es el
# ciclo.
#
# Se chequea que el día de la semana del PDF coincida con la fecha: si el mes
# leído estuviera mal, no coincidiría ninguno y el PDF no se publica.
#
# El link de compra es el de Kinetike que tiene la ficha de cada película (las
# fechas de esa película, con las horas detrás de un postback de ASP.NET, por
# eso las horas salen del PDF). Sin ficha, la taquilla.

EQUIS_CINE = "Sala Equis"
EQUIS_HOME = "https://salaequis.es/"
EQUIS_TAQUILLA = "https://salaequis.es/taquilla/"

_EQUIS_PDF_RE = re.compile(r'href="(https?://salaequis\.es/wp-content/uploads/[^"]+?\.pdf)"', re.I)
_EQUIS_MES_RE = re.compile(r"^(0?[1-9]|1[0-2])/(20\d{2})$")
_EQUIS_SEMANA = ("LUNES", "MARTES", "MIERCOLES", "JUEVES", "VIERNES", "SABADO", "DOMINGO")
_EQUIS_DIA_RE = re.compile(
    r"^(\d{1,2})\s+(LUNES|MARTES|MI[EÉ]RCOLES|JUEVES|VIERNES|S[AÁ]BADO|DOMINGO)\b")
# "19:30h: …", "19.15h: …", "22h: …"
_EQUIS_HORA_RE = re.compile(r"^(\d{1,2})(?:[:.](\d{2}))?\s*h\s*:\s*(.*)$", re.I)
# "Carla Simón, 2017- VOSE- 97´", "Juan Cavestany, 2024 - VO, 93’"
_EQUIS_FICHA_RE = re.compile(
    r"^(?P<dir>.+?)\s*,\s*(?P<anio>(?:18|19|20)\d{2})\b(?P<resto>.*)$")
_EQUIS_DURACION_RE = re.compile(r"(\d{1,3})\s*[´’'`]")
# Lo que, antes de los dos puntos, es un ciclo aunque la película no esté en
# la taquilla ("MUJERES DE CINE: SESIÓN SORPRESA").
_EQUIS_CICLO_RE = re.compile(r"\b(?:FESTIVAL|CICLO|CINE|PASE|PAUSA|PRESENTA|SESI[ÓO]N)\b", re.I)


def _equis_mes(texto: str) -> Optional[tuple[int, int]]:
    """El mes del programa, del "11/2026" que el PDF repite en la portada."""
    vistos: dict[tuple[int, int], int] = {}
    for linea in texto.splitlines():
        m = _EQUIS_MES_RE.match(linea.strip())
        if m:
            k = (int(m.group(2)), int(m.group(1)))
            vistos[k] = vistos.get(k, 0) + 1
    return max(vistos, key=vistos.get) if vistos else None


def _equis_unir(lineas: list[str]) -> str:
    """Junta las líneas de un título o una ficha; "COR-" + "TOS" es "CORTOS"."""
    out = ""
    for linea in lineas:
        linea = re.sub(r"\s+", " ", linea).strip()
        if not linea:
            continue
        if re.search(r"[^\W\d_]-$", out) and linea[:1].isalpha():
            out = out[:-1] + linea
        else:
            out = f"{out} {linea}".strip()
    return out


def _equis_programa(texto: str, anio: int, mes: int) -> list[dict]:
    """Las sesiones del PDF del mes. Un día cuyo día de la semana no coincide
    con la fecha no entra; si no coincide la mayoría, el mes está mal leído y
    no entra ninguno."""
    dias: list[tuple[int, str, list[str]]] = []
    for linea in texto.splitlines():
        s = linea.strip()
        m = _EQUIS_DIA_RE.match(s)
        if m:
            dias.append((int(m.group(1)), m.group(2), []))
        elif re.match(r"^(?:PROGRAMACI|CICLOS)", s):
            dias.append((0, "", []))       # fin de la grilla: lo que sigue no es de ningún día
        elif dias and s:
            dias[-1][2].append(s)

    sesiones: list[dict] = []
    buenos, malos = 0, []
    for dia, nombre, lineas in dias:
        if not nombre:
            continue
        try:
            fecha = date(anio, mes, dia)
        except ValueError:
            malos.append(f"{dia:02d} {nombre}")
            continue
        if _EQUIS_SEMANA[fecha.weekday()] != _norm_madrid(nombre).upper():
            malos.append(f"{dia:02d} {nombre}")
            continue
        buenos += 1
        bloques: list[tuple[str, list[str]]] = []
        for s in lineas:
            m = _EQUIS_HORA_RE.match(s)
            if m:
                bloques.append((f"{int(m.group(1)):02d}:{m.group(2) or '00'}", [m.group(3)]))
            elif bloques:
                bloques[-1][1].append(s)
        for hora, bloque in bloques:
            titulo, ficha = [], []
            for s in bloque:
                if s.startswith("*"):
                    break                  # "*Proyección con presentación y coloquio"
                es_ficha = (re.search(r"[a-zà-ÿ]", s)
                            and re.search(r",\s*(?:18|19|20)\d{2}\b", s))
                (ficha if ficha or es_ficha else titulo).append(s)
            texto_titulo = _equis_unir(titulo)
            if not texto_titulo:
                continue
            f = _EQUIS_FICHA_RE.match(_equis_unir(ficha))
            dur = _EQUIS_DURACION_RE.search(f.group("resto")) if f else None
            sesiones.append({
                "fecha": fecha.isoformat(),
                "hora": hora,
                "titulo": texto_titulo,
                "director": f.group("dir").strip() if f else "",
                "anio": int(f.group("anio")) if f else None,
                "duracion": int(dur.group(1)) if dur else None,
            })
    if len(malos) > buenos:
        print(f"[sala equis: {len(malos)} días del programa {anio}-{mes:02d} no coinciden "
              f"con el calendario, no se publica]", end=" ", flush=True)
        return []
    if malos:
        print(f"[sala equis: en el programa {anio}-{mes:02d} no existen "
              f"{', '.join(malos)}; esos días no entran]", end=" ", flush=True)
    return sesiones


def _equis_taquilla(html: str) -> dict[str, str]:
    """Las películas de la taquilla: título normalizado → su ficha."""
    soup = BeautifulSoup(html, "html.parser")
    out: dict[str, str] = {}
    for a in soup.select(".row .title a[href]"):
        # "AETERNA EQUIS: BLOOD FEAST (1963)": el año no es parte del título.
        t = re.sub(r"\s*\(\s*(?:18|19|20)\d{2}\s*\)\s*$", "", a.get_text(" ", strip=True))
        if _norm_madrid(t):
            out[_norm_madrid(t)] = a["href"].strip()
    return out


def _equis_en_taquilla(titulo: str, taquilla: dict[str, str], exacto: bool = False) -> str:
    """La ficha de la película, si está en la taquilla. Además del título
    exacto vale que uno complete al otro: "BLOOD FEAST" es "AETERNA EQUIS:
    BLOOD FEAST", "MUDRAS" es "MUDRAS, BAILANDO HILOS INVISIBLES" y
    "BACKROOMS: LIQUIDACIÓN TOTAL" es "BACKROOMS". Un título corto ("EVA")
    sólo vale exacto."""
    t = _norm_madrid(titulo)
    if not t:
        return ""
    if t in taquilla:
        return taquilla[t]
    if exacto:
        return ""
    for k, url in taquilla.items():
        if (len(t) >= 5 and (k.endswith(t) or k.startswith(t))) or (len(k) >= 5 and t.startswith(k)):
            return url
    return ""


def _equis_ciclo(texto: str) -> str:
    """"CINE POR MUJERES" → "Cine Por Mujeres"; lo que lleva paréntesis
    ("LGBTIQ(X)") es una sigla y queda como está."""
    if not texto.isupper():
        return texto
    lindo = _title_case_ciclo(texto).split()
    return " ".join(o if "(" in o else w for o, w in zip(texto.split(), lindo))


def _equis_titulo_y_ciclo(texto: str, taquilla: dict[str, str]) -> tuple[str, str]:
    if ":" not in texto:
        return texto, ""
    antes, despues = (p.strip() for p in texto.split(":", 1))
    if not antes or not despues:
        return texto, ""
    if _equis_en_taquilla(despues, taquilla) or (
            _EQUIS_CICLO_RE.search(antes)
            and not _equis_en_taquilla(texto, taquilla, exacto=True)
            and not _equis_en_taquilla(antes, taquilla, exacto=True)):
        return despues, _equis_ciclo(antes)
    return texto, ""


def _equis_ficha(html: str) -> dict:
    """De la ficha de una película: el link de compra (Kinetike) y el país,
    de "Javier Calvo y Javier Ambrossi / España / 2026"."""
    soup = BeautifulSoup(html, "html.parser")
    out: dict = {}
    for a in soup.select(".woocommerce-product-details__short-description a[href]"):
        if "kinetike" in a["href"]:
            out["compra"] = a["href"].strip()
            break
    p = soup.select_one(".shortDescription p")
    partes = [x.strip() for x in (p.get_text(" ", strip=True) if p else "").split("/")]
    if len(partes) >= 3 and re.fullmatch(r"(?:18|19|20)\d{2}", partes[-1]):
        out["country"] = ", ".join(x for x in partes[1:-1] if x)
    return out


def _equis_url(url: str) -> str:
    # Los nombres de los PDF llevan tildes ("PROGRAMACIÓN") y urllib no
    # manda una URL que no sea ASCII.
    return urllib.parse.quote(url, safe=":/%?=&")


def scrape_sala_equis(semanas: int = 9) -> list[Screening]:
    try:
        from pypdf import PdfReader
    except ImportError:
        print("[sala equis: falta pypdf]", end=" ", flush=True)
        return []
    import io
    hoy = hoy_madrid()
    cutoff = hoy + timedelta(weeks=semanas)
    try:
        home = fetch_bytes(EQUIS_HOME).decode("utf-8", errors="replace")
    except Exception as e:
        marcar_fuente_caida(EQUIS_CINE, f"la home no carga: {e}")
        return []

    # Si dos PDF dicen el mismo mes (una versión corregida), vale el último
    # que se subió.
    por_mes: dict[tuple[int, int], list[dict]] = {}
    for url in sorted(dict.fromkeys(_EQUIS_PDF_RE.findall(home))):
        try:
            pdf = PdfReader(io.BytesIO(fetch_bytes(_equis_url(url), timeout=60)))
            texto = "\n".join(p.extract_text() or "" for p in pdf.pages)
        except Exception as e:
            print(f"[sala equis: {url.rsplit('/', 1)[-1]} no se pudo leer: {e}]",
                  end=" ", flush=True)
            continue
        mes = _equis_mes(texto)
        if not mes:
            continue                       # otro PDF (una hoja de sala, un dossier)
        sesiones = _equis_programa(texto, *mes)
        if sesiones:
            por_mes[mes] = sesiones
    if not por_mes:
        marcar_fuente_caida(EQUIS_CINE, "la home no linkea ningún programa que se pueda leer")
        return []

    try:
        taquilla = _equis_taquilla(fetch_bytes(EQUIS_TAQUILLA).decode("utf-8", errors="replace"))
    except Exception as e:
        print(f"[sala equis: la taquilla no carga: {e}]", end=" ", flush=True)
        taquilla = {}

    fichas: dict[str, dict] = {}
    result: list[Screening] = []
    vistas: set[tuple] = set()
    for sesiones in por_mes.values():
        for s in sesiones:
            if not (hoy <= date.fromisoformat(s["fecha"]) <= cutoff):
                continue
            titulo, ciclo = _equis_titulo_y_ciclo(s["titulo"], taquilla)
            k = (titulo, s["fecha"], s["hora"])
            if k in vistas:
                continue
            vistas.add(k)
            pagina = _equis_en_taquilla(titulo, taquilla)
            if pagina and pagina not in fichas:
                try:
                    fichas[pagina] = _equis_ficha(fetch_bytes(pagina).decode("utf-8", errors="replace"))
                except Exception:
                    fichas[pagina] = {}
            ficha = fichas.get(pagina, {})
            result.append(Screening(
                cine=EQUIS_CINE, title=titulo, fecha=s["fecha"], hora=s["hora"],
                ticket_url=ficha.get("compra") or pagina or EQUIS_TAQUILLA,
                ciclo=ciclo, director=s["director"], year=s["anio"],
                duration=s["duracion"],
                country=ficha.get("country", "") if s["director"] else "",
            ))
    return result


# ---------------------------------------------------------------------------
# Cine Lorca — leer el cartel de la semana (OCR con tesseract)
# ---------------------------------------------------------------------------
# El cine sube a su Wix un cartel escaneado con la programación de la semana:
# el rango de fechas, y en dos columnas cada película con sus horarios y sala.
# Es la única fuente que tiene la semana completa y la tiene bien —La Nación,
# que es la otra, el 28/9/2026 publicaba otra semana— y hasta ahora salía
# transcripta a mano en data/lorca_manual.json.
#
# tesseract es OCR libre: no hay clave ni cuenta ni costo, y se instala en el
# runner con apt-get (ver .github/workflows/scrape*.yml). Si no está instalado,
# esto devuelve [] y siguen funcionando el archivo a mano y La Nación.
#
# Leer una imagen es adivinar, así que la lectura se publica sólo si pasa todo:
#
#   · se lee DOS VECES, a dos tamaños distintos, y las dos tienen que dar
#     exactamente lo mismo (a algunos tamaños tesseract se saltea una fila
#     entera del cartel, y eso no se nota de otra forma);
#   · cada horario tiene que tener un título justo encima en su columna. Si una
#     fila se perdió, sus horarios quedan huérfanos y la lectura se descarta —
#     si no, se le colgarían a la película de arriba, que es peor que no tener
#     nada ([[cartelera-mejor-vacia-que-equivocada]]);
#   · el rango de fechas tiene que parsearse y ser una semana verosímil.

LORCA_CARTEL_PAGINA = "https://cinelorca.wixsite.com/cine-lorca/current-production"
# El cartel se lee varias veces, cambiando el ancho al que se pide la imagen y
# el modo de segmentación de tesseract (--psm). El ancho es en píxeles: el
# original mide 745 y el OCR lee bastante mejor agrandado (Wix agranda en el
# server, así que no hace falta ninguna librería de imágenes). Cada
# combinación falla distinto —a ciertos tamaños tesseract se saltea una fila
# entera—, así que se prueban varias y tienen que coincidir dos.
#
# El cartel del 08/10 al 14/10/2026 sólo lo leyó bien una de las cinco
# originales (1300, psm 6) y se publicó La Nación, que daba otra grilla (Tre
# ciotole, Hangar rojo, Pepita la pistolera, que el cine no pasaba). Probando
# de 900 a 2000 px, psm 6 a 1300, 1400 y 1600 dio las tres veces la grilla
# exacta y el resto perdía filas: se agregan 1400 y 1600. Más lecturas no
# aflojan el control —siguen teniendo que coincidir dos—, sólo le dan más
# chances a un cartel bien escrito.
#
# Con el cartel del 22 al 28/10/2026 (títulos subrayados, dos películas que se
# turnan por día) el lector por columnas dio la grilla exacta y con buena
# confianza a 1600 (psm 6, 4 y 3), 1650 y 1900 (psm 4); a 1490 y 1700 se le
# escapaba algún título o un horario salía con poca confianza. Se suman esos.
LORCA_CARTEL_LECTURAS = ((1490, 6), (1490, 11), (1700, 4), (1300, 6), (2000, 11),
                         (1400, 6), (1600, 6), (1600, 4), (1650, 4), (1900, 4))
LORCA_CARTEL_LECTURAS_IGUALES = 2
# El modelo de idioma va en el repo (tessdata_fast, Apache 2.0) en vez de salir
# del paquete del sistema: el `tesseract-ocr-spa` de Ubuntu trae otro modelo y
# lee distinto —con él ninguna de las cinco lecturas pasaba los controles—, así
# que el runner leía peor que la máquina donde se probó. Con el modelo fijo,
# CI y casa leen igual.
LORCA_TESSDATA = Path(__file__).parent / "data" / "tessdata"
# Confianza mínima de tesseract. Los horarios son lo que no se puede errar; los
# títulos aguantan menos porque están en negrita sobre fondo gris y el OCR baja
# la nota aunque los lea bien (y además se corrigen contra la cartelera).
LORCA_CONF_MIN_HORAS = 70
LORCA_CONF_MIN_TITULOS = 50
_LORCA_IMG_RE = re.compile(
    r"https://static\.wixstatic\.com/media/([\w~.%-]+\.jpe?g)/v1/[^\"'\\\s]*", re.I)
_LORCA_FILL_RE = re.compile(r"/fill/w_(\d+),h_(\d+)")
_LORCA_CROP_RE = re.compile(r"/crop/x_\d+,y_\d+,w_(\d+),h_(\d+)")
_LORCA_HORA_RE = re.compile(r"^(\d{1,2})[.:](\d{2})$")
_LORCA_RANGO_RE = re.compile(
    r"(\d{1,2})\s*/\s*(\d{1,2})\s*AL\s*(\d{1,2})\s*/\s*(\d{1,2})", re.I)
# Lo que en el cartel está en mayúsculas pero no es una película.
_LORCA_RUIDO_RE = re.compile(
    r"SALA|DURACI|PRECIO|ENTRADA|JUEVES|LUNES|MARTES|MI[EÉ]RCOLES|DOMINGO|"
    r"FERIADO|PROGRAMACI|V[ÁA]LIDA|DESDE|CINE\s*LORCA|CORRIENTES|TEL|ABRE|"
    r"MIN\b|SUBT|^\s*AL\s*$|\d{2,}", re.I)
# Cuando dos películas comparten horario y sala, el cartel aclara debajo del
# título qué días va cada una. El del 22 al 28/10/2026 tenía Los otros
# "(jueves, sábado, lunes, miércoles)" y Digger "(viernes, Domingo, martes)",
# las dos a las 22.00 en la sala 1. Repetir los horarios todos los días, como
# se hacía, publica las dos películas a la vez.
_LORCA_DIA = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3,
              "viernes": 4, "sabado": 5, "domingo": 6}


def _lorca_dias(texto: str) -> Optional[tuple]:
    """Los días (0 = lunes) de una aclaración como "(viernes, Domingo,
    martes)", o None si la línea no es eso. Tiene que estar entre paréntesis y
    no tener más que días: así no se confunde con los precios del costado
    ("LUNES, MARTES Y MIERCOLES: $7000"), que el OCR a veces corta en
    "(LUNES, MARTES Y"."""
    if ("(" not in texto and ")" not in texto) or re.search(r"[\d$:]", texto):
        return None
    sin_acentos = unicodedata.normalize("NFD", texto.lower()).encode("ascii", "ignore").decode()
    palabras = re.findall(r"[a-z]+", sin_acentos)
    if not palabras or palabras[-1] == "y":
        return None
    dias = set()
    for p in palabras:
        if p == "y":
            continue
        dia = _LORCA_DIA.get(p, _LORCA_DIA.get(p[:-1]) if p.endswith("s") else None)
        if dia is None:
            return None
        dias.add(dia)
    return tuple(sorted(dias)) or None


def _lorca_es_titulo(texto: str) -> bool:
    """El cartel escribe las películas entre comillas y en mayúsculas, pero el
    OCR se come una comilla cada tanto. Lo estable es la caja: un bloque en
    mayúsculas que no sea ninguna de las etiquetas del cartel."""
    t = texto.strip(" .\"'")
    letras = [c for c in t if c.isalpha()]
    if len(letras) < 4 or _LORCA_RUIDO_RE.search(t):
        return False
    return sum(1 for c in letras if c.isupper()) / len(letras) >= 0.8


def _lorca_bloques(palabras: list, ancho: int):
    """Parte cada línea en bloques cortando por los huecos horizontales: así se
    separan la banda lateral (donde está el rango de fechas) y las dos columnas
    de películas, sin saber de antemano dónde caen."""
    salto = ancho * 0.04
    for linea_id in dict.fromkeys(
            (f["block_num"], f["par_num"], f["line_num"]) for f in palabras):
        linea = sorted((f for f in palabras
                        if (f["block_num"], f["par_num"], f["line_num"]) == linea_id),
                       key=lambda f: int(f["left"]))
        grupo = [linea[0]]
        for previa, palabra in zip(linea, linea[1:]):
            if int(palabra["left"]) - (int(previa["left"]) + int(previa["width"])) > salto:
                yield grupo
                grupo = []
            grupo.append(palabra)
        yield grupo


def _lorca_centro(grupo: list) -> float:
    return (int(grupo[0]["left"]) + int(grupo[-1]["left"]) + int(grupo[-1]["width"])) / 2


def _lorca_leer_tsv(filas: list) -> Optional[dict]:
    """De la salida TSV de tesseract al cartel: rango, año y película → horarios."""
    pagina = next((f for f in filas if f.get("level") == "1"), None)
    palabras = [f for f in filas
                if (f.get("text") or "").strip() and float(f.get("conf", -1)) >= 60]
    if not palabras:
        return None
    ancho = int(pagina["width"]) if pagina else max(
        int(f["left"]) + int(f["width"]) for f in palabras)
    alto = int(pagina["height"]) if pagina else max(
        int(f["top"]) + int(f["height"]) for f in palabras)

    titulos: list[dict] = []
    horas: list[dict] = []
    texto_todo: list[str] = []
    for grupo in _lorca_bloques(palabras, ancho):
        texto = re.sub(r"[“”„‟＂'’`´]", '"', " ".join(f["text"] for f in grupo)).strip()
        texto_todo.append(texto)
        y = min(int(f["top"]) for f in grupo)
        if _lorca_es_titulo(texto):
            titulos.append({"titulo": " ".join(texto.strip(' ."').split()),
                            "x": _lorca_centro(grupo), "y": y,
                            "conf": min(float(f["conf"]) for f in grupo)})
        for f in grupo:
            h = _LORCA_HORA_RE.match(f["text"].strip())
            if h and 10 <= int(h.group(1)) <= 23 and int(h.group(2)) < 60:
                horas.append({"hora": f"{int(h.group(1)):02d}:{h.group(2)}",
                              "x": _lorca_centro([f]), "y": int(f["top"]),
                              "conf": float(f["conf"])})

    grilla: dict[str, list[str]] = {}
    huerfanas = 0
    for h in horas:
        # El título de una función es el que tiene JUSTO encima en su columna.
        # El límite vertical es lo que detecta que se perdió una fila; el
        # desempate horizontal, que los dos títulos de una fila están a la
        # misma altura y si no toda la fila se le cuelga al de la izquierda.
        arriba = [t for t in titulos
                  if 0 < h["y"] - t["y"] < alto * 0.15
                  and abs(t["x"] - h["x"]) < ancho * 0.2]
        if not arriba:
            huerfanas += 1
            continue
        elegido = max(arriba, key=lambda t: (t["y"], -abs(t["x"] - h["x"])))
        grilla.setdefault(elegido["titulo"], []).append(h["hora"])

    texto = " ".join(texto_todo)
    rango = _LORCA_RANGO_RE.search(texto)
    anio = re.search(r"\b(20\d{2})\b", texto)
    return {
        "rango": tuple(int(x) for x in rango.groups()) if rango else None,
        "anio": int(anio.group(1)) if anio else None,
        "grilla": {t: sorted(set(v)) for t, v in grilla.items()},
        "huerfanas": huerfanas,
        "conf_horas": min([h["conf"] for h in horas], default=0.0),
        "conf_titulos": min([t["conf"] for t in titulos], default=0.0),
        # Este lector ubica cada horario por posición y no sabe a qué película
        # va una aclaración de días: si el cartel trae alguna, la lectura no
        # se publica (la de columnas, más abajo, sí las reparte).
        "dias_sin_asignar": any(_lorca_dias(t) for t in texto_todo),
        "horas_vistas": {h["hora"] for h in horas if h["conf"] >= LORCA_CONF_MIN_HORAS},
    }


# El lector por columnas. Desde la semana del 15/10/2026 el cartel subraya los
# títulos y la raya pegada a las letras hace que tesseract no los lea: ninguna
# de las siete lecturas pasaba los controles y el Lorca salió dos semanas de La
# Nación, que el jueves 22 todavía daba la grilla vieja (Digger en vez de Los
# otros). Acá se borran las rayas —subrayados y bordes de la grilla— con
# Pillow, se corta el cartel por los bordes verticales y cada columna se lee
# como texto corrido, de arriba abajo: título, días si los hay, horarios.
#
# Una raya es un tramo oscuro de al menos 3,5% del ancho (unos 50 px a 1490):
# el trazo más ancho de una letra no llega a 30. Un borde de columna es una
# raya vertical que cubre al menos un cuarto del alto.
LORCA_RAYA = 0.035
LORCA_BORDE = 0.25
# "o 22.00 hs.  SALA 1". El OCR a veces pega la viñeta al número ("018.15
# hs."), y un horario suelto en medio de una frase ("abre sus puertas a las
# 13:40hs") no es una función: tiene que abrir la línea.
_LORCA_FUNCION_RE = re.compile(r"^[\W_]*(?:[o0°•]\s*)?(\d{1,2})[.:,](\d{2})\s*h", re.I)
_LORCA_SALA_RE = re.compile(r"SALA\s*(\d)", re.I)


def _lorca_columnas(imagen: bytes) -> Optional[list]:
    """El cartel en grises, sin rayas y cortado en sus columnas (imágenes PNG).
    None si no está Pillow."""
    try:
        from io import BytesIO
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    im = Image.open(BytesIO(imagen)).convert("L")
    ancho, alto = im.size
    oscuro = bytes(1 if i < 140 else 0 for i in range(256))
    filas = im.tobytes().translate(oscuro)
    columnas = im.transpose(Image.Transpose.TRANSPOSE).tobytes().translate(oscuro)
    raya = re.compile(rb"\x01{%d,}" % max(int(ancho * LORCA_RAYA), 8))
    dibujo = ImageDraw.Draw(im)
    for y in range(alto):
        for m in raya.finditer(filas, y * ancho, (y + 1) * ancho):
            dibujo.line((m.start() - y * ancho, y, m.end() - y * ancho - 1, y), fill=255)
    bordes: list[list[int]] = []
    for x in range(ancho):
        for m in raya.finditer(columnas, x * alto, (x + 1) * alto):
            dibujo.line((x, m.start() - x * alto, x, m.end() - x * alto - 1), fill=255)
            if m.end() - m.start() >= alto * LORCA_BORDE:
                if bordes and x - bordes[-1][-1] <= 3:
                    bordes[-1].append(x)
                else:
                    bordes.append([x])
    cortes = [0] + [sum(b) // len(b) for b in bordes] + [ancho]
    partes = []
    for x0, x1 in zip(cortes, cortes[1:]):
        if x1 - x0 >= ancho * 0.15:
            salida = BytesIO()
            im.crop((x0, 0, x1, alto)).save(salida, "PNG")
            partes.append(salida.getvalue())
    return partes


def _lorca_leer_columnas(imagen: bytes, psm: int = 6) -> Optional[dict]:
    """Lee el cartel columna por columna, en el orden en que está escrito."""
    partes = _lorca_columnas(imagen)
    if not partes:
        return None
    return _lorca_leer_partes([_lorca_ocr(p, psm, "columna.png") for p in partes])


def _lorca_leer_partes(ocr_por_columna: list) -> dict:
    """De la salida TSV de tesseract de cada columna al cartel: rango, año,
    película → horarios y los días de las que no van todos los días."""
    peliculas: list[dict] = []
    huerfanas = 0
    texto_todo: list[str] = []
    horas_vistas: set = set()
    for ocr in ocr_por_columna:
        filas = [f for f in ocr
                 if (f.get("text") or "").strip() and float(f.get("conf", -1)) >= 30]
        actual = None
        for linea_id in dict.fromkeys((f["block_num"], f["par_num"], f["line_num"]) for f in filas):
            palabras = [f for f in filas if (f["block_num"], f["par_num"], f["line_num"]) == linea_id]
            texto = re.sub(r"[“”„‟＂'’`´]", '"', " ".join(f["text"] for f in palabras)).strip()
            texto_todo.append(texto)
            conf = min(float(f["conf"]) for f in palabras)
            funcion = _LORCA_FUNCION_RE.match(texto)
            dias = _lorca_dias(texto)
            if re.search(r"DURACI", texto, re.I):
                # "Duración: 129 MIN" cierra el recuadro de una película. Lo
                # que venga después sin un título nuevo es de una película
                # cuyo título no se leyó, y no se le cuelga a la de arriba
                # (pasó probando el cartel del 22/10: Digger se perdía y sus
                # 22.00 de viernes, domingo y martes quedaban de Una quinta en
                # Portugal).
                actual = None
            elif funcion:
                hh, mm = int(funcion.group(1)), funcion.group(2)
                if not (10 <= hh <= 23 and int(mm) < 60):
                    huerfanas += 1
                    continue
                hora = f"{hh:02d}:{mm}"
                conf_hora = next((float(f["conf"]) for f in palabras
                                  if re.search(r"\d[.:,]\d", f["text"])), conf)
                if conf_hora >= LORCA_CONF_MIN_HORAS:
                    horas_vistas.add(hora)
                if actual is None:
                    huerfanas += 1
                    continue
                sala = _LORCA_SALA_RE.search(texto)
                actual["funciones"].append((hora, int(sala.group(1)) if sala else None, conf_hora))
            elif dias:
                # Los días van entre el título y los horarios; después de los
                # horarios son de la película siguiente.
                if actual is None or actual["dias"] or actual["funciones"]:
                    huerfanas += 1
                    continue
                actual["dias"] = dias
            elif _lorca_es_titulo(texto):
                # Entre comillas, si están: lo de afuera es ruido de los bordes.
                if texto.count('"') >= 2:
                    texto = texto[texto.index('"') + 1:texto.rindex('"')]
                elif texto.endswith('"'):
                    texto = texto[:-1]
                elif texto.startswith('"'):
                    texto = texto[1:]
                titulo = " ".join(re.sub(r"^[^\w¿¡]+|[^\w?!]+$", "", texto.replace('"', " ")).split())
                # La confianza es la de las palabras: las comillas sueltas
                # salen con nota baja aunque el título se lea perfecto.
                conf = min((float(f["conf"]) for f in palabras
                            if re.search(r"[^\W\d_]{2}", f["text"])), default=conf)
                actual = {"titulo": titulo, "dias": None, "funciones": [], "conf": conf}
                peliculas.append(actual)

    grilla: dict[str, list[str]] = {}
    dias_por_titulo: dict[str, tuple] = {}
    for p in peliculas:
        grilla.setdefault(p["titulo"], []).extend(h for h, _, _ in p["funciones"])
        if p["dias"]:
            if dias_por_titulo.get(p["titulo"], p["dias"]) != p["dias"]:
                huerfanas += 1
            dias_por_titulo[p["titulo"]] = p["dias"]
    texto = " ".join(texto_todo)
    rango = _LORCA_RANGO_RE.search(texto)
    anio = re.search(r"\b(20\d{2})\b", texto)
    return {
        "rango": tuple(int(x) for x in rango.groups()) if rango else None,
        "anio": int(anio.group(1)) if anio else None,
        "grilla": {t: sorted(set(v)) for t, v in grilla.items()},
        "dias": dias_por_titulo,
        "funciones": [(p["titulo"], h, s) for p in peliculas for h, s, _ in p["funciones"]],
        "huerfanas": huerfanas,
        "conf_horas": min([c for p in peliculas for _, _, c in p["funciones"]], default=0.0),
        "conf_titulos": min([p["conf"] for p in peliculas], default=0.0),
        "dias_sin_asignar": False,
        "horas_vistas": horas_vistas,
    }


def _lorca_semana(lectura: Optional[dict], hoy: date) -> Optional[tuple]:
    """(desde, hasta) del rango que dice el cartel, si es una semana verosímil."""
    if not lectura or not lectura["rango"]:
        return None
    d1, m1, d2, m2 = lectura["rango"]
    anio = lectura["anio"] or hoy.year
    try:
        desde = date(anio, m1, d1)
        hasta = date(anio + (1 if (m2, d2) < (m1, d1) else 0), m2, d2)
    except ValueError:
        return None
    if not (1 <= (hasta - desde).days + 1 <= 8):
        return None
    return desde, hasta


def _lorca_lectura_sana(lectura: Optional[dict], hoy: date) -> Optional[tuple]:
    """Valida una lectura y devuelve (desde, hasta) si se puede publicar."""
    if not lectura or not lectura["rango"] or not lectura["grilla"]:
        return None
    if lectura["huerfanas"] or lectura.get("dias_sin_asignar"):
        return None
    if (lectura["conf_horas"] < LORCA_CONF_MIN_HORAS
            or lectura["conf_titulos"] < LORCA_CONF_MIN_TITULOS):
        return None
    semana = _lorca_semana(lectura, hoy)
    if not semana:
        return None
    desde, hasta = semana
    # Que llegue hasta hoy o más adelante: si el cartel que está colgado es el
    # de la semana pasada, no se publica nada.
    if hasta < hoy or desde > hoy + timedelta(days=10):
        return None
    grilla = lectura["grilla"]
    if not (2 <= len(grilla) <= 12):
        return None
    if any(not (1 <= len(horas) <= 6) for horas in grilla.values()):
        return None
    if sum(len(h) for h in grilla.values()) < 3:
        return None
    dias = lectura.get("dias") or {}
    if any(t not in grilla or not (1 <= len(d) <= 6) for t, d in dias.items()):
        return None
    # Una sala no da dos películas a la misma hora. Si pasa, es que se perdió
    # la aclaración de días de alguna (o se leyó mal un horario).
    for dia in range(7):
        ocupadas = set()
        for titulo, hora, sala in lectura.get("funciones", ()):
            if sala is None or (titulo in dias and dia not in dias[titulo]):
                continue
            if (hora, sala) in ocupadas:
                return None
            ocupadas.add((hora, sala))
    return desde, hasta


def _lorca_titulo_conocido(titulo: str, conocidos: Optional[list]) -> str:
    """El cartel escribe en mayúsculas y sin acentos ('EL CORAZON DE LA
    BESTIA'). Si la película ya está en la cartelera, se usa cómo la escribe
    ella, que además es como la busca el enrichment. Entre varias formas de la
    misma ('Pepita la pistolera', 'Pepita, La Pistolera') gana la más natural."""
    if not conocidos:
        return titulo
    clave = _norm_madrid(titulo)
    claves = {_norm_madrid(otro) for otro in conocidos if otro}
    if clave not in claves:
        parecidas = [c for c in claves if _lorca_mal_leido(clave, c)]
        if len(parecidas) == 1:
            clave = parecidas[0]
    cuenta: dict = {}
    for otro in conocidos:
        if otro and _norm_madrid(otro) == clave:
            cuenta[otro] = cuenta.get(otro, 0) + 1
    if not cuenta:
        return titulo

    def _puntaje(t: str) -> tuple:
        # Gana la forma más natural: la que no escribe media frase en
        # mayúsculas ('El corazón de la bestia' antes que 'El Corazon De La
        # Bestia', aunque esta última la repitan más cines), y con acentos.
        palabras = t.split()
        mayusculas = sum(1 for p in palabras[1:] if p[:1].isupper())
        acentos = sum(1 for c in t if c.isalpha() and not c.isascii())
        return (-mayusculas, acentos, cuenta[t])

    return max(cuenta, key=_puntaje)


def _lorca_mal_leido(leido: str, real: str) -> bool:
    """Si `leido` es `real` con el error típico del OCR en el cartel: una
    letra cambiada ('UNA OUINTA EN PORTUGAL', dos en un título largo) o una de
    más en una punta, pegada de la comilla o del borde ('NLA VIDA ES ASI').
    Nada más: un título al que le falta algo puede ser otra película ('El
    agente secreto' y 'El agente secreto 2'), y en uno corto una letra
    cambiada también ('La casa' y 'La caza')."""
    if len(leido) == len(real) >= 8:
        distintas = sum(1 for a, b in zip(leido, real) if a != b)
        return distintas <= (1 if len(real) < 16 else 2)
    if len(leido) == len(real) + 1 and len(real) >= 6:
        return leido[1:] == real or leido[:-1] == real
    return False


def _lorca_canon(lectura: Optional[dict], conocidos: Optional[list]) -> Optional[dict]:
    """La lectura con cada título escrito como en el resto de la cartelera. Si
    dos títulos leídos terminan siendo la misma película, algo se leyó mal."""
    if not lectura:
        return lectura
    nombres = {t: _lorca_titulo_conocido(t, conocidos) for t in lectura["grilla"]}
    if len(set(nombres.values())) != len(nombres):
        return None
    return {**lectura,
            "grilla": {nombres[t]: h for t, h in lectura["grilla"].items()},
            "dias": {nombres.get(t, t): d for t, d in (lectura.get("dias") or {}).items()},
            "funciones": [(nombres.get(t, t), h, s) for t, h, s in lectura.get("funciones", ())]}


def _lorca_ocr(imagen: bytes, psm: int = 6, nombre: str = "cartel.jpg") -> list:
    """Corre tesseract sobre la imagen y devuelve su salida TSV."""
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / nombre
        ruta.write_bytes(imagen)
        salida = Path(tmp) / "out"
        propio = (LORCA_TESSDATA / "spa.traineddata").exists()
        idioma = "spa" if propio or _lorca_tiene_idioma("spa") else "eng"
        # El TSV se pide por parámetro y no por el archivo de configuración
        # "tsv", que vive en el tessdata del sistema: con --tessdata-dir propio
        # tesseract lo busca ahí adentro y no lo encuentra.
        comando = ["tesseract", str(ruta), str(salida), "-l", idioma,
                   "--psm", str(psm), "-c", "tessedit_create_tsv=1"]
        if propio:
            comando[1:1] = ["--tessdata-dir", str(LORCA_TESSDATA)]
        subprocess.run(comando, check=True, capture_output=True, timeout=180)
        with open(salida.with_suffix(".tsv"), encoding="utf-8") as fh:
            return list(csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE))


def _lorca_tiene_idioma(idioma: str) -> bool:
    try:
        salida = subprocess.run(["tesseract", "--list-langs"],
                                capture_output=True, timeout=30)
        return idioma in salida.stdout.decode("utf-8", "replace").split()
    except Exception:
        return False


def _lorca_carteles(html: str) -> list[tuple]:
    """(archivo, proporción alto/ancho) de cada imagen de la página, sin
    repetir. Los parámetros con los que Wix la sirve en la web —compresión
    fuerte, enfoque, avif— le bajan la puntería al OCR, así que de la página
    sólo se usan el nombre del archivo y su proporción; el tamaño se lo pedimos
    nosotros (Wix escala en el server, no hace falta ninguna librería de
    imágenes)."""
    vistos: dict = {}
    for m in _LORCA_IMG_RE.finditer(html):
        url = m.group(0)
        archivo = m.group(1)
        medidas = _LORCA_FILL_RE.search(url) or _LORCA_CROP_RE.search(url)
        if not medidas or archivo in vistos:
            continue
        w, h = int(medidas.group(1)), int(medidas.group(2))
        if not w or not (0.3 <= h / w <= 3):
            continue
        vistos[archivo] = h / w
    return list(vistos.items())[:3]


def _lorca_render(archivo: str, proporcion: float, ancho: int) -> str:
    """La misma imagen al ancho que le va bien al OCR y sin filtros."""
    return (f"https://static.wixstatic.com/media/{archivo}/v1/fill/"
            f"w_{ancho},h_{round(ancho * proporcion)},al_c,q_90,enc_auto/cartel.jpg")


# Lo que se alcanzó a leer del cartel cuando ninguna lectura pasó los
# controles: la semana, los horarios que aparecieron en al menos dos lecturas y
# si hay películas que van sólo algunos días. Con eso run.py contrasta a La
# Nación, que queda de último recurso (ver contrastar_lorca_con_cartel).
LORCA_CARTEL_VISTO: dict = {}


def scrape_lorca_cartel(titulos_conocidos: Optional[list] = None,
                        hoy: Optional[date] = None) -> list[Screening]:
    """Las funciones de la semana leyendo el cartel que publica el cine."""
    hoy = hoy or date.today()
    LORCA_CARTEL_VISTO.clear()
    if not shutil.which("tesseract"):
        print("[lorca: sin tesseract, no se lee el cartel]", end=" ", flush=True)
        return []
    try:
        html = fetch_bytes(LORCA_CARTEL_PAGINA).decode("utf-8", errors="replace")
    except Exception as e:
        print(f"[lorca: la página del cartel no carga — {e}]", end=" ", flush=True)
        return []

    for archivo, proporcion in _lorca_carteles(html):
        # Una lectura con horarios huérfanos o con el rango ilegible ya se
        # descartó sola; de las que quedan, tienen que coincidir dos. Cada
        # imagen la leen los dos lectores: el de columnas, que entiende los
        # títulos subrayados y las aclaraciones de días, y el de posiciones,
        # que es el que leía los carteles anteriores.
        sanas: dict = {}
        imagenes: dict = {}
        acuerdo = None
        intentos = 0
        horas_por_semana: dict = {}
        alternados = False
        for ancho, psm in LORCA_CARTEL_LECTURAS:
            try:
                if ancho not in imagenes:
                    imagenes[ancho] = fetch_bytes(_lorca_render(archivo, proporcion, ancho))
                lecturas = (_lorca_leer_columnas(imagenes[ancho], psm),
                            _lorca_leer_tsv(_lorca_ocr(imagenes[ancho], psm)))
            except Exception as e:
                print(f"[lorca: el OCR falló — {e}]", end=" ", flush=True)
                return []
            for lectura in lecturas:
                if lectura is None:
                    continue
                intentos += 1
                semana = _lorca_semana(lectura, hoy)
                if semana:
                    cuenta = horas_por_semana.setdefault(semana, {})
                    for hora in lectura["horas_vistas"]:
                        cuenta[hora] = cuenta.get(hora, 0) + 1
                alternados = alternados or bool(lectura.get("dias") or lectura.get("dias_sin_asignar"))
                lectura = _lorca_canon(lectura, titulos_conocidos)
                fechas = _lorca_lectura_sana(lectura, hoy)
                if not fechas:
                    continue
                clave = (fechas,
                         tuple(sorted((t, tuple(h)) for t, h in lectura["grilla"].items())),
                         tuple(sorted(lectura.get("dias", {}).items())))
                sanas.setdefault(clave, []).append(lectura)
                if len(sanas[clave]) >= LORCA_CARTEL_LECTURAS_IGUALES:
                    acuerdo = (clave, sanas[clave])
                    break
            if acuerdo:
                break
        if not acuerdo:
            for (desde, hasta), cuenta in horas_por_semana.items():
                if desde <= hoy <= hasta and not LORCA_CARTEL_VISTO:
                    LORCA_CARTEL_VISTO.update(
                        semana=(desde, hasta), alternados=alternados,
                        horas={h for h, n in cuenta.items() if n >= 2})
            leidas = sum(len(v) for v in sanas.values())
            print(f"[lorca: el cartel no se leyó igual dos veces ({leidas}/"
                  f"{intentos} lecturas sanas)]", end=" ", flush=True)
            continue
        (fechas, _, _), coincidentes = acuerdo
        desde, hasta = fechas
        grilla, dias = coincidentes[0]["grilla"], coincidentes[0].get("dias", {})
        result: list[Screening] = []
        dia = max(desde, hoy)
        while dia <= hasta:
            for titulo, horas in grilla.items():
                if titulo in dias and dia.weekday() not in dias[titulo]:
                    continue
                for hora in horas:
                    result.append(Screening(
                        cine="Cine Lorca", title=titulo,
                        fecha=dia.isoformat(), hora=hora,
                        ticket_url="https://cinelorca.wixsite.com/cine-lorca"))
            dia += timedelta(days=1)
        print(f"[lorca: cartel del {desde.isoformat()} al {hasta.isoformat()}, "
              f"{len(grilla)} películas]", end=" ", flush=True)
        return result
    return []


def contrastar_lorca_con_cartel(funciones: list[dict],
                                hoy: Optional[date] = None) -> tuple[list[dict], int]:
    """Cuando el Lorca sale de La Nación (el cartel no se pudo leer entero y no
    hay archivo a mano vigente), se la contrasta con lo que sí se leyó del
    cartel. Va sobre la cartelera final porque el merge revive las funciones de
    hoy de la corrida anterior, que también salieron de La Nación.

    El jueves 22/10/2026 La Nación todavía daba la semana anterior (Digger a
    las 13:45 y a las 22:00) cuando el cartel nuevo ya estaba colgado, y esa
    grilla se repitió hasta el miércoles. Ahora:
      · si el cartel de esta semana se leyó aunque sea en parte y La Nación
        tiene hoy un horario que no aparece en él, es otra semana: el Lorca
        queda sin funciones antes que con las de otra grilla;
      · la grilla de hoy se repite hasta el miércoles sólo si el cartel la
        confirma y no hay películas que se turnan por día. Si no, sólo hoy.
    Devuelve las funciones y cuántas del Lorca se sacaron."""
    hoy = (hoy or date.today()).isoformat()
    lorca = [s for s in funciones if s.get("cine") == "Cine Lorca"]
    if not lorca:
        return funciones, 0
    semana = LORCA_CARTEL_VISTO.get("semana")
    horas = LORCA_CARTEL_VISTO.get("horas") or set()
    confirmada = bool(semana and horas and semana[0].isoformat() <= hoy <= semana[1].isoformat())
    de_hoy = {s.get("hora") for s in lorca if s.get("fecha") == hoy}
    if confirmada and de_hoy - horas:
        print(f"  ↳ Lorca: La Nación da horarios que no están en el cartel de esta "
              f"semana ({', '.join(sorted(de_hoy - horas))}); no se publica")
        quedan = []
    elif confirmada and not LORCA_CARTEL_VISTO.get("alternados"):
        quedan = lorca
    else:
        quedan = [s for s in lorca if s.get("fecha", "") <= hoy]
    fuera = len(lorca) - len(quedan)
    if not fuera:
        return funciones, 0
    quedan_ids = {id(s) for s in quedan}
    return [s for s in funciones
            if s.get("cine") != "Cine Lorca" or id(s) in quedan_ids], fuera
