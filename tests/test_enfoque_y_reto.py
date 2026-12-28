"""
Pruebas de la PR del enfoque editorial y del reto interactivo. No llaman a la
red ni a Claude: los clientes son dobles de prueba.

    python -m unittest discover -s tests -v
"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("ANTHROPIC_API_KEY", "prueba")
os.environ.setdefault("EDITION_NUMBER", "09")
os.environ.setdefault("PUBLICATION_DATE", "2027-02-03")

import generator  # noqa: E402
import reto  # noqa: E402
import scraper  # noqa: E402
import translator  # noqa: E402
import verificador  # noqa: E402


class ClienteFalso:
    """Imita anthropic.Anthropic().messages.create devolviendo respuestas preparadas."""
    def __init__(self, *respuestas):
        self.respuestas, self.prompts = list(respuestas), []
        self.messages = self

    def create(self, **kw):
        self.prompts.append(kw["messages"][0]["content"])
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        texto = r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)
        return type("Msg", (), {"content": [type("B", (), {"text": texto})()]})()


def contenido():
    art = lambda n: f"https://medio.example/articulo-{n}"  # noqa: E731
    return {
        "intro": "Cada mes, NextTech llega con la actualidad en inteligencia artificial (IA). En esta edición #09, Febrero 2027: tres temas. Somos Nexters.",
        "ia_dia": {"titulo": "Una herramienta de IA que resume reuniones", "texto": "Texto.", "url": art(1), "tono": "util", "fuente": "Medio · Enero 2027"},
        "esto_paso": {"titulo": "Una operación policial recupera dinero", "texto": "Texto.", "url": art(2), "tono": "positivo", "fuente": "Medio · Enero 2027"},
        "caso_real": {"titulo": "Un servicio confirma un acceso no autorizado", "texto": "Qué ha pasado. Qué hacer si usas el servicio: cambia la contraseña.",
                      "cierre_it": "Nuestro consejo: usa solo herramientas aprobadas.", "url": art(3), "tono": "alerta", "fuente": "Medio · Enero 2027"},
        "consejo": {"titulo": "Consejo", "texto": "Una frase.", "url": "", "fuente": ""},
        "reto": {"titulo": "Reto", "texto": "Una frase.", "fuente": "Departamento IT LOGNEXT · Febrero 2027"},
        "privacidad": {"titulo": "Práctica nueva de prueba", "texto": "<p>Texto.</p>"},
        "radar": [{"titulo": f"Titular {n}", "org": "Medio", "url": art(3 + n), "fecha": "1 de enero de 2027", "tono": "positivo"} for n in (1, 2, 3, 4)],
        "enlaces": [{"tipo": "guia", "titulo": f"Guía {n}", "descripcion": "Desc.", "url": art(7 + n), "fuente": "INCIBE"} for n in (1, 2, 3)],
    }


ARTICULOS = [{"url": f"https://medio.example/articulo-{n}", "source": "Medio"} for n in range(1, 11)]


class Enfoque(unittest.TestCase):
    def test_contenido_correcto_no_da_avisos_ni_issues(self):
        c = contenido()
        self.assertEqual(generator.avisos_enfoque(c), [])
        self.assertEqual(generator.verify_content(c, "09", ARTICULOS), [])

    def test_url_inventada_bloquea(self):
        c = contenido()
        c["enlaces"][1]["url"] = "https://www.youtube.com/watch?v=inventado"
        self.assertTrue(any("inventada" in i for i in generator.verify_content(c, "09", ARTICULOS)))

    def test_url_con_parametros_de_seguimiento_se_acepta(self):
        c = contenido()
        c["ia_dia"]["url"] += "/?utm_source=rss"
        self.assertEqual(generator.verify_content(c, "09", ARTICULOS), [])

    def test_esto_paso_ya_no_exige_cifra(self):
        self.assertFalse(any("numérico" in i for i in generator.verify_content(contenido(), "09", ARTICULOS)))

    def test_alerta_fuera_de_la_amenaza_bloquea(self):
        c = contenido()
        c["ia_dia"]["tono"] = "alerta"
        c["radar"][0]["tono"] = "alerta"
        issues = generator.verify_content(c, "09", ARTICULOS)
        self.assertTrue(any("ia_dia marcada como alerta" in i for i in issues))
        self.assertTrue(any("radar con 1" in i for i in issues))

    def test_menos_de_dos_tercios_avisa(self):
        c = contenido()
        for r in c["radar"][:3]:
            r["tono"] = "alerta"
        avisos = generator.avisos_enfoque(c)
        self.assertTrue(any("4 piezas de alerta" in a for a in avisos))
        self.assertTrue(any("solo 3 de 7" in a for a in avisos))

    def test_titular_alarmista_alerta_sin_que_hacer_comillas_y_miercoles(self):
        c = contenido()
        c["esto_paso"]["titulo"] = "Pánico en la red: nadie está a salvo"
        c["caso_real"].update(texto="Ha ocurrido un acceso no autorizado.", cierre_it="")
        c["consejo"]["texto"] = "Pulsa en «Compartir»."
        c["intro"] = "Cada primer miércoles de mes llega NextTech. En esta edición #09."
        avisos = " | ".join(generator.avisos_enfoque(c))
        for esperado in ("alarmista", "no dice qué hacer", "Comillas angulares en texto", "primer miércoles"):
            self.assertIn(esperado, avisos)

    def test_prompt_recoge_el_enfoque(self):
        cliente = ClienteFalso(contenido())
        real = generator.anthropic.Anthropic
        generator.anthropic.Anthropic = lambda **kw: cliente
        try:
            generator.select_and_draft([dict(a, category="guia", enfoque="util", title="T", date="01/01/2027", summary="S") for a in ARTICULOS])
        finally:
            generator.anthropic.Anthropic = real
        p = cliente.prompts[0]
        for esperado in ("ENFOQUE EDITORIAL", "Como máximo UNA pieza de alerta", "Sin comillas angulares", "ENFOQUE: util",
                         'recursos de tipo "guia"', "NO menciones el día de publicación", "Microsoft 365"):
            self.assertIn(esperado, p)
        for retirado in ("dato numérico", "1 vídeo", "noticia más impactante"):
            self.assertNotIn(retirado, p)


class Seguridad(unittest.TestCase):
    def test_urls_que_no_son_http_se_descartan(self):
        c = contenido()
        c["radar"][0]["url"] = "javascript:alert(1)"
        c["enlaces"][0]["url"] = 'https://medio.example/a" onclick="x'
        c["ia_dia"]["url"] = "  https://medio.example/articulo-1  "
        avisos = generator.sanear_urls(c)
        self.assertEqual(len(avisos), 2)
        self.assertEqual((c["radar"][0]["url"], c["enlaces"][0]["url"]), ("", ""))
        self.assertEqual(c["ia_dia"]["url"], "https://medio.example/articulo-1")

    def test_render_no_deja_pasar_esquemas_ni_html_en_el_cierre(self):
        c = contenido()
        c["radar"][1]["url"] = "javascript:alert(1)"
        c["caso_real"]["cierre_it"] = "Nuestro consejo: <img src=x onerror=alert(1)> cuidado."
        html = generator.render_template(c, "09")
        self.assertNotIn("javascript:alert", html)
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;img src=x", html)

    def test_cierre_escapado_en_el_correo(self):
        os.environ.setdefault("MS_TENANT_ID", "x")
        import mailer
        t = mailer._caso_texto({"texto": "Texto.", "cierre_it": "Nuestro consejo: <b>x</b>"})
        self.assertIn("<strong>Nuestro consejo: <b>x</b></strong>", t)
        c = contenido()
        c["ia_dia"].update(titulo='Hola <a href="https://malo.example">pulsa</a>', url="javascript:alert(1)",
                           texto="<p>Uno & dos</p><img src=x onerror=y><strong onclick=z>no</strong>")
        c["radar"][0].update(titulo="<script>x</script>", url='https://medio.example/a" x="')
        correo = mailer.build_email_html(c, "09", "https://nexttech.example/09/", "prueba")
        # Lo no permitido queda como texto inerte; lo permitido pierde sus atributos.
        self.assertEqual(mailer._texto_seguro('<ol style="margin:0">a</ol><strong onclick=z>b</strong>'), "<ol>a</ol><strong>b</strong>")
        for malo in ("<a href=\"https://malo", "javascript:", "<img", "<script>x", "onclick", 'x=""'):
            self.assertFalse(malo in correo, malo)
        self.assertTrue("<p>Uno &amp; dos</p>" in correo)

    def test_i18n_no_puede_cerrar_el_script(self):
        c = contenido()
        c["consejo"]["texto"] = "Una frase.</script><script>alert(1)</script><!-- x"
        html = generator.render_template(c, "09")
        claves = translator.extract_strings(html)
        salida = translator.inject_i18n(html, {"es": claves, "en": claves, "fr": claves})
        bloque = salida[salida.index("const I18N ="):]
        bloque = bloque[:bloque.index("};") + 1]
        self.assertNotIn("</script>", bloque)
        self.assertNotIn("<!--", bloque)
        leido = json.JSONDecoder().raw_decode(bloque[bloque.index("{"):])[0]
        self.assertEqual(leido["es"], claves)


class Reparto(unittest.TestCase):
    def test_intercala_las_fuentes(self):
        arts = [{"source": s, "n": i} for s in ("A", "B", "C") for i in range(3)]
        orden = [a["source"] for a in scraper.repartir_por_fuente(arts)]
        self.assertEqual(orden, ["A", "B", "C"] * 3)
        desiguales = [{"source": "A"}] * 5 + [{"source": "B"}]
        self.assertEqual([a["source"] for a in scraper.repartir_por_fuente(desiguales)][:2], ["A", "B"])
        self.assertEqual(len(scraper.repartir_por_fuente(desiguales)), 6)


class Plantilla(unittest.TestCase):
    def test_render_con_reto_guias_y_cierre(self):
        html = generator.render_template(contenido(), "09")
        self.assertNotIn("{{", html)
        self.assertIn('data-src="/retos/09.json"', html)
        self.assertIn("/assets/reto/v1/reto.js", html)
        self.assertIn("<title>NextTech #09 · LOGNEXT</title>", html)
        self.assertEqual(html.count('class="link-card lc-news"'), 3)
        self.assertIn('data-i18n="caso-cierre"', html)
        self.assertLess(html.index("Medio · Enero 2027</div>\n      <div class=\"card-text\" data-i18n=\"caso-cierre\""), html.index("trackLink('caso_mes'"))
        for prohibido in ("APPS_SCRIPT_ID", "answerPhishing", "script.google.com", "lc-video", "lc-quiz"):
            self.assertNotIn(prohibido, html.split("<style>")[0] + html.split("</style>")[-1])
        visible = html[html.index("<body"):html.index("<script", html.index("<body"))]
        import re
        self.assertNotRegex(re.sub(r"<!--.*?-->", "", visible, flags=re.S), "[«»—]")

    def test_sin_cierre_no_hay_bloque(self):
        c = contenido()
        c["caso_real"]["cierre_it"] = ""
        self.assertNotIn("caso-cierre", generator.render_template(c, "09"))

    def test_traductor_ve_las_claves_nuevas(self):
        claves = translator.extract_strings(generator.render_template(contenido(), "09"))
        for k in ("caso-cierre", "phishing-title", "link-3-label", "intro"):
            self.assertIn(k, claves)
        for k in ("phishing-question", "phishing-btn-yes"):
            self.assertNotIn(k, claves)


class Tipografia(unittest.TestCase):
    def test_sin_angulares_en_ningun_idioma(self):
        self.assertEqual(translator._tipografia("Cliquez sur «\u202fPartagé\u202f» : c'est tout", "fr"), "Cliquez sur “Partagé”\u202f: c’est tout")
        self.assertEqual(translator._tipografia('<a href="x?a=«b»">«Shared»</a>', "en"), '<a href="x?a=«b»">“Shared”</a>')


class Reto(unittest.TestCase):
    def setUp(self):
        self.d08 = json.loads((RAIZ / "retos" / "08.json").read_text(encoding="utf-8"))
        self.tmp = tempfile.TemporaryDirectory()
        self._rutas = (reto.DIR_RETOS, reto.DIR_BANCO, reto.RUTA_HISTORICO)
        t = Path(self.tmp.name)
        (t / "banco").mkdir()
        for f in (RAIZ / "retos" / "banco").glob("*.json"):
            (t / "banco" / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
        (t / "historico.json").write_text((RAIZ / "retos" / "historico.json").read_text(encoding="utf-8"), encoding="utf-8")
        reto.DIR_RETOS, reto.DIR_BANCO, reto.RUTA_HISTORICO = str(t), str(t / "banco"), str(t / "historico.json")

    def tearDown(self):
        reto.DIR_RETOS, reto.DIR_BANCO, reto.RUTA_HISTORICO = self._rutas
        self.tmp.cleanup()

    def nuevo(self):
        """Respuesta válida del modelo: la 08 con otros ids (solo español)."""
        d = copy.deepcopy(self.d08)
        for s in d["situaciones"]:
            d["textos"]["es"][s["id"] + "-b"] = d["textos"]["es"].pop(s["id"])
            s["id"] += "-b"
        return {"situaciones": d["situaciones"], "textos": {"es": d["textos"]["es"]}}

    def test_publicados_y_banco_son_validos(self):
        self.assertEqual(reto.validar(self.d08, reto.IDIOMAS), [])
        for f in (RAIZ / "retos" / "banco").glob("*.json"):
            self.assertEqual(reto.validar(json.loads(f.read_text(encoding="utf-8")), reto.IDIOMAS), [], f.name)

    def test_rechaza_direcciones_reales_y_estilo(self):
        casos = {
            "dirección web": lambda t: t["bloques"]["p1"].__setitem__("texto", "Entra en https://firma.example/x"),
            "no termina en .example": lambda t: t["bloques"]["de"].__setitem__("sub", "rrhh@firma-documentos.com"),
            "parece un dominio real": lambda t: t.__setitem__("contexto", "Tu dominio es empresa.es y llega esto."),
            "comillas angulares": lambda t: t.__setitem__("titulo", "Un QR de «RR. HH.»"),
            "vosotros": lambda t: t.__setitem__("pista", "Fijaos y os daréis cuenta."),
            "raya": lambda t: t.__setitem__("pista", "Mira el remitente — y el plazo."),
        }
        for esperado, cambio in casos.items():
            d = copy.deepcopy(self.d08)
            cambio(d["textos"]["es"]["qr-rrhh"])
            self.assertTrue(any(esperado in e for e in reto.validar(d, ("es",))), esperado)

    def test_rechaza_esquema_que_el_motor_no_pinta(self):
        d = copy.deepcopy(self.d08)
        d["situaciones"][0]["bloques"][3]["tipo"] = "enlace"
        d["situaciones"][0]["correcta"] = "d"
        d["situaciones"][3]["tipo"] = "fraude"
        errores = " | ".join(reto.validar(d, ("es",)))
        for esperado in ("desconocido", "a, b o c", "situación fiable"):
            self.assertIn(esperado, errores)

    def test_generado_valido_se_guarda_y_se_anota(self):
        cliente = ClienteFalso(self.nuevo())
        ruta, avisos = reto.preparar("09", cliente)
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        self.assertEqual((datos["edicion"], datos["motor"], list(datos["textos"])), ("09", "v1", ["es"]))
        self.assertIn("generadas por IA", avisos[0])
        self.assertEqual(reto.leer_historico()[-1]["origen"], "generado")
        self.assertIn("#08: correo, fraude: Un código QR de Recursos Humanos", cliente.prompts[0])

    def test_reintenta_con_los_errores_y_luego_acepta(self):
        malo = self.nuevo()
        malo["textos"]["es"]["qr-rrhh-b"]["bloques"]["p1"]["texto"] = "Visita www.firma.example"
        cliente = ClienteFalso(malo, self.nuevo())
        ruta, _ = reto.preparar("09", cliente)
        self.assertTrue(ruta)
        self.assertIn("no pasó la validación", cliente.prompts[1])
        self.assertIn("dirección web", cliente.prompts[1])

    def test_repetir_ids_publicados_no_vale_y_cae_al_banco(self):
        repetido = {"situaciones": self.d08["situaciones"], "textos": {"es": self.d08["textos"]["es"]}}
        ruta, avisos = reto.preparar("09", ClienteFalso(repetido, repetido))
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        self.assertEqual(datos["banco"], "reserva-01.json")
        self.assertEqual(sorted(datos["textos"]), ["en", "es", "fr"])
        self.assertIn("se ha usado el de reserva", avisos[0])
        self.assertEqual(reto.leer_historico()[-1]["banco"], "reserva-01.json")

    def test_sin_respuesta_usa_el_banco_y_el_banco_no_se_repite(self):
        ruta, _ = reto.preparar("09", ClienteFalso(TimeoutError(), TimeoutError()))
        self.assertTrue(ruta)
        ruta2, avisos2 = reto.preparar("10", ClienteFalso("no es json", "tampoco"))
        self.assertIsNone(ruta2)
        self.assertIn("banco de reserva está agotado", avisos2[0])

    def test_no_pisa_un_reto_existente(self):
        Path(reto.DIR_RETOS, "09.json").write_text("{}", encoding="utf-8")
        ruta, avisos = reto.preparar("09", ClienteFalso())
        self.assertIn("ya existía", avisos[0])
        self.assertEqual(Path(ruta).read_text(encoding="utf-8"), "{}")

    def test_traduccion_del_reto(self):
        ruta, _ = reto.preparar("09", ClienteFalso(self.nuevo()))
        es = json.loads(Path(ruta).read_text(encoding="utf-8"))["textos"]["es"]
        plano = dict(translator._aplanar(es))
        self.assertEqual(translator._desaplanar(plano), es)
        self.assertIn("qr-rrhh-b.titulo-title", plano)

        class Traductor(ClienteFalso):
            def create(self, **kw):
                entrada = json.loads(kw["messages"][0]["content"].split("Input JSON:\n", 1)[1])
                self.vistas = entrada
                fr = "French" in kw["messages"][0]["content"]
                mal = {k: (v + " «mal»" if fr else v) for k, v in entrada.items()}
                return type("Msg", (), {"content": [type("B", (), {"text": json.dumps(mal, ensure_ascii=False)})()]})()
        t = Traductor()
        idiomas = translator.traducir_reto(Path(ruta), t)
        self.assertNotIn("rrhh@firma-documentos.example", t.vistas.values())   # las direcciones no viajan
        self.assertEqual(idiomas, ["en", "es", "fr"])                           # « » pasan a curvas y valida
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        self.assertEqual(datos["textos"]["en"]["qr-rrhh-b"]["bloques"]["de"]["sub"], "rrhh@firma-documentos.example")
        self.assertEqual(reto.validar(datos, ("es", "en")), [])


class Verificador(unittest.TestCase):
    def setUp(self):
        self._texto = verificador.texto_del_articulo

    def tearDown(self):
        verificador.texto_del_articulo = self._texto

    def test_avisos_de_fidelidad(self):
        verificador.texto_del_articulo = lambda url: None if url.endswith("-2") else "Texto completo del artículo. " * 60
        cliente = ClienteFalso({"ia_dia": [], "caso_real": [{"afirmacion": "avisó la semana del 22", "problema": "El artículo dice el 24 de diciembre."}]})
        avisos = verificador.verificar_fuentes(contenido(), cliente)
        self.assertEqual(len(avisos), 2)
        self.assertIn("Esto pasó queda SIN verificar", avisos[0])
        self.assertIn("Amenaza del mes: “avisó la semana del 22”. El artículo dice el 24", avisos[1])
        self.assertIn("ARTÍCULO FUENTE (https://medio.example/articulo-3)", cliente.prompts[0])
        self.assertNotIn("PIEZA esto_paso", cliente.prompts[0])

    def test_un_fallo_del_modelo_no_aborta(self):
        verificador.texto_del_articulo = lambda url: "Texto completo del artículo. " * 60
        avisos = verificador.verificar_fuentes(contenido(), ClienteFalso(TimeoutError()))
        self.assertEqual(len(avisos), 1)
        self.assertIn("no se pudo verificar", avisos[0])


if __name__ == "__main__":
    unittest.main()
