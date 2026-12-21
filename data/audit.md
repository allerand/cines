# Auditoría de la cartelera, lunes 21 de diciembre

## 🔴 Hay 25 cosas para mirar, 10 nuevas

Datos de hace 9 h. Buenos Aires: 33 salas y 2.000 funciones. Madrid: 13 salas y 860 funciones.

## Nuevo esta semana

- **Multiplex Pilar** (fuentes): sólo 2 película(s) distinta(s) en 63 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Multiplex Canning** (fuentes): sólo 1 película(s) distinta(s) en 57 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Multiplex Lavalle** (fuentes): sólo 2 película(s) distinta(s) en 51 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Multiplex Belgrano** (fuentes): sólo 2 película(s) distinta(s) en 42 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Cinépolis Houssay** (fuentes): sólo 2 película(s) distinta(s) en 15 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Cine Gaumont** (fuentes): publica 14 funciones pero no scrapeó ninguna en la última corrida: la API no contestó el 21/12. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Centro Cultural 25 de Mayo** (fuentes): lleva 2 días sin ninguna función (traía ~1 por día), pero la fuente publica 5 ítems en la listing. El scraper se rompió.
- **Lumiton** (fuentes): lleva 5 días sin ninguna función (traía ~1 por día). Revisá su scraper.
- **Videoclub Ichi** (fuentes): lleva 3 días sin ninguna función (traía ~1 por día). Revisá su scraper.
- **Amorina** (categorías): hay actividades que no son películas (1 caso). Se descartan en el scraper o en manual_screenings.json. Por ejemplo: 25/12 00:00: «Fiesta de Navidad»

## Sigue abierto

Ya salió en un informe anterior y todavía no se arregló.

### Buenos Aires

- **Multiplex Pilar** (fuentes, desde el 3/12): publica 63 funciones pero su fuente no contesta hace 20 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Canning** (fuentes, desde el 3/12): publica 57 funciones pero su fuente no contesta hace 20 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Lavalle** (fuentes, desde el 3/12): publica 51 funciones pero su fuente no contesta hace 20 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Belgrano** (fuentes, desde el 3/12): publica 42 funciones pero su fuente no contesta hace 20 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Cines Pixel** (fuentes, desde el 10/12): sólo 2 película(s) distinta(s) en 33 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Bellas Artes** (fuentes, desde el 29/11): lleva 23 días sin ninguna función (traía ~3 por día), y su scraper avisa: la agenda del museo no contestó (HTTP 403).
- **Biblioteca del Congreso** (fuentes, desde el 11/12): lleva 11 días sin ninguna función (traía ~1 por día), pero la fuente publica 1 ítems en la listing. El scraper se rompió.
- **CCK** (fuentes, desde el 14/12): lleva 8 días sin ninguna función (traía ~2 por día), y la fuente tampoco nos deja sondearla (HTTP 403). No es el parser: es acceso al sitio. Revisá que el proxy de scraping siga vivo.
- **Centro Cultural de la Cooperación** (fuentes, desde el 16/11): lleva 33 días sin ninguna función (traía ~2 por día). Revisá su scraper.
- **Cineclub Turdera** (fuentes, desde el 28/11): lleva 3 días sin ninguna función (traía ~1 por día). Revisá su scraper.
- **Filo Cine** (fuentes, desde el 12/12): lleva 10 días sin ninguna función (traía ~2 por día). Revisá su scraper.
- **Sala Lugones** (fuentes, desde el 14/12): lleva 8 días sin ninguna función (traía ~10 por día). Revisá su scraper.

### Madrid

- **Cines Ideal** (fuentes, desde el 16/11): publica 289 funciones pero no scrapeó ninguna en la última corrida: yelmocines.es no devolvió la cartelera (¿Cloudflare?). Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Museo Reina Sofía** (fuentes, desde el 13/12): lleva 9 días sin ninguna función (traía ~4 por día). Revisá su scraper.
- **Embajadores Glorieta** (categorías, desde el 16/11): el título trae el ciclo pegado adelante (3 casos). El scraper tiene que partirlo: el ciclo a su columna y el título solo. Por ejemplo: 26/12 12:00: «Volver a soñar: La historia interminable»; 02/01 12:00: «Volver a soñar: Big fish»; 09/01 12:00: «Volver a soñar: Regreso al futuro»

## Qué cambió desde la semana pasada

- **CEA** desapareció: 4 → 0 funciones.
- **Centro Cultural Munro** desapareció: 3 → 0 funciones.
- **Biblioteca Nacional** desapareció: 1 → 0 funciones.
- **Centro Cultural 25 de Mayo** desapareció: 1 → 0 funciones.
- **Lumiton** desapareció: 1 → 0 funciones.
- **Videoclub Ichi** desapareció: 1 → 0 funciones.
- **Cinemark Palermo** bajó bastante: 627 → 275 funciones.
- **Cinemark Puerto Madero** bajó bastante: 516 → 249 funciones.
- …y 12 cines más con cambios de tamaño parecido (corré `python3 scripts/audit.py` para verlos).
- **Artistic Metropol** (Madrid) bajó bastante: 46 → 22 funciones.
- **Cine Doré** (Madrid) bajó bastante: 33 → 15 funciones.
- **Cines Ideal** (Madrid) subió bastante: 86 → 289 funciones.
- Se resolvió: Post to Instagram: su última corrida falló (el 16/12); en la semana fallaron 3 de 35. Mirala en Actions. (estaba desde el 11/12)
- Se resolvió: Centro Cultural Recoleta: hay funciones cuyo título son varias películas juntas (o una película más una charla): así no matchean… (estaba desde el 28/11)
- Se resolvió: Cineteca Madrid: el título en realidad es el copete del ciclo o una actividad, no una película (×6). Ejemplo: 'Relatos de… (estaba desde el 18/11)
- Se resolvió: Videoclub Ichi: hay funciones en una sala que la web no conoce (1 caso). Sumarla a index.html (chip y dirección) o… (estaba desde el 10/12)
- Se resolvió: Centro Cultural 25 de Mayo: el título trae al director pegado (1 caso). El scraper tiene que partirlo: sin eso no encuentra la ficha.… (estaba desde el 16/11)
- Se resolvió: Scrape cartelera (sin postear a IG): su última corrida falló (el 19/12); en la semana fallaron 1 de 7. Mirala en Actions. (estaba desde el 19/12)
- Se resolvió: Sala Equis: publica 19 funciones pero no scrapeó ninguna en la última corrida: la home no carga: <urlopen error timed… (estaba desde el 20/12)

## Festivales

- **MADO** (14 al 24 ene, empieza en 24 días): 64 funciones por delante en 8 salas. Tiene 2 cosas para mirar.
- En el radar y sin cargar: **Festival Lumière en Buenos Aires** (suele ser en febrero).
- Terminaron hace poco: Semana de Cine de Cannes (el 13/12).

## Parte de los agentes

Cada uno tiene una sola cosa a cargo y entrega su parte aunque no tenga nada que decir.

| Agente | Qué cuida | Qué revisó | Resultado |
|---|---|---|---|
| Frescura | que el scrape corra todos los días y las stories salgan | 2 carteleras; las stories de 7 días; 99 corridas de 6 workflows en la semana | 🟡 2 pendientes |
| Fuentes | que ninguna sala se caiga, se quede corta o viva de caché | 60 salas de Buenos Aires con 17 sondas y 120 días de historial; 14 salas de Madrid y 91 días de historial | 🔴 23 para mirar y 🟡 11 pendientes |
| Categorías | que cada dato esté en su casillero: película, ciclo, director, sala | 2.000 funciones de Buenos Aires contra 25 reglas; 860 funciones de Madrid contra 25 reglas; el padrón de index.html (59 salas) | 🔴 2 para mirar y 🟡 6 pendientes |
| Festivales | que ninguno se pase y que los cargados sigan al día | 17 festivales del registro (1 vigentes), 24 del radar y 0 webs | 🟡 3 pendientes |
| Fichas | que cada función tenga sus datos y estén bien escritos | 2.000 funciones de Buenos Aires; 860 funciones de Madrid | 🟡 8 pendientes |

## Pendientes de siempre

Cosas que no rompen la web pero degradan la ficha. Están acá para que no se olviden, no para arreglarlas hoy.

### Festivales y funcionamiento

- **Post to Instagram** (workflow): fallaron 1 de 37 corridas de la semana, la última el 16/12.
- **Scrape cartelera (sin postear a IG)** (workflow): fallaron 1 de 7 corridas de la semana, la última el 19/12.
- **MADO**: 13 programas sin lista de películas («Bajo dos banderas», «Taller de Cine Minero. Un cine a ras de tierra. Programa 1», «Óxido de hierro – Rescates del IDAC», «Taller de Cine Minero. Un cine a ras de tierra. Programa 2»…): mirar si el festival ya la publicó para cargarlas una por una
- **MADO**: en el registro le falta la web
- **Festival Lumière en Buenos Aires**: suele ser en febrero y el registro no tiene su próxima edición: buscar si ya anunció fechas.

### Buenos Aires

- **Cine Gaumont** está por debajo de lo habitual: 14 funciones de 11 películas, contra ~64 de siempre.
- **Cinema Club Recoleta** publica 10 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cinema Club Lomas de Zamora** publica 6 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cinema Club Palermo** publica 5 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cine York** está por debajo de lo habitual: 3 funciones de 3 películas, contra ~16 de siempre.
- **Centro Cultural Recoleta** está por debajo de lo habitual: 2 funciones de 2 películas, contra ~7 de siempre.
- **Sala Lúcida** está por debajo de lo habitual: 1 función de 1 película, contra ~10 de siempre.
- **CEA** lleva 1 día sin ninguna función (traía ~2 por día); entra y sale del cero seguido, puede que no haya programado.
- **Casa de la Lectura y la Escritura** lleva 11 días sin ninguna función (traía ~1 por día) y su sonda tampoco ve nada publicado. Si el cine sigue programando, cambió dónde publica: hay que mirar la sonda y el scraper.
- **Centro Cultural Munro** lleva 1 día sin ninguna función (traía ~3 por día); entra y sale del cero seguido, puede que no haya programado.
- Se quedan sin programación entre hoy y mañana: Cine Gaumont (hasta el 21/12; suele tener ~6 días por delante). Si su web ya publicó lo que sigue, el scraper no lo está viendo.
- Títulos con la versión o el tipo de sesión pegados (VOSE, 35 mm) (2 casos) en Cinema Club Lomas de Zamora, Cinema Club Palermo. Limpiar en el scraper. Por ejemplo: 23/12 20:00: «Elf (Doblada)»; 23/12 22:15: «El Grinch (Doblada)»
- Títulos con un tramo en mayúsculas (2 casos) en Cine Helios (2). Pasarlos por run._fix_caps. Por ejemplo: 07/01 21:00: «CLUB NIPÓN-NINJA SCROLL de Yoshiaki Kawajiri 1993»; 21/01 21:00: «CLUB NIPÓN-VAMPIRE HUNTER D de Toyoo Ashida 1985»
- Directores de relleno («Desconocido», «Varios») (1 caso, 2 funciones) en Hasta Trilce. Mejor vacío. Por ejemplo: «Película sorpresa»: «Desconocido»
- Dos títulos en el mismo horario: Centro Cultural Borges ×5. Ejemplo (Centro Cultural Borges): 2026-12-23 19:00: 'Alfredo Arias, el hombre de las mil y una cabezas' vs 'Fantarias'
- Sin link de entradas: MALBA ×29, Museo del Cine ×22, Arthaus ×3, Cine York ×3, Hasta Trilce ×2, Museo Moderno ×2, Universidad del Cine ×1. Ejemplo (MALBA): Ciudad de María
- 6 funciones sin link de Letterboxd: Cine York (2/3), Museo Moderno (2/2), Sala Lúcida (1/1), Universidad del Cine (1/1).
- 1 título sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Amorina: «Fiesta de Navidad».

### Madrid

- Títulos con la versión o el tipo de sesión pegados (VOSE, 35 mm) (1 caso) en Artistic Metropol. Limpiar en el scraper. Por ejemplo: 22/12 12:00: «FATHERLAND V.O.S.E. | Sesión Teta»
- Títulos con un tramo en mayúsculas (2 casos) en Artistic Metropol (2). Pasarlos por run._fix_caps. Por ejemplo: 22/12 12:00: «FATHERLAND V.O.S.E. | Sesión Teta»; 22/12 20:00: «ESTUDIOS DE CINE Diciembre 2026 con Alejandro Mucientes»
- Directores de relleno («Desconocido», «Varios») (2 casos) en Cineteca Madrid (2). Mejor vacío. Por ejemplo: «Adiós al lenguaje»: «Varios autores»; «CIMA Proyecta: María y los demás + El palacio de la luna»: «Varias autoras»
- Dos títulos en el mismo horario: Cines Princesa ×60, Golem Madrid ×22, Cines Ideal ×18, Renoir Plaza de España ×17, Renoir Retiro ×14, Artistic Metropol ×7, Cines Callao ×3, Embajadores Ercilla ×3, Embajadores Glorieta ×3, Cineteca Madrid ×2. Ejemplo (Cines Princesa): 2026-12-21 15:50: 'Club Kid' vs 'Dune: Parte tres'
- 31 funciones sin director: Cines Callao (31/50).
- 31 funciones sin link de Letterboxd: Cines Callao (31/50).
- 9 títulos sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Embajadores Glorieta: «Cortos TAI 1», «Cortos TAI 2» y 3 más; Golem Madrid: «Go! Funeral»; Artistic Metropol: «ESTUDIOS DE CINE Diciembre 2026 con Alejandro Mucientes»; Cines Callao: «Salta Conmigo»; Cineteca Madrid: «Capítulo XXXVII: Botánica musical (sonidos que florecen)».

## Tablero de fuentes

Cómo viene cada sala: funciones publicadas, hasta qué día llega su programación, cuántas tenía hace una semana, cuántos de los últimos días contestó su fuente, y una barrita por día de las últimas cuatro semanas.

### Buenos Aires

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🟢 Cacodelphia | 43 | 10 | 28/1 | 18 | 7 de 7 días | `▄▆▆▅▅▄▃▃█▇▆▆▅▄▃▆▅▅▄▃▃▃▆▅▅▆▆▅` |
| 🟢 MALBA | 35 | 34 | 24/1 | 18 | 7 de 7 días | `▃▃▃▃▂▂▂▆▇▂▇▆▆▅▅▅▅▅▅▄▄▄███▇▇▆` |
| 🟢 Cine Cosmos | 24 | 8 | 23/12 | 24 | 7 de 7 días | `▃▂█▆▅▄▃▃▂▆▆▅▄▃▃▂▇▆▅▅▄▃▂▇▆▅▅▄` |
| 🟢 Museo del Cine | 22 | 22 | 24/1 | 0 | a mano | `▁▁▁▁▁▁_█████▅_________██████` |
| 🟢 Centro Cultural Borges | 15 | 7 | 17/2 | 10 | 6 de 7 días | `▃▃▂▂▂▂▂▇▇███▇▆▇██▇▇▆▅▅▆▆▆█▇▆` |
| 🔴 Cine Gaumont | 14 | 11 | 21/12 | 34 | caída hoy | `▃██▄▅▄▃█▇▇▅▅▄▃▃▆▆▅▄▄▃█▇▆▅▅▄▂` |
| 🟢 Cine Helios | 13 | 11 | 31/1 | 3 | 7 de 7 días | `▂_________________▂▃▃▃▃▃████` |
| 🟡 Cinema Club Recoleta | 10 | 10 | 30/12 | 5 | 7 de 7 días | `▅▅▄▄▅▆▅▃▃▃▅▇▇▇▅▅▃▅▅▅▅▃▃█████` |
| 🟢 Cine Lorca | 8 | 5 | 21/12 | 8 | 7 de 7 días | `▂▂█▇▆▅▄▃▂_▅▅▄▃▂▂▂▂▂▂▂▂▂_▆▅▄▂` |
| 🟡 Cinema Club Lomas de Zamora | 6 | 6 | 30/12 | 3 | 7 de 7 días | `▅▅▄▃▄▅▅▅▅▄▇▇▇▆▆▄▂▄▄▄▃▃▄█▇▆▆▅` |
| 🟢 Amorina | 5 | 5 | 31/12 | 7 | 7 de 7 días | `▅▅███▇▇▇▆▆▆▆▆▆▆▅▅▅▄▄▄▄▄▄▄▄▃▃` |
| 🟡 Cinema Club Palermo | 5 | 5 | 30/12 | 6 | 7 de 7 días | `▄▃▂▂▄▅▄▄▅▄███▇▆▆▅▆▅▅▄▄▅▅▅▅▅▄` |
| 🟢 Hasta Trilce | 4 | 3 | 19/1 | 4 | 7 de 7 días | `█▆▆▆▆▆▆▅▃▃▃▃▃▃▃___▆▆▆▆▆▆▆▆▆▆` |
| 🟢 Arthaus | 3 | 3 | 24/1 | 4 | a mano | `▂▂▂▂▂▂_████▅▄▄▄▄▄▃▃▃▃▃▅▅▄▄▃▃` |
| 🟡 Cine York | 3 | 3 | 23/1 | 14 | a mano | `▄▄█▇▇▆▆▆▆▆▆▆▅▅▅▅▄▄▄▄▃▃▃▃▂▂▂▁` |
| 🟡 Centro Cultural Recoleta | 2 | 2 | 27/12 | 7 | 7 de 7 días | `▃▃▃▅██▇▇▇▇▇▆▆▆▆▆▆▆▅▄▄▄▄▄▃▃▂▂` |
| 🟢 Cineclub Farus | 2 | 2 | 23/12 | 4 | 7 de 7 días | `▅▅▄▄____██████▇▇▅▅▅▅▅▅▅▃▃▃▃▃` |
| 🟢 Museo Moderno | 2 | 2 | 17/1 | 0 | a mano | `______________________██████` |
| 🟡 Sala Lúcida | 1 | 1 | 16/1 | 11 | 7 de 7 días | `▇▇▇▇█▇▇▇▇▇▇▇▇██▇▇▇██▇▇▇▆▆▃▃▂` |
| 🟢 Universidad del Cine | 1 | 1 | 19/1 | 0 | a mano | `█▇▄▃__________________▁▁▁▁▁▁` |
| 🔴 Bellas Artes | 0 | 0 |  | 0 | 0 de 7 días | `████▅_______________________` |
| 🔴 Biblioteca del Congreso | 0 | 0 |  | 0 |  | `▆▃▃█████▆▆▃▃▃▃▃▃▃___________` |
| 🔴 CCK | 0 | 0 |  | 0 |  | `█████▅_▇▇▇▇▇▇▄▄▄▄▄▄▄________` |
| 🟡 CEA | 0 | 0 |  | 4 | 6 de 6 días | `███▆▅▃__▃█▆▅▃▅▅▅▅▅▃▃████▆▅▃_` |
| 🟡 Casa de la Lectura y la Escritura | 0 | 0 |  | 0 | 0 de 1 días | `██▃▆▆▆▆▆▆▆▃▃▃▃▃▃▃___________` |
| 🔴 Centro Cultural 25 de Mayo | 0 | 0 |  | 1 | 5 de 5 días | `██▆▆▅▄▄▄▃▃▃▃▃▂▂▂▂▂▂▂▂▂▂▂▂▂__` |
| 🟡 Centro Cultural Munro | 0 | 0 |  | 3 | 6 de 6 días | `▃▃█▇▇▇▆▆▆▆▆▆▆▅▅▅▅▄▄▄▃▃▃▃▂▂▂_` |
| 🔴 Centro Cultural de la Cooperación | 0 | 0 |  | 0 |  | `____________________________` |
| 🔴 Cineclub Turdera | 0 | 0 |  | 0 | 3 de 3 días | `████__________________███___` |
| 🔴 Filo Cine | 0 | 0 |  | 0 |  | `▅▄█▇▅▅▅▅▅▄▃▂▂▂▂▂▂▂__________` |
| 🔴 Lumiton | 0 | 0 |  | 1 | 2 de 2 días | `▅▅██████████▅▅▅▅▅▅▅▅▅▅▅_____` |
| 🔴 Sala Lugones | 0 | 0 |  | 0 |  | `██▇█▇▇▆▆▆▅▅▅▄▃▃▃▃▂▂▁________` |
| 🔴 Videoclub Ichi | 0 | 0 |  | 1 | 4 de 4 días | `_______________██████████___` |
| 🟢 Hoyts Abasto | 397 | 9 | 6/1 | 717 | 7 de 7 días | `▄▆▆▅▇▇▆██▇██▇▇▇███▇▇▇▇▆▆▆▅▅▄` |
| 🟢 Hoyts Dot | 319 | 6 | 6/1 | 561 | 7 de 7 días | `▄▄▆▆▇▆▆▅█▇██▇▇▆▇▇█▇▇▆▆▆▅▆▅▅▄` |
| 🟢 Cinemark Palermo | 275 | 8 | 6/1 | 627 | 7 de 7 días | `▄▄▆▆▇▆▆██▇█▇▇▆▆███▇▇▇▇▆▆▅▅▄▄` |
| 🟢 Cinemark Puerto Madero | 249 | 8 | 6/1 | 516 | 7 de 7 días | `▄▆▆▆▇▆▆██▇▇█▇▇▇████▇▇▇▆▆▆▅▅▄` |
| 🟢 Cinemark Caballito | 205 | 6 | 6/1 | 377 | 7 de 7 días | `▄▄▆▅▆▆▅█▇███▇▇▆█▇██▇▇▇▆▆▆▅▅▄` |
| 🔴 Multiplex Pilar | 63 | 2 | 23/12 | 180 | caída hace 20 días | `█▇▇▇▆▆▅█▇▇▆▆▅▅▄▄▃▃▃▃▃▃▃▃▃▂▂▂` |
| 🔴 Multiplex Canning | 57 | 1 | 23/12 | 168 | caída hace 20 días | `██▇▇▆▆▅██▇▇▆▆▅▅▄▄▄▄▄▄▄▄▃▃▃▂▂` |
| 🔴 Multiplex Lavalle | 51 | 2 | 23/12 | 146 | caída hace 20 días | `█▇▇▆▆▆▅█▇▇▆▆▅▅▄▄▃▃▃▃▃▃▃▃▃▂▂▂` |
| 🟢 Cinépolis Recoleta | 45 | 8 | 21/12 | 28 | 7 de 7 días | `▇▇▅▇▇██▆██▇▇▇██▇▆▅▅▅▅▅▃▂█▇▇█` |
| 🔴 Multiplex Belgrano | 42 | 2 | 23/12 | 126 | caída hace 20 días | `█▇▇▆▆▅▅█▇▇▆▆▅▄▄▃▃▃▃▃▃▃▂▂▂▂▂▂` |
| 🔴 Cines Pixel | 33 | 2 | 23/12 | 103 | 7 de 7 días | `▃▆▆▅▅▄▃▇▆▆▅▅▄▃▂▂█▇▇▆▅▅▄▄▄▃▃▂` |
| 🟢 Showcase Belgrano | 31 | 6 | 21/12 | 38 | 7 de 7 días | `▆▆█▆▆▆▆▆▆▆▆▆▆▆▆▆▆▆▆▆▆▅▆▅▅▅▅▅` |
| 🔴 Cinépolis Houssay | 15 | 2 | 21/12 | 17 | 7 de 7 días | `▇▇▇▇███▅████████▇█▇██▆▆▃▇▇▇▇` |

Sin funciones y sin nada que marcar (salas de festival o que programan cada tanto): Atlas Caballito (desde el 29/11), Avalon (desde el 21/11), Biblioteca Nacional (desde el 15/12), Casa del Bicentenario (desde el 29/11), Centro Cultural Leopoldo Marechal (desde el 8/11), Cineclub Florida (desde el 3/12), Club Lucero (desde el 27/11), Escuela Da Vinci (desde el 31/10), Espacio INCAA Morón (desde el 29/11), FADU (desde el 7/10), LABA (desde el 17/11), La Tomada (desde el 28/11).

### Madrid

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🔴 Cines Ideal | 289 | 19 | 16/2 | 86 | caída hace 1 día | `▅▇▇▆▆▅▄██▇▇▆▅▅▄▃▃▂▂▂▂▂▂▂▂▂▇▆` |
| 🟢 Cines Princesa | 133 | 16 | 26/12 | 123 | 7 de 7 días | `▃▇▇▇▆▅▅█▇▇▇▆▅▄▆▇▇▆▅▅▄▇▇▇▆▆▅▄` |
| 🟢 Renoir Plaza de España | 70 | 6 | 24/12 | 79 | 7 de 7 días | `▃▇▇▇▆▅▅█▇▇▇▆▅▅▄▇▇▇▆▅▄▄▇▇▇▆▅▄` |
| 🟢 Renoir Retiro | 56 | 5 | 24/12 | 64 | 7 de 7 días | `▆▆▇▇▆▅▄█▇▇▇▆▆▅▄▇▇▇▆▆▅▄▇▇▇▆▅▄` |
| 🟢 Embajadores Glorieta | 53 | 30 | 21/2 | 50 | 7 de 7 días | `▄▇▇▆▆▅▄██▇▇▆▆▅▄▇▇▆▆▅▄▇▇▇▆▆▅▄` |
| 🟢 Cines Callao | 50 | 3 | 31/1 | 39 | 7 de 7 días | `▄▆▅▅▅▅▄▃▆▅▅▄▄▃▃▂██▇▇▆▆▅▅▇▆▆▇` |
| 🟢 Golem Madrid | 49 | 10 | 23/12 | 60 | 7 de 7 días | `▄███▇▆▅▄███▇▆▅▄▃██▇▆▅▄██▇▆▅▄` |
| 🟢 Cineteca Madrid | 47 | 41 | 31/1 | 34 | 7 de 7 días | `██▇██▇▇▇█▇▇▇▇▆▆▆▆▆▆▅▄▆▆▆▆▆▅▅` |
| 🟢 Embajadores Ercilla | 42 | 20 | 11/1 | 45 | 7 de 7 días | `▄▇▆▇▆▅▅██▇▇▇▆▅▄▇▆▆▅▄▄▆▆▆▅▅▄▃` |
| 🟢 Artistic Metropol | 22 | 11 | 24/12 | 46 | 7 de 7 días | `▅▇▆▆▅▅▅▅█▇▆▆▅▄▃▆▅▅▄▄▆▆▇▆▅▅▄▄` |
| 🟢 Cine Estudio | 18 | 8 | 3/1 | 18 | 7 de 7 días | `▅▇▆▅▅▄▄▄▅▅▇█▇▇▆▆▇▆▅▅▄▄▄▅▆▆▅▄` |
| 🟢 Sala Equis | 16 | 7 | 30/12 | 29 | 7 de 7 días | `▂▂███▇▇▇▇▇▇▆▆▆▆▅▅▅▅▄▄▄▄▄▃▃▃▃` |
| 🟢 Cine Doré | 15 | 15 | 30/12 | 33 | 7 de 7 días | `▃▄▃█████▇▇▆▂▂▆▆▆▅▅▅▅▄▄▄▄▃▃▃▃` |
| 🔴 Museo Reina Sofía | 0 | 0 |  | 0 | 0 de 1 días | `███▇▅▅▅▅▅▅▅▅▅▅▅▅▅▄▃_________` |

---

Generado por `scripts/audit.py`. Para correrlo a mano: `cd ~/cines && python3 scripts/audit.py`. Para que los agentes revisen y arreglen lo que encontró: `/auditoria` en Claude.
