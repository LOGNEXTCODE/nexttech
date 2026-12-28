"""
scraper.py — NextTech
Extrae noticias de ciberseguridad y tecnología desde feeds RSS oficiales.
"""

import re
import threading
import feedparser
import requests
from datetime import datetime, timedelta
from typing import List, Dict

# ─── FUENTES RSS ───────────────────────────────────────────────────────────────
SOURCES = [
    # Prioridad alta: fuentes oficiales españolas
    # INCIBE retiró el feed general (incibe.es/feed → 404). Este es el de avisos
    # de seguridad de INCIBE-CERT, el que anuncia la propia web (dic-2026).
    {
        "name": "INCIBE",
        "url": "https://www.incibe.es/incibe-cert/alerta-temprana/avisos/feed",
        "category": "seguridad",
        "priority": 1,
        "enfoque": "alerta",
        "max": 3,      # avisos técnicos: bastan unos pocos para elegir la alerta
    },
    # Guías prácticas de INCIBE (enfoque editorial de dic-2026: la base de la
    # edición es contenido útil). Direcciones comprobadas el 28-dic-2026.
    {
        "name": "INCIBE · blog de ciudadanía",
        "url": "https://www.incibe.es/ciudadania/blog/feed",
        "category": "guia",
        "priority": 1,
        "enfoque": "util",
        "dias": 150,   # una guía no caduca al mes: se mira más atrás
    },
    {
        "name": "INCIBE · blog de empresas",
        "url": "https://www.incibe.es/empresas/blog/feed",
        "category": "guia",
        "priority": 1,
        "enfoque": "util",
        "dias": 150,
    },
    # CCN-CERT: DESACTIVADA en diciembre de 2026. Toda la web ccn-cert.cni.es
    # responde HTTP 403 a los robots (control antibots con reto de JavaScript) y
    # ccn.cni.es no publica RSS. No se intenta saltar ese control. Para
    # reactivarla, comprueba antes que la dirección devuelve un feed.
    # {
    #     "name": "CCN-CERT",
    #     "url": "https://www.ccn-cert.cni.es/rss.html",
    #     "category": "seguridad",
    #     "priority": 1,
    # },
    # Medios internacionales de seguridad
    {
        "name": "The Hacker News",
        "url": "https://feeds.feedburner.com/TheHackersNews",
        "category": "seguridad",
        "priority": 1,
    },
    {
        "name": "Bleeping Computer",
        "url": "https://www.bleepingcomputer.com/feed/",
        "category": "seguridad",
        "priority": 1,
    },
    {
        "name": "Hispasec / Una al día",
        "url": "https://unaaldia.hispasec.com/feed",
        "category": "seguridad",
        "priority": 1,
    },
    # Medios tecnológicos en español
    {
        "name": "El País Tecnología",
        "url": "https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/section/tecnologia/portada",
        "category": "tecnologia",
        "priority": 2,
    },
    {
        "name": "Xataka",
        "url": "https://www.xataka.com/index.xml",
        "category": "tecnologia",
        "priority": 2,
    },
    {
        "name": "El Mundo Tecnología",
        "url": "https://e00-elmundo.uecdn.es/rss/tecnologia.xml",
        "category": "tecnologia",
        "priority": 2,
    },
    # IA y herramientas del día a día (comprobadas el 28-dic-2026). LOGNEXT
    # trabaja con Microsoft 365: de ahí el blog de Microsoft y no el de otros
    # proveedores. Europol se probó y se descartó: su feed no trae fechas.
    {
        "name": "Xataka · inteligencia artificial",
        "url": "https://www.xataka.com/tag/inteligencia-artificial/rss2.xml",
        "category": "ia",
        "priority": 2,
    },
    {
        "name": "Microsoft 365 Blog",
        "url": "https://www.microsoft.com/en-us/microsoft-365/blog/feed/",
        "category": "ia",
        "priority": 2,
        "enfoque": "util",
        "dias": 90,
    },
]

DAYS_LOOKBACK = 35

# Límites de tiempo por fuente. feedparser.parse(url) descarga sin límite alguno
# y una fuente que no responde dejaba el proceso colgado, así que la descarga la
# hace requests con estos topes y feedparser solo interpreta el contenido.
FEED_TIMEOUT     = (10, 20)   # segundos: conexión, espera entre datos
FEED_MAX_SECONDS = 45         # tope total por fuente
_FEED_UA = {"User-Agent": "Mozilla/5.0 (compatible; NextTech/1.0; +https://nexttech.lognext.com)"}

# Fuentes que no han dado ningún artículo en esta ejecución, con el motivo.
# generator.py las añade a los avisos del correo de revisión.
FUENTES_SIN_ARTICULOS: List[str] = []


def con_limite(segundos: float, funcion, *args, **kwargs):
    """Ejecuta funcion(*args, **kwargs) con un tope de tiempo de reloj.

    Devuelve su resultado o relanza su excepción; si no ha terminado a los
    `segundos`, lanza TimeoutError y deja de esperarla.

    El `timeout` de requests solo limita la espera entre un dato y el siguiente:
    un servidor que envía la respuesta con cuentagotas no lo dispara nunca y la
    descarga no termina. Este tope sí lo corta. La tarea abandonada queda en un
    hilo secundario que muere al acabar el proceso.
    """
    caja = {}

    def tarea():
        try:
            caja["resultado"] = funcion(*args, **kwargs)
        except BaseException as e:  # noqa: BLE001: se relanza en el hilo principal
            caja["error"] = e

    hilo = threading.Thread(target=tarea, daemon=True)
    hilo.start()
    hilo.join(segundos)
    if hilo.is_alive():
        raise TimeoutError(f"sin terminar a los {segundos} s")
    if "error" in caja:
        raise caja["error"]
    return caja["resultado"]


def _descargar_feed(url: str) -> bytes:
    """Contenido de un feed. Lanza una excepción si responde con error."""
    r = requests.get(url, headers=_FEED_UA, timeout=FEED_TIMEOUT)
    r.raise_for_status()
    return r.content


PROTECTED_CLIENTS = [
    "atradius", "axa", "bnp", "cetelem", "europassistance",
    "europa assistance", "fujitsu", "grupo prisa", "prisa",
    "inditex", "zara", "masorange", "mas orange", "orange",
    "mutua madrileña", "mutua madrilena", "rsi", "sanitas",
    "santa lucia", "santander", "banco santander",
    "securitas direct", "securitas", "stradivarius", "ungsc", "unicc"
]

NEGATIVE_KEYWORDS = [
    "hackeo", "hack", "brecha", "breach", "filtración", "filtrado",
    "robo de datos", "data leak", "vulnerado", "comprometido",
    "atacado", "ciberataque", "ransomware", "malware", "víctima",
    "multa", "sanción", "denuncia", "demanda", "investigado",
    "expuesto", "exposed", "leaked", "stolen", "robado",
    "violación", "fallo de seguridad", "security flaw",
    "ciberincidente", "incident", "afectado"
]


# Los clientes se buscan como PALABRA ENTERA. Buscados como subcadena, «rsi»
# coincidía con «versión»/«versiones» y «zara» con «Zaragoza»: el filtro
# descartaba casi todos los avisos de vulnerabilidades en español (8 de los 8
# de INCIBE el 28-dic-2026).
_RE_CLIENTE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(c) for c in PROTECTED_CLIENTS) + r")(?!\w)")


def fetch_articles(max_per_source: int = 10) -> List[Dict]:
    """
    Descarga artículos de todas las fuentes RSS.
    Filtra por fecha (últimos DAYS_LOOKBACK días).
    Devuelve lista ordenada por prioridad y fecha descendente.
    """
    articles = []
    vistas = set()   # un mismo artículo puede salir en dos feeds (Xataka y su etiqueta de IA)
    FUENTES_SIN_ARTICULOS.clear()

    for source in SOURCES:
        print(f"  📡 Leyendo: {source['name']}...")
        try:
            feed = feedparser.parse(con_limite(FEED_MAX_SECONDS, _descargar_feed, source["url"]))
            count = 0
            # Cada fuente puede fijar su ventana («dias») y su tope («max»).
            dias = source.get("dias", DAYS_LOOKBACK)
            cutoff = datetime.now() - timedelta(days=dias)
            tope = min(max_per_source, source.get("max", max_per_source))

            for entry in feed.entries:
                if count >= tope:
                    break
                if entry.get("link", "") in vistas:
                    continue

                pub_date = None
                if hasattr(entry, "published_parsed") and entry.published_parsed:
                    pub_date = datetime(*entry.published_parsed[:6])
                elif hasattr(entry, "updated_parsed") and entry.updated_parsed:
                    pub_date = datetime(*entry.updated_parsed[:6])

                if pub_date and pub_date < cutoff:
                    continue

                summary = ""
                if hasattr(entry, "summary"):
                    summary = entry.summary
                elif hasattr(entry, "description"):
                    summary = entry.description

                summary = re.sub(r"<[^>]+>", "", summary).strip()
                summary = summary[:500] + "..." if len(summary) > 500 else summary

                articles.append({
                    "source": source["name"],
                    "category": source["category"],
                    "priority": source["priority"],
                    "enfoque": source.get("enfoque", "actualidad"),
                    "title": entry.get("title", "Sin título"),
                    "url": entry.get("link", ""),
                    "summary": summary,
                    "date": pub_date.strftime("%d/%m/%Y") if pub_date else "Fecha desconocida",
                    "date_raw": pub_date,
                })
                vistas.add(entry.get("link", ""))
                count += 1

            if count == 0:
                motivo = (f"sin artículos de los últimos {dias} días "
                          f"({len(feed.entries)} entradas en el feed)")
                print(f"  ⚠️  {source['name']}: {motivo}")
                FUENTES_SIN_ARTICULOS.append(f"{source['name']}: {motivo}")

        except (requests.Timeout, TimeoutError):
            motivo = "no responde a tiempo (límite de tiempo superado)"
            print(f"  ⏱️  {source['name']}: {motivo}. Se omite esta fuente.")
            FUENTES_SIN_ARTICULOS.append(f"{source['name']}: {motivo}")
        except requests.HTTPError as e:
            motivo = f"el feed responde HTTP {e.response.status_code}; revisa su dirección en scraper.py"
            print(f"  ⚠️  {source['name']}: {motivo}")
            FUENTES_SIN_ARTICULOS.append(f"{source['name']}: {motivo}")
        except Exception as e:
            motivo = f"error al leer el feed ({type(e).__name__})"
            print(f"  ⚠️  {source['name']}: {motivo}: {e}")
            FUENTES_SIN_ARTICULOS.append(f"{source['name']}: {motivo}")

    articles.sort(
        key=lambda x: (x["priority"], -(x["date_raw"].timestamp() if x["date_raw"] else 0))
    )

    print(f"\n  ✅ Total artículos recopilados: {len(articles)}")
    return repartir_por_fuente(filter_articles(articles))


def repartir_por_fuente(articles: list) -> list:
    """Intercala las fuentes por turnos: el 1.º de cada una, luego el 2.º…

    Antes la lista iba ordenada por prioridad y el generador solo lee los
    primeros artículos: con cuatro fuentes de seguridad en prioridad 1, casi todo
    lo que veía eran incidentes y los medios generalistas y las guías quedaban
    fuera. Con este reparto, cualquier corte de la lista conserva todas las
    fuentes. Dentro de cada fuente se mantiene el orden (más reciente primero).
    """
    por_fuente: Dict[str, list] = {}
    for a in articles:
        por_fuente.setdefault(a["source"], []).append(a)
    colas = list(por_fuente.values())
    repartidos = []
    while any(colas):
        for cola in colas:
            if cola:
                repartidos.append(cola.pop(0))
    return repartidos


def filter_articles(articles: list) -> list:
    """
    Elimina artículos que:
    1. Mencionen a un cliente protegido con connotación negativa.
    2. Sean puramente negativos sin valor educativo demostrable.
    Mantiene noticias de incidentes genéricos (educativas) que no
    involucren a los clientes de la lista.
    """
    filtered = []
    for article in articles:
        text = (article.get('title', '') + ' ' +
                article.get('summary', '')).lower()

        # Regla 1: cliente protegido + keyword negativo → descartar
        client_mentioned = bool(_RE_CLIENTE.search(text))
        negative_mentioned = any(kw in text for kw in NEGATIVE_KEYWORDS)

        if client_mentioned and negative_mentioned:
            print(f"  🚫 Descartado (cliente+negativo): {article.get('title','')[:80]}")
            continue

        # Regla 2: si menciona cliente protegido sin contexto negativo → incluir
        # (noticia positiva sobre cliente = OK)

        filtered.append(article)

    print(f"  ✅ Artículos tras filtro: {len(filtered)} de {len(articles)}")
    return filtered


def validate_freshness(articles: List[Dict]) -> Dict:
    """
    Detecta escasez de contenido antes de llamar a la API.
    Devuelve warnings si hay pocos artículos frescos o de seguridad.
    El generador los pasa a Claude para que no invente cobertura.
    """
    cutoff_fresh = datetime.now() - timedelta(days=7)
    fresh = [a for a in articles if a["date_raw"] and a["date_raw"] > cutoff_fresh]
    security = [a for a in articles if a["category"] in ("seguridad", "guia")]

    warnings = []
    if len(fresh) < 5:
        warnings.append(
            f"Solo {len(fresh)} artículos de los últimos 7 días — "
            f"posible caída de feeds RSS"
        )
    if len(security) < 3:
        warnings.append(
            f"Solo {len(security)} artículos de seguridad — "
            f"posible caída de INCIBE/THN"
        )
    if not articles:
        warnings.append("Sin artículos — scraping completamente fallido")

    if warnings:
        print("\n  ⚠️  ALERTAS DE COBERTURA:")
        for w in warnings:
            print(f"     • {w}")

    return {
        "warnings": warnings,
        "total": len(articles),
        "fresh_count": len(fresh),
        "security_count": len(security),
    }


if __name__ == "__main__":
    print("\n🔍 Iniciando scraping de fuentes...\n")
    arts = fetch_articles()
    stats = validate_freshness(arts)
    print(f"\n  📊 Frescos (7d): {stats['fresh_count']} | Seguridad: {stats['security_count']}")
    for a in arts[:5]:
        print(f"  [{a['source']}] {a['title']} — {a['date']}")
