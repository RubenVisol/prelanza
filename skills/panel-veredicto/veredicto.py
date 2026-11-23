#!/usr/bin/env python3
"""El veredicto. Solo librería estándar, sin red.

Junta lo que escribieron las otras skills en panel/ y saca un veredicto calculado,
nunca escrito a mano:

    Listo para un test real   todas las comprobaciones con datos pasan
    Todavía no                alguna falla (se dice cuál y con qué número)
    Incompleto                faltan los números o el panel

Nunca dice «rentable»: un panel simulado y una hoja de cálculo no pueden saberlo.
Lo máximo que dice es que merece la pena gastar poco dinero en comprobarlo con
gente real, y con qué test.

    python3 veredicto.py --dir panel
    python3 veredicto.py --dir panel --comprobar        # solo imprime; sale con 0 si está listo
    python3 veredicto.py --dir panel --min-compra 0.10 --min-ratio 3 --max-recupero 12

Comprobaciones:
    1. cada cliente deja dinero                                   (numeros.json)
    2. deja al menos 3 veces lo que cuesta conseguirlo            (--min-ratio)
    3. lo que cuesta conseguirlo se recupera en 12 meses o menos  (--max-recupero)
    4. los clientes para cubrir gastos caben en tus horas
    5. el primer año no cierra en negativo
    6. compra suficiente en el panel: calibrada si hay 3 casos reales, estricta si no (--min-compra)
    7. al menos la mitad del panel descansa en objeciones reales  (--min-evidencia)

Los umbrales 2 y 3 son reglas prácticas habituales en negocios de cuota mensual,
no leyes: cámbialos si tu caso lo justifica y di por qué.
"""

import argparse
import importlib.util
import json
import math
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
SECCIONES = [  # (archivo en panel/, título, skill que lo escribe)
    ("resumen.md", "Resumen", "panel-veredicto"),
    ("objeciones.md", "Qué dice la gente de verdad", "panel-objeciones"),
    ("__panel__", "El panel de compradores", "panel-compradores"),
    ("comparacion.md", "Antes y después de cambiar la oferta", "panel-compradores"),
    ("precio.md", "Precio", "panel-precio"),
    ("cfo.md", "Los números", "panel-cfo"),
    ("calibracion.md", "Calibración con casos reales", "panel-calibrar"),
    ("test-real.md", "El test con gente real", "panel-veredicto"),
]


def _economia():
    ruta = os.path.join(AQUI, "..", "panel-cfo", "economia.py")
    spec = importlib.util.spec_from_file_location("panel_economia", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _leer(ruta):
    try:
        with open(ruta, encoding="utf-8") as fh:
            return fh.read().strip()
    except FileNotFoundError:
        return None


def _ultima_ronda(d):
    base = os.path.join(d, "rondas")
    if not os.path.isdir(base):
        return None
    rs = sorted(x for x in os.listdir(base) if re.fullmatch(r"R\d{2,}", x))
    for r in reversed(rs):
        if os.path.exists(os.path.join(base, r, "resultados.json")):
            return os.path.join(base, r)
    return None


def _n(x, dec=1):
    """Número con coma decimal, como se escribe en español."""
    return ("%.*f" % (dec, x)).replace(".", ",")


def _sin_h1(texto):
    lineas = texto.splitlines()
    if lineas and lineas[0].startswith("# "):
        lineas = lineas[1:]
    return "\n".join(("#" + l) if l.startswith("#") else l for l in lineas).strip()


def veredicto(d, min_compra=0.10, min_ratio=3.0, max_recupero=12.0, min_evidencia=0.5):
    """Devuelve (veredicto, comprobaciones, numeros, panel). comprobaciones = [(ok, texto)]."""
    checks, numeros, panel = [], None, None
    crudo = _leer(os.path.join(d, "numeros.json"))
    if crudo:
        eco = _economia()
        numeros = eco.analizar(json.loads(crudo))
        m, u = numeros["moneda"], numeros["unidad"]
        mg = numeros["margen"]
        checks.append((mg > 0, ("Cada %s deja %s %s al mes (%.0f%%)." % (u, _n(mg, 2), m, numeros["margen_pct"] * 100)) if mg > 0
                       else "Cada %s te hace PERDER %s %s al mes." % (u, _n(-mg, 2), m)))
        r = numeros["ltv_cac"]
        checks.append((r >= min_ratio, "Un %s deja %s lo que cuesta conseguirlo (el mínimo es %.0f)." % (
            u, "infinitas veces" if math.isinf(r) else "%s veces" % _n(r), min_ratio)))
        rec = numeros["recupero_meses"]
        checks.append((rec <= max_recupero, "Lo que cuesta conseguir un %s se recupera %s (el máximo es %.0f meses)." % (
            u, "nunca" if math.isinf(rec) else "en %s meses" % _n(rec), max_recupero)))
        eq, cap = numeros["equilibrio_clientes"], numeros["capacidad_clientes"]
        if cap is not None:
            checks.append((not math.isinf(eq) and eq <= cap, "Para cubrir gastos hacen falta %s clientes y te caben %d." % (
                "infinitos" if math.isinf(eq) else "%d" % math.ceil(eq), int(cap))))
        ra = numeros["resultado_ano"]
        checks.append((ra > 0, "El primer año cierra en %s%s %s." % ("" if ra > 0 else "NEGATIVO: ", "{:,.0f}".format(ra).replace(",", "."), m)))
    rd = _ultima_ronda(d)
    if rd:
        panel = json.loads(_leer(os.path.join(rd, "resultados.json")))
        cal = panel.get("calibracion") or {}
        if cal.get("factor") is not None:
            t = cal["tasa_calibrada"]
            checks.append((t >= min_compra, "Compra calibrada con %d casos reales: %.0f%% (el mínimo es %.0f%%)." % (
                cal["casos"], t * 100, min_compra * 100)))
        else:
            t = panel["tasa_compra"]
            checks.append((t >= min_compra, "%d de %d compradores simulados pagarían hoy: %.0f%% (el mínimo es %.0f%%). "
                           "Sin calibrar, es un techo." % (panel["compran"], panel["respondieron"], t * 100, min_compra * 100)))
        ev = panel.get("evidencia", {}).get("parte_real")
        if ev is not None:
            checks.append((ev >= min_evidencia, "El %.0f%% del panel descansa en objeciones reales (el mínimo es %.0f%%)." % (
                ev * 100, min_evidencia * 100)))
    if numeros is None or panel is None:
        v = "Incompleto"
    elif all(ok for ok, _ in checks):
        v = "Listo para un test real"
    else:
        v = "Todavía no"
    return v, checks, numeros, panel


def compilar(d, **kw):
    idea = _leer(os.path.join(d, "oferta.md"))
    nombre = None
    if idea and idea.splitlines()[0].startswith("# "):
        nombre = idea.splitlines()[0][2:].strip()
    v, checks, numeros, panel = veredicto(d, **kw)
    titulo = nombre or (numeros or {}).get("negocio") or (panel or {}).get("negocio") or "Tu oferta"
    L = ["# %s · Evaluación" % titulo, "", "**Veredicto: %s**" % v, ""]
    for ok, texto in checks:
        L.append("- %s %s" % ("✓" if ok else "✗", texto))
    if numeros is None:
        L.append("- Faltan los números. Pasa por `/panel-cfo` y vuelve a compilar.")
    if panel is None:
        L.append("- Falta el panel. Pasa por `/panel-compradores` y vuelve a compilar.")
    L.append("")
    if v == "Listo para un test real":
        L += ["Esto NO significa que sea rentable. Significa que nada de lo que se puede comprobar sobre el papel lo "
              "descarta, y que merece la pena gastar poco en comprobarlo con gente real.", ""]
    elif v == "Todavía no":
        L += ["Arregla primero lo que falla. Gastar en anuncios o en producción antes de eso es comprar la respuesta "
              "que ya tienes.", ""]
    if idea:
        L += ["## La oferta", "", _sin_h1(idea), ""]
    faltan = []
    for archivo, titulo_s, skill in SECCIONES:
        if archivo == "__panel__":
            rd = _ultima_ronda(d)
            texto = _leer(os.path.join(rd, "resultados.md")) if rd else None
        else:
            texto = _leer(os.path.join(d, archivo))
        if texto:
            L += ["## %s" % titulo_s, "", _sin_h1(texto), ""]
        elif archivo not in ("comparacion.md", "calibracion.md"):
            faltan.append((titulo_s, skill))
    if faltan:
        L += ["## Lo que falta", ""] + ["- %s: pasa por `/%s`" % f for f in faltan] + [""]
    L.append("_El panel son compradores simulados y los números son proyecciones hechas con tus datos. Confirma la "
             "demanda con clientes reales y los costes con presupuestos reales antes de gastar. No es asesoramiento "
             "financiero, legal ni fiscal._")
    return v, checks, "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="El veredicto, calculado con los números.")
    ap.add_argument("--dir", default="panel")
    ap.add_argument("--min-compra", type=float, default=0.10)
    ap.add_argument("--min-ratio", type=float, default=3.0)
    ap.add_argument("--max-recupero", type=float, default=12.0)
    ap.add_argument("--min-evidencia", type=float, default=0.5)
    ap.add_argument("--comprobar", action="store_true", help="solo imprime el veredicto")
    ap.add_argument("--salida", help="por defecto: <dir>/evaluacion.md")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.dir):
        print("error: no existe la carpeta %s. Empieza por /panel-evaluar." % a.dir, file=sys.stderr)
        return 2
    try:
        v, checks, texto = compilar(a.dir, min_compra=a.min_compra, min_ratio=a.min_ratio,
                                    max_recupero=a.max_recupero, min_evidencia=a.min_evidencia)
    except Exception as e:  # los errores de numeros.json llegan con su mensaje
        print("error: %s" % e, file=sys.stderr)
        return 2
    print("Veredicto: %s" % v)
    for ok, t in checks:
        print("  %s %s" % ("✓" if ok else "✗", t))
    if not a.comprobar:
        salida = a.salida or os.path.join(a.dir, "evaluacion.md")
        with open(salida, "w", encoding="utf-8") as fh:
            fh.write(texto)
        print("Escrito %s" % salida)
    return 0 if v == "Listo para un test real" else 1


if __name__ == "__main__":
    sys.exit(main())
