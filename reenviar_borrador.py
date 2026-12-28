"""
reenviar_borrador.py — NextTech
Vuelve a enviar el borrador de revisión de una edición YA generada, leyendo su
contenido de NN/index.html. No llama a Claude ni regenera nada: sirve para
revisar por correo los cambios hechos a mano después de generar.

Va SOLO a REVIEWER_EMAIL, con el mismo correo que usa la generación
(mailer.send_draft). No aprueba ni publica.

Uso (desde reenviar-borrador.yml):
    EDITION_NUMBER=08 python reenviar_borrador.py
Variables opcionales:
    NOTA        texto libre que aparece como primer aviso del correo
    SOLO_HTML   ruta donde escribir el correo en lugar de enviarlo (pruebas)
"""
import io
import json
import os
import re
import sys


def leer_contenido(ruta: str, avisos: list) -> dict:
    h = io.open(ruta, encoding="utf-8").read()
    es = json.JSONDecoder().raw_decode(h[h.index("{", h.index("const I18N =")):])[0]["es"]

    def url(clave: str) -> str:
        m = re.search(r'<a href="([^"]+)"[^>]*trackLink\(\'%s\'' % clave, h)
        if not m:
            raise SystemExit(f"::error::No encuentro el enlace '{clave}' en {ruta}")
        return m.group(1)

    radar = []
    for n, m in enumerate(re.finditer(r'<a href="([^"]+)"[^>]*class="radar-grid-item".*?</a>', h, re.S), 1):
        bloque = m.group(0)
        radar.append({
            "titulo": es[f"radar-{n}-headline"],
            "org": re.search(r'class="radar-org">(.*?)<', bloque).group(1),
            "url": m.group(1),
            "fecha": re.search(r'class="radar-meta">(.*?)<', bloque).group(1),
        })
    enlaces = []
    for n, m in enumerate(re.finditer(r'<a href="([^"]+)" class="link-card (lc-\w+)', h), 1):
        tipo = {"lc-news": "guia" if es.get(f"link-{n}-label", "").lower().startswith("gu") else "articulo",
                "lc-video": "video", "lc-quiz": "quiz"}.get(m.group(2), "articulo")
        enlaces.append({"tipo": tipo, "titulo": es[f"link-{n}-title"], "descripcion": es[f"link-{n}-desc"],
                        "url": m.group(1), "fuente": es[f"link-{n}-source"]})
    if len(radar) != 4 or len(enlaces) != 3:
        raise SystemExit(f"::error::Esperaba 4 piezas de radar y 3 recursos; hay {len(radar)} y {len(enlaces)}")
    return {
        "intro": es["intro"],
        "ia_dia": {"titulo": es["ia-title"], "texto": es["ia-text"], "url": url("ia_dia")},
        "esto_paso": {"titulo": es["esto-title"], "texto": es["esto-text"], "url": url("esto_paso")},
        "caso_real": {"titulo": es["caso-title"], "texto": es["caso-text"], "url": url("caso_mes"),
                      "cierre_it": es.get("caso-cierre", "")},
        "consejo": {"titulo": es["consejo-title"], "texto": es["consejo-text"]},
        "reto": {"titulo": es["reto-title"], "texto": es["reto-text"]},
        "radar": radar,
        "enlaces": enlaces,
        "avisos_revision": avisos,
    }


if __name__ == "__main__":
    ed = os.environ.get("EDITION_NUMBER", "").strip()
    if not re.fullmatch(r"\d{2}", ed):
        raise SystemExit("::error::EDITION_NUMBER debe ser NN (dos dígitos)")
    if not os.path.isfile(f"{ed}/index.html"):
        raise SystemExit(f"::error::No existe {ed}/index.html: esa edición no está generada")

    # Mes de la cabecera = mes de publicación de la edición (con su fecha excepcional, si la tiene).
    from portada_estado import fecha_publicacion, fechas_excepcionales
    with open("published.json", encoding="utf-8") as f:
        os.environ["PUBLICATION_DATE"] = fecha_publicacion(int(ed), fechas_excepcionales(json.load(f))).isoformat()

    avisos = ["Reenvío del borrador: recoge los cambios hechos a mano después de generar y sustituye a los anteriores.",
              "El reto interactivo Pon a prueba tu ojo solo se ve en la versión web."]
    nota = " ".join(os.environ.get("NOTA", "").split())[:300]
    if nota:
        avisos.insert(0, nota)
    contenido = leer_contenido(f"{ed}/index.html", avisos)

    if os.environ.get("SOLO_HTML"):
        from mailer import build_email_html, WEB_URL
        io.open(os.environ["SOLO_HTML"], "w", encoding="utf-8").write(build_email_html(contenido, ed, WEB_URL, "prueba local"))
        print("HTML escrito, sin enviar")
    else:
        from mailer import send_draft
        sys.exit(0 if send_draft(contenido) else 1)
