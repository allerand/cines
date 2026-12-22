#!/usr/bin/env python3
"""
Test local de Caligari Autores (caligari.com.ar/autores), sin red:

    python3 test_caligari.py

La página es la del 22/12/2026, recortada: dos funciones en el Gaumont, una
agotada y otra sin venta todavía, con el link de otra película en el botón.
"""
from datetime import date

from bs4 import BeautifulSoup

import scraper
from scraper import CALIGARI_CICLO, CALIGARI_URL, _caligari_funciones, sumar_caligari

HOY = date(2026, 12, 22)


def bloque(titulo, ficha, cuando, sala, boton, link):
    return f"""<div class="e-con"><div id="ac-lost-highway"><div class="lp2-main"><div class="lp2-left">
      <div><div class="lp2-cat">Única Proyección</div><div class="lp2-title">{titulo}
</div><div class="lp2-dir">{ficha}</div></div>
      <div class="lp2-meta"><div class="lp2-date">{cuando}</div><div class="lp2-venue">{sala}</div></div>
      </div></div><div class="lp2-bottom"><a class="lp2-btn" href="{link}">{boton}</a></div></div></div>"""


def leer(*bloques):
    return _caligari_funciones(BeautifulSoup("<main>" + "".join(bloques) + "</main>", "html.parser"), HOY)


KANE_LINK = "https://www.cinegaumont.ar/es-AR/compra?cid=372001&fid=791&pid=6408"
capra, kane = leer(
    bloque("¡Qué bello es vivir!", "Frank Capra, 1946", "Miércoles 23 de Diciembre · 19.30 hs",
           "CINE GAUMONT · Buenos Aires", "Entradas agotadas→", "#"),
    bloque("Citizen Kane", "Orson Welles, 1941", "Miércoles 30 de Diciembre · 19.30 hs",
           "CINE GAUMONT · Buenos Aires", "Entradas a la venta próximamente→", KANE_LINK))
assert (capra.cine, capra.title, capra.fecha, capra.hora, capra.director, capra.year) == (
    "Cine Gaumont", "¡Qué bello es vivir!", "2026-12-23", "19:30", "Frank Capra", 1946), capra
assert (kane.fecha, kane.director, kane.year, kane.ciclo) == (
    "2026-12-30", "Orson Welles", 1941, CALIGARI_CICLO), kane
assert capra.ticket_url == kane.ticket_url == CALIGARI_URL
print("✓ lee las dos funciones, y sin venta el link es el de Caligari")

# Las salas de 2027, el año que cambia y el link cuando ya se vende.
salas = leer(*(bloque("X", "Alguien, 2025", c, s, "Entradas→", KANE_LINK) for c, s in (
    ("Martes 5 de Enero · 20 hs", "CINE MULTIPLEX BELGRANO · Buenos Aires"),
    ("Jueves 4 de Febrero · 21.15 hs", "Cine Lorca"),
    ("Viernes 5 de Febrero · 19:00 hs", "Cine Arte Cacodelphia"))))
assert [(s.cine, s.fecha, s.hora) for s in salas] == [
    ("Multiplex Belgrano", "2027-01-05", "20:00"), ("Cine Lorca", "2027-02-04", "21:15"),
    ("Cacodelphia", "2027-02-05", "19:00")], salas
assert all(s.ticket_url == KANE_LINK for s in salas)
assert leer(bloque("X", "Y, 2020", "Lunes 23 de Diciembre · 20 hs", "Cine Gaumont", "Entradas", "#")) == []
assert leer(bloque("X", "Y, 2020", "Miércoles 23 de Diciembre · 20 hs", "Otra sala", "Entradas", "#")) == []
print("✓ las cuatro salas; un día que no coincide o una sala desconocida no salen")


def fila(cine, fecha, hora, titulo, **kw):
    return {"cine": cine, "fecha": fecha, "hora": hora, "title_es": titulo, "title_en": "",
            "original_title": "", "director": "", "year": None, "letterboxd": "", "ciclo": "", **kw}


G = "Cine Gaumont"
de_caligari = [
    fila(G, "2026-12-23", "19:30", "¡Qué bello es vivir!", ciclo=CALIGARI_CICLO),
    fila(G, "2026-12-30", "19:30", "Citizen Kane", director="Orson Welles", year=1941, ciclo=CALIGARI_CICLO)]
lista = [fila(G, "2026-12-23", "19:30", "¡Qué bello es vivir!", ciclo="Festival Caligari"),
         fila(G, "2026-12-23", "19:45", "La Navidad de la Familia Garcia"),
         fila("Amorina", "2026-12-23", "19:30", "¡Qué bello es vivir!")]
assert sumar_caligari(lista, de_caligari) == (1, 1)
assert [s["ciclo"] for s in lista] == [CALIGARI_CICLO, "", "", CALIGARI_CICLO]
assert sumar_caligari(lista, de_caligari) == (2, 0) and len(lista) == 4
# Cuando el Gaumont la publique, con su título: no se duplica.
propia = [fila(G, "2026-12-30", "19:30", "El ciudadano", director="Orson Welles", year=1941)]
assert sumar_caligari(propia, de_caligari[1:]) == (1, 0) and len(propia) == 1
# Otra hora: manda la sala. Varias y ninguna a esa hora: no se toca nada.
una = [fila(G, "2026-12-30", "20:00", "Citizen Kane")]
assert sumar_caligari(una, de_caligari[1:]) == (1, 0) and una[0]["hora"] == "20:00"
dos = [fila(G, "2026-12-30", h, "Citizen Kane") for h in ("17:00", "22:00")]
assert sumar_caligari(dos, de_caligari[1:]) == (0, 0) and not any(s["ciclo"] for s in dos)
print("✓ marca la de la sala, agrega la que falta y no duplica")

# Página caída o cambiada: None, que para run.py es "valen las de ayer".
for falsa in (lambda u: (_ for _ in ()).throw(OSError("timeout")),
              lambda u: BeautifulSoup("<main>otra cosa</main>", "html.parser")):
    scraper.fetch_html = falsa
    assert scraper.scrape_caligari() is None
print("\n✓ si la página no se deja leer, lo dice")
