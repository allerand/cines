#!/usr/bin/env python3
"""
Benchmark de cuentas de Instagram parecidas a @sitedigocine. Sólo lee.

Lee data/ig_benchmark.pedido (una línea por grupo: "grupo: cuenta cuenta ...")
y trae por Business Discovery, de cada cuenta pública de empresa o creador, los
seguidores y sus últimas publicaciones. Mide qué formato y qué tipo de pieza le
rinde más a cada una (los me gusta de cada posteo contra la mediana de esa
cuenta, para poder comparar una cuenta chica con una grande) y manda el informe
por mail a la casilla de la auditoría.

    IG_USER_ID=... IG_ACCESS_TOKEN=... GMAIL_USER=... GMAIL_APP_PASSWORD=... \\
        python3 scripts/ig_benchmark.py

Corre en GitHub (ig-benchmark.yml) al pushear un cambio al pedido, que es donde
está el token. Al log, que es público, van sólo los totales y las cuentas que no
se pudieron leer: los textos de los posteos van por mail.
"""
import re
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ig_diagnostico as diag  # noqa: E402  (pedir y mandar)

RAIZ = Path(__file__).resolve().parent.parent
PEDIDO = RAIZ / "data" / "ig_benchmark.pedido"
POSTEOS = 30
MINIMO = 8            # posteos con me gusta para que una cuenta entre en los totales
CAMPOS = "caption,media_type,media_product_type,timestamp,like_count,comments_count,permalink"
LIMITE = {4, 17, 32, 613}     # códigos de Meta para "demasiados pedidos"
BA = timezone(timedelta(hours=-3))
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio",
         "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

# Qué tipo de pieza es, por lo que dice el texto. Un posteo puede ser de varios.
TIPOS = {
    "lista o ranking": r"\btop ?\d|\b\d+ (?:films?|movies|pel[ií]culas|pelis|filmes|t[ií]tulos|titles)\b"
                       r"|\bmejores\b|\bbest\b|\bfavou?rite|\branking\b",
    "agenda o programación": r"\bthis week\b|\besta semana\b|\bweekend\b|\bfinde\b|\bfin de semana\b|\btonight\b"
                             r"|\besta noche\b|\bthis month\b|\beste mes\b|\bcalendar\b|\bagenda\b"
                             r"|\bprogramaci[oó]n\b|\bline-?up\b|\bschedule\b|\bcette semaine\b|\bcoming soon\b",
    "recomendación": r"\bpicks?\b|\brecommend|\brecomend|\bmust[- ]see\b|\bdon'?t miss\b|\bno te pierdas\b"
                     r"|\bimperdible\b|\bwhat to (?:see|watch)\b|\bqu[eé] ver\b",
    "estreno o entradas": r"\bnow playing\b|\bopens\b|\bopening\b|\bestren|\bin theaters\b|\ben cines?\b"
                          r"|\bpremiere\b|\bnow showing\b|\btickets?\b|\bentradas\b|\bon sale\b|\bsold out\b|\bagotad",
    "efeméride o aniversario": r"\banniversary\b|\baniversario\b|\bborn\b|\bnaci[oó]\b|\bcumple|\byears ago\b"
                               r"|\bon this day\b|\bhace \d+ a[ñn]os\b|\bbirthday\b",
    "homenaje por una muerte": r"\brip\b|\bin memoriam\b|\bmuri[oó]\b|\bfalleci|\brest in peace\b|\bpassed away\b"
                               r"|\b1[89]\d\d ?[-–] ?20\d\d\b",
    "archivo, rodaje o fílmico": r"\bbehind the scenes\b|\bbts\b|\bon set\b|\brodaje\b|\barchive\b|\barchivo\b"
                                 r"|\b(?:16|35|70) ?mm\b|\bf[ií]lmico\b|\bcelluloid\b|\bprint\b",
    "sorteo": r"\bgiveaway\b|\bsorteo\b|\bsorteamos\b|\bconcurso\b|\bgan[aá]\b|\bwin (?:a|two|tickets)\b",
    "charla o invitado": r"\bq ?& ?a\b|\bin person\b|\bcharla\b|\bintroduced by\b|\bin conversation\b"
                         r"|\bconversatorio\b|\bdebate\b|\bwith (?:the )?director\b|\bcon (?:la |el )?director",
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


def leer(cuenta: str, campos: str = CAMPOS) -> dict:
    pedido = (f"business_discovery.username({cuenta})"
              f"{{username,name,followers_count,media_count,media.limit({POSTEOS}){{{campos}}}}}")
    r = diag.pedir(f"/{diag.USUARIO}", fields=pedido)
    err = r.get("_error")
    if err and "media_product_type" in campos and "media_product_type" in str(err.get("mensaje", "")):
        return leer(cuenta, campos.replace(",media_product_type", ""))
    if err:
        return {"_error": err}
    return r.get("business_discovery") or {"_error": {"mensaje": "Instagram no devolvió nada"}}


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


def linea_posteo(f: dict, con_cuenta: bool = True) -> str:
    tipos = f" [{', '.join(f['tipos'])}]" if f["tipos"] else ""
    quien = f"@{f['cuenta']}, " if con_cuenta else ""
    return (f"{r(f['rinde'])}x {quien}{f['formato']}, {f['dia']}, {n(f['me_gusta'])} me gusta{tipos}: "
            f"{f['texto']}\n      {f['link']}")


def informe(cuentas: list, errores: dict, pedidas: int, sin_tipo_de_producto: bool) -> str:
    hoy = datetime.now(BA)
    validas = [c for c in cuentas if c["con_me_gusta"] >= MINIMO and c["me_gusta_tipico"]]
    filas = [f for c in validas for f in c["posteos"]]
    grupos = list(dict.fromkeys(c["grupo"] for c in cuentas))
    out = [f"Benchmark de Instagram, {hoy.day} de {MESES[hoy.month - 1]} de {hoy.year}", "",
           f"Cuentas leídas: {len(cuentas)} de {pedidas}. Las demás no existen con ese nombre o no son de "
           "empresa ni de creador, y Business Discovery no las deja leer.",
           f"De cada una, sus últimos {POSTEOS} posteos. \"Rinde\" es cuántas veces los me gusta típicos de la "
           "cuenta sacó ese posteo: 1,0 es lo normal de esa cuenta, 2,0 el doble.",
           f"En los totales entran las {len(validas)} cuentas con al menos {MINIMO} posteos con me gusta a la vista "
           f"({len(filas)} posteos)."]
    if sin_tipo_de_producto:
        out.append("Instagram no dio el tipo de producto: los reels cuentan como video.")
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
    out += ["", "LOS 40 POSTEOS QUE MÁS RINDIERON (de cuentas con 10 o más me gusta típicos)"]
    grandes = [f for c in validas if c["me_gusta_tipico"] >= 10 for f in c["posteos"] if f["rinde"] is not None]
    for f in sorted(grandes, key=lambda f: -f["rinde"])[:40]:
        out.append("  " + linea_posteo(f))
    out += ["", "LOS 3 MEJORES DE CADA CUENTA"]
    for c in cuentas:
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
    cuentas, errores, sin_tipo = [], {}, False
    for grupo, cuenta in lista:
        bd = leer(cuenta)
        err = bd.get("_error")
        if err:
            errores[cuenta] = (err.get("mensaje") or "sin mensaje")[:160]
            if err.get("codigo") in LIMITE:
                errores["(el resto)"] = "Instagram cortó por demasiados pedidos: no se leyeron"
                break
            continue
        posts = (bd.get("media") or {}).get("data") or []
        if posts and not any("media_product_type" in p for p in posts):
            sin_tipo = True
        cuentas.append(analizar(grupo, cuenta, bd))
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
