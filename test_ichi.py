#!/usr/bin/env python3
"""
Test local del scraper del Videoclub Ichi (Instagram, @videoclub.ichi), sin red:

    python3 test_ichi.py

Los textos son los de sus posts de septiembre a diciembre de 2026, recortados,
como los devolvió la Business Discovery API el 8/12/2026.
"""
from datetime import date

from scraper import _ichi_funciones, _ichi_hora, _ichi_post

DIC = """📀 El viernes 18 de diciembre nos juntamos a despedir el año con toda la comunidad del videoclub, vecinos y amigos✨

 🎬Vamos a proyectar “Nazareno Cruz y el lobo” (1975) de Leonardo Favio, una obra maestra del cine nacional.

📅Viernes 18 de diciembre
🕣HORARIO: 20hs (feria) y 21hs (proyección)
🎬Duración: 92min

✅Entrada libre y gratuita"""

NOV = """💿Nueva fecha del cineclub y la feria de películas!

🔶 La recomendación de Ichi para este mes es: 
“El hombre sin pasado” de Aki Kaurismäki, uno de los directores más reconocidos de la actualidad. 

🇫🇮¿Por qué la recomienda?: “Es una muestra minúscula de la capacidad para redimirse del ser humano”

📅Viernes 20 de noviembre
🕣HORARIO: 19:30hs (feria) y 21hs (proyección)
🎬Duración: 97min"""

OCT = """🏯El sábado 24 de octubre los invitamos a la proyección de la película del mes.

⛩️En esta ocasión veremos “Kwaidan” (1964) de Masaki Kobayashi, una obra maestra del cine de terror. 

📅Sábado 24 de octubre
🕣HORARIO: 19hs (feria) y 20hs (proyección)
🎬Duración: 183min (habrá un intervalo al finalizar el 2do cuento)"""

SEP = """🔸Este sábado 26 de septiembre a las 20hs vamos a encontrarnos.

🛸En esta ocasión veremos “El dia que paralizaron la tierra”en su versión original, un clásico.

📅Sábado 26 de septiembre 
🕣HORARIO: 20hs"""

FOTOS = """📷Las fotografías son de pauldelon ✨Muchas gracias!"""

(d,) = _ichi_post(DIC, date(2026, 12, 8), "https://www.instagram.com/p/DgsUM_EJbmA/")
assert (d.cine, d.title, d.fecha, d.hora) == ("Videoclub Ichi", "Nazareno Cruz y el lobo", "2026-12-18", "21:00"), d
assert (d.director, d.year, d.duration) == ("Leonardo Favio", 1975, 92), d
assert d.ticket_url.endswith("DgsUM_EJbmA/")

(n,) = _ichi_post(NOV, date(2026, 11, 15))
assert (n.title, n.director, n.year, n.fecha, n.hora) == (
    "El hombre sin pasado", "Aki Kaurismäki", None, "2026-11-20", "21:00"), n

(o,) = _ichi_post(OCT, date(2026, 10, 16))
assert (o.title, o.director, o.year, o.fecha, o.hora, o.duration) == (
    "Kwaidan", "Masaki Kobayashi", 1964, "2026-10-24", "20:00", 183), o

(s,) = _ichi_post(SEP, date(2026, 9, 23))
assert (s.title, s.director, s.fecha, s.hora) == ("El dia que paralizaron la tierra", "", "2026-09-26", "20:00"), s

assert _ichi_post(FOTOS, date(2026, 10, 4)) == []
# El día de la semana no coincide con la fecha: no se adivina.
assert _ichi_post(DIC.replace("📅Viernes 18", "📅Jueves 18").replace("El viernes 18", "El jueves 18"),
                  date(2026, 12, 8)) == []
# Sólo la hora de la feria: no hay función.
assert _ichi_hora("HORARIO: 20hs (feria)") is None
assert _ichi_hora("HORARIO: 19:30hs (feria) y 21hs (proyección)") == "21:00"

# Post repetido: manda el más nuevo.
posts = [
    {"caption": DIC.replace("21hs (proyección)", "21:30hs (proyección)"), "timestamp": "2026-12-01T10:00:00+0000"},
    {"caption": DIC, "timestamp": "2026-12-08T15:22:26+0000"},
    {"caption": NOV, "timestamp": "2026-11-15T16:20:40+0000"},
    {"caption": FOTOS, "timestamp": "2026-10-04T23:34:16+0000"},
]
fs = _ichi_funciones(posts)
assert [(f.fecha, f.hora) for f in fs] == [("2026-11-20", "21:00"), ("2026-12-18", "21:00")], fs

print("ok: test_ichi")
