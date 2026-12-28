"""
reto.py — NextTech
Datos del reto interactivo «Pon a prueba tu ojo» de cada edición.

El motor (assets/reto/v1/reto.js y reto.css) es fijo y no se toca al generar.
Cada edición solo aporta sus datos en retos/NN.json, con este recorrido:

  1. generar()  pide al modelo de 3 a 5 situaciones nuevas en español, distintas
                de las ya publicadas (retos/historico.json).
  2. validar()  comprueba el esquema que entiende el motor y las reglas de
                seguridad y de estilo. Si falla, se reintenta UNA vez con los errores.
  3. Si vuelve a fallar, o no hay respuesta, se usa un reto del banco de reserva
     (retos/banco/*.json), ya escrito y revisado en ES, EN y FR.
  4. translator.py traduce textos.es a EN y FR (paso aparte del workflow).

Reglas de seguridad que validar() hace cumplir:
  - Ninguna dirección real: sin http(s)://, sin www y todo dominio o correo
    termina en .example (reservado, no existe). El código QR lo dibuja el motor
    y no codifica nada.
  - Al menos una situación fiable: el reto enseña a reconocer también lo bueno.

Uso desde main.py:   reto.preparar(edition) → (ruta, avisos)
Uso suelto:          python reto.py validar retos/08.json
"""

import json
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

MODEL = "claude-sonnet-4-6"
RETO_TIMEOUT = 150   # segundos por llamada al modelo
MOTOR = "v1"

RAIZ = os.path.dirname(os.path.abspath(__file__))
DIR_RETOS = os.path.join(RAIZ, "retos")
DIR_BANCO = os.path.join(DIR_RETOS, "banco")
RUTA_HISTORICO = os.path.join(DIR_RETOS, "historico.json")

# Lo que sabe pintar el motor v1.
CANALES = ("correo", "chat", "movil")
TIPOS = ("fraude", "fiable")
ZONAS = ("cabecera", "estado")          # sin zona = cuerpo del mensaje
TIPOS_BLOQUE = ("remitente", "para", "asunto", "p", "qr", "archivo", "firma",
                "aviso", "contacto", "msg", "hora", "contador", "dato", "botones")
BLOQUES_CON_SUB = ("remitente", "archivo", "msg", "dato")   # necesitan el campo «sub»
OPCIONES = ["a", "b", "c"]
CAMPOS_TEXTO = ("titulo", "contexto", "pregunta", "pista", "aprende", "habito")
IDIOMAS = ("es", "en", "fr")

_RE_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_RE_URL = re.compile(r"https?://|\bwww\.", re.IGNORECASE)
# Algo con pinta de dominio o de nombre de archivo: palabra.palabra, con final alfabético.
_RE_DOMINIO = re.compile(r"(?<![\w.-])[\w-]+(?:\.[\w-]+)*\.([A-Za-z]{2,10})(?![\w-])")
_RE_CORREO = re.compile(r"[\w.+-]+@([\w.-]+\w)")
EXTENSIONES_ARCHIVO = ("docx", "xlsx", "pptx", "pdf", "zip", "png", "jpg", "csv", "txt", "msg", "ics")
_RE_VOSOTROS = re.compile(
    r"\b(vosotr[oa]s|vuestr[oa]s?|os|habéis|tenéis|podéis|sabéis|queréis|sois|estáis)\b", re.IGNORECASE)
_RE_FR_ESPACIO = re.compile(r"\w [:;!?]")


# ─── VALIDACIÓN ────────────────────────────────────────────────────────────────

def _cadenas(obj, ruta=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _cadenas(v, f"{ruta}/{k}")
    elif isinstance(obj, str):
        yield ruta, obj


def _errores_de_texto(ruta: str, texto: str, idioma: str) -> List[str]:
    errores = []
    if not texto.strip():
        errores.append(f"{ruta}: texto vacío")
    if "«" in texto or "»" in texto:
        errores.append(f"{ruta}: comillas angulares")
    if "—" in texto or "–" in texto:
        errores.append(f"{ruta}: raya")
    if '"' in texto or "'" in texto:
        errores.append(f"{ruta}: comillas rectas")
    if _RE_URL.search(texto):
        errores.append(f"{ruta}: dirección web (no puede haber ninguna, ni de ejemplo con http o www)")
    for correo in _RE_CORREO.finditer(texto):
        if not correo.group(1).lower().endswith(".example"):
            errores.append(f"{ruta}: el correo «{correo.group(0)}» no termina en .example")
    for m in _RE_DOMINIO.finditer(_RE_CORREO.sub(" ", texto)):
        final = m.group(1).lower()
        if final != "example" and final not in EXTENSIONES_ARCHIVO:
            errores.append(f"{ruta}: «{m.group(0)}» parece un dominio real; usa uno terminado en .example")
    if idioma == "es" and _RE_VOSOTROS.search(texto):
        errores.append(f"{ruta}: tratamiento de vosotros (va en tú)")
    if idioma == "fr" and _RE_FR_ESPACIO.search(texto):
        errores.append(f"{ruta}: en francés falta el espacio fino antes de : ; ! ?")
    return errores


def validar(datos: Dict, idiomas: Tuple[str, ...] = ("es",), ids_usados=()) -> List[str]:
    """Lista de errores del reto; vacía si el motor puede pintarlo y cumple las reglas."""
    e: List[str] = []
    if not isinstance(datos, dict):
        return ["el reto no es un objeto JSON"]
    situaciones = datos.get("situaciones")
    textos = datos.get("textos")
    if not isinstance(situaciones, list) or not 3 <= len(situaciones) <= 5:
        return ["«situaciones» debe ser una lista de 3 a 5 elementos"]
    if not isinstance(textos, dict):
        return ["falta «textos»"]

    ids = []
    for n, s in enumerate(situaciones, 1):
        if not isinstance(s, dict):
            e.append(f"situación {n}: no es un objeto")
            continue
        sid = s.get("id")
        w = f"situación {n} ({sid})"
        if not isinstance(sid, str) or not _RE_ID.match(sid):
            e.append(f"{w}: «id» debe ser minúsculas, números y guiones")
            continue
        if sid in ids:
            e.append(f"{w}: id repetido")
        if sid in ids_usados:
            e.append(f"{w}: ya se publicó una situación con ese id; tiene que ser nueva")
        ids.append(sid)
        if s.get("canal") not in CANALES:
            e.append(f"{w}: canal «{s.get('canal')}» desconocido (válidos: {', '.join(CANALES)})")
        if s.get("tipo") not in TIPOS:
            e.append(f"{w}: tipo «{s.get('tipo')}» desconocido (válidos: {', '.join(TIPOS)})")
        if s.get("tipo") == "fiable" and s.get("canal") == "chat":
            e.append(f"{w}: el motor {MOTOR} pinta todo contacto de chat como externo; "
                     "una situación fiable va en correo o móvil")
        if s.get("opciones") != OPCIONES:
            e.append(f"{w}: «opciones» debe ser exactamente {OPCIONES}")
        if s.get("correcta") not in OPCIONES:
            e.append(f"{w}: «correcta» debe ser a, b o c")
        bloques = s.get("bloques")
        if not isinstance(bloques, list) or not 3 <= len(bloques) <= 8:
            e.append(f"{w}: de 3 a 8 bloques")
            continue
        claves = []
        for b in bloques:
            if not isinstance(b, dict) or not isinstance(b.get("k"), str):
                e.append(f"{w}: bloque sin clave «k»")
                continue
            if b["k"] in claves:
                e.append(f"{w}: bloque «{b['k']}» repetido")
            claves.append(b["k"])
            if b.get("tipo") not in TIPOS_BLOQUE:
                e.append(f"{w}: bloque «{b['k']}» de tipo «{b.get('tipo')}» desconocido")
            if "zona" in b and b["zona"] not in ZONAS:
                e.append(f"{w}: bloque «{b['k']}» con zona «{b['zona']}» desconocida")
            if "senal" in b and not isinstance(b["senal"], bool):
                e.append(f"{w}: «senal» debe ser true o false")
        senales = sum(1 for b in bloques if isinstance(b, dict) and b.get("senal"))
        minimo = 3 if s.get("tipo") == "fraude" else 2
        if senales < minimo:
            e.append(f"{w}: {senales} señales; una situación de tipo {s.get('tipo')} necesita al menos {minimo}")

        for idioma in idiomas:
            t = (textos.get(idioma) or {}).get(sid)
            wi = f"{w} [{idioma}]"
            if not isinstance(t, dict):
                e.append(f"{wi}: faltan los textos")
                continue
            for campo in CAMPOS_TEXTO:
                if not isinstance(t.get(campo), str) or not t[campo].strip():
                    e.append(f"{wi}: falta «{campo}»")
            tb = t.get("bloques") if isinstance(t.get("bloques"), dict) else {}
            for b in bloques:
                if not isinstance(b, dict) or not isinstance(b.get("k"), str):
                    continue
                txt = tb.get(b["k"])
                if not isinstance(txt, dict) or not isinstance(txt.get("texto"), str):
                    e.append(f"{wi}: bloque «{b['k']}» sin texto")
                    continue
                if b.get("senal") and not txt.get("nota"):
                    e.append(f"{wi}: el bloque «{b['k']}» es una señal y no tiene «nota»")
                if b.get("tipo") in BLOQUES_CON_SUB and not txt.get("sub"):
                    e.append(f"{wi}: el bloque «{b['k']}» ({b.get('tipo')}) necesita «sub»")
                if b.get("tipo") == "botones" and "|" not in txt["texto"]:
                    e.append(f"{wi}: el bloque de botones separa sus textos con |")
            sobrantes = set(tb) - set(claves)
            if sobrantes:
                e.append(f"{wi}: textos de bloques que no existen: {', '.join(sorted(sobrantes))}")
            to = t.get("opciones") if isinstance(t.get("opciones"), dict) else {}
            for o in OPCIONES:
                if not isinstance(to.get(o), dict) or not to[o].get("texto") or not to[o].get("porque"):
                    e.append(f"{wi}: la opción {o} necesita «texto» y «porque»")
            for ruta, texto in _cadenas(t):
                e.extend(_errores_de_texto(f"{wi}{ruta}", texto, idioma))

    tipos = [s.get("tipo") for s in situaciones if isinstance(s, dict)]
    if "fiable" not in tipos:
        e.append("falta al menos una situación fiable (no todo lo que llega es un engaño)")
    if tipos.count("fraude") < 2:
        e.append("hacen falta al menos dos situaciones de fraude")
    return e


# ─── HISTÓRICO Y BANCO DE RESERVA ──────────────────────────────────────────────

def leer_historico() -> List[Dict]:
    try:
        with open(RUTA_HISTORICO, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def ids_publicados(historico: List[Dict]) -> set:
    return {i for h in historico for i in h.get("ids", [])}


def _resumen_historico(historico: List[Dict]) -> str:
    lineas = [f"  - #{h.get('edicion', '??')}: {tema}" for h in historico for tema in h.get("temas", [])]
    return "\n".join(lineas) or "  (ninguna todavía)"


def anotar_en_historico(datos: Dict, origen: str) -> None:
    """Añade (o sustituye) la entrada de la edición en retos/historico.json."""
    historico = [h for h in leer_historico() if h.get("edicion") != datos["edicion"]]
    es = datos["textos"]["es"]
    entrada = {
        "edicion": datos["edicion"],
        "origen": origen,
        "ids": [s["id"] for s in datos["situaciones"]],
        "temas": [f"{s['canal']}, {s['tipo']}: {es[s['id']]['titulo']}" for s in datos["situaciones"]],
    }
    if datos.get("banco"):
        entrada["banco"] = datos["banco"]
    historico.append(entrada)
    historico.sort(key=lambda h: h.get("edicion", ""))
    with open(RUTA_HISTORICO, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(historico, ensure_ascii=False, indent=2) + "\n")


def del_banco(edition: str, historico: List[Dict]) -> Optional[Dict]:
    """Primer reto del banco de reserva que no se haya usado; None si no queda ninguno."""
    usados = {h.get("banco") for h in historico if h.get("banco")}
    publicados = ids_publicados(historico)
    try:
        ficheros = sorted(f for f in os.listdir(DIR_BANCO) if f.endswith(".json"))
    except OSError:
        return None
    for nombre in ficheros:
        if nombre in usados:
            continue
        try:
            with open(os.path.join(DIR_BANCO, nombre), encoding="utf-8") as f:
                datos = json.load(f)
        except (OSError, ValueError):
            continue
        if validar(datos, IDIOMAS, publicados):
            continue
        datos["edicion"] = edition
        datos["banco"] = nombre
        return datos
    return None


# ─── GENERACIÓN ────────────────────────────────────────────────────────────────

def _prompt(edition: str, historico: List[Dict], errores: List[str] = None) -> str:
    correccion = ""
    if errores:
        correccion = ("\nTu respuesta anterior no pasó la validación. Corrige TODOS estos errores y "
                      "devuelve el JSON completo otra vez:\n" + "\n".join(f"  - {x}" for x in errores[:25]) + "\n")
    return f"""Eres el diseñador del reto interactivo «Pon a prueba tu ojo» de NextTech, la publicación
mensual interna de LOGNEXT sobre IA y ciberseguridad. Lo juega toda la plantilla, sin
conocimientos técnicos. La empresa trabaja con Microsoft 365 (Outlook, Teams, OneDrive).

Diseña el reto de la edición #{edition}: CUATRO situaciones del día a día. En cada una, la
persona examina un mensaje simulado pulsando sus partes (Observa), elige entre tres opciones
(Decide) y se lleva un hábito sencillo (Aprende). El tono es tranquilo y práctico: la
seguridad como hábito, no como miedo.
{correccion}
REGLAS DE CONTENIDO
- Tres situaciones de fraude y UNA fiable (un mensaje legítimo que conviene reconocer).
- Temas NUEVOS. No repitas ni varíes ligeramente ninguno de los ya publicados:
{_resumen_historico(historico)}
- Canales disponibles: "correo" (se pinta como Outlook), "chat" (se pinta como Teams, con el
  contacto marcado como externo: por eso la situación fiable no puede ir en chat) y "movil"
  (un aviso en la pantalla del teléfono). Usa al menos dos canales distintos.
- Empresa ficticia con dominio tu-empresa.example. TODOS los dominios y correos terminan en
  .example. Prohibido escribir http://, https://, www ni dominios reales (.com, .es…).
- Personas con nombre y apellido corrientes e inventados. Nada interno de LOGNEXT: ni
  nombres reales, ni herramientas propias, ni procedimientos.
- En una situación de fraude, al menos 3 bloques son señales de alerta ("senal": true); en la
  fiable, al menos 2 bloques son señales de confianza. Cada señal lleva una «nota» que
  explica, en una o dos frases, qué se ve ahí.
- La opción correcta no es siempre la misma letra. En las de fraude, la correcta incluye
  avisar al Departamento de IT cuando proceda. Cada opción explica su porqué sin reñir.

REGLAS DE ESTILO (español)
- Tratamiento de tú, en singular. Nunca vosotros, os ni vuestro.
- Sin comillas angulares, sin comillas rectas (ni " ni '), sin rayas largas.
- Siglas explicadas la primera vez (por ejemplo: MFA, la verificación en varios pasos).
- Frases cortas. Sin alarmismo.

FORMATO
Tipos de bloque que entiende el motor: {', '.join(TIPOS_BLOQUE)}.
- remitente: texto = nombre, sub = dirección de correo. para: texto = dirección.
- asunto, p, firma, aviso, contador: solo texto. hora: texto = HH:MM, con "zona": "estado".
- archivo: texto = nombre del archivo, sub = dónde está. qr: texto = pie del código.
- contacto: texto = nombre visible en el chat. msg: texto = mensaje, sub = hora HH:MM.
- dato: sub = etiqueta, texto = valor. botones: texto = dos textos separados por |.
- "zona": "cabecera" para remitente, para, asunto, aviso, contacto y contador.
- De 4 a 7 bloques por situación. «id» y «k» en minúsculas, sin espacios (id con guiones).

Responde ÚNICAMENTE con JSON válido, sin texto alrededor, con esta forma:
{{
  "situaciones": [
    {{"id": "ejemplo-tema", "canal": "correo", "tipo": "fraude", "opciones": ["a", "b", "c"], "correcta": "b",
      "bloques": [
        {{"k": "de", "tipo": "remitente", "zona": "cabecera", "senal": true}},
        {{"k": "asunto", "tipo": "asunto", "zona": "cabecera", "senal": true}},
        {{"k": "p1", "tipo": "p"}},
        {{"k": "p2", "tipo": "p", "senal": true}}
      ]}}
  ],
  "textos": {{"es": {{
    "ejemplo-tema": {{
      "titulo": "...", "contexto": "Dónde estás y qué acaba de llegar, en una o dos frases.",
      "bloques": {{"de": {{"texto": "...", "sub": "...", "nota": "..."}}, "asunto": {{"texto": "...", "nota": "..."}},
                  "p1": {{"texto": "..."}}, "p2": {{"texto": "...", "nota": "..."}}}},
      "pregunta": "¿Qué haces?",
      "opciones": {{"a": {{"texto": "...", "porque": "..."}}, "b": {{"texto": "...", "porque": "..."}}, "c": {{"texto": "...", "porque": "..."}}}},
      "pista": "...", "aprende": "Resumen de las señales y qué hacer.", "habito": "Una frase para recordar."
    }}
  }}}}
}}
"""


def _pedir(client, prompt: str) -> Dict:
    msg = client.messages.create(model=MODEL, max_tokens=6000,
                                 messages=[{"role": "user", "content": prompt}])
    raw = msg.content[0].text.strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    return json.loads(raw)


def generar(edition: str, historico: List[Dict], client=None) -> Tuple[Optional[Dict], List[str]]:
    """Reto nuevo en español, validado. Devuelve (datos, errores del último intento)."""
    if client is None:
        import anthropic
        client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"],
                                     timeout=RETO_TIMEOUT, max_retries=0)
    publicados = ids_publicados(historico)
    errores: List[str] = []
    for intento in (1, 2):
        try:
            datos = _pedir(client, _prompt(edition, historico, errores))
        except Exception as e:  # noqa: BLE001: sin respuesta se pasa al banco de reserva
            errores = [f"sin respuesta válida del modelo ({type(e).__name__})"]
            print(f"  ⚠️  Reto, intento {intento}: {errores[0]}")
            continue
        errores = validar(datos, ("es",), publicados)
        if not errores:
            return {"edicion": edition, "motor": MOTOR,
                    "nota": "Escenarios ficticios. Los dominios terminan en .example (reservado: no existe) "
                            "y el QR no codifica ninguna dirección.",
                    "situaciones": datos["situaciones"], "textos": {"es": datos["textos"]["es"]}}, []
        print(f"  ⚠️  Reto, intento {intento}: {len(errores)} error(es) de validación")
        for x in errores[:8]:
            print(f"     • {x}")
    return None, errores


def preparar(edition: str, client=None) -> Tuple[Optional[str], List[str]]:
    """Deja listo retos/NN.json para la edición. Devuelve (ruta, avisos para la revisión).

    Nunca lanza: si no hay reto generado ni banco, devuelve (None, aviso) y la
    edición se publica con el contenedor del reto vacío.
    """
    ruta = os.path.join(DIR_RETOS, f"{edition}.json")
    if os.path.exists(ruta):
        return ruta, [f"Reto: retos/{edition}.json ya existía y no se ha tocado"]
    historico = leer_historico()
    avisos: List[str] = []
    try:
        datos, errores = generar(edition, historico, client)
    except Exception as e:  # noqa: BLE001
        datos, errores = None, [f"{type(e).__name__}: {e}"]
    origen = "generado"
    if datos is None:
        datos = del_banco(edition, historico)
        origen = "banco"
        if datos is None:
            return None, ["Reto: no se pudo generar (" + "; ".join(errores[:3]) + ") y el banco de reserva "
                          "está agotado. La sección aparece vacía: hay que escribir retos/"
                          f"{edition}.json a mano antes de aprobar"]
        avisos.append("Reto: el generado no pasó la validación (" + "; ".join(errores[:3]) +
                      f") y se ha usado el de reserva {datos['banco']}. Añade otro al banco")
    else:
        avisos.append("Reto: situaciones nuevas generadas por IA. Juégalo entero en la web antes de aprobar")
    os.makedirs(DIR_RETOS, exist_ok=True)
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(datos, ensure_ascii=False, indent=2) + "\n")
    anotar_en_historico(datos, origen)
    print(f"  ✅ Reto guardado en retos/{edition}.json ({origen}, {len(datos['situaciones'])} situaciones)")
    return ruta, avisos


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "validar":
        with open(sys.argv[2], encoding="utf-8") as f:
            reto = json.load(f)
        fallos = validar(reto, tuple(i for i in IDIOMAS if i in reto.get("textos", {})))
        for fallo in fallos:
            print("  •", fallo)
        print("OK" if not fallos else f"{len(fallos)} error(es)")
        sys.exit(1 if fallos else 0)
    raise SystemExit("Uso: python reto.py validar retos/NN.json")
