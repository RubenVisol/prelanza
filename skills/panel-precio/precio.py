#!/usr/bin/env python3
"""Rango de precio aceptable con el método Van Westendorp. Solo librería estándar, sin red.

Lee las cuatro respuestas de precio de cada comprador (demasiado barato, ganga,
caro, demasiado caro) y encuentra dónde se cruzan las curvas:

    python3 precio.py panel/rondas/R01/respuestas --precio 997
    python3 precio.py encuesta.csv --precio 12,50          # también vale un CSV de una encuesta real

El CSV lleva una fila por persona y las columnas demasiado_barato, ganga, caro,
demasiado_caro (se aceptan los nombres con «precio_» delante). Los importes se
leen como los escribe la gente: «12,50» son doce con cincuenta, no 1250.
"""

import argparse
import csv
import glob
import json
import os
import re
import sys

CLAVES = ("demasiado_barato", "ganga", "caro", "demasiado_caro")


class ErrorPrecio(Exception):
    pass


def numero(v):
    """Lee un importe como lo escribe la gente: 12,50 · 1.250,00 · 1,250.00 · $997 · 997 €."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        partes = s.split(",")
        if len(partes) == 2 and (len(partes[1]) != 3 or partes[0] in ("", "0", "-", "-0")):
            s = s.replace(",", ".")
        else:
            s = s.replace(",", "")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    elif "." in s:
        ent, dec = s.split(".")
        if len(dec) == 3 and ent not in ("", "0", "-", "-0"):
            s = ent + dec
    try:
        return float(s)
    except ValueError:
        return None


def _fila(d):
    vals = []
    for k in CLAVES:
        v = d.get("precio_" + k, d.get(k))
        x = numero(v)
        if x is None or x <= 0:
            return None
        vals.append(x)
    return tuple(vals)


def leer(ruta):
    """Devuelve (filas, descartadas). Cada fila: (demasiado_barato, ganga, caro, demasiado_caro)."""
    crudas = []
    if os.path.isdir(ruta):
        for fp in sorted(glob.glob(os.path.join(ruta, "*.json"))):
            try:
                with open(fp, encoding="utf-8") as fh:
                    crudas.append(json.load(fh))
            except (json.JSONDecodeError, UnicodeDecodeError):
                crudas.append({})
    elif os.path.isfile(ruta):
        with open(ruta, encoding="utf-8-sig", newline="") as fh:
            muestra = fh.read(2048)
            fh.seek(0)
            delim = ";" if muestra.count(";") > muestra.count(",") else ","
            for r in csv.DictReader(fh, delimiter=delim):
                crudas.append({(k or "").strip().lower(): v for k, v in r.items()})
    else:
        raise ErrorPrecio("no existe %s" % ruta)
    filas, fuera = [], 0
    for d in crudas:
        f = _fila(d) if isinstance(d, dict) else None
        if f is None or not (f[0] <= f[1] <= f[2] <= f[3]):
            fuera += 1  # incompleta o incoherente (p. ej. «caro» por debajo de «ganga»)
            continue
        filas.append(f)
    return filas, fuera


def _cruce(puntos, baja, sube):
    """Primer precio donde la curva que sube alcanza a la que baja (interpolando)."""
    ant = None
    for i, p in enumerate(puntos):
        b, s = baja(p), sube(p)
        if s >= b:
            if s == b:  # las curvas coinciden en un tramo: el cruce es el centro de ese tramo
                fin = p
                for q in puntos[i + 1:]:
                    if baja(q) != sube(q):
                        break
                    fin = q
                return (p + fin) / 2.0
            if ant is None:
                return p
            p0, b0, s0 = ant
            den = (b0 - s0) + (s - b)
            return p0 + (p - p0) * ((b0 - s0) / den) if den else p
        ant = (p, b, s)
    return None


def analizar(filas):
    if len(filas) < 5:
        raise ErrorPrecio("hacen falta al menos 5 respuestas completas y coherentes (hay %d)" % len(filas))
    n = float(len(filas))
    puntos = sorted({x for f in filas for x in f})
    muy_barato = lambda p: sum(1 for f in filas if f[0] >= p) / n   # baja al subir el precio
    ganga = lambda p: sum(1 for f in filas if f[1] >= p) / n        # baja
    caro = lambda p: sum(1 for f in filas if f[2] <= p) / n         # sube
    muy_caro = lambda p: sum(1 for f in filas if f[3] <= p) / n     # sube
    return {
        "n": len(filas),
        "minimo": _cruce(puntos, muy_barato, caro),       # por debajo, desconfían más de los que lo ven caro
        "optimo": _cruce(puntos, muy_barato, muy_caro),   # tantos lo ven sospechoso como inasumible
        "indiferencia": _cruce(puntos, ganga, caro),      # tantos lo ven ganga como caro
        "maximo": _cruce(puntos, ganga, muy_caro),        # por encima, lo rechazan más de los que lo ven ganga
        "rechazo": muy_caro, "desconfianza": muy_barato,
    }


def informe_md(a, fuera, precio=None, moneda="$"):
    d = lambda x: "sin cruce" if x is None else ("%s %s" % (("{:,.2f}".format(x)).replace(",", "§").replace(".", ",").replace("§", "."), moneda))
    L = ["# Precio · rango aceptable", "",
         "Con %d respuestas completas%s." % (a["n"], (" (%d descartadas por incompletas o incoherentes)" % fuera) if fuera else ""),
         "", "| | |", "| --- | ---: |",
         "| Suelo: por debajo desconfían | %s |" % d(a["minimo"]),
         "| Precio óptimo | %s |" % d(a["optimo"]),
         "| Precio «normal» (indiferencia) | %s |" % d(a["indiferencia"]),
         "| Techo: por encima lo rechazan | %s |" % d(a["maximo"])]
    if precio is not None:
        L += ["", "## Tu precio: %s" % d(precio), ""]
        L.append("- Lo ven inasumible: %.0f%% del panel." % (a["rechazo"](precio) * 100))
        L.append("- Les parece sospechosamente barato: %.0f%% del panel." % (a["desconfianza"](precio) * 100))
        if a["minimo"] is not None and precio < a["minimo"]:
            L.append("- Está por debajo del suelo: puedes estar dejando dinero y restando credibilidad.")
        elif a["maximo"] is not None and precio > a["maximo"]:
            L.append("- Está por encima del techo: o baja el precio, o sube el valor percibido (oferta, garantía, prueba).")
        else:
            L.append("- Está dentro del rango aceptable.")
    L += ["", "_Son precios que dicen compradores simulados, no lo que pagan clientes reales. Sirve para acotar qué "
              "precios probar, no para fijar el precio. Confírmalo con una página con precio o una preventa._"]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rango de precio aceptable (Van Westendorp).")
    ap.add_argument("ruta", help="carpeta de respuestas del panel o CSV de una encuesta")
    ap.add_argument("--precio", help="el precio que quieres comprobar")
    ap.add_argument("--moneda", default="$")
    ap.add_argument("--salida")
    a = ap.parse_args(argv)
    try:
        filas, fuera = leer(a.ruta)
        precio = numero(a.precio) if a.precio is not None else None
        if a.precio is not None and precio is None:
            raise ErrorPrecio("--precio no es un número: %r" % a.precio)
        texto = informe_md(analizar(filas), fuera, precio, a.moneda)
    except ErrorPrecio as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    if a.salida:
        with open(a.salida, "w", encoding="utf-8") as fh:
            fh.write(texto)
        print("Escrito %s" % a.salida)
    else:
        print(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
