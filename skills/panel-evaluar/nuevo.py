#!/usr/bin/env python3
"""Arranca la carpeta panel/ de un cliente nuevo a partir de una plantilla, y comprueba que esté lista.

    python3 nuevo.py tipos
    python3 nuevo.py crear --tipo infoproducto-curso --dir panel
    python3 nuevo.py comprobar --dir panel

`crear` copia la plantilla sin pisar nada que ya exista. `comprobar` busca lo que falta
(cada «RELLENAR»), valida los archivos con las mismas reglas que el panel y el embudo, y
avisa si el público de la campaña no es el de quien de verdad usa o compraría el producto:
es el error más caro que puede tener un lanzamiento, y el panel no lo ve por sí solo
(simula al público que le das).
"""

import argparse
import importlib.util
import json
import os
import re
import shutil
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
PLANTILLAS = os.path.join(RAIZ, "plantillas")
MARCA = "RELLENAR"


def _modulo(skill, archivo):
    spec = importlib.util.spec_from_file_location(archivo.replace(".", "_"), os.path.join(RAIZ, "skills", skill, archivo))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def tipos():
    return sorted(t for t in os.listdir(PLANTILLAS) if os.path.isdir(os.path.join(PLANTILLAS, t)))


def crear(tipo, d):
    if tipo not in tipos():
        raise SystemExit("tipo desconocido: %s. Hay: %s" % (tipo, ", ".join(tipos())))
    os.makedirs(d, exist_ok=True)
    hechos, saltados = [], []
    for f in sorted(os.listdir(os.path.join(PLANTILLAS, tipo))):
        dst = os.path.join(d, f)
        if os.path.exists(dst):
            saltados.append(f)
            continue
        shutil.copy(os.path.join(PLANTILLAS, tipo, f), dst)
        hechos.append(f)
    return hechos, saltados


def _pendientes(obj, ruta=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.startswith("_"):
                continue
            yield from _pendientes(v, "%s.%s" % (ruta, k) if ruta else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _pendientes(v, "%s[%d]" % (ruta, i))
    elif isinstance(obj, str) and MARCA in obj:
        yield ruta


def comprobar(d):
    """Devuelve (faltas, avisos). Faltas: impiden empezar. Avisos: hay que hablarlos con el cliente."""
    faltas, avisos = [], []
    for f in ("oferta.md", "cliente.json"):
        if not os.path.exists(os.path.join(d, f)):
            faltas.append("falta %s" % f)
    if faltas:
        return faltas, avisos
    with open(os.path.join(d, "oferta.md"), encoding="utf-8") as fh:
        oferta = fh.read()
    for n, linea in enumerate(oferta.splitlines(), 1):
        if MARCA in linea:
            faltas.append("oferta.md, línea %d: %s" % (n, linea.strip()[:80]))
    m = re.search(r"¿Son el mismo público\?[^:]*:\s*(.+)", oferta)
    if m and MARCA not in m.group(1) and not m.group(1).strip().lower().startswith("s"):
        avisos.append("El público de la campaña y quien de verdad usaría el producto NO son el mismo (o no se sabe): "
                      "«%s». Antes de gastar en el panel, pregunta al cliente a quién quiere venderle. "
                      "Si hay dos públicos, se pasa la oferta por los dos paneles y se comparan." % m.group(1).strip())
    for f, validar in (("cliente.json", lambda c: _modulo("panel-compradores", "panel.py").validar_cliente(c)),
                       ("campana.json", lambda c: _modulo("panel-embudo", "embudo.py").validar_campana(c))):
        ruta = os.path.join(d, f)
        if not os.path.exists(ruta):
            continue
        with open(ruta, encoding="utf-8") as fh:
            obj = json.load(fh)
        pend = list(_pendientes(obj))
        faltas += ["%s: %s" % (f, p) for p in pend]
        if not pend:
            try:
                validar(obj)
            except Exception as e:
                faltas.append("%s: %s" % (f, e))
        if f == "cliente.json":
            for s in obj.get("segmentos", []):
                if s.get("ingresos") and all(isinstance(x, (int, float)) for x in s["ingresos"]) and s["ingresos"][0] > s["ingresos"][1]:
                    faltas.append("cliente.json: en «%s» el mínimo de ingresos es mayor que el máximo" % s.get("nombre"))
            if obj.get("_aviso"):
                avisos.append("cliente.json: los pesos e ingresos de los segmentos son supuestos hasta que el cliente los confirme "
                              "(borra «_aviso» cuando lo estén).")
    if not os.path.exists(os.path.join(d, "campana.json")):
        avisos.append("No hay campana.json: sin campaña se puede pasar el panel de compra, pero no el embudo.")
    return faltas, avisos


def main(argv=None):
    ap = argparse.ArgumentParser(description="Arranca y comprueba la carpeta de un cliente nuevo.")
    sub = ap.add_subparsers(dest="orden", required=True)
    sub.add_parser("tipos")
    c = sub.add_parser("crear")
    c.add_argument("--tipo", required=True)
    c.add_argument("--dir", default="panel")
    k = sub.add_parser("comprobar")
    k.add_argument("--dir", default="panel")
    a = ap.parse_args(argv)
    if a.orden == "tipos":
        for t in tipos():
            with open(os.path.join(PLANTILLAS, t, "oferta.md"), encoding="utf-8") as fh:
                linea = next((x for x in fh if x.startswith("Tipo:")), "Tipo: ").strip()
            print("%-20s %s" % (t, linea[6:]))
        print("\nFormulario para el cliente: %s" % os.path.join(PLANTILLAS, "formulario.md"))
        return 0
    if a.orden == "crear":
        hechos, saltados = crear(a.tipo, a.dir)
        print("Creados en %s: %s" % (a.dir, ", ".join(hechos) or "nada"))
        if saltados:
            print("Ya existían y no se han tocado: %s" % ", ".join(saltados))
        print("Rellena cada «%s» con lo que diga el cliente y después: nuevo.py comprobar --dir %s" % (MARCA, a.dir))
        return 0
    faltas, avisos = comprobar(a.dir)
    for f in faltas:
        print("FALTA  " + f)
    for x in avisos:
        print("AVISO  " + x)
    if not faltas:
        print("Lista para empezar." + (" Habla antes los avisos con el cliente." if avisos else ""))
    return 1 if faltas else 0


if __name__ == "__main__":
    sys.exit(main())
