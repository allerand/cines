#!/usr/bin/env python3
"""
Test local del scraper de la Biblioteca Nacional (bn.gov.ar), sin red:

    python3 test_bn.py

Dos fallas que arregla:

- Un evento que ES una película no tiene bloque de programación: "Un cine en
  concreto" (10/12/2026) trae la fecha y la hora sólo en la cabecera y la
  bajada dice "Proyección del documental de Luz Ruciello.". El parser de ciclos
  no veía nada y la función no salía. Entre junio y noviembre de 2026 se
  perdieron así seis documentales más (Paseos con Borges, Ensayo sobre la
  vejez, Desobediente...).
- Si la agenda no contestaba, scrape_bn devolvía [] sin decir nada: el 29 y el
  30/11/2026 la BN quedó en cero cuatro corridas seguidas, sin una línea en el
  log, con La Nave de los Sueños publicada para el 1 y el 15/12.

Los fixtures son las páginas del 30/11/2026, recortadas a la cabecera y el
cuerpo del evento (y la agenda, al listado).
"""
from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup

import scraper
from scraper import _bn_event_range, _bn_parse_event

FIXTURES = Path(__file__).parent / "tests" / "fixtures"
BN = "Biblioteca Nacional"
URL_NAVE = "https://www.bn.gov.ar/agenda-cultural/la-nave-de-los-suenos-30"
URL_CINE = "https://www.bn.gov.ar/agenda-cultural/un-cine-en-concreto"


def sopa(nombre: str) -> BeautifulSoup:
    return BeautifulSoup((FIXTURES / nombre).read_text(encoding="utf-8"), "html.parser")


def fila(s):
    return (s.fecha, s.hora, s.title, s.director, s.ciclo)


class _Hoy(date):
    hoy = (2026, 11, 30)

    @classmethod
    def today(cls):
        return cls(*cls.hoy)


_date, _fetch = scraper.date, scraper.fetch_html
scraper.date = _Hoy
try:
    # --- El rango de la cabecera, con el día de un dígito ---------------------
    assert _bn_event_range(sopa("bn_la_nave_30.html")) == (date(2026, 12, 1), date(2026, 12, 15))
    print("✓ rango: ' 1/12/26 - 15/12/26' entra entero (antes sólo el 15/12)")

    # --- El ciclo: sigue igual ------------------------------------------------
    nave = _bn_parse_event(sopa("bn_la_nave_30.html"), "La Nave de los Sueños", URL_NAVE)
    assert [fila(s) for s in nave] == [
        ("2026-12-01", "18:30", "Revenke", "Leandro Sánchez", "La Nave de los Sueños"),
        ("2026-12-15", "18:30", "La muerte es algo que les sucede a los demás",
         "Ana García Blaya", "La Nave de los Sueños"),
    ], nave
    print("✓ La Nave de los Sueños: las dos funciones de diciembre")

    # --- Un evento que es una película ------------------------------------------
    cine = _bn_parse_event(sopa("bn_un_cine_en_concreto.html"), "Un cine en concreto", URL_CINE)
    assert [fila(s) for s in cine] == [
        ("2026-12-10", "18:30", "Un cine en concreto", "Luz Ruciello", "")], cine
    assert cine[0].ticket_url == URL_CINE and cine[0].cine == BN
    print("✓ Un cine en concreto: la película de la cabecera, 10/12 a las 18:30 (no el 18:00 del final)")

    _Hoy.hoy = (2026, 9, 1)
    paseos = _bn_parse_event(sopa("bn_paseos_con_borges.html"), "Paseos con Borges", "u")
    assert [fila(s) for s in paseos] == [
        ("2026-09-25", "18:30", "Paseos con Borges", "Adolfo García Videla", "")], paseos
    vejez = _bn_parse_event(sopa("bn_ensayo_sobre_la_vejez.html"), "Ensayo sobre la vejez", "u")
    assert [fila(s) for s in vejez] == [
        ("2026-09-07", "18:00", "Ensayo sobre la vejez",
         "Valeria Sampedro y Daniel Raichijk", "")], vejez
    print("✓ el director se corta donde termina el nombre ('… en el marco de', '. Participa:')")

    # Sin director o con dos películas, el título del evento no es una película.
    _Hoy.hoy = (2026, 8, 1)
    assert _bn_parse_event(sopa("bn_lola_brikman.html"), "x", "u") == []
    _Hoy.hoy = (2026, 10, 1)
    assert _bn_parse_event(sopa("bn_esteticas_dos_peliculas.html"), "x", "u") == []
    print("✓ 'documental sobre la vida de…' y 'proyección de dos películas' quedan afuera")

    _Hoy.hoy = (2026, 12, 11)
    assert _bn_parse_event(sopa("bn_un_cine_en_concreto.html"), "x", URL_CINE) == []
    print("✓ lo que ya pasó no sale")

    # --- scrape_bn: la agenda y los avisos -------------------------------------
    _Hoy.hoy = (2026, 11, 30)
    paginas = {
        scraper.BN_INDEX: "bn_agenda_cine.html",
        URL_NAVE: "bn_la_nave_30.html",
        URL_CINE: "bn_un_cine_en_concreto.html",
    }
    scraper.FUENTES_CAIDAS.clear()
    scraper.fetch_html = lambda url: sopa(paginas[url])
    r = scraper.scrape_bn()
    assert sorted((s.fecha, s.title) for s in r) == [
        ("2026-12-01", "Revenke"), ("2026-12-10", "Un cine en concreto"),
        ("2026-12-15", "La muerte es algo que les sucede a los demás")], r
    assert BN not in scraper.FUENTES_CAIDAS
    print("✓ scrape_bn: los dos eventos de la agenda, tres funciones")

    scraper.fetch_html = lambda url: sopa("bn_agenda_vacia.html")
    assert scraper.scrape_bn() == [] and BN not in scraper.FUENTES_CAIDAS
    print("✓ 'No se encontraron resultados' es un mes sin cine, no una fuente caída")

    def _caida(url):
        raise TimeoutError("timed out")
    for fetch, pista in (
            (_caida, "no contestó"),
            (lambda url: BeautifulSoup("<html><title>Just a moment...</title></html>",
                                       "html.parser"), "no trae ni eventos"),
            (lambda url: sopa(paginas[scraper.BN_INDEX]) if url == scraper.BN_INDEX
             else _caida(url), "no se pudo leer 2 de 2")):
        scraper.FUENTES_CAIDAS.clear()
        scraper.fetch_html = fetch
        assert scraper.scrape_bn() == []
        assert pista in scraper.FUENTES_CAIDAS.get(BN, ""), (pista, scraper.FUENTES_CAIDAS)
    print("✓ si la agenda o los eventos no contestan, avisa a la auditoría")
finally:
    scraper.date, scraper.fetch_html = _date, _fetch
    scraper.FUENTES_CAIDAS.clear()

print("\nTodo OK")
