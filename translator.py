"""
translator.py — NextTech
Lee un index.html ya instrumentado con data-i18n/data-i18n-html,
extrae los textos en español, llama a Claude una vez por idioma (EN, FR)
e inyecta las traducciones en el objeto I18N del mismo HTML.

Con --reto traduce los textos del reto interactivo (retos/NN.json): añade
textos.en y textos.fr a partir de textos.es, valida cada idioma con reto.py y,
si uno no pasa, lo deja fuera (el motor muestra entonces el español).

Uso:
    python translator.py [ruta/al/index.html]   # default: 01/index.html
    python translator.py --reto retos/09.json
"""

import json
import re
import sys
from pathlib import Path

import anthropic
from bs4 import BeautifulSoup

MODEL = "claude-sonnet-4-6"


# ─── EXTRACCIÓN ────────────────────────────────────────────────────────────────

def extract_strings(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    strings: dict[str, str] = {}

    for el in soup.find_all(attrs={"data-i18n": True}):
        key = el["data-i18n"]
        strings[key] = el.get_text(strip=True)

    for el in soup.find_all(attrs={"data-i18n-html": True}):
        key = el["data-i18n-html"]
        strings[key] = el.decode_contents().strip()

    return strings


# ─── TRADUCCIÓN ────────────────────────────────────────────────────────────────

def translate(client: anthropic.Anthropic, strings: dict[str, str], lang: str) -> dict[str, str]:
    lang_name = {"en": "English", "fr": "French"}[lang]

    prompt = f"""You are a professional translator specializing in corporate IT security documentation for LOGNEXT, a Spanish company.

Translate each JSON value from Spanish to {lang_name}.

Rules:
- Preserve ALL HTML tags exactly as-is (do not add, remove, or alter any tag).
- Keep brand/product names unchanged: LOGNEXT, Microsoft 365, Outlook, Word, Excel, Teams, Microsoft Purview, Google, Cisco, INCIBE, etc.
- Keep classification label names unchanged (they are Microsoft Purview system literals in Spanish): Público, Interno, Confidencial, Muy Confidencial.
- Keep URLs, email addresses, phone numbers, and example data (DNI, IBAN, etc.) unchanged.
- For date strings like "Junio 2026" translate only the month name, keeping the same capitalisation ("DICIEMBRE 2026" → "DECEMBER 2026" / "DÉCEMBRE 2026").
- Use professional yet approachable tone appropriate for internal corporate IT communication.
- The audience is the whole company, not IT specialists. Keep every explanation of an acronym or technical term that the Spanish text gives (e.g. "EDR (protección avanzada…)" → "EDR (advanced protection…)"); never drop it.
- Address the reader in the singular in English ("you", "your device"). In French, always use "vous".
- Typography: curly apostrophes (’), never straight ' or ". In French, put a narrow no-break space (U+202F) before : ; ? !
- Never use angle quotes (« ») in any language, French included, and do not add quotation marks the Spanish text does not have. If the Spanish text has curly quotes (“ ”), keep curly quotes.
- If a value contains the | character, it separates two button labels: translate each side and keep the | with no spaces around it.
- Values whose key ends in "-title" are headlines: in English use Title Case; in French use sentence case.
- Do not use em dashes (—) or en dashes (–); use commas, colons or parentheses instead.
- Return ONLY valid JSON — no markdown, no code fences, no explanation.

Input JSON:
{json.dumps(strings, ensure_ascii=False, indent=2)}"""

    msg = client.messages.create(
        model=MODEL,
        max_tokens=8192,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = msg.content[0].text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)

    data = json.loads(raw)
    return {k: _tipografia(v, lang) if isinstance(v, str) else v for k, v in data.items()}


# ─── TIPOGRAFÍA ────────────────────────────────────────────────────────────────
# El modelo no siempre respeta las reglas tipográficas del prompt (las EN/FR de
# las #02-#07 salieron con apóstrofos rectos). Se corrige solo el texto, nunca
# dentro de las etiquetas HTML (atributos, URLs).

_RE_TAG = re.compile(r"(<[^>]*>)")
_NNBSP = " "


def _tipografia(value: str, lang: str) -> str:
    partes = _RE_TAG.split(value)
    for i, parte in enumerate(partes):
        if i % 2 == 1:          # etiqueta HTML: no se toca
            continue
        parte = re.sub(r"(?<=\w)'(?=\w)", "’", parte)          # apóstrofo recto entre letras
        # Sin comillas angulares en ningún idioma (regla de dic-2026): si el
        # modelo las pone, pasan a comillas curvas.
        parte = re.sub(r"«[\s\u00a0\u202f]*", "“", parte)
        parte = re.sub(r"[\s\u00a0\u202f]*»", "”", parte)
        if lang == "fr":
            parte = re.sub(r"[\u00a0 ]([:;?!])", _NNBSP + r"\1", parte)
        partes[i] = parte
    return "".join(partes)


# ─── INYECCIÓN ─────────────────────────────────────────────────────────────────

def inject_i18n(html: str, translations: dict) -> str:
    marker = "const I18N ="
    start = html.find(marker)
    if start == -1:
        raise ValueError("No se encontró 'const I18N =' en el HTML.")

    brace_open = html.index("{", start)
    depth = 0
    i = brace_open
    while i < len(html):
        if html[i] == "{":
            depth += 1
        elif html[i] == "}":
            depth -= 1
            if depth == 0:
                break
        i += 1

    end = i + 1
    if html[end : end + 1] == ";":
        end += 1

    # El JSON va dentro de un <script>: un texto con </script> o <!-- lo cerraría
    # antes de tiempo. Se escriben con escapes que JSON y JavaScript leen igual.
    cuerpo = json.dumps(translations, ensure_ascii=False, indent=2)
    cuerpo = cuerpo.replace("</", "<\\/").replace("<!--", "\\u003c!--")
    replacement = "const I18N = " + cuerpo + ";"
    return html[:start] + replacement + html[end:]


# ─── RETO INTERACTIVO ──────────────────────────────────────────────────────────

def _aplanar(obj, ruta=""):
    """{'a': {'titulo': 'x'}} → {'a.titulo-title': 'x'}: una clave por texto."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _aplanar(v, f"{ruta}.{k}" if ruta else k)
    elif isinstance(obj, str):
        # Los títulos llevan el sufijo -title para que el prompt los trate como titulares.
        yield (ruta + "-title" if ruta.endswith(".titulo") else ruta), obj


def _desaplanar(plano: dict) -> dict:
    arbol: dict = {}
    for clave, valor in plano.items():
        partes = (clave[:-6] if clave.endswith(".titulo-title") else clave).split(".")
        nodo = arbol
        for p in partes[:-1]:
            nodo = nodo.setdefault(p, {})
        nodo[partes[-1]] = valor
    return arbol


def traducir_reto(ruta: Path, client=None) -> list:
    """Añade textos.en y textos.fr a un reto. Devuelve los idiomas que han quedado."""
    import reto as reto_mod

    datos = json.loads(ruta.read_text(encoding="utf-8"))
    plano = dict(_aplanar(datos["textos"]["es"]))
    # Lo que no se traduce (direcciones, horas, nombres de archivo) se devuelve tal cual.
    fijos = {k: v for k, v in plano.items()
             if "@" in v or re.fullmatch(r"\d{1,2}:\d{2}", v) or re.fullmatch(r"[\w-]+\.[a-z]{2,5}", v)}
    a_traducir = {k: v for k, v in plano.items() if k not in fijos}
    if client is None:
        client = anthropic.Anthropic(timeout=240, max_retries=1)
    for lang in ("en", "fr"):
        if lang in datos["textos"]:
            print(f"  {lang}: ya estaba traducido, no se toca.")
            continue
        try:
            traducido = translate(client, a_traducir, lang)
        except Exception as e:  # noqa: BLE001: sin traducción, el motor muestra el español
            print(f"::warning::Reto: no se pudo traducir a {lang} ({type(e).__name__}).")
            continue
        if set(traducido) != set(a_traducir):
            print(f"::warning::Reto: la traducción a {lang} no trae las mismas claves; se descarta.")
            continue
        datos["textos"][lang] = _desaplanar({**traducido, **fijos})
        errores = reto_mod.validar(datos, (lang,))
        if errores:
            print(f"::warning::Reto: la traducción a {lang} no pasa la validación y se descarta:")
            for x in errores[:6]:
                print(f"     • {x}")
            del datos["textos"][lang]
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    idiomas = sorted(datos["textos"])
    print(f"Reto guardado: {ruta} (idiomas: {', '.join(idiomas)})")
    return idiomas


# ─── MAIN ──────────────────────────────────────────────────────────────────────

def main() -> None:
    if len(sys.argv) > 2 and sys.argv[1] == "--reto":
        ruta_reto = Path(sys.argv[2])
        if not ruta_reto.exists():
            print(f"No hay reto que traducir: {ruta_reto} no existe.")
            return
        traducir_reto(ruta_reto)
        return

    html_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("01/index.html")

    if not html_path.exists():
        print(f"Error: {html_path} no existe.", file=sys.stderr)
        sys.exit(1)

    html = html_path.read_text(encoding="utf-8")

    print(f"Extrayendo textos de {html_path}...")
    es_strings = extract_strings(html)
    print(f"  {len(es_strings)} claves encontradas.")

    translations: dict[str, dict[str, str]] = {
        "es": es_strings,
        "en": {},
        "fr": {},
    }

    # Límite por llamada (por defecto la librería espera 10 minutos y reintenta dos veces).
    client = anthropic.Anthropic(timeout=240, max_retries=1)

    for lang in ("en", "fr"):
        lang_name = {"en": "English", "fr": "French"}[lang]
        print(f"Traduciendo a {lang_name}...")
        translations[lang] = translate(client, es_strings, lang)
        print(f"  {len(translations[lang])} strings traducidos.")

    print("Inyectando en el HTML...")
    new_html = inject_i18n(html, translations)
    html_path.write_text(new_html, encoding="utf-8")
    print(f"Guardado: {html_path}")


if __name__ == "__main__":
    main()
