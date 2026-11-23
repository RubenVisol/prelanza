#!/usr/bin/env python3
"""Los números de un negocio de servicio recurrente. Solo librería estándar, sin red.

Pensado para lo que se cobra cada mes por cliente (un pack de contenido, una
agencia, un software, una cuota), no para una tienda que vende unidades sueltas.
Calcula lo que deja cada cliente, cuánto tiempo se queda, cuánto cuesta
conseguirlo, cuántos clientes hacen falta para cubrir gastos, si caben en tus
horas y cómo va la caja mes a mes durante el primer año.

    python3 economia.py panel/numeros.json --salida panel/cfo.md
    python3 economia.py panel/numeros.json --precio 797      # ¿y si cobro 797?
    python3 economia.py panel/numeros.json --baja 0.15       # ¿y si se va el 15 % cada mes?

Cada número sale de un dato que has escrito tú. Un campo que falta es un error,
nunca una suposición: una lista de costes que no está NO cuenta como cero.
"""

import argparse
import copy
import json
import math
import re
import sys

LISTAS = ("costes_por_cliente_mes", "costes_fijos_mes", "inversion_inicial")
VIDA_MAX = 36  # meses: no se proyecta más allá aunque la baja sea muy pequeña


class ErrorNumeros(Exception):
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


def _pedir(spec, campo, minimo=None, estricto=False):
    if campo not in spec or spec[campo] is None:
        raise ErrorNumeros("falta '%s'" % campo)
    v = numero(spec[campo])
    if v is None:
        raise ErrorNumeros("'%s' no es un número: %r" % (campo, spec[campo]))
    if minimo is not None and (v <= minimo if estricto else v < minimo):
        raise ErrorNumeros("'%s' tiene que ser %s %s" % (campo, "mayor que" if estricto else "al menos", minimo))
    return v


def _lista(spec, campo):
    if campo not in spec or spec[campo] is None:
        raise ErrorNumeros("falta la lista '%s'. Si de verdad no hay ninguno, escribe una lista vacía y añade "
                           "\"confirmo_listas_vacias\": true" % campo)
    items = spec[campo]
    if not isinstance(items, list):
        raise ErrorNumeros("'%s' tiene que ser una lista de {concepto, importe}" % campo)
    if not items and not spec.get("confirmo_listas_vacias"):
        raise ErrorNumeros("'%s' está vacía. Un negocio sin esos costes es raro: si es verdad, añade "
                           "\"confirmo_listas_vacias\": true" % campo)
    total, limpio = 0.0, []
    for i, it in enumerate(items):
        if not isinstance(it, dict) or "importe" not in it:
            raise ErrorNumeros("%s[%d] necesita 'importe'" % (campo, i))
        v = numero(it["importe"])
        if v is None or v < 0:
            raise ErrorNumeros("%s[%d].importe no es un número válido: %r" % (campo, i, it["importe"]))
        limpio.append({"concepto": it.get("concepto", "coste"), "importe": v, "estimado": bool(it.get("estimado"))})
        total += v
    return total, limpio


def analizar(spec, precio=None, baja=None, altas=1.0, cac=1.0):
    """Devuelve todos los números. precio/baja sustituyen; altas y cac multiplican (para los «¿y si…?»)."""
    spec = copy.deepcopy(spec)
    if precio is not None:
        spec["precio_mes"] = precio
    if baja is not None:
        spec["baja_mensual"] = baja
    p = _pedir(spec, "precio_mes", 0, estricto=True)
    var, var_items = _lista(spec, "costes_por_cliente_mes")
    fijos, fijos_items = _lista(spec, "costes_fijos_mes")
    inversion, inv_items = _lista(spec, "inversion_inicial")
    horas = _pedir(spec, "horas_por_cliente_mes", 0)
    coste_hora = numero(spec.get("coste_hora", 0)) or 0.0
    horas_disp = numero(spec.get("horas_disponibles_mes"))
    churn = _pedir(spec, "baja_mensual", 0)
    if churn >= 1:
        raise ErrorNumeros("'baja_mensual' es una proporción entre 0 y 1 (0.08 = se va el 8 % cada mes)")
    alta_cuota = numero(spec.get("cuota_alta", 0)) or 0.0
    iniciales = numero(spec.get("clientes_iniciales", 0)) or 0.0

    cap = spec.get("captacion")
    if not isinstance(cap, dict):
        raise ErrorNumeros("falta 'captacion': {\"coste_por_cliente\": X} o {\"gasto_mes\": X, \"clientes_nuevos_mes\": Y}")
    if cap.get("coste_por_cliente") is not None:
        coste_cliente = numero(cap["coste_por_cliente"])
    elif cap.get("gasto_mes") is not None and cap.get("clientes_nuevos_mes"):
        coste_cliente = (numero(cap["gasto_mes"]) or 0.0) / numero(cap["clientes_nuevos_mes"])
    else:
        raise ErrorNumeros("'captacion' necesita 'coste_por_cliente', o 'gasto_mes' con 'clientes_nuevos_mes'")
    if coste_cliente is None or coste_cliente < 0:
        raise ErrorNumeros("el coste de captación no es un número válido")
    coste_cliente *= cac

    nuevos = spec.get("clientes_nuevos_por_mes")
    if nuevos is None:
        raise ErrorNumeros("falta 'clientes_nuevos_por_mes' (12 números, uno por mes, o uno solo si es constante)")
    if not isinstance(nuevos, list):
        nuevos = [nuevos] * 12
    if len(nuevos) != 12:
        raise ErrorNumeros("'clientes_nuevos_por_mes' necesita 12 números (hay %d)" % len(nuevos))
    nuevos = [(numero(x) or 0.0) * altas for x in nuevos]

    margen = p - var - horas * coste_hora
    vida = VIDA_MAX if churn <= 0 else min(1.0 / churn, VIDA_MAX)
    ltv = margen * vida + alta_cuota
    ratio = (ltv / coste_cliente) if coste_cliente > 0 else math.inf
    neto_alta = coste_cliente - alta_cuota
    recupero = 0.0 if neto_alta <= 0 else ((neto_alta / margen) if margen > 0 else math.inf)
    equilibrio = (fijos / margen) if margen > 0 else math.inf
    capacidad = (horas_disp / horas) if (horas_disp is not None and horas > 0) else None

    meses, clientes, caja, minimo, mes_positivo, tope = [], iniciales, -inversion, -inversion, None, False
    for m in range(12):
        quedan = clientes * (1 - churn)
        entran = nuevos[m]
        if capacidad is not None and quedan + entran > capacidad:
            entran = max(0.0, capacidad - quedan)
            tope = True
        clientes = quedan + entran
        ingresos = clientes * p + entran * alta_cuota
        gastos = clientes * (var + horas * coste_hora) + fijos + entran * coste_cliente
        resultado = ingresos - gastos
        caja += resultado
        minimo = min(minimo, caja)
        if mes_positivo is None and caja >= 0:
            mes_positivo = m + 1
        meses.append({"mes": m + 1, "entran": entran, "clientes": clientes, "ingresos": ingresos,
                      "gastos": gastos, "resultado": resultado, "caja": caja, "horas": clientes * horas})
    resultado_ano = sum(x["resultado"] for x in meses)

    avisos = []
    if margen <= 0:
        avisos.append("Cada cliente te cuesta más de lo que paga: pierdes %s al mes por cliente." % _n(-margen, 2))
    if margen > 0 and ratio < 3:
        avisos.append("Cada cliente deja %s veces lo que cuesta conseguirlo; por debajo de 3 hay poco colchón." % _n(ratio))
    if not math.isinf(recupero) and recupero > 12:
        avisos.append("Tardas %.0f meses en recuperar lo que cuesta conseguir un cliente, y la vida media es de %.0f." % (recupero, vida))
    if capacidad is not None and not math.isinf(equilibrio) and equilibrio > capacidad:
        avisos.append("Necesitas %.0f clientes para cubrir gastos y solo te caben %.0f en tus horas." % (math.ceil(equilibrio), capacidad))
    if tope:
        avisos.append("El plan de altas no cabe en tus horas: algún mes se han recortado las altas a tu capacidad.")
    if resultado_ano <= 0:
        avisos.append("El primer año cierra en negativo.")
    if churn <= 0:
        avisos.append("Has puesto una baja de 0: nadie retiene al 100 %%. La vida media se ha limitado a %d meses." % VIDA_MAX)
    if coste_hora == 0 and horas > 0:
        avisos.append("Tus horas valen 0 en este cálculo. Pon 'coste_hora' para ver el margen si pagas a alguien por hacerlo.")
    estimados = [i["concepto"] for i in var_items + fijos_items + inv_items if i["estimado"]]
    if estimados:
        avisos.append("Son estimaciones, no presupuestos: %s." % ", ".join(estimados))

    return {
        "negocio": spec.get("negocio", ""), "unidad": spec.get("unidad", "cliente"), "moneda": spec.get("moneda", "$"),
        "precio_mes": p, "variable": var, "variable_items": var_items, "fijos": fijos, "fijos_items": fijos_items,
        "inversion": inversion, "inversion_items": inv_items, "horas_cliente": horas, "coste_hora": coste_hora,
        "horas_disponibles": horas_disp, "baja_mensual": churn, "cuota_alta": alta_cuota,
        "margen": margen, "margen_pct": margen / p, "vida_meses": vida, "ltv": ltv, "cac": coste_cliente,
        "ltv_cac": ratio, "recupero_meses": recupero, "equilibrio_clientes": equilibrio, "capacidad_clientes": capacidad,
        "meses": meses, "resultado_ano": resultado_ano, "caja_final": caja, "caja_minima": minimo,
        "caja_necesaria": max(0.0, -minimo), "mes_caja_positiva": mes_positivo, "clientes_fin_ano": clientes,
        "altas_recortadas": tope, "avisos": avisos,
    }


def y_si(spec):
    """Cuatro escenarios peores, para ver qué supuesto hace más daño."""
    base = analizar(spec)
    casos = [
        ("Se van el doble de clientes", dict(baja=min(0.95, base["baja_mensual"] * 2 if base["baja_mensual"] else 0.05))),
        ("Captar cuesta un 50 % más", dict(cac=1.5)),
        ("Cobras un 20 % menos", dict(precio=base["precio_mes"] * 0.8)),
        ("Entra un 30 % menos de clientes", dict(altas=0.7)),
    ]
    out = []
    for nombre, kw in casos:
        a = analizar(spec, **kw)
        out.append({"nombre": nombre, "resultado_ano": a["resultado_ano"], "ltv_cac": a["ltv_cac"],
                    "caja_necesaria": a["caja_necesaria"], "diferencia": a["resultado_ano"] - base["resultado_ano"]})
    return out


def _n(x, dec=1):
    """Número con coma decimal, como se escribe en español."""
    return ("%.*f" % (dec, x)).replace(".", ",")


def _d(x, moneda, dec=0):
    if isinstance(x, float) and math.isinf(x):
        return "nunca"
    s = ("{:,.%df}" % dec).format(x).replace(",", "§").replace(".", ",").replace("§", ".")
    return "%s %s" % (s, moneda)


def informe_md(a, escenarios):
    m = a["moneda"]
    L = ["# Los números · %s" % (a["negocio"] or "tu negocio"), ""]
    L += ["## Lo que deja un %s al mes" % a["unidad"], "", "| | |", "| --- | ---: |",
          "| Cobras | %s |" % _d(a["precio_mes"], m, 2)]
    for it in a["variable_items"]:
        L.append("| %s%s | -%s |" % (it["concepto"], " (estimado)" if it["estimado"] else "", _d(it["importe"], m, 2)))
    if a["coste_hora"]:
        L.append("| %s h de trabajo a %s | -%s |" % (_n(a["horas_cliente"]), _d(a["coste_hora"], m, 2), _d(a["horas_cliente"] * a["coste_hora"], m, 2)))
    L.append("| **Te queda** | **%s (%.0f%%)** |" % (_d(a["margen"], m, 2), a["margen_pct"] * 100))
    rec = "nunca" if math.isinf(a["recupero_meses"]) else "%s meses" % _n(a["recupero_meses"])
    rat = "sin coste de captación" if math.isinf(a["ltv_cac"]) else "%s veces" % _n(a["ltv_cac"])
    eq = "nunca" if math.isinf(a["equilibrio_clientes"]) else "%d" % math.ceil(a["equilibrio_clientes"])
    L += ["", "## Lo que vale un %s" % a["unidad"], "", "| | |", "| --- | ---: |",
          "| Se va cada mes | %.0f%% |" % (a["baja_mensual"] * 100),
          "| Se queda de media | %s meses |" % _n(a["vida_meses"]),
          "| Deja en toda su vida | %s |" % _d(a["ltv"], m),
          "| Cuesta conseguirlo | %s |" % _d(a["cac"], m),
          "| Deja frente a lo que cuesta | %s |" % rat,
          "| Recuperas lo que costó en | %s |" % rec,
          "", "## Para cubrir gastos", "", "| | |", "| --- | ---: |",
          "| Gastos fijos al mes | %s |" % _d(a["fijos"], m),
          "| Clientes para cubrirlos | %s |" % eq]
    if a["capacidad_clientes"] is not None:
        L.append("| Clientes que te caben (%.0f h al mes) | %d |" % (a["horas_disponibles"], int(a["capacidad_clientes"])))
    L += ["| Inversión inicial | %s |" % _d(a["inversion"], m),
          "", "## El primer año, mes a mes", "",
          "| mes | entran | clientes | ingresos | gastos | resultado | caja | horas |",
          "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for x in a["meses"]:
        L.append("| %d | %s | %s | %s | %s | %s | %s | %.0f |" % (
            x["mes"], _n(x["entran"]), _n(x["clientes"]), _d(x["ingresos"], m), _d(x["gastos"], m),
            _d(x["resultado"], m), _d(x["caja"], m), x["horas"]))
    L += ["", "- Resultado del primer año: **%s**" % _d(a["resultado_ano"], m),
          "- Dinero que necesitas tener para aguantar el peor momento: **%s**" % _d(a["caja_necesaria"], m),
          "- La caja vuelve a positivo: **%s**" % ("mes %d" % a["mes_caja_positiva"] if a["mes_caja_positiva"] else "no en el primer año"),
          "- Clientes al acabar el año: **%.0f**" % a["clientes_fin_ano"],
          "", "## ¿Y si sale peor?", "", "| supuesto | resultado del año | cambio | deja / cuesta | caja necesaria |",
          "| --- | ---: | ---: | ---: | ---: |"]
    for e in escenarios:
        L.append("| %s | %s | %s | %s | %s |" % (
            e["nombre"], _d(e["resultado_ano"], m), _d(e["diferencia"], m),
            "∞" if math.isinf(e["ltv_cac"]) else _n(e["ltv_cac"]), _d(e["caja_necesaria"], m)))
    if a["avisos"]:
        L += ["", "## Avisos", ""] + ["- %s" % x for x in a["avisos"]]
    L += ["", "_Proyección hecha con tus datos, no una previsión. Los ingresos van antes de impuestos. No es "
              "asesoramiento financiero, fiscal ni legal: que un asesor revise la estructura y los impuestos antes de mover dinero._"]
    return "\n".join(L) + "\n"


def leer(ruta):
    try:
        with open(ruta, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        raise ErrorNumeros("no existe %s" % ruta)
    except json.JSONDecodeError as e:
        raise ErrorNumeros("%s no es JSON válido: %s" % (ruta, e))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Los números de un negocio de servicio recurrente.")
    ap.add_argument("numeros")
    ap.add_argument("--salida")
    ap.add_argument("--precio", help="probar otro precio mensual")
    ap.add_argument("--baja", help="probar otra baja mensual (0.15 = 15 %%)")
    a = ap.parse_args(argv)
    try:
        spec = leer(a.numeros)
        if a.precio is not None:
            spec["precio_mes"] = numero(a.precio)
        if a.baja is not None:
            spec["baja_mensual"] = numero(a.baja)
        texto = informe_md(analizar(spec), y_si(spec))
    except ErrorNumeros as e:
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
