#!/usr/bin/env python3
"""
Benchmark de cuentas de Instagram parecidas a @sitedigocine. Sólo lee.

Lee data/ig_benchmark.pedido (una línea por grupo: "región, tipo: cuenta cuenta
...") y trae por Business Discovery, de cada cuenta pública de empresa o creador,
los seguidores y sus últimas publicaciones. Lo que va antes de la coma es la
región, y el informe compara las regiones entre sí. Mide qué formato y qué tipo
de pieza le rinde más a cada una (los me gusta de cada posteo contra la mediana
de esa cuenta, para poder comparar una cuenta chica con una grande) y manda el
informe por mail a la casilla de la auditoría.

    IG_USER_ID=... IG_ACCESS_TOKEN=... GMAIL_USER=... GMAIL_APP_PASSWORD=... \\
        python3 scripts/ig_benchmark.py

Corre en GitHub (ig-benchmark.yml) al pushear un cambio al pedido, que es donde
está el token. La app de Meta es la misma que publica las stories y lee algunas
salas en el scrape: si ya usó USO_TOPE% de su límite de pedidos por hora, el
benchmark espera a que baje en vez de gastárselo. Al log, que es público, van sólo los totales y las cuentas que no
se pudieron leer: los textos de los posteos van por mail.
"""
import json
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ig_diagnostico as diag  # noqa: E402  (pedir y mandar)

RAIZ = Path(__file__).resolve().parent.parent
PEDIDO = RAIZ / "data" / "ig_benchmark.pedido"
POSTEOS = 30
MINIMO = 8            # posteos con me gusta para que una cuenta entre en los totales
TOPE = 50             # cuántos posteos van en la lista de los que más rindieron
CAMPOS = "caption,media_type,media_product_type,timestamp,like_count,comments_count,permalink"
LIMITE = {4, 17, 32, 613}     # códigos de Meta para "demasiados pedidos"
USO_TOPE = 60         # % del límite de pedidos de la app desde el que el benchmark espera
ESPERA = 300          # segundos entre una mirada y otra mientras espera
ESPERA_MAX = 80 * 60  # lo más que espera en total; después corta y lo dice
BA = timezone(timedelta(hours=-3))
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio",
         "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

# Qué tipo de pieza es, por lo que dice el texto (en castellano, inglés, francés,
# italiano, portugués y alemán). Un posteo puede ser de varios.
TIPOS = {
    "lista o ranking": r"\btop ?\d|\b\d+ (?:films?|movies|pel[ií]culas|pelis|filmes?|t[ií]tulos|titles|titres)\b"
                       r"|\bmejores\b|\bbest\b|\bfavou?rite|\branking\b|\bmeilleur|\bmigliori\b|\bmelhores\b"
                       r"|\bbeste[nr]?\b|\bclassement\b|\bclassifica\b",
    "agenda o programación": r"\bthis week\b|\besta semana\b|\bweekend\b|\bfinde\b|\bfin de semana\b|\btonight\b"
                             r"|\besta noche\b|\bthis month\b|\beste mes\b|\bcalendar\b|\bagenda\b"
                             r"|\bprogramaci[oó]n\b|\bline-?up\b|\bschedule\b|\bcoming soon\b"
                             r"|\bcette semaine\b|\bce soir\b|\bce week-?end\b|\bce mois\b|\bprogramme\b"
                             r"|\bquesta settimana\b|\bstasera\b|\bprogramma\b|\bfim de semana\b"
                             r"|\bprograma[çc][ãa]o\b|\bdiese woche\b|\bheute abend\b|\bprogramm\b",
    "recomendación": r"\bpicks?\b|\brecommend|\brecomend|\bmust[- ]see\b|\bdon'?t miss\b|\bno te pierdas\b"
                     r"|\bimperdible\b|\bwhat to (?:see|watch)\b|\bqu[eé] ver\b|\b[àa] voir\b|\bne manquez pas\b"
                     r"|\bda non perdere\b|\bconsigli|\bimperd[ií]vel\b|\bnicht verpassen\b|\bempfehl",
    "estreno o entradas": r"\bnow playing\b|\bopens\b|\bopening\b|\bestren|\bin theaters\b|\ben cines?\b"
                          r"|\bpremiere\b|\bnow showing\b|\btickets?\b|\bentradas\b|\bon sale\b|\bsold out\b|\bagotad"
                          r"|\ben salles?\b|\bsortie\b|\bavant-premi[eè]re\b|\bbillets?\b|\bcomplet\b|\bal cinema\b"
                          r"|\bin sala\b|\banteprima\b|\bbiglietti\b|\bestreia\b|\bingressos\b|\bim kino\b|\bausverkauft\b",
    "efeméride o aniversario": r"\banniversary\b|\baniversario\b|\bborn\b|\bnaci[oó]\b|\bcumple|\byears ago\b"
                               r"|\bon this day\b|\bhace \d+ a[ñn]os\b|\bbirthday\b|\banniversaire\b"
                               r"|\bil y a \d+ ans\b|\banniversario\b|\b\d+ anni fa\b|\banivers[aá]rio\b"
                               r"|\bh[aá] \d+ anos\b|\bjubil[aä]um\b|\bgeburtstag\b|\bvor \d+ jahren\b"
                               r"|\bnée? le\b|\bnasceu\b",
    "homenaje por una muerte": r"\brip\b|\bin memoriam\b|\bmuri[oó]\b|\bfalleci|\brest in peace\b|\bpassed away\b"
                               r"|\b1[89]\d\d ?[-–] ?20\d\d\b|\bnous a quitt|\bd[ée]c[ée]d[ée]|\bdisparu"
                               r"|\bscompars[oa]\b|\b[èe] morto\b|\bfaleceu\b|\bmorreu\b|\bverstorben\b|\bgestorben\b",
    "archivo, rodaje o fílmico": r"\bbehind the scenes\b|\bbts\b|\bon set\b|\brodaje\b|\barchive\b|\barchivo\b"
                                 r"|\b(?:16|35|70) ?mm\b|\bf[ií]lmico\b|\bcelluloid\b|\bprint\b|\bpellicule\b"
                                 r"|\btournage\b|\bpellicola\b|\bdreharbeiten\b",
    "restauración o reestreno": r"\brestor(?:ed|ation)\b|\brestaurad[ao]s?\b|\brestauraci[oó]n\b|\brestaur[ée]e?s?\b"
                                r"|\brestauration\b|\brestaurat[ao]\b|\brestauro\b|\brestauriert\b|\b4k\b"
                                r"|\bremaster|\bre-?release|\breestren|\bressortie\b|\breprise\b",
    "sorteo": r"\bgiveaway\b|\bsorteo\b|\bsorteamos\b|\bconcurso\b|\bgan[aá]\b|\bwin (?:a|two|tickets)\b"
              r"|\bconcours\b|\b[àa] gagner\b|\bconcorso\b|\bin palio\b|\bsorteio\b|\bgewinnspiel\b|\bverlos",
    "charla o invitado": r"\bq ?& ?a\b|\bin person\b|\bcharla\b|\bintroduced by\b|\bin conversation\b"
                         r"|\bconversatorio\b|\bdebate\b|\bwith (?:the )?director\b|\bcon (?:la |el )?director"
                         r"|\brencontre\b|\ben pr[ée]sence\b|\bincontro\b|\bin presenza\b|\bconversa\b"
                         r"|\bgespr[aä]ch\b|\bzu gast\b",
}


def primera_linea(texto: str, tope: int = 110) -> str:
    for linea in (texto or "").splitlines():
        linea = re.sub(r"\s+", " ", linea).strip()
        if linea:
            return linea if len(linea) <= tope else linea[:tope - 3].rstrip() + "..."
    return ""


def tipos_de(texto: str) -> list:
    t = (texto or "").lower()
    out = [nombre for nombre, rx in TIPOS.items() if re.search(rx, t)]
    if re.match(r"\s*[\"“«‘']", texto or ""):
        out.append("cita o frase")
    if re.search(r"[?¿]", primera_linea(texto, 400)):
        out.append("pregunta")
    return out


def formato(m: dict) -> str:
    if m.get("media_product_type") == "REELS":
        return "reel"
    return {"CAROUSEL_ALBUM": "carrusel", "IMAGE": "foto", "VIDEO": "video"}.get(m.get("media_type"), "otro")


def uso_de(headers) -> int:
    """El porcentaje más alto que Meta dice que la app ya usó de su límite de pedidos (0 si no dice)."""
    picos = []
    for clave in ("x-app-usage", "x-business-use-case-usage"):
        try:
            datos = json.loads((headers or {}).get(clave) or "null")
        except ValueError:
            continue
        if not isinstance(datos, dict):
            continue
        filas = [datos] if clave == "x-app-usage" else [f for v in datos.values() for f in (v or [])]
        for f in filas:
            if isinstance(f, dict):
                picos += [int(f.get(k) or 0) for k in ("call_count", "total_cputime", "total_time")]
    return max(picos, default=0)


def pedir(camino: str, **params) -> tuple:
    """GET a la Graph API como diag.pedir, pero devuelve también el uso del límite de la app."""
    params.setdefault("access_token", diag.TOKEN)
    url = f"{diag.API}{camino}?{urllib.parse.urlencode(params)}"
    ultimo = ""
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url), timeout=30) as r:
                return json.loads(r.read()), uso_de(r.headers)
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read().decode("utf-8", "replace")).get("error", {})
            except ValueError:
                err = {}
            uso = max(uso_de(e.headers), 100 if err.get("code") in LIMITE else 0)
            return {"_error": {"http": e.code, "codigo": err.get("code"),
                               "mensaje": diag.limpio(err.get("message", ""))}}, uso
        except (urllib.error.URLError, OSError) as e:
            ultimo = diag.limpio(e)
    return {"_error": {"mensaje": f"sin red: {ultimo}"}}, 0


def esperar(uso: int, esperado: list) -> bool:
    """Mientras la app tenga usado USO_TOPE% o más de su límite, espera. False si no bajó a tiempo."""
    while uso >= USO_TOPE:
        if esperado[0] + ESPERA > ESPERA_MAX:
            return False
        print(f"La app de Instagram lleva usado el {uso}% de su límite de pedidos: espero "
              f"{ESPERA // 60} minutos.", flush=True)
        time.sleep(ESPERA)
        esperado[0] += ESPERA
        _, uso = pedir(f"/{diag.USUARIO}", fields="id")
    return True


def leer_con_paciencia(cuenta: str, esperado: list) -> tuple:
    """leer(), pero si Instagram frena por límite de pedidos, espera y reintenta esa misma lectura.
    (El 9/12/2026 la consulta liviana decía que había cupo y cada Business Discovery seguía frenado.)"""
    bd, uso = leer(cuenta)
    while (bd.get("_error") or {}).get("codigo") in LIMITE and esperado[0] + ESPERA <= ESPERA_MAX:
        print(f"Instagram frenó por límite de pedidos: espero {ESPERA // 60} minutos y vuelvo a probar.", flush=True)
        time.sleep(ESPERA)
        esperado[0] += ESPERA
        bd, uso = leer(cuenta)
    return bd, uso


def leer(cuenta: str, campos: str = CAMPOS) -> tuple:
    """(lo que trae Business Discovery de la cuenta, uso del límite de la app)."""
    pedido = (f"business_discovery.username({cuenta})"
              f"{{username,name,followers_count,media_count,media.limit({POSTEOS}){{{campos}}}}}")
    r, uso = pedir(f"/{diag.USUARIO}", fields=pedido)
    err = r.get("_error")
    if err and "media_product_type" in campos and "media_product_type" in str(err.get("mensaje", "")):
        return leer(cuenta, campos.replace(",media_product_type", ""))
    if err:
        return {"_error": err}, uso
    return r.get("business_discovery") or {"_error": {"mensaje": "Instagram no devolvió nada"}}, uso


def mediana(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def analizar(grupo: str, cuenta: str, bd: dict) -> dict:
    posts = [p for p in ((bd.get("media") or {}).get("data") or []) if isinstance(p, dict)]
    likes = [p["like_count"] for p in posts if isinstance(p.get("like_count"), int)]
    med = mediana(likes)
    fechas = sorted(datetime.strptime(p["timestamp"], "%Y-%m-%dT%H:%M:%S%z") for p in posts if p.get("timestamp"))
    dias = (fechas[-1] - fechas[0]).total_seconds() / 86400 if len(fechas) > 1 else 0
    filas = []
    for p in posts:
        texto = p.get("caption") or ""
        lk = p.get("like_count")
        filas.append({
            "cuenta": bd.get("username") or cuenta, "grupo": grupo, "formato": formato(p), "tipos": tipos_de(texto),
            "rinde": round(lk / med, 2) if med and isinstance(lk, int) else None,
            "me_gusta": lk, "comentarios": p.get("comments_count"),
            "dia": (p.get("timestamp") or "")[:10], "link": p.get("permalink") or "",
            "texto": primera_linea(texto),
        })
    por_formato = {}
    for f in filas:
        por_formato.setdefault(f["formato"], []).append(f)
    seg = bd.get("followers_count") or 0
    inter = [(f["me_gusta"] or 0) + (f["comentarios"] or 0) for f in filas if isinstance(f["me_gusta"], int)]
    rinde_formato = {}
    for k, v in por_formato.items():
        valores = [x["rinde"] for x in v if x["rinde"] is not None]
        if len(valores) >= 2:
            rinde_formato[k] = round(mediana(valores), 2)
    return {
        "grupo": grupo, "cuenta": bd.get("username") or cuenta, "seguidores": seg,
        "publicaciones": bd.get("media_count"),
        "por_semana": round(len(fechas) / dias * 7, 1) if dias >= 1 else None,
        "ultimo": fechas[-1].date().isoformat() if fechas else "",
        "mezcla": {k: round(100 * len(v) / len(filas)) for k, v in por_formato.items()} if filas else {},
        "me_gusta_tipico": med, "con_me_gusta": len(likes),
        "interaccion": round(100 * mediana(inter) / seg, 2) if inter and seg else None,
        "rinde_por_formato": rinde_formato,
        "posteos": filas,
    }


def resumen_por(clave: str, filas: list) -> list:
    """(valor, rinde típico, posteos, cuentas), del que más rinde al que menos."""
    grupos = {}
    for f in filas:
        if f["rinde"] is None:
            continue
        valores = f[clave] if isinstance(f[clave], list) else [f[clave]]
        for v in valores or ["sin tipo reconocible"]:
            grupos.setdefault(v, []).append(f)
    out = [(v, round(mediana([f["rinde"] for f in fs]), 2), len(fs), len({f["cuenta"] for f in fs}))
           for v, fs in grupos.items()]
    return sorted(out, key=lambda x: (-x[1], -x[2]))


def n(x) -> str:
    return "-" if x is None else f"{x:,.0f}".replace(",", ".")


def r(x) -> str:
    return "-" if x is None else f"{x:.1f}".replace(".", ",")


def region(grupo: str) -> str:
    """Lo que va antes de la coma en el nombre del grupo: "EE.UU., salas" es EE.UU."""
    return grupo.split(",", 1)[0].strip()


def activa(c: dict, hoy: datetime) -> bool:
    """Publicó algo en el último año."""
    return bool(c["ultimo"]) and c["ultimo"] >= (hoy - timedelta(days=365)).date().isoformat()


def linea_posteo(f: dict, con_cuenta: bool = True) -> str:
    tipos = f" [{', '.join(f['tipos'])}]" if f["tipos"] else ""
    quien = f"@{f['cuenta']} ({region(f['grupo'])}), " if con_cuenta else ""
    return (f"{r(f['rinde'])}x {quien}{f['formato']}, {f['dia']}, {n(f['me_gusta'])} me gusta{tipos}: "
            f"{f['texto']}\n      {f['link']}")


def informe(cuentas: list, errores: dict, pedidas: int, sin_tipo_de_producto: bool) -> str:
    hoy = datetime.now(BA)
    validas = [c for c in cuentas if c["con_me_gusta"] >= MINIMO and c["me_gusta_tipico"] and activa(c, hoy)]
    quietas = [c for c in cuentas if c["posteos"] and not activa(c, hoy)]
    filas = [f for c in validas for f in c["posteos"]]
    grupos = list(dict.fromkeys(c["grupo"] for c in cuentas))
    regiones = list(dict.fromkeys(region(c["grupo"]) for c in validas))
    out = [f"Benchmark de Instagram, {hoy.day} de {MESES[hoy.month - 1]} de {hoy.year}", "",
           f"Cuentas leídas: {len(cuentas)} de {pedidas}. Las demás no existen con ese nombre o no son de "
           "empresa ni de creador, y Business Discovery no las deja leer.",
           f"De cada una, sus últimos {POSTEOS} posteos. \"Rinde\" es cuántas veces los me gusta típicos de la "
           "cuenta sacó ese posteo: 1,0 es lo normal de esa cuenta, 2,0 el doble.",
           f"En los totales entran las {len(validas)} cuentas con al menos {MINIMO} posteos con me gusta a la vista "
           f"y alguno del último año ({len(filas)} posteos)."]
    if quietas:
        out.append("Sin posteos en el último año, fuera de los totales: "
                   + ", ".join(f"@{c['cuenta']}" for c in quietas) + ".")
    if sin_tipo_de_producto:
        out.append("Instagram no dio el tipo de producto: los reels cuentan como video.")
    if len(regiones) > 1:
        out += ["", "POR REGIÓN"]
        for rg in regiones:
            cs = [c for c in validas if region(c["grupo"]) == rg]
            fs = [f for f in filas if region(f["grupo"]) == rg]
            out.append(f"  {rg}: {len(cs)} cuenta{'' if len(cs) == 1 else 's'}, {len(fs)} posteos; seguidores típicos "
                       f"{n(mediana([c['seguidores'] for c in cs]))}, {r(mediana([c['por_semana'] for c in cs]))} "
                       f"posteos por semana, interacción típica {r(mediana([c['interaccion'] for c in cs]))}%")
            out.append("    formato: " + "; ".join(f"{v} {r(m)} ({k})" for v, m, k, _ in resumen_por("formato", fs)))
            tipos = [x for x in resumen_por("tipos", fs) if x[2] >= 5]
            out.append("    tipo: " + ("; ".join(f"{v} {r(m)} ({k})" for v, m, k, _ in tipos) or "-"))
    out += ["", "CUENTAS"]
    for g in grupos:
        out.append(f"[{g}]")
        for c in sorted((c for c in cuentas if c["grupo"] == g), key=lambda c: -c["seguidores"]):
            mezcla = ", ".join(f"{k} {v}%" for k, v in sorted(c["mezcla"].items(), key=lambda x: -x[1]))
            mejor = max(c["rinde_por_formato"].items(), key=lambda x: x[1]) if c["rinde_por_formato"] else None
            out.append(f"  @{c['cuenta']}: {n(c['seguidores'])} seguidores, {r(c['por_semana'])} posteos por semana, "
                       f"último el {c['ultimo'] or '-'}; {mezcla or 'sin posteos'}; {n(c['me_gusta_tipico'])} "
                       f"me gusta típicos, interacción {r(c['interaccion'])}%"
                       + (f"; rinde más: {mejor[0]} {r(mejor[1])}" if mejor else ""))
    out += ["", "QUÉ FORMATO RINDE MÁS"]
    out.append("  Todas: " + "; ".join(f"{v} {r(m)} ({k} posteos)" for v, m, k, _ in resumen_por("formato", filas)))
    for g in grupos:
        fs = [f for f in filas if f["grupo"] == g]
        if fs:
            out.append(f"  {g}: " + "; ".join(f"{v} {r(m)} ({k})" for v, m, k, _ in resumen_por("formato", fs)))
    out += ["", "QUÉ TIPO DE PIEZA RINDE MÁS (por el texto del posteo)"]
    for v, m, k, cs in resumen_por("tipos", filas):
        out.append(f"  {v}: {r(m)} ({k} posteos en {cs} cuentas)")
    for g in grupos:
        fs = [f for f in filas if f["grupo"] == g]
        mejores = [x for x in resumen_por("tipos", fs) if x[2] >= 3][:4]
        if mejores:
            out.append(f"  {g}: " + "; ".join(f"{v} {r(m)} ({k})" for v, m, k, _ in mejores))
    grandes = [f for c in validas if c["me_gusta_tipico"] >= 10 for f in c["posteos"] if f["rinde"] is not None]
    out += ["", "LOS 3 MEJORES DE CADA TIPO (de cuentas con 10 o más me gusta típicos)"]
    for v, m, k, _ in resumen_por("tipos", filas):
        mejores = sorted((f for f in grandes if v in f["tipos"]), key=lambda f: -f["rinde"])[:3]
        if k >= 5 and mejores:
            out.append(f"  {v} ({r(m)} típico, {k} posteos)")
            out += ["    " + linea_posteo(f) for f in mejores]
    out += ["", f"LOS {TOPE} POSTEOS QUE MÁS RINDIERON (de cuentas con 10 o más me gusta típicos)"]
    for f in sorted(grandes, key=lambda f: -f["rinde"])[:TOPE]:
        out.append("  " + linea_posteo(f))
    out += ["", "LOS 3 MEJORES DE CADA CUENTA"]
    for c in validas:
        mejores = sorted((f for f in c["posteos"] if f["rinde"] is not None), key=lambda f: -f["rinde"])[:3]
        if mejores:
            out.append(f"  @{c['cuenta']} ({c['grupo']})")
            out += ["    " + linea_posteo(f, con_cuenta=False) for f in mejores]
    if errores:
        out += ["", "NO SE PUDIERON LEER"]
        out += [f"  @{k}: {v}" for k, v in errores.items()]
    return diag.limpio("\n".join(out)) + "\n"


def pedidas() -> list:
    """[(grupo, cuenta)] del pedido, sin repetir."""
    out, vistas = [], set()
    for linea in PEDIDO.read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if ":" not in linea:
            continue
        grupo, cuentas = linea.split(":", 1)
        for c in cuentas.split():
            c = c.strip().lstrip("@").lower()
            if re.fullmatch(r"[a-z0-9._]{1,30}", c) and c not in vistas:
                vistas.add(c)
                out.append((grupo.strip(), c))
    return out


def main() -> int:
    if not diag.TOKEN or not diag.USUARIO:
        print("✗ faltan IG_USER_ID / IG_ACCESS_TOKEN", file=sys.stderr)
        return 1
    lista = pedidas()
    cuentas, errores, sin_tipo, esperado = [], {}, False, [0]
    _, uso = pedir(f"/{diag.USUARIO}", fields="id")
    if not esperar(uso, esperado):
        print("✗ el límite de pedidos de la app no bajó a tiempo: no leí ninguna cuenta", file=sys.stderr)
        return 1
    for i, (grupo, cuenta) in enumerate(lista):
        bd, uso = leer_con_paciencia(cuenta, esperado)
        err = bd.get("_error")
        if err:
            errores[cuenta] = (err.get("mensaje") or "sin mensaje")[:160]
            if err.get("codigo") in LIMITE:
                errores["(el resto)"] = (f"Instagram siguió frenando por límite de pedidos después de esperar "
                                         f"{esperado[0] // 60} minutos: no se leyeron")
                break
            continue
        posts = (bd.get("media") or {}).get("data") or []
        if posts and not any("media_product_type" in p for p in posts):
            sin_tipo = True
        cuentas.append(analizar(grupo, cuenta, bd))
        if i < len(lista) - 1 and not esperar(uso, esperado):
            errores["(el resto)"] = "el límite de pedidos de la app no bajó a tiempo: no se leyeron"
            break
    if esperado[0]:
        print(f"Esperé {esperado[0] // 60} minutos a que se liberara el límite de pedidos.")
    print(f"Leídas {len(cuentas)} de {len(lista)} cuentas.")
    if errores:
        print("No se pudieron leer: " + ", ".join(errores))
    if not cuentas:
        return 1
    texto = informe(cuentas, errores, len(lista), sin_tipo)
    if not diag.mandar(f"Instagram: benchmark de {len(cuentas)} cuentas", texto):
        # Sin mail, al menos los números (sin los textos de los posteos).
        print("\n".join(l for l in texto.splitlines() if not l.startswith("    ") and "instagram.com" not in l))
    return 0


if __name__ == "__main__":
    sys.exit(main())
