#!/usr/bin/env python3
"""El diagnóstico de Instagram (scripts/ig_diagnostico.py), con la Graph API y
el correo simulados: no sale a internet ni necesita el token.

Lo que importa probar: que al repositorio y al log (públicos) no lleguen ni el
token ni las estadísticas, que éstas vayan sólo por mail, que cuente bien qué
se puede promocionar y qué no, que avise cuando al acceso a datos le quedan
pocos días y que el historial sume un renglón por día sin repetir.

    python3 test_ig_diagnostico.py
"""
import io
import json
import os
import smtplib
import sys
import tempfile
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

TOKEN = "EAAB-token-de-mentira-1234567890"
CASILLA = "alguien@example.com"
os.environ.update({"IG_ACCESS_TOKEN": TOKEN, "IG_USER_ID": "17840000000000001",
                   "IG_APP_ID": "111", "IG_APP_SECRET": "secreto-de-mentira",
                   "GMAIL_USER": CASILLA, "GMAIL_APP_PASSWORD": "abcd efgh ijkl mnop"})
os.environ.pop("AUDIT_MAIL_TO", None)
sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
import ig_diagnostico as diag  # noqa: E402

fallas = []
mails = []


def ver(ok: bool, que: str) -> None:
    if not ok:
        fallas.append(que)
        print(f"  ✗ {que}")


class Respuesta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class CorreoFalso:
    """En lugar de smtplib.SMTP_SSL: guarda lo que se iba a mandar."""
    def __init__(self, host, port, timeout=None):
        self.host = host

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, user, pwd):
        assert user == CASILLA and pwd == "abcdefghijklmnop", "la contraseña va sin espacios"

    def send_message(self, msg):
        mails.append(msg)


smtplib.SMTP_SSL = CorreoFalso


def api_falsa(dias_de_acceso: float, token_de_pagina_sirve: bool = True):
    """Una Graph API de mentira. Las stories (por API) se pueden promocionar;
    del feed, una sí, una no (con su motivo) y una contesta con otros nombres."""
    ahora = datetime.now(timezone.utc).timestamp()

    def urlopen(req, timeout=30):
        url = req.full_url
        camino = urllib.parse.urlsplit(url).path.split("/v21.0", 1)[1]
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))

        def error(codigo, mensaje):
            cuerpo = json.dumps({"error": {"message": mensaje, "type": "OAuthException", "code": codigo}}).encode()
            raise urllib.error.HTTPError(url, 400, "Bad Request", {}, io.BytesIO(cuerpo))

        if camino == "/debug_token":
            if q["access_token"] == TOKEN and not token_de_pagina_sirve:
                error(100, f"You must provide an app access token (got access_token={TOKEN})")
            datos = {"data": {"type": "PAGE", "is_valid": True, "expires_at": 0, "app_id": "111",
                              "scopes": ["instagram_basic", "instagram_content_publish"],
                              "data_access_expires_at": int(ahora + dias_de_acceso * 86400)}}
        elif camino == "/17840000000000001":
            datos = {"username": "sitedigocine", "followers_count": 1234, "follows_count": 50, "media_count": 80,
                     "website": "https://sitedigo.com/"}
        elif camino == "/me":
            if q["fields"] == "is_published":
                datos = {"name": "Una página", "is_published": True, "id": "999"}
            elif q["fields"] == "business":
                datos = {"business": {"id": "424242", "name": "Negocio de mentira"}, "id": "999"}
            elif q["fields"].startswith("promotion_eligible"):
                datos = {"promotion_eligible": False, "promotion_ineligible_reason": "NO_PAYMENT_METHOD", "id": "999"}
            else:
                datos = {"instagram_business_account": {"id": "17840000000000001"}, "id": "999"}
        elif camino == "/17840000000000001/media":
            datos = {"data": [{"id": f"m{i}", "permalink": f"https://www.instagram.com/p/x{i}/", "media_type": "IMAGE",
                               "media_product_type": "FEED", "timestamp": "2026-12-01T12:00:00+0000",
                               "like_count": i, "comments_count": 0} for i in range(3)]}
        elif camino == "/17840000000000001/stories":
            datos = {"data": [{"id": f"s{i}", "media_type": "IMAGE", "media_product_type": "STORY",
                               "timestamp": "2026-12-09T11:00:00+0000"} for i in range(2)]}
        elif camino in ("/m0", "/s0", "/s1"):
            datos = {"id": camino[1:], "boost_eligibility_info": {"eligible_to_boost": True}}
        elif camino == "/m1":
            datos = {"id": "m1", "boost_eligibility_info": {"elegible": True}}
        elif camino == "/m2":
            datos = {"id": "m2", "boost_eligibility_info": {"eligible_to_boost": False,
                                                           "boost_ineligible_reason": "COPYRIGHTED_MUSIC"}}
        elif camino in ("/s0/insights", "/s1/insights"):
            datos = {"data": [{"name": "reach", "values": [{"value": 311 if camino == "/s0/insights" else 290}]}]}
        elif camino == "/424242/owned_ad_accounts":
            datos = {"data": [{"account_status": 2, "disable_reason": 3, "id": "act_777"}]}
        elif camino == "/424242/client_ad_accounts":
            error(200, "Requires business_management permission for business 424242")
        elif camino == "/17840000000000001/insights":
            if q["metric"] == "follower_demographics":
                if "timeframe" not in q:
                    error(100, "timeframe is required")          # cae al segundo intento
                lugares = ([("Buenos Aires, Ciudad Autónoma de Buenos Aires", 401), ("Madrid, Comunidad de Madrid", 77)]
                           if q["breakdown"] == "city" else [("ES", 80), ("AR", 600)])
                datos = {"data": [{"total_value": {"breakdowns": [{"dimension_keys": [q["breakdown"]], "results": [
                    {"dimension_values": [l], "value": v} for l, v in lugares]}]}}]}
            elif q["metric"] == "follower_count":
                ver("since" in q and "until" in q, "los seguidores nuevos se piden sin fechas")
                datos = {"data": [{"values": [{"value": 3}, {"value": 4}]}]}
            elif q["metric"] == "profile_links_taps":
                error(100, "metric[0] must be one of the following values: reach")
            else:
                datos = {"data": [{"total_value": {"value": 5678}}]}
        else:
            error(803, f"no existe {camino}")
        return Respuesta(json.dumps(datos).encode())

    return urlopen


def correr(dias: float, pedir_mail: bool = False, **kw) -> tuple:
    mails.clear()
    os.environ["IG_DIAG_MAIL"] = "1" if pedir_mail else ""
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "data").mkdir()
        diag.RAIZ = Path(tmp)
        diag.urllib.request.urlopen = api_falsa(dias, **kw)
        salida, sys.stdout = sys.stdout, io.StringIO()
        try:
            codigo = diag.main()
            codigo2 = diag.main()           # dos corridas el mismo día: un solo renglón
            impreso = sys.stdout.getvalue()
        finally:
            sys.stdout = salida
        crudo = (Path(tmp) / "data" / "ig_diagnostico.json").read_text(encoding="utf-8")
        historial = json.loads((Path(tmp) / "data" / "ig_historial.json").read_text(encoding="utf-8"))
        return codigo, codigo2, impreso, crudo, json.loads(crudo), historial


def publico(*textos) -> None:
    """Lo que queda en el repositorio y en el log no lleva nada privado."""
    for t in textos:
        ver(TOKEN not in t, "el token quedó a la vista")
        ver("secreto-de-mentira" not in t, "el secreto de la app quedó a la vista")
        ver("5678" not in t and "ultimos_28_dias" not in t, "las estadísticas quedaron a la vista")
        ver("311" not in t and "Madrid" not in t and "401" not in t, "el alcance de las stories o los lugares quedaron a la vista")
        ver("424242" not in t and "act_777" not in t and "ad_accounts" not in t and "Negocio" not in t,
            "quedó a la vista un dato del negocio o de la cuenta publicitaria")
        ver(CASILLA not in t and "+cartelera" not in t, "la casilla quedó a la vista")
        ver("Una página" not in t and "999" not in t and "app_id" not in t, "quedó un dato de la página o de la app")


# ── Token con tiempo de sobra, corrida de los lunes: sin mail ────────────────
codigo, codigo2, impreso, crudo, inf, historial = correr(60)
ver(codigo == 0 and codigo2 == 0, f"con 60 días de acceso tendría que salir con 0, salió {codigo}")
publico(impreso, crudo, json.dumps(historial))
ver(not mails, "un lunes sin novedades no se manda mail")
ver(inf["cuenta"] == {"usuario": "sitedigocine", "seguidores": 1234, "seguidos": 50, "publicaciones": 80,
                      "link_del_perfil": "https://sitedigo.com/"}, f"la cuenta: {inf['cuenta']}")
ver(inf["pagina"] == {"unida_a_esta_cuenta": True, "publicada": True,
                      "promocion": {"se_puede": False, "motivo": "NO_PAYMENT_METHOD"}}, f"la página: {inf['pagina']}")
ver(inf["token"]["tipo"] == "PAGE" and inf["token"]["vence"] == "nunca", "el token")
ver(59 < inf["token"]["dias_de_acceso_a_datos"] <= 60, "los días de acceso a datos")
p = inf["promocion"]
ver(p["feed"] == {"miradas": 3, "se_pueden": 1, "no_se_pueden": 1, "sin_dato": 1,
                  "motivos": {"COPYRIGHTED_MUSIC": 1}}, f"el resumen del feed: {p['feed']}")
ver(p["stories"] == {"miradas": 2, "se_pueden": 2, "no_se_pueden": 0, "sin_dato": 0, "motivos": {}},
    "el resumen de las stories")
ver(inf["feed"][1]["promocion"] == {"se_puede": None, "respuesta": {"elegible": True}},
    "una respuesta con otros nombres se guarda tal cual")
ver(inf["feed"][2]["promocion"] == {"se_puede": False, "motivo": "COPYRIGHTED_MUSIC"}, "el motivo")
ver(historial == [{"dia": historial[0]["dia"], "seguidores": 1234, "publicaciones": 80}],
    f"el historial tendría que tener un solo renglón, sin estadísticas: {historial}")

# ── Corrida pedida a mano: las estadísticas van por mail, y sólo por mail ────
codigo, _, impreso, crudo, inf, _ = correr(60, pedir_mail=True)
publico(impreso, crudo)
ver(codigo == 0 and len(mails) == 2, f"un mail por corrida: {len(mails)}")
if mails:
    m, cuerpo = mails[0], mails[0].get_content()
    ver(m["To"] == "alguien+cartelera@example.com", f"va a la casilla de la auditoría: {m['To']}")
    ver(m["Subject"] == "Instagram: 1234 seguidores y si se puede promocionar", f"el asunto: {m['Subject']}")
    for esperado in ("Seguidores: 1234", "Seguidores sumados en 2 días: 7", "Alcance: 5678",
                     "Toques en los botones de contacto: Instagram no lo dio",
                     "Feed: de 3, 1 se pueden promocionar, 1 no, 1 sin dato (COPYRIGHTED_MUSIC: 1)",
                     "Stories de hoy: de 2, 2 se pueden promocionar, 0 no", "Tipo PAGE, vence: nunca",
                     "La página de Facebook: no puede promocionar (NO_PAYMENT_METHOD)",
                     "Alcance de las stories que están en el aire: 311, 290",
                     "Ciudades: Buenos Aires, Ciudad Autónoma de Buenos Aires (401), Madrid, Comunidad de Madrid (77)",
                     "Países: AR (600), ES (80)", '"estado": 2', '"motivo_de_baja": 3'):
        ver(esperado in cuerpo, f"al mail le falta: {esperado}")
    ver(TOKEN not in cuerpo and "secreto-de-mentira" not in cuerpo, "el token viajó en el mail")
    ver("act_777" not in cuerpo, "el identificador de la cuenta publicitaria viajó en el mail")
    ver("PARA ATENDER" not in cuerpo, "sin problemas no hay nada para atender")
    ver(not any(c in cuerpo.split("Detalle")[0] for c in "·—–"), "el texto del mail lleva punto medio o raya")

# ── Al acceso a datos le quedan dos días: sale con 1 y avisa por mail igual ──
codigo, _, impreso, crudo, inf, _ = correr(2)
publico(impreso, crudo)
ver(codigo == 1, "con 2 días de acceso tendría que salir con 1")
ver("::error::" in impreso and "Generate Access Token" in impreso, "falta el aviso de qué hacer")
ver(len(mails) == 2 and mails[0]["Subject"] == "Instagram: el token necesita atención",
    f"el aviso por mail: {[m['Subject'] for m in mails]}")
if mails:
    ver("PARA ATENDER" in mails[0].get_content() and "Generate Access Token" in mails[0].get_content(),
        "el mail no dice qué hay que hacer")

# ── debug_token no acepta el token de página: cae al de la app, sin filtrar nada ─
codigo, _, impreso, crudo, inf, _ = correr(60, token_de_pagina_sirve=False)
publico(impreso, crudo)
ver(codigo == 0 and inf["token"]["tipo"] == "PAGE", "tendría que haber usado el token de la app")
ver(diag.limpio(f"GET https://x/?access_token={TOKEN}&a=1 falló") == "GET https://x/?access_token=***&a=1 falló",
    "limpio() no tapa el token de una dirección")

# ── Sin los secrets del correo no se cae ─────────────────────────────────────
os.environ["GMAIL_APP_PASSWORD"] = ""
codigo, _, impreso, crudo, inf, _ = correr(60, pedir_mail=True)
ver(codigo == 0 and not mails and "no se mandó" in impreso, "sin contraseña de correo tendría que seguir sin mandar")

if fallas:
    print(f"\n{len(fallas)} FALLAS")
    sys.exit(1)
print("TODO OK")
