# Auditoría de la cartelera, martes 29 de diciembre

## 🔴 Hay 19 cosas para mirar, 5 nuevas

Datos de hace 14 h. Buenos Aires: 24 salas y 939 funciones. Madrid: 13 salas y 585 funciones.

## Nuevo esta semana

- **Cine Lorca** (fuentes): lleva 7 días sin ninguna función (traía ~20 por día). Revisá su scraper.
- **Cineclub Farus** (fuentes): lleva 5 días sin ninguna función (traía ~2 por día), pero la fuente publica 2 eventos por venir en Central Ticket. El scraper se rompió.
- **Multiplex Canning** (fuentes): lleva 5 días sin ninguna función (traía ~97 por día). Revisá su scraper.
- **Multiplex Lavalle** (fuentes): lleva 5 días sin ninguna función (traía ~85 por día). Revisá su scraper.
- **Multiplex Pilar** (fuentes): lleva 5 días sin ninguna función (traía ~107 por día). Revisá su scraper.

## Sigue abierto

Ya salió en un informe anterior y todavía no se arregló.

### Buenos Aires

- **Multiplex Belgrano** (fuentes, desde el 3/12): publica 4 funciones pero su fuente no contesta hace 27 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Bellas Artes** (fuentes, desde el 29/11): lleva 31 días sin ninguna función (traía ~3 por día), y su scraper avisa: la agenda del museo no contestó (HTTP 403).
- **Biblioteca del Congreso** (fuentes, desde el 11/12): lleva 19 días sin ninguna función (traía ~2 por día), pero la fuente publica 1 ítems en la listing. El scraper se rompió.
- **CCK** (fuentes, desde el 14/12): lleva 16 días sin ninguna función (traía ~4 por día), y la fuente tampoco nos deja sondearla (HTTP 403). No es el parser: es acceso al sitio. Revisá que el proxy de scraping siga vivo.
- **Centro Cultural 25 de Mayo** (fuentes, desde el 20/12): lleva 9 días sin ninguna función (traía ~1 por día), pero la fuente publica 5 ítems en la listing. El scraper se rompió.
- **Centro Cultural Munro** (fuentes, desde el 21/12): lleva 8 días sin ninguna función (traía ~2 por día). Revisá su scraper.
- **Centro Cultural de la Cooperación** (fuentes, desde el 16/11): lleva 41 días sin ninguna función (traía ~2 por día). Revisá su scraper.
- **Cineclub Turdera** (fuentes, desde el 28/11): lleva 10 días sin ninguna función (traía ~1 por día). Revisá su scraper.
- **Filo Cine** (fuentes, desde el 12/12): lleva 18 días sin ninguna función (traía ~5 por día). Revisá su scraper.
- **Lumiton** (fuentes, desde el 17/12): lleva 12 días sin ninguna función (traía ~1 por día). Revisá su scraper.
- **Sala Lugones** (fuentes, desde el 14/12): lleva 16 días sin ninguna función (traía ~36 por día). Revisá su scraper.
- **Videoclub Ichi** (fuentes, desde el 19/12): lleva 10 días sin ninguna función (traía ~1 por día). Revisá su scraper.

### Madrid

- **Cines Ideal** (fuentes, desde el 16/11): publica 126 funciones pero su fuente no contesta hace 8 días: yelmocines.es no devolvió la cartelera (¿Cloudflare?). Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Museo Reina Sofía** (fuentes, desde el 13/12): lleva 17 días sin ninguna función (traía ~4 por día). Revisá su scraper.

## Qué cambió desde la semana pasada

- **Multiplex Pilar** desapareció: 42 → 0 funciones.
- **Cinépolis Recoleta** desapareció: 39 → 0 funciones.
- **Multiplex Canning** desapareció: 38 → 0 funciones.
- **Multiplex Lavalle** desapareció: 34 → 0 funciones.
- **Showcase Belgrano** desapareció: 31 → 0 funciones.
- **Cinépolis Houssay** desapareció: 15 → 0 funciones.
- **CEA** desapareció: 2 → 0 funciones.
- **Centro Cultural Recoleta** desapareció: 2 → 0 funciones.
- …y 6 cines más con cambios de tamaño parecido (corré `python3 scripts/audit.py` para verlos).
- **Renoir Retiro** (Madrid) bajó bastante: 96 → 38 funciones.
- **Sala Equis** (Madrid) bajó bastante: 16 → 4 funciones.
- **Cine Doré** (Madrid) subió bastante: 15 → 68 funciones.
- Se resolvió: Multiplex Canning: publica 368 funciones pero no scrapeó ninguna en la última corrida: la fuente no contestó. Lo que se ve es… (estaba desde el 3/12)
- Se resolvió: Multiplex Lavalle: publica 395 funciones pero no scrapeó ninguna en la última corrida: la fuente no contestó. Lo que se ve es… (estaba desde el 3/12)
- Se resolvió: Multiplex Pilar: publica 471 funciones pero no scrapeó ninguna en la última corrida: la fuente no contestó. Lo que se ve es… (estaba desde el 3/12)
- Se resolvió: Multiplex Canning: sólo 2 película(s) distinta(s) en 166 funciones. Una sala de cadena nunca tiene tan poco: se está… (estaba desde el 15/12)
- Se resolvió: Multiplex Lavalle: sólo 2 película(s) distinta(s) en 144 funciones. Una sala de cadena nunca tiene tan poco: se está… (estaba desde el 15/12)
- Se resolvió: Multiplex Pilar: sólo 2 película(s) distinta(s) en 178 funciones. Una sala de cadena nunca tiene tan poco: se está… (estaba desde el 15/12)
- Se resolvió: Cine Gaumont: publica 26 funciones pero no scrapeó ninguna en la última corrida: la API no contestó el 21/12. Lo que se… (estaba desde el 21/12)
- Se resolvió: Cacodelphia: tiene 58 funciones publicadas pero ninguna para hoy ni para mañana, y las últimas 4 semanas siempre tuvo… (estaba desde el 24/12)
- Se resolvió: MALBA: tiene 35 funciones publicadas pero ninguna para hoy ni para mañana, y las últimas 4 semanas siempre tuvo… (estaba desde el 24/12)
- Se resolvió: Cine Doré: tiene 73 funciones publicadas pero ninguna para hoy ni para mañana, y las últimas 4 semanas siempre tuvo… (estaba desde el 24/12)
- Se resolvió: Cine Estudio: tiene 18 funciones publicadas pero ninguna para hoy ni para mañana, y las últimas 4 semanas siempre tuvo… (estaba desde el 24/12)
- Se resolvió: Cineteca Madrid: tiene 58 funciones publicadas pero ninguna para hoy ni para mañana, y las últimas 4 semanas siempre tuvo… (estaba desde el 24/12)
- Se resolvió: Amorina: hay actividades que no son películas (1 caso). Se descartan en el scraper o en manual_screenings.json. Por… (estaba desde el 15/12)
- Se resolvió: Showcase Belgrano: sólo 1 película(s) distinta(s) en 1 funciones. Una sala de cadena nunca tiene tan poco: se está publicando… (estaba desde el 25/12)
- Se resolvió: Sala Lúcida: tiene 1 función publicada pero ninguna para hoy ni para mañana, y las últimas 4 semanas siempre tuvo para… (estaba desde el 23/12)
- Se resolvió: Embajadores Glorieta: el título trae el ciclo pegado adelante (9 casos). El scraper tiene que partirlo: el ciclo a su columna y… (estaba desde el 16/11)
- Se resolvió: Sala Equis: publica 10 funciones pero no scrapeó ninguna en la última corrida: la home no carga: <urlopen error timed… (estaba desde el 20/12)
- Se resolvió: Cine York: tiene 3 funciones publicadas pero ninguna para hoy ni para mañana, y las últimas 4 semanas siempre tuvo… (estaba desde el 23/12)
- Se resolvió: Cinépolis Houssay: sólo 2 película(s) distinta(s) en 8 funciones. Una sala de cadena nunca tiene tan poco: se está publicando… (estaba desde el 18/12)

## Festivales

- **Caligari Autores** (30 dic al 31 ene, empieza mañana): 30 funciones por delante en 2 salas. Tiene 1 cosa para mirar.
- **MADO** (14 al 24 ene, empieza en 16 días): 64 funciones por delante en 8 salas. Tiene 2 cosas para mirar.
- En el radar y sin cargar: **Festival Lumière en Buenos Aires** (suele ser en febrero).

## Parte de los agentes

Cada uno tiene una sola cosa a cargo y entrega su parte aunque no tenga nada que decir.

| Agente | Qué cuida | Qué revisó | Resultado |
|---|---|---|---|
| Frescura | que el scrape corra todos los días y las stories salgan | 2 carteleras; las stories de 7 días; 93 corridas de 5 workflows en la semana | ✅ sin novedades |
| Fuentes | que ninguna sala se caiga, se quede corta o viva de caché | 60 salas de Buenos Aires con 17 sondas y 120 días de historial; 14 salas de Madrid y 98 días de historial | 🔴 19 para mirar y 🟡 11 pendientes |
| Categorías | que cada dato esté en su casillero: película, ciclo, director, sala | 939 funciones de Buenos Aires contra 25 reglas; 585 funciones de Madrid contra 25 reglas; el padrón de index.html (59 salas) | 🟡 10 pendientes |
| Festivales | que ninguno se pase y que los cargados sigan al día | 18 festivales del registro (2 vigentes), 24 del radar y 1 web | 🟡 4 pendientes |
| Fichas | que cada función tenga sus datos y estén bien escritos | 939 funciones de Buenos Aires; 585 funciones de Madrid | 🟡 8 pendientes |

## Pendientes de siempre

Cosas que no rompen la web pero degradan la ficha. Están acá para que no se olviden, no para arreglarlas hoy.

### Festivales y funcionamiento

- **MADO**: 13 programas sin lista de películas («Bajo dos banderas», «Taller de Cine Minero. Un cine a ras de tierra. Programa 1», «Óxido de hierro – Rescates del IDAC», «Taller de Cine Minero. Un cine a ras de tierra. Programa 2»…): mirar si el festival ya la publicó para cargarlas una por una
- **MADO**: en el registro le falta la web
- **Caligari Autores**: en el registro le falta las fechas
- **Festival Lumière en Buenos Aires**: suele ser en febrero y el registro no tiene su próxima edición: buscar si ya anunció fechas.

### Buenos Aires

- **Cinema Club Lomas de Zamora** publica 5 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cinema Club Recoleta** publica 4 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cinema Club Palermo** publica 3 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Biblioteca Nacional** lleva 13 días sin ninguna función (traía ~1 por día) y su sonda tampoco ve nada publicado. Si el cine sigue programando, cambió dónde publica: hay que mirar la sonda y el scraper.
- **CEA** lleva 1 día sin ninguna función (traía ~2 por día); entra y sale del cero seguido, puede que no haya programado.
- **Casa de la Lectura y la Escritura** lleva 19 días sin ninguna función (traía ~2 por día) y su sonda tampoco ve nada publicado. Si el cine sigue programando, cambió dónde publica: hay que mirar la sonda y el scraper.
- **Centro Cultural Recoleta** lleva 1 día sin ninguna función (traía ~2 por día); entra y sale del cero seguido, puede que no haya programado.
- Títulos con el año o la duración pegados (1 caso) en Cinema Club Lomas de Zamora. Limpiar en el scraper. Por ejemplo: 03/01 20:00: «OBSESION (2026) - DOMING0 3/1 - 20:00hs»
- Títulos con un día o una hora adentro (1 caso) en Cinema Club Lomas de Zamora. Limpiar en el scraper. Por ejemplo: 03/01 20:00: «OBSESION (2026) - DOMING0 3/1 - 20:00hs»
- Títulos con un tramo en mayúsculas (2 casos) en Cine Helios (2). Pasarlos por run._fix_caps. Por ejemplo: 07/01 21:00: «CLUB NIPÓN-NINJA SCROLL de Yoshiaki Kawajiri 1993»; 21/01 21:00: «CLUB NIPÓN-VAMPIRE HUNTER D de Toyoo Ashida 1985»
- Directores de relleno («Desconocido», «Varios») (1 caso, 6 funciones) en Hasta Trilce. Mejor vacío. Por ejemplo: «Película sorpresa»: «Desconocido»
- Dos títulos en el mismo horario: Centro Cultural Borges ×5. Ejemplo (Centro Cultural Borges): 2026-12-30 19:00: 'Alfredo Arias, el hombre de las mil y una cabezas' vs 'Fantarias'
- Sin link de entradas: MALBA ×29, Museo del Cine ×22, Arthaus ×3, Cine York ×3, Hasta Trilce ×2, Museo Moderno ×2, Universidad del Cine ×1. Ejemplo (MALBA): Ciudad de María
- 12 funciones sin link de Letterboxd: Cine York (2/3), Hasta Trilce (6/8), Museo Moderno (2/2), Sala Lúcida (1/1), Universidad del Cine (1/1).
- 1 título sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Cinema Club Lomas de Zamora: «OBSESION (2026) - DOMING0 3/1 - 20:00hs».

### Madrid

- **Golem Madrid** está por debajo de lo habitual: 28 funciones de 7 películas, contra ~74 de siempre.
- **Artistic Metropol** está por debajo de lo habitual: 11 funciones de 9 películas, contra ~31 de siempre.
- **Sala Equis** está por debajo de lo habitual: 4 funciones de 4 películas, contra ~16 de siempre.
- Se quedan sin programación entre hoy y mañana: Sala Equis (hasta el 30/12; suele tener ~16 días por delante). Si su web ya publicó lo que sigue, el scraper no lo está viendo.
- Títulos con la versión o el tipo de sesión pegados (VOSE, 35 mm) (2 casos) en Artistic Metropol, Cine Doré. Limpiar en el scraper. Por ejemplo: 29/12 12:00: «RUEGA POR NOSOTRAS Sesión Teta»; 26/01 17:30: «Subtitulado AccesibleSesión con presentación CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS ·CI- CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS ·CI- Imagen de portada: Bronco Billy (Clint Eastwood, 1980) se proyectará el sábado 9 a las 19.00 H. y el viernes 22 a las 20.30 H. en el Cine Doré DD DOMINGO 31DDDDD DD CLINT EASTWOOD SOBRE LA MARCHA EL AVENTURERO DE MEDIANOCHE»
- Títulos con el año o la duración pegados (1 caso) en Cine Doré. Limpiar en el scraper. Por ejemplo: 26/01 17:30: «Subtitulado AccesibleSesión con presentación CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS ·CI- CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS ·CI- Imagen de portada: Bronco Billy (Clint Eastwood, 1980) se proyectará el sábado 9 a las 19.00 H. y el viernes 22 a las 20.30 H. en el Cine Doré DD DOMINGO 31DDDDD DD CLINT EASTWOOD SOBRE LA MARCHA EL AVENTURERO DE MEDIANOCHE»
- Títulos con un día o una hora adentro (1 caso) en Cine Doré. Limpiar en el scraper. Por ejemplo: 26/01 17:30: «Subtitulado AccesibleSesión con presentación CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS ·CI- CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS CICLOS ·CI- Imagen de portada: Bronco Billy (Clint Eastwood, 1980) se proyectará el sábado 9 a las 19.00 H. y el viernes 22 a las 20.30 H. en el Cine Doré DD DOMINGO 31DDDDD DD CLINT EASTWOOD SOBRE LA MARCHA EL AVENTURERO DE MEDIANOCHE»
- Títulos con un tramo en mayúsculas (3 casos) en Artistic Metropol (2), Cine Doré. Pasarlos por run._fix_caps. Por ejemplo: 29/12 12:00: «RUEGA POR NOSOTRAS Sesión Teta»; 02/01 20:15: «LA QUIMERA DEL ORO con piano en directo con Federico Lechner»
- Directores de relleno («Desconocido», «Varios») (2 casos) en Cineteca Madrid (2). Mejor vacío. Por ejemplo: «Adiós al lenguaje»: «Varios autores»; «CIMA Proyecta: María y los demás + El palacio de la luna»: «Varias autoras»
- Directores con años o duraciones adentro (1 caso, 2 funciones) en Cine Doré. El scraper leyó la ficha entera. Por ejemplo: «No Time To Think + Dont Look Back Ben Creech, D.a. Pennebaker,»: «2026»
- Dos títulos en el mismo horario: Cines Princesa ×37, Golem Madrid ×12, Renoir Retiro ×8, Renoir Plaza de España ×5, Cineteca Madrid ×3, Embajadores Glorieta ×3, Embajadores Ercilla ×2, Artistic Metropol ×1, Cine Doré ×1. Ejemplo (Cines Princesa): 2026-12-29 15:45: 'Club Kid' vs 'Puedes verlo todo'
- 27 funciones sin director: Cines Callao (27/34).
- 27 funciones sin link de Letterboxd: Cines Callao (27/34).
- 2 títulos sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Cines Callao: «Salta Conmigo»; Cineteca Madrid: «Capítulo XXXVII: Botánica musical (sonidos que florecen)».

## Tablero de fuentes

Cómo viene cada sala: funciones publicadas, hasta qué día llega su programación, cuántas tenía hace una semana, cuántos de los últimos días contestó su fuente, y una barrita por día de las últimas cuatro semanas.

### Buenos Aires

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🟢 Cine Gaumont | 51 | 30 | 31/1 | 47 | 6 de 7 días | `█▇▇▆▅▄▃▃▆▆▅▄▄▃█▇▆▅▅▄▂▄▃▂▆▆▆▅` |
| 🟢 Cacodelphia | 43 | 14 | 30/1 | 43 | 7 de 7 días | `▃█▇▆▆▅▄▃▆▅▅▄▃▃▃▆▅▅▆▆▅▅▇▆▆▆▆▅` |
| 🟢 MALBA | 29 | 28 | 24/1 | 35 | a mano | `▆▇▂▇▆▆▅▅▅▅▅▅▄▄▄███▇▇▆▆▆▆▆▆▆▅` |
| 🟢 Centro Cultural Borges | 23 | 15 | 19/2 | 22 | 7 de 7 días | `▆▆▆▆▆▆▅▅▆▆▆▅▅▄▄▅▅▅▆▅▅▇████▇▇` |
| 🟢 Museo del Cine | 22 | 22 | 24/1 | 22 | a mano | `█████▅_________█████████████` |
| 🟢 Cine Cosmos | 16 | 8 | 30/12 | 16 | 7 de 7 días | `▃▂▇▆▅▄▄▃▂█▇▆▅▄▃▂█▇▆▅▄▃▂▆▆▆▅▄` |
| 🟢 Cine Helios | 13 | 11 | 31/1 | 13 | 7 de 7 días | `___________▂▃▃▃▃▃███████████` |
| 🟢 Hasta Trilce | 8 | 3 | 27/1 | 4 | 7 de 7 días | `▄▃▃▃▃▃▃▃___▅▅▅▅▅▅▅▅▅▅▅▃▃████` |
| 🟡 Cinema Club Lomas de Zamora | 5 | 4 | 6/1 | 6 | 7 de 7 días | `▅▅▄▇▇▇▆▆▄▂▄▄▄▃▃▄█▇▆▆▅▅▆▅▅▅▅▄` |
| 🟡 Cinema Club Recoleta | 4 | 4 | 3/1 | 8 | 7 de 7 días | `▃▃▃▅▇▇▇▅▅▃▅▅▅▅▃▃█████▇▇▅▅▅▅▅` |
| 🟢 Arthaus | 3 | 3 | 24/1 | 3 | a mano | `████▅▄▄▄▄▄▃▃▃▃▃▅▅▄▄▃▃▃▃▃▃▃▃▃` |
| 🟢 Cine York | 3 | 3 | 23/1 | 3 | a mano | `████▇▇▆▆▆▆▅▅▅▃▃▄▃▃▂▂▂▂▂▂▂▂▂▂` |
| 🟡 Cinema Club Palermo | 3 | 3 | 3/1 | 5 | 7 de 7 días | `▄▅▄███▇▆▆▅▆▅▅▄▄▅▅▅▅▅▄▄▄▂▃▃▃▃` |
| 🟢 Amorina | 2 | 2 | 31/12 | 5 | 7 de 7 días | `█▇▇▇▇▇▇▇▆▆▅▅▄▅▅▅▄▄▄▄▄▄▄▃▃▃▂▂` |
| 🟢 Museo Moderno | 2 | 2 | 17/1 | 2 | a mano | `_______________█████████████` |
| 🟢 Sala Lúcida | 1 | 1 | 16/1 | 1 | 7 de 7 días | `▇▇▇▇▇▇██▇▇▇██▇▇▇▆▆▃▃▂▂▂▂▂▂▂▂` |
| 🟢 Universidad del Cine | 1 | 1 | 19/1 | 1 | a mano | `_______________█████████████` |
| 🔴 Bellas Artes | 0 | 0 |  | 0 | 0 de 7 días | `____________________________` |
| 🟡 Biblioteca Nacional | 0 | 0 |  | 0 |  | `█▆▆▆▆▆▆▆▆▆▃▃▃▃▃_____________` |
| 🔴 Biblioteca del Congreso | 0 | 0 |  | 0 |  | `█▆▆▃▃▃▃▃▃▃__________________` |
| 🔴 CCK | 0 | 0 |  | 0 |  | `██████▅▅▅▅▅▅▅_______________` |
| 🟡 CEA | 0 | 0 |  | 2 | 6 de 6 días | `_▃█▆▅▃▅▅▅▅▅▃▃████▆▅▃_▅▅▅▅▅▃_` |
| 🟡 Casa de la Lectura y la Escritura | 0 | 0 |  | 0 | 0 de 3 días | `███▅▅▅▅▅▅▅__________________` |
| 🔴 Centro Cultural 25 de Mayo | 0 | 0 |  | 0 |  | `█▆▆▆▆▆▃▃▃▃▃▃▃▃▃▃▃▃▃_________` |
| 🔴 Centro Cultural Munro | 0 | 0 |  | 0 |  | `███▇▇▇▆▆▆▆▅▅▅▃▃▃▃▃▃▃________` |
| 🟡 Centro Cultural Recoleta | 0 | 0 |  | 2 | 6 de 6 días | `████▇▇▆▆▆▇▆▅▅▄▄▄▄▃▃▂▂▂▂▂▂▂▁_` |
| 🔴 Centro Cultural de la Cooperación | 0 | 0 |  | 0 |  | `____________________________` |
| 🔴 Cine Lorca | 0 | 0 |  | 0 |  | `▄▂_▇▆▅▄▂▂▃▂▂▂▂▂▂_█▇▆▂_______` |
| 🔴 Cineclub Farus | 0 | 0 |  | 2 | 2 de 2 días | `_██████▇▇▅▅▅▅▅▅▅▃▃▃▃▃▃▃_____` |
| 🔴 Cineclub Turdera | 0 | 0 |  | 0 |  | `_______________███__________` |
| 🔴 Filo Cine | 0 | 0 |  | 0 |  | `█▇▆▅▃▃▃▃▃▃▂_________________` |
| 🔴 Lumiton | 0 | 0 |  | 0 |  | `█████▅▅▅▅▅▅▅▅▅▅▅____________` |
| 🔴 Sala Lugones | 0 | 0 |  | 0 |  | `██▇▇▆▅▄▄▄▄▃▂▂_______________` |
| 🔴 Videoclub Ichi | 0 | 0 |  | 0 |  | `________██████████__________` |
| 🟢 Hoyts Dot | 178 | 7 | 6/1 | 293 | 7 de 7 días | `▅█▇██▇▇▆▇▇█▇▇▆▆▆▅▆▅▅▄▄▅▄▄▄▄▃` |
| 🟢 Hoyts Abasto | 164 | 7 | 6/1 | 324 | 7 de 7 días | `██▇██▇▇▇███▇▇▇▇▆▆▆▅▅▄▄▄▄▄▃▃▃` |
| 🟢 Cinemark Palermo | 133 | 7 | 6/1 | 413 | 7 de 7 días | `██▇█▇▇▆▆███▇▇▇▇▆▆▅▅▄▄▅▄▄▄▄▃▃` |
| 🟢 Cinemark Puerto Madero | 111 | 7 | 6/1 | 333 | 7 de 7 días | `██▇▇█▇▇▇████▇▇▇▆▆▆▅▅▄▅▄▄▄▃▃▃` |
| 🟢 Cinemark Caballito | 96 | 5 | 6/1 | 259 | 7 de 7 días | `█▇███▇▇▆█▇██▇▇▇▆▆▆▅▅▄▅▅▄▄▄▃▃` |
| 🟢 Cines Pixel | 24 | 4 | 30/12 | 76 | 7 de 7 días | `▇▆▆▅▅▄▃▂▂█▇▇▆▅▅▄▄▄▃▃▂▄▄▄▄▄▃▃` |
| 🔴 Multiplex Belgrano | 4 | 4 | 26/1 | 32 | caída hace 27 días | `█▇▇▆▆▅▄▄▃▃▃▃▃▃▃▂▂▂▂▂▂▁▁▁▁▁▁▁` |
| 🔴 Multiplex Canning | 0 | 0 |  | 38 | 0 de 2 días | `██▇▇▆▆▅▅▄▄▄▄▄▄▄▄▃▃▃▂▂▂▁_____` |
| 🔴 Multiplex Lavalle | 0 | 0 |  | 34 | 0 de 2 días | `█▇▇▆▆▅▅▄▄▃▃▃▃▃▃▃▃▃▂▂▂▂▁_____` |
| 🔴 Multiplex Pilar | 0 | 0 |  | 42 | 0 de 2 días | `█▇▇▆▆▅▅▄▄▃▃▃▃▃▃▃▃▃▂▂▂▂▁_____` |

Sin funciones y sin nada que marcar (salas de festival o que programan cada tanto): Atlas Caballito (desde el 29/11), Avalon (desde el 21/11), Casa del Bicentenario (desde el 29/11), Centro Cultural Leopoldo Marechal (desde el 8/11), Cineclub Florida (desde el 3/12), Club Lucero (desde el 27/11), Escuela Da Vinci (desde el 31/10), Espacio INCAA Morón (desde el 29/11), FADU (desde el 7/10), LABA (desde el 17/11), La Tomada (desde el 28/11), Cinépolis Houssay (desde el 28/12), Cinépolis Recoleta (desde el 28/12), Showcase Belgrano (desde el 28/12).

### Madrid

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🔴 Cines Ideal | 126 | 11 | 16/2 | 252 | caída hace 8 días | `██▇▇▆▅▅▄▃▃▂▂▂▂▂▂▂▂▂▇▆▅▅▄▄▄▄▃` |
| 🟢 Cines Princesa | 85 | 13 | 31/12 | 95 | 7 de 7 días | `█▇▇▇▆▅▄▆▇▇▆▅▅▄▇▇▇▆▆▅▄▃▆▆▆▅▄▄` |
| 🟢 Cine Doré | 68 | 42 | 30/1 | 15 | 7 de 7 días | `▇▇▆▆▂▁▆▆▆▅▅▅▄▄▄▄▃▃▃▃▂▂▂█████` |
| 🟢 Cineteca Madrid | 54 | 48 | 31/1 | 61 | 7 de 7 días | `████▇▇▇▇▇▇▇▆▅▄▇▆▆▆▆▆▆▇▇▇▇▇▆▆` |
| 🟢 Renoir Plaza de España | 50 | 7 | 31/12 | 50 | 7 de 7 días | `█▇▇▇▆▅▅▄▇▇▇▆▅▄▄▇▇▇▆▅▄▃▆▆▆▆▅▄` |
| 🟢 Embajadores Glorieta | 42 | 25 | 28/2 | 43 | 7 de 7 días | `██▇▇▆▆▅▄▇▇▆▆▅▄▇▇▇▆▆▅▄▄▇▇▇▆▆▄` |
| 🟢 Renoir Retiro | 38 | 7 | 31/12 | 96 | 7 de 7 días | `█▇▇▇▆▆▅▄▇▇▇▆▆▅▄▇▇▇▆▅▄▆▆▆▆▆▅▄` |
| 🟢 Cines Callao | 34 | 2 | 31/1 | 44 | 7 de 7 días | `▃▅▅▅▄▄▃▃▂██▇▆▆▅▅▅▇▆▅▇▇█▇▇▇▆▆` |
| 🟢 Embajadores Ercilla | 33 | 18 | 12/1 | 35 | 7 de 7 días | `██▇▇▇▆▅▄▇▆▆▅▄▄▆▆▆▅▅▄▃▃▆▆▆▅▄▄` |
| 🟡 Golem Madrid | 28 | 7 | 30/12 | 32 | 7 de 7 días | `▄███▇▆▅▄▃██▇▆▅▄██▇▆▅▄▃▆▆▆▅▄▃` |
| 🟢 Cine Estudio | 12 | 9 | 10/1 | 18 | 7 de 7 días | `▄▅▅▇█▇▇▆▆▇▆▅▅▄▄▄▅▆▆▅▄▄▄▄▄▄▄▃` |
| 🟡 Artistic Metropol | 11 | 9 | 2/1 | 14 | 7 de 7 días | `▅█▇▆▆▅▄▃▆▅▅▄▄▆▆▇▆▅▅▄▄▃▅▅▅▄▄▃` |
| 🟡 Sala Equis | 4 | 4 | 30/12 | 16 | 7 de 7 días | `███▇▇▇▆▆▆▆▆▅▅▅▅▄▄▄▄▃▃▃▃▂▂▂▂▁` |
| 🔴 Museo Reina Sofía | 0 | 0 |  | 0 | 0 de 3 días | `██████████▆▅________________` |

---

Generado por `scripts/audit.py`. Para correrlo a mano: `cd ~/cines && python3 scripts/audit.py`. Para que los agentes revisen y arreglen lo que encontró: `/auditoria` en Claude.
