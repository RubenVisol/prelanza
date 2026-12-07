#!/usr/bin/env python3
"""Prueba un PRODUCTO (no una campaña) con las mismas personas simuladas: si lo probarían, si pagarían,
qué módulos contratarían y a qué precio se cae la gente.

    python3 producto.py probar  --fichas panel/rondas/R04/fichas.json --producto panel/producto.json --salida panel/producto
    python3 producto.py resumen --salida panel/producto

Cada persona ve el producto con el precio de su tamaño en varias versiones de precio (por ejemplo la mitad,
el precio previsto y uno más alto), cada versión en una llamada aparte, para que una no influya en la otra.
Que el interés baje al subir el precio es la comprobación de que la prueba distingue algo.

Necesita la API (las mismas variables que panel-embudo/motor_api.py).
"""

import argparse
import concurrent.futures as cf
import importlib.util
import json
import os
import statistics
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("motor_prod", os.path.join(os.path.dirname(AQUI), "panel-embudo", "motor_api.py"))
motor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(motor)

DECISIONES = ["si", "probable", "duda", "no"]
MOTIVOS = ["precio", "confianza", "necesidad", "momento", "esfuerzo", "terceros", "producto", "informacion", "otro", "ninguno"]

ENCARGO = """Eres una persona simulada en un panel. Alguien quiere saber, antes de lanzar su producto, qué haría de verdad una persona como tú al conocerlo. Sirve solo si contestas como esa persona: ni amable ni enfadada, con tu tiempo, tu dinero y tus costumbres.

=== QUIÉN ERES ===
{nombre}, {edad} años. {segmento}. {etiqueta}: unos {ingresos} al año.
Cómo compras: {comportamiento}. {como}
{contexto}{duda}
=== FIN ===

=== EL PRODUCTO (es lo único que sabes de él) ===
{producto}

PRECIOS PARA UN NEGOCIO DE TU TAMAÑO ({nivel}), al mes y sin IVA:
- Plan Básico: {basico}. {incluye}
- Módulos que se pueden añadir:
{modulos}
- Todo junto (Básico y todos los módulos): {completo}.
- {prueba}
=== FIN ===

Contesta con tus palabras, en primera persona, como se lo contarías a un amigo, en español de España si eres de España. No inventes funciones ni precios que no estén arriba; si te falta un dato para decidir, dilo.

Para cada decisión elige una sola palabra con este criterio estricto:
- "si": lo harías seguro, sin condiciones.
- "probable": seguramente sí, con alguna pequeña duda.
- "duda": depende de algo que ahora no sabes.
- "no": no lo harías.

Responde SOLO con este JSON, sin texto antes ni después:
{{
 "prueba": {{"texto": "si lo probarías gratis y por qué, una o dos frases", "decision": "si|probable|duda|no"}},
 "pago_basico": {{"texto": "si al acabar la prueba pagarías el Plan Básico a ese precio y por qué", "decision": "si|probable|duda|no", "motivo": "si no es un sí claro, el motivo principal: {motivos}"}},
 "modulos": ["nombres exactos de los módulos que pagarías además del básico, a esos precios; lista vacía si ninguno"],
 "completo": {{"decision": "si|probable|duda|no"}},
 "lo_que_mas_sirve": "lo que más te serviría, una frase",
 "lo_que_sobra": "lo que te sobra o no usarías, una frase (vacío si nada)",
 "lo_compara_con": "con qué lo comparas o qué usas hoy para esto, una frase",
 "precio_max_basico": lo máximo que pagarías al mes por el Plan Básico, un número (0 si nada),
 "duda_principal": "tu mayor duda, una frase"
}}
"""


def _eur(x):
    return ("%.2f" % x).rstrip("0").rstrip(".").replace(".", ",") + " €"


def _redondea(x):
    """Precios con aspecto de precio: 9, 19, 29… o 49, 99… según el tamaño."""
    if x < 10:
        return max(1, round(x))
    base = round(x / 5) * 5
    return base - 1 if base >= 10 else base


def nivel_de(ficha, producto):
    for clave, patron in producto["segmento_a_nivel"].items():
        if patron.lower() in ficha["segmento"].lower():
            return clave
    return producto.get("nivel_por_defecto") or next(iter(producto["niveles"]))


def texto(ficha, producto, variante, etiqueta="Factura el negocio"):
    nv = producto["niveles"][nivel_de(ficha, producto)]
    f = variante["factor"]
    precio = lambda x: _eur(x if f == 1 else _redondea(x * f))
    mods = "\n".join("  · %s: %s" % (m["nombre"], precio(m["precio"])) for m in nv["modulos"])
    return ENCARGO.format(
        nombre=ficha["nombre"], edad=ficha["edad"], segmento=ficha["segmento"], etiqueta=etiqueta,
        ingresos="{:,.0f} €".format(ficha["ingresos"]).replace(",", "."), comportamiento=ficha["comportamiento"],
        como=ficha.get("comportamiento_como", ""), contexto=("Ahora mismo: %s.\n" % ficha["contexto"]) if ficha.get("contexto") else "",
        duda=("Lo que más te preocupa de entrada: %s.\n" % ficha["duda"]) if ficha.get("duda") else "",
        producto=producto["descripcion"], nivel=nv["nombre"], basico=precio(nv["basico"]), incluye=nv.get("incluye", ""),
        modulos=mods, completo=precio(nv["completo"]), prueba=producto.get("prueba", ""), motivos="|".join(MOTIVOS))


def probar(fichas, producto, salida, modelo="claude-sonnet-5-5", hilos=8):
    os.makedirs(os.path.join(salida, "respuestas"), exist_ok=True)
    cli = motor.Cliente(modelo, max_tokens=1500)
    trabajos = []
    for fi in fichas:
        for v in producto["variantes"]:
            ruta = os.path.join(salida, "respuestas", "%s_%s.json" % (fi["id"], v["clave"]))
            if not os.path.exists(ruta):
                trabajos.append((fi, v, ruta))
    fallos = []

    def uno(t):
        fi, v, ruta = t
        for _ in range(3):
            try:
                o = motor._json_de(cli.pedir(texto(fi, producto, v, producto.get("etiqueta_ingresos", "Factura el negocio"))))
                for k in ("prueba", "pago_basico", "completo"):
                    if o[k]["decision"] not in DECISIONES:
                        raise ValueError("decisión no válida")
                o.update({"id": fi["id"], "variante": v["clave"], "nivel": nivel_de(fi, producto), "segmento": fi["segmento"], "nombre": fi["nombre"]})
                with open(ruta, "w", encoding="utf-8") as fh:
                    json.dump(o, fh, ensure_ascii=False, indent=1)
                return None
            except Exception as e:
                err = str(e)
        return (fi["id"], v["clave"], err)

    with cf.ThreadPoolExecutor(hilos) as ex:
        fallos = [x for x in ex.map(uno, trabajos) if x]
    return cli, len(trabajos), fallos


def resumen(salida, producto):
    rs = []
    d = os.path.join(salida, "respuestas")
    for f in sorted(os.listdir(d)):
        with open(os.path.join(d, f), encoding="utf-8") as fh:
            rs.append(json.load(fh))
    out = {"producto": producto["nombre"], "variantes": [], "n": len({r["id"] for r in rs})}
    nombres_mod = sorted({m["nombre"] for nv in producto["niveles"].values() for m in nv["modulos"]})
    for v in producto["variantes"]:
        R = [r for r in rs if r["variante"] == v["clave"]]
        if not R:
            continue
        cuenta = lambda k, vals: sum(1 for r in R if r[k]["decision"] in vals)
        pm = [r["precio_max_basico"] for r in R if isinstance(r.get("precio_max_basico"), (int, float))]
        mot = {}
        for r in R:
            if r["pago_basico"]["decision"] != "si":
                m = r["pago_basico"].get("motivo") or "otro"
                mot[m] = mot.get(m, 0) + 1
        mods = {m: sum(1 for r in R if m in (r.get("modulos") or [])) for m in nombres_mod}
        por_nivel = {}
        for nv in producto["niveles"]:
            Rn = [r for r in R if r["nivel"] == nv]
            if Rn:
                por_nivel[nv] = {"n": len(Rn), "pagaria_si": sum(1 for r in Rn if r["pago_basico"]["decision"] == "si"),
                                 "pagaria_si_o_probable": sum(1 for r in Rn if r["pago_basico"]["decision"] in ("si", "probable")),
                                 "precio_max_mediana": statistics.median([r["precio_max_basico"] for r in Rn if isinstance(r.get("precio_max_basico"), (int, float))] or [0])}
        out["variantes"].append({
            "clave": v["clave"], "nombre": v.get("nombre", v["clave"]), "factor": v["factor"], "n": len(R),
            "prueba_si": cuenta("prueba", ("si",)), "prueba_si_o_probable": cuenta("prueba", ("si", "probable")),
            "pago_si": cuenta("pago_basico", ("si",)), "pago_si_o_probable": cuenta("pago_basico", ("si", "probable")),
            "completo_si_o_probable": cuenta("completo", ("si", "probable")),
            "precio_max_mediana": statistics.median(pm) if pm else None, "motivos_no_pagar": dict(sorted(mot.items(), key=lambda x: -x[1])),
            "modulos": dict(sorted(mods.items(), key=lambda x: -x[1])), "por_nivel": por_nivel})
    vs = out["variantes"]
    out["baja_con_el_precio"] = all(vs[i]["pago_si_o_probable"] >= vs[i + 1]["pago_si_o_probable"] for i in range(len(vs) - 1)) if len(vs) > 1 else None
    with open(os.path.join(salida, "resultados.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Prueba un producto con las personas simuladas.")
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("probar")
    p.add_argument("--fichas", required=True)
    p.add_argument("--producto", required=True)
    p.add_argument("--salida", required=True)
    p.add_argument("--modelo", default="claude-sonnet-5-5")
    p.add_argument("--hilos", type=int, default=8)
    r = sub.add_parser("resumen")
    r.add_argument("--salida", required=True)
    r.add_argument("--producto", required=True)
    a = ap.parse_args(argv)
    with open(a.producto, encoding="utf-8") as fh:
        producto = json.load(fh)
    if a.orden == "probar":
        with open(a.fichas, encoding="utf-8") as fh:
            fichas = json.load(fh)
        cli, n, fallos = probar(fichas, producto, a.salida, a.modelo, a.hilos)
        print(json.dumps({"encargos": n, "fallos": fallos, "coste_usd": round(cli.coste(), 3)}, ensure_ascii=False))
        resumen(a.salida, producto)
        return 1 if fallos else 0
    print(json.dumps(resumen(a.salida, producto), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
