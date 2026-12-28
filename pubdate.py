"""
pubdate.py — NextTech
Única fuente de la fecha de publicación para todos los scripts.

El workflow (monthly.yml) fija PUBLICATION_DATE = primer miércoles posterior a
hoy (o la fecha indicada en un lanzamiento manual) y la exporta como variable
de entorno. Los scripts Python la leen con publication_date().

El cálculo del calendario (primer miércoles, generación 14 días antes y número
de edición) vive SOLO aquí. monthly.yml lo consulta por línea de comandos:

    python3 pubdate.py proxima [HOY]     → fecha del próximo primer miércoles
    python3 pubdate.py generacion FECHA  → FECHA − 14 días
    python3 pubdate.py edicion FECHA     → número de edición, dos dígitos
    python3 pubdate.py etiqueta FECHA    → «Enero 2027»

Las fechas van en formato YYYY-MM-DD. Sin la variable PUBLICATION_DATE
(ejecución local), publication_date() usa la fecha de hoy.

Los meses van SIEMPRE en español desde MESES_ES: strftime("%B") depende del
locale y en el runner de GitHub (locale C) devuelve "June" en vez de "Junio".
"""

import os
import sys
from datetime import date, datetime, timedelta, timezone

MESES_ES = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
            "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]

# La #01 se publicó en junio de 2026.
PRIMER_AÑO, PRIMER_MES = 2026, 6
DIAS_DE_REVISION = 14


def publication_date() -> datetime:
    """Fecha de publicación de la edición (PUBLICATION_DATE, formato YYYY-MM-DD)."""
    raw = os.environ.get("PUBLICATION_DATE", "").strip()
    if raw:
        return datetime.strptime(raw, "%Y-%m-%d")
    return datetime.now()


def mes_label(dt) -> str:
    """Etiqueta 'Mes Año' en español, p. ej. 'Agosto 2026'."""
    return f"{MESES_ES[dt.month]} {dt.year}"


def primer_miercoles(year: int, month: int) -> date:
    """Primer miércoles del mes indicado."""
    dia1 = date(year, month, 1)
    return dia1 + timedelta(days=(2 - dia1.weekday()) % 7)  # lunes=0 … miércoles=2


def proxima_publicacion(hoy: date) -> date:
    """Primer miércoles de mes estrictamente posterior a hoy.

    El día de publicación ya no cuenta: ese día toca la edición del mes siguiente.
    """
    year, month = hoy.year, hoy.month
    while True:
        candidato = primer_miercoles(year, month)
        if candidato > hoy:
            return candidato
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def fecha_generacion(pub: date) -> date:
    """Día en que toca generar: 14 días naturales antes de la publicación."""
    return pub - timedelta(days=DIAS_DE_REVISION)


def numero_edicion(pub: date) -> int:
    """Número de edición por MES DE PUBLICACIÓN: #01 = junio de 2026."""
    return (pub.year - PRIMER_AÑO) * 12 + pub.month - PRIMER_MES + 1


def _fecha(texto: str) -> date:
    return datetime.strptime(texto.strip(), "%Y-%m-%d").date()


def _cli(args) -> str:
    orden = args[0] if args else ""
    if orden == "proxima":
        hoy = _fecha(args[1]) if len(args) > 1 else datetime.now(timezone.utc).date()
        return proxima_publicacion(hoy).isoformat()
    if len(args) == 2 and orden == "generacion":
        return fecha_generacion(_fecha(args[1])).isoformat()
    if len(args) == 2 and orden == "edicion":
        return f"{numero_edicion(_fecha(args[1])):02d}"
    if len(args) == 2 and orden == "etiqueta":
        return mes_label(_fecha(args[1]))
    raise SystemExit("Uso: pubdate.py proxima [HOY] | generacion FECHA | edicion FECHA | etiqueta FECHA")


if __name__ == "__main__":
    print(_cli(sys.argv[1:]))
