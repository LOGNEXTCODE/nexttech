"""
portada_estado.py — NextTech
Decide si portada.yml tiene que conmutar la portada. No modifica nada.

Uso (desde portada.yml):
    python3 portada_estado.py EVENTO [HOY]

EVENTO es el evento de GitHub (schedule o workflow_dispatch); HOY, una fecha
YYYY-MM-DD solo para pruebas (por defecto, hoy en UTC). Imprime líneas
clave=valor para $GITHUB_OUTPUT:

    aprobada, publicada   → de published.json
    esperada              → edición que ya debería estar publicada hoy
    fecha_esperada        → su día de publicación (primer miércoles de su mes,
                            o su fecha excepcional)
    fecha_aprobada        → día de publicación de la edición aprobada
    estado                → uno de:
        ok             hay que conmutar a la edición aprobada
        ya_publicada   la portada ya está en la edición que toca: nada, sin aviso
        aun_no         hay edición aprobada, pero aún no ha llegado su fecha
        sin_pendiente  ya tocaba publicar y nadie ha aprobado nada: aviso
        falta_carpeta  ya tocaba publicar la aprobada y no existe NN/index.html: aviso

REGLA DE FECHA: se conmuta cuando hoy ≥ día de publicación de la edición
aprobada, no solo «si hoy es el primer miércoles». GitHub lanza los crons con
horas de retraso: una pasada del primer miércoles que llegue el jueves, o la
del miércoles siguiente si la edición se aprobó tarde, conmuta igual.
El lanzamiento manual omite la fecha, pero nunca los candados (aprobación y
carpeta existente).

FECHAS EXCEPCIONALES: si una edición no sale el primer miércoles de su mes,
su día va en el campo opcional "fechas" de published.json, por ejemplo
{"fechas": {"08": "2027-01-13"}}. Esa fecha sustituye al primer miércoles en
todo: la edición no se conmuta antes y tampoco se espera (ni se avisa de que
falta) hasta ese día. Las ediciones sin entrada siguen la regla general.

Consulta suelta (la usa aprobar.yml para su mensaje):
    python3 portada_estado.py fecha NN   → día de publicación de la edición NN
"""

import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

# La #01 se publicó en junio de 2026.
PRIMER_AÑO, PRIMER_MES = 2026, 6


def primer_miercoles(year: int, month: int) -> date:
    dia1 = date(year, month, 1)
    return dia1 + timedelta(days=(2 - dia1.weekday()) % 7)  # lunes=0 … miércoles=2


def fechas_excepcionales(pub: dict) -> dict:
    """Campo opcional "fechas" de published.json → {edición: fecha}.

    Una entrada mal escrita detiene el proceso: es preferible un error visible
    a publicar en un día que nadie ha decidido.
    """
    fechas = {}
    for edicion, texto in (pub.get("fechas") or {}).items():
        try:
            fechas[int(edicion)] = datetime.strptime(str(texto).strip(), "%Y-%m-%d").date()
        except ValueError:
            raise SystemExit(f'::error::published.json: fecha excepcional inválida para "{edicion}": '
                             f'"{texto}" (se espera "NN": "YYYY-MM-DD")')
    return fechas


def fecha_publicacion(edicion: int, excepciones: dict = None) -> date:
    """Día de publicación de una edición: su fecha excepcional o, si no tiene,
    el primer miércoles de su mes."""
    if excepciones and edicion in excepciones:
        return excepciones[edicion]
    meses = (PRIMER_MES - 1) + (edicion - 1)
    return primer_miercoles(PRIMER_AÑO + meses // 12, meses % 12 + 1)


def edicion_esperada(hoy: date, excepciones: dict = None) -> int:
    """Última edición cuyo día de publicación ya ha llegado."""
    n = (hoy.year - PRIMER_AÑO) * 12 + hoy.month - PRIMER_MES + 1
    while n > 1 and hoy < fecha_publicacion(n, excepciones):
        n -= 1
    return n


def estado(evento: str, hoy: date, carpeta: str = ".") -> dict:
    with open(os.path.join(carpeta, "published.json"), encoding="utf-8") as f:
        pub = json.load(f)
    aprobada, publicada = int(pub["aprobada"]), int(pub["publicada"])
    excepciones = fechas_excepcionales(pub)
    esperada = edicion_esperada(hoy, excepciones)
    manual = evento == "workflow_dispatch"

    try:
        with open(os.path.join(carpeta, "index.html"), encoding="utf-8") as f:
            redirige = f"url=/{publicada:02d}/" in f.read()
    except OSError:
        redirige = False

    if aprobada == publicada:
        # Nada aprobado pendiente. ¿Está la portada donde debe?
        est = "ya_publicada" if publicada >= esperada and redirige else "sin_pendiente"
    elif not manual and hoy < fecha_publicacion(aprobada, excepciones):
        est = "aun_no"
    elif not os.path.isfile(os.path.join(carpeta, f"{aprobada:02d}", "index.html")):
        est = "falta_carpeta"
    else:
        est = "ok"

    return {
        "aprobada": f"{aprobada:02d}",
        "publicada": f"{publicada:02d}",
        "esperada": f"{esperada:02d}",
        "fecha_esperada": fecha_publicacion(esperada, excepciones).isoformat(),
        "fecha_aprobada": fecha_publicacion(aprobada, excepciones).isoformat(),
        "redirige_a_publicada": "1" if redirige else "0",
        "estado": est,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Uso: portada_estado.py EVENTO [HOY] | portada_estado.py fecha NN")
    if sys.argv[1] == "fecha":
        with open("published.json", encoding="utf-8") as f:
            print(fecha_publicacion(int(sys.argv[2]), fechas_excepcionales(json.load(f))).isoformat())
        sys.exit(0)
    hoy = (datetime.strptime(sys.argv[2], "%Y-%m-%d").date() if len(sys.argv) > 2
           else datetime.now(timezone.utc).date())
    for clave, valor in estado(sys.argv[1], hoy).items():
        print(f"{clave}={valor}")
