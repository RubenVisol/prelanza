#!/usr/bin/env python3
"""Calibración del panel con casos reales. Solo librería estándar, sin red.

Un panel simulado dice que compra más gente de la que compra de verdad. Cuánto
más depende de tu sector y de tu forma de vender, y solo se sabe comparando: cada
vez que tengas el resultado real de una oferta que también pasaste por el panel,
regístralo aquí.

    python3 calibrar.py anadir --nombre "Salones, recepcionista IA" --simulada 0.30 --personas 120 --ventas 0
    python3 calibrar.py ver
    python3 calibrar.py quitar "Salones, recepcionista IA"
    python3 calibrar.py embudo --dir panel --gasto 200 --impresiones 31000 --clics 410 --registros 17

`embudo` guarda los números reales de un test con anuncios (panel/real.json). El informe los
usa como cuarto escenario («con los datos reales») y como preset de la mesa de mezclas, y
los pone al lado de lo que suponía el plan y de las medias del mercado.

--simulada es la compra ESTRICTA que dio el panel (solo «pagaría hoy»), de 0 a 1.
--personas son las personas reales que vieron esa misma oferta; --ventas, las que pagaron.

El factor es (suma de tasas reales) / (suma de tasas simuladas). Con menos de 3
casos se enseña pero no se aplica: un solo caso no calibra nada.
"""

import argparse
import json
import os
import sys

MINIMO = 3


class ErrorCalibracion(Exception):
    pass


def _ruta(d):
    return os.path.join(d, "calibracion.json")


def cargar(d):
    try:
        with open(_ruta(d), encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {"casos": []}
    except json.JSONDecodeError as e:
        raise ErrorCalibracion("calibracion.json no es JSON válido: %s" % e)


def resumen(casos):
    utiles = [c for c in casos if c["simulada"] > 0]
    # Un caso en el que el panel dijo 0 no sirve para calcular un factor, pero no se esconde:
    # si en la realidad hubo ventas, el panel está mal calibrado y no se puede corregir con un número.
    ceros = [c for c in casos if c["simulada"] <= 0]
    fallos = [c for c in ceros if c["real"] > 0]
    out = {"casos": len(utiles), "aplicable": False, "factor": None, "factor_min": None, "factor_max": None,
           "personas": sum(c["personas"] for c in utiles), "ceros": len(ceros), "ceros_con_ventas": len(fallos),
           "aviso": ("En %d caso(s) el panel dijo 0 y en la realidad hubo ventas: el panel se queda corto y no se "
                     "corrige con un factor. Revisa el instrumento." % len(fallos)) if fallos else None}
    if not utiles:
        return out
    out["factor"] = sum(c["real"] for c in utiles) / sum(c["simulada"] for c in utiles)
    ratios = [c["real"] / c["simulada"] for c in utiles]
    out["factor_min"], out["factor_max"] = min(ratios), max(ratios)
    out["aplicable"] = len(utiles) >= MINIMO and not fallos
    return out


def guardar(d, datos):
    datos["resumen"] = resumen(datos["casos"])
    os.makedirs(d, exist_ok=True)
    with open(_ruta(d), "w", encoding="utf-8") as fh:
        json.dump(datos, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    return datos


def anadir(d, nombre, simulada, personas, ventas, nota=""):
    if not nombre.strip():
        raise ErrorCalibracion("el caso necesita un nombre")
    if not 0 <= simulada <= 1:
        raise ErrorCalibracion("--simulada va de 0 a 1 (0.30 = 30 %)")
    if personas < 1:
        raise ErrorCalibracion("--personas tiene que ser 1 o más")
    if not 0 <= ventas <= personas:
        raise ErrorCalibracion("--ventas va de 0 al número de personas")
    datos = cargar(d)
    datos["casos"] = [c for c in datos["casos"] if c["nombre"] != nombre]
    datos["casos"].append({"nombre": nombre, "simulada": simulada, "personas": personas, "ventas": ventas,
                           "real": ventas / float(personas), "nota": nota})
    return guardar(d, datos)


def quitar(d, nombre):
    datos = cargar(d)
    antes = len(datos["casos"])
    datos["casos"] = [c for c in datos["casos"] if c["nombre"] != nombre]
    if len(datos["casos"]) == antes:
        raise ErrorCalibracion("no hay ningún caso llamado %r" % nombre)
    return guardar(d, datos)


def informe(datos):
    r = resumen(datos["casos"])
    pct = lambda x: ("%.1f%%" % (x * 100)).replace(".", ",")
    f2 = lambda x: ("%.2f" % x).replace(".", ",")
    L = ["# Calibración del panel", ""]
    if not datos["casos"]:
        return "\n".join(L + ["Todavía no hay ningún caso real. Mientras tanto, la compra del panel es un techo."]) + "\n"
    L += ["| caso | panel (estricta) | personas reales | ventas | real | real / panel |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for c in datos["casos"]:
        L.append("| %s | %s | %d | %d | %s | %s |" % (
            c["nombre"], pct(c["simulada"]), c["personas"], c["ventas"], pct(c["real"]),
            f2(c["real"] / c["simulada"]) if c["simulada"] > 0 else "—"))
    L.append("")
    if r["factor"] is None:
        L.append("Ningún caso tiene compra simulada mayor que cero, así que no hay factor.")
    elif r["aplicable"]:
        L.append("**Factor: %s** (entre %s y %s según el caso), con %d casos y %d personas reales. El panel lo "
                 "aplica desde ahora: compra estricta × %s." % (f2(r["factor"]), f2(r["factor_min"]), f2(r["factor_max"]), r["casos"], r["personas"], f2(r["factor"])))
    else:
        L.append("Factor provisional: %s, con %d de %d casos. **Aún no se aplica**: con tan pocos casos sería "
                 "engañarse. Sí te dice hacia dónde se equivoca el panel contigo." % (f2(r["factor"]), r["casos"], MINIMO))
    pocos = [c["nombre"] for c in datos["casos"] if c["personas"] < 30]
    if pocos:
        L += ["", "Con menos de 30 personas reales el dato es muy ruidoso: %s." % ", ".join(pocos)]
    L += ["", "_El panel y el caso real tienen que ser la misma oferta, al mismo precio y a un público parecido. Si "
              "en la vida real llegaste en frío y sin confianza, parte de la diferencia es del canal, no de la oferta._"]
    return "\n".join(L) + "\n"


def embudo_real(d, gasto, impresiones, clics, registros, contestan=None, demos=None, clientes=None, nota=""):
    """Números reales de un test con anuncios -> panel/real.json, con los parámetros que usa el informe."""
    if gasto <= 0 or impresiones <= 0:
        raise ErrorCalibracion("hacen falta el gasto y las impresiones, mayores que cero")
    for nombre, a, b in (("clics", clics, impresiones), ("registros", registros, clics), ("contestan", contestan, registros),
                         ("demos", demos, contestan), ("clientes", clientes, demos)):
        if a is not None and (a < 0 or (b is not None and a > b)):
            raise ErrorCalibracion("%s no puede ser negativo ni mayor que el paso anterior" % nombre)
    pct = lambda a, b: round(100.0 * a / b, 2) if (a is not None and b) else None
    p = {"cpm": round(gasto / impresiones * 1000, 2), "ctr": pct(clics, impresiones), "conversion": pct(registros, clics),
         "contestan": pct(contestan, registros), "demo": pct(demos, contestan), "cierre": pct(clientes, demos)}
    datos = {"gasto": gasto, "impresiones": impresiones, "clics": clics, "registros": registros, "contestan": contestan,
             "demos": demos, "clientes": clientes, "cpl": round(gasto / registros, 2) if registros else None,
             "parametros": {k: v for k, v in p.items() if v is not None}, "nota": nota}
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "real.json"), "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=1)
    return datos


def main(argv=None):
    ap = argparse.ArgumentParser(description="Calibra el panel con casos reales.")
    ap.add_argument("--dir", default="panel")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("anadir")
    a.add_argument("--nombre", required=True)
    a.add_argument("--simulada", type=float, required=True)
    a.add_argument("--personas", type=int, required=True)
    a.add_argument("--ventas", type=int, required=True)
    a.add_argument("--nota", default="")
    sub.add_parser("ver")
    e = sub.add_parser("embudo", help="números reales de un test con anuncios")
    e.add_argument("--gasto", type=float, required=True)
    e.add_argument("--impresiones", type=int, required=True)
    e.add_argument("--clics", type=int, required=True)
    e.add_argument("--registros", type=int, required=True)
    e.add_argument("--contestan", type=int)
    e.add_argument("--demos", type=int)
    e.add_argument("--clientes", type=int)
    e.add_argument("--nota", default="")
    q = sub.add_parser("quitar")
    q.add_argument("nombre")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "anadir":
            datos = anadir(args.dir, args.nombre, args.simulada, args.personas, args.ventas, args.nota)
        elif args.cmd == "quitar":
            datos = quitar(args.dir, args.nombre)
        elif args.cmd == "embudo":
            r = embudo_real(args.dir, args.gasto, args.impresiones, args.clics, args.registros,
                            args.contestan, args.demos, args.clientes, args.nota)
            print("Guardado %s/real.json. Coste por registro real: %s. Parámetros: %s" % (
                args.dir, r["cpl"], ", ".join("%s %s" % kv for kv in r["parametros"].items())))
            print("Vuelve a generar el informe: el escenario «con los datos reales» sale solo.")
            return 0
        else:
            datos = cargar(args.dir)
        print(informe(datos))
    except ErrorCalibracion as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
