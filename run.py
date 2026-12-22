#!/usr/bin/env python3
"""
Orquestador principal del scraper de cines.

Uso:
    python run.py              # scrapedar + actualizar data/cartelera.json
    python run.py --serve      # scrapedar + levantar servidor web en :8080
    python run.py --semanas 3  # ampliar ventana de fechas
"""

import argparse
import asyncio
import http.server
import json
import os
import re
import sys
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import async_playwright

HERE = Path(__file__).parent
DATA_DIR = HERE / "data"
DATA_DIR.mkdir(exist_ok=True)

CARTELERA_JSON = DATA_DIR / "cartelera.json"
# Las funciones de Madrid van aparte (ver CINES_MADRID en scraper.py): así lo
# que lee cartelera.json —stories, feed, newsletter, auditoría— sigue siendo
# sólo de Buenos Aires sin tener que filtrar nada.
CARTELERA_MADRID_JSON = DATA_DIR / "cartelera-madrid.json"
CACHE_JSON = DATA_DIR / "cache.json"
LB_OVERRIDES_JSON = DATA_DIR / "letterboxd_overrides.json"
METADATA_OVERRIDES_JSON = DATA_DIR / "metadata_overrides.json"

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


# Stopwords del español (palabras que NO se capitalizan en sentence case)
SPANISH_STOPWORDS = {
    "de", "del", "la", "el", "los", "las", "y", "a", "al", "en",
    "un", "una", "unos", "unas", "por", "con", "para", "sin",
    "lo", "se", "su", "sus", "es", "que", "o", "u", "ni", "mi",
    "ante", "sobre", "tras", "entre", "hacia", "hasta", "desde",
}

# Números romanos de hasta XXXIX: "PUSHER II", "SIGLO XXI", "LA II REPÚBLICA".
_ROMANO_RE = re.compile(r"^X{0,3}(?:IX|IV|V?I{0,3})$")


def _title_case_es(s: str) -> str:
    """'HOMBRE DE LA ATLÁNTIDA' → 'Hombre de la Atlántida'.

    Los ciclos del Doré llegan gritados y con varias frases: "EL PRESENTE EN
    ESCENA. EL CINE ARGENTINO DEL SIGLO XXI" salía "El Presente en Escena. el
    Cine Argentino del Siglo Xxi". Después de un punto, "!", "?", ":" o "/"
    la palabra va con mayúscula aunque sea un conector, los romanos quedan en
    mayúsculas, y "¡AL" es "¡Al" (se capitaliza la primera letra, no el signo).
    """
    if not s:
        return s
    out_words: list[str] = []
    inicio = True
    for w in s.split():
        wl = w.lower()
        letras = re.sub(r"[^\w]", "", w)
        if letras and _ROMANO_RE.match(letras) and letras.isupper() and wl not in SPANISH_STOPWORDS:
            out_words.append(w)
        elif inicio or wl.strip("¡¿\"'(«") not in SPANISH_STOPWORDS:
            # Capitalize preservando acentos (str.capitalize hace lower al resto)
            m = re.search(r"[^\W\d_]", wl)
            out_words.append(wl[:m.start()] + wl[m.start()].upper() + wl[m.start() + 1:] if m else wl)
        else:
            out_words.append(wl)
        inicio = w == "/" or w[-1:] in ".!?:/"
    return " ".join(out_words)


def _fix_caps(s: str) -> str:
    """Normaliza nombres que vienen TODO EN MAYÚSCULAS (p.ej. directores de
    CEA, donde el innerText hereda un text-transform: uppercase).

    `isupper()` sola no alcanza: un nombre escrito a los gritos igual trae
    minúsculas en los conectores, y con una sola "y" en el medio Python
    contesta que no está en mayúsculas. Sala Lúcida firma un corto como
    "VIOLETA VIEYTES VIVARES y DAMIÁN SATO" y así salía a la web, que no
    muestra un solo título ni un solo nombre gritado. Se miran las palabras
    que no son conectores: si TODAS están en mayúsculas, el nombre está
    gritado. Se aplica también a los ciclos: Mateo no quiere ninguno en
    mayúsculas en la web, nunca. Si una fila se rehace a mano (sin run.py),
    el ciclo, el director y el título tienen que pasar por acá.
    """
    if not s:
        return s
    palabras = [w for w in re.split(r"[\s,]+", s)
                if w and any(c.isalpha() for c in w)
                and w.lower() not in SPANISH_STOPWORDS]
    if palabras and all(w.isupper() for w in palabras):
        return _title_case_es(s)
    return s


async def run_scraper(semanas: int = 9, sin_proxy: bool = False) -> None:
    """`sin_proxy` saltea los cines que sólo se bajan por el proxy pago (CCK y
    Borges). Lo usa el pase de la tarde: los dos publican con semanas de
    anticipación, así que el de la madrugada alcanza, y cada corrida extra sale
    ~9 requests del plan. El scrape de la mañana los trae igual, y el merge
    conserva sus funciones futuras."""
    from scraper import (
        scrape_malba, scrape_lugones, scrape_cacodelphia,
        scrape_lorca, scrape_lumiton_agenda, scrape_cosmos,
        scrape_gaumont, scrape_cck, scrape_arthaus, scrape_museo_cine,
        scrape_ccr, scrape_imdb_then_lanacion, scrape_amorina, scrape_cea,
        scrape_filo, scrape_bn, scrape_cc25, scrape_ccd, scrape_cb,
        scrape_borges, scrape_bcn, scrape_agn, scrape_bellasartes, scrape_lorca_cartel,
        scrape_sala_lucida, scrape_manual, descartar_manual, aplicar_festivales,
        titulo_norm, misma_pelicula, limpiar_banderas,
        scrape_cinemark_hoyts, scrape_pena_sin_cadenas, scrape_multiplex, scrape_pixel, scrape_farus,
        scrape_lucero, scrape_helios, scrape_cinema_club, scrape_moron, scrape_turdera, scrape_ichi, scrape_caligari, sumar_caligari, scrape_moderno, scrape_lectores,
        scrape_dore, scrape_ideal, scrape_cineteca, scrape_renoir,
        scrape_embajadores, scrape_golem, scrape_metropol, scrape_cine_estudio,
        scrape_callao, scrape_reina_sofia, links_reina_sofia, scrape_sala_equis, CINES_MADRID, hoy_madrid,
        resumen_proxy,
    )
    # IMDb+Lanación se scrapea dentro del bloque async_playwright (necesita
    # browser para IMDb). Inicializamos vacío y se llena más abajo.
    lorca_screenings: list = []
    # Si el Lorca salió del cine (su cartel o el archivo a mano) y no de La Nación.
    lorca_del_cine = False
    commercial_screenings: list = []

    print("🎬 Cine Lorca + Comerciales (IMDb primero, Lanación fallback)...")
    try:
        # placeholder — se ejecuta abajo dentro de async_playwright
        pass
    except Exception as e:
        print(f"error — {e}")
    except Exception as e:
        commercial_screenings = []
        print(f"error — {e}")

    print("🎬 Scrapeando Lumiton (York / Munro / Lumiton)...", end=" ", flush=True)
    try:
        lumiton_screenings = scrape_lumiton_agenda()
        from collections import Counter
        c = Counter(s.cine for s in lumiton_screenings)
        print(", ".join(f"{cine}: {n}" for cine, n in c.items()) or "0")
    except Exception as e:
        lumiton_screenings = []
        print(f"error — {e}")

    print("🎬 Scrapeando Cine Cosmos UBA...", end=" ", flush=True)
    try:
        cosmos_screenings = scrape_cosmos(semanas)
        print(f"{len(cosmos_screenings)} funciones")
    except Exception as e:
        cosmos_screenings = []
        print(f"error — {e}")

    print("🎬 Scrapeando Cine Gaumont...", end=" ", flush=True)
    try:
        gaumont_screenings = scrape_gaumont(semanas)
        print(f"{len(gaumont_screenings)} funciones")
    except Exception as e:
        gaumont_screenings = []
        print(f"error — {e}")

    print("🎬 Scrapeando CCK...", end=" ", flush=True)
    if sin_proxy:
        cck_screenings = []
        print("salteado (--sin-proxy)")
    else:
        try:
            cck_screenings = scrape_cck(semanas)
            print(f"{len(cck_screenings)} funciones")
        except Exception as e:
            cck_screenings = []
            print(f"error — {e}")

    print("🎬 Scrapeando Museo del Cine...", end=" ", flush=True)
    try:
        museo_screenings = scrape_museo_cine(semanas)
        print(f"{len(museo_screenings)} funciones")
    except Exception as e:
        museo_screenings = []
        print(f"error — {e}")

    print("🎬 Scrapeando Centro Cultural Recoleta...", end=" ", flush=True)
    try:
        ccr_screenings = scrape_ccr()
        print(f"{len(ccr_screenings)} funciones")
    except Exception as e:
        ccr_screenings = []
        print(f"error — {e}")
    from letterboxd import (LetterboxdCache, enrich_title,
                            DESEMPATE_NUEVA, DESEMPATE_POPULAR)
    # Cómo se elige la ficha en los cines que no publican director ni año
    # cuando ninguna película se destaca (letterboxd._desempatar).
    DESEMPATE_POR_CINE = {
        "Cacodelphia": DESEMPATE_NUEVA,         # estrenos
        "Cineclub Farus": DESEMPATE_POPULAR,    # clásicos
    }

    cache = LetterboxdCache(CACHE_JSON)
    all_screenings = []

    # Cómo escribe la cartelera los títulos que ya publica. Lo usa el cartel del
    # Lorca, que viene en mayúsculas y sin acentos, para escribirlos igual que
    # el resto (y que el enrichment los encuentre).
    titulos_conocidos: list = []
    if CARTELERA_JSON.exists():
        try:
            titulos_conocidos = [s.get("title_es", "") for s in json.loads(
                CARTELERA_JSON.read_text(encoding="utf-8")).get("screenings", [])]
        except Exception:
            pass

    # Las manuales van primero: cuando un scraper trae la misma función, la
    # deduplicación del final se queda con la primera que ve, y los hints del
    # enrichment también toman el primer director/año. Corría en el medio y
    # FIC.UBA lo destapó: Filo Cine se scrapea antes, así que sus funciones
    # del festival le ganaban a las de la guía y se publicaban con el género
    # ("Documental") como ciclo.
    print("🎬 Scrapeando Cineteca Madrid...", end=" ", flush=True)
    try:
        r = scrape_cineteca(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    for nombre, fn in (("Renoir (3 salas)", scrape_renoir),
                       ("Cines Embajadores", scrape_embajadores),
                       ("Golem Madrid", scrape_golem),
                       ("Artistic Metropol", scrape_metropol),
                       ("Cine Estudio (CBA)", scrape_cine_estudio),
                       ("Cines Callao", scrape_callao),
                       ("Museo Reina Sofía", scrape_reina_sofia),
                       ("Sala Equis", scrape_sala_equis)):
        print(f"🎬 Scrapeando {nombre} (Madrid)...", end=" ", flush=True)
        try:
            r = fn(semanas)
            all_screenings.extend(r)
            from collections import Counter as _C
            print(", ".join(f"{c}: {n}" for c, n in _C(x.cine for x in r).items()) or "0")
        except Exception as e:
            print(f"error — {e}")

    print("📝 Funciones manuales...", end=" ", flush=True)
    try:
        r = scrape_manual(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando MALBA...", end=" ", flush=True)
    try:
        r = scrape_malba(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Amorina...", end=" ", flush=True)
    try:
        r = scrape_amorina()
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Filo Cine (UBA)...", end=" ", flush=True)
    try:
        r = scrape_filo()
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Biblioteca Nacional...", end=" ", flush=True)
    try:
        r = scrape_bn()
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Centro Cultural de la Cooperación...", end=" ", flush=True)
    try:
        r = scrape_ccd()
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Casa del Bicentenario...", end=" ", flush=True)
    try:
        r = scrape_cb()
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Biblioteca del Congreso...", end=" ", flush=True)
    try:
        r = scrape_bcn()
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando CEA...", end=" ", flush=True)
    try:
        r = scrape_cea(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Archivo General de la Nación...", end=" ", flush=True)
    try:
        r = scrape_agn(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Bellas Artes...", end=" ", flush=True)
    try:
        r = scrape_bellasartes(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Cinemark + Hoyts (API propia)...", end=" ", flush=True)
    try:
        r = scrape_cinemark_hoyts(semanas)
        all_screenings.extend(r)
        from collections import Counter as _C
        print(", ".join(f"{c}: {n}" for c, n in _C(x.cine for x in r).items()) or "0")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Multiplex...", end=" ", flush=True)
    try:
        r = scrape_multiplex(semanas)
        all_screenings.extend(r)
        from collections import Counter as _C
        print(", ".join(f"{c}: {n}" for c, n in _C(x.cine for x in r).items()) or "0")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Cines Pixel (Adrogué)...", end=" ", flush=True)
    try:
        r = scrape_pixel(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Peña sin cadenas (Hasta Trilce)...", end=" ", flush=True)
    try:
        r = scrape_pena_sin_cadenas(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Cineclub Farus...", end=" ", flush=True)
    try:
        r = scrape_farus(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Club Lucero...", end=" ", flush=True)
    try:
        r = scrape_lucero(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Cine Helios...", end=" ", flush=True)
    try:
        r = scrape_helios(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando The Cinema Club Company...", end=" ", flush=True)
    try:
        r = scrape_cinema_club(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Espacio INCAA Morón...", end=" ", flush=True)
    try:
        r = scrape_moron(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Casa de la Lectura (Cine para Lectores)...", end=" ", flush=True)
    try:
        r = scrape_lectores(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Cineclub Turdera (Instagram)...", end=" ", flush=True)
    try:
        r = scrape_turdera(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Videoclub Ichi (Instagram)...", end=" ", flush=True)
    try:
        r = scrape_ichi(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    # Caligari programa en salas de otros: va aparte y se suma al final.
    print("🎬 Scrapeando Caligari Autores...", end=" ", flush=True)
    try:
        caligari = scrape_caligari(semanas)
        print("no se pudo leer" if caligari is None else f"{len(caligari)} funciones")
    except Exception as e:
        caligari = None
        print(f"error — {e}")

    print("🎬 Scrapeando Museo Moderno...", end=" ", flush=True)
    try:
        r = scrape_moderno(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Arthaus...", end=" ", flush=True)
    try:
        r = scrape_arthaus(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando CC 25 de Mayo...", end=" ", flush=True)
    try:
        r = scrape_cc25(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Sala Lúcida...", end=" ", flush=True)
    try:
        r = scrape_sala_lucida(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    print("🎬 Scrapeando Cine Doré (Madrid)...", end=" ", flush=True)
    try:
        r = scrape_dore(semanas)
        all_screenings.extend(r)
        print(f"{len(r)} funciones")
    except Exception as e:
        print(f"error — {e}")

    async with async_playwright() as pw:
        # Scraping phase — dedicated browser context
        browser = await pw.chromium.launch(headless=True)
        ctx = await browser.new_context(user_agent=UA, locale="es-AR")
        page = await ctx.new_page()

        all_screenings.extend(lumiton_screenings)
        all_screenings.extend(cosmos_screenings)
        all_screenings.extend(gaumont_screenings)
        all_screenings.extend(cck_screenings)
        all_screenings.extend(museo_screenings)
        all_screenings.extend(ccr_screenings)

        # Lorca + comerciales: IMDb primero (semana completa), Lanación fallback (solo hoy)
        print("🎬 Scrapeando Lorca + Comerciales (IMDb → Lanación fallback)...")
        try:
            imdb_screenings = await scrape_imdb_then_lanacion(page, semanas)
            # El Lorca sale del cartel semanal que el cine sube a su Wix, que
            # es la única fuente que tiene la semana entera y la tiene bien: el
            # 28/9/2026 La Nación daba otra semana —dos películas que no estaban
            # en el cartel y horarios cambiados— y encima sólo el día de hoy.
            # El cartel es una imagen, así que se lee con OCR (tesseract, sin
            # clave ni costo) y sólo se publica si la lectura pasa todos los
            # controles. Si no, queda la transcripción a mano del mismo cartel
            # (data/lorca_manual.json) mientras su rango esté vigente, y si
            # tampoco, La Nación.
            lorca_cartel = scrape_lorca_cartel(titulos_conocidos)
            lorca_manual = [] if lorca_cartel else scrape_lorca()
            lorca = lorca_cartel or lorca_manual
            lorca_del_cine = bool(lorca)
            if lorca:
                imdb_screenings = [s for s in imdb_screenings if s.cine != "Cine Lorca"]
            all_screenings.extend(imdb_screenings)
            print(f"  ↳ total: {len(imdb_screenings)} funciones")
            if lorca:
                de_donde = "el cartel del cine" if lorca_cartel else "el archivo a mano"
                all_screenings.extend(lorca)
                print(f"  ↳ Lorca: {len(lorca)} funciones de {de_donde}")
        except Exception as e:
            print(f"error — {e}")

        salas_playwright = [
            ("Sala Lugones", lambda p: scrape_lugones(p)),
            ("Cacodelphia",  lambda p: scrape_cacodelphia(p)),
            ("Cines Ideal (Madrid)", lambda p: scrape_ideal(p, semanas)),
        ]
        if sin_proxy:
            print("🎬 Scrapeando Centro Cultural Borges... salteado (--sin-proxy)")
        else:
            salas_playwright.append(
                ("Centro Cultural Borges", lambda p: scrape_borges(p, semanas)))

        for name, fn in salas_playwright:
            print(f"🎬 Scrapeando {name}...", end=" ", flush=True)
            try:
                r = await fn(page)
                all_screenings.extend(r)
                print(f"{len(r)} funciones")
            except Exception as e:
                print(f"error — {e}")

        # El Reina Sofía se scrapeó arriba sin navegador y con el link a la
        # ficha del museo; la boletería, que tiene el link de compra de cada
        # función, sólo se puede leer con uno. Si no carga, queda la ficha.
        print("🎟️  Links de compra del Museo Reina Sofía...", end=" ", flush=True)
        try:
            linkeadas, total = await links_reina_sofia(page, all_screenings)
            print(f"{linkeadas} de {total} funciones")
        except Exception as e:
            print(f"error: {e}")

        await browser.close()

        # Enrichment phase — fresh browser context so Letterboxd doesn't see scraping history
        lb_browser = await pw.chromium.launch(headless=True)
        lb_ctx = await lb_browser.new_context(user_agent=UA)
        lb_page = await lb_ctx.new_page()

        # Ninguna bandera en los títulos, venga del cine que venga
        # (scraper.sin_banderas). Antes de todo lo que mira el título: los
        # descartes manuales, la búsqueda en TMDb y Letterboxd, y el casing,
        # que con la bandera de primera palabra dejaba "🇦🇷 la Casa".
        n_banderas = sum(limpiar_banderas(s) for s in all_screenings)
        if n_banderas:
            print(f"  ↳ {n_banderas} funciones traían banderas en el título (se sacaron)")

        # Descartes manuales ANTES del enrichment: las funciones mal scrapeadas
        # (p.ej. un programa doble en un solo título) no tienen match posible en
        # Letterboxd, así que sacarlas acá también ahorra búsquedas inútiles.
        all_screenings, n_desc = descartar_manual(all_screenings)
        if n_desc:
            print(f"  ↳ Descartadas {n_desc} funciones por manual_screenings.json")
        all_screenings, n_fest = aplicar_festivales(all_screenings)
        if n_fest:
            print(f"  ↳ Descartadas {n_fest} funciones que la sala publicó por su cuenta "
                  f"durante un festival cargado a mano (manda la guía)")

        # Para cada título único, juntamos los mejores hints disponibles desde
        # cualquier screening que lo cite (director / año / título original)
        hints: dict[str, dict] = {}
        for s in all_screenings + (caligari or []):
            h = hints.setdefault(s.title, {})
            if not h.get("director") and getattr(s, "director", ""):
                h["director"] = s.director
            if not h.get("year") and getattr(s, "year", None):
                h["year"] = s.year
            if not h.get("original") and getattr(s, "original_title", ""):
                h["original"] = s.original_title
            if not h.get("duration") and getattr(s, "duration", None):
                h["duration"] = s.duration
            # Cines que no publican director ni año: sin ficha que se destaque,
            # una probable antes que una fila vacía (letterboxd._desempatar).
            if s.cine in DESEMPATE_POR_CINE:
                h.setdefault("desempate", DESEMPATE_POR_CINE[s.cine])

        unique_titles = list(hints.keys())
        print(f"\n🔍 Enriqueciendo {len(unique_titles)} títulos con Letterboxd...")

        title_meta: dict[str, dict] = {}
        for i, title in enumerate(unique_titles, 1):
            sys.stdout.write(f"\r  [{i}/{len(unique_titles)}] {title[:50]:<50}")
            sys.stdout.flush()
            h = hints[title]
            meta = await enrich_title(
                title, lb_page, cache,
                hint_year=h.get("year"),
                hint_director=h.get("director", ""),
                hint_original=h.get("original", ""),
                hint_duration=h.get("duration"),
                desempate=h.get("desempate", ""),
            )
            title_meta[title] = meta

        print()
        # Lo que el enrichment dejó sin ficha a propósito (sin director ni año,
        # y el título solo no alcanzaba para elegir): al log, para completarlo
        # con un override si hace falta en vez de adivinar.
        from letterboxd import SIN_FICHA
        if SIN_FICHA:
            print(f"  ↳ {len(SIN_FICHA)} títulos sin director ni año quedaron sin ficha:")
            for t, motivo in SIN_FICHA.items():
                print(f"     · {t}: {motivo}")
        from letterboxd import POR_DESEMPATE
        if POR_DESEMPATE:
            print(f"  ↳ {len(POR_DESEMPATE)} títulos salieron por el desempate de su cine (revisar):")
            for t, cual in POR_DESEMPATE.items():
                print(f"     · {t}: {cual}")
        await lb_browser.close()

    def _fix_country_caps(s: str) -> str:
        """Como _fix_caps pero preserva las siglas de países (UK, USA, EEUU,
        URSS): sólo title-casea los nombres largos en mayúsculas."""
        if not s:
            return s
        out: list[str] = []
        for part in s.split(","):
            p = part.strip()
            if not p:
                continue
            if p.isupper() and len(p.replace(" ", "")) <= 4:
                out.append(p)            # sigla: se preserva en mayúsculas
            elif p.isupper():
                out.append(_title_case_es(p))
            else:
                out.append(p)
        return ", ".join(out)

    # Unificar países que las distintas fuentes escriben en inglés o español →
    # forma canónica en castellano. La clave se normaliza sin acentos ni
    # puntuación, así "Mexico"/"México"/"méxico" colapsan a una sola entrada.
    _COUNTRY_ALIASES = {
        # Estados Unidos / Reino Unido (siglas y variantes)
        "usa": "Estados Unidos", "us": "Estados Unidos", "eeuu": "Estados Unidos",
        "euu": "Estados Unidos", "unitedstates": "Estados Unidos",
        "unitedstatesofamerica": "Estados Unidos", "estadosunidos": "Estados Unidos",
        "uk": "Reino Unido", "unitedkingdom": "Reino Unido",
        "reinounido": "Reino Unido", "greatbritain": "Reino Unido",
        "granbretana": "Reino Unido", "england": "Reino Unido",
        # Europa
        "france": "Francia", "francia": "Francia",
        "germany": "Alemania", "deutschland": "Alemania", "alemania": "Alemania",
        "spain": "España", "espana": "España",
        "italy": "Italia", "italia": "Italia",
        "belgium": "Bélgica", "belgica": "Bélgica",
        "netherlands": "Países Bajos", "holland": "Países Bajos",
        "paisesbajos": "Países Bajos",
        "holandapaisesbajos": "Países Bajos",
        "portugal": "Portugal",
        "switzerland": "Suiza", "suiza": "Suiza",
        "sweden": "Suecia", "suecia": "Suecia",
        "norway": "Noruega", "noruega": "Noruega",
        "denmark": "Dinamarca", "dinamarca": "Dinamarca",
        "finland": "Finlandia", "finlandia": "Finlandia",
        "poland": "Polonia", "polonia": "Polonia",
        "austria": "Austria",
        "greece": "Grecia", "grecia": "Grecia",
        "ireland": "Irlanda", "irlanda": "Irlanda",
        "russia": "Rusia", "rusia": "Rusia", "ussr": "URSS", "urss": "URSS",
        "hungary": "Hungría", "hungria": "Hungría",
        "romania": "Rumania", "rumania": "Rumania",
        "czechrepublic": "República Checa", "czechia": "República Checa",
        "republicacheca": "República Checa",
        "czechoslovakia": "Checoslovaquia", "checoslovaquia": "Checoslovaquia",
        "turkey": "Turquía", "turquia": "Turquía",
        "iceland": "Islandia", "islandia": "Islandia",
        # América
        "canada": "Canadá",
        "mexico": "México",
        "brazil": "Brasil", "brasil": "Brasil",
        "peru": "Perú",
        "chile": "Chile", "argentina": "Argentina", "uruguay": "Uruguay",
        "arg": "Argentina",   # las fichas de cortos de Lumiton abrevian "Arg."
        "paraguay": "Paraguay", "bolivia": "Bolivia", "colombia": "Colombia",
        "venezuela": "Venezuela", "ecuador": "Ecuador", "cuba": "Cuba",
        # Asia / África / Oceanía
        "japan": "Japón", "japon": "Japón",
        "china": "China",
        "southkorea": "Corea del Sur", "korea": "Corea del Sur",
        "republicofkorea": "Corea del Sur", "coreadelsur": "Corea del Sur",
        "northkorea": "Corea del Norte",
        "india": "India",
        "iran": "Irán",
        "israel": "Israel",
        "morocco": "Marruecos", "marruecos": "Marruecos",
        "egypt": "Egipto", "egipto": "Egipto",
        "australia": "Australia",
        "newzealand": "Nueva Zelanda", "nuevazelanda": "Nueva Zelanda",
        "taiwan": "Taiwán", "taiwán": "Taiwán",
        "thailand": "Tailandia", "tailandia": "Tailandia",
        "southafrica": "Sudáfrica", "sudafrica": "Sudáfrica",
    }

    def _country_key(p: str) -> str:
        """Clave de país sin acentos, minúsculas, sólo letras."""
        p = p.lower().translate(str.maketrans("áéíóúü", "aeiouu"))
        return re.sub(r"[^a-z]", "", p)

    def _normalize_country(s: str) -> str:
        """'Usa, Uk' → 'Estados Unidos'; 'France'/'Germany' → 'Francia'/'Alemania'."""
        if not s:
            return s
        seen: list[str] = []
        for part in s.split(","):
            p = part.strip()
            if not p:
                continue
            p = _COUNTRY_ALIASES.get(_country_key(p), p)
            if p not in seen:
                seen.append(p)
        return ", ".join(seen)

    # Construir JSON final
    screenings_out = []
    for s in all_screenings + (caligari or []):
        meta = title_meta.get(s.title, {})
        scraped = s.title
        # ¿Cine devolvió todo en MAYÚSCULAS? (Cacodelphia/Arthaus)
        scraped_is_caps = scraped.isupper() if len(scraped) > 3 else False
        tmdb_es = (meta.get("title_es") or "").strip()
        tmdb_en = (meta.get("title_en") or "").strip()

        if not scraped_is_caps:
            # Cine ya nos dio el título con casing decente — respetamos.
            # El cine local SIEMPRE conoce el título local mejor que TMDb.
            display_title = scraped
        elif tmdb_es and tmdb_es.lower() != tmdb_en.lower():
            # Cine en mayúsculas y TMDb tiene una traducción al español
            # genuina (distinta del título en inglés) → usamos TMDb.
            display_title = tmdb_es
        else:
            # Cine en mayúsculas y no hay traducción confiable al español →
            # prettify el scraped a sentence-case en castellano (mantiene
            # nombres propios y stopwords correctos).
            display_title = _title_case_es(scraped)

        screenings_out.append({
            "cine":       s.cine,
            "fecha":      s.fecha,
            "hora":       s.hora,
            "title_es":   display_title,
            "title_en":   tmdb_en or display_title,
            "original_title": (meta.get("original_title") or "").strip(),
            "director":   _fix_caps(getattr(s, "director", "") or meta.get("director") or ""),
            "country":    _normalize_country(_fix_country_caps(getattr(s, "country", "") or meta.get("country") or "")),
            "year":       getattr(s, "year", None) or meta.get("year"),
            "duration":   getattr(s, "duration", None) or meta.get("duration"),
            "genre":      meta.get("genre") or "",
            "letterboxd": meta.get("url") or "",
            "ticket_url": getattr(s, "ticket_url", ""),
            "ciclo":      _fix_caps(getattr(s, "ciclo", "")),
        })
        if caligari and any(s is c for c in caligari):
            screenings_out[-1]["_caligari"] = True

    # Ordenar por fecha + hora
    def sort_key(x):
        from datetime import datetime
        try:
            d = datetime.strptime(x["fecha"], "%Y-%m-%d").date()
        except ValueError:
            from datetime import date
            d = date.max
        try:
            from datetime import datetime as dt
            h = dt.strptime(x["hora"], "%H:%M").time()
        except ValueError:
            from datetime import time
            h = time(23, 59)
        return (d, h)

    screenings_out.sort(key=sort_key)

    # Aplicar overrides manuales de Letterboxd (data/letterboxd_overrides.json)
    # para títulos donde el enrichment automático no logra encontrar la URL.
    if LB_OVERRIDES_JSON.exists():
        try:
            overrides_raw = json.loads(LB_OVERRIDES_JSON.read_text(encoding="utf-8"))
            overrides = {k.lower().strip(): v for k, v in overrides_raw.items()
                         if not k.startswith("_") and v}
            applied = 0
            for s in screenings_out:
                if s.get("letterboxd"):
                    continue
                for cand in (s.get("title_es", ""), s.get("title_en", "")):
                    norm = (cand or "").lower().strip()
                    if norm in overrides:
                        s["letterboxd"] = overrides[norm]
                        applied += 1
                        break
            if applied:
                print(f"  ↳ Letterboxd overrides aplicados a {applied} funciones")
        except Exception as e:
            print(f"  ↳ Overrides omitidos: {e}")

    # Overrides de metadata (data/metadata_overrides.json): corrigen campos que
    # el enrichment matchea mal (p.ej. dos películas con el mismo título).
    # Cada entry matchea por 'title' (case-insensitive) y opcionalmente 'cine',
    # y pisa los campos que estén presentes (director, year, country, genre,
    # duration, letterboxd, title_en, original_title, title_es, ciclo).
    # `ciclo` está en la lista porque hay cines que lo publican y lo dejan de
    # publicar en el medio de un festival: Cacodelphia marcaba sus funciones del
    # DocBuenosAires pegándole "- Doc Bsas" al título y el 19/8/2026 dejó de
    # hacerlo, así que las cuatro que le quedaban se quedaron sin ciclo y no
    # aparecían junto a las del festival.
    # 'title' matchea contra el title_es actual — o sea, contra el título MAL
    # si lo que estás corrigiendo es justamente ese. Una vez corregido el
    # entry deja de matchear, que es lo esperado.
    if METADATA_OVERRIDES_JSON.exists():
        _OVERRIDABLE = ("director", "year", "country", "genre", "duration",
                        "letterboxd", "title_en", "original_title", "title_es",
                        "ciclo")
        try:
            raw = json.loads(METADATA_OVERRIDES_JSON.read_text(encoding="utf-8"))
            entries = raw.get("overrides", []) if isinstance(raw, dict) else raw
            applied = 0
            for s in screenings_out:
                s_title = (s.get("title_es", "") or "").lower().strip()
                for ov in entries:
                    if (ov.get("title", "") or "").lower().strip() != s_title:
                        continue
                    if ov.get("cine") and ov["cine"] != s.get("cine"):
                        continue
                    changed = False
                    for f in _OVERRIDABLE:
                        if f in ov:
                            s[f] = ov[f]
                            changed = True
                    if changed:
                        applied += 1
                    break
            if applied:
                print(f"  ↳ Metadata overrides aplicados a {applied} funciones")
        except Exception as e:
            print(f"  ↳ Metadata overrides omitidos: {e}")

    # Merge con la corrida anterior para no perder funciones que el scrape de hoy
    # no capturó. Tres casos:
    #   1) Comerciales: La Nación sólo expone HOY, así que preservamos sus
    #      funciones FUTURAS ya capturadas en corridas previas.
    #   2) Eventos del CTBA (Lugones, etc.) que en su ÚLTIMO día caen del listado
    #      de "próximos" y dejan de scrapearse → preservamos las funciones de HOY
    #      que estaban antes y ahora faltan (cualquier sala).
    #   3) Los cines que se bajan por el proxy residencial (Borges y CCK):
    #      publican semanas de programación de una vez, pero Cloudflare bloquea
    #      la IP del runner y el proxy se cae por su cuenta (key vencida, sin
    #      créditos). Si la corrida trajo menos funciones que el umbral —señal
    #      de scrape fallido, no de cartelera vacía— preservamos sus funciones
    #      FUTURAS de la corrida anterior. Si el scrape anduvo, la data fresca
    #      manda y no se preserva nada viejo.
    #
    #      El CCK estaba afuera de esta red y por eso desapareció de la web en
    #      dos días: el 22/8/2026 el proxy empezó a contestar 401 y, sin cache,
    #      cada corrida se llevaba puestas las funciones futuras; sólo sobrevivían
    #      las de HOY (caso 2). El Borges, con la misma falla el mismo día, siguió
    #      publicando. Umbral 1 —y no 3 como el Borges— porque el CCK sano puede
    #      tener pocas funciones a la vista (proyecta viernes a domingo): sólo el
    #      cero es inequívocamente una falla.
    COMMERCIAL_PREFIXES = ('Cinemark', 'Hoyts', 'Cinépolis', 'Cinepolis', 'Showcase', 'Multiplex', 'Cines Pixel')
    #      Bellas Artes entra en la misma red: el museo y Amigos están los dos
    #      detrás de Cloudflare y el 28/8/2026 el scrape del runner volvió con
    #      CERO funciones (desde casa, 11) — sólo sobrevivieron las de HOY por
    #      el caso 2, así que la sala perdió todo el ciclo de septiembre.
    #      Los dos de Madrid también: yelmocines.es está detrás de Cloudflare y
    #      desde el runner puede no abrir, y el Doré depende de dos sitios.
    #      El Museo Moderno, por lo mismo que el Bellas Artes: una sola web
    #      (la agenda del museo) y ciclos cortos de dos o tres funciones. Si
    #      un día no contesta, sin caché se pierde el ciclo entero.
    #      La Sala Lugones: el 15/11/2026 el runner no pudo leer ninguna página
    #      de ciclo del CTBA. Ahora su scraper no publica nada de un ciclo que
    #      no pudo leer (antes publicaba el nombre del ciclo como película), así
    #      que un día así trae dos o tres estrenos contra las ~50 funciones de
    #      siempre: con menos de 10, se mantienen las de la corrida anterior.
    CINES_CON_CACHE = {'Centro Cultural Borges': 3, 'CCK': 1, 'Bellas Artes': 1,
                       'Museo Moderno': 1, 'Sala Lugones': 10,
                       'Cine Doré': 1, 'Cines Ideal': 1,
                       'Cineteca Madrid': 1, 'Cines Princesa': 1,
                       'Renoir Plaza de España': 1, 'Renoir Retiro': 1,
                       'Golem Madrid': 1, 'Embajadores Glorieta': 1,
                       'Embajadores Ercilla': 1, 'Artistic Metropol': 1,
                       'Cine Estudio': 1, 'Cines Callao': 1,
                       'Museo Reina Sofía': 1, 'Sala Equis': 1}   # cine → mínimo sano

    # Cuánto trajo cada cine ANTES del merge, o sea de la fuente, hoy. Después
    # del merge no se puede distinguir: un cine que no se pudo scrapear y quedó
    # publicando el caché de ayer se ve igual que uno que anduvo bien. Cuantos
    # más cines entran a CINES_CON_CACHE, más gente hay en esa situación: el
    # Borges estuvo cuatro días caído mostrando ~15 funciones sin que ninguna
    # auditoría lo nombrara.
    from collections import Counter as _Counter
    # Lo de Caligari no lo trajo la sala: no cuenta acá ni en el merge.
    caligari_out = [s for s in screenings_out if s.pop("_caligari", False)]
    screenings_out = [s for s in screenings_out if not any(s is c for c in caligari_out)]
    scrapeadas_hoy = _Counter(s["cine"] for s in screenings_out)

    if CARTELERA_JSON.exists():
        try:
            from datetime import date
            prev_data = json.loads(CARTELERA_JSON.read_text(encoding="utf-8"))
            # La corrida anterior de Madrid vive en su propio archivo.
            if CARTELERA_MADRID_JSON.exists():
                prev_data.setdefault("screenings", []).extend(json.loads(
                    CARTELERA_MADRID_JSON.read_text(encoding="utf-8")
                ).get("screenings", []))
            today_str = date.today().isoformat()

            def _key(s):
                return (s["cine"], s.get("title_es", ""), s.get("fecha", ""), s.get("hora", ""))

            # "Hoy" en Madrid: el pase de la noche de Buenos Aires ya es el día
            # siguiente allá, y preservar las funciones de "hoy" en UTC
            # revivía las de ayer.
            hoy_md = hoy_madrid().isoformat()

            def _hoy(s):
                return hoy_md if s.get("cine") in CINES_MADRID else today_str

            # Cines detrás del proxy cuyo scrape se cayó hoy: los que trajeron
            # menos funciones que su mínimo sano (el Borges sano trae 15-20).
            cache_caidos = {
                cine for cine, minimo in CINES_CON_CACHE.items()
                if sum(1 for s in screenings_out if s.get("cine") == cine) < minimo
            }

            # De dónde saca los links CADA cine en la corrida de hoy. Sirve para
            # no revivir funciones que dejó un scraper que ya no existe: cuando
            # el sitio de un cine se muda (o cambia de ruta), sus funciones
            # viejas apuntan a un host que el scraper de hoy ya no produce.
            # Pasó con Cosmos: el sitio se mudó a cosmos.uba.ar y las 160
            # funciones basura de la corrida anterior —una película con los
            # horarios de todas las demás— volvían por acá, corrida tras
            # corrida, encima de las 32 buenas. Sin este filtro, un día de data
            # mala se vuelve inmortal hasta la medianoche: el scraper arreglado
            # no alcanza para limpiarla.
            def _host(s):
                return urlparse(s.get("ticket_url") or "").netloc.lower()

            hosts_hoy: dict = {}
            for s in screenings_out:
                hosts_hoy.setdefault(s.get("cine", ""), set()).add(_host(s))

            existing_keys = {_key(s) for s in screenings_out}
            # (cine, película, fecha) que la corrida de hoy sí trajo. Un cine no
            # publica dos juegos de horarios para la misma película el mismo
            # día: si el scrape fresco la tiene, sus horarios son LOS horarios,
            # y los de la corrida anterior son una versión vieja de la misma
            # función, no una función que se cayó del listado.
            frescas_titulo = {(s["cine"], s.get("title_es", ""), s.get("fecha", ""))
                              for s in screenings_out}
            restored_comm = restored_today = restored_cache = 0
            descartadas_host = descartadas_horario = descartadas_lorca = 0
            for s in prev_data.get("screenings", []):
                f = s.get("fecha", "")
                hoy = _hoy(s)
                is_comm = any(s.get("cine", "").startswith(p) for p in COMMERCIAL_PREFIXES)
                is_cache = s.get("cine") in cache_caidos
                keep = ((is_comm and f > today_str)
                        or (f == hoy)
                        or (is_cache and f > hoy))
                if not keep or _key(s) in existing_keys:
                    continue
                # El cine trajo funciones hoy pero desde otro origen: la vieja
                # es de un scraper anterior, no una que se cayó del listado.
                hosts = hosts_hoy.get(s.get("cine", ""))
                if hosts and _host(s) not in hosts:
                    descartadas_host += 1
                    continue
                # El Lorca, cuando sale de su cartel o del archivo a mano, trae
                # la grilla entera del día, con las funciones que ya empezaron:
                # lo que quedó de la corrida anterior es de La Nación o de la
                # semana pasada. Como las dos fuentes dan el mismo link, el
                # filtro de hosts no lo ve, y si el cartel del 22/10/2026 se
                # hubiera leído, el Digger de la grilla vieja (13:45 y 22:00)
                # habría vuelto igual por acá al lado de Los otros.
                if lorca_del_cine and s.get("cine") == "Cine Lorca":
                    descartadas_lorca += 1
                    continue
                # Misma película, mismo día, otro horario: la de hoy manda.
                # El 3/9/2026 el Lorca estrenó su semana nueva y La Nación
                # tardó en actualizar "La invitación": la corrida de las 22:10
                # de Buenos Aires se llevó los horarios de la semana anterior
                # (15:40 y 22:50) y, como la preservación de HOY no miraba si
                # el scrape fresco ya traía la película, los 20:05 correctos se
                # sumaban al lado de los viejos en vez de reemplazarlos. Una
                # fuente que se corrige a sí misma no tenía forma de corregirnos.
                if (s.get("cine", ""), s.get("title_es", ""), f) in frescas_titulo:
                    descartadas_horario += 1
                    continue
                screenings_out.append(s)
                existing_keys.add(_key(s))
                if f == hoy:
                    restored_today += 1
                elif is_cache:
                    restored_cache += 1
                else:
                    restored_comm += 1
            if descartadas_host:
                print(f"  ↳ Merge: {descartadas_host} funciones viejas descartadas "
                      f"(apuntaban a un sitio que su cine ya no usa)")
            if descartadas_horario:
                print(f"  ↳ Merge: {descartadas_horario} horarios viejos descartados "
                      f"(el cine publicó otro horario para la misma función)")
            if descartadas_lorca:
                print(f"  ↳ Merge: {descartadas_lorca} funciones viejas del Lorca descartadas "
                      f"(hoy salió de su cartel)")
            if restored_comm or restored_today or restored_cache:
                screenings_out.sort(key=sort_key)
                caidos = ", ".join(sorted(cache_caidos)) or "—"
                print(f"  ↳ Merge: +{restored_comm} comerciales futuras, "
                      f"+{restored_cache} futuras de caché ({caidos}), "
                      f"+{restored_today} funciones de hoy preservadas")
        except Exception as e:
            print(f"  ↳ Merge omitido: {e}")

    # Y las banderas otra vez, sobre la lista final: también las reciben las
    # funciones que el merge revivió de la corrida anterior y lo que haya
    # escrito un override a mano. Antes del dedupe, que compara títulos.
    for s in screenings_out:
        limpiar_banderas(s)

    # Si el Lorca salió de La Nación, se contrasta con lo que sí se leyó de su
    # cartel. Va sobre la lista final porque el merge revive las funciones de
    # hoy de la corrida anterior, que también eran de La Nación.
    if not lorca_del_cine:
        from scraper import contrastar_lorca_con_cartel
        screenings_out, n_lorca = contrastar_lorca_con_cartel(screenings_out)
        if n_lorca:
            print(f"  ↳ Lorca: {n_lorca} funciones de La Nación descartadas "
                  f"(el cartel no las confirma)")

    # Caligari, sobre la lista final. Si hoy no se pudo leer su página, valen
    # sus funciones de la corrida anterior.
    if caligari is None and CARTELERA_JSON.exists():
        from datetime import date
        from scraper import CALIGARI_CICLO
        caligari_out = [s for s in json.loads(CARTELERA_JSON.read_text(encoding="utf-8")).get("screenings", [])
                        if (s.get("ciclo") or "").startswith(CALIGARI_CICLO)
                        and s.get("fecha", "") >= date.today().isoformat()]
    n_marcadas, n_sumadas = sumar_caligari(screenings_out, caligari_out)
    if n_marcadas or n_sumadas:
        screenings_out.sort(key=sort_key)
        print(f"  ↳ Caligari: {n_marcadas} funciones marcadas en su sala, {n_sumadas} agregadas")

    # Un festival de Buenos Aires, en la web, es una búsqueda por el nombre
    # literal de su ciclo: acá las salas que lo escriben distinto pasan a
    # escribirlo igual (data/festivales.json). Va sobre la lista final para
    # que también lo reciban las funciones preservadas de corridas anteriores.
    from scraper import unificar_ciclos_festivales
    de_buenos_aires = [s for s in screenings_out if s["cine"] not in CINES_MADRID]
    _, n_ciclos = unificar_ciclos_festivales(de_buenos_aires)
    if n_ciclos:
        print(f"  ↳ {n_ciclos} funciones con el ciclo de su festival unificado")

    # Una sola ficha por película: las funciones que comparten Letterboxd
    # muestran el mismo título, director, país, año y duración, lo que diga la
    # mayoría. Por ciudad, y antes del dedupe, que así también reconoce como
    # repetida una función que dos fuentes titularon distinto.
    from scraper import unificar_fichas
    n_fichas = unificar_fichas(de_buenos_aires)
    n_fichas += unificar_fichas([s for s in screenings_out if s["cine"] in CINES_MADRID])
    if n_fichas:
        print(f"  ↳ {n_fichas} funciones con la ficha de su película unificada")

    # Una misma película no se da dos veces en la misma sala a la misma hora: si
    # aparece repetida es que dos fuentes trajeron la misma función. Pasa cuando
    # una función manual reemplaza a una scrapeada (manual_screenings.json) y el
    # cine después corrige su propio listado: la regla de `descartar` deja de
    # matchear y quedan las dos. Nos quedamos con la primera, que es la manual —
    # scrape_manual corre antes que todos los scrapers.
    #
    # El título se compara normalizado y alcanza con que uno contenga al otro
    # (scraper.misma_pelicula): "La perra" de la guía de FIC.UBA contra
    # "La Perra" del CTBA.
    #
    # La manual gana en la ficha, pero si sólo tenía un link genérico (la
    # página de proyecciones del Doré, cargada a mano antes de que abriera la
    # venta) y la repetida trae el de compra, se lo pasa a todas las de esa
    # sesión: en un programa doble es la misma entrada.
    from scraper import DORE_PROYECCIONES
    links_genericos = {"", DORE_PROYECCIONES}
    vistas: dict[tuple, list[tuple[str, dict]]] = {}
    unicas = []
    for s in screenings_out:
        slot = (s["cine"], s.get("fecha", ""), s.get("hora", ""))
        titulo = titulo_norm(s.get("title_es", ""))
        previas = vistas.setdefault(slot, [])
        if any(misma_pelicula(titulo, p) for p, _ in previas):
            link = s.get("ticket_url") or ""
            if link not in links_genericos:
                for _, kept in previas:
                    if (kept.get("ticket_url") or "") in links_genericos:
                        kept["ticket_url"] = link
            continue
        previas.append((titulo, s))
        unicas.append(s)
    if len(unicas) != len(screenings_out):
        print(f"  ↳ {len(screenings_out) - len(unicas)} funciones duplicadas descartadas")
        screenings_out = unicas

    # El portero: lo que es seguro que no es una película no se publica. El
    # 15/11/2026 la Sala Lugones salió a la web con "Homenaje a John Huston"
    # como película, al lado de las películas del homenaje: el scraper no pudo
    # leer el programa y puso el nombre del ciclo donde va el título. Eso se
    # arregló en su scraper, pero la misma falla le puede pasar a cualquier
    # otra sala, y de acá sale también lo que se postea en las stories. Mejor
    # una fila menos que un ciclo en el lugar de una película.
    #
    # Frena sólo dos cosas, las dos seguras: un título que es el nombre de un
    # ciclo que esa sala tiene (o tenía en la corrida anterior) con otras
    # películas, y un título que es el nombre de un festival del registro. Lo
    # cargado a mano no se toca. Las reglas están en categorias.py, que es el
    # mismo reglamento que usa la auditoría; lo retenido va al JSON (clave
    # `retenidas`) para que la auditoría lo cuente y alguien mire el scraper.
    retenidas: list = []
    portero_dice = ""
    try:
        from categorias import portero, clave_a_mano
        from scraper import _load_manual, _cargar_festivales
        previas: list = []
        for anterior in (CARTELERA_JSON, CARTELERA_MADRID_JSON):
            if anterior.exists():
                previas.extend(json.loads(anterior.read_text(encoding="utf-8")).get("screenings", []))
        screenings_out, retenidas = portero(
            screenings_out, previas, _cargar_festivales(),
            a_mano={clave_a_mano(m) for m in _load_manual().get("screenings", [])},
            sin_registro=CINES_MADRID)
        for r in retenidas:
            print(f"  ↳ Portero: no se publica {r['cine']}, {r.get('fecha')} {r.get('hora')}: {r['motivo']}")
    except Exception as e:
        # Sin portero se publica como siempre; la auditoría avisa que no corrió.
        portero_dice = f"{type(e).__name__}: {e}"
        print(f"  ↳ Portero omitido: {portero_dice}")

    # Procedencia por cine: cuántas salieron de la fuente hoy contra cuántas se
    # publican. Si un cine publica 15 y scrapeó 0, está viviendo del caché o de
    # un override y su fuente está caída, aunque la grilla se vea llena.
    # scraper.FUENTES_CAIDAS agrega el motivo cuando el scraper lo sabe.
    from scraper import FUENTES_CAIDAS
    publicadas = _Counter(s["cine"] for s in screenings_out)
    fuentes = {}
    for cine in sorted(set(publicadas) | set(scrapeadas_hoy) | set(FUENTES_CAIDAS)):
        entrada = {"scrapeadas": scrapeadas_hoy.get(cine, 0),
                   "publicadas": publicadas.get(cine, 0)}
        if cine in FUENTES_CAIDAS:
            entrada["fuente_caida"] = FUENTES_CAIDAS[cine]
        fuentes[cine] = entrada

    en_soporte = [c for c, f in fuentes.items()
                  if f["publicadas"] and not f["scrapeadas"]]
    if en_soporte:
        print(f"  ↳ Publicando sin fuente viva: {', '.join(en_soporte)} "
              f"(caché u override; la fuente no contestó hoy)")

    # Un archivo por ciudad, con el mismo formato. Buenos Aires queda igual que
    # siempre; Madrid sale con sus propias fuentes.
    updated = datetime.now().isoformat(timespec="seconds")
    for destino, de_madrid in ((CARTELERA_JSON, False), (CARTELERA_MADRID_JSON, True)):
        output = {
            "updated": updated,
            "fuentes": {c: f for c, f in fuentes.items() if (c in CINES_MADRID) == de_madrid},
            # Lo que el portero no dejó publicar (no lo lee la web, lo lee la
            # auditoría). `portero` sólo aparece si no pudo correr.
            "retenidas": [r for r in retenidas if (r["cine"] in CINES_MADRID) == de_madrid],
            "screenings": [s for s in screenings_out if (s["cine"] in CINES_MADRID) == de_madrid],
        }
        if portero_dice:
            output["portero"] = portero_dice
        destino.write_text(
            json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"\n✅ {len(output['screenings'])} funciones guardadas en {destino}")
    gasto = resumen_proxy()
    if gasto:
        print(f"💳 {gasto}")


def start_server(port: int = 8080) -> None:
    """Levanta un servidor HTTP estático sirviendo todo el directorio del proyecto."""
    os.chdir(HERE)

    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass  # silenciar logs

        def end_headers(self):
            # Permitir que el HTML cargue el JSON desde data/
            self.send_header("Access-Control-Allow-Origin", "*")
            super().end_headers()

    with http.server.HTTPServer(("", port), Handler) as httpd:
        print(f"🌐 Servidor corriendo en http://localhost:{port}")
        print(f"   Abrí http://localhost:{port}/web/index.html")
        httpd.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scraper de cines de arte — Buenos Aires")
    parser.add_argument("--serve", action="store_true", help="Levantar servidor web después de scrapear")
    parser.add_argument("--semanas", type=int, default=9, help="Semanas de anticipación (default: 9 ≈ 2 meses)")
    parser.add_argument("--only-serve", action="store_true", help="Solo servidor, sin scrapear")
    parser.add_argument("--sin-proxy", action="store_true",
                        help="Saltear los cines que se bajan por el proxy pago (CCK, Borges)")
    args = parser.parse_args()

    if not args.only_serve:
        asyncio.run(run_scraper(semanas=args.semanas, sin_proxy=args.sin_proxy))

    if args.serve or args.only_serve:
        start_server()
