#!/usr/bin/env python3
"""Objeciones con su procedencia. Solo librería estándar, sin red.

Comprueba el archivo de objeciones que se saca de reseñas, entrevistas o datos
propios, dice cuánta parte es real y cuánta suposición, y lo vuelca en el perfil
del cliente que usa el panel.

    python3 objeciones.py validar panel/objeciones.json
    python3 objeciones.py volcar panel/objeciones.json --cliente panel/cliente.json

Cada objeción: {"texto", "fuente", "url", "cita", "veces"}.
fuente: reseña · entrevista · encuesta · dato-propio · suposicion.
Las cuatro primeras son reales y necesitan decir de dónde salen: una url, o una
nota en "origen" si es una entrevista o un dato tuyo sin enlace.
"""

import argparse
import json
import sys

REALES = {"reseña", "resena", "entrevista", "encuesta", "dato-propio"}
FUENTES = REALES | {"suposicion", "suposición"}


class ErrorObjeciones(Exception):
    pass


def _leer(ruta):
    try:
        with open(ruta, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        raise ErrorObjeciones("no existe %s" % ruta)
    except json.JSONDecodeError as e:
        raise ErrorObjeciones("%s no es JSON válido: %s" % (ruta, e))


def validar(datos):
    """Devuelve (objeciones limpias, problemas, resumen)."""
    lista = datos.get("objeciones") if isinstance(datos, dict) else datos
    if not isinstance(lista, list) or not lista:
        raise ErrorObjeciones("hace falta una lista 'objeciones' con al menos una")
    limpias, problemas = [], []
    for i, o in enumerate(lista):
        if not isinstance(o, dict) or not str(o.get("texto", "")).strip():
            problemas.append("objeción %d: falta 'texto'" % (i + 1))
            continue
        fuente = str(o.get("fuente", "")).strip().lower()
        if fuente not in FUENTES:
            problemas.append("«%s»: fuente %r no válida" % (o["texto"], o.get("fuente")))
            continue
        real = fuente in REALES
        url = str(o.get("url", "")).strip()
        origen = str(o.get("origen", "")).strip()
        if real and fuente in ("reseña", "resena") and not url.startswith("http"):
            problemas.append("«%s»: una reseña necesita la url de donde sale" % o["texto"])
            continue
        if real and not url and not origen:
            problemas.append("«%s»: di de dónde sale en 'url' u 'origen'" % o["texto"])
            continue
        try:
            veces = max(1, int(o.get("veces", 1)))
        except (TypeError, ValueError):
            veces = 1
        limpias.append({"texto": str(o["texto"]).strip(), "fuente": fuente, "url": url, "origen": origen,
                        "cita": str(o.get("cita", "")).strip(), "veces": veces, "peso": float(veces), "real": real})
    n_real = sum(1 for o in limpias if o["real"])
    peso_total = sum(o["peso"] for o in limpias) or 1.0
    res = {"total": len(limpias), "reales": n_real, "supuestas": len(limpias) - n_real,
           "parte_real": sum(o["peso"] for o in limpias if o["real"]) / peso_total}
    return limpias, problemas, res


def informe(limpias, problemas, res):
    L = ["%d objeciones válidas: %d reales y %d supuestas. Con sus pesos, el %.0f%% del panel recibiría una duda real." % (
        res["total"], res["reales"], res["supuestas"], res["parte_real"] * 100)]
    for o in sorted(limpias, key=lambda o: -o["peso"]):
        L.append("  %3d×  [%s] %s" % (o["veces"], o["fuente"], o["texto"]))
    if res["total"] < 4:
        L.append("Aviso: con menos de 4 objeciones el panel sale muy repetitivo.")
    if res["parte_real"] < 0.5:
        L.append("Aviso: más de la mitad son suposiciones. Busca más reseñas o habla con 3 clientes antes de fiarte.")
    for p in problemas:
        L.append("Descartada: %s" % p)
    return "\n".join(L)


def volcar(limpias, cliente):
    cliente = dict(cliente)
    cliente["objeciones"] = [{k: o[k] for k in ("texto", "fuente", "url", "peso") if o[k] != ""} for o in limpias]
    return cliente


def main(argv=None):
    ap = argparse.ArgumentParser(description="Objeciones con su procedencia.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validar")
    v.add_argument("ruta")
    w = sub.add_parser("volcar")
    w.add_argument("ruta")
    w.add_argument("--cliente", required=True)
    a = ap.parse_args(argv)
    try:
        limpias, problemas, res = validar(_leer(a.ruta))
        print(informe(limpias, problemas, res))
        if not limpias:
            raise ErrorObjeciones("no queda ninguna objeción válida")
        if a.cmd == "volcar":
            cliente = volcar(limpias, _leer(a.cliente))
            with open(a.cliente, "w", encoding="utf-8") as fh:
                json.dump(cliente, fh, indent=1, ensure_ascii=False)
                fh.write("\n")
            print("Volcadas %d objeciones en %s" % (len(limpias), a.cliente))
    except ErrorObjeciones as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
