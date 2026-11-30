#!/usr/bin/env python3
"""
Tests del Gaumont (API de Cinexo desde octubre de 2026).

    python3 test_gaumont.py

La API no trae el país: sale de la ficha de cada película, que lo escribe
separado por espacios y como venga ("ESPAÑA FRANCIA", "argentina").
"""
import sys

from scraper import _gaumont_paises

fallas = 0


def ok(nombre, obtuvo, esperado):
    global fallas
    if obtuvo == esperado:
        print(f"  ✅ {nombre}")
    else:
        fallas += 1
        print(f"  ❌ {nombre}\n     esperado {esperado!r}\n     obtuvo   {obtuvo!r}")


print("Países de la ficha")
ok("dos países separados por espacio", _gaumont_paises("ESPAÑA FRANCIA"), "ESPAÑA, FRANCIA")
ok("país de dos palabras entero", _gaumont_paises("ESTADOS UNIDOS"), "ESTADOS UNIDOS")
ok("compuesto y simple", _gaumont_paises("REINO UNIDO FRANCIA"), "REINO UNIDO, FRANCIA")
ok("con comas queda igual", _gaumont_paises("Chile, Argentina"), "Chile, Argentina")
ok("minúscula", _gaumont_paises("argentina"), "Argentina")
ok("vacío", _gaumont_paises(""), "")

print()
if fallas:
    print(f"❌ {fallas} fallas")
    sys.exit(1)
print("✅ todo bien")

# --- Ciclo pegado adelante del título y comas sin espacio --------------------
# El 18/11/2026 Jeanne Dielman figuraba en la API como "CICLO CALIGARI
# NOVIEMBRE 2026 - JEANNE DIELMAN,23,QUAI DU COMMERCE,1080 BRUXELLES" y salía
# todo eso como título, sin ciclo y sin ficha.
from scraper import _gaumont_titulo_y_ciclo
assert _gaumont_titulo_y_ciclo(
    "CICLO CALIGARI NOVIEMBRE 2026 - JEANNE DIELMAN,23,QUAI DU COMMERCE,1080 BRUXELLES") == (
    "JEANNE DIELMAN, 23, QUAI DU COMMERCE, 1080 BRUXELLES", "Ciclo Caligari")
assert _gaumont_titulo_y_ciclo("Festival Caligari Noviembre 2026 - LA CONVERSACION") == (
    "LA CONVERSACION", "Festival Caligari")
assert _gaumont_titulo_y_ciclo("RETRATO,ELOGIO AL DUELO") == ("RETRATO, ELOGIO AL DUELO", "")
assert _gaumont_titulo_y_ciclo("10,5 GRADOS") == ("10,5 GRADOS", "")
assert _gaumont_titulo_y_ciclo("SPIDER-MAN - EL REGRESO") == ("SPIDER-MAN - EL REGRESO", "")
assert _gaumont_titulo_y_ciclo("RECEN POR MI: LA HISTORIA DE FRANCISCO") == (
    "RECEN POR MI: LA HISTORIA DE FRANCISCO", "")
print("✓ gaumont: el ciclo de adelante va a su columna (sin el mes) y las comas llevan espacio")
assert _gaumont_titulo_y_ciclo("41° Festival Internacional MDQ en Gaumont - BORGES AND ME") == (
    "BORGES AND ME", "41° Festival Internacional MDQ en Gaumont")
print("✓ gaumont: el ciclo con la edición adelante también se separa")

# --- Un paquete con una película por función ---------------------------------
# Del 26/11 al 2/12/2026 las siete películas del 41° Mar del Plata en el Gaumont
# venían bajo un mismo codPelicula (6426), cada una con su id_sub_pelicula, y
# las siete funciones salían como «... - BORGES AND ME», la del 2/12. El Ciclo
# Caligari también trae un sub (6408/6407) pero es una sola película: su ficha
# es la del cod y no se tiene que perder la función que llega sin sub.
import json as _json
from datetime import date as _date
import scraper as _sc


def _pagina(pais, director="", duracion=""):
    return ('x\\"film\\":{\\"paisOrigen\\":\\"%s\\",\\"director\\":\\"%s\\",'
            '\\"duracion\\":\\"%s\\",\\"elenco\\":\\"XX\\"}' % (pais, director, duracion))


_PAGINAS = {"6426": _pagina("ARGENTINA"), "6427": _pagina("ARGENTINA", "HELMUT DITSCH", "120"),
            "6428": _pagina("IRAN", "ARIAN VAZIRDAFTARI", "101"),
            "6408": _pagina("BELGICA", "Chantal Akerman", "202"),
            "6407": _pagina("ESTADOS UNIDOS", "", "120"), "6381": _pagina("ARGENTINA")}
_DATOS = [
    {"peliculas_codigo": "6426", "id_sub_pelicula": "6427", "director": "",
     "peliculas_nombre": "41° Festival Internacional MDQ en Gaumont - HELMUT", "peliculas_duracion": "120"},
    {"peliculas_codigo": "6426", "id_sub_pelicula": "6428", "director": "",
     "peliculas_nombre": "41° Festival Internacional MDQ en Gaumont - THE NIGHT AREZOU DISAPPEARED",
     "peliculas_duracion": "120"},
    {"peliculas_codigo": "6408", "id_sub_pelicula": "6407", "director": "Chantal Akerman",
     "peliculas_nombre": "CICLO CALIGARI NOVIEMBRE 2026 - JEANNE DIELMAN", "peliculas_duracion": "202"},
    {"peliculas_codigo": "6381", "id_sub_pelicula": None, "director": "ENRIQUE ROTTENBERG",
     "peliculas_nombre": "4 HISTORIAS INCREIBLES", "peliculas_duracion": "82"},
]
_FUNCIONES = {
    0: [{"codPelicula": "6426", "id_sub_pelicula": "6427", "hora": "19:00"},
        {"codPelicula": "6408", "id_sub_pelicula": "6407", "hora": "21:00"},
        {"codPelicula": "6381", "id_sub_pelicula": None, "hora": "17:00"}],
    1: [{"codPelicula": "6426", "id_sub_pelicula": "6428", "hora": "19:00"},
        {"codPelicula": "6408", "id_sub_pelicula": None, "hora": "21:00"}],
}


class _R:
    def __init__(self, b): self.b = b.encode()
    def read(self): return self.b
    def __enter__(self): return self
    def __exit__(self, *a): return False


_hoy = _date.today()


def _urlopen(req, timeout=0):
    url = req.full_url if hasattr(req, "full_url") else req
    if "/programacion/" in url:
        return _R(_PAGINAS.get(url.rstrip("/").rsplit("/", 1)[1], ""))
    d = url.split("fecha=")[1]
    k = (_date(int(d[6:10]), int(d[3:5]), int(d[:2])) - _hoy).days
    return _R(_json.dumps({"success": True, "data": {"datos": _DATOS, "funciones": _FUNCIONES.get(k, [])}}))


# La ficha oficial del festival, para la película que el Gaumont escribe a
# medias (sin la codirectora y con la duración del paquete).
import tempfile as _tmp
from pathlib import Path as _Path
_mdq = _Path(_tmp.mkdtemp()) / "festival-mar-del-plata.json"
_mdq.write_text(_json.dumps({"screenings": [
    {"title_es": "Helmut, el hielo y la eternidad transitoria", "title_en": "Helmut",
     "original_title": "Helmut, el hielo y la eternidad transitoria",
     "director": "Helmut Ditsch, Zuzy Praus", "country": "Argentina, Austria", "year": 2026,
     "duration": 181}]}), encoding="utf-8")
_real, _mdq_real = _sc.urllib.request.urlopen, _sc.MDQ_PATH
_sc.urllib.request.urlopen, _sc.MDQ_PATH = _urlopen, _mdq
try:
    _res = _sc.scrape_gaumont(1)
finally:
    _sc.urllib.request.urlopen, _sc.MDQ_PATH = _real, _mdq_real
_por = {(s.fecha == _hoy.isoformat(), s.hora): s for s in _res}
assert len(_res) == 5, [(s.fecha, s.hora, s.title) for s in _res]
h, a = _por[(True, "19:00")], _por[(False, "19:00")]
assert (h.title, h.director, h.duration, h.year, h.ticket_url.rsplit("/", 1)[1]) == (
    "HELMUT", "Helmut Ditsch, Zuzy Praus", 181, 2026, "6427"), h
assert (a.title, a.director, a.duration, a.country) == (
    "THE NIGHT AREZOU DISAPPEARED", "ARIAN VAZIRDAFTARI", 101, "IRAN"), a
for hoy_ in (True, False):
    j = _por[(hoy_, "21:00")]
    assert (j.title, j.director, j.duration, j.ticket_url.rsplit("/", 1)[1], j.ciclo) == (
        "JEANNE DIELMAN", "Chantal Akerman", 202, "6408", "Ciclo Caligari"), j
assert _por[(True, "17:00")].duration == 82
print("✓ gaumont: cada película del paquete con su título y su ficha; el Caligari, con la del cod")
print("✓ gaumont: la ficha del festival de Mar del Plata completa la que el Gaumont escribe a medias")

# Con una sola película del director en el festival, el apellido no alcanza:
# "Chantal Akerman" se parecía a Gidi Herman y se llevaba British Pool.
_sc.MDQ_PATH = _mdq
try:
    assert _sc._gaumont_ficha_mdq("JEANNE DIELMAN", "Chantal Akerman", "BELGICA") is None
    assert _sc._gaumont_ficha_mdq("HELMUT", "HELMUT DITSCH", "ARGENTINA")["duration"] == 181
    assert _sc._gaumont_ficha_mdq("OTRA", "HELMUT DITSCH", "") is None
finally:
    _sc.MDQ_PATH = _mdq_real
print("✓ gaumont: la ficha del festival pide el título o el país, no sólo el apellido")
