#!/usr/bin/env python3
"""
Test local del scraper del Bellas Artes, sin red:

    python3 test_bellasartes.py

La falla que arregla: la agenda del museo (bellasartes.gob.ar) y la grilla de
Amigos están detrás de Cloudflare, y cuando no contestaban scrape_bellasartes
devolvía lo que hubiera sin decir nada. El 29/11/2026 la sala quedó en cero y
no había forma de saber si era el fin del Panorama del Cine Griego (lo era:
la última función fue el 28/11) o un bloqueo (también: desde Madrid la agenda
del museo contesta 403 con el challenge). Ahora lo que no se pudo leer queda
en FUENTES_CAIDAS con el motivo, y la auditoría lo muestra.

Los fixtures son la grilla de amigosdelbellasartes.org.ar/cine/ y los productos
de la categoría "Bellas Artes Cine" de su tienda, del 1/12/2026.
"""
import json
import urllib.error
from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup

import scraper

FIXTURES = Path(__file__).parent / "tests" / "fixtures"
BA = "Bellas Artes"
GRILLA = (FIXTURES / "ba_amigos_cine_griego.html").read_text(encoding="utf-8")
PRODUCTOS = (FIXTURES / "ba_amigos_productos_griego.json").read_bytes()
CHALLENGE = ('<!DOCTYPE html><html><head><title>Just a moment...</title></head>'
             '<body><div id="challenge-platform"></div></body></html>')
AGENDA_SIN_CINE = ('<html><body><article class="card"><span class="badge">Visita guiada'
                   '</span><a href="/agenda/evento/visita">Visita</a></article></body></html>')


class _Hoy(date):
    hoy = (2026, 11, 20)

    @classmethod
    def today(cls):
        return cls(*cls.hoy)


def _403(url):
    raise urllib.error.HTTPError(url, 403, "Forbidden", None, None)


def con(agenda, grilla=lambda url: BeautifulSoup(GRILLA, "html.parser")):
    """scrape_bellasartes con la agenda del museo y la grilla de Amigos dadas."""
    def fetch_html(url):
        if url.startswith(scraper.BA_BASE):
            return agenda(url)
        assert url == f"{scraper.BA_AMIGOS}/cine/", url
        return grilla(url)
    scraper.FUENTES_CAIDAS.clear()
    scraper.fetch_html = fetch_html
    return scraper.scrape_bellasartes()


_date, _html, _bytes = scraper.date, scraper.fetch_html, scraper.fetch_bytes
scraper.date = _Hoy
scraper.fetch_bytes = lambda url, *a, **k: PRODUCTOS
try:
    # --- Agenda del museo bloqueada: sale la grilla de Amigos, avisando --------
    r = con(_403)
    assert [(s.fecha, s.hora, s.title, s.director, s.year, s.ciclo) for s in r] == [
        ("2026-11-21", "18:00", "Smyrna (ΣΜΥΡΝΗ ΜΟΥ ΑΓΑΠΗΜΕΝΗ)", "Grigoris Karantinakis", 2022,
         "Panorama del Cine Griego"),
        ("2026-11-27", "18:00", "Dignity (ΜΕ ΑΞΙΟΠΡΕΠΕΙΑ)", "Dimitris Katsimiris", 2022,
         "Panorama del Cine Griego"),
        ("2026-11-28", "18:00", "Stelios", "Yorgos Tsemberopoulos", 2024,
         "Panorama del Cine Griego"),
    ], r
    assert scraper.FUENTES_CAIDAS.get(BA) == "la agenda del museo no contestó (HTTP 403)", \
        scraper.FUENTES_CAIDAS
    print("✓ agenda con 403: las tres funciones de la grilla de Amigos, y el motivo anotado")

    # El challenge también puede venir con 200.
    con(lambda url: BeautifulSoup(CHALLENGE, "html.parser"))
    assert "challenge de Cloudflare" in scraper.FUENTES_CAIDAS.get(BA, ""), scraper.FUENTES_CAIDAS
    print("✓ el challenge con 200 cuenta como agenda sin leer")

    # Hoy (1/12): el ciclo terminó el 28/11. Cero, pero no mudo.
    _Hoy.hoy = (2026, 12, 1)
    assert con(_403) == []
    assert "agenda del museo" in scraper.FUENTES_CAIDAS.get(BA, "")
    print("✓ 1/12: cero funciones (el ciclo terminó) y el log dice que la agenda no se pudo ver")

    # Las dos caídas: los dos motivos.
    def _timeout(url):
        raise TimeoutError("timed out")
    assert con(_403, grilla=_timeout) == []
    assert scraper.FUENTES_CAIDAS.get(BA) == (
        "la agenda del museo no contestó (HTTP 403); "
        "la grilla de Amigos no contestó (TimeoutError)"), scraper.FUENTES_CAIDAS
    print("✓ si tampoco contesta Amigos, quedan los dos motivos")

    # Con la agenda leída (aunque no tenga cine) no hay nada que avisar.
    assert con(lambda url: BeautifulSoup(AGENDA_SIN_CINE, "html.parser")) == []
    assert BA not in scraper.FUENTES_CAIDAS, scraper.FUENTES_CAIDAS
    print("✓ agenda leída y sin cine: un mes sin funciones, no una fuente caída")
finally:
    scraper.date, scraper.fetch_html, scraper.fetch_bytes = _date, _html, _bytes
    scraper.FUENTES_CAIDAS.clear()

print("\nTodo OK")
