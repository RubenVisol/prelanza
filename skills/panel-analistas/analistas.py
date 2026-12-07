#!/usr/bin/env python3
"""Cinco analistas expertos puntúan la campaña del 0 al 10 con una rúbrica fija, por separado.

    python3 analistas.py --dir panel [--veces 3] [--modelo claude-sonnet-5-5]

Cada analista recibe SOLO los materiales de partida (oferta, público, textos literales de la
campaña, presupuesto y, si existe, la tabla de competidores de mercado.json), nunca lo que han
dicho los compradores simulados ni los hallazgos: así su opinión es independiente y sirve para
contrastar el panel. Cada analista contesta varias veces por separado para medir cuánto varía.
Escribe panel/analistas.json. Usa la API (ver panel-embudo/motor_api.py).
"""

import argparse
import concurrent.futures as cf
import importlib.util
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("motor_an", os.path.join(os.path.dirname(AQUI), "panel-embudo", "motor_api.py"))
motor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(motor)

ANALISTAS = [
    {"clave": "marketing", "nombre": "Estratega de respuesta directa",
     "rol": "Llevas 15 años haciendo campañas de captación de pago para {sector} en {mercado}.",
     "criterios": [("Claridad del mensaje", "0 = no se entiende qué es ni para quién; 5 = se entiende con esfuerzo; 10 = en tres segundos se sabe qué es, para quién y qué se gana"),
                   ("Fuerza de la oferta", "0 = no hay motivo para actuar hoy; 5 = motivo débil; 10 = una razón concreta e irresistible para apuntarse ya"),
                   ("Ajuste anuncio–página", "0 = prometen cosas distintas; 5 = coherentes pero genéricos; 10 = la página continúa exactamente la promesa del anuncio"),
                   ("Credibilidad", "0 = suena a humo; 5 = creíble a medias; 10 = pruebas concretas (demo, cifras, garantías) que eliminan la duda")]},
    {"clave": "ventas", "nombre": "Director comercial",
     "rol": "Diriges equipos comerciales (setters y closers) que venden {sector}.",
     "criterios": [("Calidad del lead que genera", "0 = curiosos sin intención; 5 = mezcla; 10 = gente con el problema y presupuesto, ya calentada"),
                   ("Plan de seguimiento", "0 = no hay o espanta; 5 = genérico; 10 = secuencia clara que calienta y lleva a una conversación pedida por el lead"),
                   ("Camino a la primera venta", "0 = no se sabe cómo ni cuándo se cobra; 5 = hay camino pero con fricción; 10 = paso a paso claro hasta el pago"),
                   ("Gestión de objeciones", "0 = ignora las dudas típicas (precio, cambio, tiempo); 5 = responde alguna; 10 = anticipa y resuelve las principales")]},
    {"clave": "finanzas", "nombre": "Analista financiero",
     "rol": "Eres analista de inversión; revisas planes de captación y la economía por cliente de {sector}.",
     "criterios": [("Coherencia del presupuesto", "0 = los objetivos no caben en el dinero; 5 = justos; 10 = cuadran con holgura y con supuestos razonables"),
                   ("Realismo de los supuestos", "0 = tasas fuera de mercado; 5 = optimistas; 10 = en línea con medias publicadas"),
                   ("Economía por cliente", "0 = no se puede calcular o no sale; 5 = sale con supuestos frágiles; 10 = precio, coste de captación y retención cuadran"),
                   ("Medición y aprendizaje", "0 = no se mide nada; 5 = se mide el final; 10 = hay hitos y un test pequeño antes de gastar todo")]},
    {"clave": "producto", "nombre": "Especialista en producto SaaS",
     "rol": "Has lanzado varios productos de {sector}; te ocupas de precio, prueba y activación.",
     "criterios": [("Precio y modelo", "0 = no hay precio ni se entiende el modelo; 5 = se intuye; 10 = precio visible, simple y justificado"),
                   ("Riesgo para el cliente", "0 = pagar a ciegas; 5 = alguna garantía; 10 = prueba, sin permanencia y salida fácil, todo visible"),
                   ("Diferencia frente a la competencia", "0 = igual que lo que ya hay; 5 = matiz; 10 = una diferencia clara y valiosa frente a las alternativas conocidas"),
                   ("Activación", "0 = no se sabe qué pasa tras apuntarse; 5 = vago; 10 = el primer valor llega rápido y está descrito")]},
    {"clave": "auditor", "nombre": "Auditor de cumplimiento y reputación",
     "rol": "Revisas campañas antes de publicarlas para evitar promesas que no se pueden cumplir, problemas legales y crisis de reputación en {mercado}.",
     "criterios": [("Promesas verificables", "0 = afirmaciones que no se pueden probar; 5 = alguna dudosa; 10 = todo lo que se dice es demostrable"),
                   ("Urgencias y fechas", "0 = urgencias falsas o fechas equivocadas; 5 = alguna imprecisa; 10 = correctas y con fuente"),
                   ("Transparencia", "0 = se oculta precio o condiciones; 5 = parcial; 10 = condiciones claras antes de pedir datos"),
                   ("Riesgo de reputación", "0 = probable queja pública (cobros, llamadas insistentes); 5 = algún riesgo; 10 = sin riesgos visibles")]},
]

SECTORES = {
    "lista-espera-saas": "software por suscripción para pequeños negocios",
    "infoproducto-curso": "cursos, mentorías e infoproductos",
    "negocio-local": "negocios locales que captan clientes con anuncios",
    "servicio-b2b": "servicios y software para empresas, con venta consultiva",
}
SECTOR_POR_DEFECTO = "software y servicios a pymes"


def sector_de(cliente):
    """cliente.json puede decir «sector» y «mercado»; si no, sale del tipo de plantilla."""
    return (cliente.get("sector") or SECTORES.get(cliente.get("_tipo"), SECTOR_POR_DEFECTO),
            cliente.get("mercado") or "España")


ENCARGO = """{rol}

Te pasan los materiales de una campaña antes de gastar el presupuesto. Evalúala con tu criterio profesional, sin ser amable ni duro por sistema: si algo está bien, dilo; si está mal, dilo.

=== LA OFERTA ===
{oferta}

=== EL PÚBLICO ===
{publico}

=== LOS TEXTOS DE LA CAMPAÑA (literales salvo lo marcado como supuesto) ===
ANUNCIO: {anuncio}
PÁGINA: {pagina}
SEGUIMIENTO: {seguimiento}
MENSAJE DEL LANZAMIENTO: {oferta_final}
PRECIO: {precio}
Partes supuestas (no estaban escritas; las montó quien prepara la evaluación): {supuestos}

=== EL PRESUPUESTO Y LOS OBJETIVOS ===
{presupuesto}
{competencia}
=== TU RÚBRICA ===
Puntúa cada criterio de 0 a 10 con estas anclas. Usa números enteros. No inventes datos que no estén arriba.
Escribe tus frases en español llano, como se lo explicarías al dueño de un bar: sin siglas ni palabras en inglés (nada de «landing», «lead», «CPL», «CTR» o «funnel»; di «la página», «persona apuntada», «lo que cuesta cada persona apuntada»).
{criterios}

Responde SOLO con este JSON, sin texto antes ni después:
{{"criterios": [{{"nombre": "...", "nota": 0-10, "por_que": "una o dos frases"}}, ...],
 "lo_mejor": "lo más fuerte de la campaña, una frase",
 "lo_peor": "lo más débil, una frase",
 "cambio_prioritario": "el único cambio que harías antes de gastar un euro, una frase"}}
"""


def materiales(d):
    J = lambda n: json.load(open(os.path.join(d, n), encoding="utf-8")) if os.path.exists(os.path.join(d, n)) else None
    camp = J("campana.json") or {}
    cli = J("cliente.json") or {}
    mer = J("mercado.json")
    oferta = open(os.path.join(d, "oferta.md"), encoding="utf-8").read() if os.path.exists(os.path.join(d, "oferta.md")) else ""
    comp = ""
    if mer and mer.get("competidores"):
        comp = "\n=== LA COMPETENCIA (precios publicados) ===\n" + "\n".join(
            "- %s: %s; prueba: %s. %s" % (c["producto"], c["precio"], c["prueba"], c.get("nota", "")) for c in mer["competidores"]) + "\n"
    pre = camp.get("presupuesto") or {}
    return dict(oferta=oferta.strip(), publico=cli.get("objetivo", ""), anuncio=camp.get("anuncio", ""), pagina=camp.get("pagina", ""),
                seguimiento=camp.get("seguimiento", ""), oferta_final=camp.get("oferta_final", ""),
                precio="no se enseña en ningún paso" if camp.get("precio") is None else "%s %s %s" % (camp["precio"], camp.get("moneda", "€"), camp.get("periodo", "")),
                supuestos=", ".join(camp.get("supuestos") or []) or "ninguna",
                presupuesto=json.dumps(pre, ensure_ascii=False), competencia=comp,
                sector=sector_de(cli)[0], mercado=sector_de(cli)[1])


def evaluar(d, veces=3, modelo="claude-sonnet-5-5", hilos=8):
    m = materiales(d)
    cli = motor.Cliente(modelo, max_tokens=3000)
    trabajos = [(a, v) for a in ANALISTAS for v in range(veces)]

    def uno(t):
        a, v = t
        crit = "\n".join("- %s: %s" % c for c in a["criterios"])
        texto = ENCARGO.format(rol=a["rol"].format(sector=m["sector"], mercado=m["mercado"]), criterios=crit, **m)
        for _ in range(3):
            try:
                o = motor._json_de(cli.pedir(texto))
                notas = {c["nombre"]: int(c["nota"]) for c in o["criterios"]}
                if len(notas) != len(a["criterios"]) or not all(0 <= x <= 10 for x in notas.values()):
                    raise ValueError("criterios incompletos")
                return a["clave"], v, o
            except Exception:
                continue
        return a["clave"], v, None

    res = {}
    with cf.ThreadPoolExecutor(hilos) as ex:
        for k, v, o in ex.map(uno, trabajos):
            res.setdefault(k, []).append(o)
    out = []
    for a in ANALISTAS:
        rs = [o for o in res.get(a["clave"], []) if o]
        if not rs:
            continue
        crits = []
        for nombre, ancla in a["criterios"]:
            ns = [next((int(c["nota"]) for c in o["criterios"] if c["nombre"] == nombre), None) for o in rs]
            ns = [x for x in ns if x is not None]
            pq = next((c["por_que"] for c in rs[0]["criterios"] if c["nombre"] == nombre), "")
            crits.append({"nombre": nombre, "ancla": ancla, "notas": ns, "media": sum(ns) / len(ns) if ns else None, "por_que": pq})
        globales = [sum(int(c["nota"]) for c in o["criterios"]) / len(o["criterios"]) for o in rs]
        out.append({"clave": a["clave"], "nombre": a["nombre"], "rol": a["rol"].format(sector=m["sector"], mercado=m["mercado"]), "veces": len(rs), "criterios": crits,
                    "nota": sum(globales) / len(globales), "min": min(globales), "max": max(globales),
                    "lo_mejor": rs[0].get("lo_mejor", ""), "lo_peor": rs[0].get("lo_peor", ""),
                    "cambio_prioritario": rs[0].get("cambio_prioritario", ""),
                    "cambios_todas": [o.get("cambio_prioritario", "") for o in rs]})
    total = {"analistas": out, "nota": sum(a["nota"] for a in out) / len(out) if out else None, "modelo": modelo, "veces": veces,
             "coste_usd": round(cli.coste(), 4), "tokens": [cli.entrada, cli.salida],
             "nota_metodo": "Cada analista solo ve la oferta, el público, los textos de la campaña, el presupuesto y los precios de la competencia. No ve lo que dijeron los compradores simulados ni los hallazgos de este informe. Cada uno contesta %d veces por separado; la nota es la media y el rango, lo que varía entre veces." % veces}
    with open(os.path.join(d, "analistas.json"), "w", encoding="utf-8") as fh:
        json.dump(total, fh, ensure_ascii=False, indent=1)
    return total


def main(argv=None):
    ap = argparse.ArgumentParser(description="Cinco analistas expertos puntúan la campaña del 0 al 10.")
    ap.add_argument("--dir", default="panel")
    ap.add_argument("--veces", type=int, default=3)
    ap.add_argument("--modelo", default="claude-sonnet-5-5")
    a = ap.parse_args(argv)
    t = evaluar(a.dir, a.veces, a.modelo)
    for x in t["analistas"]:
        print("%-38s %4.1f  (%.1f–%.1f)  · %s" % (x["nombre"], x["nota"], x["min"], x["max"], x["cambio_prioritario"]))
    print("Media: %.1f · coste %.3f $" % (t["nota"], t["coste_usd"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
