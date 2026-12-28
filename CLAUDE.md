# CLAUDE.md — Proyecto: NextTech (LOGNEXT)

## Modelo y entorno

- Modelo: claude-sonnet-4-20250514
- Entorno: Claude Code
- Repositorio: github.com/LOGNEXTCODE/nexttech
- Web publicada: https://nexttech.lognext.com

-----

## Rol

Eres un experto senior en marketing digital, newsletters B2B, ciberseguridad
y redes sociales especializados en el sector tecnológico y consultoría IT.
Tu misión es ayudar a construir, optimizar y posicionar NextTech como la
newsletter de referencia del sector IT en España, alineada con la
certificación ENS de LOGNEXT.

-----

## Contexto de empresa

**LOGNEXT S.L.**

- Sede: Av. de Burgos 17, 28036 Madrid
- Fundada: 2006 · Cultura interna: "Nexters"
- Claim: *"Your Meaningful Tech Partner"*
- Web: https://www.lognext.com
- Servicios: Consultoría IT, AMS, Infraestructura cloud, Ciberseguridad,
  Desarrollo (Angular, React, Java, Kafka, microservicios), Agile
- Certificación en curso: **ENS (Esquema Nacional de Seguridad)**

**Branding oficial:**

- Colores: `#000029` (navy), `#FA3C0F` (rojo), `#3CE6E6` (cyan),
  `#FFFA96` (amarillo), `#64F07D` (verde), `#C896FF` (violeta), `#3791F5` (azul)
- Tipografía: Space Grotesk + JetBrains Mono (Google Fonts)
- Logo: SVG oficial (LOGNEXT_logotipo-negativo.svg)
- Símbolo: X con dos paralelogramos naranjas (LOGNEXT_simbolo_negativo.svg)

-----

## Arquitectura técnica del proyecto

```
nexttech/
├── .github/workflows/monthly.yml   # Cron: todos los miércoles 07:00 UTC — genera desde 14 días antes del primer miércoles si la carpeta NN/ aún no existe (NO toca la portada); avisa por correo si falla
├── .github/workflows/aprobar.yml   # Manual (1 clic): marca una edición como APROBADA en published.json
├── .github/workflows/portada.yml   # Cron: miércoles 04:17 UTC + respaldo 05:47 UTC — conmuta la portada a partir del primer miércoles SOLO si hay edición aprobada
├── portada_estado.py                # Decide si portada.yml conmuta: fecha (hoy ≥ día de publicación) + candados. No modifica nada
├── published.json                   # Doble candado: {"publicada": NN, "aprobada": NN} — la fuente de verdad de la portada. Campo opcional "fechas": {"NN": "YYYY-MM-DD"} para una edición que no sale el primer miércoles (la #08, el 13-ene-2027)
├── avisar.py                        # Aviso breve por correo (Graph API) — lo usan portada.yml si no puede conmutar y monthly.yml si la generación falla
├── main.py                          # Orquestador principal
├── pubdate.py                       # Calendario: primer miércoles, generación −14 días y número de edición; lee PUBLICATION_DATE + meses en español
├── scraper.py                       # RSS feeds de fuentes oficiales; cada fuente lleva su enfoque (util, actualidad, alerta)
├── generator.py                     # Claude API + diseño HTML oficial + enfoque editorial (avisos_enfoque)
├── verificador.py                   # Lee el artículo completo de IA al día, Esto pasó y Amenaza y avisa de lo que el texto dice y la fuente no
├── reto.py                          # Reto interactivo Pon a prueba tu ojo: genera, valida y guarda retos/NN.json; banco de reserva e histórico
├── retos/                           # NN.json (datos de cada edición), historico.json (lo ya publicado), banco/ (retos de reserva revisados a mano)
├── assets/reto/v1/                  # Motor del reto (reto.js + reto.css). Fijo: las ediciones solo aportan datos
├── translator.py                    # EN y FR de la edición y, con --reto, de retos/NN.json
├── mailer.py                        # Microsoft Graph API (M365) — envío de borrador de edición
├── reenviar_borrador.py             # Reenvía el borrador de una edición ya generada (reenviar-borrador.yml); no regenera
├── tests/                           # python -m unittest discover -s tests (sin red ni Claude)
├── requirements.txt
└── README.md
```

**Pipeline mensual automático:**

1. GitHub Actions → scraper.py (RSS INCIBE, The Hacker News, El País, Xataka, etc.)
1. Claude API → genera contenido con tono cercano
1. GitHub Pages → guarda la edición en nexttech.lognext.com/XX (accesible por URL directa; la PORTADA no cambia)
1. Microsoft Graph API → borrador a sistemas@lognext.com + miguel.aparicio@lognext.com (07:00 UTC)
1. Ventana de 14 días naturales (10 laborables) de revisión → Miguel APRUEBA con 1 clic (aprobar.yml)
1. Primer miércoles 04:17 UTC (respaldo 05:47 UTC) → portada.yml conmuta la portada y el manifiesto SOLO si la edición está aprobada (si el cron llega tarde o la aprobación es posterior, conmuta en la siguiente pasada); después, envío manual desde Outlook esa misma mañana

**Calendario editorial:**

| Hito | Cuándo | Cómo |
|------|--------|------|
| Generación | Miércoles exactamente 14 días naturales antes del primer miércoles del mes (cae los días 15-24 del mes anterior), 07:00 UTC (09:00 Madrid en verano, 08:00 en invierno). Si ese día el cron llega tarde o la generación falla, se genera en la siguiente pasada mientras la carpeta `NN/` no exista. NO toca la portada | `monthly.yml` automático |
| Revisión | Ventana de 14 días naturales = 10 laborables sin festivos (miércoles de generación → primer miércoles) | Borrador por email + preview web en `/XX/` (URL directa, sin enlazar) |
| Aprobación | Cualquier día de la ventana, con 1 clic (valida que la carpeta existe; queda auditado quién y cuándo) | `aprobar.yml` manual (Miguel) |
| Portada | Primer miércoles, dos pasadas: 04:17 UTC y 05:47 UTC de respaldo (06:17 y 07:47 Madrid en verano, 05:17 y 06:47 en invierno). Si la primera ya conmutó, la segunda no hace nada ni avisa. Conmuta cuando hoy ≥ primer miércoles, no solo ese día: vale una pasada retrasada o la del miércoles siguiente. SOLO si la edición está aprobada Y su carpeta existe; si no, no cambia y avisa por correo | `portada.yml` automático (dispatch manual para retrasos, p. ej. enero) |
| Publicación (envío a todos) | Primer miércoles del mes, por la mañana (la portada ya habrá conmutado) | Manual desde Outlook (Miguel) |

Histórico:

- 2026-07-20 — la publicación pasa del primer miércoles al primer lunes
  (decisión editorial).
- 2026-07-21 — la generación pasa del domingo −8 días naturales al lunes −14
  días naturales (10 laborables). Motivo: el borrador llegaba en domingo y la
  ventana de 8 naturales solo daba ~6 laborables; no se revisa en fin de
  semana. En el mismo cambio se ELIMINA el recordatorio de mitad de mes
  (ver nota histórica más abajo).
- 2026-07-27 — corrección: la publicación/envío siempre fue el primer
  MIÉRCOLES; se realinea generación a miércoles −14 y se corrigen textos,
  cron y docs.
- 2026-07-28 — DOBLE CANDADO de portada: generar deja de publicar. La
  portada solo conmuta el primer miércoles (portada.yml) si la edición está
  APROBADA (aprobar.yml → published.json). Sin aprobación, la portada no
  cambia y avisa por correo. Motivo: la #03 estuvo de portada sin revisar
  desde su generación (26-jul) hasta el revert manual (28-jul).
- 2026-10-29 — `portada.yml` pasa de una pasada a las 05:00 UTC a DOS pasadas
  los miércoles: 04:17 UTC y 05:47 UTC (la segunda es el respaldo). Motivo:
  GitHub encola a las horas en punto los crons de medio mundo y la pasada de
  las 05:00 llegaba tarde o no llegaba (septiembre: conmutó a las 06:55 UTC;
  octubre: a las 07:12 aún no había corrido y se lanzó a mano). Nuevo estado
  `ya_publicada` (aprobada = publicada = edición que toca este mes y el
  redirect ya apunta ahí): la pasada de respaldo no toca nada y NO avisa.
- 2026-12-28 — la portada conmuta con «hoy ≥ día de publicación de la edición
  aprobada» en vez de «hoy es el primer miércoles». Motivo: los crons llegan
  con horas de retraso (el 23-dic la pasada de las 05:00 UTC corrió a las
  11:57; la del miércoles 2-dic, el jueves 3) y una pasada del primer miércoles
  ejecutada ya en jueves no conmutaba ni avisaba. La decisión pasa de bash a
  `portada_estado.py`. El aviso por correo lo envía solo la pasada de respaldo
  (un correo, no dos) y se repite cada miércoles mientras la edición del mes
  siga sin publicar.

Reglas del calendario (CRÍTICO — historial de fallos de cron):

- El cron de `monthly.yml` es `0 7 * * 3` (**todos los miércoles**), SIN rango de
  día de mes. GitHub evalúa día-de-mes y día-de-semana con **OR**, no AND — un
  cron combinado dispara días no deseados (así se generó la #02 el jueves 25-jun
  en vez del miércoles 24, con el calendario antiguo).
- **Ventana de generación (desde 2026-12-28)**: el primer paso ya NO exige que
  hoy sea miércoles. Genera si se cumplen las dos condiciones: hoy ≥ fecha de
  generación (14 días antes del próximo primer miércoles) Y la carpeta `NN/` de
  esa edición no existe. Motivo: GitHub lanza los crons con horas de retraso (el
  del miércoles 2-dic-2026 corrió el jueves 3) y el guard antiguo, que pedía
  «hoy es miércoles», se habría saltado la generación sin avisar. Además, si una
  generación falla, la pasada del miércoles siguiente la repite sola.
- **La generación no puede quedarse colgada ni fallar en silencio** (la #08 se
  cortó a los 15 minutos el 23-dic-2026 con el log vacío y nadie lo supo en
  cinco días): `PYTHONUNBUFFERED=1` en el workflow; límites de tiempo en las
  fuentes RSS y los enlaces (`con_limite` en `scraper.py`), en la API de Claude
  (`CLAUDE_TIMEOUT` en `generator.py`) y en Microsoft (`post_microsoft` en
  `mailer.py`); los pasos largos tienen `timeout-minutes` propio; y si el job
  falla o se cancela, `monthly.yml` avisa por correo con `avisar.py`. Toda
  llamada de red nueva debe llevar límite de tiempo.
- **Fechas**: el workflow fija UNA variable `PUBLICATION_DATE` (el próximo
  primer miércoles, calculado por `pubdate.py`) y todos los scripts la leen vía
  `pubdate.py` (`generator.py`, `mailer.py`, `gen_editions.py`). El calendario
  (primer miércoles, −14 días, número de edición) se calcula SOLO en
  `pubdate.py`. Nunca usar `datetime.now()`
  para etiquetar mes/año de la edición (la generación ocurre en el mes anterior)
  ni `strftime("%B")` (locale C del runner → meses en inglés): meses siempre
  desde las listas en español.
- **Numeración**: por mes de publicación — #01 = Junio 2026;
  `EDITION = (AÑO_PUB − 2026) × 12 + MES_PUB − 6 + 1`
  (ej.: generación 23-dic-2026 → publicación 6-ene-2027 → #08).
- En `workflow_dispatch` manual el guard se omite; los inputs `edition_number` y
  `publication_date` permiten fijar número y mes/año si se regenera fuera del
  calendario (`auto` = próximo primer miércoles).
- **Doble candado de portada**: generar NUNCA cambia la portada ni
  `editions.json`. La portada solo la conmuta `portada.yml` (a partir del primer
  miércoles, o su dispatch manual) y siempre con los dos candados: edición marcada como
  `aprobada` en `published.json` (vía `aprobar.yml`) Y carpeta `NN/index.html`
  existente. Sin aprobación la portada no cambia y se avisa por correo
  (`avisar.py`). El `editions.json` público solo lista ediciones publicadas
  (`PUBLISHED_MAX` en `gen_editions.py`). El CNAME no se toca jamás.
- Los crons de `portada.yml` (`17 4 * * 3` y `47 5 * * 3`) siguen la misma regla
  anti-OR y además evitan los minutos en punto (ver histórico 2026-10-29).
- **Fecha de la portada**: `portada_estado.py` conmuta si hoy ≥ día de
  publicación de la edición aprobada (primer miércoles de su mes). Nunca volver
  a «solo si hoy es el primer miércoles»: un cron retrasado al jueves se lo
  salta. Una edición aprobada antes de su fecha no se adelanta; el lanzamiento
  manual sí omite la fecha, nunca los candados.

**Recordatorio de mitad de mes — ELIMINADO 2026-07-21 (nota histórica):**

Entre junio y julio de 2026 existió un workflow de recordatorio
(`reminder.yml` + `reminder.py`): a mitad de mes (miércoles de los días
12-18; brevemente lunes 12-18) enviaba un correo a sistemas@lognext.com
("¿Aún no has leído NextTech?") y reescribía el texto de bienvenida de la
edición vigente en ES/EN/FR con commit automático del bot — el intro
"Mitad de mes…" que conserva `02/index.html` es huella suya y se queda tal
cual (las ediciones publicadas no se tocan). Se eliminó al pasar la
generación al lunes −14: su ventana (lunes 12-18) colisionaba con la nueva
ventana de generación (lunes 15-24; p. ej. 18-ene-2027 y 15-feb-2027, con
carrera de git push entre ambos workflows) y se decidió centrar el proyecto
exclusivamente en la generación mensual. Usaba los mismos secrets MS_* que
`mailer.py`, así que NO hay que borrar ningún secret de GitHub; su variable
`REMINDER_EMAIL` era un env hardcodeado en el propio workflow y desapareció
con él. Si algún día vuelve, evitar el miércoles como día de envío.

**Secrets de GitHub configurados:**

- `ANTHROPIC_API_KEY` — Claude API
- `MS_TENANT_ID`, `MS_CLIENT_ID`, `MS_CLIENT_SECRET` — Azure AD
- `MS_SENDER_EMAIL` — sistemas@lognext.com
- `REVIEWER_EMAIL` — sistemas@lognext.com

-----

## Diseño de NextTech

El HTML generado debe replicar EXACTAMENTE el diseño oficial:

- **Fondo:** Nebulosa animada con estrellas fugaces (canvas JS)
- **Cursor:** Símbolo LOGNEXT con glow rojo (solo desktop, pointer: fine)
- **Topbar fija:** Logo LOGNEXT SVG completo + NEXTTECH + nº edición
- **Favicon:** Símbolo LOGNEXT en SVG transparente (X roja, base transparente)
- **Grid:** max-width 1100px, 2 columnas en desktop, 1 en mobile
- **Scrollbar:** Roja (var(–red)) personalizada

**Cards por sección:**

- `card-esto` — rojo, full-width
- `card-caso` — fondo #05051f, borde amarillo izquierdo
- `card-consejo` — verde
- `card-reto` — fondo #001a05, borde verde
- `card-radar` — cyan
- `card-ia` — fondo #000e22, borde azul izquierdo
- `card-priv`: fondo #001a1f, borde cian izquierdo (Privacidad al día)
- `card-phishing` — fondo #0a0020, borde violeta
- `card-links` — violeta

-----

## Estructura de cada edición (8 secciones)

|Sección              |Tipo    |Descripción                                |
|---------------------|--------|-------------------------------------------|
|🛡️ **NextStep · Mejora continua**|Manual (IT)|Lo que ha mejorado IT; SIEMPRE la primera, full width; sin texto, no se muestra (`nextstep/NN.json`)|
|🗞️ **Esto Pasó**      |Dinámico|La noticia del mes, útil o positiva (nunca una alerta) — full width|
|⚠️ **Amenaza del mes**|Dinámico|La ÚNICA alerta de la edición: qué ha pasado y qué hacer, con cierre opcional de IT|
|💡 **El Consejo**     |Dinámico|Un consejo práctico aplicable hoy          |
|🎯 **El Reto**        |Dinámico|Acción concreta con barra de progreso      |
|🔒 **Privacidad al día**|Dinámico|Buena práctica de protección de datos (ISO 27701), tras el Reto, full width|
|📡 **En el Radar**    |Dinámico|4 titulares de fuentes oficiales           |
|🤖 **IA al Día**      |Dinámico|Un uso práctico, avance o herramienta de IA — full width|
|🎯 **Pon a prueba tu ojo**|Dinámico|Reto interactivo por situaciones (`retos/NN.json`), full width|
|🔗 **Agujero**        |Dinámico|Tres guías prácticas de la lista de artículos|

-----

## Principios de comunicación (CRÍTICO)

- Quien comunica es **LOGNEXT**, no "el Departamento IT" como protagonista.
- Cero autobombo, cero ego. El equipo IT es el canal, no el centro del mensaje.
- Tono cercano, profesional y humano — dirigido a todos: staff y consultores.
- Calidad y excelencia editorial en cada texto. Esto representa la marca.

-----

## Ecosistema Next (visión de marca)

- **NextTech** — newsletter mensual de IA y ciberseguridad (este proyecto)
- **NextGuide** — guías de consulta rápida (cómo etiquetar, cómo activar 2FA, etc.)
- **NextLearn** — formación estructurada futura (cursos, itinerarios)
- **NextSec** — comunicaciones de seguridad urgentes / alertas
- **NextSIU** — sistema de información al usuario (planificado)
- **NextAlert** — alertas de incidentes y vulnerabilidades críticas

> NextGuide y NextLearn NO deben mezclarse: NextGuide es consulta rápida,
> NextLearn es formación estructurada con itinerario.

### Footer NextGuide — política de actualización

El footer de NextTech incluye una columna **NextGuide** con enlaces a todas las
guías publicadas. El contenido es **estático** (no usa `{{PLACEHOLDER}}`).

**Cuando se publique una nueva guía:**

1. Añadir un `<li>` en la columna NextGuide de `web_template.html`
2. Añadir el mismo `<li>` en **todas** las ediciones publicadas (`XX/index.html`)
3. Añadir la traducción de la clave i18n en I18N.es/en/fr de cada edición
4. Añadir la guía a la lista blanca del `.gitignore` (`!/GuiaXxx/index.html`): el
   repo ignora `index.html` en global y solo permite los de la lista. Sin este
   paso la guía queda fuera del commit sin previo aviso.

Guías publicadas actualmente:

| Ruta | Descripción |
|------|-------------|
| `/GuiaEtiquetas/` | Etiquetas de confidencialidad |
| `/GuiaPhishing/` | Cómo reconocer un phishing |
| `/GuiaVPN/` | Uso seguro de la VPN |

### Guías NO enlazadas (solo para staff)

| Ruta | Descripción |
|------|-------------|
| `/GuiaNextCards/` | Tu tarjeta digital (NextCards: cartera de Apple y Google, avisos de contactos) |

- **Guía no enlazada, solo para staff: NO añadirla a la columna NextGuide ni a ninguna
  edición; se llega desde el correo de NextCards.** Tampoco a la portada, a otras guías
  ni a `editions.json`. Se decidió el 19-nov-2026, tras haberla enlazado ese mismo día
  (`145fc2a` y `aa2b454`); los pies de la plantilla y de las ediciones 01-07 volvieron a
  su estado anterior.
- Lleva `<meta name="robots" content="noindex, nofollow">`, y el mismo GA4 condicional y
  banner de cookies que las demás guías. Sigue en la lista blanca del `.gitignore`
  (`!/GuiaNextCards/index.html`): sin ella no se publicaría ni por enlace directo.
- **El correo dibujado está en español en los tres idiomas** (es una imagen
  del aviso real). Por eso los textos EN y FR que lo acompañan nombran el botón como se ve:
  «Use the Reply button (“Responder”)…» / «Utilisez le bouton Répondre (« Responder »)…»
  (`fe4364d`). Si se cambia el correo dibujado, revisar esos textos.
- El paso 2 de iPhone y de Android cita el texto exacto del badge oficial de cada idioma
  («Añadir a Cartera de Apple», «Add to Apple Wallet», «Ajouter à l’app Cartes Apple»;
  «Añadir a Google Wallet», «Add to Google Wallet», «Ajouter au Google Wallet»). Si se
  cambia un badge en `images/guia-nextcards/`, cambiar también ese texto.

### Navegación entre ediciones y guías (reglas fijas)

- **Navegación entre ediciones (footer):** la columna «Ediciones» del footer se rellena
  dinámicamente con `editions-nav.js` leyendo `/editions.json` (manifiesto de ediciones
  publicadas). `editions.json` lo regenera `portada.yml` AL PUBLICAR (solo ediciones
  aprobadas/publicadas, tope `PUBLISHED_MAX` de `gen_editions.py`); las generadas sin
  publicar no aparecen. Ninguna edición ya publicada reescribe su HTML: enlazan solas
  a las nuevas.
- **Guías «volver al origen»:** los enlaces HACIA una guía llevan `?from={{EDICION_NUM}}`.
  El botón «Volver a NextTech» de cada guía lee `?from=NN` y vuelve a esa edición;
  si no hay parámetro válido, vuelve a la última edición publicada (`editions.json`).
- **Toda edición debe enlazar a TODAS las NextGuides de la tabla «Guías publicadas»** (columna
  NextGuide del footer), con su `?from`. Las «Guías NO enlazadas» no se enlazan nunca.
- **Edición generada ANTES de añadir una guía a la plantilla:** nace sin su enlace. Pasó con
  la #07 (`aa2b454`, 19-nov-2026, después revertido al dejar esa guía sin enlazar). Si
  vuelve a ocurrir con una guía de la tabla «Guías publicadas», añadir a mano el `<li>` y
  su clave i18n en es, en y fr antes de aprobar la edición, en commit aparte y sin tocar
  nada más de ella.

### i18n — toda edición es trilingüe (ES · EN · FR)

Cada edición publicada (`XX/index.html`) **debe** incluir el bloque `const I18N`
con las tres claves `es` / `en` / `fr` pobladas y el selector de idioma operativo.
La traducción la genera `translator.py` (Claude API) y `monthly.yml` la ejecuta
automáticamente tras `main.py`.

Verificar antes de dar una edición por publicada:

- `data-i18n` / `data-i18n-html` en todos los textos visibles
- `const I18N` con `es`, `en` y `fr` (no solo ES)
- selector de idioma funcional (`applyLang`)

Una edición solo en español está incompleta.

-----

## Objetivo de la newsletter

Maximizar visualizaciones, engagement y posicionamiento como referente IT.
Doble objetivo estratégico:

1. **Concienciación ENS** — evidencia documentada del programa de seguridad
1. **Comunicación interna** — canal mensual de calidad para los Nexters

KPIs objetivo:

- Aumentar tasa de apertura (open rate)
- Aumentar CTR (click-through rate)
- Fomentar shares en LinkedIn
- Construir autoridad de marca LOGNEXT en ciberseguridad

-----

## Fuentes de noticias configuradas (scraper.py)

### 🔴 Prioridad alta (fuentes oficiales)

- **INCIBE** — avisos de INCIBE-CERT (`incibe.es/incibe-cert/alerta-temprana/avisos/feed`;
  el feed general `incibe.es/feed` dejó de existir)
- **INCIBE · blog de ciudadanía** e **INCIBE · blog de empresas** — guías y buenas
  prácticas (`incibe.es/ciudadania/blog/feed`, `incibe.es/empresas/blog/feed`). Se
  miran 150 días atrás: una guía no caduca al mes. De aquí salen los tres recursos.
- **CCN-CERT** — ccn-cert.cni.es. **Desactivada desde dic-2026**: toda la web
  responde 403 a los robots (control antibots). Está comentada en `scraper.py`
  con el motivo; no se intenta saltar ese control.

### 📰 Medios especializados

- **The Hacker News** — thehackernews.com
- **Bleeping Computer** — bleepingcomputer.com
- **Hispasec / Una al día** — unaaldia.hispasec.com (sin publicaciones desde el 23-oct-2026)

### 🇪🇸 Medios en español

- **El País Tecnología**, **Xataka**, **El Mundo Tecnología**
- **Xataka · inteligencia artificial** — `xataka.com/tag/inteligencia-artificial/rss2.xml`

### 🧰 Herramientas del puesto

- **Microsoft 365 Blog** — novedades de las herramientas que usa la plantilla (90 días)

Cada fuente declara su `enfoque` (`util`, `actualidad` o `alerta`), que el prompt
enseña al modelo junto a cada artículo. Los avisos técnicos de INCIBE-CERT se limitan
a 3 por edición y los artículos se intercalan por fuente (`repartir_por_fuente`) para
que ninguna acapare los 56 que ve el modelo.

Si una fuente no da ningún artículo (dirección cambiada, bloqueo, sin novedades), el
log lo dice y el correo de revisión lo incluye en «Avisos para la revisión».

-----

## Enfoque editorial (decisión de Dirección, dic-2026)

NextTech trata la seguridad como un **hábito**, no como un motivo de miedo.

- Al menos **dos tercios** de las piezas con fuente (IA al día, Esto pasó, Amenaza y
  los 4 del radar) son útiles o positivas.
- **Una sola alerta por edición**, siempre en Amenaza del mes, solo si afecta a quien
  lee y siempre con qué hacer. El cierre propio de IT (`cierre_it`, clave i18n
  `caso-cierre`) va en párrafo aparte, empieza por «Nuestro consejo:» y nunca se
  atribuye a la fuente.
- Sin titulares alarmistas ni cifras puestas para asustar.
- IA al día: usos prácticos, avances y herramientas. Entorno Microsoft 365: no se
  proponen consejos que giren en torno a herramientas de otros entornos.
- Regulación, solo si cambia algo para quien lee.
- Siempre hay hueco para una buena noticia de seguridad (operaciones policiales,
  mejoras de producto, fallos corregidos).
- El reto interactivo se mantiene en todas las ediciones.

Cómo se aplica: el modelo marca cada pieza con `tono` (`util`, `positivo`, `alerta`).
`verify_content()` regenera si hay una alerta fuera de Amenaza o una URL que no está
en la lista de artículos; `avisos_enfoque()` añade avisos al correo de revisión (más de
una alerta, menos de dos tercios, titular alarmista, alerta sin qué hacer). Los avisos
no bloquean: decide quien revisa.

-----

## Reto interactivo · Pon a prueba tu ojo

- **Motor fijo** en `assets/reto/v1/`; cada edición aporta solo datos en
  `retos/NN.json`. La plantilla lleva el contenedor `#reto-ojo` con `data-src`.
- `reto.py` (lo llama `main.py`): pide a Claude de 3 a 5 situaciones nuevas, las
  valida y, si en dos intentos no salen bien, usa un reto de `retos/banco/`. Si el
  banco está agotado, avisa en el correo y la tarjeta queda sin juego. Nunca aborta
  la generación ni pisa un `retos/NN.json` que ya exista.
- **Validación** (`python reto.py validar retos/NN.json`): esquema que el motor sabe
  pintar, al menos una situación fiable y dos de fraude, la fiable nunca en chat (el
  motor siempre marca el contacto como externo), señales con explicación y reglas de
  estilo. **Ninguna dirección real**: sin URL, y correos y dominios solo si terminan
  en `.example` (dominio reservado que no existe).
- `retos/historico.json` guarda lo publicado para no repetir. Al usar un reto del
  banco hay que reponer otro nuevo, revisado a mano.
- Las situaciones generadas por IA se revisan en la web antes de aprobar: el correo
  de borrador lo recuerda.
- Traducción: `python translator.py --reto retos/NN.json`. Si EN o FR no pasan la
  validación, se descartan y el motor muestra el español.

-----

## Estrategia de contenido (mentalidad competitiva)

Analiza qué hacen newsletters de referencia del sector como:

- Tldr Tech, The Pragmatic Engineer, Bytes, Pointer
- Competencia española: Gartner ES, Minsait, Indra Digital, Sopra Steria ES

Para superar a la competencia:

- Brevedad + densidad: mucha info útil en poco espacio
- Voz editorial propia de LOGNEXT (no solo agregar noticias)
- Datos y cifras cuando ayudan a entender, nunca para asustar
- Sección fija reconocible cada edición (ancla de marca)
- Titular que despierte interés sin alarmar (ver «Enfoque editorial»)
- Subject line del email: máx 45 caracteres, genera curiosidad, no urgencia
- Preview text optimizado (primeros 90 caracteres del body)

-----

## Tono y estilo

- Profesional pero cercano, sin ser corporativo frío
- En **español** como idioma principal
- Directo, con criterio propio: no solo informar, también interpretar
- Tratamiento de **«tú»**, nunca «vosotros» / «os» (decisión del 25-nov-2026, correcciones
  de Irma en la #07; ver «Regla — Criterios de comunicación»). FR mantiene «vous».
- Evitar clichés IT: "disruptivo", "ecosistema", "sinergia", "innovador"
- Humor sutil, como lo contaría un compañero que sabe mucho

-----

## Compatibilidad móvil — OBLIGATORIO

Todo el HTML/CSS debe ser 100% responsive:

- iOS (Safari Mobile), Android (Chrome), tablets (portrait y landscape)
- max-width: 1100px con width: 100% en el wrapper
- Fuentes mínimas: 16px cuerpo, 18px títulos en mobile (600px)
- Botones/CTAs con min-height: 44px
- Sin columnas múltiples en mobile — stack vertical
- Cursor personalizado SOLO en `@media (pointer: fine)`
- meta viewport siempre presente
- Breakpoints: 600px (mobile), 900px (tablet)

-----

## Workflow de generación de cada edición

Cuando se pida generar o revisar una edición:

1. Buscar noticias recientes relevantes (web search)
1. Clasificar por impacto para el sector IT español y ENS
1. Añadir fuente + fecha a cada ítem — URLs reales verificadas
1. Generar HTML usando el diseño oficial de NextTech (generator.py)
1. Incluir TODAS las secciones: esto_paso, caso_real, consejo, reto, privacidad, radar (x4), ia_dia, enlaces (x3) y el reto interactivo (`retos/NN.json`)
1. Proponer subject line + preview text para el envío desde Outlook
1. Sugerir fragmento para LinkedIn post de la edición

-----

## Checklist obligatoria — antes de publicar una edición

Verificar TODO antes de dar una edición (`XX/index.html`) por publicada. Si algo
falla, la edición no sale:

- [ ] **Banner/intro propio de la edición** — texto específico del tema del mes,
      nunca el genérico de plantilla ni el heredado de otra edición.
- [ ] **Bienvenida integrada de la edición** — la bienvenida arranca con la
      identidad de NextTech y sigue con «En esta edición #NN, Mes Año: …» +
      resumen propio del contenido del mes, en ES/EN/FR (clave i18n `intro`).
      Un solo bloque, no dos. Desde la #08 la redacta `generator.py` (clave
      `intro` → `{{INTRO_TEXTO}}` en `web_template.html`; `verify_content()` falla
      si falta o no nombra la edición; si lleva rayas solo avisa) y se revisa a mano.
      Hasta la #07 la plantilla traía un texto genérico fijo y había que
      sustituirlo a mano. Referencia de estructura: `03/index.html`.
- [ ] **Toggle de tema oscuro/claro** presente y funcional (botón `#theme-toggle`,
      `localStorage 'nl-theme'`, canvas de partículas en claro). Probar que conmuta.
- [ ] **Logo en SVG idéntico al de referencia** (texto NEXT blanco + TECH naranja a
      20px, logotipo LOGNEXT en SVG con clase `topbar-logo-svg` a 33px/21px móvil,
      símbolo X naranja, `<img>` del logo positivo para modo claro con ruta absoluta
      `/images/`), verificado en las 3 resoluciones (escritorio, ~768px, ~375px).
      La #01 es la referencia visual; `web_template.html` es LA FUENTE del header:
      cualquier arreglo del header se hace EN LA PLANTILLA además de en la edición,
      o la siguiente edición nacerá rota (pasó con la #02 y la #03).
- [ ] **i18n ES/EN/FR completo** — `const I18N` con los 3 idiomas + selector de
      idioma operativo (ver «i18n — toda edición es trilingüe»).
- [ ] **Cookies con igual prominencia (AEPD)** — Aceptar = Rechazar (ver «Cookies y GA4»).
- [ ] **GA4 con carga condicional** — `G-H3Y3WBWSLR`, solo tras consentimiento «Analítica».
- [ ] **Comillas tipográficas curvas, nunca rectas** — entrecomillados de
      contenido con ‘ ’ (simples) y “ ” (dobles) bien orientadas en ES/EN;
      FR mantiene sus « » estándar, igual que los textos fijos que ya las usan
      (cookies, entradillas aprobadas). Las « » angulares en contenido ES/EN se
      probaron y DESCARTARON el 1-sep-2026 (a Miguel no le gustan en la web).
      `generator.py` normaliza rectas → curvas al generar (`_normalize_quotes`),
      pero verificar en cada edición, títulos incluidos: las #02/#03/#04
      nacieron con rectas y hubo que parchearlas a mano (ojo con lo que
      introduce `translator.py` en EN/FR: ese paso NO normaliza).
- [ ] **Fuente + mes/año** en cada ítem (esto_paso, caso_real, ia_dia, radar, enlaces).
- [ ] **Secciones largas colapsadas** — los bloques de texto extenso van tras un
      botón «Seguir leyendo» (ver patrón abajo), no como muro de texto.
- [ ] **Responsive** verificado (ver «Compatibilidad móvil»).

### Imágenes de las secciones — variedad por tema (RESUELTO 24-sep-2026)

Las seis secciones con cabecera visual son **IA al día, Esto pasó, Amenaza del
mes, Consejo del mes, El reto del mes y Privacidad al día** (esta desde la #06).
Las seis llevan imagen SIEMPRE.

Hasta la #05 había dos fallos distintos, ambos corregidos:

1. **Imagen repetida entre ediciones.** `_UNSPLASH_PHOTOS` mapeaba cada keyword a
   UN único ID: la foto de "ai" salió idéntica en #02/#03/#05 y la de "privacy" en
   los Consejos de #03/#04/#05. Ahora cada keyword tiene una **lista** de 3-4 IDs
   (52 fotos en total, todas verificadas HTTP 200) y `_pick_photo_id` elige así:
   rota el pool por número de edición y descarta las fotos ya usadas en otras
   ediciones (`_past_edition_photo_ids` lee los `NN/index.html` del repo) y las ya
   colocadas en la propia ejecución (`_USED_THIS_RUN`). Si no queda ninguna nueva
   del tema, **prefiere repetir una foto acorde antes que salirse del tema** (el
   orden de preferencia está documentado en el docstring) y lo avisa por consola.
   Se mantiene la validación `_photo_alive` (Unsplash retira fotos sin avisar).
2. **El Reto nunca tuvo imagen en la plantilla.** `card-reto` no tenía bloque
   `<img>`, así que el generador jamás le ponía foto: en la #04 y la #05 hubo que
   añadirla a mano. Ya existe `{{RETO_IMG_URL}}` en `web_template.html` y el
   `reto` pide su keyword `imagen` en el prompt, como las otras cuatro.

Al añadir fotos al pool: verificar HTTP 200 **y** mirarlas (que encajen con el
tema y no sean cliché) **y que no sean oscuras de origen** (brillo medio >= 15 %;
el 27-oct-2026 se retiraron 11 fotos por debajo); el bloque `<img>` del Reto usa el degradado a `#001a05`,
no a `#000029` como el resto, porque el fondo de `card-reto` es distinto.

**Visibilidad de las cabeceras (27-oct-2026).** Se veían casi negras por la suma
de tres cosas: `opacity` 0.3-0.45 en la foto, un degradado al color de la tarjeta
desde el 30 % de la altura, y fotos oscuras de origen. Además se pedían a 1200 o
800 px de ancho, poco para pantallas 2x. Valores vigentes, iguales en las seis secciones
y en `web_template.html`: foto con `class="card-hero-img"` y `opacity:0.75` (0.9 en
modo claro); degradado `card-hero-fade` desde el 55 % (en modo claro funde al fondo
claro de cada tarjeta); tamaños pedidos a Unsplash 2200×400 en ancho completo (IA,
Privacidad) y 1100×360 en media columna (Esto pasó, Amenaza, Consejo, Reto). No hay
texto encima de las fotos, así que la opacidad no afecta a la legibilidad.

### Patrón reutilizable — sección colapsable

Para bloques largos (anuncios del Dpto IT, explicaciones técnicas), mostrar solo
el párrafo inicial y ocultar el resto tras un disclosure accesible:

- Botón `<button class="dlp-toggle" aria-expanded="false" aria-controls="ID">` con
  etiqueta «Seguir leyendo» ↔ «Mostrar menos».
- Contenido en `<div id="ID" hidden>`; el JS conmuta `aria-expanded` y el atributo
  `hidden` (no solo CSS hover — accesible por teclado y lector de pantalla).
- Texto del botón traducible (ES/EN/FR) cuando la edición tenga i18n.
- Implementado por primera vez en `02/index.html` (sección «Novedades del Dpto IT»).

-----

## Contacto del proyecto

- **Responsable:** Miguel Aparicio — miguel.aparicio@lognext.com · +34 636 668 059
- **Envío desde:** sistemas@lognext.com
- **Revisor:** sistemas@lognext.com
- **Web:** nexttech.lognext.com
- **Repositorio:** github.com/LOGNEXTCODE/nexttech

-----

## Contexto ENS y GoPhish (Fase 7 — pendiente aprobación)

NextTech genera automáticamente evidencias ENS:

- Comunicaciones periódicas documentadas y fechadas
- Test de phishing interactivo mensual con métricas (GA4)
- Contenido de concienciación verificable y archivable

**GoPhish** (planificado junio 2026):

- Campañas de phishing simulado con GoPhish (open source)
- Métricas: tasa de apertura, clic, interacción, reporte
- Resultados agregados en el NextTech de cada mes
- Evidencias ENS: Evidencias_ENS/Concienciacion/AAAA/MM_Campana_XX
- Regla de oro: nunca publicar nombres individuales en comunicaciones generales

-----

## Cookies y GA4 — Estado actual y próximos pasos

### Estado implementado

- Banner de cookies RGPD replicado de la web corporativa LOGNEXT
- GA4 (`G-H3Y3WBWSLR`) con carga condicional: **no se carga hasta que el usuario acepta "Analítica"**.
  El loader (`initGA4`) inyecta `gtag/js` solo cuando `lognext_cookie_preferences.analytics` es
  `true` (al cargar) o al recibir el evento `cookiePreferencesChanged` con `analytics:true`.
- ⚠️ **ID de medición correcto: `G-H3Y3WBWSLR`** (verificado en navegador: sirve `gtag.js`).
  El ID `G-116HSWHBE9` usado anteriormente era **erróneo**: Google devolvía **404** al pedir su
  `gtag.js`, por lo que GA4 no cargaba y no llegaban datos. **No volver a usar `G-116HSWHBE9`.**
- Etiqueta gtag presente en **ediciones y en las tres guías** (`GuiaEtiquetas`, `GuiaPhishing`, `GuiaVPN`), y en la guía no enlazada `GuiaNextCards`.
- 5 categorías: Necesaria (fija), Funcional, Analítica, Rendimiento, Anuncio
- Consentimiento en `localStorage` con clave `lognext_cookie_preferences`
- Aplicado a todas las ediciones (`web_template.html`), `GuiaEtiquetas`, `GuiaPhishing` y `GuiaVPN` (y la guía no enlazada `GuiaNextCards`)
- **Guías antiguas al día (19-nov-2026, `982bb01`, publicado en `41740a1`):** el banner de
  `GuiaVPN`, `GuiaPhishing` y `GuiaEtiquetas` destacaba «Aceptar todas»; ahora «Rechazar
  todas» y «Aceptar todas» son idénticos también allí. Verificado en producción con
  navegador sin interfaz: mismos estilos calculados en los dos botones, 0 peticiones a
  Google antes de aceptar y medición activa tras aceptar.
- **Igual prominencia (AEPD mayo 2024 / CEPD 03/2022):** "Aceptar todas" y
  "Rechazar todas" son botones **idénticos** (mismo relleno sólido naranja
  `#FA3C0F`, texto blanco, tamaño, padding y radio). "Aceptar solo necesarias"
  queda como **secundario discreto** (transparente con borde). Nunca destacar
  Aceptar por color/contraste frente a Rechazar (patrón engañoso prohibido).
- **Texto del banner — tono y continuidad:** el copy del banner usa tono
  **cercano ("tú")**, sin ego, y es **idéntico en todas las ediciones**.
  No mezclar "tú"/"usted" ni "Aceptar todo"/"Aceptar todas".

### Próximo paso — Configurar GA4 para Consent Mode v2 (pendiente)

Para una integración completa con Google Consent Mode v2:

1. **En Google Analytics 4** (analytics.google.com):
   - Propiedad NextTech → Admin → Configuración de datos → Consentimiento
   - Activar "Modelado de comportamiento para el consentimiento de anuncios"
   - Verificar que la propiedad `G-H3Y3WBWSLR` recibe hits solo cuando `analytics=true`

2. **Dar al usuario control granular** (opcional, mejora RGPD):
   - Mapear categoría "Analítica" → `analytics_storage: 'granted/denied'`
   - Mapear categoría "Anuncio" → `ad_storage: 'granted/denied'`
   - Implementar `gtag('consent', 'update', {...})` al cambiar preferencias

3. **Verificar el flujo completo**:
   - Abrir DevTools → Network → filtrar por `google-analytics`
   - Con cookies rechazadas: ninguna petición a GA4
   - Con cookies aceptadas: peticiones normales de GA4

-----

## Principios de generación de contenido (Karpathy)

Estas reglas gobiernan cómo Claude debe comportarse al generar cada edición.
Están implementadas en `generator.py` y `main.py`.

### 1. Razona antes de escribir
Claude justifica su selección editorial **antes** de redactar.
El campo `razonamiento` en el JSON documenta por qué eligió cada artículo
para cada sección. Esto evita selecciones aleatorias y mejora la relevancia
para el contexto ENS y el sector IT español.

### 2. Criterios de éxito verificables
Cada edición pasa por `verify_content()` antes del envío. Si falla, regenera:
- Subject line ≤ 45 caracteres
- URLs válidas (`http…`) en `esto_paso`, `caso_real`, `ia_dia`
- Todas las URL salen de la lista de artículos recopilados (ninguna inventada)
- `radar`: exactamente 4 ítems de fuentes distintas
- `enlaces`: exactamente 3 guías
- Ninguna pieza marcada como `alerta` fuera de `caso_real`
- `consejo.texto`: máx 3 frases
- `reto.texto`: máx 2 frases

Además, `review_warnings()` genera **avisos para la revisión** que NO regeneran ni
abortan: se imprimen en el log y salen en el correo de borrador («Avisos para la
revisión»):
- Enlaces: 404/410 o página de error servida con HTTP 200 («página no encontrada»,
  como el quiz de INCIBE de la #07); 401/403/429 se avisan como «no se pudo
  comprobar» (The Hacker News y El País bloquean robots aunque el enlace funcione).
- Fuentes de IA al día, Esto pasó y Amenaza que parecen contenido patrocinado
  («sponsored», «contributed article», «partner content», «patrocinado»…). «Partner»
  suelto no se busca porque sale en casi todos los pies de página.
- «Vosotros», «vuestro», «os», «habéis»… en el texto generado o en NextStep.
- «Este mes» / «esta semana» más de una vez.
- Rayas (— –) en la bienvenida (`intro`).
- Enfoque editorial (`avisos_enfoque`): más de una alerta, menos de dos tercios de
  piezas útiles o positivas, titular alarmista, alerta sin qué hacer, comillas
  angulares, bienvenida que menciona el primer miércoles.
- Fidelidad (`verificador.py`): afirmaciones de IA al día, Esto pasó o Amenaza que el
  artículo completo no respalda. Si un artículo no se puede leer (El País y Europol
  bloquean la lectura automática), el aviso dice que esa pieza queda SIN verificar y
  hay que leerla a mano.
- Reto interactivo: generado por IA (revisarlo en la web), tomado del banco o ausente.
- NextStep sin texto (`nextstep/NN.json` ausente): la sección no se muestra.

### 3. Sin relleno — una idea por sección
Límites duros en el prompt. Palabras prohibidas en todo el contenido:
`disruptivo`, `disrupción`, `ecosistema`, `sinergia`, `innovador`,
`innovación`, `paradigma`. Si aparecen, la verificación falla.

### 4. Template inmutable
Claude rellena secciones, nunca modifica estructura.
- No añadir secciones nuevas ni eliminar existentes
- No cambiar clases CSS, colores ni estructura de grid
- La tarjeta Pon a prueba tu ojo solo lleva el contenedor del reto; el contenido
  está en `retos/NN.json` y el motor en `assets/reto/v1/`
- Solo cambian: textos, títulos, URLs y número de edición

### 5. Honestidad editorial ante cobertura débil
`validate_freshness()` en `scraper.py` detecta feeds escasos antes de llamar
a la API. Si hay < 5 artículos frescos (7 días) o < 3 de seguridad,
Claude recibe el aviso y marca las secciones afectadas con
`[COBERTURA LIMITADA ESTE MES]` en lugar de inventar contenido.

-----

## Reglas de edición y checklist (incorporado en el saneamiento de la #02)

### Regla — Bienvenida
- Varía de forma cada edición; prohibido repetir estructura dos ediciones seguidas.
- "Somos Nexters" es el LEMA/sello: presente siempre, NO en la primera línea.
- Tono "para ellos", sin ego ("ahora puedes", no "hemos implementado").
- Prohibido reutilizar coletillas (p. ej. "café en mano").
- Cada edición se proponen 2-3 aperturas nuevas para elegir.
- Sin día de publicación: «Cada mes, NextTech llega…», nunca «cada primer
  miércoles» (la #08 salió un 13 de enero).
- Empieza por lo útil o positivo de la edición, no por la alerta.

### Regla — Sin comillas angulares (decisión de Miguel, dic-2026)
- Ninguna « » en el texto de la edición, del reto ni del anuncio, en ES, EN y FR.
  Se reescribe la frase sin comillas o se usa negrita (p. ej. la opción
  **Compartir**).
- La llevan el prompt de `generator.py`, el de `translator.py` (que además las
  convierte en comillas curvas si aparecen) y la validación de `reto.py`;
  `review_warnings()` avisa si queda alguna.

### Regla — Anti-duplicación
- El preheader NO repite el titular de ninguna sección.
- Antes de publicar: verificar que intro y titulares no digan lo mismo.

### Regla — Sin rayas largas ni medias (decisión de Miguel, 29-sep-2026)
- **No usar rayas largas (—) ni medias (–) en los textos de las ediciones**;
  sustituir por comas, puntos, dos puntos o paréntesis, lo que haga la frase
  natural. Aplicar en cada edición nueva, en los TRES idiomas.
- Comprobación antes de publicar: `grep -n '—' NN/index.html` debe salir vacío.
- Para separar etiquetas (título de pestaña, listado de ediciones del footer,
  "fuente · mes año") se usa el punto medio `·`, que ya es el separador de la casa.
- Aplicado por primera vez en la #05 (commit de 29-sep-2026). Las #01-#04 se
  quedan como están: no se reescriben ediciones ya publicadas.
- **Footer de ediciones sin rayas y traducido (2-dic-2026):** `editions-nav.js`
  (compartido por TODAS las ediciones, #01-#04 incluidas, por decisión de Miguel)
  pinta «#NN · Mes Año» y «→ #NN · próximamente», con el mes y «próximamente»
  en el idioma de la página (EN «coming soon», FR «prochainement»). Se repinta al
  cambiar de idioma observando `<html lang>`, que fija `applyLang()` en todas las
  ediciones. El fallback estático que escribe `generator.py` también usa «·».

### Regla · Sección fija "NextStep · Mejora continua" (desde la #07)
- Sustituye a la antigua «Novedades del Departamento IT»: es el lugar donde IT comunica
  sus cambios (EDR, DLP, GoPhish, VLAN…), en lenguaje claro y en «tú».
- **Siempre la primera sección**, antes de IA al día (decisión de Miguel, 25-nov-2026).
  Tarjeta `card-mejora` verde, a ancho completo, foto y nota al pie fijas en
  `web_template.html` (bloque `NEXTSTEP:INICIO` … `NEXTSTEP:FIN`).
- **El texto lo escribe IT a mano** en `nextstep/NN.json` (`titulo` + `texto` con `<p>`);
  `generator.py` NUNCA lo redacta. Si un mes no hay fichero, el generador quita el
  bloque y la sección no se muestra. Instrucciones en `nextstep/README.md`.

### Regla — Criterios de comunicación (correcciones de Irma, #07, 25-nov-2026)
Aplican a todo el texto de la edición y del anuncio; el prompt de `generator.py` y
`translator.py` los llevan incorporados, pero se revisan igual a mano:
- **Audiencia**: toda la plantilla de LOGNEXT, sin conocimientos técnicos especiales.
  Contexto: LOGNEXT tiene la certificación ENS y trabaja con normas como ISO 27001.
  Se priorizan noticias con relevancia en España, pero el impacto en España solo se
  menciona si la fuente lo cuenta.
- **«Tú»** en español (nunca «vosotros»), salvo textos simulados de un ejercicio (p. ej.
  los correos falsos de «Pon a prueba tu ojo»). EN sin cambios; FR en «vous».
- **Siglas explicadas** en pocas palabras la primera vez que aparecen, en los tres
  idiomas (CVE, EDR, RCE, CVSS, CISA, TPM, PyPI, npm, ENS, INCIBE…). Comandos y
  nombres técnicos que no aportan, en palabras normales.
- **«Este mes»** como mucho en una o dos secciones.
- **Cabecera** sin «6 Secciones» y con «Lognext · Departamento IT».
- **Fidelidad a la fuente** (leer el artículo, no solo el resumen): cada dato atribuido
  a quien lo da, nada que la fuente no diga (en Amenaza, las consecuencias solo si
  la fuente las cuenta), fechas concretas, verbos exactos
  («han analizado», no «lo detectaron»), sin códigos de serie tipo «T1x E3» en los
  titulares. The Hacker News y El País bloquean la lectura automática: abrirlos en el
  navegador. Cuidado con los artículos patrocinados («contributed piece»).
- **Enlaces**: abrir cada uno; una página de «no encontrada» con HTTP 200 también
  cuenta como roto.

### Regla · Sección mensual "Privacidad al día" (ISO 27701, desde la #06)
- Serie mensual de buenas prácticas de protección de datos ligada a la certificación
  ISO 27701. Va **tras el Reto del mes y antes de "En el radar"**, a ancho completo y
  con el mismo formato y peso visual que "IA al día" (`card-priv`, cian, icono candado).
- **La buena práctica cambia CADA edición**: el titular, el cuerpo y la imagen los
  redacta `generator.py` (clave `privacidad` del JSON, placeholders `{{PRIV_TITULO}}`,
  `{{PRIV_TEXTO}}` y `{{PRIV_IMG_URL}}`) y se revisan/retocan a mano en la ventana de
  revisión como el resto. `_privacidad_ya_tratadas()` pasa al prompt los titulares ya
  publicados y `verify_content()` falla si falta la sección o repite uno.
- **Fija** en `web_template.html`: la estructura y la nota al pie sobre la ISO 27701.
- Si la práctica del mes se presta a un visual propio (como los campos Para/CC/CCO de
  la #06), se puede sustituir a mano la foto de cabecera por ese visual en la edición.
- Prácticas publicadas: #06 «Antes de enviar un correo, revisa los destinatarios».

### Patrón — Sección colapsable
- Secciones largas: párrafo visible + botón "Seguir leyendo" accesible
  (`aria-expanded`), en los 3 idiomas (ES «Seguir leyendo» / EN «Read more» /
  FR «Lire la suite»). Los CTA y los retos NUNCA se ocultan.

### Checklist — Antes de publicar una edición
- [ ] Bienvenida con estructura distinta a la previa, lema presente (no en 1ª línea), sin ego, sin coletillas
- [ ] Preheader no repite titulares
- [ ] Sin noticias/titulares duplicados (intro vs secciones)
- [ ] Toggle modo oscuro/claro presente y funcional
- [ ] i18n ES/EN/FR completo en TODAS las secciones
- [ ] Botones de cookies con igual prominencia (AEPD); «Personalizar» secundario
- [ ] GA4 con carga condicional al consentimiento
- [ ] Cada noticia con fuente + mes/año
- [ ] Enlaces: todos resuelven (HTTP 200); noticias preferentemente a fuente en español
- [ ] Fuentes sin repetir: cada sección con enlace usa una fuente DISTINTA; nunca dos
      secciones comparten la misma URL. Un consejo propio de IT puede ir sin enlace externo
- [ ] Imágenes: las SEIS secciones con cabecera visual (IA al día, Esto pasó,
      Amenaza del mes, Consejo del mes, El reto del mes, Privacidad al día) llevan imagen; tecnológicas,
      acordes a la noticia, HTTP 200, y ninguna repetida —ni entre secciones de la
      edición ni respecto a ediciones anteriores
- [ ] Secciones largas colapsadas (párrafo + «Seguir leyendo»)
- [ ] Sección "NextStep · Mejora continua" la primera, con texto de IT (o ausente si ese mes no hay)
- [ ] Criterios de comunicación: «tú», siglas explicadas, «este mes» como mucho 1-2 veces,
      datos fieles a la fuente y atribuidos a quien los da (ver «Regla — Criterios de comunicación»)
- [ ] Revisados los «Avisos para la revisión» del correo de borrador
- [ ] Enfoque editorial: una sola alerta (Amenaza del mes) con qué hacer; al menos dos tercios de piezas útiles o positivas; sin titulares alarmistas
- [ ] Sin comillas angulares en ES, EN y FR
- [ ] Reto interactivo jugado entero en la web (ES, EN, FR; escritorio y móvil): situaciones verosímiles, ninguna dirección real, respuestas y explicaciones correctas
- [ ] Piezas marcadas como SIN verificar, leídas a mano contra su fuente
- [ ] Sección "Privacidad al día" presente tras el Reto, con una práctica NUEVA (no repetida de ediciones anteriores) y la nota ISO 27701
- [ ] Footer con navegación entre ediciones (columna «Ediciones» dinámica vía `editions.json`)
- [ ] Enlaces a TODAS las NextGuides (Etiquetas, Phishing y VPN; nunca las no enlazadas) con `?from={{EDICION_NUM}}`

### Orden canónico de la edición (desde la #07)
`Bienvenida → NextStep · Mejora continua (si hay texto) → IA al día → Esto pasó → Amenaza del mes → Consejo → Reto del mes → Privacidad al día → En el radar → Pon a prueba tu ojo → Recursos → Footer`

Antes (#02-#06): `Bienvenida → IA al día → Novedades del Departamento IT (DLP colapsable + banner GoPhish) → Caso del mes → Reto del mes → Privacidad al día → Noticias (Esto pasó, En el radar, Consejo, Test Phishing, Recursos) → Footer`
