#!/usr/bin/env python3
"""
Test local de Caligari Autores (caligari.com.ar/autores), sin red:

    python3 test_caligari.py

La página es la del 22/12/2026, recortada: dos funciones en el Gaumont, una
agotada y otra sin venta todavía, con el link de otra película en el botón.
"""
import json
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


# El calendario del mes: los renglones comentados son borradores.
CAL = """
  /* DATOS DEL MES */
  var CAL = {
    anio: 2027,
    mes: 1,                 // 1 = enero
    linkPorDefecto: 'https://caligari.com.ar/proyecciones/',
    ciclos: {
      martes:    { nombre: 'Martes en Belgrano', color: '#7d4f8f' },
      hitchcock: { nombre: 'Ciclo Hitchcock', color: '#2b4a8b', compacto: true }
    },
    // Funciones: dia, hora, cine, ciclo, titulo, director, anio, img, link, sinopsis
    funciones: [
      // SÁBADO: { dia: 2,  hora: '20 hs', cine: 'Cine Gaumont', ciclo: 'isat', titulo: 'Seul contre tous', director: 'Gaspar Noé', anio: '1998', img: 'https://x/a.jpg', link: '', sinopsis: '' },
      { dia: 5,  hora: '21 hs', cine: 'Cine Multiplex Belgrano', ciclo: 'martes', titulo: 'Serpico', director: 'Sidney Lumet', anio: '1973', img: 'https://x/S.jpg', link: '', sinopsis: 'Un {policía} de "Nueva York".' },
      { dia: 13, hora: '19.30 hs', cine: 'Cine Gaumont', ciclo: 'ac', titulo: "You Don't Belong Here", director: 'Florin Serban', anio: '', img: '', link: 'https://www.cinegaumont.ar/x', sinopsis: '' },
      { dia: 7,  hora: '19 hs', cine: 'Cine Gaumont', ciclo: 'hitchcock', titulo: 'Intriga internacional', director: 'Alfred Hitchcock', anio: '1959', img: '', link: '', sinopsis: '' },
      { dia: 32, hora: '19 hs', cine: 'Cine Gaumont', ciclo: 'hitchcock', titulo: 'No existe', director: '', anio: '', img: '', link: '', sinopsis: '' }
    ]
  };"""
cal = scraper._caligari_calendario(CAL)
assert [(s.cine, s.fecha, s.hora, s.title, s.year, s.ciclo, s.ticket_url) for s in cal] == [
    ("Multiplex Belgrano", "2027-01-05", "21:00", "Serpico", 1973, CALIGARI_CICLO, CALIGARI_URL),
    ("Cine Gaumont", "2027-01-13", "19:30", "You Don't Belong Here", None, CALIGARI_CICLO,
     "https://www.cinegaumont.ar/x"),
    ("Cine Gaumont", "2027-01-07", "19:00", "Intriga internacional", 1959,
     CALIGARI_CICLO + " - Ciclo Hitchcock", CALIGARI_URL)], cal
assert scraper._caligari_calendario("") == []
print("✓ calendario del mes: sin los comentados, con su sección")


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
# Dos de Hitchcock de 1954 el mismo día no son la misma película.
h54 = dict(director="Alfred Hitchcock", year=1954)
ventana = [fila(G, "2027-01-19", "21:30", "La ventana indiscreta", **h54)]
assert sumar_caligari(ventana, [fila(G, "2027-01-19", "19:00", "La llamada fatal", ciclo="x", **h54)]) == (0, 1)
# Otra hora: manda la sala. Varias y ninguna a esa hora: no se toca nada.
una = [fila(G, "2026-12-30", "20:00", "Citizen Kane")]
assert sumar_caligari(una, de_caligari[1:]) == (1, 0) and una[0]["hora"] == "20:00"
dos = [fila(G, "2026-12-30", h, "Citizen Kane") for h in ("17:00", "22:00")]
assert sumar_caligari(dos, de_caligari[1:]) == (0, 0) and not any(s["ciclo"] for s in dos)
print("✓ marca la de la sala, agrega la que falta y no duplica")

# Lo cargado a mano: completa los meses que el calendario ya no muestra.
manuales = json.loads(scraper.CALIGARI_MANUAL_PATH.read_text(encoding="utf-8"))["screenings"]
assert len(manuales) == 31 and {f["cine"] for f in manuales} <= set(scraper._CALIGARI_SALAS.values())
con_enero = scraper._sumar_caligari_manual([kane] + cal, cal)
assert [s.title for s in con_enero if s.fecha < "2027"] == ["Citizen Kane", "¡Qué bello es vivir!"], con_enero
assert len([s for s in con_enero if s.fecha >= "2027"]) == len(cal)         # enero: manda la página
febrero = [scraper.Screening(cine="Cine Lorca", title="X", fecha="2027-02-04", hora="20:00")]
assert len(scraper._sumar_caligari_manual(list(febrero), febrero)) == 32     # enero: lo de a mano
print("✓ lo cargado a mano cubre lo que la página deja de mostrar, sin fantasmas")

# Página caída o cambiada: None, que para run.py es "valen las de ayer".
for falsa in (lambda u: (_ for _ in ()).throw(OSError("timeout")),
              lambda u: BeautifulSoup("<main>otra cosa</main>", "html.parser")):
    scraper.fetch_html = falsa
    assert scraper.scrape_caligari() is None
print("\n✓ si la página no se deja leer, lo dice")
