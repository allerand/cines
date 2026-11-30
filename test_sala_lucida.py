#!/usr/bin/env python3
"""
Test del parseo de las fichas de Sala Lúcida contra HTML real, sin red.

    python3 test_sala_lucida.py

Los fixtures son el <main> de cuatro fichas de portal.salalucida.org, elegidas
porque cubren las cuatro formas en que la sala escribe una función:

  · tierra_citrus   — el caso simple: h2 "CINE", el título en un h3 y
                      "Dir: Fulana (65 min)" abajo.
  · matria          — igual, pero con un h3 "ESTRENOS" en el medio: el título
                      es el encabezado MÁS CERCANO al "Dir:", no el primero.
  · galeria_nocturna— ciclo con copete, subtítulo de parte y la duración
                      metida en el encabezado del título; el h2 del evento
                      viene con el ciclo de prefijo.
  · el_diablo       — el año en el encabezado ("(1984)") y el ciclo en el h2.
  · suerte_josefa   — el encabezado trae la ficha pegada al título
                      ("SUERTE JOSEFA (2025)"): si no se limpia antes de
                      compararlo con el nombre del evento, la película termina
                      publicada como si fuera un ciclo.
  · correspondencia — un programa de cortos: cuatro películas en una función,
                      cada una con su título y su director en la misma línea.
  · charla          — el ciclo de periodistas, que NO es cine: declara "Autor:"
                      en vez de dirección y no tiene que entrar a la cartelera.

Lo que se está protegiendo es el título: la descripción lo escribe en
mayúsculas y muchas veces sin tildes ("UNA CANCION PARA MI TIERRA"), y con ese
título no hay match ni en TMDb ni en Letterboxd. El h2 del evento sí lo trae
bien escrito, y el parser tiene que preferirlo cuando son la misma película.
"""
import re
import sys
import textwrap
from datetime import date, timedelta
from pathlib import Path

from bs4 import BeautifulSoup

from scraper import _lucida_parse_evento, _lucida_fecha_hora

FIXTURES = Path(__file__).parent / "tests" / "fixtures"
HOY = date(2026, 9, 1)
FIN = HOY + timedelta(weeks=9)

# fixture → (título, director, año, duración, ciclo, fecha, hora)
ESPERADO = {
    "sala_lucida_tierra_citrus": [
        ("Tierra Citrus", "Ayelen Agüero", None, 65, "", "2026-09-02", "20:00"),
    ],
    "sala_lucida_matria": [
        ("Matria", "Jimena Chavez", None, 75, "", "2026-09-03", "20:00"),
    ],
    "sala_lucida_galeria_nocturna": [
        ("Si muero antes de despertar", "Carlos Hugo Christensen", None, 73,
         "Galería Nocturna", "2026-09-04", "22:00"),
    ],
    "sala_lucida_el_diablo": [
        ("El diablo nunca duerme", "Lourdes Portillo", 1984, 84,
         "Secretos Familiares", "2026-09-05", "16:00"),
    ],
    "sala_lucida_suerte_josefa": [
        ("Suerte Josefa", "Javier Témoli", 2025, 127, "", "2026-09-05", "22:00"),
    ],
    # Los cortos van uno por fila, y el nombre del programa queda de ciclo: es
    # lo único que después los muestra juntos en la cartelera.
    "sala_lucida_correspondencia": [
        ("CASI CIUDADANOS", "Laura Zambrano", None, 16, "Correspondencia",
         "2026-09-12", "17:00"),
        ("GLOSARIO", "Laura Zambrano", None, 7, "Correspondencia",
         "2026-09-12", "17:00"),
        ("LA SIRENA MECÁNICA", "VIOLETA VIEYTES VIVARES y DAMIÁN SATO", None, 9,
         "Correspondencia", "2026-09-12", "17:00"),
        ("LO QUE QUEDA", "Denisse Laub", None, 10, "Correspondencia",
         "2026-09-12", "17:00"),
    ],
    # Sin línea de dirección no hay película: el evento no entra.
    "sala_lucida_charla": [],
    # El encabezado trae el original entre paréntesis y la ficha va en una
    # sola línea ("Dir.: … Alemania, 1991, 86 min."): antes salía el título
    # con el paréntesis pegado y sin director, año ni duración.
    "sala_lucida_berlin_1990": [
        ("Berlín, estación de Friedrichstrasse 1990",
         "Konstanze Binder, Lilly Grote, Ulrike Herdin y Julia Kunert", 1991, 86,
         "Lost in the 90s - Berlín", "2026-10-11", "18:00"),
    ],
}

def helpers_de_run():
    """Los normalizadores de casing tal como los escribe run.py.

    Se leen del fuente en vez de importar run.py porque importarlo arranca
    playwright; lo que se está probando es el código de verdad, no una copia.
    """
    src = (Path(__file__).parent / "run.py").read_text(encoding="utf-8")
    ini = src.index("# Stopwords del español")
    fin = src.index("async def run_scraper(")
    ns = {"re": re}
    exec(textwrap.dedent(src[ini:fin]), ns)
    return ns["_title_case_es"], ns["_fix_caps"]


fallos = 0


def chequear(que: str, ok: bool, detalle=None) -> None:
    global fallos
    print(f"  {'✅' if ok else '❌'} {que}")
    if not ok:
        fallos += 1
        if detalle is not None:
            print(f"     → {detalle}")


def main() -> int:
    print("Fechas")
    chequear('"2.SEP.2026 20:00hs"',
             _lucida_fecha_hora("2.SEP.2026 20:00hs") == (date(2026, 9, 2), "20:00"),
             _lucida_fecha_hora("2.SEP.2026 20:00hs"))
    chequear('"13.DIC.2026 9:30hs" (hora de un dígito)',
             _lucida_fecha_hora("13.DIC.2026 9:30hs") == (date(2026, 12, 13), "09:30"),
             _lucida_fecha_hora("13.DIC.2026 9:30hs"))
    chequear("un mes que no existe no inventa fecha",
             _lucida_fecha_hora("2.XXX.2026 20:00hs") == (None, ""))

    for nombre, esperado in ESPERADO.items():
        print(f"\n{nombre}")
        soup = BeautifulSoup((FIXTURES / f"{nombre}.html").read_text(encoding="utf-8"),
                             "html.parser")
        url = f"https://portal.salalucida.org/eventos/{nombre}"
        got = _lucida_parse_evento(soup, url, HOY, FIN)
        obtenido = [(s.title, s.director, s.year, s.duration, s.ciclo, s.fecha, s.hora)
                    for s in got]
        chequear(f"{len(esperado)} función(es) con la ficha completa",
                 obtenido == esperado, obtenido)
        if nombre == "sala_lucida_berlin_1990" and got:
            chequear("el original y el país salen de la ficha",
                     (got[0].original_title, got[0].country) == ("Berlin, Bahnhof Friedrichstraße 1990", "Alemania"),
                     (got[0].original_title, got[0].country))
        chequear("todas apuntan al ticket del evento",
                 all(s.ticket_url == url and s.cine == "Sala Lúcida" for s in got))

    # La ficha del festival de arquitectura (FICAD, 28/11/2026) va con guiones:
    # "Dir: Morrosko Vila-San-Juan - España - 70 min - 2026". Antes todo eso
    # salía de director, sin país, año ni duración.
    print("\nsala_lucida_la_ricarda")
    soup = BeautifulSoup((FIXTURES / "sala_lucida_la_ricarda.html").read_text(encoding="utf-8"),
                         "html.parser")
    got = _lucida_parse_evento(soup, "u", date(2026, 11, 24), date(2026, 12, 20))
    obtenido = [(s.director, s.country, s.year, s.duration, s.fecha, s.hora) for s in got]
    chequear("la ficha con guiones separa director, país, duración y año",
             obtenido == [("Morrosko Vila-San-Juan", "España", 2026, 70, "2026-11-28", "18:00")],
             obtenido)

    # Un género o una frase entre guiones no es un país.
    html = (FIXTURES / "sala_lucida_la_ricarda.html").read_text(encoding="utf-8")
    html = html.replace("</strong> - España - 70", "</strong> - Documental - 70")
    got = _lucida_parse_evento(BeautifulSoup(html, "html.parser"), "u",
                               date(2026, 11, 24), date(2026, 12, 20))
    chequear("«Documental» entre guiones no queda de país",
             all(s.country != "Documental" for s in got), [(s.director, s.country) for s in got])

    # Fuera de la ventana no entra nada: el portal publica con meses de
    # anticipación y la cartelera no muestra tan lejos.
    print("\nventana de fechas")
    soup = BeautifulSoup((FIXTURES / "sala_lucida_tierra_citrus.html").read_text(encoding="utf-8"),
                         "html.parser")
    chequear("una función anterior a hoy queda afuera",
             _lucida_parse_evento(soup, "u", date(2026, 9, 3), FIN) == [])
    chequear("una función más allá del corte queda afuera",
             _lucida_parse_evento(soup, "u", HOY, date(2026, 9, 1)) == [])

    # La web no muestra un solo título ni un solo nombre a los gritos: los
    # títulos en mayúsculas los baja run.py y los directores, _fix_caps. Los
    # cortos llegan de la sala en mayúsculas, así que el que los arregla tiene
    # que seguir estando.
    print("\ncasing con el que sale a la web")
    title_case, fix_caps = helpers_de_run()
    soup = BeautifulSoup((FIXTURES / "sala_lucida_correspondencia.html").read_text(encoding="utf-8"),
                         "html.parser")
    cortos = _lucida_parse_evento(soup, "u", HOY, FIN)
    titulos = [title_case(s.title) if s.title.isupper() else s.title for s in cortos]
    chequear("los títulos de los cortos dejan de estar en mayúsculas",
             titulos == ["Casi Ciudadanos", "Glosario", "La Sirena Mecánica",
                         "Lo que Queda"], titulos)
    # Una sola "y" en el medio hacía que isupper() dijera que no, y el nombre
    # salía gritado igual.
    directores = [fix_caps(s.director) for s in cortos]
    chequear("un director gritado con conector en minúscula también se arregla",
             "Violeta Vieytes Vivares y Damián Sato" in directores, directores)
    chequear("un nombre bien escrito no se toca",
             fix_caps("Laura Zambrano") == "Laura Zambrano")

    # Los ciclos van escritos como se escriben. La sala los grita sin tildes y
    # ninguna función puede reponer un acento que la fuente no trae, así que
    # los conocidos están a mano; el que no figure pasa igual, sin tilde.
    from scraper import _lucida_tildar
    chequear("un ciclo gritado sin tildes sale tildado",
             _lucida_tildar("Trasnoche Lucida") == "Trasnoche Lúcida")
    # El arreglo por nombre completo duró un día: la sala renombró el ciclo a
    # "Noche Lucida" y volvió a salir sin tilde. Por eso va palabra por palabra.
    chequear("y sigue saliendo tildado si la sala renombra el ciclo",
             _lucida_tildar("Noche Lucida") == "Noche Lúcida")
    chequear("...también en plural",
             _lucida_tildar("Sesiones Lucidas") == "Sesiones Lúcidas")
    chequear("una palabra que la sala ya escribe bien no se toca",
             _lucida_tildar("Galería Nocturna") == "Galería Nocturna")
    chequear("un ciclo sin ninguna palabra de la lista pasa tal cual",
             _lucida_tildar("Secretos Familiares") == "Secretos Familiares")

    print(f"\n{'TODO OK' if not fallos else f'{fallos} casos fallando'}")
    return 1 if fallos else 0


if __name__ == "__main__":
    raise SystemExit(main())
