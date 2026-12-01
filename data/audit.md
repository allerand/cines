# Auditoría de la cartelera, martes 1 de diciembre

## 🔴 Hay 21 cosas para mirar, 11 nuevas

Datos de hace 12 h. Buenos Aires: 31 salas y 3.521 funciones. Madrid: 14 salas y 793 funciones.

## Nuevo esta semana

- **Biblioteca Nacional** (fuentes): lleva 2 días sin ninguna función (traía ~2 por día), pero la fuente publica 2 ítems en la listing. El scraper se rompió.
- **CCK** (fuentes): lleva 1 día sin ninguna función (traía ~5 por día), y la fuente tampoco nos deja sondearla (HTTP 403). No es el parser: es acceso al sitio. Revisá que el proxy de scraping siga vivo.
- **Cineclub Turdera** (fuentes): lleva 3 días sin ninguna función (traía ~1 por día). Revisá su scraper.
- **Club Lucero** (fuentes): lleva 3 días sin ninguna función (traía ~6 por día), pero la fuente publica 1 entradas por venir en la agenda de la portada. El scraper se rompió.
- **Cacodelphia** (categorías): hay títulos que parecen el nombre de un ciclo o de un festival, sin director ni ficha (1 caso). Confirmar contra la fuente si es una película; si es un ciclo, cargar sus películas una por una. Por ejemplo: 02/12 20:00: «7 Semana de Cine Latinoamericano»
- **Centro Cultural 25 de Mayo** (categorías): hay títulos que parecen el nombre de un ciclo o de un festival, sin director ni ficha (1 caso). Confirmar contra la fuente si es una película; si es un ciclo, cargar sus películas una por una. Por ejemplo: 04/12 21:30: «10° Semana de Sitges en Buenos Aires»
- **Filo Cine** (categorías): hay títulos que parecen el nombre de un ciclo o de un festival, sin director ni ficha (1 caso). Confirmar contra la fuente si es una película; si es un ciclo, cargar sus películas una por una. Por ejemplo: 04/12 18:00: «3º Festival Internacional Cámara Corporizada – Selección CINEFILO»
- **Biblioteca del Congreso** (categorías): la columna Ciclo trae el tipo de actividad («Cine») (1 caso). No es un ciclo: va vacío. Por ejemplo: «Eventos» («Ensayo sobre la vejez: proyección y conversatorio»)
- **Centro Cultural Recoleta** (fichas): hay funciones cuyo título son varias películas juntas (o una película más una charla): así no matchean contra la fuente ni contra Letterboxd y quedan sin director, año ni link. Hay que desagregarlas en una fila por película (×5). Ejemplo: 'El campo en mí + Proyección del cortometraje Extraordinaria'
- **Cine York** (fichas): el título en realidad es el copete del ciclo o una actividad, no una película. Ejemplo: 'La Hora de los Hornos: Notas y Testimonios sobre el Neocolonialismo, la Violencia y la Liberación'
- **Biblioteca del Congreso** (fichas): hay funciones cuyo título son varias películas juntas (o una película más una charla): así no matchean contra la fuente ni contra Letterboxd y quedan sin director, año ni link. Hay que desagregarlas en una fila por película. Ejemplo: 'Ensayo sobre la vejez: proyección y conversatorio'

## Sigue abierto

Ya salió en un informe anterior y todavía no se arregló.

### Buenos Aires

- **Centro Cultural Borges** (fuentes, desde el 16/11): publica 2 funciones pero su fuente no contesta hace 17 días: la API no contesta; se publica el caché de la última corrida buena. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Centro Cultural de la Cooperación** (fuentes, desde el 16/11): lleva 12 días sin ninguna función (traía ~1 por día). Revisá su scraper.
- **Centro Cultural 25 de Mayo** (categorías, desde el 16/11): el título trae al director pegado (1 caso). El scraper tiene que partirlo: sin eso no encuentra la ficha. Por ejemplo: 03/12 19:00: «Encuentro con el Buda (Meeting the Buddha) de Marta György-Kessler»
- **Filo Cine** (categorías, desde el 16/11): la columna Ciclo trae el género de la película (1 caso, 5 funciones). El género no es un ciclo: va vacío o con el ciclo de verdad. Por ejemplo: «Documental» («López, el hombre que desapareció dos veces»)
- **Amorina** (categorías, desde el 16/11): la columna Ciclo trae el tipo de actividad («Cine») (1 caso, 2 funciones). No es un ciclo: va vacío. Por ejemplo: «Cine» («Twin Peaks»)

### Madrid

- **Cines Ideal** (fuentes, desde el 16/11): publica 178 funciones pero su fuente no contesta hace 4 días: yelmocines.es no devolvió la cartelera (¿Cloudflare?). Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Cineteca Madrid** (categorías, desde el 19/11): el título trae el ciclo pegado adelante (6 casos). El scraper tiene que partirlo: el ciclo a su columna y el título solo. Por ejemplo: 01/12 19:00: «Sección Oficial Fescimed 2026 - Sesión 1»; 02/12 19:00: «Sección Oficial Fescimed 2026 - Sesión 2»; 03/12 19:00: «Sección Oficial Fescimed 2026 - Sesión 3»
- **Embajadores Glorieta** (categorías, desde el 16/11): el título trae el ciclo pegado adelante (3 casos). El scraper tiene que partirlo: el ciclo a su columna y el título solo. Por ejemplo: 07/12 12:00: «Palestina en pantalla: Pon tu alma en la mano y anda»; 14/12 20:00: «Palestina en pantalla: Vals con Bashir»; 21/12 20:00: «Palestina en pantalla: No Other Land»
- **Golem Madrid** (categorías, desde el 16/11): el título trae el ciclo pegado adelante (1 caso). El scraper tiene que partirlo: el ciclo a su columna y el título solo. Por ejemplo: 03/12 19:00: «XXVII Ciclo de cine foro: Una joven prometedora»
- **Cineteca Madrid** (fichas, desde el 18/11): el título en realidad es el copete del ciclo o una actividad, no una película (×7). Ejemplo: 'Presentación de las Residencias de Cine 2026 (Centro residencias artísticas/Cineteca)'

## Qué cambió desde la semana pasada

- **Atlas Caballito** desapareció: 122 → 0 funciones.
- **Cinépolis Recoleta** desapareció: 40 → 0 funciones.
- **Showcase Belgrano** desapareció: 36 → 0 funciones.
- **Universidad del Cine** desapareció: 26 → 0 funciones.
- **Cinépolis Houssay** desapareció: 15 → 0 funciones.
- **Casa del Bicentenario** desapareció: 7 → 0 funciones.
- **Club Lucero** desapareció: 6 → 0 funciones.
- **CCK** desapareció: 5 → 0 funciones.
- …y 13 cines más con cambios de tamaño parecido (corré `python3 scripts/audit.py` para verlos).
- **Renoir Retiro** (Madrid) bajó bastante: 95 → 45 funciones.
- **Sala Equis** (Madrid) subió bastante: 12 → 58 funciones.
- **Cine Doré** (Madrid) subió bastante: 20 → 65 funciones.
- Se resolvió: Embajadores Ercilla: el título trae el ciclo pegado adelante (3 casos). El scraper tiene que partirlo: el ciclo a su columna y… (estaba desde el 16/11)
- Se resolvió: Artistic Metropol: el título trae al director pegado (1 caso, 4 funciones). El scraper tiene que partirlo: sin eso no… (estaba desde el 20/11)
- Se resolvió: Bellas Artes: publica 2 funciones pero no scrapeó ninguna en la última corrida: la fuente no contestó. Lo que se ve es… (estaba desde el 26/11)
- Se resolvió: Casa de la Lectura y la Escritura: publica 1 función pero no scrapeó ninguna en la última corrida: agendacultural15.com no contestó… (estaba desde el 26/11)
- Se resolvió: Cinépolis Houssay: publica 15 funciones pero no scrapeó ninguna en la última corrida: la fuente no contestó. Lo que se ve es… (estaba desde el 25/11)
- Se resolvió: Sala Lugones: publica 41 funciones pero no scrapeó ninguna en la última corrida: la fuente no contestó. Lo que se ve es… (estaba desde el 26/11)
- Se resolvió: Cines Ideal: el título trae el ciclo pegado adelante (1 caso). El scraper tiene que partirlo: el ciclo a su columna y… (estaba desde el 25/11)
- Se resolvió: Cine Gaumont: hay títulos que parecen el nombre de un ciclo o de un festival, sin director ni ficha (1 caso, 7… (estaba desde el 20/11)
- Se resolvió: CCK: publica 9 funciones pero su fuente no contesta hace 3 días: no se pudo leer palaciolibertad.gob.ar/cine/.… (estaba desde el 16/11)
- Se resolvió: Espacio INCAA Morón: la fuente publica 15 ítems en la listing y nosotros tenemos 5 película(s). Puede estar faltando programación. (estaba desde el 24/11)
- Se resolvió: MALBA: la fuente publica 15 ítems en la listing y nosotros tenemos 5 película(s). Puede estar faltando programación. (estaba desde el 29/11)

## Festivales

- Terminaron hace poco: FIDBA (el 22/11), Bazofi (el 26/11), MASS (el 28/11), Infinito Super 8 (el 29/11), Buenos Aires Rojo Sangre (el 29/11), Festival de Cine Indígena BAIn (el 29/11).

## Parte de los agentes

Cada uno tiene una sola cosa a cargo y entrega su parte aunque no tenga nada que decir.

| Agente | Qué cuida | Qué revisó | Resultado |
|---|---|---|---|
| Frescura | que el scrape corra todos los días y las stories salgan | 2 carteleras; las stories de 7 días; 93 corridas de 5 workflows en la semana | 🟡 1 pendiente |
| Fuentes | que ninguna sala se caiga, se quede corta o viva de caché | 58 salas de Buenos Aires con 17 sondas y 120 días de historial; 14 salas de Madrid y 70 días de historial | 🔴 7 para mirar y 🟡 8 pendientes |
| Categorías | que cada dato esté en su casillero: película, ciclo, director, sala | 3.521 funciones de Buenos Aires contra 25 reglas; 793 funciones de Madrid contra 25 reglas; el padrón de index.html (59 salas) | 🔴 10 para mirar y 🟡 7 pendientes |
| Festivales | que ninguno se pase y que los cargados sigan al día | 14 festivales del registro (0 vigentes), 24 del radar y 0 webs | 🟡 1 pendiente |
| Fichas | que cada función tenga sus datos y estén bien escritos | 3.521 funciones de Buenos Aires; 793 funciones de Madrid | 🔴 4 para mirar y 🟡 9 pendientes |

## Pendientes de siempre

Cosas que no rompen la web pero degradan la ficha. Están acá para que no se olviden, no para arreglarlas hoy.

### Festivales y funcionamiento

- **Post to Instagram** (workflow): fallaron 1 de 35 corridas de la semana, la última el 27/11.
- **Semana del Festival de Biarritz en Buenos Aires** (6 funciones en Sala Lugones) aparece en la pestaña Festivales con el nombre del ciclo, porque dice «festival» y no está en data/festivales.json. Si es un festival, registrarlo con nombre, fechas y logo.

### Buenos Aires

- **Cinema Club Lomas de Zamora** publica 6 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cinema Club Palermo** publica 6 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Centro Cultural 25 de Mayo** está por debajo de lo habitual: 3 funciones de 3 películas, contra ~8 de siempre.
- **Cinema Club Recoleta** publica 3 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Arthaus** lleva 1 día sin ninguna función (traía ~2 por día); entra y sale del cero seguido, puede que no haya programado.
- **Bellas Artes** lleva 2 días sin ninguna función (traía ~2 por día); entra y sale del cero seguido, puede que no haya programado.
- **CEA** lleva 1 día sin ninguna función (traía ~3 por día); entra y sale del cero seguido, puede que no haya programado.
- Se quedan sin programación entre hoy y mañana: Cine Gaumont (hasta el 2/12; suele tener ~6 días por delante). Si su web ya publicó lo que sigue, el scraper no lo está viendo.
- Títulos que quizás traen al director pegado (terminan en «de Nombre Apellido») (2 casos) en Cacodelphia, Centro Cultural 25 de Mayo. Mirar la fuente. Por ejemplo: 01/12 18:00: «El príncipe de Nanawa de Clarisa Navas»; 02/12 20:00: «7 Semana de Cine Latinoamericano»
- Títulos con la versión o el tipo de sesión pegados (VOSE, 35 mm) (3 casos) en Cinema Club Lomas de Zamora, Cinema Club Palermo, Cinema Club Recoleta. Limpiar en el scraper. Por ejemplo: 02/12 20:00: «Coraline - Doblada»; 02/12 20:00: «Coraline - Doblada»
- Directores de relleno («Desconocido», «Varios») (1 caso, 4 funciones) en Hasta Trilce. Mejor vacío. Por ejemplo: «Película sorpresa»: «Desconocido»
- Dos títulos en el mismo horario: Cine York ×4. Ejemplo (Cine York): 2026-12-16 18:00: 'Si Yo Fuera el Invierno Mismo' vs 'Juego Vivo'
- Sin link de entradas: Sala Lugones ×18. Ejemplo (Sala Lugones): Los Arcos Dorados de Olinda
- 3 funciones sin director: Centro Cultural 25 de Mayo (3/3).
- 8 funciones sin link de Letterboxd: Centro Cultural 25 de Mayo (2/3), Hasta Trilce (4/4), Lumiton (2/2).
- 5 títulos sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Centro Cultural Recoleta: «El campo en mí + Proyección del cortometraje Extraordinaria», «La fiesta inolvidable» y 1 más; Biblioteca del Congreso: «Ensayo sobre la vejez: proyección y conversatorio»; Lumiton: «Jane Austen en el Cine: Segundas Impresiones».

### Madrid

- Títulos con la versión o el tipo de sesión pegados (VOSE, 35 mm) (1 caso) en Artistic Metropol. Limpiar en el scraper. Por ejemplo: 02/12 12:00: «ROSE V.O.S.E. Sesión Teta»
- Títulos con un tramo en mayúsculas (2 casos, 5 funciones) en Artistic Metropol (2). Pasarlos por run._fix_caps. Por ejemplo: 01/12 20:00: «ESTUDIOS DE CINE Diciembre 2026 con Alejandro Mucientes»; 02/12 12:00: «ROSE V.O.S.E. Sesión Teta»
- Un mismo ciclo escrito de dos maneras (1 caso) en Cine Doré. La búsqueda por ciclo los separa: unificar la escritura. Por ejemplo: «El Presente en Escena. Cine Argentino del Siglo XXI» y «El presente en escena. Cine argentino del siglo XXI»
- Directores de relleno («Desconocido», «Varios») (1 caso, 2 funciones) en Cineteca Madrid. Mejor vacío. Por ejemplo: «Colores primarios»: «Varios autores»
- Dos títulos en el mismo horario: Cines Princesa ×53, Golem Madrid ×25, Renoir Plaza de España ×18, Renoir Retiro ×12, Cines Ideal ×9, Artistic Metropol ×5, Embajadores Ercilla ×5, Cineteca Madrid ×4, Embajadores Glorieta ×3. Ejemplo (Cines Princesa): 2026-12-01 15:50: 'El director' vs 'Iron Boy'
- 13 funciones sin director: Cines Callao (13/19).
- 13 funciones sin link de Letterboxd: Cines Callao (13/19).
- 13 títulos sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Cineteca Madrid: «Capítulo XXXVI: Carta blanca a María Castro y Álvaro Cáceres», «Cuando el guion impulsa la tecnología: Seminario impartido por Priit y Olga Pärn» y 7 más; Artistic Metropol: «ESTUDIOS DE CINE Diciembre 2026 con Alejandro Mucientes», «Cineclub Garabato»; Cines Callao: «Salta Conmigo»; Embajadores Ercilla: «El Apartamento».

## Tablero de fuentes

Cómo viene cada sala: funciones publicadas, hasta qué día llega su programación, cuántas tenía hace una semana, cuántos de los últimos días contestó su fuente, y una barrita por día de las últimas cuatro semanas.

### Buenos Aires

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🟢 Cine York | 39 | 38 | 20/12 | 23 | 7 de 7 días | `▆▆▇▇▇▆▆▆▆▆▆▆▅▅▅▅▅▅▅▄▄▄▄█▇▇▆▆` |
| 🟢 Sala Lugones | 33 | 22 | 13/12 | 47 | 7 de 7 días | `██▇▇▇▇▆▆▇▇▇▆▆██▇▇▇▆▆▆▆▆▅▆▅▅▄` |
| 🟢 Cine Gaumont | 26 | 15 | 2/12 | 32 | 7 de 7 días | `▇▆▅▅▄▄▃▂▆▆▅▅▄▃▄▇▆▆▅▄▃▃██▄▅▄▃` |
| 🟢 Cacodelphia | 20 | 12 | 17/12 | 29 | 7 de 7 días | `▂██▇▇▆▅▄▇▇▆▆▅▄▄█▇▇▇▆▅▄▆▆▅▅▄▃` |
| 🟢 Cine Lorca | 20 | 6 | 2/12 | 11 | 7 de 7 días | `▃▂▇▆▆▅▄▃▂█▇▆▅▄▃▂▂▂▂▂▂▂▂▇▆▆▅▄` |
| 🟢 Centro Cultural Recoleta | 15 | 10 | 31/12 | 4 | 7 de 7 días | `▄▄▄▄▄▄▃▃▃▃▃▃▆▆▆▆▅▅▄▃▂▃▃▃▅██▇` |
| 🟢 Cine Cosmos | 14 | 4 | 2/12 | 16 | 7 de 7 días | `▃▂▅▅▄▃▂▂▂▇▆▅▅▄▃▂▇▆▅▅▄▃▂█▆▅▄▃` |
| 🟢 Amorina | 13 | 12 | 31/12 | 10 | 7 de 7 días | `██▇▇▇▇▇▇▆▆▆▆▆▆▆▆▅▅▄▄▄▄▃▅▅▅▅▅` |
| 🟢 Sala Lúcida | 10 | 8 | 8/12 | 11 | 7 de 7 días | `▄▄▄▄▄▅▅▅▅▅▅▅███▇▇▇▆▅▄▄▄▄▄▅▄▄` |
| 🟢 Centro Cultural Munro | 9 | 9 | 20/12 | 4 | 7 de 7 días | `▆▆████▇▇▆▆▆▆▆▅▅▅▅▅▄▄▃▃▃▇▆▆▆▅` |
| 🟢 MALBA | 8 | 8 | 26/12 | 14 | 7 de 7 días | `▇███▇▇▆▆▆▆▆▅▅▅▅▅▅▄▄▃▃▃▃▃▂▂▂▂` |
| 🟡 Cinema Club Lomas de Zamora | 6 | 6 | 6/12 | 6 | 7 de 7 días | `_______________█▇▆▆▆▅▅▅▃▃▄▅▅` |
| 🟡 Cinema Club Palermo | 6 | 6 | 7/12 | 6 | 7 de 7 días | `_______________█▇▇▆▅▄▅▄▂▂▅▇▅` |
| 🟢 Filo Cine | 6 | 6 | 11/12 | 5 | 7 de 7 días | `▇▇▇▇▇▇▇██▇▇████▇▇▆▅▅▅▅▄█▇▅▅▅` |
| 🟢 Hasta Trilce | 4 | 1 | 8/12 | 6 | 7 de 7 días | `▆▅▆▆▆▆▆█▆▆▆▆▆██▆▆▆▆▆▆▆▅▅▅▅▅▅` |
| 🟢 Biblioteca del Congreso | 3 | 3 | 10/12 | 2 | 7 de 7 días | `███▇▇▇▇▇▇▇▆▆▆▆▆▅▅▃▃▃▃▃▂▂▅▅▅▅` |
| 🟡 Centro Cultural 25 de Mayo | 3 | 3 | 4/12 | 8 | 7 de 7 días | `▅▅▅▅▅▅▅▅▅▅▄▄_████▇▇▇▇▇▇▆▆▅▃▃` |
| 🟡 Cinema Club Recoleta | 3 | 3 | 9/12 | 6 | 7 de 7 días | `_______________█▇▇▆▇▆▅▅▃▃▅▅▄` |
| 🟢 Casa de la Lectura y la Escritura | 2 | 2 | 10/12 | 3 | 7 de 7 días | `________________▆██████▃▆▆▆▆` |
| 🔴 Centro Cultural Borges | 2 | 2 | 13/12 | 5 | caída hace 17 días | `███▇█▇▇▇█▇▆▆▅▄▄▄▄▃▃▂▂▂▂▂▂▂▂▁` |
| 🟢 Lumiton | 2 | 2 | 16/12 | 1 | 7 de 7 días | `██▆▆████████▆▆▆▆▆▆▆▃▃▃▃▆▆▆▆▆` |
| 🟡 Arthaus | 0 | 0 |  | 2 | 6 de 6 días | `▂▂▄▄▄▄▄▄▄▄▄▃█▇▇▇▇▇▆▄▂▂▂▂▂▂▂_` |
| 🟡 Bellas Artes | 0 | 0 |  | 2 | 5 de 5 días | `▅▅▅▅▄____██▇▅▅▅▅▅▅▅▄▄▄▄▄▄▂__` |
| 🔴 Biblioteca Nacional | 0 | 0 |  | 3 | 5 de 5 días | `▆▃▃▃▃▃▃▃▃▃▃▃▃▃▃▃▃_████▆▆▆▆__` |
| 🔴 CCK | 0 | 0 |  | 5 | 0 de 7 días | `████████████▅▅▅▅▅▅▅▅▃▃▃▃▃▃▂_` |
| 🟡 CEA | 0 | 0 |  | 4 | 6 de 6 días | `_______________▆▆▅▆▅▃███▆▅▃_` |
| 🔴 Centro Cultural de la Cooperación | 0 | 0 |  | 0 |  | `██▆▆▆▆▆▆▆▃▃___▃▃____________` |
| 🔴 Cineclub Turdera | 0 | 0 |  | 1 | 4 de 4 días | `_______________███▅▅▅▅▅▅▅___` |
| 🔴 Club Lucero | 0 | 0 |  | 6 | 4 de 4 días | `_______________█▇▅▅▅▅▅▅▃▂___` |
| 🟢 Hoyts Abasto | 631 | 18 | 29/12 | 431 | 7 de 7 días | `▅▇█▇▇▆▆▅██▇▇▆▆▇▇▇▆▆▆▅▅▇▇▆█▇▇` |
| 🟢 Cinemark Palermo | 478 | 22 | 23/12 | 348 | 7 de 7 días | `▅▇█▇▇▆▆▆███▇▇▆▇▇▇▆▆▆▅▅▄▇▆▇▇▇` |
| 🟢 Hoyts Dot | 471 | 17 | 29/12 | 330 | 7 de 7 días | `▅▇█▇▇▆▆▅▅██▇▇▆▆▆▇▆▆▆▅▅▅▇▇█▇▇` |
| 🟢 Cinemark Puerto Madero | 402 | 15 | 29/12 | 291 | 7 de 7 días | `███▇▇▆▆▆███▇▇▆▆▇▇▇▆▆▅▅▇▇▆█▇▇` |
| 🟢 Multiplex Pilar | 290 | 15 | 23/12 | 586 | 7 de 7 días | `▄▇▆▇▆▆▅██▇▇▆▆▅▇▇▆▆▅▅▄▇▆▆▆▅▅▄` |
| 🟢 Cinemark Caballito | 259 | 13 | 29/12 | 191 | 7 de 7 días | `▅▇█▇▇▆▆▅██▇▇▆▆▅▆▇▆▆▅▅▅▄▆▆▇▇▆` |
| 🟢 Multiplex Canning | 238 | 10 | 23/12 | 423 | 7 de 7 días | `█▇▇▇▇▆▆███▇▇▆▆▅▇▆▆▆▅▅▇▇▇▆▆▅▅` |
| 🟢 Multiplex Belgrano | 237 | 19 | 23/12 | 544 | 7 de 7 días | `█▇▇▇▆▆▅▄██▇▆▆▅█▇▆▆▅▅▄▇▇▇▆▅▅▄` |
| 🟢 Multiplex Lavalle | 237 | 16 | 23/12 | 449 | 7 de 7 días | `▇▇▆▇▆▆▅███▇▇▆▆▇▇▇▇▆▆▅▇▇▆▆▅▅▅` |
| 🟢 Cines Pixel | 34 | 10 | 2/12 | 40 | 7 de 7 días | `_____________▄▃██▇▆▅▄▃██▇▆▅▄` |

Sin funciones y sin nada que marcar (salas de festival o que programan cada tanto): Atlas Caballito (desde el 29/11), Avalon (desde el 21/11), Casa del Bicentenario (desde el 29/11), Centro Cultural Leopoldo Marechal (desde el 8/11), Cine Helios (desde el 24/11), Cineclub Farus (desde el 27/11), Escuela Da Vinci (desde el 31/10), Espacio INCAA Morón (desde el 29/11), FADU (desde el 7/10), LABA (desde el 17/11), La Tomada (desde el 28/11), Museo Moderno (desde el 25/10), Museo del Cine (desde el 29/11), Sala Mario Soffici (desde el 21/8), Universidad del Cine (desde el 27/11), Cinépolis Houssay (desde el 30/11), Cinépolis Recoleta (desde el 30/11), Showcase Belgrano (desde el 30/11).

### Madrid

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🔴 Cines Ideal | 178 | 18 | 19/1 | 210 | caída hace 4 días | `▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▂▆▆▅██▇▇▆▅` |
| 🟢 Cines Princesa | 117 | 21 | 3/12 | 111 | 7 de 7 días | `▄▇▇▇▇▆▅▄▃▂_____███▇▆▅▄███▇▆▅` |
| 🟢 Cineteca Madrid | 68 | 55 | 3/1 | 78 | 7 de 7 días | `▆▆▆▅▅▅▅▅▅▅▆▅▅▅▅▆██▇▇▇▇▇▆▇▇▆▆` |
| 🟢 Cine Doré | 65 | 46 | 30/12 | 20 | 7 de 7 días | `▂▂▂▂▂█▇▇▇▇▆▆▆▆▆▅▅▅▄▄▄▃▄▃████` |
| 🟢 Renoir Plaza de España | 60 | 7 | 3/12 | 57 | 7 de 7 días | `▄███▇▆▅▄▃▂_____███▇▆▅▄███▇▆▅` |
| 🟢 Sala Equis | 58 | 16 | 30/12 | 12 | 7 de 7 días | `▇▇▇▆▆▆▆▆▆▅▅▅▅▄▄▄▄▃▃▃▂▂▂███▇▇` |
| 🟢 Embajadores Ercilla | 52 | 35 | 28/12 | 49 | 7 de 7 días | `▄██▇▇▆▅▄█▇▇▆▆▅▅█▇▇▆▅▅▄█▇▇▇▆▅` |
| 🟢 Golem Madrid | 50 | 12 | 3/12 | 55 | 7 de 7 días | `▄▇▇▇▇▆▅▃▇▇█▇▆▅▄██▆▇▆▅▄███▇▆▅` |
| 🟢 Renoir Retiro | 45 | 5 | 3/12 | 95 | 7 de 7 días | `▄▇▇▇▆▅▅▄▃▂_____███▇▆▅█▇██▇▆▅` |
| 🟢 Embajadores Glorieta | 38 | 21 | 11/1 | 50 | 7 de 7 días | `▄▇▇▇▇▆▅▄▇▇▇▇▆▅▅██▇▆▅▅▄▇▇▆▆▅▄` |
| 🟢 Artistic Metropol | 24 | 12 | 10/12 | 33 | 7 de 7 días | `▅▅▇▇▆▅▆▅█▇▆▅▅▅▄▇▆▅▅▅▄▅█▇▆▆▅▅` |
| 🟢 Cines Callao | 19 | 4 | 28/12 | 24 | 7 de 7 días | `▃▇▇▇▆▅▃▂█▇▇▆▄▃▂▂█▇▇▆▆▅▇▇▆▆▆▅` |
| 🟢 Cine Estudio | 15 | 10 | 6/12 | 19 | 7 de 7 días | `▄▄██▇▇▆▆▆▆▅▅▄▄▄▄▆▆▅▅▅▄▆▆▅▅▄▄` |
| 🟢 Museo Reina Sofía | 4 | 4 | 12/12 | 8 | 7 de 7 días | `████▆▆▆▆▆▆▅▄▃▆▆▆▆▆▅▅▄▄▄▄▄▃▃▃` |

---

Generado por `scripts/audit.py`. Para correrlo a mano: `cd ~/cines && python3 scripts/audit.py`. Para que los agentes revisen y arreglen lo que encontró: `/auditoria` en Claude.
