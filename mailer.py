"""
mailer.py — NextTech
Envía el borrador de NextTech via Microsoft Graph API (M365/Outlook).
El correo va SOLO al revisor para su aprobación antes del envío final.
Usa email_template.html — layout de tabla, estilos inline, sin JS ni animaciones.
"""

import html as html_lib
import os
import re
import requests
from datetime import datetime

from pubdate import publication_date, mes_label


# ─── CONFIGURACIÓN (via GitHub Secrets) ────────────────────────────────────────
# .strip(): un salto de línea o espacio pegado en el secret rompe la URL del
# token y Microsoft responde con una página HTML en vez de JSON.
TENANT_ID      = os.environ["MS_TENANT_ID"].strip()
CLIENT_ID      = os.environ["MS_CLIENT_ID"].strip()
CLIENT_SECRET  = os.environ["MS_CLIENT_SECRET"].strip()
SENDER_EMAIL   = os.environ["MS_SENDER_EMAIL"].strip()     # sistemas@lognext.com
REVIEWER_EMAIL = os.environ.get("REVIEWER_EMAIL", "")  # solo necesario en send_draft()
EDITION_NUMBER = os.environ.get("EDITION_NUMBER", "01")

WEB_URL = f"https://nexttech.lognext.com/{EDITION_NUMBER}/"

# Segundos de espera (conexión, respuesta) en las llamadas a Microsoft. Sin
# límite, una llamada que no responde dejaba el proceso colgado.
GRAPH_TIMEOUT = (10, 30)


def post_microsoft(que: str, url: str, **kwargs):
    """requests.post con límite de tiempo. Si Microsoft no responde, lo dice en el log y aborta."""
    try:
        return requests.post(url, timeout=GRAPH_TIMEOUT, **kwargs)
    except requests.Timeout:
        print(f"::error::{que}: Microsoft no respondió en {GRAPH_TIMEOUT[1]} s (límite de tiempo superado)")
        raise SystemExit(1)
    except requests.RequestException as e:
        print(f"::error::{que}: no se pudo conectar con Microsoft ({type(e).__name__})")
        raise SystemExit(1)

_RADAR_DOT_COLORS = ["#FA3C0F", "#FFFA96", "#3CE6E6", "#C896FF"]
_DIAS_ES          = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_TIPO_LABELS      = {"guia": "GUÍA", "articulo": "ARTÍCULO", "video": "VÍDEO", "quiz": "QUIZ"}
_TIPO_COLORS      = {"guia": "#C896FF", "articulo": "#FA3C0F", "video": "#3CE6E6", "quiz": "#FFFA96"}


def respuesta_ok(response, que: str, esperado: int, json_esperado: bool = False) -> bool:
    """
    True si la respuesta trae el código esperado (y JSON, si se pide).
    Si no, imprime SOLO el código HTTP, el content-type y los 200 primeros
    caracteres de la respuesta. Nunca la petición: ni secretos ni el token.
    """
    ctype = response.headers.get("Content-Type", "")
    if response.status_code == esperado and (not json_esperado or "json" in ctype.lower()):
        return True
    print(f"::error::{que}: HTTP {response.status_code} (esperado {esperado}) · content-type: {ctype or '(vacío)'}")
    print(f"  Respuesta (200 primeros caracteres): {response.text[:200]!r}")
    return False


def get_access_token() -> str:
    url = f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/token"
    data = {
        "grant_type":    "client_credentials",
        "client_id":     CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "scope":         "https://graph.microsoft.com/.default",
    }
    response = post_microsoft("Token de Entra ID", url, data=data)
    if not respuesta_ok(response, "Token de Entra ID", 200, json_esperado=True):
        raise SystemExit(1)
    token = response.json()["access_token"]
    print("  Token obtenido.")
    return token


_RE_ETIQUETA_OK = re.compile(r"&lt;(/?)(p|ul|ol|li|strong|em|b|br)\b(?:(?!&gt;).)*?(/?)&gt;", re.I | re.S)


def _texto_seguro(valor) -> str:
    """Texto escrito por el modelo (o leído de una edición) listo para el correo:
    se escapa todo y solo se devuelven las etiquetas de formato básicas, con los
    atributos quitados. Así un texto no puede meter enlaces, imágenes ni estilos."""
    plano = html_lib.escape(html_lib.unescape(str(valor or "")), quote=True)
    return _RE_ETIQUETA_OK.sub(lambda m: f"<{m.group(1)}{m.group(2).lower()}{m.group(3)}>", plano)


def _url_segura(valor) -> str:
    """Solo http(s), y escapada para ir dentro de un atributo href."""
    url = str(valor or "").strip()
    return html_lib.escape(url, quote=True) if re.match(r"https?://[^\s\"'<>`\\]+$", url, re.I) else "#"


def _items_seguros(items: list) -> list:
    return [{k: (_url_segura(v) if k == "url" else v if k == "tipo" else _texto_seguro(v)) for k, v in it.items()}
            for it in (items or []) if isinstance(it, dict)]


def _build_radar_html(radar_items: list) -> str:
    radar_items = _items_seguros(radar_items)
    rows = ""
    for i, item in enumerate(radar_items):
        dot_color = _RADAR_DOT_COLORS[i % len(_RADAR_DOT_COLORS)]
        titulo    = item.get("titulo", "")
        org       = item.get("org", "")
        url       = item.get("url", "#")
        fecha     = item.get("fecha", "")
        border    = "" if i == len(radar_items) - 1 else "border-bottom:1px solid rgba(255,255,255,0.06);"
        rows += f"""
    <tr>
      <td style="{border}padding:12px 0;">
        <table cellpadding="0" cellspacing="0" border="0" width="100%"><tr>
          <td style="vertical-align:top;padding-right:10px;width:14px;">
            <div style="width:6px;height:6px;border-radius:50%;background-color:{dot_color};margin-top:5px;"></div>
          </td>
          <td style="vertical-align:top;">
            <p style="margin:0 0 3px 0;font-size:9px;font-weight:700;letter-spacing:2px;text-transform:uppercase;color:#E1E1E8;font-family:'Courier New',Courier,monospace;opacity:0.55;">{org}</p>
            <a href="{url}" target="_blank" style="display:block;font-size:13px;font-weight:600;color:#ffffff;text-decoration:none;line-height:1.4;font-family:Arial,sans-serif;">{titulo}</a>
            <p style="margin:4px 0 0 0;font-size:10px;color:#E1E1E8;font-family:'Courier New',Courier,monospace;opacity:0.35;">{fecha}</p>
          </td>
        </tr></table>
      </td>
    </tr>"""
    return f'<table width="100%" cellpadding="0" cellspacing="0" border="0">{rows}\n</table>'


def _build_enlaces_html(enlaces_items: list) -> str:
    enlaces_items = _items_seguros(enlaces_items)
    blocks = ""
    for i, e in enumerate(enlaces_items):
        tipo    = e.get("tipo", "articulo")
        label   = _TIPO_LABELS.get(tipo, "ENLACE")
        color   = _TIPO_COLORS.get(tipo, "#FA3C0F")
        titulo  = e.get("titulo", "")
        desc    = e.get("descripcion", "")
        url     = e.get("url", "#")
        fuente  = e.get("fuente", "")
        margin  = "" if i == len(enlaces_items) - 1 else "margin-bottom:12px;"
        blocks += f"""
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="{margin}border-left:3px solid {color};background-color:#080820;">
<tr><td style="padding:16px 20px;">
  <p style="margin:0 0 6px 0;font-size:9px;font-weight:700;letter-spacing:2px;text-transform:uppercase;color:{color};font-family:'Courier New',Courier,monospace;">{label}</p>
  <a href="{url}" target="_blank" style="display:block;font-size:14px;font-weight:600;color:#ffffff;text-decoration:none;line-height:1.4;margin-bottom:6px;font-family:Arial,sans-serif;">{titulo}</a>
  <p style="margin:0 0 8px 0;font-size:12px;color:#E1E1E8;line-height:1.6;font-family:Arial,sans-serif;opacity:0.7;">{desc}</p>
  <p style="margin:0;font-size:10px;color:#E1E1E8;font-family:'Courier New',Courier,monospace;opacity:0.4;">{fuente}</p>
</td></tr>
</table>"""
    return blocks


def _build_avisos_html(avisos: list) -> str:
    """Avisos de generator.review_warnings (enlaces rotos, «vosotros», «este mes», NextStep)."""
    if not avisos:
        return ""
    items = "".join(f"<li style=\"margin:0 0 4px 0;\">{html_lib.escape(a)}</li>" for a in avisos)
    return (
        '<p style="margin:12px 0 4px 0;color:#FFFA96;font-weight:700;font-size:11px;'
        'font-family:Arial,sans-serif;">AVISOS PARA LA REVISIÓN (no bloquean)</p>'
        '<ul style="margin:0;padding-left:18px;color:#E1E1E8;font-size:11px;line-height:1.6;'
        f'font-family:Arial,sans-serif;">{items}</ul>'
    )


def _caso_texto(caso: dict) -> str:
    """Texto de la alerta con el cierre propio de IT, si lo hay, en párrafo aparte."""
    texto, cierre = _texto_seguro(caso.get("texto", "")), (caso.get("cierre_it") or "").strip()
    return f"{texto}<br><br><strong>{_texto_seguro(cierre)}</strong>" if cierre else texto


def build_email_html(content: dict, edition: str, web_url: str, timestamp: str) -> str:
    """Carga email_template.html y sustituye todos los [[PLACEHOLDERS]]."""
    template_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "email_template.html")
    with open(template_path, "r", encoding="utf-8") as f:
        html = f.read()

    # Mes/año de PUBLICACIÓN (la edición se genera 14 días antes, en el mes anterior)
    pub       = publication_date()
    mes       = mes_label(pub)
    mes_upper = mes.upper()

    replacements = {
        "[[EDITION]]":        edition,
        "[[MES]]":            mes,
        "[[MES_UPPER]]":      mes_upper,
        "[[YEAR]]":           str(pub.year),
        "[[TIMESTAMP]]":      timestamp,
        "[[PUBLICACION]]":    f"{_DIAS_ES[pub.weekday()]} {pub.day} de {mes.split()[0].lower()} de {pub.year}",
        "[[WEB_URL]]":        web_url,
        "[[PREHEADER]]":      "IA, ciberseguridad y el reto del mes — todo lo que necesitas saber",
        "[[INTRO]]":          content.get("intro", ""),
        "[[IA_TITULO]]":      content.get("ia_dia",    {}).get("titulo", ""),
        "[[IA_TEXTO]]":       content.get("ia_dia",    {}).get("texto",  ""),
        "[[IA_URL]]":         content.get("ia_dia",    {}).get("url",    "#"),
        "[[ESTO_TITULO]]":    content.get("esto_paso", {}).get("titulo", ""),
        "[[ESTO_TEXTO]]":     content.get("esto_paso", {}).get("texto",  ""),
        "[[ESTO_URL]]":       content.get("esto_paso", {}).get("url",    "#"),
        "[[CASO_TITULO]]":    content.get("caso_real", {}).get("titulo", ""),
        "[[CASO_TEXTO]]":     _caso_texto(content.get("caso_real", {})),
        "[[CASO_URL]]":       content.get("caso_real", {}).get("url",    "#"),
        "[[CONSEJO_TITULO]]": content.get("consejo",   {}).get("titulo", ""),
        "[[CONSEJO_TEXTO]]":  content.get("consejo",   {}).get("texto",  ""),
        "[[RETO_TITULO]]":    content.get("reto",      {}).get("titulo", ""),
        "[[RETO_TEXTO]]":     content.get("reto",      {}).get("texto",  ""),
        "[[RADAR_ITEMS]]":    _build_radar_html(content.get("radar", [])),
        "[[ENLACES_ITEMS]]":  _build_enlaces_html(content.get("enlaces", [])),
        "[[AVISOS]]":         _build_avisos_html(content.get("avisos_revision", [])),
    }

    # Lo que escribe el modelo se limpia antes de entrar en el correo; lo que
    # construye este módulo (radar, recursos, avisos, alerta) ya viene limpio.
    for clave in list(replacements):
        if clave == "[[INTRO]]" or (clave.endswith(("_TITULO]]", "_TEXTO]]")) and clave != "[[CASO_TEXTO]]"):
            replacements[clave] = _texto_seguro(replacements[clave])
        elif clave.endswith("_URL]]") and clave != "[[WEB_URL]]":
            replacements[clave] = _url_segura(replacements[clave])

    for placeholder, value in replacements.items():
        html = html.replace(placeholder, str(value))

    return html


def send_draft(content: dict) -> bool:
    """
    Construye el email con email_template.html y lo envía a los revisores.
    REVIEWER_EMAIL puede contener múltiples direcciones separadas por comas.
    Workflow: revisores aprueban → envío manual a los Nexters el día de publicación.
    """
    token = get_access_token()
    ts    = datetime.now().strftime("%d/%m/%Y a las %H:%M")

    email_html = build_email_html(content, EDITION_NUMBER, WEB_URL, ts)
    subject    = f"[REVISIÓN · NextTech #{EDITION_NUMBER}] Borrador generado — revisar antes de publicar"

    # Soporte para múltiples destinatarios de revisión separados por coma
    reviewer_list = [addr.strip() for addr in REVIEWER_EMAIL.split(",") if addr.strip()]
    to_recipients = [{"emailAddress": {"address": addr}} for addr in reviewer_list]

    payload = {
        "message": {
            "subject": subject,
            "body": {
                "contentType": "HTML",
                "content": email_html,
            },
            "toRecipients": to_recipients,
            "importance": "high",
        },
        "saveToSentItems": "false",
    }

    url = f"https://graph.microsoft.com/v1.0/users/{SENDER_EMAIL}/sendMail"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type":  "application/json",
    }

    response = post_microsoft("Graph sendMail (borrador)", url, headers=headers, json=payload)

    if respuesta_ok(response, "Graph sendMail (borrador)", 202):
        print(f"  ✅ Borrador enviado a: {', '.join(reviewer_list)}")
        print(f"  🌐 Versión web: {WEB_URL}")
        print("  📅 El envío final a la organización es MANUAL")
        return True
    else:
        return False


if __name__ == "__main__":
    test_content = {
        "intro": "Test del sistema de envío. Todo funciona correctamente.",
        "ia_dia":    {"titulo": "Test IA al día",       "texto": "Texto de prueba para IA.",    "url": "https://example.com"},
        "esto_paso": {"titulo": "Test Esto pasó",       "texto": "Texto de prueba. 42% afectados.", "url": "https://example.com"},
        "caso_real": {"titulo": "Test Amenaza del mes", "texto": "Texto de prueba para caso.", "url": "https://example.com"},
        "consejo":   {"titulo": "Test Consejo",         "texto": "Texto de prueba para consejo."},
        "reto":      {"titulo": "Test Reto activo",     "texto": "Texto de prueba para reto."},
        "radar": [
            {"titulo": "Titular 1 de prueba", "org": "INCIBE",   "url": "https://incibe.es",   "fecha": "01/05/2026"},
            {"titulo": "Titular 2 de prueba", "org": "CCN-CERT", "url": "https://ccn-cert.cni.es", "fecha": "02/05/2026"},
            {"titulo": "Titular 3 de prueba", "org": "Xataka",   "url": "https://xataka.com",  "fecha": "03/05/2026"},
            {"titulo": "Titular 4 de prueba", "org": "El País",  "url": "https://elpais.com",  "fecha": "04/05/2026"},
        ],
        "enlaces": [
            {"tipo": "articulo", "titulo": "Test Artículo",  "descripcion": "Descripción del artículo.", "url": "https://example.com", "fuente": "Fuente A"},
            {"tipo": "video",    "titulo": "Test Vídeo",     "descripcion": "Descripción del vídeo.",    "url": "https://example.com", "fuente": "YouTube"},
            {"tipo": "quiz",     "titulo": "Test Quiz",      "descripcion": "Descripción del quiz.",     "url": "https://example.com", "fuente": "Fuente B"},
        ],
    }
    send_draft(test_content)
