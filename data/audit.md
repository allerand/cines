# Auditoría de la cartelera, martes 22 de diciembre

## 🔴 Hay 24 cosas para mirar, 4 nuevas

Datos de hace 14 h. Buenos Aires: 28 salas y 1.526 funciones. Madrid: 13 salas y 700 funciones.

## Nuevo esta semana

- **Centro Cultural 25 de Mayo** (fuentes): lleva 2 días sin ninguna función (traía ~1 por día), pero la fuente publica 5 ítems en la listing. El scraper se rompió.
- **Cine Gaumont** (fuentes): no tiene ninguna función (traía ~64 por día), y su scraper avisa: la API no contestó el 21/12.
- **Lumiton** (fuentes): lleva 5 días sin ninguna función (traía ~1 por día). Revisá su scraper.
- **Videoclub Ichi** (fuentes): lleva 3 días sin ninguna función (traía ~1 por día). Revisá su scraper.

## Sigue abierto

Ya salió en un informe anterior y todavía no se arregló.

### Buenos Aires

- **Multiplex Pilar** (fuentes, desde el 3/12): publica 42 funciones pero su fuente no contesta hace 20 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Pilar** (fuentes, desde el 15/12): sólo 2 película(s) distinta(s) en 42 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Multiplex Canning** (fuentes, desde el 3/12): publica 38 funciones pero su fuente no contesta hace 20 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Canning** (fuentes, desde el 15/12): sólo 1 película(s) distinta(s) en 38 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Multiplex Lavalle** (fuentes, desde el 3/12): publica 34 funciones pero su fuente no contesta hace 20 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Lavalle** (fuentes, desde el 15/12): sólo 2 película(s) distinta(s) en 34 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Multiplex Belgrano** (fuentes, desde el 3/12): publica 28 funciones pero su fuente no contesta hace 20 días: la fuente no contestó. Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Multiplex Belgrano** (fuentes, desde el 15/12): sólo 2 película(s) distinta(s) en 28 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Cines Pixel** (fuentes, desde el 10/12): sólo 2 película(s) distinta(s) en 22 funciones. Una sala de cadena nunca tiene tan poco: se está publicando data vieja.
- **Bellas Artes** (fuentes, desde el 29/11): lleva 24 días sin ninguna función (traía ~3 por día), y su scraper avisa: la agenda del museo no contestó (HTTP 403).
- **Biblioteca del Congreso** (fuentes, desde el 11/12): lleva 11 días sin ninguna función (traía ~1 por día), pero la fuente publica 1 ítems en la listing. El scraper se rompió.
- **CCK** (fuentes, desde el 14/12): lleva 8 días sin ninguna función (traía ~2 por día), y la fuente tampoco nos deja sondearla (HTTP 403). No es el parser: es acceso al sitio. Revisá que el proxy de scraping siga vivo.
- **Centro Cultural de la Cooperación** (fuentes, desde el 16/11): lleva 34 días sin ninguna función (traía ~2 por día). Revisá su scraper.
- **Cineclub Turdera** (fuentes, desde el 28/11): lleva 3 días sin ninguna función (traía ~1 por día). Revisá su scraper.
- **Filo Cine** (fuentes, desde el 12/12): lleva 10 días sin ninguna función (traía ~2 por día). Revisá su scraper.
- **Sala Lugones** (fuentes, desde el 14/12): lleva 8 días sin ninguna función (traía ~10 por día). Revisá su scraper.
- **Amorina** (categorías, desde el 15/12): hay actividades que no son películas (1 caso). Se descartan en el scraper o en manual_screenings.json. Por ejemplo: 25/12 00:00: «Fiesta de Navidad»

### Madrid

- **Cines Ideal** (fuentes, desde el 16/11): publica 252 funciones pero no scrapeó ninguna en la última corrida: yelmocines.es no devolvió la cartelera (¿Cloudflare?). Lo que se ve es lo último bueno, y se vacía solo a medida que pasan las fechas.
- **Museo Reina Sofía** (fuentes, desde el 13/12): lleva 9 días sin ninguna función (traía ~4 por día). Revisá su scraper.
- **Embajadores Glorieta** (categorías, desde el 16/11): el título trae el ciclo pegado adelante (3 casos). El scraper tiene que partirlo: el ciclo a su columna y el título solo. Por ejemplo: 26/12 12:00: «Volver a soñar: La historia interminable»; 02/01 12:00: «Volver a soñar: Big fish»; 09/01 12:00: «Volver a soñar: Regreso al futuro»

## Qué cambió desde la semana pasada

- **Cine Gaumont** desapareció: 119 → 0 funciones.
- **Showcase Belgrano** desapareció: 34 → 0 funciones.
- **Cinépolis Recoleta** desapareció: 25 → 0 funciones.
- **Cinépolis Houssay** desapareció: 14 → 0 funciones.
- **Cine Lorca** desapareció: 8 → 0 funciones.
- **CEA** desapareció: 4 → 0 funciones.
- **Centro Cultural Munro** desapareció: 3 → 0 funciones.
- **Biblioteca Nacional** desapareció: 1 → 0 funciones.
- …y 18 cines más con cambios de tamaño parecido (corré `python3 scripts/audit.py` para verlos).
- **Cines Princesa** (Madrid) bajó bastante: 265 → 95 funciones.
- **Embajadores Ercilla** (Madrid) bajó bastante: 91 → 34 funciones.
- **Embajadores Glorieta** (Madrid) bajó bastante: 96 → 43 funciones.
- **Artistic Metropol** (Madrid) bajó bastante: 44 → 14 funciones.
- **Cine Doré** (Madrid) bajó bastante: 33 → 15 funciones.
- **Cines Ideal** (Madrid) subió bastante: 86 → 252 funciones.
- Se resolvió: Post to Instagram: su última corrida falló (el 16/12); en la semana fallaron 3 de 35. Mirala en Actions. (estaba desde el 11/12)
- Se resolvió: Centro Cultural Recoleta: hay funciones cuyo título son varias películas juntas (o una película más una charla): así no matchean… (estaba desde el 28/11)
- Se resolvió: Cineteca Madrid: el título en realidad es el copete del ciclo o una actividad, no una película (×6). Ejemplo: 'Relatos de… (estaba desde el 18/11)
- Se resolvió: Videoclub Ichi: hay funciones en una sala que la web no conoce (1 caso). Sumarla a index.html (chip y dirección) o… (estaba desde el 10/12)
- Se resolvió: Centro Cultural 25 de Mayo: el título trae al director pegado (1 caso). El scraper tiene que partirlo: sin eso no encuentra la ficha.… (estaba desde el 16/11)
- Se resolvió: Scrape cartelera (sin postear a IG): su última corrida falló (el 19/12); en la semana fallaron 1 de 7. Mirala en Actions. (estaba desde el 19/12)
- Se resolvió: Sala Equis: publica 19 funciones pero no scrapeó ninguna en la última corrida: la home no carga: <urlopen error timed… (estaba desde el 20/12)
- Se resolvió: Cine Gaumont: publica 14 funciones pero no scrapeó ninguna en la última corrida: la API no contestó el 21/12. Lo que se… (estaba desde el 21/12)
- Se resolvió: Cinépolis Houssay: sólo 2 película(s) distinta(s) en 15 funciones. Una sala de cadena nunca tiene tan poco: se está… (estaba desde el 18/12)

## Festivales

- **MADO** (14 al 24 ene, empieza en 23 días): 64 funciones por delante en 8 salas. Tiene 2 cosas para mirar.
- En el radar y sin cargar: **Festival Lumière en Buenos Aires** (suele ser en febrero).
- Terminaron hace poco: Semana de Cine de Cannes (el 13/12).

## Parte de los agentes

Cada uno tiene una sola cosa a cargo y entrega su parte aunque no tenga nada que decir.

| Agente | Qué cuida | Qué revisó | Resultado |
|---|---|---|---|
| Frescura | que el scrape corra todos los días y las stories salgan | 2 carteleras; las stories de 7 días; 98 corridas de 6 workflows en la semana | 🟡 2 pendientes |
| Fuentes | que ninguna sala se caiga, se quede corta o viva de caché | 60 salas de Buenos Aires con 17 sondas y 120 días de historial; 14 salas de Madrid y 91 días de historial | 🔴 22 para mirar y 🟡 12 pendientes |
| Categorías | que cada dato esté en su casillero: película, ciclo, director, sala | 1.526 funciones de Buenos Aires contra 25 reglas; 700 funciones de Madrid contra 25 reglas; el padrón de index.html (59 salas) | 🔴 2 para mirar y 🟡 6 pendientes |
| Festivales | que ninguno se pase y que los cargados sigan al día | 17 festivales del registro (1 vigentes), 24 del radar y 0 webs | 🟡 3 pendientes |
| Fichas | que cada función tenga sus datos y estén bien escritos | 1.526 funciones de Buenos Aires; 700 funciones de Madrid | 🟡 8 pendientes |

## Pendientes de siempre

Cosas que no rompen la web pero degradan la ficha. Están acá para que no se olviden, no para arreglarlas hoy.

### Festivales y funcionamiento

- **Post to Instagram** (workflow): fallaron 1 de 36 corridas de la semana, la última el 16/12.
- **Scrape cartelera (sin postear a IG)** (workflow): fallaron 1 de 7 corridas de la semana, la última el 19/12.
- **MADO**: 13 programas sin lista de películas («Bajo dos banderas», «Taller de Cine Minero. Un cine a ras de tierra. Programa 1», «Óxido de hierro – Rescates del IDAC», «Taller de Cine Minero. Un cine a ras de tierra. Programa 2»…): mirar si el festival ya la publicó para cargarlas una por una
- **MADO**: en el registro le falta la web
- **Festival Lumière en Buenos Aires**: suele ser en febrero y el registro no tiene su próxima edición: buscar si ya anunció fechas.

### Buenos Aires

- **Cinema Club Recoleta** publica 8 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cinema Club Lomas de Zamora** publica 6 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cinema Club Palermo** publica 5 funciones, pero su scraper avisa: hay funciones en un lugar que el scraper no conoce: sin lugar.
- **Cine York** está por debajo de lo habitual: 3 funciones de 3 películas, contra ~16 de siempre.
- **Centro Cultural Recoleta** está por debajo de lo habitual: 2 funciones de 2 películas, contra ~7 de siempre.
- **Sala Lúcida** está por debajo de lo habitual: 1 función de 1 película, contra ~10 de siempre.
- **CEA** lleva 1 día sin ninguna función (traía ~2 por día); entra y sale del cero seguido, puede que no haya programado.
- **Casa de la Lectura y la Escritura** lleva 11 días sin ninguna función (traía ~1 por día) y su sonda tampoco ve nada publicado. Si el cine sigue programando, cambió dónde publica: hay que mirar la sonda y el scraper.
- **Centro Cultural Munro** lleva 1 día sin ninguna función (traía ~3 por día); entra y sale del cero seguido, puede que no haya programado.
- Se quedan sin programación entre hoy y mañana: Cineclub Farus (hasta el 23/12; suele tener ~10 días por delante). Si su web ya publicó lo que sigue, el scraper no lo está viendo.
- Títulos con la versión o el tipo de sesión pegados (VOSE, 35 mm) (2 casos) en Cinema Club Lomas de Zamora, Cinema Club Palermo. Limpiar en el scraper. Por ejemplo: 23/12 20:00: «Elf (Doblada)»; 23/12 22:15: «El Grinch (Doblada)»
- Títulos con un tramo en mayúsculas (2 casos) en Cine Helios (2). Pasarlos por run._fix_caps. Por ejemplo: 07/01 21:00: «CLUB NIPÓN-NINJA SCROLL de Yoshiaki Kawajiri 1993»; 21/01 21:00: «CLUB NIPÓN-VAMPIRE HUNTER D de Toyoo Ashida 1985»
- Directores de relleno («Desconocido», «Varios») (1 caso, 2 funciones) en Hasta Trilce. Mejor vacío. Por ejemplo: «Película sorpresa»: «Desconocido»
- Dos títulos en el mismo horario: Centro Cultural Borges ×5. Ejemplo (Centro Cultural Borges): 2026-12-23 19:00: 'Alfredo Arias, el hombre de las mil y una cabezas' vs 'Fantarias'
- Sin link de entradas: MALBA ×29, Museo del Cine ×22, Arthaus ×3, Cine York ×3, Hasta Trilce ×2, Museo Moderno ×2, Universidad del Cine ×1. Ejemplo (MALBA): Ciudad de María
- 6 funciones sin link de Letterboxd: Cine York (2/3), Museo Moderno (2/2), Sala Lúcida (1/1), Universidad del Cine (1/1).
- 1 título sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Amorina: «Fiesta de Navidad».

### Madrid

- **Golem Madrid** está por debajo de lo habitual: 32 funciones de 9 películas, contra ~81 de siempre.
- Se quedan sin programación entre hoy y mañana: Golem Madrid (hasta el 23/12; suele tener ~5 días por delante). Si su web ya publicó lo que sigue, el scraper no lo está viendo.
- Títulos con la versión o el tipo de sesión pegados (VOSE, 35 mm) (1 caso) en Artistic Metropol. Limpiar en el scraper. Por ejemplo: 22/12 12:00: «FATHERLAND V.O.S.E. | Sesión Teta»
- Títulos con un tramo en mayúsculas (2 casos) en Artistic Metropol (2). Pasarlos por run._fix_caps. Por ejemplo: 22/12 12:00: «FATHERLAND V.O.S.E. | Sesión Teta»; 22/12 20:00: «ESTUDIOS DE CINE Diciembre 2026 con Alejandro Mucientes»
- Directores de relleno («Desconocido», «Varios») (2 casos) en Cineteca Madrid (2). Mejor vacío. Por ejemplo: «Adiós al lenguaje»: «Varios autores»; «CIMA Proyecta: María y los demás + El palacio de la luna»: «Varias autoras»
- Dos títulos en el mismo horario: Cines Princesa ×43, Golem Madrid ×14, Cines Ideal ×13, Renoir Plaza de España ×12, Renoir Retiro ×10, Artistic Metropol ×5, Embajadores Glorieta ×3, Cines Callao ×2, Cineteca Madrid ×2, Embajadores Ercilla ×2. Ejemplo (Cines Princesa): 2026-12-22 15:50: 'Club Kid' vs 'Dune: Parte tres'
- 31 funciones sin director: Cines Callao (31/44).
- 31 funciones sin link de Letterboxd: Cines Callao (31/44).
- 5 títulos sin ningún dato (ni director, ni año, ni duración, ni Letterboxd): puede que no sean películas. Embajadores Glorieta: «Cortos TAI 4», «Cortos TAI 5»; Artistic Metropol: «ESTUDIOS DE CINE Diciembre 2026 con Alejandro Mucientes»; Cines Callao: «Salta Conmigo»; Cineteca Madrid: «Capítulo XXXVII: Botánica musical (sonidos que florecen)».

## Tablero de fuentes

Cómo viene cada sala: funciones publicadas, hasta qué día llega su programación, cuántas tenía hace una semana, cuántos de los últimos días contestó su fuente, y una barrita por día de las últimas cuatro semanas.

### Buenos Aires

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🟢 Cacodelphia | 43 | 10 | 28/1 | 18 | 7 de 7 días | `▄▆▆▅▅▄▃▃█▇▆▆▅▄▃▆▅▅▄▃▃▃▆▅▅▆▆▅` |
| 🟢 MALBA | 35 | 34 | 24/1 | 18 | 7 de 7 días | `▃▃▃▃▂▂▂▆▇▂▇▆▆▅▅▅▅▅▅▄▄▄███▇▇▆` |
| 🟢 Museo del Cine | 22 | 22 | 24/1 | 0 | a mano | `▁▁▁▁▁▁_█████▅_________██████` |
| 🟢 Cine Cosmos | 16 | 8 | 23/12 | 16 | 7 de 7 días | `▃▂█▆▅▄▃▃▂▆▆▅▄▃▃▂▇▆▅▅▄▃▂▇▆▅▅▄` |
| 🟢 Centro Cultural Borges | 15 | 7 | 17/2 | 10 | 6 de 7 días | `▃▃▂▂▂▂▂▇▇███▇▆▇██▇▇▆▅▅▆▆▆█▇▆` |
| 🟢 Cine Helios | 13 | 11 | 31/1 | 3 | 7 de 7 días | `▂_________________▂▃▃▃▃▃████` |
| 🟡 Cinema Club Recoleta | 8 | 8 | 30/12 | 3 | 7 de 7 días | `▅▅▄▄▅▆▅▃▃▃▅▇▇▇▅▅▃▅▅▅▅▃▃█████` |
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
| 🔴 Cine Gaumont | 0 | 0 |  | 119 | 7 de 7 días | `▃██▄▅▄▃█▇▇▅▅▄▃▃▆▆▅▄▄▃█▇▆▅▅▄▂` |
| 🔴 Cineclub Turdera | 0 | 0 |  | 0 | 3 de 3 días | `████__________________███___` |
| 🔴 Filo Cine | 0 | 0 |  | 0 |  | `▅▄█▇▅▅▅▅▅▄▃▂▂▂▂▂▂▂__________` |
| 🔴 Lumiton | 0 | 0 |  | 1 | 2 de 2 días | `▅▅██████████▅▅▅▅▅▅▅▅▅▅▅_____` |
| 🔴 Sala Lugones | 0 | 0 |  | 0 |  | `██▇█▇▇▆▆▆▅▅▅▄▃▃▃▃▂▂▁________` |
| 🔴 Videoclub Ichi | 0 | 0 |  | 1 | 4 de 4 días | `_______________██████████___` |
| 🟢 Hoyts Abasto | 320 | 9 | 6/1 | 743 | 7 de 7 días | `▄▆▆▅▇▇▆██▇██▇▇▇███▇▇▇▇▆▆▆▅▅▄` |
| 🟢 Hoyts Dot | 269 | 6 | 6/1 | 536 | 7 de 7 días | `▄▄▆▆▇▆▆▅█▇██▇▇▆▇▇█▇▇▆▆▆▅▆▅▅▄` |
| 🟢 Cinemark Palermo | 216 | 8 | 6/1 | 591 | 7 de 7 días | `▄▄▆▆▇▆▆██▇█▇▇▆▆███▇▇▇▇▆▆▅▅▄▄` |
| 🟢 Cinemark Puerto Madero | 200 | 8 | 6/1 | 494 | 7 de 7 días | `▄▆▆▆▇▆▆██▇▇█▇▇▇████▇▇▇▆▆▆▅▅▄` |
| 🟢 Cinemark Caballito | 171 | 6 | 6/1 | 371 | 7 de 7 días | `▄▄▆▅▆▆▅█▇███▇▇▆█▇██▇▇▇▆▆▆▅▅▄` |
| 🔴 Multiplex Pilar | 42 | 2 | 23/12 | 178 | caída hace 20 días | `█▇▇▇▆▆▅█▇▇▆▆▅▅▄▄▃▃▃▃▃▃▃▃▃▂▂▂` |
| 🔴 Multiplex Canning | 38 | 1 | 23/12 | 166 | caída hace 20 días | `██▇▇▆▆▅██▇▇▆▆▅▅▄▄▄▄▄▄▄▄▃▃▃▂▂` |
| 🔴 Multiplex Lavalle | 34 | 2 | 23/12 | 144 | caída hace 20 días | `█▇▇▆▆▆▅█▇▇▆▆▅▅▄▄▃▃▃▃▃▃▃▃▃▂▂▂` |
| 🔴 Multiplex Belgrano | 28 | 2 | 23/12 | 124 | caída hace 20 días | `█▇▇▆▆▅▅█▇▇▆▆▅▄▄▃▃▃▃▃▃▃▂▂▂▂▂▂` |
| 🔴 Cines Pixel | 22 | 2 | 23/12 | 87 | 7 de 7 días | `▃▆▆▅▅▄▃▇▆▆▅▅▄▃▂▂█▇▇▆▅▅▄▄▄▃▃▂` |

Sin funciones y sin nada que marcar (salas de festival o que programan cada tanto): Atlas Caballito (desde el 29/11), Avalon (desde el 21/11), Biblioteca Nacional (desde el 15/12), Casa del Bicentenario (desde el 29/11), Centro Cultural Leopoldo Marechal (desde el 8/11), Cine Lorca (desde el 21/12), Cineclub Florida (desde el 3/12), Club Lucero (desde el 27/11), Escuela Da Vinci (desde el 31/10), Espacio INCAA Morón (desde el 29/11), FADU (desde el 7/10), LABA (desde el 17/11), La Tomada (desde el 28/11), Cinépolis Houssay (desde el 21/12), Cinépolis Recoleta (desde el 21/12), Showcase Belgrano (desde el 21/12).

### Madrid

| Sala | Func. | Títulos | Hasta | Hace 7 días | Fuente | Cuatro semanas |
|---|---:|---:|---|---:|---|---|
| 🔴 Cines Ideal | 252 | 19 | 16/2 | 86 | caída hace 1 día | `▅▇▇▆▆▅▄██▇▇▆▅▅▄▃▃▂▂▂▂▂▂▂▂▂▇▆` |
| 🟢 Cines Princesa | 95 | 16 | 26/12 | 265 | 7 de 7 días | `▃▇▇▇▆▅▅█▇▇▇▆▅▄▆▇▇▆▅▅▄▇▇▇▆▆▅▄` |
| 🟢 Renoir Plaza de España | 50 | 6 | 24/12 | 59 | 7 de 7 días | `▃▇▇▇▆▅▅█▇▇▇▆▅▅▄▇▇▇▆▅▄▄▇▇▇▆▅▄` |
| 🟢 Cineteca Madrid | 47 | 41 | 31/1 | 59 | 7 de 7 días | `██▇██▇▇▇█▇▇▇▇▆▆▆▆▆▆▅▄▆▆▆▆▆▅▅` |
| 🟢 Cines Callao | 44 | 3 | 31/1 | 35 | 7 de 7 días | `▄▆▅▅▅▅▄▃▆▅▅▄▄▃▃▂██▇▇▆▆▅▅▇▆▆▇` |
| 🟢 Embajadores Glorieta | 43 | 26 | 21/2 | 96 | 7 de 7 días | `▄▇▇▆▆▅▄██▇▇▆▆▅▄▇▇▆▆▅▄▇▇▇▆▆▅▄` |
| 🟢 Renoir Retiro | 40 | 5 | 24/12 | 48 | 7 de 7 días | `▆▆▇▇▆▅▄█▇▇▇▆▆▅▄▇▇▇▆▆▅▄▇▇▇▆▅▄` |
| 🟢 Embajadores Ercilla | 34 | 18 | 11/1 | 91 | 7 de 7 días | `▄▇▆▇▆▅▅██▇▇▇▆▅▄▇▆▆▅▄▄▆▆▆▅▅▄▃` |
| 🟡 Golem Madrid | 32 | 9 | 23/12 | 46 | 7 de 7 días | `▄███▇▆▅▄███▇▆▅▄▃██▇▆▅▄██▇▆▅▄` |
| 🟢 Cine Estudio | 18 | 8 | 3/1 | 15 | 7 de 7 días | `▅▇▆▅▅▄▄▄▅▅▇█▇▇▆▆▇▆▅▅▄▄▄▅▆▆▅▄` |
| 🟢 Sala Equis | 16 | 7 | 30/12 | 29 | 7 de 7 días | `▂▂███▇▇▇▇▇▇▆▆▆▆▅▅▅▅▄▄▄▄▄▃▃▃▃` |
| 🟢 Cine Doré | 15 | 15 | 30/12 | 33 | 7 de 7 días | `▃▄▃█████▇▇▆▂▂▆▆▆▅▅▅▅▄▄▄▄▃▃▃▃` |
| 🟢 Artistic Metropol | 14 | 7 | 24/12 | 44 | 7 de 7 días | `▅▇▆▆▅▅▅▅█▇▆▆▅▄▃▆▅▅▄▄▆▆▇▆▅▅▄▄` |
| 🔴 Museo Reina Sofía | 0 | 0 |  | 0 | 0 de 1 días | `███▇▅▅▅▅▅▅▅▅▅▅▅▅▅▄▃_________` |

---

Generado por `scripts/audit.py`. Para correrlo a mano: `cd ~/cines && python3 scripts/audit.py`. Para que los agentes revisen y arreglen lo que encontró: `/auditoria` en Claude.
