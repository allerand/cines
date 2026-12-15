# Auditoría de la cartelera, martes 15 de diciembre

## 🔴 Hay 22 cosas para mirar, 11 nuevas

Datos de hace 14 h. Buenos Aires: 32 salas y 3.525 funciones. Madrid: 13 salas y 588 funciones.

## Nuevo esta semana

- **Multiplex Pilar** (fuentes): sólo 2 película(s) distinta(s) en 178 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Multiplex Canning** (fuentes): sólo 2 película(s) distinta(s) en 166 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Multiplex Lavalle** (fuentes): sólo 2 película(s) distinta(s) en 144 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Multiplex Belgrano** (fuentes): sólo 2 película(s) distinta(s) en 124 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Biblioteca del Congreso** (fuentes): lleva 4 días sin ninguna función (traía ~1 por día), pero la fuente publica 1 ítems en la listing. El scraper se rompió.
- **CCK** (fuentes): lleva 1 día sin ninguna función (traía ~2 por día), y la fuente tampoco nos deja sondearla (HTTP 403). No es el parser: es acceso al sitio. Revisá que el proxy de scraping siga vivo.
- **Casa de la Lectura y la Escritura** (fuentes): lleva 4 días sin ninguna función (traía ~1 por día). Revisá su scraper.
- **Filo Cine** (fuentes): lleva 3 días sin ninguna función (traía ~2 por día). Revisá su scraper.
- **Sala Lugones** (fuentes): lleva 1 día sin ninguna función (traía ~15 por día). Revisá su scraper.
- **Amorina** (categorías): hay actividades que no son películas (1 caso). Se descartan en el scraper o en manual_screenings.json. Por ejemplo: 25/12 00:00: «Fiesta de Navidad»
- **Videoclub Ichi** (categorías): hay funciones en una sala que la web no conoce (1 caso). Sumarla a index.html (chip y dirección) o corregir el nombre. Por ejemplo: «Videoclub Ichi» (18/12 21:00: «Nazareno Cruz y el lobo»)

## Sigue abierto

Ya salió en un informe anterior y todavía no se arregló.

### Buenos Aires

- **Multiplex Pilar** (fuentes, desde el 3/12): publica 178 funciones pero su fuente no contesta hace 13 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Canning** (fuentes, desde el 3/12): publica 166 funciones pero su fuente no contesta hace 13 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Lavalle** (fuentes, desde el 3/12): publica 144 funciones pero su fuente no contesta hace 13 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Belgrano** (fuentes, desde el 3/12): publica 124 funciones pero su fuente no contesta hace 13 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Bellas Artes** (fuentes, desde el 29/11): lleva 17 días sin ninguna función (traía ~3 por día), y su scraper avisa: la agenda del museo no contestó (HTTP 403).
- **Centro Cultural de la Cooperación** (fuentes, desde el 16/11): lleva 27 días sin ninguna función (traía ~2 por día). Revisá su scraper.
- **Centro Cultural 25 de Mayo** (categorías, desde el 16/11): el título trae al director pegado (1 caso). El scraper tiene que partirlo: sin eso no encuentra la ficha. Por ejemplo: 19/12 20:00: «Encuentro con el Buda (Meeting the Buddha) de Marta György-Kessler»
- **Centro Cultural Recoleta** (fichas, desde el 28/11): hay funciones cuyo título son varias películas juntas (o una película más una charla): así no matchean contra la fuente ni contra Letterboxd y quedan sin director, año ni link. Hay que desagregarlas en una fila por película (×3). Ejemplo: 'El campo en mí + Proyección del cortometraje Extraordinaria'

### Madrid

- **Cines Ideal** (fuentes, desde el 16/11): publica 86 funciones pero su fuente no contesta hace 18 días: yelmocines.es no devolvió la cartelera (¿Cloudflare?). Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Embajadores Glorieta** (categorías, desde el 16/11): el título trae el ciclo pegado adelante (4 casos). El scraper tiene que partirlo: el ciclo a su columna y el título solo. Por ejemplo: 19/12 12:00: «Volver a soñar: Flow, un mundo que salvar»; 26/12 12:00: «Volver a soñar: La historia interminable»; 02/01 12:00: «Volver a soñar: Big fish»
- **Cineteca Madrid** (fichas, desde el 18/11): el título en realidad es el copete del ciclo o una actividad, no una película (×6). Ejemplo: 'Relatos de los relatos. Historias y genealogías de las músicas experimentales y el arte sonoro en España'

## Qué cambió desde la semana pasada

- **Cinépolis Recoleta** desapareció: 43 → 0 funciones.
- **Showcase Belgrano** desapareció: 37 → 0 funciones.
- **Cinépolis Houssay** desapareció: 17 → 0 funciones.
- **Sala Lugones** desapareció: 15 → 0 funciones.
- **Cine Lorca** desapareció: 7 → 0 funciones.
- **CCK** desapareció: 2 → 0 funciones.
- **Filo Cine** desapareció: 2 → 0 funciones.
- **Biblioteca del Congreso** desapareció: 1 → 0 funciones.
- …y 5 cines más con cambios de tamaño parecido (corré `python3 scripts/audit.py` para verlos).
- **Museo Reina Sofía** (Madrid) desapareció: 4 → 0 funciones.
- **Cines Princesa** (Madrid) bajó bastante: 218 → 83 funciones.
- **Cines Ideal** (Madrid) bajó bastante: 179 → 86 funciones.
- **Cines Callao** (Madrid) subió bastante: 12 → 35 funciones.
- Se resolvió: Amorina: la columna Ciclo trae el tipo de actividad («Cine») (1 caso, 10 funciones). No es un ciclo: va vacío. Por… (estaba desde el 16/11)
- Se resolvió: Cine York: el título en realidad es el copete del ciclo o una actividad, no una película. Ejemplo: 'La Hora de los… (estaba desde el 26/11)
- Se resolvió: Cines Pixel: sólo 1 película(s) distinta(s) en 1 funciones. Una sala de cadena nunca tiene tan poco: se está publicando… (estaba desde el 10/12)
- Se resolvió: Cine Cosmos: no tiene ninguna función (traía ~28 por día). Revisá su scraper. (estaba desde el 10/12)
- Se resolvió: Cines Callao: tiene 8 funciones publicadas pero ninguna para hoy ni para mañana, y las últimas 4 semanas siempre tuvo… (estaba desde el 9/12)
- Se resolvió: Filo Cine: la columna Ciclo trae el género de la película (2 casos, 10 funciones). El género no es un ciclo: va vacío… (estaba desde el 16/11)
- Se resolvió: Cineclub Turdera: lleva 3 días sin ninguna función (traía ~1 por día). Revisá su scraper. (estaba desde el 28/11)
- Se resolvió: Cineteca Madrid: el título trae el ciclo pegado adelante (3 casos). El scraper tiene que partirlo: el ciclo a su columna y… (estaba desde el 19/11)
- Se resolvió: Sala Lúcida: la fuente publica 23 ítems en la listing y nosotros tenemos 6 película(s). Puede estar faltando programación. (estaba desde el 9/12)
- Se resolvió: Cine Helios: lleva 14 días sin ninguna función, pero la fuente publica 1 ítems en la listing. El scraper se rompió. (estaba desde el 2/12)
- Se resolvió: Hasta Trilce: lleva 3 días sin ninguna función (traía ~2 por día). Revisá su scraper. (estaba desde el 9/12)
- Se resolvió: Artistic Metropol: hay funciones cuyo título son varias películas juntas (o una película más una charla): así no matchean… (estaba desde el 12/12)
- Se resolvió: Post to Instagram: su última corrida falló (el 14/12); en la semana fallaron 2 de 35. Mirala en Actions. (estaba desde el 11/12)

## Festivales

- Terminaron hace poco: Semana de Cine Latinoamericano (el 6/12), Semana de Cine de Cannes (el 13/12).

## Parte de los agentes

Cada uno tiene una sola cosa a cargo y entrega su parte aunque no tenga nada que decir.

| Agente | Qué cuida | Qué revisó | Resultado |
|---|---|---|---|
| Frescura | que el scrape corra todos los días y las stories salgan | 2 carteleras; las stories de 7 días; 91 corridas de 5 workflows en la semana | 🟡 2 pendientes |
| Fuentes | que ninguna sala se caiga, se quede corta o viva de caché | 60 salas de Buenos Aires con 17 sondas y 120 días de historial; 14 salas de Madrid y 84 días de historial | 🔴 16 para mirar y 🟡 7 pendientes |
| Categorías | que cada dato esté en su casillero: película, ciclo, director, sala | 3.525 funciones de Buenos Aires contra 25 reglas; 588 funciones de Madrid contra 25 reglas; el padrón de index.html (59 salas) | 🔴 4 para mirar y 🟡 7 pendientes |
| Festivales | que ninguno se pase y que los cargados sigan al día | 16 festivales del registro (0 vigentes), 24 del radar y 0 webs | 🟡 1 pendiente |
| Fichas | que cada función tenga sus datos y estén bien escritos | 3.525 funciones de Buenos Aires; 588 funciones de Madrid | 🔴 2 para mirar y 🟡 6 pendientes |

## Pendientes de siempre

Cosas que no rompen la web pero degradan la ficha. Están acá para que no se olviden, no para arreglarlas hoy.

### Festivales y funcionamiento

- **Post pieza to Instagram** (workflow): fallaron 1 de 35 corridas de la semana, la última el 9/12.
- **Post to Instagram** (workflow): fallaron 2 de 34 corridas de la semana, la última el 14/12.
- **Festival Caligari** (1 funciones en Cine Gaumont) aparece en la pestaña Festivales con el nombre del ciclo, porque dice «festival» y no está en data/festivales.json. Si es un festival, registrarlo con nombre, fechas y logo.

### Buenos Aires

- **Cine Gaumont** está por debajo de lo habitual: 23 funciones de 13 películas, contra ~64 de siempre.
- **Cinema Club Palermo** publica 6 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cinema Club Lomas de Zamora** publica 3 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cinema Club Recoleta** publica 3 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- Se quedan sin programación entre hoy y mañana: Cine Gaumont (hasta el 16/12; suele tener ~8 días por delante), Biblioteca Nacional (hasta el 15/12; suele tener ~10 días por delante), Lumiton (hasta el 16/12; suele tener ~8 días por delante). Si su web ya publicó lo que sigue, el scraper no lo está viendo.
- Funciones cuyo ciclo es el mismo título (1 caso, 2 funciones) en Sala Lúcida. El ciclo va vacío. Por ejemplo: 16/12 18:00: «PERFUME, una película de María Gabriela Epumer»
- Directores de relleno («Desconocido», «Varios») (1 caso, 4 funciones) en Hasta Trilce. Mejor vacío. Por ejemplo: «Película sorpresa»: «Desconocido»
- Directores con años o duraciones adentro (4 casos) en Sala Lúcida (4). El scraper leyó la ficha entera. Por ejemplo: «Tsutsué»: «Amartei Amar, Ghana, 2022, 15 min»; «Concrete Moves»: «Fagamou Fama Ndiaye, Senegal, 2025, 12 min»
- Dos títulos en el mismo horario: Centro Cultural Borges ×5, Cine York ×4. Ejemplo (Centro Cultural Borges): 2026-12-16 19:00: 'Alfredo Arias, el hombre de las mil y una cabezas' vs 'Fantarias'
- 9 funciones sin director: Centro Cultural 25 de Mayo (1/1), Centro Cultural Recoleta (4/7), Cine Helios (3/3), Lumiton (1/1).
- 9 funciones sin link de Letterboxd: Centro Cultural 25 de Mayo (1/1), Cine Helios (3/3), Hasta Trilce (4/4), Lumiton (1/1).
- 7 títulos sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Centro Cultural Recoleta: «El campo en mí + Proyección del cortometraje Extraordinaria», «Película sorpresa»; Lumiton: «Jane Austen en el Cine: Segundas Impresiones»; CEA: «Cea Cerrado»; MALBA: «Perfume»; Arthaus: «Los Chicos y la Calle»; Amorina: «Fiesta de Navidad».

### Madrid

- **Cines Princesa** está por debajo de lo habitual: 83 funciones de 26 películas, contra ~238 de siempre.
- **Museo Reina Sofía** lleva 2 días sin ninguna función (traía ~4 por día); entra y sale del cero seguido, puede que no haya programado.
- Títulos que quizás traen al director pegado (terminan en «de Nombre Apellido») (1 caso) en Cineteca Madrid. Mirar la fuente. Por ejemplo: 19/12 18:00: «Cartografías de lo invisible: Música de Angélica Castelló»
- Títulos con la versión o el tipo de sesión pegados (VOSE, 35 mm) (1 caso) en Artistic Metropol. Limpiar en el scraper. Por ejemplo: 22/12 12:00: «FATHERLAND V.O.S.E. | Sesión Teta»
- Títulos con un tramo en mayúsculas (4 casos, 7 funciones) en Artistic Metropol (4). Pasarlos por run._fix_caps. Por ejemplo: 15/12 20:00: «ESTUDIOS DE CINE Diciembre 2026 con Alejandro Mucientes»; 15/12 22:00: «9,8 ms2. LA VELOCIDAD DEL SUICIDIO»
- Un mismo ciclo escrito de dos maneras (1 caso) en Cine Doré. La búsqueda por ciclo los separa: unificar la escritura. Por ejemplo: «El Presente en Escena. Cine Argentino del Siglo XXI» y «El presente en escena. Cine argentino del siglo XXI»
- Dos títulos en el mismo horario: Cines Princesa ×37, Golem Madrid ×25, Renoir Retiro ×12, Renoir Plaza de España ×9, Artistic Metropol ×6, Embajadores Ercilla ×4, Embajadores Glorieta ×2. Ejemplo (Cines Princesa): 2026-12-15 15:50: 'Club Kid' vs 'El director'
- 13 títulos sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Cineteca Madrid: «Relatos de los relatos. Historias y genealogías de las músicas experimentales y el arte sonoro en España», «Sostener el ruido. Estrategias para el apoyo y la difusión del arte sonoro y las músicas experimentales en España» y 3 más; Embajadores Glorieta: «Cortos TAI 1», «Cortos TAI 2» y 3 más; Embajadores Ercilla: «El Apartamento»; Artistic Metropol: «ESTUDIOS DE CINE Diciembre 2026 con Alejandro Mucientes»; Cines Callao: «Salta Conmigo».

## Tablero de fuentes

Cómo viene cada sala: funciones publicadas, hasta qué día llega su programación, cuántas tenía hace una semana, cuántos de los últimos días contestó su fuente, y una barrita por día de las últimas cuatro semanas.

### Buenos Aires

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🟡 Cine Gaumont | 23 | 13 | 16/12 | 28 | 7 de 7 días | `▄▇▆▆▅▄▃▃██▄▅▄▃█▇▇▅▅▄▃▃▆▆▅▄▄▃` |
| 🟢 Cacodelphia | 18 | 12 | 2/1 | 23 | 7 de 7 días | `▄█▇▇▇▆▅▄▆▆▅▅▄▃▃█▇▆▆▅▄▃▆▅▅▄▃▃` |
| 🟢 MALBA | 18 | 13 | 27/12 | 30 | 7 de 7 días | `▆▆▆▅▄▄▃▃▃▃▃▂▂▂▆█▂█▇▆▆▆▆▆▆▅▄▄` |
| 🟢 Cine Cosmos | 16 | 7 | 16/12 | 14 | 7 de 7 días | `▃▂▇▆▅▅▄▃▂█▆▅▄▃▃▂▆▆▅▄▃▃▂▇▆▅▅▄` |
| 🟢 Cine York | 14 | 13 | 20/12 | 28 | 7 de 7 días | `▅▅▅▅▅▄▄▄▄█▇▇▆▆▆▆▆▆▆▅▅▅▅▄▄▄▄▃` |
| 🟢 Sala Lúcida | 11 | 9 | 16/1 | 12 | 7 de 7 días | `███▇▆▅▅▅▅▅▅▅▅▄▄▄▄▄▅▅▅▅▅▅▄▅▅▅` |
| 🟢 Centro Cultural Borges | 10 | 2 | 20/12 | 17 | 7 de 7 días | `▆▆▅▅▄▃▃▃▃▂▂▂▂▂▇▇███▇▆▇██▇▇▆▅` |
| 🟢 Amorina | 7 | 7 | 31/12 | 11 | 7 de 7 días | `██▇▇▆▆▅▅▅███▆▆▆▆▆▆▆▆▆▆▅▅▄▄▃▄` |
| 🟢 Centro Cultural Recoleta | 7 | 5 | 31/12 | 11 | 7 de 7 días | `▆▆▅▅▄▃▂▃▃▃▅██▇▇▇▇▇▆▆▆▆▆▆▆▅▄▄` |
| 🟡 Cinema Club Palermo | 6 | 5 | 27/12 | 10 | 7 de 7 días | `_▆▅▅▅▄▃▄▃▂▂▄▅▄▄▅▄███▇▆▆▅▆▅▅▄` |
| 🟢 Arthaus | 4 | 4 | 20/12 | 5 | 7 de 7 días | `▆▆▆▆▅▃▂▂▂▂▂▂▂_████▅▄▄▄▄▄▃▃▃▃` |
| 🟢 CEA | 4 | 4 | 20/12 | 2 | 7 de 7 días | `_▆▆▅▆▅▃███▆▅▃__▃█▆▅▃▅▅▅▅▅▃▃█` |
| 🟢 Cineclub Farus | 4 | 4 | 23/12 | 6 | 7 de 7 días | `▆▆▆▆▆▆▅▅▅▄▄____██████▇▇▅▅▅▅▅` |
| 🟢 Hasta Trilce | 4 | 1 | 22/12 | 2 | 4 de 4 días | `█▆▆▆▆▆▆▆▅▅▅▅▅▅▄▃▃▃▃▃▃▃___▅▅▅` |
| 🟢 Centro Cultural Munro | 3 | 3 | 20/12 | 6 | 7 de 7 días | `▆▆▆▆▅▅▃▃▃█▇▇▇▆▆▆▆▆▆▆▅▅▅▅▄▄▄▃` |
| 🟢 Cine Helios | 3 | 3 | 23/1 | 0 | 3 de 3 días | `_█▃▃▃▃▃▃_________________▃██` |
| 🟡 Cinema Club Lomas de Zamora | 3 | 3 | 17/12 | 8 | 7 de 7 días | `_█▇▆▆▆▅▅▅▃▃▄▅▅▅▅▃▇▇▇▆▆▃▂▄▄▄▃` |
| 🟡 Cinema Club Recoleta | 3 | 3 | 21/12 | 6 | 7 de 7 días | `_█▇▇▆▇▆▅▅▃▃▅▅▄▃▃▃▅▆▆▆▅▅▃▄▄▄▄` |
| 🟢 Biblioteca Nacional | 1 | 1 | 15/12 | 2 | 7 de 7 días | `▃▃▃_████▆▆▆▆__█▆▆▆▆▆▆▆▆▆▃▃▃▃` |
| 🟢 Centro Cultural 25 de Mayo | 1 | 1 | 19/12 | 1 | 7 de 7 días | `███▇▇▇▇▇▇▆▆▅▃▃▃▃▃▃▃▃▂▂▂▂▂▂▂▂` |
| 🟢 Lumiton | 1 | 1 | 16/12 | 1 | 7 de 7 días | `█████▅▅▅▅██████████▅▅▅▅▅▅▅▅▅` |
| 🟢 Videoclub Ichi | 1 | 1 | 18/12 | 0 | 6 de 6 días | `______________________██████` |
| 🔴 Bellas Artes | 0 | 0 |  | 0 | 0 de 7 días | `█████▆▆▆▆▆▆▃________________` |
| 🔴 Biblioteca del Congreso | 0 | 0 |  | 1 | 3 de 3 días | `█▆▆▅▅▅▅▅▃▃▆▆▆▆▆▅▅▃▃▃▃▃▃▃____` |
| 🔴 CCK | 0 | 0 |  | 2 | 6 de 6 días | `█████▇▅▅▅▅▅▅▃_▄▄▄▄▄▄▃▃▃▃▃▃▃_` |
| 🔴 Casa de la Lectura y la Escritura | 0 | 0 |  | 1 | 3 de 3 días | `__▆██████▃▆▆▆▆▆▆▆▃▃▃▃▃▃▃____` |
| 🔴 Centro Cultural de la Cooperación | 0 | 0 |  | 0 |  | `██__________________________` |
| 🔴 Filo Cine | 0 | 0 |  | 2 | 4 de 4 días | `█▇▇▆▅▅▅▅▄█▇▅▅▅▅▅▄▃▂▂▂▂▂▂▂___` |
| 🔴 Sala Lugones | 0 | 0 |  | 15 | 6 de 6 días | `██▇▇▇▆▆▆▆▅▆▅▅▅▅▅▄▄▄▃▃▃▃▂▂▂▁_` |
| 🟢 Hoyts Abasto | 681 | 18 | 30/12 | 713 | 7 de 7 días | `▆▆▆▆▅▅▅▄▆▆▅▇▇▆██▇██▇▇▇███▇▇▇` |
| 🟢 Cinemark Palermo | 596 | 17 | 30/12 | 529 | 7 de 7 días | `▇▆▆▆▅▅▅▄▄▆▆▇▆▆██▇█▇▇▆▆███▇▇▇` |
| 🟢 Hoyts Dot | 536 | 15 | 30/12 | 557 | 7 de 7 días | `▅▆▆▅▅▅▅▄▄▆▆▇▆▆▅█▇██▇▇▆▇▇█▇▇▆` |
| 🟢 Cinemark Puerto Madero | 491 | 15 | 30/12 | 468 | 7 de 7 días | `▅▆▆▆▅▅▅▄▆▆▆▇▆▆██▇▇█▇▇▇████▇▇` |
| 🟢 Cinemark Caballito | 360 | 12 | 30/12 | 350 | 7 de 7 días | `▄▆▆▅▅▅▄▄▄▆▅▆▆▅█▇███▇▇▆█▇██▇▇` |
| 🔴 Multiplex Pilar | 178 | 2 | 23/12 | 266 | caída hace 13 días | `█▇▇▇▆▅▅█▇▇▇▆▆▅█▇▇▆▆▅▅▄▄▃▃▃▃▃` |
| 🔴 Multiplex Canning | 166 | 2 | 23/12 | 228 | caída hace 13 días | `▆▇▇▇▆▆▅██▇▇▆▆▅██▇▇▆▆▅▅▄▄▄▄▄▄` |
| 🔴 Multiplex Lavalle | 144 | 2 | 23/12 | 220 | caída hace 13 días | `███▇▇▆▅█▇▇▆▆▅▅█▇▇▆▆▅▅▄▄▃▃▃▃▃` |
| 🔴 Multiplex Belgrano | 124 | 2 | 23/12 | 226 | caída hace 13 días | `█▇▇▆▆▅▅█▇▇▆▆▅▅█▇▇▆▆▅▄▄▃▃▃▃▃▃` |
| 🟢 Cines Pixel | 87 | 12 | 22/12 | 35 | 7 de 7 días | `▃▆▆▅▅▄▃▃▆▆▅▅▄▃▇▆▆▅▅▄▃▂▂█▇▇▆▅` |

Sin funciones y sin nada que marcar (salas de festival o que programan cada tanto): Atlas Caballito (desde el 29/11), Avalon (desde el 21/11), Casa del Bicentenario (desde el 29/11), Centro Cultural Leopoldo Marechal (desde el 8/11), Cine Lorca (desde el 14/12), Cineclub Florida (desde el 3/12), Cineclub Turdera (desde el 27/11), Club Lucero (desde el 27/11), Escuela Da Vinci (desde el 31/10), Espacio INCAA Morón (desde el 29/11), FADU (desde el 7/10), LABA (desde el 17/11), La Tomada (desde el 28/11), Museo Moderno (desde el 25/10), Museo del Cine (desde el 6/12), Sala Mario Soffici (desde el 21/8), Universidad del Cine (desde el 27/11), Cinépolis Houssay (desde el 14/12), Cinépolis Recoleta (desde el 14/12), Showcase Belgrano (desde el 14/12).

### Madrid

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🔴 Cines Ideal | 86 | 4 | 19/1 | 179 | caída hace 18 días | `▂▂▂▂▂▆▅▅▇▇▆▆▅▄██▇▇▆▅▅▄▃▃▂▂▂▂` |
| 🟡 Cines Princesa | 83 | 26 | 17/12 | 218 | 7 de 7 días | `_▇▇▇▆▅▄▃▇▇▇▆▅▅█▇▇▇▆▅▄▆▇▇▆▅▅▄` |
| 🟢 Renoir Plaza de España | 59 | 7 | 17/12 | 60 | 7 de 7 días | `_▇▇▇▆▅▄▃▇▇▇▆▅▅█▇▇▇▆▅▅▄▇▇▇▆▅▄` |
| 🟢 Golem Madrid | 49 | 9 | 17/12 | 51 | 7 de 7 días | `▄██▆▇▆▅▄███▇▆▅▄███▇▆▅▄▃██▇▆▅` |
| 🟢 Renoir Retiro | 48 | 6 | 17/12 | 48 | 7 de 7 días | `_▇▇▆▆▅▄▆▆▇▇▆▅▄█▇▇▇▆▆▅▄▇▇▇▆▆▅` |
| 🟢 Embajadores Glorieta | 41 | 24 | 11/1 | 39 | 7 de 7 días | `▅██▇▆▅▅▄▇▇▆▆▅▄██▇▇▆▅▅▄▇▇▆▆▅▄` |
| 🟢 Artistic Metropol | 40 | 17 | 24/12 | 21 | 7 de 7 días | `▄▇▆▅▅▄▄▅▇▆▆▅▅▅▅█▇▆▆▅▄▃▆▅▅▄▄▆` |
| 🟢 Embajadores Ercilla | 36 | 28 | 11/1 | 52 | 7 de 7 días | `▄▇▆▆▆▅▄▄▇▆▇▆▅▅██▇▇▇▆▅▄▇▆▆▅▄▄` |
| 🟢 Cines Callao | 35 | 5 | 24/12 | 12 | 7 de 7 días | `▂▁▆▆▅▅▅▄▆▅▅▅▅▄▃▆▅▅▄▄▃▃▂██▇▇▆` |
| 🟢 Cineteca Madrid | 34 | 27 | 13/1 | 60 | 7 de 7 días | `▅▆██▇▇▇▇▇▆▇▇▆▆▆▇▆▆▆▆▆▆▆▆▅▅▄▄` |
| 🟢 Cine Doré | 33 | 25 | 30/12 | 48 | 7 de 7 días | `▆▅▅▅▄▄▄▃▄▃█████▇▇▆▂▂▆▆▆▅▅▅▅▄` |
| 🟢 Sala Equis | 29 | 9 | 30/12 | 44 | 7 de 7 días | `▄▄▄▃▃▃▂▂▂███▇▇▇▇▇▇▆▆▆▆▅▅▅▅▄▄` |
| 🟢 Cine Estudio | 15 | 13 | 20/12 | 29 | 7 de 7 días | `▄▄▇▆▆▅▅▅▇▆▅▅▄▄▄▅▅▇█▇▇▆▆▇▆▅▅▄` |
| 🟡 Museo Reina Sofía | 0 | 0 |  | 4 | 5 de 5 días | `███▇▇▆▅▅▅▅▅▄▃▃▃▃▃▃▃▃▃▃▃▃▃▂__` |

---

Generado por `scripts/audit.py`. Para correrlo a mano: `cd ~/cines && python3 scripts/audit.py`. Para que los agentes revisen y arreglen lo que encontró: `/auditoria` en Claude.
