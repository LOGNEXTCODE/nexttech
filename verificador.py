"""
verificador.py — NextTech
Comprueba cada pieza con fuente contra el ARTÍCULO COMPLETO que enlaza.

Por qué existe: el generador redacta a partir del titular y del resumen del
RSS (500 caracteres), no del artículo. En la #08, la alerta de Mistral salió
con cuatro datos que la fuente no decía (quién entró, qué tareas hacía el
asistente, de dónde venían los archivos y el día del aviso) y hubo que
corregirla a mano.

Qué hace: descarga las páginas de IA al día, Esto pasó y Amenaza del mes,
extrae su texto y pide al modelo, en UNA llamada, la lista de afirmaciones que
el artículo no respalda. El resultado son avisos para el correo de revisión:
no corrige el texto, no regenera y no bloquea la generación.

Límites, para que nadie se fíe de más:
- Si una página no se puede leer (bloquea robots, se pinta con JavaScript),
  avisa de que esa pieza queda SIN verificar.
- Los titulares del radar y los recursos no se verifican aquí.
- Un aviso es una pista para la persona que revisa, no un veredicto.
"""

import json
import os
import re
from typing import Dict, List, Optional

import anthropic
import requests

MODEL = "claude-sonnet-4-6"
SECCIONES = (("ia_dia", "IA al día"), ("esto_paso", "Esto pasó"), ("caso_real", "Amenaza del mes"))

FUENTE_TIMEOUT = (8, 15)       # segundos: conexión, espera entre datos
FUENTE_MAX_SECONDS = 25        # tope total por página
FUENTE_MAX_CARACTERES = 24000  # texto del artículo que se pasa al modelo
FUENTE_MIN_CARACTERES = 800    # por debajo, la página no trae el artículo
VERIFICACION_TIMEOUT = 150     # segundos para la llamada al modelo
_UA = {"User-Agent": "Mozilla/5.0 (compatible; NextTech/1.0; +https://nexttech.lognext.com)"}


def texto_del_articulo(url: str) -> Optional[str]:
    """Texto visible de la página, o None si no se puede leer el artículo."""
    from generator import _texto_visible
    from scraper import con_limite

    def descargar() -> str:
        r = requests.get(url, headers=_UA, timeout=FUENTE_TIMEOUT)
        r.raise_for_status()
        return r.text

    try:
        html = con_limite(FUENTE_MAX_SECONDS, descargar)
    except Exception:  # noqa: BLE001: sin artículo no hay verificación, pero no se aborta
        return None
    texto = " ".join(_texto_visible(html).split())
    return texto[:FUENTE_MAX_CARACTERES] if len(texto) >= FUENTE_MIN_CARACTERES else None


def _prompt(piezas: List[Dict]) -> str:
    bloques = "\n\n".join(
        f"=== PIEZA {p['clave']} ===\n"
        f"TITULAR PUBLICADO: {p['titulo']}\n"
        f"TEXTO PUBLICADO: {p['texto']}\n"
        f"--- ARTÍCULO FUENTE ({p['url']}) ---\n{p['articulo']}"
        for p in piezas)
    return f"""Eres el verificador de datos de NextTech, la publicación interna de LOGNEXT.

Para cada pieza, compara el TITULAR y el TEXTO publicados con el ARTÍCULO FUENTE y lista
SOLO las afirmaciones que el artículo no respalda:
- cifras, fechas, nombres, cargos o lugares que no aparecen o no coinciden;
- causas, consecuencias, duraciones o alcance que el artículo no dice;
- atribuciones cambiadas (un dato de una empresa puesto en boca de otra);
- citas presentadas como literales que son una paráfrasis.

NO son un problema: las explicaciones de siglas o términos entre paréntesis, la
simplificación del lenguaje, el redondeo que el propio texto marca («unos», «casi») ni la
frase final de consejos si el artículo los da. No evalúes el estilo.

Responde ÚNICAMENTE con JSON válido, sin texto alrededor, con esta forma (lista vacía si
la pieza es fiel):
{{"ia_dia": [{{"afirmacion": "frase o dato tal como se publica", "problema": "qué dice o no dice el artículo"}}], "esto_paso": [], "caso_real": []}}
Incluye solo las claves de las piezas que recibes.

{bloques}
"""


def verificar_fuentes(content: Dict, client=None) -> List[str]:
    """Avisos de fidelidad para el correo de revisión. Nunca lanza por un fallo de red."""
    avisos, piezas = [], []
    for clave, nombre in SECCIONES:
        seccion = content.get(clave) or {}
        url = seccion.get("url") or ""
        if not url.startswith("http") or not seccion.get("texto"):
            continue
        articulo = texto_del_articulo(url)
        if articulo is None:
            avisos.append(f"Fidelidad: {nombre} queda SIN verificar (no se pudo leer el artículo); "
                          f"léelo entero antes de aprobar: {url}")
            continue
        piezas.append({"clave": clave, "nombre": nombre, "url": url, "articulo": articulo,
                       "titulo": seccion.get("titulo", ""), "texto": seccion["texto"]})
    if not piezas:
        return avisos

    if client is None:
        client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"],
                                     timeout=VERIFICACION_TIMEOUT, max_retries=0)
    try:
        msg = client.messages.create(model=MODEL, max_tokens=2000,
                                     messages=[{"role": "user", "content": _prompt(piezas)}])
        raw = msg.content[0].text.strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
        resultado = json.loads(raw)
    except Exception as e:  # noqa: BLE001: un fallo aquí no puede dejar la edición sin generar
        nombres = ", ".join(p["nombre"] for p in piezas)
        avisos.append(f"Fidelidad: no se pudo verificar {nombres} ({type(e).__name__}); "
                      "lee cada artículo antes de aprobar")
        return avisos

    for p in piezas:
        hallazgos = resultado.get(p["clave"]) or []
        for h in hallazgos[:6]:
            if isinstance(h, dict) and h.get("afirmacion"):
                avisos.append(f"Fidelidad · {p['nombre']}: “{str(h['afirmacion'])[:160]}”. "
                              f"{str(h.get('problema', ''))[:220]}")
        if not hallazgos:
            print(f"     ✓ {p['nombre']}: sin diferencias con el artículo")
    return avisos
