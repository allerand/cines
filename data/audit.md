# Auditoría de la cartelera, martes 8 de diciembre

## 🔴 Hay 16 cosas para mirar, 4 nuevas

Datos de hace 12 h. Buenos Aires: 36 salas y 3.846 funciones. Madrid: 14 salas y 763 funciones.

## Nuevo esta semana

- **Multiplex Pilar** (fuentes): publica 266 funciones pero su fuente no contesta hace 5 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Canning** (fuentes): publica 228 funciones pero su fuente no contesta hace 5 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Belgrano** (fuentes): publica 226 funciones pero su fuente no contesta hace 5 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Lavalle** (fuentes): publica 220 funciones pero su fuente no contesta hace 5 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.

## Sigue abierto

Ya salió en un informe anterior y todavía no se arregló.

### Buenos Aires

- **Bellas Artes** (fuentes, desde el 29/11): lleva 9 días sin ninguna función (traía ~2 por día), y su scraper avisa: la agenda del museo no contestó (HTTP 403).
- **Centro Cultural de la Cooperación** (fuentes, desde el 16/11): lleva 20 días sin ninguna función (traía ~2 por día). Revisá su scraper.
- **Cineclub Turdera** (fuentes, desde el 28/11): lleva 10 días sin ninguna función (traía ~1 por día). Revisá su scraper.
- **Centro Cultural 25 de Mayo** (categorías, desde el 16/11): el título trae al director pegado (1 caso). El scraper tiene que partirlo: sin eso no encuentra la ficha. Por ejemplo: 19/12 20:00: «Encuentro con el Buda (Meeting the Buddha) de Marta György-Kessler»
- **Filo Cine** (categorías, desde el 16/11): la columna Ciclo trae el género de la película (1 caso, 2 funciones). El género no es un ciclo: va vacío o con el ciclo de verdad. Por ejemplo: «Documental» («Naza»)
- **Amorina** (categorías, desde el 16/11): la columna Ciclo trae el tipo de actividad («Cine») (1 caso). No es un ciclo: va vacío. Por ejemplo: «Cine» («Twin Peaks»)
- **Centro Cultural Recoleta** (fichas, desde el 28/11): hay funciones cuyo título son varias películas juntas (o una película más una charla): así no matchean contra la fuente ni contra Letterboxd y quedan sin director, año ni link. Hay que desagregarlas en una fila por película (×4). Ejemplo: 'El campo en mí + Proyección del cortometraje Extraordinaria'
- **Cine York** (fichas, desde el 26/11): el título en realidad es el copete del ciclo o una actividad, no una película. Ejemplo: 'La Hora de los Hornos: Notas y Testimonios sobre el Neocolonialismo, la Violencia y la Liberación'

### Madrid

- **Cines Ideal** (fuentes, desde el 16/11): publica 179 funciones pero su fuente no contesta hace 6 días: yelmocines.es no devolvió la cartelera (¿Cloudflare?). Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Cineteca Madrid** (categorías, desde el 19/11): el título trae el ciclo pegado adelante (3 casos). El scraper tiene que partirlo: el ciclo a su columna y el título solo. Por ejemplo: 12/12 11:30: «El personaje animado: Taller para familias»; 12/12 16:00: «El personaje animado: Taller dirigido a adultos»; 13/12 11:00: «El personaje animado: Taller para jóvenes»
- **Embajadores Glorieta** (categorías, desde el 16/11): el título trae el ciclo pegado adelante (4 casos). El scraper tiene que partirlo: el ciclo a su columna y el título solo. Por ejemplo: 19/12 12:00: «Volver a soñar: Flow, un mundo que salvar»; 26/12 12:00: «Volver a soñar: La historia interminable»; 02/01 12:00: «Volver a soñar: Big fish»
- **Cineteca Madrid** (fichas, desde el 18/11): el título en realidad es el copete del ciclo o una actividad, no una película (×6). Ejemplo: 'Relatos de los relatos. Historias y genealogías de las músicas experimentales y el arte sonoro en España'

## Qué cambió desde la semana pasada

- **Showcase Belgrano** desapareció: 37 → 0 funciones.
- **Cinépolis Recoleta** desapareció: 30 → 0 funciones.
- **Museo del Cine** desapareció: 21 → 0 funciones.
- **Cinépolis Houssay** desapareció: 10 → 0 funciones.
- **Cineclub Florida** desapareció: 6 → 0 funciones.
- **Multiplex Belgrano** bajó bastante: 559 → 226 funciones.
- **Multiplex Pilar** bajó bastante: 563 → 266 funciones.
- **Multiplex Lavalle** bajó bastante: 461 → 220 funciones.
- …y 6 cines más con cambios de tamaño parecido (corré `python3 scripts/audit.py` para verlos).
- **Cines Ideal** (Madrid) bajó bastante: 414 → 179 funciones.
- **Cines Princesa** (Madrid) bajó bastante: 314 → 114 funciones.
- **Renoir Plaza de España** (Madrid) bajó bastante: 160 → 60 funciones.
- **Renoir Retiro** (Madrid) bajó bastante: 124 → 48 funciones.
- **Embajadores Glorieta** (Madrid) bajó bastante: 101 → 39 funciones.
- **Embajadores Ercilla** (Madrid) bajó bastante: 115 → 54 funciones.
- Se resolvió: Cacodelphia: hay títulos que parecen el nombre de un ciclo o de un festival, sin director ni ficha (1 caso). Confirmar… (estaba desde el 25/11)
- Se resolvió: Centro Cultural Borges: publica 14 funciones pero su fuente no contesta hace 3 días: la API no contesta; se publica el caché de la… (estaba desde el 16/11)
- Se resolvió: Biblioteca Nacional: lleva 2 días sin ninguna función (traía ~2 por día), pero la fuente publica 2 ítems en la listing. El… (estaba desde el 29/11)
- Se resolvió: CCK: lleva 1 día sin ninguna función (traía ~5 por día), y la fuente tampoco nos deja sondearla (HTTP 403). No… (estaba desde el 1/12)
- Se resolvió: Cineclub Farus: lleva 4 días sin ninguna función (traía ~4 por día), pero la fuente publica 4 eventos por venir en Central… (estaba desde el 2/12)
- Se resolvió: Biblioteca del Congreso: la columna Ciclo trae el tipo de actividad («Cine») (1 caso). No es un ciclo: va vacío. Por ejemplo:… (estaba desde el 27/11)
- Se resolvió: Cineclub Florida: hay funciones en una sala que la web no conoce (1 caso, 6 funciones). Sumarla a index.html (chip y… (estaba desde el 2/12)
- Se resolvió: Golem Madrid: el título trae el ciclo pegado adelante (7 casos). El scraper tiene que partirlo: el ciclo a su columna y… (estaba desde el 16/11)
- Se resolvió: Biblioteca del Congreso: hay funciones cuyo título son varias películas juntas (o una película más una charla): así no matchean… (estaba desde el 27/11)
- Se resolvió: MALBA: la fuente publica 16 ítems en la listing y nosotros tenemos 5 película(s). Puede estar faltando programación. (estaba desde el 29/11)
- Se resolvió: Filo Cine: hay títulos que parecen el nombre de un ciclo o de un festival, sin director ni ficha (1 caso). Confirmar… (estaba desde el 26/11)
- Se resolvió: Centro Cultural 25 de Mayo: hay títulos que parecen el nombre de un ciclo o de un festival, sin director ni ficha (1 caso). Confirmar… (estaba desde el 28/11)

## Festivales

- **Semana de Cine de Cannes** (7 al 13 dic, en curso, quedan 5 días): 6 funciones por delante en 1 sala. Tiene 1 cosa para mirar.
- Terminaron hace poco: Bazofi (el 26/11), MASS (el 28/11), Infinito Super 8 (el 29/11), Buenos Aires Rojo Sangre (el 29/11), Festival de Cine Indígena BAIn (el 29/11), Semana de Cine Latinoamericano (el 6/12).

## Parte de los agentes

Cada uno tiene una sola cosa a cargo y entrega su parte aunque no tenga nada que decir.

| Agente | Qué cuida | Qué revisó | Resultado |
|---|---|---|---|
| Frescura | que el scrape corra todos los días y las stories salgan | 2 carteleras; las stories de 7 días; 82 corridas de 6 workflows en la semana | 🟡 2 pendientes |
| Fuentes | que ninguna sala se caiga, se quede corta o viva de caché | 59 salas de Buenos Aires con 17 sondas y 120 días de historial; 14 salas de Madrid y 77 días de historial | 🔴 8 para mirar y 🟡 7 pendientes |
| Categorías | que cada dato esté en su casillero: película, ciclo, director, sala | 3.846 funciones de Buenos Aires contra 25 reglas; 763 funciones de Madrid contra 25 reglas; el padrón de index.html (59 salas) | 🔴 5 para mirar y 🟡 6 pendientes |
| Festivales | que ninguno se pase y que los cargados sigan al día | 16 festivales del registro (1 vigentes), 24 del radar y 1 web | 🟡 1 pendiente |
| Fichas | que cada función tenga sus datos y estén bien escritos | 3.846 funciones de Buenos Aires; 763 funciones de Madrid | 🔴 3 para mirar y 🟡 8 pendientes |

## Pendientes de siempre

Cosas que no rompen la web pero degradan la ficha. Están acá para que no se olviden, no para arreglarlas hoy.

### Festivales y funcionamiento

- **Post to Instagram** (workflow): fallaron 2 de 30 corridas de la semana, la última el 6/12.
- **Scrape cartelera (sin postear a IG)** (workflow): fallaron 1 de 7 corridas de la semana, la última el 3/12.
- **Semana de Cine de Cannes**: en el registro le falta el logo

### Buenos Aires

- **Cinema Club Palermo** publica 10 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cinema Club Lomas de Zamora** publica 8 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cinema Club Recoleta** publica 6 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cine Helios** lleva 13 días sin ninguna función (traía ~1 por día) y su sonda tampoco ve nada publicado. Si el cine sigue programando, cambió dónde publica: hay que mirar la sonda y el scraper.
- **Club Lucero** lleva 10 días sin ninguna función (traía ~5 por día) y su sonda tampoco ve nada publicado. Si el cine sigue programando, cambió dónde publica: hay que mirar la sonda y el scraper.
- **CCK**: su fuente contestó 5 de los últimos 7 días. Hoy anda, pero viene fallando seguido.
- Se quedan sin programación entre hoy y mañana: Hasta Trilce (hasta el 8/12; suele tener ~14 días por delante). Si su web ya publicó lo que sigue, el scraper no lo está viendo.
- Títulos con la versión o el tipo de sesión pegados (VOSE, 35 mm) (1 caso) en Cinema Club Lomas de Zamora. Limpiar en el scraper. Por ejemplo: 10/12 20:00: «Coraline - Doblada»
- Directores de relleno («Desconocido», «Varios») (1 caso, 2 funciones) en Hasta Trilce. Mejor vacío. Por ejemplo: «Película sorpresa»: «Desconocido»
- Dos títulos en el mismo horario: Centro Cultural Borges ×8, Cine York ×4. Ejemplo (Centro Cultural Borges): 2026-12-09 19:00: 'Alfredo Arias, el hombre de las mil y una cabezas' vs 'Fantarias'
- 2 funciones sin director: Centro Cultural 25 de Mayo (1/1), Lumiton (1/1).
- 4 funciones sin link de Letterboxd: Centro Cultural 25 de Mayo (1/1), Hasta Trilce (2/2), Lumiton (1/1).
- 6 títulos sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Centro Cultural Recoleta: «El campo en mí + Proyección del cortometraje Extraordinaria», «Película sorpresa»; Amorina: «Tango en Aquilea»; MALBA: «Perfume»; Lumiton: «Jane Austen en el Cine: Segundas Impresiones»; Arthaus: «Los Chicos y la Calle».

### Madrid

- Títulos con el año o la duración pegados (1 caso, 2 funciones) en Artistic Metropol. Limpiar en el scraper. Por ejemplo: 08/12 12:00: «Corren las Liebres (2026 )»
- Títulos con un tramo en mayúsculas (1 caso, 4 funciones) en Artistic Metropol. Pasarlos por run._fix_caps. Por ejemplo: 08/12 20:00: «ESTUDIOS DE CINE Diciembre 2026 con Alejandro Mucientes»
- Un mismo ciclo escrito de dos maneras (1 caso) en Cine Doré. La búsqueda por ciclo los separa: unificar la escritura. Por ejemplo: «El Presente en Escena. Cine Argentino del Siglo XXI» y «El presente en escena. Cine argentino del siglo XXI»
- Directores de relleno («Desconocido», «Varios») (1 caso, 2 funciones) en Cineteca Madrid. Mejor vacío. Por ejemplo: «Colores primarios»: «Varios autores»
- Dos títulos en el mismo horario: Cines Princesa ×57, Golem Madrid ×24, Renoir Retiro ×12, Renoir Plaza de España ×9, Artistic Metropol ×4, Cines Ideal ×3, Cineteca Madrid ×3, Embajadores Ercilla ×3, Embajadores Glorieta ×2. Ejemplo (Cines Princesa): 2026-12-08 15:50: 'Adolescencia, sexo y muerte en campamento Miasma' vs 'Club Kid'
- 9 funciones sin director: Cines Callao (9/12).
- 9 funciones sin link de Letterboxd: Cines Callao (9/12).
- 13 títulos sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Cineteca Madrid: «Cuando el guion impulsa la tecnología: Seminario impartido por Priit y Olga Pärn», «El personaje animado: Taller para familias» y 6 más; Artistic Metropol: «ESTUDIOS DE CINE Diciembre 2026 con Alejandro Mucientes», «Cineclub Garabato»; Cines Callao: «Salta Conmigo»; Embajadores Ercilla: «El Apartamento»; Cine Estudio: «Screening LAV #37. Jardín para el devenir».

## Tablero de fuentes

Cómo viene cada sala: funciones publicadas, hasta qué día llega su programación, cuántas tenía hace una semana, cuántos de los últimos días contestó su fuente, y una barrita por día de las últimas cuatro semanas.

### Buenos Aires

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🟢 MALBA | 30 | 17 | 27/12 | 31 | 7 de 7 días | `▇▇▇▇▆▆▆▆▆▆▅▄▄▃▃▃▃▃▂▂▂▆█▂█▇▆▆` |
| 🟢 Cine Gaumont | 28 | 20 | 13/12 | 122 | 7 de 7 días | `▂▆▆▅▅▄▃▄▇▆▆▅▄▃▃██▄▅▄▃█▇▇▅▅▄▃` |
| 🟢 Cine York | 28 | 27 | 20/12 | 40 | 7 de 7 días | `▆▆▆▆▆▅▅▅▅▅▅▅▄▄▄▄█▇▇▆▆▆▆▆▆▆▅▅` |
| 🟢 Cacodelphia | 23 | 13 | 18/12 | 27 | 7 de 7 días | `▄▇▇▆▆▅▄▄█▇▇▇▆▅▄▆▆▅▅▄▃▃█▇▆▆▅▄` |
| 🟢 Centro Cultural Borges | 15 | 7 | 13/12 | 18 | 6 de 7 días | `██▇▆▆▅▅▅▅▄▄▃▃▂▂▂▂▂▂▂▂▆▆▆▆▆▆▅` |
| 🟢 Sala Lugones | 15 | 7 | 13/12 | 33 | 7 de 7 días | `▆▇▇▇▇▆███▇▇▇▆▆▆▆▅▆▅▅▅▅▅▄▄▄▃▃` |
| 🟢 Cine Cosmos | 14 | 7 | 9/12 | 14 | 7 de 7 días | `▂▂▇▆▅▅▄▃▂▇▆▅▅▄▃▂█▆▅▄▃▃▂▆▆▅▄▃` |
| 🟢 Cine Lorca | 14 | 4 | 9/12 | 20 | 7 de 7 días | `▃▂█▇▆▅▄▃▂▂▂▂▂▂▂▂▇▆▆▅▄▃▂_▅▄▄▃` |
| 🟢 Amorina | 11 | 11 | 31/12 | 13 | 7 de 7 días | `██▇▇▇▇▇▇▇▆▆▅▅▄▄▄▆▆▆▅▅▅▅▅▅▅▅▅` |
| 🟢 Centro Cultural Recoleta | 11 | 8 | 31/12 | 15 | 7 de 7 días | `▃▃▃▃▃▆▆▆▆▅▅▄▃▂▃▃▃▅██▇▇▇▇▇▆▆▆` |
| 🟡 Cinema Club Palermo | 10 | 10 | 27/12 | 6 | 7 de 7 días | `________▆▅▅▅▄▃▄▃▂▂▄▅▄▄▅▄███▇` |
| 🟢 Sala Lúcida | 9 | 9 | 11/12 | 10 | 7 de 7 días | `▅▅▅▅▅███▇▇▇▆▅▄▄▄▄▄▅▄▄▄▄▄▄▄▄▅` |
| 🟡 Cinema Club Lomas de Zamora | 8 | 8 | 16/12 | 6 | 7 de 7 días | `________█▇▆▆▆▅▅▅▃▃▄▅▅▅▅▃▇▇▇▆` |
| 🟢 Centro Cultural Munro | 6 | 6 | 20/12 | 9 | 7 de 7 días | `█▇▇▇▇▇▆▆▆▆▆▅▅▃▃▃█▇▇▇▆▆▆▆▆▆▆▅` |
| 🟢 Cineclub Farus | 6 | 6 | 23/12 | 0 | 6 de 6 días | `_____▆▆▆▆▆▆▆▆▅▅▅▄▄____██████` |
| 🟡 Cinema Club Recoleta | 6 | 6 | 16/12 | 3 | 7 de 7 días | `________█▇▇▆▇▆▅▅▃▃▅▅▄▃▃▃▅▆▆▆` |
| 🟢 Arthaus | 5 | 4 | 20/12 | 13 | 7 de 7 días | `▃▃▃▃▃▆▆▆▆▆▆▅▃▂▂▂▂▂▂▂_████▅▄▄` |
| 🟢 Biblioteca Nacional | 2 | 2 | 15/12 | 3 | 7 de 7 días | `▃▃▃▃▃▃▃▃▃▃_████▆▆▆▆__█▆▆▆▆▆▆` |
| 🟡 CCK | 2 | 2 | 13/12 | 4 | 5 de 7 días | `█████▅▅▅▅▅▅▅▅▃▃▃▃▃▃▂_▃▃▃▃▃▃▂` |
| 🟢 CEA | 2 | 2 | 13/12 | 0 | 6 de 6 días | `________▆▆▅▆▅▃███▆▅▃__▃█▆▅▃▅` |
| 🟢 Filo Cine | 2 | 2 | 11/12 | 6 | 7 de 7 días | `██▇▇████▇▇▆▅▅▅▅▄█▇▅▅▅▅▅▄▃▂▂▂` |
| 🟢 Hasta Trilce | 2 | 1 | 8/12 | 3 | 7 de 7 días | `█▆▆▆▆▆██▆▆▆▆▆▆▆▅▅▅▅▅▅▄▃▃▃▃▃▃` |
| 🟢 Biblioteca del Congreso | 1 | 1 | 10/12 | 3 | 7 de 7 días | `███▇▇▇▇▇▅▅▄▄▄▄▄▂▂▅▅▅▅▅▄▄▂▂▂▂` |
| 🟢 Casa de la Lectura y la Escritura | 1 | 1 | 10/12 | 2 | 7 de 7 días | `_________▆██████▃▆▆▆▆▆▆▆▃▃▃▃` |
| 🟢 Centro Cultural 25 de Mayo | 1 | 1 | 19/12 | 3 | 7 de 7 días | `▅▅▅▄▄_████▇▇▇▇▇▇▆▆▅▃▃▃▃▃▃▃▃▂` |
| 🟢 Lumiton | 1 | 1 | 16/12 | 2 | 7 de 7 días | `█████▆▆▆▆▆▆▆▃▃▃▃▆▆▆▆▆▆▆▆▆▆▃▃` |
| 🔴 Bellas Artes | 0 | 0 |  | 0 | 0 de 7 días | `__██▇▅▅▅▅▅▅▅▄▄▄▄▄▄▂_________` |
| 🔴 Centro Cultural de la Cooperación | 0 | 0 |  | 0 |  | `██▅▅___▅▅___________________` |
| 🟡 Cine Helios | 0 | 0 |  | 0 |  | `________█▃▃▃▃▃▃_____________` |
| 🔴 Cineclub Turdera | 0 | 0 |  | 0 |  | `________███▅▅▅▅▅▅▅__________` |
| 🟡 Club Lucero | 0 | 0 |  | 0 |  | `________█▇▅▅▅▅▅▅▃▂__________` |
| 🟢 Hoyts Abasto | 713 | 18 | 30/12 | 894 | 7 de 7 días | `▅▇▇▇▆▆▅▆▆▆▆▅▅▅▄▆▆▅▇▇▆██▇██▇▇` |
| 🟢 Hoyts Dot | 558 | 17 | 30/12 | 455 | 7 de 7 días | `▅▄▇▆▆▆▅▅▆▆▅▅▅▅▄▄▆▆▇▆▆▅█▇██▇▇` |
| 🟢 Cinemark Palermo | 529 | 20 | 30/12 | 728 | 7 de 7 días | `▅▇▇▇▇▆▆▇▆▆▆▅▅▅▄▄▆▆▇▆▆██▇█▇▇▆` |
| 🟢 Cinemark Puerto Madero | 468 | 18 | 30/12 | 589 | 7 de 7 días | `▅▇▇▇▆▆▆▅▆▆▆▅▅▅▄▆▆▆▇▆▆███▇█▇▇` |
| 🟢 Cinemark Caballito | 350 | 15 | 30/12 | 421 | 7 de 7 días | `▅▇▆▆▆▅▅▄▆▆▅▅▅▄▄▄▆▅▆▆▅█▇███▇▇` |
| 🔴 Multiplex Pilar | 266 | 16 | 23/12 | 563 | caída hace 5 días | `██▇▇▆▆▅▇▇▆▆▅▅▄▇▆▆▆▅▅▄▇▆▆▅▅▅▄` |
| 🔴 Multiplex Canning | 228 | 12 | 23/12 | 426 | caída hace 5 días | `███▇▇▆▆▅▇▆▆▆▅▅▇▇▇▆▆▅▅▇▇▆▆▆▅▅` |
| 🔴 Multiplex Belgrano | 226 | 21 | 23/12 | 559 | caída hace 5 días | `▄██▇▆▆▅█▇▆▆▅▅▄▇▇▇▆▅▅▄█▇▇▆▅▅▄` |
| 🔴 Multiplex Lavalle | 220 | 17 | 23/12 | 461 | caída hace 5 días | `███▇▇▆▆▇▇▇▇▆▆▅▇▇▆▆▅▅▅▇▇▆▆▅▅▄` |
| 🟢 Cines Pixel | 35 | 12 | 13/12 | 135 | 7 de 7 días | `______▄▃█▇▆▅▅▄▃█▇▆▅▄▄██▇▆▅▅▄` |

Sin funciones y sin nada que marcar (salas de festival o que programan cada tanto): Atlas Caballito (desde el 29/11), Avalon (desde el 21/11), Casa del Bicentenario (desde el 29/11), Centro Cultural Leopoldo Marechal (desde el 8/11), Cineclub Florida (desde el 3/12), Escuela Da Vinci (desde el 31/10), Espacio INCAA Morón (desde el 29/11), FADU (desde el 7/10), LABA (desde el 17/11), La Tomada (desde el 28/11), Museo Moderno (desde el 25/10), Museo del Cine (desde el 6/12), Sala Mario Soffici (desde el 21/8), Universidad del Cine (desde el 27/11), Cinépolis Houssay (desde el 7/12), Cinépolis Recoleta (desde el 7/12), Showcase Belgrano (desde el 7/12).

### Madrid

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🔴 Cines Ideal | 179 | 21 | 19/1 | 414 | caída hace 6 días | `▂▂▂▂▂▂▂▂▂▂▂▂▆▅▅▇▇▆▆▅▄██▇▇▆▅▅` |
| 🟢 Cines Princesa | 114 | 19 | 10/12 | 314 | 7 de 7 días | `▃▃▂_____▇▇▇▆▅▄▃▇▇▇▆▅▅█▇▇▇▆▅▄` |
| 🟢 Cineteca Madrid | 60 | 49 | 7/1 | 68 | 7 de 7 días | `▅▅▅▆▅▅▅▅▆██▇▇▇▇▇▆▇▇▆▆▆▇▆▆▆▆▆` |
| 🟢 Renoir Plaza de España | 60 | 6 | 10/12 | 160 | 7 de 7 días | `▃▃▂_____▇▇▇▆▅▄▃▇▇▇▆▅▅█▇▇▇▆▅▅` |
| 🟢 Embajadores Ercilla | 54 | 29 | 11/1 | 115 | 7 de 7 días | `▄▇▆▆▆▅▄▄▇▆▆▆▅▄▄▇▆▇▆▅▅██▇▇▇▆▅` |
| 🟢 Golem Madrid | 51 | 10 | 10/12 | 50 | 7 de 7 días | `▃▇▇█▇▆▅▄██▆▇▆▅▄███▇▆▅▄███▇▆▅` |
| 🟢 Cine Doré | 48 | 37 | 30/12 | 65 | 7 de 7 días | `▇▇▇▆▆▆▆▆▅▅▅▄▄▄▃▄▃█████▇▇▆▂▂▆` |
| 🟢 Renoir Retiro | 48 | 5 | 10/12 | 124 | 7 de 7 días | `▃▂▂_____▇▇▆▆▅▄▆▆▇▇▆▅▄█▇▇▇▆▆▅` |
| 🟢 Sala Equis | 44 | 15 | 30/12 | 58 | 7 de 7 días | `▆▆▅▅▅▅▄▄▄▄▃▃▃▂▂▂███▇▇▇▇▇▇▆▆▆` |
| 🟢 Embajadores Glorieta | 39 | 23 | 11/1 | 101 | 7 de 7 días | `▄▇▇▇▇▆▅▅██▇▆▅▅▄▇▇▆▆▅▄██▇▇▆▅▅` |
| 🟢 Cine Estudio | 29 | 27 | 20/12 | 15 | 7 de 7 días | `▆▆▆▆▅▅▄▄▄▇▆▆▅▅▅▇▆▅▅▄▄▄▅▅▇█▇▇` |
| 🟢 Artistic Metropol | 21 | 11 | 17/12 | 36 | 7 de 7 días | `▅▇▆▅▅▅▅▄▇▆▅▅▄▄▅▇▆▆▅▅▅▅█▇▆▆▅▄` |
| 🟢 Cines Callao | 12 | 4 | 20/12 | 19 | 7 de 7 días | `▂█▇▇▆▄▃▂▂█▇▇▆▆▅▇▇▆▆▆▅▄▇▆▆▅▅▄` |
| 🟢 Museo Reina Sofía | 4 | 4 | 12/12 | 4 | 7 de 7 días | `▇▇▇▆▅▄████▇▇▆▅▅▅▅▅▄▃▃▃▃▃▃▃▃▃` |

---

Generado por `scripts/audit.py`. Para correrlo a mano: `cd ~/cines && python3 scripts/audit.py`. Para que los agentes revisen y arreglen lo que encontró: `/auditoria` en Claude.
