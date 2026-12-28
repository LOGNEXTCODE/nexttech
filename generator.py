"""
generator.py — NextTech
Usa Claude API para seleccionar noticias y redactar el contenido de cada sección.
Rellena web_template.html con los datos generados — no genera HTML desde cero.
"""

import html as html_lib
import os
import json
import re
import anthropic
import requests
from html.parser import HTMLParser
from typing import List, Dict, Set, Optional

from pubdate import publication_date, mes_label
from scraper import FUENTES_SIN_ARTICULOS, con_limite

# ─── CONFIGURACIÓN ─────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
EDITION_NUMBER    = os.environ.get("EDITION_NUMBER", "01")

# Límites de tiempo. Por defecto la librería de Anthropic espera 10 minutos y
# reintenta dos veces: una llamada colgada agotaba el tiempo del job sin dejar
# rastro en el log. Una generación normal tarda alrededor de un minuto.
CLAUDE_TIMEOUT     = 180   # segundos por intento
CLAUDE_MAX_RETRIES = 1     # reintentos de la librería (red, 429, 5xx)
LINK_TIMEOUT       = (10, 15)   # segundos: conexión, espera entre datos
LINK_MAX_SECONDS   = 25         # tope total por enlace

# Artículos que se pasan al modelo. scraper.repartir_por_fuente los intercala,
# así que este corte conserva todas las fuentes.
MAX_ARTICULOS_PROMPT = 56

FORBIDDEN_WORDS = [
    "disruptivo", "disrupción", "ecosistema", "sinergia",
    "innovador", "innovación", "paradigma", "disruptive"
]

_MONTHS_ES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"
]


def _next_month_label(year: int, month: int, delta: int) -> str:
    idx = (month - 1 + delta) % 12
    y   = year + (month - 1 + delta) // 12
    return f"{_MONTHS_ES[idx]} {y}"


# ─── IMÁGENES UNSPLASH (IDs verificados HTTP 200, CDN directo sin API key) ──────
#
# Cada keyword tiene VARIAS fotos, no una sola: con un único ID por tema la misma
# imagen salía edición tras edición (la de "ai" se repitió en #02/#03/#05 y la de
# "privacy" en los Consejos de #03/#04/#05). `_pick_photo_id` rota por número de
# edición y descarta las ya usadas en ediciones anteriores y en la propia
# ejecución, así que dos secciones nunca comparten foto ni dentro de una edición
# ni entre ediciones mientras queden candidatas del tema.
# Solo fotos con brillo medio >= 15 %: en la cabecera se muestran con opacity 0.75 y
# fundido inferior, y una foto oscura de origen queda casi negra (27-oct-2026 se
# retiraron 11 por debajo de ese umbral).
_UNSPLASH_PHOTOS = {
    "cybersecurity": ["1550751827-4bd374c3f58b", "1614064548237-096f735f344f",
                      "1590065707046-4fde65275b2e", "1584433144859-1fc3ab64a957"],
    "data-breach":   ["1618060932014-4deda4932554", "1640158615573-cd28feb1bf4e",
                      "1529078155058-5d716f45d604", "1614064642578-7faacdc6336e"],
    "hacker":        ["1614064641938-3bbee52942c7"],
    "network":       ["1558494949-ef010cbdcc31", "1544197150-b99a580bb7a8",
                      "1624965439943-09e0238644e2", "1484557052118-f32bd25b45b5"],
    "server":        ["1629837093109-11325d6e7afd", "1506399558188-acca6f8cbf41"],
    "cloud":         ["1667984390538-3dea7a3fe33d", "1690627931320-16ac56eb2588"],
    "code":          ["1517694712202-14dd9538aa97", "1608742213509-815b97c30b36",
                      "1461749280684-dccba630e2f6", "1542831371-29b0f74f9713"],
    "ai":            ["1674027444485-cec3da58eef4", "1620712943543-bcc4688e7485",
                      "1677442135703-1787eea5ce01"],
    "robot":         ["1485827404703-89b55fcc595e", "1737644467636-6b0053476bb2",
                      "1527430253228-e93688616381"],
    "phishing":      ["1596526131083-e8c633c948d2", "1557200134-90327ee9fafa",
                      "1584438784894-089d6a62b8fa"],
    "privacy":       ["1610337673044-720471f83677", "1654588831193-0285dab84d5a",
                      "1580847097346-72d80f164702", "1614064642639-e398cf05badb"],
    "energy":        ["1473341304170-971dccb5ac1e", "1508791290064-c27cc1ef7a9a",
                      "1466611653911-95081537e5b7", "1548337138-e87d889cc369"],
    "business":      ["1573497019236-17f8177b81e8", "1497215728101-856f4ea42174",
                      "1606857521015-7f9fcf423740", "1549637642-90187f64f420"],
    "mobile":        ["1512941937669-90a1b58e7e9c", "1592890288564-76628a30a657",
                      "1511707171634-5f897ff02aa9", "1598327105666-5b89351aff97"],
    "spain":         ["1539037116277-4db20889f2d4", "1543783207-ec64e4d95325",
                      "1570698473651-b2de99bae12f", "1574556462575-eb106a5865a0"],
    "technology":    ["1518770660439-4636190af475", "1700427296131-0cc4c4610fc6"],
}


# Cache de comprobaciones HTTP por ejecución (una petición por foto como máximo)
_UNSPLASH_ALIVE: Dict[str, bool] = {}

# Fotos ya colocadas en ESTA ejecución (evita que dos secciones repitan imagen)
_USED_THIS_RUN: Set[str] = set()

# Fotos usadas en ediciones anteriores del repo (cache perezosa por ejecución)
_USED_PAST_EDITIONS: Optional[Set[str]] = None


def _photo_alive(photo_id: str) -> bool:
    """
    True si la foto sigue viva en el CDN de Unsplash (HTTP 200).
    Unsplash retira fotos sin avisar: en la #03 y la #04 el ID de "network"
    murió y la edición salió con la imagen de cabecera rota.
    Ante un error de red (sin conexión, timeout) se asume viva para no
    bloquear la generación.
    """
    if photo_id not in _UNSPLASH_ALIVE:
        try:
            r = requests.head(
                f"https://images.unsplash.com/photo-{photo_id}",
                params={"auto": "format", "fit": "crop", "w": 32, "h": 32, "q": 10},
                timeout=10,
            )
            _UNSPLASH_ALIVE[photo_id] = r.status_code == 200
        except requests.RequestException:
            _UNSPLASH_ALIVE[photo_id] = True
    return _UNSPLASH_ALIVE[photo_id]


def _past_edition_photo_ids(current_edition: str) -> Set[str]:
    """
    IDs de Unsplash ya usados en las ediciones del repo, excluyendo la que se está
    generando (si se regenera la misma edición, sus propias fotos no deben contar
    como "ya usadas"). Se cachea: basta con leer los HTML una vez por ejecución.
    """
    global _USED_PAST_EDITIONS
    if _USED_PAST_EDITIONS is None:
        used: Set[str] = set()
        root = os.path.dirname(os.path.abspath(__file__))
        try:
            carpetas = sorted(d for d in os.listdir(root) if re.fullmatch(r"\d{2}", d))
        except OSError:
            carpetas = []
        for carpeta in carpetas:
            if carpeta == current_edition:
                continue
            try:
                with open(os.path.join(root, carpeta, "index.html"), encoding="utf-8") as f:
                    used.update(re.findall(
                        r"images\.unsplash\.com/photo-([0-9a-f]+-[0-9a-f]+)", f.read()
                    ))
            except OSError:
                continue
        _USED_PAST_EDITIONS = used
    return _USED_PAST_EDITIONS


def _pick_photo_id(keyword: str, edition: str) -> str:
    """
    Elige una foto del tema `keyword` que no se haya usado antes.

    Prioridad: (1) del tema, nunca usada y viva; (2) del tema, no usada en esta
    edición y viva; (3) neutra de "technology" sin usar; (4) cualquiera del tema
    que siga viva. La fidelidad al tema manda sobre la variedad: antes repetir una
    foto acorde que colocar un molino de viento en una noticia de ransomware.
    """
    key = keyword.lower().split(",")[0].replace(" ", "-").strip()
    pool = _UNSPLASH_PHOTOS.get(key) or _UNSPLASH_PHOTOS["technology"]

    # Rotación por número de edición: cada mes arranca en un punto distinto del pool
    offset = (int(edition) - 1) if edition.isdigit() else 0
    rotado = [pool[(offset + i) % len(pool)] for i in range(len(pool))]

    usadas = _past_edition_photo_ids(edition)

    def _elegir(candidatas, evitar_pasadas: bool):
        for pid in candidatas:
            if pid in _USED_THIS_RUN:
                continue
            if evitar_pasadas and pid in usadas:
                continue
            if _photo_alive(pid):
                return pid
        return None

    photo_id = (
        _elegir(rotado, True)
        or _elegir(_UNSPLASH_PHOTOS["technology"], True)
        or _elegir(rotado, False)
        or next((pid for pid in rotado if _photo_alive(pid)), rotado[0])
    )

    if photo_id in usadas:
        print(f"  ⚠️ Sin fotos nuevas para '{key}': se repite {photo_id} de una edición anterior")
    _USED_THIS_RUN.add(photo_id)
    return photo_id


def _unsplash_url(keyword: str, w: int = 1200, h: int = 220, edition: str = "01") -> str:
    photo_id = _pick_photo_id(keyword, edition)
    return f"https://images.unsplash.com/photo-{photo_id}?auto=format&fit=crop&w={w}&h={h}&q=80"


def _privacidad_ya_tratadas(current_edition: str) -> str:
    """
    Titulares de "Privacidad al día" ya publicados (leídos de los NN/index.html del
    repo, salvo la edición en curso) para que el prompt no repita la práctica del mes.
    Devuelve una lista con viñetas lista para insertar en el prompt.
    """
    root = os.path.dirname(os.path.abspath(__file__))
    titulos = []
    try:
        carpetas = sorted(d for d in os.listdir(root) if re.fullmatch(r"\d{2}", d))
    except OSError:
        carpetas = []
    for carpeta in carpetas:
        if carpeta == current_edition:
            continue
        try:
            with open(os.path.join(root, carpeta, "index.html"), encoding="utf-8") as f:
                m = re.search(r'data-i18n="priv-title">([^<]+)<', f.read())
        except OSError:
            continue
        if m:
            titulos.append(f"#{carpeta}: {m.group(1).strip()}")
    if not titulos:
        return "     (ninguna todavía)"
    return "\n".join(f"     · {t}" for t in titulos)


def _bienvenida_anterior(current_edition: str) -> str:
    """
    Bienvenida (div .intro) de la última edición del repo anterior a la en curso, en
    texto plano, para que el prompt no repita su estructura (Regla · Bienvenida del
    CLAUDE.md: prohibido repetir estructura dos ediciones seguidas).
    """
    root = os.path.dirname(os.path.abspath(__file__))
    try:
        carpetas = sorted(d for d in os.listdir(root)
                          if re.fullmatch(r"\d{2}", d) and d < current_edition)
    except OSError:
        carpetas = []
    for carpeta in reversed(carpetas):
        try:
            with open(os.path.join(root, carpeta, "index.html"), encoding="utf-8") as f:
                m = re.search(r'<div class="intro"[^>]*>(.*?)</div>', f.read(), re.S)
        except OSError:
            continue
        if m:
            texto = re.sub(r"<[^>]+>", "", m.group(1))
            return f"#{carpeta}: " + " ".join(texto.split())
    return "(ninguna todavía)"


# ─── SELECCIÓN Y REDACCIÓN ─────────────────────────────────────────────────────

def select_and_draft(articles: List[Dict], warnings: List[str] = None) -> Dict:
    """
    Dos fases integradas en una llamada:
      Fase 1 — Razonamiento editorial: Claude justifica qué artículos elige y por qué.
      Fase 2 — Redacción: escribe el contenido con restricciones editoriales explícitas.
    Devuelve dict con todas las secciones + campo 'razonamiento'.
    """
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY,
                                 timeout=CLAUDE_TIMEOUT, max_retries=CLAUDE_MAX_RETRIES)

    articles_text = "\n\n".join([
        f"[{i+1}] FUENTE: {a['source']} | CATEGORÍA: {a['category']} | ENFOQUE: {a.get('enfoque', 'actualidad')}\n"
        f"TÍTULO: {a['title']}\n"
        f"FECHA: {a['date']}\n"
        f"RESUMEN: {a['summary']}\n"
        f"URL: {a['url']}"
        for i, a in enumerate(articles[:MAX_ARTICULOS_PROMPT])
    ])

    # Mes de la edición = mes de PUBLICACIÓN (no de generación): la edición se
    # genera 14 días antes, en el mes anterior.
    mes_actual = mes_label(publication_date())

    aviso_scraping = ""
    if warnings:
        aviso_scraping = f"""
⚠️ AVISO EDITORIAL (no ignorar):
{chr(10).join(f'  - {w}' for w in warnings)}
Si la cobertura es insuficiente en alguna sección, indícalo con [COBERTURA LIMITADA ESTE MES]
en el campo 'texto' correspondiente. NUNCA inventes noticias ni URLs.
"""

    prompt = f"""Eres el editor jefe de NextTech, la publicación mensual de LOGNEXT sobre IA y ciberseguridad.

AUDIENCIA: toda la plantilla de LOGNEXT (los "Nexters"), sin conocimientos técnicos especiales.
Contexto clave: LOGNEXT tiene la certificación ENS y trabaja con normas de seguridad como
ISO 27001. Prioriza noticias con relevancia en España, pero menciona el impacto en España
solo si la fuente lo cuenta.
Entorno de trabajo: Microsoft 365 (Outlook, Teams, OneDrive, SharePoint, Copilot). No propongas
consejos ni pasos pensados para herramientas de otros proveedores que aquí no se usan.
Tono: cercano, directo, con humor sutil. Nada corporativo ni frío. Como un compañero que sabe mucho.
La seguridad se cuenta como un hábito sencillo, nunca como miedo.
{aviso_scraping}
══════════════════════════════════════════════════════
ENFOQUE EDITORIAL (decisión de Dirección, diciembre de 2026; obligatorio)
══════════════════════════════════════════════════════
NextTech NO es un portal de noticias negativas. Seguimos alertando, pero la base de cada
edición es contenido útil y positivo.
• Como mínimo dos de cada tres piezas son útiles o positivas: usos prácticos, avances,
  herramientas, mejoras de servicios que el lector usa, guías, y buenas noticias de seguridad
  (operaciones policiales con resultado, fallos corregidos, protecciones nuevas).
• Como máximo UNA pieza de alerta en toda la edición, y solo puede ser CASO_REAL (se publica
  como «Amenaza del mes»). IA_DIA, ESTO_PASO y los cuatro titulares del RADAR nunca son un
  incidente, una brecha, una multa ni una advertencia.
• La alerta se elige porque puede afectar al lector en su trabajo o en su vida digital, y
  siempre termina con qué hacer.
• Titulares informativos, sin alarmismo: nada de «alerta», «pánico», «caos», «devastador»,
  «nadie está a salvo» ni cifras puestas para asustar. Una cifra solo si ayuda a entender.
• Regulación y política de empresas tecnológicas: solo si cambia algo para el lector.
• Descarta bulos, rumores sin confirmar y noticias que dañen la imagen de una empresa
  concreta sin valor práctico para el lector.
Los artículos con ENFOQUE «util» son guías y contenidos prácticos: úsalos para los recursos
y para inspirar el consejo. Los de ENFOQUE «alerta» son avisos técnicos: como mucho, uno
puede dar pie a la alerta de la edición.
Cada pieza con fuente lleva el campo "tono": "positivo", "util" o "alerta".
══════════════════════════════════════════════════════
CRITERIOS DE COMUNICACIÓN (obligatorios en todo el texto)
══════════════════════════════════════════════════════
• Tratamiento de «tú» al lector, siempre en singular: «tu equipo», «puedes», «revisa».
  NUNCA «vosotros», «vuestro/a/s», «os», «habéis», «tenéis» ni imperativos en -d («abrid», «revisad»).
• Siglas y jerga técnica: explica en pocas palabras cada sigla la PRIMERA vez que aparece
  en la edición (p. ej. «CVE (identificador público de una vulnerabilidad)», «EDR (protección
  avanzada que detecta y responde a ataques en el equipo)», «PyPI, el repositorio público de
  paquetes de Python»). Si una sigla o un comando no aporta, sustitúyelo por palabras
  normales («instalar el paquete» en vez de «pip install»; «las nubes de Amazon, Microsoft
  o Google» en vez de «AWS, Azure o GCP»).
• Sin rayas «—»: usa dos puntos, coma o punto.
• Sin comillas angulares (las de este tipo: « »), tampoco para nombres de botones, menús o
  citas: reescribe la frase sin comillas. No uses etiquetas HTML para resaltar.
• «Este mes» (o «esta semana»): como mucho UNA vez en toda la edición. Usa una fecha
  concreta o quítalo.
• Fidelidad a la fuente:
  - Atribuye cada dato a quien lo da en el artículo (si un informe cita a otra empresa,
    el dato es de esa empresa, no del informe).
  - No añadas nada que el artículo no diga: ni cifras, ni causas, ni consecuencias, ni
    duraciones, ni el impacto en España.
  - Fechas concretas («el jueves 12 de noviembre»), nunca «el pasado noviembre».
  - Verbos exactos: si varias empresas publicaron análisis, di que «han analizado el caso»,
    no que «lo detectaron».
  - Evita los artículos patrocinados o «contributed» como fuente principal de una sección.
══════════════════════════════════════════════════════
PASO 1 — SELECCIÓN RAZONADA (hazlo antes de escribir)
══════════════════════════════════════════════════════
Antes de redactar, decide qué artículos usar. Para cada sección indica en UNA línea
por qué es la mejor opción para los Nexters. Esto va en el campo "razonamiento" del JSON.

══════════════════════════════════════════════════════
PASO 2 — REDACCIÓN (con estas restricciones obligatorias)
══════════════════════════════════════════════════════
• consejo.texto: MÁXIMO 3 frases. Cuando hayas dado el consejo, para.
• Palabras PROHIBIDAS (reescribe si aparecen): {', '.join(FORBIDDEN_WORDS)}
• URLs: siempre de los artículos proporcionados. NUNCA inventadas.
• ESTO_PASO, CASO_REAL, CONSEJO, RETO, IA_DIA y PRIVACIDAD: campo "imagen": elige UNA palabra exacta: cybersecurity, data-breach, hacker, network, server, cloud, code, ai, robot, phishing, privacy, energy, business, mobile, spain, technology
  Usa una palabra DISTINTA en cada sección: son seis cabeceras visuales seguidas y repetir tema deja la edición con dos fotos parecidas.
• intro: bienvenida integrada de 2-3 frases (ver punto 8 de la estructura). Debe contener "En esta edición #{EDITION_NUMBER}, {mes_actual}:". Sin usar la palabra "newsletter".
• radar: EXACTAMENTE 4 ítems, de fuentes distintas.
• enlaces: EXACTAMENTE 3 recursos de tipo "guia", elegidos entre los artículos proporcionados
  (mejor los de ENFOQUE «util»). No busques un vídeo ni un test: si no están en la lista, no
  existen. Una URL que no esté en la lista se rechaza.
• Para cada sección incluye el campo 'fuente' con el nombre del medio original
  y el mes/año. Ejemplo: 'Hispasec · Abril 2026', 'The Hacker News · Mayo 2026'.
  Para el reto, usa siempre: 'Departamento IT LOGNEXT · [mes] [año]'.

REGLA CRÍTICA — FUENTES SIN REPETIR: cada sección con enlace debe usar una
URL DISTINTA; nunca dos secciones (p. ej. caso_real y consejo) pueden
compartir el mismo artículo. Si el consejo deriva de la noticia del caso,
enlázalo a una guía oficial del tema (INCIBE/CCN-CERT) de los artículos
proporcionados, o déjalo sin URL (un consejo propio de IT no necesita
fuente externa).

REGLA CRÍTICA: El CONSEJO y el RETO deben tratar temas completamente
diferentes y no solaparse en ningún caso.
- El CONSEJO es una recomendación de seguridad técnica con una herramienta
  o práctica concreta (gestor de contraseñas, 2FA, revisar permisos, etc.).
- El RETO es una acción medible y concreta que el lector puede completar
  (instalar algo, auditar algo, cambiar un hábito concreto), sin plazo en el
  titular («esta semana», «este mes»).
- Nunca repitas la misma herramienta, concepto o acción en ambas secciones.
- Si el consejo habla de contraseñas, el reto debe hablar de otra cosa.
- Si el reto pide instalar algo, el consejo debe recomendar una práctica, no una app.

══════════════════════════════════════════════════════
SECCIONES A GENERAR
══════════════════════════════════════════════════════
1. ESTO_PASO: La mejor noticia del periodo en seguridad o tecnología: algo que ha salido
   bien o que mejora la vida digital del lector (una operación policial con resultado, una
   protección nueva en un servicio conocido, un avance útil). NO es un incidente.
   3-4 líneas. URL de la noticia. tono: "positivo" o "util".

2. CASO_REAL («Amenaza del mes»): la ÚNICA alerta de la edición. Un riesgo real que puede
   afectar al lector, contado con calma: qué ha pasado y, solo si la fuente lo dice, a quién
   afecta. El texto TERMINA con qué hacer, tomado de la propia fuente («Qué hacer si…: …»).
   Máx 6 líneas. URL. Titular informativo, sin alarmismo y sin códigos de serie.
   tono: "alerta".
   Campo opcional "cierre_it": UNA frase propia del Departamento de IT que empiece por
   «Nuestro consejo:», con una recomendación general ligada al caso. Se publica aparte, sin
   atribuirla a la fuente. Si no aporta, déjalo vacío.

3. CONSEJO: UN consejo práctico que cualquier empleado puede aplicar hoy.
   Concreto, útil, con toque de humor. Máx 3 frases.

4. RETO: Una acción concreta que cualquier Nexter puede completar.
   Específica, medible, motivadora. Sin plazos en el titular. Máx 2 frases. No es una recomendación: es un reto activo.

5. RADAR: 4 titulares útiles o positivos de fuentes distintas. Breve y directo. Ninguno es un
   incidente ni una alerta. Incluir org (nombre corto de la fuente), fecha y tono.

6. IA_DIA: Un uso práctico, un avance o una herramienta de IA que le sirva o le interese a
   cualquier persona de la empresa. NO un incidente ni un riesgo. 3-4 líneas. URL del artículo
   fuente. tono: "positivo" o "util".

7. ENLACES: 3 recursos de tipo "guia": guías prácticas o lecturas útiles de la lista de
   artículos. Cada uno con descripcion (1 línea de por qué merece la pena) y fuente.

8. INTRO (bienvenida integrada, es lo primero que se lee en la web y en el correo):
   - Arranca con la identidad de NextTech (cada mes, la actualidad en IA y ciberseguridad;
     NO menciones el día de publicación ni «el primer miércoles») y sigue con "En esta edición #{EDITION_NUMBER}, {mes_actual}:"
     + un resumen propio de lo que trae ESTA edición (2-3 temas concretos de las secciones,
     sin copiar sus titulares). Empieza el resumen por lo positivo. Cierra con una frase que enganche.
   - Incluye el lema "Somos Nexters" en algún punto, pero NO en la primera frase.
   - «Tú», sin ego («ahora puedes», no «hemos implementado»), sin rayas (— –), sin comillas
     angulares, con «inteligencia artificial (IA)» la primera vez, sin
     "newsletter" y sin coletillas de ediciones anteriores.
   - Estructura DISTINTA de la bienvenida anterior (no repitas su arranque ni su cierre):
     {_bienvenida_anterior(EDITION_NUMBER)}

9. PRIVACIDAD ("Privacidad al día", serie mensual ligada a la certificación ISO 27701
   de LOGNEXT): UNA buena práctica de protección de datos personales que cualquier
   empleado aplica en su día a día (correo, documentos, papel, pantalla, móvil,
   compartir archivos, datos de clientes...). No es una noticia: no lleva URL ni fuente.
   - titulo: imperativo y concreto (ej.: "Antes de enviar un correo, revisa los destinatarios").
   - texto: 80-130 palabras en HTML simple, SOLO <p>, <ul> y <li>: por qué importa
     (el riesgo real), qué comprobar o hacer (2-3 puntos en <ul>) y un cierre práctico.
   - Tema DISTINTO del consejo y del reto de esta edición.
   - NO repitas ninguna práctica ya publicada:
{_privacidad_ya_tratadas(EDITION_NUMBER)}

Responde ÚNICAMENTE con JSON válido con esta estructura exacta:
{{
  "razonamiento": {{
    "esto_paso": "Elegí [título] porque [motivo concreto para Nexters]",
    "caso_real": "Elegí [título] porque...",
    "radar": "Elegí estos 4 porque..."
  }},
  "intro": "...",
  "esto_paso": {{"titulo": "...", "texto": "...", "url": "...", "tono": "positivo | util", "imagen": "ONE keyword from: cybersecurity, data-breach, hacker, network, server, cloud, code, ai, robot, phishing, privacy, energy, business, mobile, spain, technology", "fuente": "Nombre medio · Mes Año"}},
  "caso_real": {{"titulo": "...", "texto": "... Qué hacer si ...: ...", "cierre_it": "Nuestro consejo: ... (o vacío)", "url": "...", "tono": "alerta", "imagen": "ONE keyword from: cybersecurity, data-breach, hacker, network, server, cloud, code, ai, robot, phishing, privacy, energy, business, mobile, spain, technology", "fuente": "Nombre medio · Mes Año"}},
  "consejo":   {{"titulo": "...", "texto": "...", "url": "...", "url_label": "Texto del enlace", "imagen": "ONE keyword from the same list", "fuente": "Nombre medio · Mes Año"}},
  "reto":      {{"titulo": "...", "texto": "...", "imagen": "ONE keyword from the same list", "fuente": "Departamento IT LOGNEXT · [mes] [año]"}},
  "privacidad": {{"titulo": "...", "texto": "<p>...</p><ul><li>...</li></ul><p>...</p>", "imagen": "ONE keyword from the same list (preferably privacy)"}},
  "ia_dia":    {{"titulo": "...", "texto": "...", "url": "...", "tono": "positivo | util", "imagen": "ONE keyword from the same list", "fuente": "Nombre medio · Mes Año"}},
  "radar": [
    {{"titulo": "...", "org": "...", "url": "...", "fecha": "...", "tono": "positivo | util"}},
    {{"titulo": "...", "org": "...", "url": "...", "fecha": "...", "tono": "positivo | util"}},
    {{"titulo": "...", "org": "...", "url": "...", "fecha": "...", "tono": "positivo | util"}},
    {{"titulo": "...", "org": "...", "url": "...", "fecha": "...", "tono": "positivo | util"}}
  ],
  "enlaces": [
    {{"tipo": "guia", "titulo": "...", "descripcion": "...", "url": "...", "fuente": "..."}},
    {{"tipo": "guia", "titulo": "...", "descripcion": "...", "url": "...", "fuente": "..."}},
    {{"tipo": "guia", "titulo": "...", "descripcion": "...", "url": "...", "fuente": "..."}}
  ]
}}

═══════════════════════════════════════════════
ARTÍCULOS DISPONIBLES — {mes_actual}
═══════════════════════════════════════════════
{articles_text}
"""

    print("  🤖 Llamando a Claude API (selección razonada + redacción)...")
    try:
        message = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4000,
            messages=[{"role": "user", "content": prompt}]
        )
    except anthropic.APITimeoutError:
        print(f"::error::Claude API no respondió en {CLAUDE_TIMEOUT} s "
              f"(tras {CLAUDE_MAX_RETRIES + 1} intentos). Se aborta la generación.")
        raise
    except anthropic.APIStatusError as e:
        # 401/403 = clave inválida o sin permiso; 400 con «credit balance» = sin saldo;
        # 404 = modelo retirado; 429 = límite de uso. El mensaje no contiene la clave.
        print(f"::error::Claude API respondió HTTP {e.status_code}: {str(e)[:300]}")
        raise
    except anthropic.APIConnectionError as e:
        print(f"::error::No se pudo conectar con Claude API ({type(e).__name__}).")
        raise

    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip().rstrip("```").strip()

    content = json.loads(raw)

    if "razonamiento" in content:
        print("\n  📝 Razonamiento editorial:")
        for k, v in content["razonamiento"].items():
            print(f"     {k}: {v}")

    print("  ✅ Contenido generado correctamente")
    return content


def _url_base(url: str) -> str:
    """URL sin parámetros, ancla ni barra final, para comparar con la lista de artículos."""
    return re.sub(r"[?#].*$", "", url.strip()).rstrip("/").lower()


def verify_content(content: Dict, edition: str, articles: List[Dict] = None) -> List[str]:
    """
    Verifica criterios editoriales antes del envío.
    Devuelve lista de issues; lista vacía = todo OK.
    Con `articles`, comprueba además que ninguna URL sea inventada: todas tienen
    que salir de la lista de artículos que se le dio al modelo.
    """
    issues = []
    mes = mes_label(publication_date())

    subject = f"NextTech #{edition} — {mes}"
    if len(subject) > 45:
        issues.append(f"Subject demasiado largo: {len(subject)} chars (máx 45)")

    if articles is not None:
        conocidas = {_url_base(a.get("url", "")) for a in articles[:MAX_ARTICULOS_PROMPT]}
        for seccion, url in _enlaces_de(content):
            if _url_base(url) not in conocidas:
                issues.append(f"URL de {seccion} que no está en la lista de artículos (inventada): {url}")

    for seccion in ("ia_dia", "esto_paso"):
        if content.get(seccion, {}).get("tono") == "alerta":
            issues.append(f"{seccion} marcada como alerta: la única alerta de la edición es caso_real")
    alertas_radar = sum(1 for r in content.get("radar", []) if r.get("tono") == "alerta")
    if alertas_radar:
        issues.append(f"radar con {alertas_radar} titular(es) de alerta: el radar solo lleva piezas útiles o positivas")

    for seccion in ["esto_paso", "caso_real", "ia_dia"]:
        url = content.get(seccion, {}).get("url", "")
        if not url.startswith("http"):
            issues.append(f"{seccion} sin URL válida (tiene: '{url}')")

    radar = content.get("radar", [])
    if len(radar) != 4:
        issues.append(f"Radar con {len(radar)} ítems — necesita exactamente 4")

    all_text = json.dumps(content, ensure_ascii=False).lower()
    found = [w for w in FORBIDDEN_WORDS if w in all_text]
    if found:
        issues.append(f"Palabras prohibidas encontradas: {', '.join(found)}")

    consejo_text = content.get("consejo", {}).get("texto", "")
    frases = [f for f in re.split(r'[.!?]', consejo_text) if f.strip()]
    if len(frases) > 3:
        issues.append(f"consejo.texto con {len(frases)} frases — máx 3")

    reto_text = content.get("reto", {}).get("texto", "")
    reto_frases = [f for f in re.split(r'[.!?]', reto_text) if f.strip()]
    if len(reto_frases) > 2:
        issues.append(f"reto.texto con {len(reto_frases)} frases — máx 2")

    privacidad = content.get("privacidad", {})
    if not privacidad.get("titulo") or not privacidad.get("texto"):
        issues.append("privacidad sin titulo o texto: la sección Privacidad al día es obligatoria")
    else:
        ya = _privacidad_ya_tratadas(edition).lower()
        if privacidad["titulo"].strip().lower() in ya:
            issues.append(f"privacidad repite una práctica ya publicada: '{privacidad['titulo']}'")

    intro = content.get("intro", "")
    if not intro.strip():
        issues.append("intro vacía: la bienvenida integrada es obligatoria")
    elif f"#{edition}" not in intro:
        issues.append(f"intro sin 'En esta edición #{edition}': la bienvenida debe presentar la edición")
    # Las rayas en la bienvenida NO bloquean: son un aviso de review_warnings().

    enlaces = content.get("enlaces", [])
    if len(enlaces) != 3:
        issues.append(f"enlaces con {len(enlaces)} ítems — necesita exactamente 3")

    return issues


# ─── AVISOS PARA LA REVISIÓN (no regeneran ni abortan) ─────────────────────────
# Criterios de comunicación de la #07 (correcciones de Irma, 25-nov-2026): lo que
# se detecta aquí NO bloquea la generación; se imprime en el log y se añade al
# correo de borrador para que la persona que revisa lo corrija a mano.

_RE_VOSOTROS = re.compile(
    r"\b(vosotr[oa]s|vuestr[oa]s?|os|habéis|tenéis|podéis|sabéis|queréis|sois|estáis)\b",
    re.IGNORECASE)
_RE_ESTE_MES = re.compile(r"\b(este mes|esta semana)\b", re.IGNORECASE)
# Enfoque editorial de dic-2026: titulares sin alarmismo, una sola alerta con su
# «qué hacer», sin comillas angulares y bienvenida sin día de publicación.
_RE_ALARMISTA = re.compile(
    r"\b(alerta|alarma|p[aá]nico|caos|cat[aá]strofe|devastador[a]?|masiv[oa]s?|urgente|peligro|"
    r"nadie est[aá] a salvo|sin que nadie|sin que ning[uú]n|millones de (?:afectados|v[ií]ctimas)|"
    r"hackea\w*|arrasa\w*|siembra\w*)\b", re.IGNORECASE)
_RE_QUE_HACER = re.compile(
    r"qu[eé] (?:puedes )?hacer|si (?:usas|has recibido|tienes|utilizas)|te recomendamos|conviene|"
    r"\b(?:revisa|cambia|actualiza|comprueba|activa|desactiva|avisa|no (?:abras|subas|compartas|instales))\b",
    re.IGNORECASE)
_RE_PRIMER_MIERCOLES = re.compile(r"primer mi[eé]rcoles", re.IGNORECASE)
_PIEZAS_CON_TONO = ("ia_dia", "esto_paso", "caso_real")
# Páginas de error servidas con HTTP 200 («soft 404»), como el quiz de INCIBE de la #07.
_RE_PAGINA_ERROR = re.compile(
    r"<title[^>]*>[^<]*(página no encontrada|no se ha encontrado|page not found|not found|error 404|\b404\b)",
    re.IGNORECASE)
# Marcas de contenido patrocinado en la página fuente (solo aviso). «partner» suelto
# aparece en casi todos los pies de página, así que se buscan expresiones concretas.
_RE_PATROCINADO = re.compile(
    r"\b(sponsored|contributed (?:article|piece|post)|"
    r"partner content|partner post|paid post|in partnership with|contenido patrocinado|"
    r"art[ií]culo patrocinado|patrocinado por)\b",
    re.IGNORECASE)
_SECCIONES_FUENTE = ("ia_dia", "esto_paso", "caso_real")
_LINK_UA = {"User-Agent": "NextTech-linkcheck/1.0 (+https://nexttech.lognext.com)"}


def _textos(obj, key=None):
    """Recorre el contenido y devuelve (clave, texto) de todos los textos visibles."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("url", "imagen", "razonamiento"):
                continue
            yield from _textos(v, k)
    elif isinstance(obj, list):
        for v in obj:
            yield from _textos(v, key)
    elif isinstance(obj, str):
        yield key, obj


def sanear_urls(content: Dict) -> List[str]:
    """Las URL las escribe el modelo y acaban en atributos href: solo se admiten
    http y https, y sin caracteres que puedan cerrar el atributo. La que no cumple
    se vacía (la pieza queda sin enlace) y se avisa. Modifica content."""
    avisos = []
    piezas = [(s, content[s]) for s in ("ia_dia", "esto_paso", "caso_real", "consejo") if isinstance(content.get(s), dict)]
    piezas += [(f"radar {i}", x) for i, x in enumerate(content.get("radar") or [], 1) if isinstance(x, dict)]
    piezas += [(f"recursos {i}", x) for i, x in enumerate(content.get("enlaces") or [], 1) if isinstance(x, dict)]
    for nombre, pieza in piezas:
        url = pieza.get("url")
        if not url:
            continue
        limpia = str(url).strip()
        if not re.match(r"https?://[^\s\"'<>`\\]+$", limpia, re.I):
            pieza["url"] = ""
            avisos.append(f"Enlace de {nombre} descartado por no ser una dirección http(s) válida: {limpia[:80]}")
        else:
            pieza["url"] = limpia
    return avisos


def _enlaces_de(content: Dict) -> List[tuple]:
    pares = []
    for seccion in ("ia_dia", "esto_paso", "caso_real", "consejo"):
        url = content.get(seccion, {}).get("url") or ""
        if url.startswith("http"):
            pares.append((seccion, url))
    for i, item in enumerate(content.get("radar", []), 1):
        if item.get("url", "").startswith("http"):
            pares.append((f"radar {i}", item["url"]))
    for i, item in enumerate(content.get("enlaces", []), 1):
        if item.get("url", "").startswith("http"):
            pares.append((f"recursos {i} ({item.get('tipo', '')})", item["url"]))
    return pares


class _ExtractorTexto(HTMLParser):
    """Texto visible de una página, sin scripts, estilos ni atributos (los
    rel="sponsored" o utm_medium=sponsored de los anuncios laterales salen en casi
    todas las páginas). Parser lineal: nada de regex sobre HTML ajeno."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes, self._oculto = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._oculto += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._oculto:
            self._oculto -= 1

    def handle_data(self, data):
        if not self._oculto:
            self.partes.append(data)


def _texto_visible(html: str) -> str:
    p = _ExtractorTexto()
    p.feed(html)
    p.close()
    return " ".join(p.partes)


def _comprobar_enlace(url: str, patrocinio: bool = False) -> Optional[str]:
    """None si el enlace responde bien; si no, el motivo del aviso.
    Con patrocinio=True avisa también si la página parece contenido patrocinado.
    Nunca tarda más de LINK_MAX_SECONDS: pasado ese tope, lo da por no comprobado."""
    try:
        return con_limite(LINK_MAX_SECONDS, _comprobar_enlace_sin_tope, url, patrocinio)
    except TimeoutError:
        print(f"  ⏱️  Enlace sin comprobar: no terminó de descargarse en {LINK_MAX_SECONDS} s: {url}")
        return (f"no se pudo comprobar (tarda más de {LINK_MAX_SECONDS} s en descargarse); "
                "ábrelo en el navegador")


def _comprobar_enlace_sin_tope(url: str, patrocinio: bool = False) -> Optional[str]:
    try:
        r = requests.get(url, headers=_LINK_UA, timeout=LINK_TIMEOUT, allow_redirects=True, stream=True)
        try:
            if r.status_code in (404, 410):
                return f"roto (HTTP {r.status_code})"
            if r.status_code in (401, 403, 429):
                return f"no se pudo comprobar (HTTP {r.status_code}: el sitio bloquea robots); ábrelo en el navegador"
            if r.status_code >= 400:
                return f"error HTTP {r.status_code}"
            inicio = b""
            for trozo in r.iter_content(65536, decode_unicode=False):
                inicio += trozo
                if not patrocinio or len(inicio) >= 524288:
                    break
            texto = inicio.decode("utf-8", "ignore")
            if _RE_PAGINA_ERROR.search(texto[:65536]):
                return "responde 200 pero es una página de error («página no encontrada»)"
            if patrocinio:
                m = _RE_PATROCINADO.search(_texto_visible(texto))
                if m:
                    return (f"puede ser contenido patrocinado (la página dice «{m.group(0)}»); "
                            "compruébalo y, si lo es, busca otra fuente")
        finally:
            r.close()
    except requests.RequestException as e:
        # Timeout, conexión rechazada, SSL, URL inválida, respuesta cortada…
        return f"no se pudo comprobar (no responde: {type(e).__name__}); ábrelo en el navegador"
    except Exception as e:  # noqa: BLE001: un aviso nunca debe abortar la generación
        # HTML roto, codificación rara, errores de urllib3 sin envolver…
        return f"no se pudo comprobar (error al leer la página: {type(e).__name__}); ábrelo en el navegador"
    return None


def review_warnings(content: Dict) -> List[str]:
    """Avisos para la revisión humana: enlaces rotos, fuentes que parecen patrocinadas,
    «vosotros», exceso de «este mes» y rayas en la bienvenida. Ninguno bloquea la generación."""
    avisos = []

    intro = content.get("intro", "")
    if "—" in intro or "–" in intro:
        avisos.append("Bienvenida con rayas (— –): sustitúyelas por comas, dos puntos o paréntesis")

    for seccion, url in _enlaces_de(content):
        motivo = _comprobar_enlace(url, patrocinio=seccion in _SECCIONES_FUENTE)
        if motivo:
            avisos.append(f"Enlace de {seccion} {motivo}: {url}")

    for clave, texto in _textos(content):
        m = _RE_VOSOTROS.search(texto)
        if m:
            avisos.append(f"Tratamiento: «{m.group(0)}» en {clave} (la edición va en «tú»)")

    n = sum(len(_RE_ESTE_MES.findall(t)) for _, t in _textos(content))
    if n > 1:
        avisos.append(f"«Este mes»/«esta semana» aparece {n} veces: déjalo como mucho en una sección")

    avisos.extend(avisos_enfoque(content))
    return avisos


def avisos_enfoque(content: Dict) -> List[str]:
    """Avisos del enfoque editorial (dic-2026). No hacen llamadas de red ni bloquean.

    Cuenta las piezas con fuente (IA al día, Esto pasó, Amenaza del mes y los
    cuatro titulares del radar) por el tono que declara el modelo, y revisa
    titulares, comillas angulares y la bienvenida.
    """
    avisos = []

    piezas = [(s, content.get(s, {})) for s in _PIEZAS_CON_TONO if content.get(s)]
    piezas += [(f"radar {i}", r) for i, r in enumerate(content.get("radar", []), 1)]
    alertas = [nombre for nombre, p in piezas if p.get("tono") == "alerta"]
    sin_tono = [nombre for nombre, p in piezas if p.get("tono") not in ("positivo", "util", "alerta")]
    buenas = len(piezas) - len(alertas) - len(sin_tono)
    if len(alertas) > 1:
        avisos.append(f"Enfoque: {len(alertas)} piezas de alerta ({', '.join(alertas)}); "
                      "el máximo es una por edición")
    if piezas and buenas * 3 < len(piezas) * 2:
        avisos.append(f"Enfoque: solo {buenas} de {len(piezas)} piezas son útiles o positivas; "
                      "el mínimo es dos de cada tres")
    if sin_tono:
        avisos.append(f"Enfoque: sin tono declarado en {', '.join(sin_tono)}; revísalas a mano")

    for nombre, p in piezas:
        m = _RE_ALARMISTA.search(p.get("titulo", ""))
        if m:
            avisos.append(f"Titular de {nombre} con tono alarmista («{m.group(0)}»): reescríbelo en neutro")

    caso = content.get("caso_real", {})
    if caso.get("texto") and not _RE_QUE_HACER.search(caso["texto"] + " " + caso.get("cierre_it", "")):
        avisos.append("La alerta (Amenaza del mes) no dice qué hacer: añádelo a partir de la fuente")

    con_angulares = sorted({clave for clave, texto in _textos(content) if "«" in texto or "»" in texto})
    if con_angulares:
        avisos.append(f"Comillas angulares en {', '.join(con_angulares)}: "
                      "reescribe sin comillas o usa negrita")

    if _RE_PRIMER_MIERCOLES.search(content.get("intro", "")):
        avisos.append("La bienvenida menciona el primer miércoles: quítalo (la fecha puede cambiar)")

    return avisos


# ─── COMILLAS TIPOGRÁFICAS ─────────────────────────────────────────────────────
# Claude genera el contenido con comillas rectas (' y ") y las #02/#03/#04
# salieron con ellas hasta que alguien las parcheaba a mano. Aquí se normalizan
# ANTES de escribir el HTML: dobles "x" → “x” y simples 'x' → ‘x’ (curvas de
# apertura y cierre; decisión de Miguel del 1-sep-2026 tras probar y descartar
# las « » angulares en los entrecomillados de contenido).
# Los apóstrofos entre letras (l'IA, don't) no se tocan, ni las URLs.

_RE_DOBLES  = re.compile(r'"([^"\n]{1,200}?)"')
_RE_SIMPLES = re.compile(r"(?<![\w])'([^'\n]{1,200}?)'(?![\w])")


def _smart_quotes(text: str) -> str:
    text = _RE_DOBLES.sub('“\\1”', text)
    text = _RE_SIMPLES.sub('‘\\1’', text)
    return text


def _normalize_quotes(obj, key=None):
    """Aplica _smart_quotes a todos los strings del contenido, salvo URLs e IDs de imagen."""
    if isinstance(obj, str):
        return obj if key in ("url", "imagen") else _smart_quotes(obj)
    if isinstance(obj, dict):
        return {k: _normalize_quotes(v, k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_normalize_quotes(v, key) for v in obj]
    return obj


def _fuente_block(fuente: str) -> str:
    if not fuente:
        return ""
    return (
        "<div style=\"font-size:10px;font-family:'JetBrains Mono',monospace;"
        "opacity:0.4;letter-spacing:1px;margin-bottom:16px;"
        "display:flex;align-items:center;gap:6px;\">"
        "<span style=\"width:4px;height:4px;border-radius:50%;"
        "background:currentColor;display:inline-block;opacity:0.6;\"></span>"
        + fuente
        + "</div>"
    )


def _cierre_it_block(texto: str) -> str:
    """Cierre propio del Departamento de IT en la Amenaza del mes. Va después de la
    línea de fuente para que no se lea como parte del artículo."""
    if not texto or not texto.strip():
        return ""
    return ('<div class="card-text" data-i18n="caso-cierre" style="font-weight:600;'
            'border-left:2px solid currentColor;padding-left:14px;margin-bottom:22px;">'
            f'{html_lib.escape(texto.strip(), quote=False)}</div>')


def _consejo_link_block(url: str, url_label: str) -> str:
    if not url or not url.startswith("http"):
        return ""
    label = url_label or "Saber más"
    return (
        f'<a href="{url}" target="_blank" class="card-link" '
        "style=\"color:var(--green)\" onclick=\"trackLink('consejo', this.href)\">"
        f"{label} <span class=\"arrow\">→</span></a>"
    )


def nextstep_content(edition: str) -> Optional[Dict]:
    """
    NextStep · Mejora continua: sección fija y la PRIMERA de la edición, pero su texto
    lo escribe IT a mano en nextstep/NN.json: {"titulo": "...", "texto": "<p>...</p>"}.
    El generador NUNCA lo redacta. Sin fichero (o con titulo/texto vacíos) devuelve None
    y la sección no se muestra.
    """
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nextstep", f"{edition}.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not data.get("titulo", "").strip() or not data.get("texto", "").strip():
        return None
    return {"titulo": data["titulo"].strip(), "texto": data["texto"].strip()}


def _ia_link_texto(fuente: str) -> str:
    """«Leer el artículo en The Hacker News»: el medio sale de 'Medio · Mes Año'."""
    medio = (fuente or "").split("·")[0].strip()
    return f"Leer el artículo en {medio}" if medio else "Leer el artículo"


def render_template(content: Dict, edition: str) -> str:
    """Lee web_template.html y sustituye todos los {{PLACEHOLDERS}} con el contenido generado."""
    content   = _normalize_quotes(content)  # comillas rectas → tipográficas antes de renderizar
    sanear_urls(content)                    # defensa final: ningún href que no sea http(s)
    pub       = publication_date()
    mes_upper = mes_label(pub).upper()
    year      = pub.year
    month     = pub.month

    template_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_template.html")
    with open(template_path, "r", encoding="utf-8") as f:
        html = f.read()

    # NextStep: texto de IT (nextstep/NN.json) o, si no hay, fuera la sección entera.
    nextstep = nextstep_content(edition)
    if nextstep:
        nextstep = _normalize_quotes(nextstep)
        html = html.replace("{{NEXTSTEP_TITULO}}", nextstep["titulo"])
        html = html.replace("{{NEXTSTEP_TEXTO}}", nextstep["texto"])
    else:
        html, n = re.subn(r"[ \t]*<!-- NEXTSTEP:INICIO.*?<!-- NEXTSTEP:FIN -->\r?\n(\r?\n)?",
                          "", html, flags=re.S)
        if n != 1:
            raise ValueError("web_template.html: no se encontró el bloque NEXTSTEP:INICIO/FIN")

    # Imágenes Unsplash: las seis secciones con cabecera visual SIEMPRE llevan foto.
    # El orden importa: `_pick_photo_id` va reservando IDs, así que la primera
    # sección elige del pool completo de su tema y las siguientes evitan repetir.
    _USED_THIS_RUN.clear()
    ia_img_url      = _unsplash_url(content.get("ia_dia",    {}).get("imagen", "ai"),            2200, 400, edition)
    esto_img_url    = _unsplash_url(content.get("esto_paso", {}).get("imagen", "cybersecurity"), 1100, 360, edition)
    caso_img_url    = _unsplash_url(content.get("caso_real", {}).get("imagen", "hacker"),        1100, 360, edition)
    consejo_img_url = _unsplash_url(content.get("consejo",   {}).get("imagen", "code"),          1100, 360, edition)
    reto_img_url    = _unsplash_url(content.get("reto",      {}).get("imagen", "code"),          1100, 360, edition)
    priv_img_url    = _unsplash_url(content.get("privacidad", {}).get("imagen", "privacy"),       2200, 400, edition)

    # Radar (4 items fijos)
    radar = content.get("radar", [])
    for i in range(1, 5):
        item = radar[i - 1] if i - 1 < len(radar) else {}
        html = html.replace(f"{{{{RADAR_{i}_ORG}}}}", item.get("org", ""))
        html = html.replace(f"{{{{RADAR_{i}_TITULO}}}}", item.get("titulo", ""))
        html = html.replace(f"{{{{RADAR_{i}_URL}}}}", item.get("url", "#"))
        html = html.replace(f"{{{{RADAR_{i}_META}}}}", item.get("fecha", ""))

    # Recursos (3 items fijos: artículo, vídeo, quiz)
    enlaces = content.get("enlaces", [])
    for i in range(1, 4):
        e = enlaces[i - 1] if i - 1 < len(enlaces) else {}
        html = html.replace(f"{{{{RECURSOS_{i}_TITULO}}}}", e.get("titulo", ""))
        html = html.replace(f"{{{{RECURSOS_{i}_URL}}}}", e.get("url", "#"))
        html = html.replace(f"{{{{RECURSOS_{i}_DESC}}}}", e.get("descripcion", ""))
        html = html.replace(f"{{{{RECURSOS_{i}_FUENTE}}}}", e.get("fuente", ""))

    # Footer: lista de ediciones (pasadas publicadas + actual + 2 próximas)
    edition_int = int(edition)
    now_badge = (
        '<span style="display:inline-flex;align-items:center;gap:5px;margin-left:6px;'
        'background:rgba(250,60,15,0.15);border:1px solid rgba(250,60,15,0.4);'
        'padding:1px 7px;font-size:9px;letter-spacing:1.5px;color:var(--red);vertical-align:middle;">'
        '<span style="width:5px;height:5px;border-radius:50%;background:var(--red);'
        'display:inline-block;animation:pulse 1.5s ease-in-out infinite;"></span>NOW</span>'
    )
    # La columna NextGuide del footer es estática en web_template.html.
    # Cuando se publique una nueva guía, añadir el <li> correspondiente
    # directamente en web_template.html (y en todas las ediciones publicadas).
    footer_editions = ""
    # Ediciones pasadas ya publicadas (carpetas XX/ existentes) → enlaces reales
    base_dir = os.path.dirname(os.path.abspath(__file__))
    published_past = sorted(
        int(d) for d in os.listdir(base_dir)
        if re.fullmatch(r"\d{2}", d)
        and os.path.isdir(os.path.join(base_dir, d))
        and int(d) < edition_int
    )
    for ed_num in published_past:
        ed_str = f"{ed_num:02d}"
        ed_mes = _next_month_label(year, month, ed_num - edition_int)
        footer_editions += f'<li><a href="/{ed_str}/">#{ed_str} · {ed_mes}</a></li>\n'
    # Edición actual (NOW) + 2 próximas
    for delta in range(3):
        ed_num = edition_int + delta
        ed_str = f"{ed_num:02d}"
        ed_mes = _next_month_label(year, month, delta)
        if delta == 0:
            footer_editions += f'<li><a href="/{ed_str}/">#{ed_str} · {ed_mes}{now_badge}</a></li>\n'
        else:
            # Clase con override body.light (definida en web_template.html y en
            # editions-nav.js) — nunca color fijo inline, que no cambia de tema.
            footer_editions += (
                f'<li><span class="ed-foot-soon">→ #{ed_str} · próximamente</span></li>\n'
            )

    # Fuente blocks — se inyectan ANTES de que los placeholders de URL sean sustituidos,
    # usando los propios placeholders como anclajes de posición en el HTML.
    for anchor, block in [
        ('<a href="{{IA_URL}}"',      _fuente_block(content.get("ia_dia",    {}).get("fuente", ""))),
        ('<a href="{{NOTICIA_URL}}"', _fuente_block(content.get("esto_paso", {}).get("fuente", ""))),
        ('<a href="{{AMENAZA_URL}}"', "\n      ".join(b for b in (
            _fuente_block(content.get("caso_real", {}).get("fuente", "")),
            _cierre_it_block(content.get("caso_real", {}).get("cierre_it", ""))) if b)),
    ]:
        if block:
            html = html.replace(anchor, block + "\n      " + anchor)

    consejo_additions = []
    consejo_fuente_html = _fuente_block(content.get("consejo", {}).get("fuente", ""))
    consejo_link_html   = _consejo_link_block(
        content.get("consejo", {}).get("url", ""),
        content.get("consejo", {}).get("url_label", "")
    )
    if consejo_fuente_html:
        consejo_additions.append(consejo_fuente_html)
    if consejo_link_html:
        consejo_additions.append(consejo_link_html)
    if consejo_additions:
        html = html.replace(
            "{{CONSEJO_TEXTO}}</div>",
            "{{CONSEJO_TEXTO}}</div>\n      " + "\n      ".join(consejo_additions)
        )

    reto_fuente_html = _fuente_block(content.get("reto", {}).get("fuente", ""))
    if reto_fuente_html:
        html = html.replace(
            '<span data-i18n="reto-done">¿Lo has hecho ya? ✓</span>\n      </div>\n    </div>',
            '<span data-i18n="reto-done">¿Lo has hecho ya? ✓</span>\n      </div>\n      '
            + reto_fuente_html + "\n    </div>"
        )

    # Sustituciones simples
    replacements = {
        "{{EDICION_NUM}}":     edition,
        "{{EDICION_MES}}":     mes_upper,
        "{{EDICION_AÑO}}":     str(year),
        "{{INTRO_TEXTO}}":     content.get("intro", ""),
        "{{IA_IMG_URL}}":      ia_img_url,
        "{{IA_TITULO}}":       content.get("ia_dia",    {}).get("titulo", ""),
        "{{IA_TEXTO}}":        content.get("ia_dia",    {}).get("texto",  ""),
        "{{IA_URL}}":          content.get("ia_dia",    {}).get("url",    "#"),
        "{{IA_LINK_TEXTO}}":   _ia_link_texto(content.get("ia_dia", {}).get("fuente", "")),
        "{{NOTICIA_IMG_URL}}": esto_img_url,
        "{{NOTICIA_TITULO}}":  content.get("esto_paso", {}).get("titulo", ""),
        "{{NOTICIA_TEXTO}}":   content.get("esto_paso", {}).get("texto",  ""),
        "{{NOTICIA_URL}}":     content.get("esto_paso", {}).get("url",    "#"),
        "{{AMENAZA_IMG_URL}}": caso_img_url,
        "{{AMENAZA_TITULO}}":  content.get("caso_real", {}).get("titulo", ""),
        "{{AMENAZA_TEXTO}}":   content.get("caso_real", {}).get("texto",  ""),
        "{{AMENAZA_URL}}":     content.get("caso_real", {}).get("url",    "#"),
        "{{CONSEJO_IMG_URL}}": consejo_img_url,
        "{{CONSEJO_TITULO}}":  content.get("consejo",   {}).get("titulo", ""),
        "{{CONSEJO_TEXTO}}":   content.get("consejo",   {}).get("texto",  ""),
        "{{RETO_IMG_URL}}":    reto_img_url,
        "{{RETO_TITULO}}":     content.get("reto",      {}).get("titulo", ""),
        "{{RETO_TEXTO}}":      content.get("reto",      {}).get("texto",  ""),
        "{{PRIV_IMG_URL}}":    priv_img_url,
        "{{PRIV_TITULO}}":     content.get("privacidad", {}).get("titulo", ""),
        "{{PRIV_TEXTO}}":      content.get("privacidad", {}).get("texto",  ""),
        "{{FOOTER_EDICIONES}}": footer_editions,
    }

    for placeholder, value in replacements.items():
        html = html.replace(placeholder, str(value))

    return html


def generate(articles: List[Dict], warnings: List[str] = None) -> tuple:
    """Función principal: devuelve (web_html, content) para web y email."""
    content = select_and_draft(articles, warnings=warnings)
    pendientes = []   # problemas que siguen tras regenerar: van al correo de revisión

    issues = verify_content(content, EDITION_NUMBER, articles)
    if issues:
        print(f"\n  ⚠️  {len(issues)} issue(s) editorial(es) detectado(s):")
        for issue in issues:
            print(f"     • {issue}")
        print("  ↩️  Regenerando con correcciones...\n")
        content = select_and_draft(articles, warnings=warnings)
        issues_retry = verify_content(content, EDITION_NUMBER, articles)
        if issues_retry:
            print(f"  ⚠️  Tras reintento quedan {len(issues_retry)} issue(s) — continuando con advertencia")
            for issue in issues_retry:
                print(f"     • {issue}")
            pendientes = [f"Sin resolver tras regenerar: {issue}" for issue in issues_retry]
    else:
        print("  ✅ Verificación editorial: OK")

    # Avisos para la revisión: no regeneran ni abortan; van al log y al correo de borrador.
    pendientes = sanear_urls(content) + pendientes
    print("  🔗 Comprobando enlaces y criterios de comunicación...")
    try:
        avisos = review_warnings(content)
    except Exception as e:  # noqa: BLE001: los avisos nunca abortan la generación
        avisos = [f"No se pudieron comprobar los enlaces ni los criterios ({type(e).__name__}: {e}); "
                  "revísalos a mano"]
    avisos = pendientes + avisos
    print("  🔎 Verificando cada dato contra el artículo enlazado...")
    try:
        from verificador import verificar_fuentes
        avisos.extend(verificar_fuentes(content))
    except Exception as e:  # noqa: BLE001: la verificación nunca aborta la generación
        avisos.append("Fidelidad: no se pudo verificar el contenido contra las fuentes "
                      f"({type(e).__name__}); lee cada artículo antes de aprobar")
    for fuente in FUENTES_SIN_ARTICULOS:
        avisos.append(f"Fuente sin artículos en esta generación. {fuente}")
    nextstep = nextstep_content(EDITION_NUMBER)
    if nextstep is None:
        avisos.append(f"NextStep sin texto (falta nextstep/{EDITION_NUMBER}.json): la sección no se muestra")
    else:
        for _, texto in _textos(nextstep):
            m = _RE_VOSOTROS.search(texto)
            if m:
                avisos.append(f"Tratamiento: «{m.group(0)}» en NextStep (la edición va en «tú»)")
    if avisos:
        print(f"  ⚠️  {len(avisos)} aviso(s) para la revisión:")
        for aviso in avisos:
            print(f"     • {aviso}")
    content["avisos_revision"] = avisos

    html = render_template(content, EDITION_NUMBER)
    return html, content


if __name__ == "__main__":
    from scraper import fetch_articles, validate_freshness
    print("\n📰 Obteniendo artículos...\n")
    arts = fetch_articles()
    freshness = validate_freshness(arts)
    print("\n✍️  Generando NextTech...\n")
    web_html, content = generate(arts, warnings=freshness["warnings"])
    with open("preview.html", "w", encoding="utf-8") as f:
        f.write(web_html)
    print("\n✅ Preview guardado en preview.html")
