#!/usr/bin/env python3
"""
Test local de Arthaus en diciembre de 2026, sin red:

    python3 test_arthaus_agenda.py

El 30/11/2026 la sala quedó en cero sin un solo error en el log: /cine/ seguía
mostrando noviembre (su última edición era del 17/11) y las funciones de
diciembre ya estaban publicadas como eventos de la agenda, que el scraper no
leía. Esa misma noche /cine/ empezó a cargar diciembre con la fecha ARRIBA del
título, y leído con las fichas de siempre Pedro en el país salía el sábado 5
—el día de la película siguiente— con "CORTOS III" como ciclo.

El fixture es la respuesta real de la API de eventos de WordPress del 30/11,
recortada a trece eventos: los tres de cine de diciembre, uno de escénicas, la
Noche de los Museos (que lleva todas las categorías), una fiesta que cayó en la
categoría Cine y algunos de cine de meses anteriores con formatos viejos.
"""
import json
from datetime import date, timedelta
from pathlib import Path

from bs4 import BeautifulSoup

import scraper
from scraper import (Screening, _arthaus_eventos, _arthaus_fechas, _arthaus_programa,
                     _arthaus_unir, _inner_text, _parse_arthaus_evento)

AGENDA = json.loads((Path(__file__).parent / "tests" / "fixtures"
                     / "arthaus_agenda_2026-11-30.json").read_text(encoding="utf-8"))
HOY = date(2026, 12, 1)
CORTE = HOY + timedelta(weeks=9)
AT = "https://www.alternativateatral.com/"


def evento(titulo: str) -> dict:
    [ev] = [e for e in AGENDA if e["title"]["rendered"].startswith(titulo)]
    return ev


def filas(screenings) -> list[tuple]:
    return [(s.fecha, s.hora, s.title, s.director, s.ciclo) for s in screenings]


# --- La línea de fechas ---------------------------------------------------------
# La hora va una sola vez al final y vale para todos los días de la línea.
NOV, DIC = date(2026, 11, 1), date(2026, 12, 31)
assert _arthaus_fechas("Jueves 19 y 26 de noviembre, domingo 29 de noviembre, 20 H", NOV, DIC) == [
    ("2026-11-19", "20:00"), ("2026-11-26", "20:00"), ("2026-11-29", "20:00")]
assert _arthaus_fechas("domingo 6, jueves 10 y 17 de diciembre · 20 H", NOV, DIC) == [
    ("2026-12-06", "20:00"), ("2026-12-10", "20:00"), ("2026-12-17", "20:00")]
assert _arthaus_fechas("Viernes 20, sábado 21 y domingo 22 de noviembre – 20 H", NOV, DIC) == [
    ("2026-11-20", "20:00"), ("2026-11-21", "20:00"), ("2026-11-22", "20:00")]
assert _arthaus_fechas("domingo 8 de noviembre, 19.30 H / sábado 21 de noviembre, 20 H", NOV, DIC) == [
    ("2026-11-08", "19:30"), ("2026-11-21", "20:00")]
assert _arthaus_fechas("viernes 4.12 · 21:30 H", NOV, DIC) == [("2026-12-04", "21:30")]
assert _arthaus_fechas("Sábado 5/12 - 21 H", NOV, DIC) == [("2026-12-05", "21:00")]
print("✓ una línea con varios días y una sola hora da todas sus funciones")

# Lo que no es una función no da fechas: la cabecera sin hora, la hora sola de
# una jornada, un año en una sinopsis, "desde las 19 H".
for no in ["sábado 19 y domingo 20 de diciembre", "19.30 H –", "20.45 H – RAMÓN VÁZQUEZ",
           "En 1955, John William Cooke", "Sábado 14 de noviembre · desde las 19 H",
           "17/7 Los carpinchos + Anina 19 H"]:
    assert _arthaus_fechas(no, NOV, DIC) == [], no
print("✓ una cabecera sin hora o una hora suelta no son fechas de función")

# El año: el de hoy o el que viene, y con un evento, a partir de cuándo se publicó.
assert _arthaus_fechas("jueves 3 de enero 20 H", date(2026, 12, 20), date(2027, 2, 1)) == [
    ("2027-01-03", "20:00")]
assert _arthaus_fechas("domingo 6 de diciembre · 20 H", HOY, CORTE, ancla=date(2025, 11, 30)) == []
print("✓ un evento del año pasado no vuelve como si fuera de este año")


# --- La agenda del 30/11 ----------------------------------------------------------
agenda = sorted(_arthaus_eventos(AGENDA, HOY, CORTE), key=lambda s: (s.fecha, s.hora))
SEMANA, CRISIS = "SEMANA DEL CINE LATINOAMERICANO", "2001: ODISEA DE LA CRISIS"
assert filas(agenda) == [
    ("2026-12-04", "20:00", "CORTOS III: Distopías", "", SEMANA),
    ("2026-12-04", "21:30", "PEDRO EN EL PAÍS", "María Alché y Benjamín Naishtat", SEMANA),
    ("2026-12-05", "21:00", "LOS DÍAS LIBRES", "Lucila Mariani", SEMANA),
    ("2026-12-06", "20:00", "RECEN POR MÍ: LA HISTORIA DE FRANCISCO", "Facundo Bartucci", ""),
    ("2026-12-10", "20:00", "RECEN POR MÍ: LA HISTORIA DE FRANCISCO", "Facundo Bartucci", ""),
    ("2026-12-17", "20:00", "RECEN POR MÍ: LA HISTORIA DE FRANCISCO", "Facundo Bartucci", ""),
    ("2026-12-19", "20:00", "LOS CHICOS Y LA CALLE", "", CRISIS),
    ("2026-12-20", "20:00", "DICIEMBRE", "", CRISIS),
], filas(agenda)
assert [s.ticket_url for s in agenda] == [
    AT + "obra104556-semana-del-cine-latinoamericano-cortos-iii", AT + "obra104507-pedro-en-el-pais",
    AT + "obra104508-los-dias-libres"] + [AT + "obra103692-recen-por-mi-la-historia-de-francisco"] * 3 + [
    AT + "obra104732-los-chicos-y-la-calle", AT + "obra101975-diciembre"], agenda
assert {s.cine for s in agenda} == {"Arthaus"}
print("✓ las ocho funciones de diciembre de la agenda, cada una con su película, su hora y su link")
print("✓ la obra de teatro, la Noche de los Museos y la fiesta de la categoría Cine no salen")

# --- Los formatos de meses anteriores, cada uno el día que se publicó -------------
def al_publicarse(titulo: str) -> list[Screening]:
    ev = evento(titulo)
    hoy = date.fromisoformat(ev["date"][:10])
    return _parse_arthaus_evento(ev, hoy, hoy + timedelta(weeks=9))


# Abajo de cada fecha va "Con presencia de su director": no es una película.
assert filas(al_publicarse("CINE ARTHAUS. Luciano")) == [
    ("2026-06-18", "20:00", "Luciano", "Manuel Besedovsky", ""),
    ("2026-06-25", "20:00", "Luciano", "Manuel Besedovsky", "")]
# Dos horarios distintos en la misma línea, y el ciclo adelante del título.
assert filas(al_publicarse("CICLO: CINE EN ASAMBLEA. MAILIN")) == [
    ("2026-10-11", "19:30", "MAILIN", "María Silvia Esteve", "CINE EN ASAMBLEA"),
    ("2026-10-31", "20:00", "MAILIN", "María Silvia Esteve", "CINE EN ASAMBLEA")]
# "dir. por Pablo Weber, 2024".
assert [s.director for s in al_publicarse("CINE ARTHAUS. ECOS")] == ["Pablo Weber"]
# La versión de noviembre de Recen por mí: "– 20 H" con raya.
assert [s.fecha for s in al_publicarse("CINE. RECEN POR MÍ")] == [
    "2026-11-19", "2026-11-26", "2026-11-29"]
# Varias películas escritas de otra manera: antes vacío que adivinado.
assert al_publicarse("NOCHE DE CORTOS") == []
assert al_publicarse("CINE ARTHAUS. Caligari") == []
assert al_publicarse("SÉPTIMO") == []
print("✓ los eventos viejos: los avisos no son títulos y lo que no se entiende no sale")


# --- /cine/ con la fecha arriba del título (la noche del 30/11) --------------------
CINE_DICIEMBRE = """
<section class="elementor-top-section">
  <h2>Semana de Cine Latinoamericano</h2>
  <p><strong>Viernes 4 y sábado 5 de diciembre.</strong> ArtHaus es sede de la 7.ª
     Semana de Cine Latinoamericano.</p>
</section>
<section class="elementor-top-section">
  <h2>Viernes 4/12 - 20 H</h2>
  <p><span><strong>CORTOS III: Distopías</strong></span><i><br/></i>Una selección de
     cortometrajes que imaginan futuros posibles. <i>Duración total 52 minutos.<br/></i></p>
  <a href="https://www.alternativateatral.com/obra104556-semana-del-cine-latinoamericano-cortos-iii"><span><span>entradas</span></span></a>
  <h2>viernes 4/12 - 21:30 H</h2>
  <p><strong>PEDRO EN EL PAÍS<br/></strong>dir. María Alché y Benjamín Naishtat<br/>En 1955,
     John William Cooke y Alicia Eguren se enamoran y son encarcelados. <i>65 minutos.</i></p>
  <a href="https://www.alternativateatral.com/obra104507-pedro-en-el-pais"><span><span>entradas</span></span></a>
  <h2>Sábado 5/12 - 21 H
  </h2>
  <p><strong>LOS DÍAS LIBRES<br/></strong>dir. Lucila Mariani<br/>En un verano
     interminable, mientras se aproxima un eclipse solar. <i>84 minutos.</i></p>
  <a href="https://www.alternativateatral.com/obra104508-los-dias-libres"><span><span>entradas</span></span></a>
</section>
<section class="elementor-top-section">
  <h2>RECEN POR MÍ: La historia de Francisco</h2>
  <p>Dir. Facundo Bartucci<br/>Jueves 19 y 26 de noviembre, domingo 29 de noviembre, 20 H</p>
  <p>La película recorre el inspirador camino del Papa Francisco (duración: 110’)</p>
  <a href="https://www.alternativateatral.com/obra103692-recen-por-mi-la-historia-de-francisco">entradas</a>
</section>
"""

soup = BeautifulSoup(CINE_DICIEMBRE, "html.parser")
sec = soup.find_all("section")[1]
lineas = [l for l in _inner_text(sec).split("\n") if l]
hrefs = [a["href"] for a in sec.find_all("a", href=True)]
semana = _arthaus_programa(lineas, hrefs, "", HOY, CORTE)
assert [(s.fecha, s.hora, s.title, s.director, s.duration, s.ciclo) for s in semana] == [
    ("2026-12-04", "20:00", "CORTOS III: Distopías", "", 52, ""),
    ("2026-12-04", "21:30", "PEDRO EN EL PAÍS", "María Alché y Benjamín Naishtat", 65, ""),
    ("2026-12-05", "21:00", "LOS DÍAS LIBRES", "Lucila Mariani", 84, ""),
], semana
assert [s.ticket_url for s in semana] == [s.ticket_url for s in agenda[:3]], semana
print("✓ /cine/ con la fecha arriba: Pedro en el país el viernes 4 a las 21:30, sin ciclo inventado")

# La ficha de siempre (fecha abajo del "Dir.") no se lee como si fuera esta forma.
ficha = soup.find_all("section")[2]
assert _arthaus_programa([l for l in _inner_text(ficha).split("\n") if l], [], "", NOV, DIC) is None
print("✓ una ficha con la fecha abajo del Dir. sigue yendo por el camino de las fichas")


# --- /cine/ y la agenda juntas -------------------------------------------------------
def fila(fecha, hora, titulo, **kw) -> Screening:
    return Screening(cine="Arthaus", title=titulo, fecha=fecha, hora=hora,
                     ticket_url="https://arthaus.ar/cine/", **kw)


cine = [fila("2026-12-04", "21:30", "PEDRO EN EL PAÍS", duration=65),
        fila("2026-12-06", "20:00", "Recen por mí: la historia de Francisco")]
agenda_chica = [fila("2026-12-04", "21:30", "PEDRO EN EL PAÍS", ciclo=SEMANA, director="Alché"),
                fila("2026-12-06", "19:00", "RECEN POR MÍ: LA HISTORIA DE FRANCISCO"),
                fila("2026-12-19", "20:00", "LOS CHICOS Y LA CALLE", ciclo=CRISIS)]
unidas = _arthaus_unir(cine, agenda_chica)
assert [(s.fecha, s.hora, s.title, s.ciclo, s.director, s.duration) for s in unidas] == [
    ("2026-12-04", "21:30", "PEDRO EN EL PAÍS", SEMANA, "Alché", 65),
    ("2026-12-06", "20:00", "Recen por mí: la historia de Francisco", "", "", None),
    ("2026-12-19", "20:00", "LOS CHICOS Y LA CALLE", CRISIS, "", None),
], unidas
print("✓ /cine/ manda: la agenda suma lo que falta y no duplica la misma función con otra hora")


# --- scrape_arthaus entero, con /cine/ a medio cargar y la agenda -------------------
class _Hoy(date):
    @classmethod
    def today(cls):
        return HOY


_fetch, _bytes, _date = scraper.fetch_html, scraper.fetch_bytes, scraper.date
try:
    scraper.fetch_html = lambda url: BeautifulSoup(CINE_DICIEMBRE, "html.parser")
    scraper.fetch_bytes = lambda url, **kw: json.dumps(AGENDA).encode()
    scraper.date = _Hoy
    todo = sorted(scraper.scrape_arthaus(semanas=9), key=lambda s: (s.fecha, s.hora))
finally:
    scraper.fetch_html, scraper.fetch_bytes, scraper.date = _fetch, _bytes, _date

assert filas(todo) == filas(agenda), filas(todo)
assert [s.duration for s in todo[:3]] == [52, 65, 84], todo
print("✓ scrape_arthaus: las ocho funciones de diciembre, con el ciclo de la agenda y la duración de /cine/")

print("✓ OK")
