#!/usr/bin/env python3
"""
Diagnóstico de la cuenta de Instagram. Sólo lee: no publica ni cambia nada.

Contesta tres cosas con datos de la propia cuenta, no con suposiciones:

1. ¿Lo publicado por la API se puede promocionar? Instagram lo dice por cada
   publicación (boost_eligibility_info). Las stories de la cartelera salen por
   la API y los posteos del feed se suben a mano: se comparan unas con otros.
2. ¿Cuántos seguidores hay? Cada corrida deja un renglón en
   data/ig_historial.json: es la vara para medir si la cuenta crece.
3. ¿Cómo está el token? Si al acceso a datos le quedan pocos días, avisa antes
   de que se caigan las stories y los cines que se leen por Instagram.

    IG_USER_ID=... IG_ACCESS_TOKEN=... python3 scripts/ig_diagnostico.py

Corre en GitHub (ig-diagnostico.yml), que es donde está el token.

Qué va a cada lado, porque el repositorio y el log de Actions son públicos:
- data/ig_diagnostico.json, data/ig_historial.json y el log llevan sólo lo que
  ya se ve en el perfil (seguidores, publicaciones, links) más si cada
  publicación se puede promocionar y cuánto le queda al token.
- El alcance, las vistas, de dónde son los seguidores y el estado de las
  cuentas publicitarias no son públicos: van por mail a la casilla de la
  auditoría (la misma de mandar_auditoria.py), cuando la corrida se pide a
  mano (IG_DIAG_MAIL=1) o cuando hay un problema.
- Nunca se escribe el token, ni identificadores de la app o de la página.

Sale con 1 si el token no sirve o si al acceso a datos le quedan menos de
AVISO_DIAS días: así el workflow queda en rojo mientras hay tiempo.
"""
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
API = "https://graph.facebook.com/v21.0"
BA = timezone(timedelta(hours=-3))
AVISO_DIAS = 14
PUBLICACIONES = 15      # cuántas del feed se miran una por una
STORIES = 4
ESTADISTICAS = (("reach", "Alcance"), ("views", "Vistas"), ("profile_views", "Visitas al perfil"),
                ("accounts_engaged", "Cuentas que interactuaron"),
                ("profile_links_taps", "Toques en los botones de contacto"))
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio",
         "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

# Los runners de GitHub a veces resuelven graph.facebook.com a IPv6 sin salida.
_getaddrinfo = socket.getaddrinfo
socket.getaddrinfo = lambda host, port, family=0, type=0, proto=0, flags=0: _getaddrinfo(
    host, port, socket.AF_INET, type, proto, flags)

TOKEN = os.environ.get("IG_ACCESS_TOKEN", "")
USUARIO = os.environ.get("IG_USER_ID", "")


def limpio(texto) -> str:
    """Un mensaje de error sin el token ni el secreto de la app adentro."""
    texto = str(texto)
    for secreto in (TOKEN, os.environ.get("IG_APP_SECRET", "")):
        if secreto:
            texto = texto.replace(secreto, "***")
    return re.sub(r"(access_token|input_token|client_secret)=[^&\s\"']+", r"\1=***", texto)


def pedir(camino: str, **params) -> dict:
    """GET a la Graph API. Un error vuelve como {"_error": ...}: no corta."""
    params.setdefault("access_token", TOKEN)
    url = f"{API}{camino}?{urllib.parse.urlencode(params)}"
    ultimo = ""
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url), timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read().decode("utf-8", "replace")).get("error", {})
            except ValueError:
                err = {}
            return {"_error": {"http": e.code, "codigo": err.get("code"), "subcodigo": err.get("error_subcode"),
                               "tipo": err.get("type"), "mensaje": limpio(err.get("message", ""))}}
        except (urllib.error.URLError, OSError) as e:
            ultimo = limpio(e)
    return {"_error": {"mensaje": f"sin red: {ultimo}"}}


def fecha(ts) -> str:
    """Un timestamp de Unix como fecha y hora de Buenos Aires; 0 es 'nunca'."""
    if not ts:
        return "nunca"
    return datetime.fromtimestamp(int(ts), BA).strftime("%Y-%m-%d %H:%M")


def mirar_token() -> dict:
    datos = pedir("/debug_token", input_token=TOKEN)
    if "_error" in datos and os.environ.get("IG_APP_ID") and os.environ.get("IG_APP_SECRET"):
        datos = pedir("/debug_token", input_token=TOKEN,
                      access_token=f"{os.environ['IG_APP_ID']}|{os.environ['IG_APP_SECRET']}")
    if "_error" in datos:
        return {"error": datos["_error"]}
    d = datos.get("data", {})
    out = {"tipo": d.get("type"), "valido": d.get("is_valid"), "vence": fecha(d.get("expires_at")),
           "permisos": sorted(d.get("scopes") or [])}
    if d.get("data_access_expires_at"):
        out["acceso_a_datos_hasta"] = fecha(d["data_access_expires_at"])
        out["dias_de_acceso_a_datos"] = round(
            (int(d["data_access_expires_at"]) - datetime.now(timezone.utc).timestamp()) / 86400, 1)
    return out


def mirar_pagina() -> dict:
    """Con un token de página, /me es la página: tiene que estar unida a esta
    cuenta de Instagram y publicada (una página sin publicar no anuncia)."""
    pagina = pedir("/me", fields="instagram_business_account")
    if "_error" in pagina:
        return {"error": pagina["_error"]}
    out = {"unida_a_esta_cuenta": (pagina.get("instagram_business_account") or {}).get("id") == USUARIO}
    extra = pedir("/me", fields="is_published")
    if "is_published" in extra:
        out["publicada"] = extra["is_published"]
    # Lo que Meta dice de si la página puede usar el botón de promocionar.
    promo = pedir("/me", fields="promotion_eligible,promotion_ineligible_reason")
    if "_error" in promo:
        out["promocion"] = {"error": promo["_error"]}
    else:
        out["promocion"] = {"se_puede": promo.get("promotion_eligible")}
        if promo.get("promotion_ineligible_reason"):
            out["promocion"]["motivo"] = promo["promotion_ineligible_reason"]
    return out


def promocionable(media_id: str) -> dict:
    """Lo que Instagram dice de si esa publicación se puede promocionar. Va
    también la respuesta tal cual cuando no trae lo esperado, por si Meta le
    cambia los nombres."""
    r = pedir(f"/{media_id}", fields="boost_eligibility_info")
    if "_error" in r:
        return {"error": r["_error"]}
    info = r.get("boost_eligibility_info")
    if not isinstance(info, dict):
        return {"sin_dato": True}
    out = {"se_puede": info.get("eligible_to_boost")}
    if info.get("boost_ineligible_reason"):
        out["motivo"] = info["boost_ineligible_reason"]
    if set(info) - {"eligible_to_boost", "boost_ineligible_reason"} or out["se_puede"] is None:
        out["respuesta"] = info
    return out


def mirar_publicaciones() -> tuple:
    """El feed y las stories que están en el aire, y los id de esas stories."""
    campos = "id,permalink,media_type,media_product_type,timestamp,like_count,comments_count"
    feed = pedir(f"/{USUARIO}/media", fields=campos, limit=PUBLICACIONES)
    stories = pedir(f"/{USUARIO}/stories", fields="id,media_type,media_product_type,timestamp")
    salida = {}
    for nombre, respuesta, tope in (("feed", feed, PUBLICACIONES), ("stories", stories, STORIES)):
        if "_error" in respuesta:
            salida[nombre] = {"error": respuesta["_error"]}
            continue
        filas = []
        for m in (respuesta.get("data") or [])[:tope]:
            fila = {"cuando": (m.get("timestamp") or "")[:16], "tipo": m.get("media_product_type") or m.get("media_type"),
                    "promocion": promocionable(m["id"])}
            if m.get("permalink"):
                fila["link"] = m["permalink"]
            for k in ("like_count", "comments_count"):
                if m.get(k) is not None:
                    fila[k] = m[k]
            filas.append(fila)
        salida[nombre] = filas
    ids = [m["id"] for m in (stories.get("data") or [])[:STORIES]] if "_error" not in stories else []
    return salida.get("feed"), salida.get("stories"), ids


def alcance_de_stories(ids: list) -> list:
    """A cuántas cuentas llegó cada story que está en el aire."""
    out = []
    for i in ids:
        r = pedir(f"/{i}/insights", metric="reach")
        try:
            out.append(r["data"][0]["values"][0]["value"])
        except (KeyError, IndexError, TypeError):
            out.append({"error": r.get("_error") or "sin dato"})
    return out


def donde_estan(desglose: str, tope: int = 6) -> object:
    """De dónde son los seguidores: las primeras ciudades o países."""
    base = dict(metric="follower_demographics", period="lifetime", metric_type="total_value", breakdown=desglose)
    r = pedir(f"/{USUARIO}/insights", **base)
    if "_error" in r:
        r = pedir(f"/{USUARIO}/insights", timeframe="last_90_days", **base)
    if "_error" in r:
        return {"error": r["_error"]}
    try:
        filas = r["data"][0]["total_value"]["breakdowns"][0]["results"]
    except (KeyError, IndexError, TypeError):
        return {"sin_dato": True}
    filas = sorted(filas, key=lambda f: -(f.get("value") or 0))[:tope]
    return [{"lugar": ", ".join(f.get("dimension_values") or []), "seguidores": f.get("value")} for f in filas]


def cuentas_publicitarias() -> object:
    """El estado de las cuentas publicitarias del negocio dueño de la página
    (1 es activa). Con un token de página Meta puede no dejar leerlo: en ese
    caso queda el error, que también es un dato."""
    negocio = pedir("/me", fields="business")
    if "_error" in negocio:
        return {"error": negocio["_error"]}
    negocio = (negocio.get("business") or {}).get("id")
    if not negocio:
        return {"sin_negocio": True}
    out = {}
    for borde in ("owned_ad_accounts", "client_ad_accounts"):
        r = pedir(f"/{negocio}/{borde}", fields="account_status,disable_reason", limit=10)
        out[borde] = {"error": r["_error"]} if "_error" in r else [
            {"estado": a.get("account_status"), "motivo_de_baja": a.get("disable_reason")} for a in r.get("data") or []]
    return out


def total(metric: str, dias: int = 28) -> object:
    """El total de una estadística de la cuenta en los últimos días, o el error."""
    hasta = datetime.now(timezone.utc)
    desde = hasta - timedelta(days=dias)
    r = pedir(f"/{USUARIO}/insights", metric=metric, period="day", metric_type="total_value",
              since=int(desde.timestamp()), until=int(hasta.timestamp()))
    if "_error" in r:
        return {"error": r["_error"]}
    try:
        return r["data"][0]["total_value"]["value"]
    except (KeyError, IndexError, TypeError):
        return {"sin_dato": True}


def seguidores_nuevos(dias: int = 28) -> object:
    """Los seguidores sumados por día (Instagram guarda los últimos 30)."""
    hasta = datetime.now(timezone.utc)
    desde = hasta - timedelta(days=dias)
    r = pedir(f"/{USUARIO}/insights", metric="follower_count", period="day",
              since=int(desde.timestamp()), until=int(hasta.timestamp()))
    if "_error" in r:
        return {"error": r["_error"]}
    try:
        valores = r["data"][0]["values"]
    except (KeyError, IndexError, TypeError):
        return {"sin_dato": True}
    return {"total": sum(v.get("value") or 0 for v in valores), "dias": len(valores)}


def resumen(filas) -> dict:
    """Cuántas se pueden promocionar, cuántas no y por qué."""
    if not isinstance(filas, list):
        return {}
    out = {"miradas": len(filas), "se_pueden": 0, "no_se_pueden": 0, "sin_dato": 0, "motivos": {}}
    for f in filas:
        p = f["promocion"]
        if p.get("se_puede") is True:
            out["se_pueden"] += 1
        elif p.get("se_puede") is False:
            out["no_se_pueden"] += 1
            motivo = p.get("motivo") or "sin motivo"
            out["motivos"][motivo] = out["motivos"].get(motivo, 0) + 1
        else:
            out["sin_dato"] += 1
    return out


def problemas_de(informe: dict) -> list:
    """Lo que hay que atender ya. Con algo acá el script sale con 1."""
    t, out = informe["token"], []
    if t.get("error") or t.get("valido") is False:
        out.append("El token de Instagram no se pudo comprobar o ya no es válido.")
    dias = t.get("dias_de_acceso_a_datos")
    if dias is not None and dias < AVISO_DIAS:
        out.append(f"Al acceso a datos del token de Instagram le quedan {dias} días (hasta el "
                   f"{t.get('acceso_a_datos_hasta')}, hora de Buenos Aires). Para correr el reloj otros 90 días hay "
                   "que entrar al Graph API Explorer con la app de la cartelera y tocar Generate Access Token: "
                   "el token guardado es el mismo, no hay que cambiarlo.")
    if "error" in informe["cuenta"]:
        out.append("No se pudo leer la cuenta de Instagram con el token guardado.")
    return out


def _linea_promocion(nombre: str, r: dict) -> str:
    if not r:
        return f"  {nombre}: no se pudo leer"
    partes = [f"{r['se_pueden']} se pueden promocionar", f"{r['no_se_pueden']} no"]
    if r["sin_dato"]:
        partes.append(f"{r['sin_dato']} sin dato")
    motivos = ", ".join(f"{m}: {n}" for m, n in sorted(r["motivos"].items()))
    return f"  {nombre}: de {r['miradas']}, " + ", ".join(partes) + (f" ({motivos})" if motivos else "")


def texto_mail(informe: dict, privado: dict, problemas: list) -> str:
    """El informe para leer de corrido, con el detalle abajo."""
    c, t, p = informe["cuenta"], informe["token"], informe["promocion"]
    hoy = datetime.now(BA)
    out = [f"Instagram de Si te digo, {hoy.day} de {MESES[hoy.month - 1]} de {hoy.year}", ""]
    if problemas:
        out += ["PARA ATENDER"] + [f"  {x}" for x in problemas] + [""]
    if c.get("seguidores") is not None:
        out.append(f"Seguidores: {c['seguidores']} (sigue a {c.get('seguidos')}, {c.get('publicaciones')} publicaciones)")
    nuevos = privado.get("seguidores_nuevos")
    if isinstance(nuevos, dict) and "total" in nuevos:
        out.append(f"Seguidores sumados en {nuevos['dias']} días: {nuevos['total']}")
    out += ["", "Promoción (lo que dice Instagram de cada publicación)",
            _linea_promocion("Feed", p["feed"]), _linea_promocion("Stories de hoy", p["stories"])]
    pag = informe["pagina"].get("promocion") or {}
    if pag.get("se_puede") is not None:
        out.append(f"  La página de Facebook: {'puede promocionar' if pag['se_puede'] else 'no puede promocionar'}"
                   + (f" ({pag['motivo']})" if pag.get("motivo") else ""))
    out += ["", "Últimos 28 días"]
    for clave, nombre in ESTADISTICAS:
        v = privado["ultimos_28_dias"].get(clave)
        out.append(f"  {nombre}: {v if isinstance(v, int) else 'Instagram no lo dio'}")
    alcances = [a for a in privado.get("alcance_de_las_stories_de_hoy") or [] if isinstance(a, int)]
    if alcances:
        out.append("  Alcance de las stories que están en el aire: " + ", ".join(str(a) for a in alcances))
    lugares = []
    for clave, nombre in (("ciudades", "Ciudades"), ("paises", "Países")):
        filas = privado.get("seguidores_por_lugar", {}).get(clave)
        if isinstance(filas, list) and filas:
            lugares.append(f"  {nombre}: " + ", ".join(f"{f['lugar']} ({f['seguidores']})" for f in filas))
    if lugares:
        out += ["", "De dónde son los seguidores"] + lugares
    out += ["", "Token", f"  Tipo {t.get('tipo')}, vence: {t.get('vence')}"]
    if t.get("acceso_a_datos_hasta"):
        out.append(f"  Acceso a datos hasta el {t['acceso_a_datos_hasta']} (quedan {t['dias_de_acceso_a_datos']} días)")
    out += ["", "Detalle", json.dumps({**informe, "estadisticas": privado}, ensure_ascii=False, indent=2)]
    return limpio("\n".join(out)) + "\n"


def mandar(asunto: str, cuerpo: str) -> bool:
    """El informe completo, de la casilla de GMAIL_USER a esa misma casilla."""
    user = os.environ.get("GMAIL_USER", "").strip()
    pwd = re.sub(r"\s+", "", os.environ.get("GMAIL_APP_PASSWORD", ""))
    if not (user and pwd):
        print("Sin GMAIL_USER / GMAIL_APP_PASSWORD: el informe completo no se mandó.")
        return False
    import smtplib
    from email.message import EmailMessage
    from email.utils import formataddr
    from mandar_auditoria import SMTP_HOST, destinatario
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = formataddr(("Instagram cartelera", user))
    msg["To"] = destinatario(user)
    msg.set_content(cuerpo)
    try:
        with smtplib.SMTP_SSL(SMTP_HOST, 465, timeout=60) as smtp:
            smtp.login(user, pwd)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        # Sin la dirección ni la contraseña: el log de Actions es público.
        print(f"No se pudo mandar el informe por mail: {type(e).__name__}")
        return False
    print(f"Informe completo mandado por mail: {asunto}")
    return True


def main() -> int:
    if not TOKEN or not USUARIO:
        print("✗ faltan IG_USER_ID / IG_ACCESS_TOKEN", file=sys.stderr)
        return 1
    ahora = datetime.now(BA)
    informe = {"corrida": ahora.strftime("%Y-%m-%d %H:%M"), "token": mirar_token()}

    cuenta = pedir(f"/{USUARIO}", fields="username,followers_count,follows_count,media_count,website")
    informe["cuenta"] = {"error": cuenta["_error"]} if "_error" in cuenta else {
        "usuario": cuenta.get("username"), "seguidores": cuenta.get("followers_count"),
        "seguidos": cuenta.get("follows_count"), "publicaciones": cuenta.get("media_count"),
        "link_del_perfil": cuenta.get("website") or ""}
    informe["pagina"] = mirar_pagina()

    feed, stories, ids_de_stories = mirar_publicaciones()
    informe["promocion"] = {"feed": resumen(feed), "stories": resumen(stories)}
    informe["feed"], informe["stories"] = feed, stories

    # Lo que no es público: no va al repositorio ni al log.
    privado = {"ultimos_28_dias": {clave: total(clave) for clave, _ in ESTADISTICAS},
               "seguidores_nuevos": seguidores_nuevos(),
               "alcance_de_las_stories_de_hoy": alcance_de_stories(ids_de_stories),
               "seguidores_por_lugar": {"ciudades": donde_estan("city"), "paises": donde_estan("country")},
               "cuentas_publicitarias": cuentas_publicitarias()}
    problemas = problemas_de(informe)

    texto = limpio(json.dumps(informe, ensure_ascii=False, indent=2)) + "\n"
    (RAIZ / "data" / "ig_diagnostico.json").write_text(texto, encoding="utf-8")

    # El historial: un renglón por día, para ver si la cuenta crece.
    hist_path = RAIZ / "data" / "ig_historial.json"
    try:
        historial = json.loads(hist_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        historial = []
    c = informe["cuenta"]
    if c.get("seguidores") is not None:
        renglon = {"dia": ahora.strftime("%Y-%m-%d"), "seguidores": c["seguidores"],
                   "publicaciones": c.get("publicaciones")}
        historial = [h for h in historial if h.get("dia") != renglon["dia"]] + [renglon]
        hist_path.write_text(json.dumps(historial, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    print(texto)
    if os.environ.get("IG_DIAG_MAIL") == "1" or problemas:
        if problemas:
            asunto = "Instagram: " + ("el token necesita atención" if "token" in problemas[0] else "no pude leer la cuenta")
        else:
            asunto = f"Instagram: {c.get('seguidores')} seguidores y si se puede promocionar"
        mandar(asunto, texto_mail(informe, privado, problemas))
    for p in problemas:
        print(f"::error::{p}")
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
