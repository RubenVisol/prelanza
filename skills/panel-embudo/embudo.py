#!/usr/bin/env python3
"""Embudo de una campaña con lista de espera. Solo librería estándar, sin red.

El panel normal pregunta «¿pagarías hoy?». Una lista de espera no vende nada hoy:
pide un clic, luego un email, luego contestar a una persona del equipo, luego una
llamada y, al final, pagar. Este script hace esas cinco preguntas a los MISMOS
compradores de la última ronda del panel y cuenta cuántos llegan a cada paso.

    python3 embudo.py iniciar --campana panel/campana.json
    python3 embudo.py encargos [--tanda 10]
    python3 embudo.py comprobar
    python3 embudo.py guardar C003 < respuesta.txt
    python3 embudo.py recuento
    python3 embudo.py economia          # qué significan esas tasas con tu presupuesto
    python3 embudo.py comparar          # antes y después entre dos rondas

Cada paso se pregunta POR SEPARADO y en condicional: «supón que has llegado hasta
aquí; ¿das el siguiente paso?». En la vida real quien está en la página ya tocó el
anuncio, y quien recibe el mensaje del equipo ya dejó su email: preguntarlo en frío
a todo el panel da cero en todos los pasos y no enseña nada. Lo que sale es, de
cada paso, qué parte de quienes llegan seguiría. Solo cuenta el sí (5); el
«probablemente sí» (4) va aparte, como en el panel.

Lo que este panel NO puede medir es cuánta gente toca un anuncio en frío: eso es
del orden del 1 % y no se ve con 20 ni con 100 compradores. El coste por registro
sale de la campaña real o de datos de mercado con su fuente, no de aquí.

El script nunca responde por un comprador. Son compradores simulados: las tasas son
un techo y sirven para ver en qué paso se rompe el embudo, no para prever ventas.
"""

import argparse
import json
import math
import os
import sys

PASOS = [
    ("clic", "Toca el anuncio"),
    ("registro", "Deja su email"),
    ("contacto", "Contesta al equipo"),
    ("llamada", "Acepta la llamada"),
    ("pago", "Paga el primer mes"),
]
CLAVES = [p[0] for p in PASOS]
FRENOS = ["anuncio", "pagina", "contacto", "llamada", "pago", "ninguno"]
CANALES = ["whatsapp", "email", "llamada", "ninguno"]
CAMPOS = set(CLAVES) | {"id", "freno_paso", "freno"}
TANDA = 10


class ErrorEmbudo(Exception):
    pass


def _leer_json(ruta):
    with open(ruta, encoding="utf-8") as fh:
        return json.load(fh)


def _escribir_json(ruta, obj):
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
        fh.write("\n")


def numero(v):
    """Lee un importe como lo escribe la gente: 12,50 · 1.250,00 · 997 €."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = "".join(ch for ch in str(v) if ch.isdigit() or ch in ",.-")
    if not any(ch.isdigit() for ch in s):
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _ultima_ronda(d):
    base = os.path.join(d, "rondas")
    rs = sorted(r for r in (os.listdir(base) if os.path.isdir(base) else [])
                if os.path.exists(os.path.join(base, r, "fichas.json")))
    if not rs:
        raise ErrorEmbudo("no hay ninguna ronda del panel: pasa primero /panel-compradores (panel.py iniciar)")
    return rs[-1]


def validar_campana(c):
    for k in ("anuncio", "pagina", "seguimiento"):
        if not str(c.get(k, "")).strip():
            raise ErrorEmbudo("a la campaña le falta «%s» (el texto que ve el comprador en ese paso)" % k)
    precio = c.get("precio")
    if precio is not None and numero(precio) is None:
        raise ErrorEmbudo("«precio» tiene que ser un número, o null si todavía no hay precio")
    return c


def dir_embudo(d, ronda=None):
    ronda = ronda or _ultima_ronda(d)
    return os.path.join(d, "rondas", ronda, "embudo"), ronda


def iniciar(d, ruta_campana, ronda=None):
    try:
        campana = validar_campana(_leer_json(ruta_campana))
    except FileNotFoundError:
        raise ErrorEmbudo("no existe %s" % ruta_campana)
    ed, ronda = dir_embudo(d, ronda)
    fichas = _leer_json(os.path.join(d, "rondas", ronda, "fichas.json"))
    panel = _leer_json(os.path.join(d, "rondas", ronda, "panel.json"))
    if os.path.isdir(os.path.join(ed, "respuestas")) and os.listdir(os.path.join(ed, "respuestas")):
        raise ErrorEmbudo("la ronda %s ya tiene respuestas de embudo; abre otra ronda del panel para repetirlo" % ronda)
    _escribir_json(os.path.join(ed, "estado.json"),
                   {"ronda": ronda, "n": len(fichas), "campana": campana, "cliente": panel["cliente"]})
    os.makedirs(os.path.join(ed, "encargos"), exist_ok=True)
    os.makedirs(os.path.join(ed, "respuestas"), exist_ok=True)
    return ronda, len(fichas)


def cargar(d, ronda=None):
    ed, ronda = dir_embudo(d, ronda)
    try:
        estado = _leer_json(os.path.join(ed, "estado.json"))
    except FileNotFoundError:
        raise ErrorEmbudo("el embudo no está iniciado: embudo.py iniciar --campana panel/campana.json")
    fichas = _leer_json(os.path.join(d, "rondas", ronda, "fichas.json"))
    return ed, ronda, estado, fichas


ENCARGO = """Eres un comprador simulado en un panel. Alguien quiere saber, antes de gastar dinero en anuncios, en qué paso se rompe su campaña con personas como tú. Tu respuesta solo sirve si es sincera y es la tuya: ni un sí por educación ni un no por sistema. Hay gente que se apunta a estas cosas y gente que no; decide cuál eres tú en cada paso, con tu situación.

=== QUIÉN ERES ===
{nombre}, {edad} años. {segmento}. {etiqueta_ingresos}: unos {ingresos_txt} al año.
Cómo compras: {comportamiento}. {comportamiento_como}
{linea_contexto}{linea_duda}
Eres una de estas personas: {objetivo}.
=== FIN ===

Son cinco momentos. Cada uno se contesta POR SEPARADO: en cada paso, da por hecho que has llegado hasta ahí, aunque en el paso anterior hubieras dicho que no. Así se ve qué paso falla, no solo el primero.

=== 1 · EL ANUNCIO (te sale haciendo scroll) ===
{anuncio}

=== 2 · LA PÁGINA (supón que has tocado el anuncio y la estás leyendo) ===
{pagina}

=== 3 y 4 · EL SEGUIMIENTO (supón que dejaste tu email hace unos días) ===
{seguimiento}

=== 5 · EL DÍA QUE SALE (supón que sigues en la lista y, si te la ofrecieron, hiciste la llamada) ===
{oferta_final}
=== FIN ===

No inventes datos del negocio que no estén escritos arriba. Si te falta información para dar un paso, eso es un motivo para no darlo: dilo. Que algo te parezca bien es un 3 o un 4; un 5 es que lo harías de verdad en ese momento.

Crea el archivo {salida} con tu herramienta de escribir archivos (no te limites a imprimir la respuesta) y pon dentro SOLO este JSON, sin bloque de código ni nada más:
{{
  "id": "{id}",
  "clic": del 1 al 5, si tocarías el anuncio para ver más (1 = sigo de largo · 2 = probablemente no · 3 = quizá · 4 = probablemente sí · 5 = sí, lo toco),
  "registro": del 1 al 5, ya en la página, si dejarías tu email (misma escala; 5 = sí, lo dejo en ese momento),
  "opcion": {opciones_txt},
  "contacto": del 1 al 5, ya en la lista, si contestarías cuando te escriba o te llame alguien del equipo (5 = sí, contesto),
  "llamada": del 1 al 5, si aceptarías la llamada o la demostración que te proponen (5 = sí, la reservo),
  "pago": del 1 al 5, el día que sale, si pagarías el primer mes (5 = sí, pago),
  "canal_preferido": uno de {canales}, por dónde preferirías que te hablaran,
  "precio_max": lo máximo que pagarías, en {moneda} {periodo} (un número; 0 si no pagarías nada),
  "freno_paso": uno de {frenos}, el primer momento en el que tú, de verdad, te bajarías (ninguno si llegarías hasta pagar),
  "freno": "por qué te bajas ahí, en una o dos frases, con tu forma de hablar",
  "que_me_haria_seguir": "lo único que te haría dar ese paso, o vacío"
}}
"""


def _entero(v):
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 5:
        return None
    return v


def _problema(ruta, cid):
    """None si la respuesta vale; si no, una frase corta con el problema."""
    if not os.path.exists(ruta):
        return "falta"
    try:
        a = _leer_json(ruta)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return "no es JSON válido"
    if not isinstance(a, dict):
        return "no es un objeto JSON"
    faltan = CAMPOS - set(a)
    if faltan:
        return "falta " + ", ".join(sorted(faltan))
    if a.get("id") != cid:
        return "el id es %r y debería ser %s" % (a.get("id"), cid)
    for k in CLAVES:
        if _entero(a.get(k)) is None:
            return "«%s» tiene que ser un entero del 1 al 5" % k
    if a.get("freno_paso") not in FRENOS:
        return "freno_paso %r no es uno de %s" % (a.get("freno_paso"), ", ".join(FRENOS))
    return None


def escribir_encargos(d, tanda=TANDA):
    ed, _, estado, fichas = cargar(d)
    cli, cam = estado["cliente"], estado["campana"]
    moneda = cam.get("moneda") or cli.get("moneda", "€")
    precio = numero(cam.get("precio"))
    periodo = cam.get("periodo", "al mes")
    if str(cam.get("oferta_final", "")).strip():
        oferta_final = cam["oferta_final"].strip()
    elif precio is not None:
        oferta_final = "Ya se puede usar. Cuesta %s %s %s." % (("%g" % precio).replace(".", ","), moneda, periodo)
    else:
        oferta_final = "Ya se puede usar. El precio no se ha dicho en ningún momento antes de este día."
    opciones = cam.get("opciones") or []
    opciones_txt = ("una de %s, la que elegirías en el formulario («ninguna» si no lo rellenas)"
                    % " / ".join('"%s"' % o for o in list(opciones) + ["ninguna"])) if opciones else '"" (no hay nada que elegir)'
    pendientes = []
    for f in fichas:
        salida = os.path.join(ed, "respuestas", f["id"] + ".json")
        if _problema(salida, f["id"]) is None:
            continue
        if f.get("duda"):
            linea_duda = 'Lo primero que se te pasa por la cabeza con una oferta así: "%s"' % f["duda"]
        else:
            linea_duda = ("Nadie te ha dicho qué pensar de esto. Si algo te frena, es una duda tuya: "
                          "búscala en tu situación, no en lo que suelen decir los anuncios.")
        texto = ENCARGO.format(
            anuncio=cam["anuncio"].strip(), pagina=cam["pagina"].strip(), seguimiento=cam["seguimiento"].strip(),
            oferta_final=oferta_final, opciones_txt=opciones_txt, objetivo=cli["objetivo"],
            salida=os.path.abspath(salida), moneda=moneda, periodo=periodo,
            etiqueta_ingresos=cli.get("etiqueta_ingresos", "Ingresos"),
            ingresos_txt="%s %s" % ("{:,}".format(f["ingresos"]).replace(",", "."), cli.get("moneda", "€")),
            linea_contexto=("Tu día a día: %s.\n" % f["contexto"]) if f.get("contexto") else "",
            linea_duda=linea_duda, canales=" / ".join(CANALES), frenos=" / ".join(FRENOS),
            **{k: f[k] for k in ("id", "nombre", "edad", "segmento", "comportamiento", "comportamiento_como")})
        ruta = os.path.join(ed, "encargos", f["id"] + ".md")
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(texto)
        pendientes.append((f["id"], os.path.abspath(ruta)))
    return [pendientes[i:i + tanda] for i in range(0, len(pendientes), tanda)]


def guardar(d, cid, texto):
    """Archiva la respuesta PROPIA de un comprador que la imprimió en vez de escribirla."""
    ed, _, _, fichas = cargar(d)
    if cid not in {f["id"] for f in fichas}:
        raise ErrorEmbudo("no hay ningún comprador %s en este panel" % cid)
    ini = texto.find("{")
    if ini < 0:
        raise ErrorEmbudo("no hay ningún objeto JSON en la respuesta")
    try:
        obj, _ = json.JSONDecoder().raw_decode(texto[ini:])
    except json.JSONDecodeError as e:
        raise ErrorEmbudo("el JSON de la respuesta no se puede leer: %s" % e)
    ruta = os.path.join(ed, "respuestas", cid + ".json")
    _escribir_json(ruta, obj)
    prob = _problema(ruta, cid)
    if prob:
        os.remove(ruta)
        raise ErrorEmbudo("la respuesta de %s no vale (%s); vuelve a lanzar su encargo" % (cid, prob))
    return ruta


def comprobar(d):
    ed, _, _, fichas = cargar(d)
    return [(f["id"], p) for f in fichas
            for p in [_problema(os.path.join(ed, "respuestas", f["id"] + ".json"), f["id"])] if p]


# ── recuento ────────────────────────────────────────────────────────────────────
def temperatura(a):
    """Temperatura que tendría como lead si estuviera en la lista."""
    if a["contacto"] >= 5 and a["llamada"] >= 4:
        return "caliente"
    if a["contacto"] >= 3:
        return "templado"
    return "frio"


def recuento(d, ronda=None):
    ed, ronda, estado, fichas = cargar(d, ronda)
    filas, fuera = [], []
    for f in fichas:
        ruta = os.path.join(ed, "respuestas", f["id"] + ".json")
        p = _problema(ruta, f["id"])
        if p:
            fuera.append((f["id"], p))
            continue
        a = _leer_json(ruta)
        fila = dict(f, **{k: v for k, v in a.items() if k != "id"})
        fila["temperatura"] = temperatura(a)
        filas.append(fila)
    if not filas:
        raise ErrorEmbudo("todavía no hay respuestas válidas: lanza primero los encargos")
    n = len(filas)
    pasos, enc, enc_amp = [], 1.0, 1.0
    for clave, nombre in PASOS:
        si = sum(1 for r in filas if r[clave] >= 5)
        amp = sum(1 for r in filas if r[clave] >= 4)
        enc *= si / n
        enc_amp *= amp / n
        pasos.append({"clave": clave, "nombre": nombre, "si": si, "amplio": amp, "tasa": si / n,
                      "tasa_amplia": amp / n, "encadenado": enc, "encadenado_amplio": enc_amp,
                      "reparto": {str(v): sum(1 for r in filas if r[clave] == v) for v in range(1, 6)}})
    temp = {t: sum(1 for r in filas if r["temperatura"] == t) for t in ("frio", "templado", "caliente")}
    frenos = {}
    for r in filas:
        frenos.setdefault(r["freno_paso"], []).append({"id": r["id"], "texto": str(r.get("freno", "")).strip()})
    opciones = {}
    for r in filas:
        o = str(r.get("opcion", "")).strip()
        if o:
            opciones[o] = opciones.get(o, 0) + 1
    canales = {}
    for r in filas:
        c = r.get("canal_preferido") if r.get("canal_preferido") in CANALES else "ninguno"
        canales[c] = canales.get(c, 0) + 1
    precios = sorted(x for x in (numero(r.get("precio_max")) for r in filas) if x is not None)
    seg = {}
    for r in filas:
        g = seg.setdefault(r["segmento"], dict({"n": 0}, **{k: 0 for k in CLAVES}))
        g["n"] += 1
        for k in CLAVES:
            g[k] += r[k] >= 4
    seguir = [str(r.get("que_me_haria_seguir", "")).strip() for r in filas if str(r.get("que_me_haria_seguir", "")).strip()]
    res = {
        "ronda": ronda, "repartidos": len(fichas), "respondieron": n, "fuera": fuera,
        "pasos": pasos, "temperatura": temp,
        "frenos": {k: frenos.get(k, []) for k in FRENOS if frenos.get(k)},
        "opciones": opciones, "canales": canales,
        "precio_max": {"n": len(precios), "mediana": _mediana(precios), "ceros": sum(1 for x in precios if x == 0),
                       "valores": precios},
        "por_segmento": seg, "que_me_haria_seguir": seguir,
        "compradores": [{k: r.get(k) for k in ("id", "nombre", "edad", "segmento", "ingresos", "comportamiento",
                                                 "duda", "duda_real", "clic", "registro", "opcion", "contacto",
                                                 "llamada", "pago", "canal_preferido", "precio_max", "freno_paso",
                                                 "freno", "que_me_haria_seguir", "temperatura")}
                        for r in filas],
        "campana": estado["campana"],
    }
    _escribir_json(os.path.join(ed, "resultados.json"), res)
    with open(os.path.join(ed, "resultados.md"), "w", encoding="utf-8") as fh:
        fh.write(resultados_md(res))
    return res


def _mediana(xs):
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def _pct(x):
    return "sin datos" if x is None else "%.0f%%" % (100 * x)


def resultados_md(res):
    n = res["respondieron"]
    L = ["# Embudo de la lista de espera · ronda %s" % res["ronda"], "",
         "%d compradores simulados. Cada paso se pregunta por separado: «si has llegado hasta aquí, ¿sigues?»." % n, "",
         "| paso | dicen que sí | de quienes llegan | con «probablemente sí» |", "| --- | ---: | ---: | ---: |"]
    for p in res["pasos"]:
        L.append("| %s | %d de %d | %s | %d (%s) |" % (p["nombre"], p["si"], n, _pct(p["tasa"]), p["amplio"], _pct(p["tasa_amplia"])))
    peor = min(res["pasos"], key=lambda p: (p["tasa_amplia"], p["tasa"]))
    L += ["", "**El paso que más gente pierde: %s.**" % peor["nombre"].lower(), "",
          "El primer paso (tocar el anuncio) no se puede medir bien con un panel pequeño: en frío lo hace del orden de 1 de cada 100. Mira los otros cuatro.",
          "", "## Temperatura de los leads", "",
          "Si los %d estuvieran en la lista: %d fríos (no contestarían), %d templados y %d calientes (contestan y aceptan la llamada)."
          % (n, res["temperatura"]["frio"], res["temperatura"]["templado"], res["temperatura"]["caliente"]),
          "", "## Dónde se bajarían de verdad y por qué", ""]
    for paso, items in res["frenos"].items():
        L.append("- **%s** (%d): %s" % (paso, len(items), " · ".join(
            "«%s» (%s)" % (i["texto"], i["id"]) for i in items[:2])))
    if res["opciones"]:
        L += ["", "## Qué elegirían en el formulario", ""] + ["- %s: %d" % kv for kv in sorted(res["opciones"].items(), key=lambda kv: -kv[1])]
    L += ["", "## Por dónde prefieren que les hablen", ""] + ["- %s: %d" % kv for kv in sorted(res["canales"].items(), key=lambda kv: -kv[1])]
    pm = res["precio_max"]
    if pm["n"]:
        L += ["", "## Lo máximo que pagarían", "",
              "Mediana de %d respuestas: %s. %d dicen que no pagarían nada." % (pm["n"], ("%g" % pm["mediana"]).replace(".", ","), pm["ceros"])]
    L += ["", "_Son compradores simulados, no clientes. Las tasas son un techo: sirven para ver en qué paso se rompe el embudo. Se confirma con la campaña real, en pequeño._", ""]
    return "\n".join(L)


def rondas_con_embudo(d):
    base = os.path.join(d, "rondas")
    return sorted(r for r in (os.listdir(base) if os.path.isdir(base) else [])
                  if os.path.exists(os.path.join(base, r, "embudo", "resultados.json")))


def _signos(suben, bajan):
    """Prueba de los signos, a dos colas: lo probable que es ese reparto si el cambio no hiciera nada."""
    n = suben + bajan
    if n == 0:
        return 1.0
    k = min(suben, bajan)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2.0 ** n)


def comparar(d, a=None, b=None):
    """Antes y después entre dos rondas del embudo (por defecto, las dos últimas)."""
    rs = rondas_con_embudo(d)
    if a is None or b is None:
        if len(rs) < 2:
            raise ErrorEmbudo("hacen falta dos rondas con embudo para comparar (hay %d)" % len(rs))
        a, b = rs[-2], rs[-1]
    A = _leer_json(os.path.join(d, "rondas", a, "embudo", "resultados.json"))
    B = _leer_json(os.path.join(d, "rondas", b, "embudo", "resultados.json"))
    pa = {c["id"]: c for c in A["compradores"]}
    pb = {c["id"]: c for c in B["compradores"]}
    comunes = sorted(set(pa) & set(pb))
    if not comunes:
        raise ErrorEmbudo("las rondas %s y %s no comparten compradores" % (a, b))
    n = len(comunes)
    pasos = []
    for clave, nombre in PASOS:
        xa, xb = [pa[i][clave] for i in comunes], [pb[i][clave] for i in comunes]
        sa, sb = sum(1 for v in xa if v >= 4), sum(1 for v in xb if v >= 4)
        suben = sum(1 for i in comunes if pb[i][clave] > pa[i][clave])
        bajan = sum(1 for i in comunes if pb[i][clave] < pa[i][clave])
        azar = _signos(suben, bajan)
        pasos.append({"clave": clave, "nombre": nombre,
                      "media_antes": sum(xa) / n, "media_despues": sum(xb) / n,
                      "si_antes": sum(1 for v in xa if v >= 5), "si_despues": sum(1 for v in xb if v >= 5),
                      "amplio_antes": sa, "amplio_despues": sb,
                      "suben": suben, "bajan": bajan, "igual": n - suben - bajan,
                      "diferencia": (sb - sa) / n, "probabilidad_de_azar": azar, "se_nota": azar < 0.05,
                      "reparto_antes": {str(v): xa.count(v) for v in range(1, 6)},
                      "reparto_despues": {str(v): xb.count(v) for v in range(1, 6)}})
    out = {"antes": a, "despues": b, "n": n, "pasos": pasos,
           "temperatura_antes": A["temperatura"], "temperatura_despues": B["temperatura"],
           "frenos_antes": {k: len(v) for k, v in A["frenos"].items()},
           "frenos_despues": {k: len(v) for k, v in B["frenos"].items()}}
    _escribir_json(os.path.join(d, "rondas", b, "embudo", "comparacion.json"), out)
    return out


def comparar_txt(c):
    L = ["Embudo: %s (antes) frente a %s (después), los mismos %d compradores." % (c["antes"], c["despues"], c["n"]), "",
         "%-22s %14s %22s %14s %s" % ("paso", "nota media", "sí o probablemente sí", "suben/bajan", "")]
    for p in c["pasos"]:
        aviso = "se nota" if p["se_nota"] else "puede ser azar"
        L.append("%-22s %5.2f -> %5.2f %12d -> %-6d %6d / %-4d %s" % (p["nombre"], p["media_antes"], p["media_despues"],
                                                                    p["amplio_antes"], p["amplio_despues"], p["suben"], p["bajan"], aviso))
    ta, tb = c["temperatura_antes"], c["temperatura_despues"]
    L += ["", "Leads calientes: %d -> %d · templados: %d -> %d · fríos: %d -> %d" % (
        ta["caliente"], tb["caliente"], ta["templado"], tb["templado"], ta["frio"], tb["frio"]),
        "", "«Se nota» cuando, de los %d compradores, suben tantos más de los que bajan que el azar lo explicaría menos de 1 vez de cada 20 (prueba de los signos). Que la nota suba no es que digan que sí: mira la columna del medio." % c["n"]]
    return "\n".join(L)


# ── economía del embudo ─────────────────────────────────────────────────────────
def economia(d, ronda=None, cpls=None):
    """Qué salen de registros, conversaciones, llamadas y ventas con el presupuesto.

    El coste por registro (CPL) NO sale del panel: es un supuesto que pones tú
    (el objetivo de la campaña, un dato tuyo o un rango de mercado con su fuente).
    Las tasas de después del registro sí salen del panel, y son un techo.
    """
    ed, ronda, estado, _ = cargar(d, ronda)
    res = _leer_json(os.path.join(ed, "resultados.json"))
    pre = estado["campana"].get("presupuesto") or {}
    anuncios = numero(pre.get("anuncios"))
    if not anuncios:
        raise ErrorEmbudo("la campaña no dice cuánto se gasta en anuncios (presupuesto.anuncios)")
    objetivo = numero(pre.get("objetivo_registros"))
    cpl_obj = numero(pre.get("cpl_objetivo"))
    escenarios = []
    if objetivo:
        escenarios.append(("El CPL que haría falta para llegar al objetivo", anuncios / objetivo))
    if cpl_obj:
        escenarios.append(("El CPL que se propone la campaña", cpl_obj))
        escenarios.append(("Si el CPL sale el doble de lo propuesto", cpl_obj * 2))
    for x in cpls or []:
        escenarios.append(("CPL de %s" % ("%g" % x).replace(".", ","), x))
    vistos, unicos = set(), []
    for nombre, cpl in escenarios:
        if round(cpl, 4) not in vistos:
            vistos.add(round(cpl, 4))
            unicos.append((nombre, cpl))
    escenarios = unicos
    tasas = {p["clave"]: p["tasa"] for p in res["pasos"][2:]}
    tasas_amp = {p["clave"]: p["tasa_amplia"] for p in res["pasos"][2:]}
    filas = []
    for nombre, cpl in escenarios:
        registros = anuncios / cpl
        fila = {"escenario": nombre, "cpl": cpl, "registros": registros}
        x, y = registros, registros
        for k in ("contacto", "llamada", "pago"):
            x *= tasas[k]
            y *= tasas_amp[k]
            fila[k], fila[k + "_amplio"] = x, y
        fila["coste_por_venta"] = (anuncios / fila["pago"]) if fila["pago"] >= 1 else None
        fila["coste_por_venta_amplio"] = (anuncios / fila["pago_amplio"]) if fila["pago_amplio"] >= 1 else None
        filas.append(fila)
    out = {"anuncios": anuncios, "objetivo_registros": objetivo, "cpl_objetivo": cpl_obj,
           "cpl_necesario": (anuncios / objetivo) if objetivo else None,
           "registros_al_cpl_objetivo": (anuncios / cpl_obj) if cpl_obj else None,
           "cuadra": (None if not (objetivo and cpl_obj) else objetivo * cpl_obj <= anuncios),
           "n": res["respondieron"],
           "tasas_tras_registro": tasas, "tasas_tras_registro_amplio": tasas_amp, "escenarios": filas}
    _escribir_json(os.path.join(ed, "economia.json"), out)
    return out


def economia_txt(e, moneda="€"):
    f = lambda x, dec=0: "—" if x is None else ("{:,.%df}" % dec).format(x).replace(",", "§").replace(".", ",").replace("§", ".")
    L = ["Anuncios: %s %s." % (f(e["anuncios"]), moneda)]
    if e["cuadra"] is False:
        L.append("LAS CUENTAS NO CUADRAN: %s registros a %s %s son %s %s, y hay %s. Con ese CPL salen %s registros; para el objetivo hace falta un CPL de %s %s."
                 % (f(e["objetivo_registros"]), f(e["cpl_objetivo"], 2), moneda, f(e["objetivo_registros"] * e["cpl_objetivo"]), moneda,
                    f(e["anuncios"]), f(e["registros_al_cpl_objetivo"]), f(e["cpl_necesario"], 2), moneda))
    L.append("Tasas después del registro, sobre %d compradores simulados (es un techo). Sí · sí o probablemente sí:" % e["n"])
    for k in ("contacto", "llamada", "pago"):
        L.append("  %s: %.0f%% · %.0f%%" % (k, 100 * e["tasas_tras_registro"][k], 100 * e["tasas_tras_registro_amplio"][k]))
    L.append("")
    L.append("El CPL es un supuesto tuyo, no sale del panel. Entre paréntesis, contando el «probablemente sí».")
    L.append("%-50s %7s %9s %14s %14s %14s" % ("escenario", "CPL", "registros", "contestan", "llamadas", "ventas"))
    par = lambda r, k: "%s (%s)" % (f(r[k]), f(r[k + "_amplio"]))
    for r in e["escenarios"]:
        L.append("%-50s %7s %9s %14s %14s %14s" % (r["escenario"][:50], f(r["cpl"], 2), f(r["registros"]),
                                                    par(r, "contacto"), par(r, "llamada"), par(r, "pago")))
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Embudo de una campaña con lista de espera.")
    ap.add_argument("--dir", default="panel", help="carpeta de trabajo (por defecto: panel)")
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("iniciar")
    p.add_argument("--campana", required=True)
    p.add_argument("--ronda")
    p = sub.add_parser("encargos")
    p.add_argument("--tanda", type=int, default=TANDA)
    sub.add_parser("comprobar")
    p = sub.add_parser("guardar")
    p.add_argument("id")
    sub.add_parser("recuento")
    p = sub.add_parser("comparar")
    p.add_argument("rondas", nargs="*")
    p = sub.add_parser("economia")
    p.add_argument("--cpl", action="append", help="un coste por registro más que quieras probar (6,5)")
    a = ap.parse_args(argv)
    try:
        if a.orden == "iniciar":
            ronda, n = iniciar(a.dir, a.campana, a.ronda)
            print("embudo de la ronda %s: %d compradores (los mismos del panel). Siguiente: embudo.py encargos" % (ronda, n))
        elif a.orden == "encargos":
            tandas = escribir_encargos(a.dir, a.tanda)
            if not tandas:
                print("no queda ningún encargo pendiente. Siguiente: embudo.py recuento")
            else:
                print("%d encargos en %d tandas de hasta %d. Lanza una tanda cada vez:" % (sum(map(len, tandas)), len(tandas), a.tanda))
                for i, t in enumerate(tandas, 1):
                    print("tanda %d: %s" % (i, " ".join("%s=%s" % x for x in t)))
        elif a.orden == "comprobar":
            mal = comprobar(a.dir)
            print("todas las respuestas están y son válidas" if not mal else "\n".join("%s: %s" % x for x in mal))
            return 1 if mal else 0
        elif a.orden == "guardar":
            print("guardada %s" % guardar(a.dir, a.id, sys.stdin.read()))
        elif a.orden == "recuento":
            res = recuento(a.dir)
            print(resultados_md(res))
        elif a.orden == "comparar":
            if len(a.rondas) not in (0, 2):
                raise ErrorEmbudo("comparar va sin rondas (las dos últimas) o con dos: comparar R01 R02")
            print(comparar_txt(comparar(a.dir, *a.rondas)))
        elif a.orden == "economia":
            e = economia(a.dir, cpls=[x for x in (numero(c) for c in a.cpl or []) if x])
            print(economia_txt(e))
    except ErrorEmbudo as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
