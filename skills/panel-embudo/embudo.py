#!/usr/bin/env python3
"""Embudo de una campaña (lista de espera, captación de leads, preventa). Solo librería estándar, sin red.

Los mismos compradores de una ronda del panel recorren la campaña paso a paso (anuncio,
página, mensaje del equipo, demostración, día del lanzamiento) y en cada paso cuentan CON
SUS PALABRAS qué harían. No se les pide una nota: los modelos de lenguaje que hacen de
encuestados dan notas aplastadas e irreales cuando se les pide un número directamente.
Después, dos clasificadores que no saben de qué campaña ni de qué ronda sale cada texto
lo puntúan con una rúbrica fija, y se mide cuánto coinciden.

    python3 embudo.py iniciar --campana panel/campana.json
    python3 embudo.py encargos [--tanda 10]
    python3 embudo.py comprobar
    python3 embudo.py guardar C003 < respuesta.txt

    python3 embudo.py clasificar preparar --dirs panel panel/controles/positivo panel/controles/negativo
    python3 embudo.py clasificar encargos --evaluadores 2
    python3 embudo.py clasificar recoger

    python3 embudo.py recuento [--ronda R01]
    python3 embudo.py comparar [R01 R02]        # misma campaña dos veces = ruido; dos campañas = cambio
    python3 embudo.py economia [--cpl 6,5]

Cada paso cuenta lo que pasa DESPUÉS de llegar a él («supón que has llegado hasta aquí»).
Tocar el anuncio en frío (del orden de 1 de cada 100 personas) no se mide con un panel.
El coste por registro tampoco: es un supuesto o un dato de mercado con su fuente.

El script nunca responde por un comprador ni por un clasificador. Son compradores
simulados: el resultado sirve para ver dónde se rompe una campaña y comparar versiones,
siempre al lado de los controles, no para prever ventas.
"""

import argparse
import json
import math
import os
import random
import re
import sys

PASOS = [
    ("clic", "Pincha en el anuncio", "Ve el anuncio haciendo scroll. ¿Pincha en él para ver más?"),
    ("registro", "Deja su email", "Está leyendo la página. ¿Deja su email?"),
    ("contacto", "Contesta al equipo", "Ya está en la lista y alguien del equipo le escribe. ¿Contesta?"),
    ("llamada", "Acepta la demostración", "Le proponen una demostración o una llamada. ¿La acepta?"),
    ("pago", "Paga el primer mes", "El día que sale, con lo que sabe hasta ahí. ¿Paga?"),
]
CLAVES = [p[0] for p in PASOS]
NOMBRE = {p[0]: p[1] for p in PASOS}
PREGUNTA = {p[0]: p[2] for p in PASOS}
CANALES = ["whatsapp", "email", "llamada", "ninguno"]
MOTIVOS = ["precio", "confianza", "necesidad", "momento", "esfuerzo", "terceros", "producto", "informacion", "otro", "ninguno"]
RUBRICA = {
    5: "Lo hace: dice que lo hace, sin condiciones.",
    4: "Probablemente lo hace: lo haría, con una condición pequeña o con algo de duda.",
    3: "No lo sabe: duda de verdad; depende de algo que en ese momento no se resuelve.",
    2: "Probablemente no: lo descarta, salvo que cambie algo importante.",
    1: "No: lo descarta.",
}
TANDA = 10
LOTE = 100


class ErrorEmbudo(Exception):
    pass


# ── utilidades ──────────────────────────────────────────────────────────────────
def _leer_json(ruta):
    with open(ruta, encoding="utf-8") as fh:
        return json.load(fh)


def _escribir_json(ruta, obj):
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
        fh.write("\n")


def numero(v):
    """Lee un importe como lo escribe la gente: 12,50 · 1.250,00 · 2.400 · 1,250.00 · 997 €."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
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


def _rondas(d, con=None):
    base = os.path.join(d, "rondas")
    rs = sorted(r for r in (os.listdir(base) if os.path.isdir(base) else [])
                if os.path.exists(os.path.join(base, r, "fichas.json")))
    if con:
        rs = [r for r in rs if os.path.exists(os.path.join(base, r, "embudo", con))]
    return rs


def _ultima_ronda(d):
    rs = _rondas(d)
    if not rs:
        raise ErrorEmbudo("no hay ninguna ronda del panel en %s: reparte antes las fichas (panel.py iniciar)" % d)
    return rs[-1]


def dir_embudo(d, ronda=None):
    ronda = ronda or _ultima_ronda(d)
    return os.path.join(d, "rondas", ronda, "embudo"), ronda


# ── campaña ─────────────────────────────────────────────────────────────────────
PARTES = ("anuncio", "pagina", "seguimiento", "oferta_final")


def validar_campana(c):
    for k in ("anuncio", "pagina", "seguimiento"):
        if not str(c.get(k, "")).strip():
            raise ErrorEmbudo("a la campaña le falta «%s» (el texto que ve el comprador en ese paso)" % k)
    if c.get("precio") is not None and numero(c.get("precio")) is None:
        raise ErrorEmbudo("«precio» tiene que ser un número, o null si la campaña no enseña precio")
    if [p for p in (c.get("pasos") or CLAVES) if p not in CLAVES]:
        raise ErrorEmbudo("«pasos» solo admite: %s" % ", ".join(CLAVES))
    if [s for s in (c.get("supuestos") or []) if s not in PARTES + tuple(CLAVES)]:
        raise ErrorEmbudo("«supuestos» nombra partes de la campaña (%s) o pasos (%s)" % (", ".join(PARTES), ", ".join(CLAVES)))
    return c


def pasos_de(campana):
    return [p for p in CLAVES if p in (campana.get("pasos") or CLAVES)]


def iniciar(d, ruta_campana, ronda=None):
    try:
        campana = validar_campana(_leer_json(ruta_campana))
    except FileNotFoundError:
        raise ErrorEmbudo("no existe %s" % ruta_campana)
    ed, ronda = dir_embudo(d, ronda)
    if os.path.isdir(os.path.join(ed, "respuestas")) and os.listdir(os.path.join(ed, "respuestas")):
        raise ErrorEmbudo("la ronda %s ya tiene respuestas de embudo; abre otra ronda del panel para repetirlo" % ronda)
    fichas = _leer_json(os.path.join(d, "rondas", ronda, "fichas.json"))
    panel = _leer_json(os.path.join(d, "rondas", ronda, "panel.json"))
    _escribir_json(os.path.join(ed, "estado.json"),
                   {"ronda": ronda, "n": len(fichas), "semilla": panel.get("semilla"), "campana": campana,
                    "cliente": panel["cliente"], "instrumento": "texto-rubrica-v1"})
    os.makedirs(os.path.join(ed, "encargos"), exist_ok=True)
    os.makedirs(os.path.join(ed, "respuestas"), exist_ok=True)
    return ronda, len(fichas)


def cargar(d, ronda=None):
    ed, ronda = dir_embudo(d, ronda)
    try:
        estado = _leer_json(os.path.join(ed, "estado.json"))
    except FileNotFoundError:
        raise ErrorEmbudo("el embudo de %s no está iniciado: embudo.py iniciar --campana ..." % ronda)
    return ed, ronda, estado, _leer_json(os.path.join(d, "rondas", ronda, "fichas.json"))


# ── encargo del comprador ───────────────────────────────────────────────────────
ENCARGO = """Eres un comprador simulado en un panel. Alguien quiere saber, antes de gastar dinero, qué haría de verdad una persona como tú con su campaña. Sirve solo si contestas como lo haría esa persona: ni amable ni enfadada, con su tiempo, su dinero y sus costumbres.

=== QUIÉN ERES ===
{nombre}, {edad} años. {segmento}. {etiqueta_ingresos}: unos {ingresos_txt} al año.
Cómo compras: {comportamiento}. {comportamiento_como}
{linea_contexto}{linea_duda}
Eres una de estas personas: {objetivo}.
=== FIN ===

Vas a pasar por {n_pasos} momentos. Contesta cada uno POR SEPARADO: da por hecho que has llegado hasta ahí, aunque en el anterior te hubieras ido. Así se ve dónde falla la campaña, no solo el primer paso.

{bloques}
No inventes nada del negocio que no esté escrito arriba. Si te falta un dato para decidir, dilo.

En cada momento escribe, en primera persona y con tus palabras, qué haces exactamente y por qué, en una o dos frases. Nada de notas ni de puntuaciones: cuéntalo como se lo contarías a un amigo. Habla como habla la gente de tu país en la calle: si eres de España, en español de España (nada de expresiones de otros países ni traducidas del inglés).

Crea el archivo {salida} con tu herramienta de escribir archivos (no te limites a imprimir la respuesta) y pon dentro SOLO este JSON, sin bloque de código ni nada más:
{{
  "id": "{id}",
  "pasos": {{
{campos_pasos}
  }},
  "opcion": {opciones_txt},
  "canal_preferido": uno de {canales}, por dónde preferirías que te hablaran,
  "precio_max": lo máximo que pagarías, en {moneda} {periodo} (un número; 0 si no pagarías nada),
  "que_me_haria_seguir": "lo único que haría que dieras el paso que menos te convence, o vacío"
}}
"""

BLOQUES = {
    "clic": ("1 · EL ANUNCIO (te sale haciendo scroll)", "anuncio"),
    "registro": ("2 · LA PÁGINA (supón que has tocado el anuncio y la estás leyendo)", "pagina"),
    "contacto": ("3 · EL SEGUIMIENTO (supón que dejaste tu email hace unos días)", "seguimiento"),
    "llamada": ("4 · LA PROPUESTA DE DEMOSTRACIÓN (sigue el seguimiento de arriba)", None),
    "pago": ("5 · EL DÍA QUE SALE (supón que sigues en la lista)", "oferta_final"),
}


def _texto_encargo(f, cli, cam, salida):
    moneda = cam.get("moneda") or cli.get("moneda", "€")
    periodo = cam.get("periodo", "al mes")
    pasos = pasos_de(cam)
    textos = dict(cam, oferta_final=str(cam.get("oferta_final") or "").strip() or "Ya se puede usar y contratar.")
    bloques, campos = [], []
    for k in pasos:
        titulo, campo = BLOQUES[k]
        cuerpo = str(textos.get(campo, "")).strip() if campo else "(Es la propuesta que se describe en el seguimiento.)"
        bloques.append("=== %s ===\n%s\n=== FIN ===\nMomento «%s»: %s\n" % (titulo, cuerpo, NOMBRE[k], PREGUNTA[k]))
        campos.append('    "%s": "qué haces en el momento «%s» y por qué"' % (k, NOMBRE[k]))
    opciones = cam.get("opciones") or []
    opciones_txt = ("una de %s, la que marcarías en el formulario si te apuntaras («ninguna» si no lo harías)"
                    % " / ".join('"%s"' % o for o in list(opciones) + ["ninguna"])) if opciones else '""'
    if f.get("duda"):
        linea_duda = 'Lo primero que se te pasa por la cabeza con una oferta así: "%s"' % f["duda"]
    else:
        linea_duda = ("Nadie te ha dicho qué pensar de esto. Si algo te frena, es una duda tuya: "
                      "búscala en tu situación, no en lo que suelen decir los anuncios.")
    return ENCARGO.format(
        bloques="\n".join(bloques), campos_pasos=",\n".join(campos), n_pasos=len(pasos),
        opciones_txt=opciones_txt, objetivo=cli["objetivo"], salida=os.path.abspath(salida), moneda=moneda,
        periodo=periodo, etiqueta_ingresos=cli.get("etiqueta_ingresos", "Ingresos"),
        ingresos_txt="%s %s" % ("{:,}".format(f["ingresos"]).replace(",", "."), cli.get("moneda", "€")),
        linea_contexto=("Tu día a día: %s.\n" % f["contexto"]) if f.get("contexto") else "",
        linea_duda=linea_duda, canales=" / ".join(CANALES),
        **{k: f[k] for k in ("id", "nombre", "edad", "segmento", "comportamiento", "comportamiento_como")})


def _problema(ruta, cid, pasos):
    if not os.path.exists(ruta):
        return "falta"
    try:
        a = _leer_json(ruta)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return "no es JSON válido"
    if not isinstance(a, dict) or a.get("id") != cid:
        return "no es un objeto con el id %s" % cid
    tp = a.get("pasos")
    if not isinstance(tp, dict):
        return "falta «pasos»"
    for k in pasos:
        if not isinstance(tp.get(k), str) or len(tp[k].strip()) < 8:
            return "el paso «%s» está vacío o no es texto" % k
    return None


def escribir_encargos(d, tanda=TANDA, ronda=None):
    ed, _, estado, fichas = cargar(d, ronda)
    cli, cam = estado["cliente"], estado["campana"]
    pasos = pasos_de(cam)
    pendientes = []
    for f in fichas:
        salida = os.path.join(ed, "respuestas", f["id"] + ".json")
        if _problema(salida, f["id"], pasos) is None:
            continue
        ruta = os.path.join(ed, "encargos", f["id"] + ".md")
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(_texto_encargo(f, cli, cam, salida))
        pendientes.append((f["id"], os.path.abspath(ruta)))
    return [pendientes[i:i + tanda] for i in range(0, len(pendientes), tanda)]


def guardar(d, cid, texto, ronda=None):
    """Archiva la respuesta PROPIA de un comprador que la imprimió en vez de escribirla."""
    ed, _, estado, fichas = cargar(d, ronda)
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
    prob = _problema(ruta, cid, pasos_de(estado["campana"]))
    if prob:
        os.remove(ruta)
        raise ErrorEmbudo("la respuesta de %s no vale (%s); vuelve a lanzar su encargo" % (cid, prob))
    return ruta


def comprobar(d, ronda=None):
    ed, _, estado, fichas = cargar(d, ronda)
    pasos = pasos_de(estado["campana"])
    return [(f["id"], p) for f in fichas for p in [_problema(os.path.join(ed, "respuestas", f["id"] + ".json"), f["id"], pasos)] if p]


# ── clasificación ciega ─────────────────────────────────────────────────────────
ENCARGO_CLASIFICADOR = """Eres un clasificador. No sabes de qué negocio ni de qué campaña sale cada texto, y no hace falta: solo tienes que leer qué dice la persona que hará.

Cada elemento es lo que una persona cuenta que haría en un momento concreto de una campaña (por ejemplo, al ver un anuncio o cuando le proponen una llamada). Puntúa cada uno con esta escala, fijándote solo en la conducta que describe, no en lo que opina del producto:

{rubrica}

Y elige el motivo principal que da, uno de: {motivos}.
- precio: el coste, no saber cuánto cuesta, la cuota. - confianza: no se fía, malas experiencias, letra pequeña, que le cobren. - necesidad: no lo necesita o ya se apaña. - momento: no es el momento, falta de tiempo ahora. - esfuerzo: pereza, migrar datos, aprender. - terceros: depende de su gestor, socio o pareja. - producto: algo que el producto hace o no hace. - informacion: le falta información para decidir. - ninguno: no pone pegas.

Reglas: «lo guardo y ya veré» es un 2 o un 3, no un 4. «Dejo el email por si acaso» es un 4 en el momento de dejar el email. Si el texto no habla de la conducta que se pregunta, puntúa lo que se deduzca y no inventes.

Lee {entrada}. Es una lista de elementos {{"item", "momento", "texto"}}.
Crea el archivo {salida} con tu herramienta de escribir archivos y pon dentro SOLO un objeto JSON con una entrada por item, sin bloque de código:
{{"<item>": {{"nota": 1-5, "motivo": "<motivo>"}}, ...}}
Son {n} items. No te saltes ninguno.
"""


def _texto_respuesta(a, k):
    return str((a.get("pasos") or {}).get(k, "")).strip()


def clasificar_preparar(dirs, salida, lote=LOTE, semilla=11):
    """Junta las respuestas sin clasificar de varias carpetas, las anonimiza y las baraja."""
    items, clave = [], {}
    rnd = random.Random(semilla)
    for d in dirs:
        for r in _rondas(d, con="estado.json"):
            ed = os.path.join(d, "rondas", r, "embudo")
            pasos = pasos_de(_leer_json(os.path.join(ed, "estado.json"))["campana"])
            notas = _leer_json(os.path.join(ed, "notas.json")) if os.path.exists(os.path.join(ed, "notas.json")) else {}
            for f in _leer_json(os.path.join(d, "rondas", r, "fichas.json")):
                ruta = os.path.join(ed, "respuestas", f["id"] + ".json")
                if _problema(ruta, f["id"], pasos):
                    continue
                a = _leer_json(ruta)
                for k in pasos:
                    if k in notas.get(f["id"], {}):
                        continue
                    iid = "%06x" % rnd.randrange(16 ** 6)
                    while iid in clave:
                        iid = "%06x" % rnd.randrange(16 ** 6)
                    clave[iid] = {"dir": os.path.abspath(d), "ronda": r, "id": f["id"], "paso": k}
                    items.append({"item": iid, "momento": PREGUNTA[k], "texto": _texto_respuesta(a, k)})
    if not items:
        raise ErrorEmbudo("no hay respuestas sin clasificar en esas carpetas")
    rnd.shuffle(items)
    os.makedirs(salida, exist_ok=True)
    lotes = [items[i:i + lote] for i in range(0, len(items), lote)]
    for i, l in enumerate(lotes, 1):
        _escribir_json(os.path.join(salida, "lote-%02d.json" % i), l)
    _escribir_json(os.path.join(salida, "clave.json"), clave)
    return len(items), len(lotes)


def clasificar_encargos(salida, evaluadores=2):
    lotes = sorted(x for x in os.listdir(salida) if re.match(r"lote-\d+\.json$", x))
    rub = "\n".join("%d = %s" % (k, RUBRICA[k]) for k in (5, 4, 3, 2, 1))
    out = []
    for e in range(evaluadores):
        ev = "evaluador-%s" % chr(65 + e)
        os.makedirs(os.path.join(salida, ev), exist_ok=True)
        for l in lotes:
            dest = os.path.join(salida, ev, l)
            if os.path.exists(dest):
                continue
            ruta = os.path.join(salida, ev, l.replace(".json", ".md"))
            with open(ruta, "w", encoding="utf-8") as fh:
                fh.write(ENCARGO_CLASIFICADOR.format(rubrica=rub, motivos=", ".join(MOTIVOS), n=len(_leer_json(os.path.join(salida, l))),
                                                     entrada=os.path.abspath(os.path.join(salida, l)), salida=os.path.abspath(dest)))
            out.append((ev, l, os.path.abspath(ruta)))
    return out


def kappa_ponderado(a, b, k=5):
    """Kappa de Cohen con pesos cuadráticos para notas de 1 a k."""
    n = len(a)
    if n == 0:
        return None
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[x - 1][y - 1] += 1
    fa = [sum(obs[i]) for i in range(k)]
    fb = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    num = den = 0.0
    for i in range(k):
        for j in range(k):
            w = ((i - j) ** 2) / float((k - 1) ** 2)
            num += w * obs[i][j]
            den += w * fa[i] * fb[j] / n
    return 1.0 - num / den if den else None


def clasificar_recoger(salida):
    clave = _leer_json(os.path.join(salida, "clave.json"))
    evs = sorted(x for x in os.listdir(salida) if x.startswith("evaluador-") and os.path.isdir(os.path.join(salida, x)))
    notas = {}
    for ev in evs:
        for f in sorted(os.listdir(os.path.join(salida, ev))):
            if not f.endswith(".json"):
                continue
            try:
                d = _leer_json(os.path.join(salida, ev, f))
            except json.JSONDecodeError:
                raise ErrorEmbudo("%s/%s no es JSON válido; vuelve a lanzar ese encargo" % (ev, f))
            for iid, v in d.items():
                nota = v.get("nota") if isinstance(v, dict) else v
                if isinstance(nota, float) and nota.is_integer():
                    nota = int(nota)
                if iid in clave and isinstance(nota, int) and not isinstance(nota, bool) and 1 <= nota <= 5:
                    motivo = v.get("motivo") if isinstance(v, dict) else None
                    notas.setdefault(iid, {})[ev] = {"nota": nota, "motivo": motivo if motivo in MOTIVOS else "otro"}
    faltan = {ev: sum(1 for i in clave if ev not in notas.get(i, {})) for ev in evs}
    faltan = {ev: v for ev, v in faltan.items() if v}
    if faltan or not evs:
        raise ErrorEmbudo("faltan notas: " + ("; ".join("%s, %d items" % kv for kv in faltan.items()) or "no hay evaluadores"))
    ids = sorted(clave)
    a = [notas[i][evs[0]]["nota"] for i in ids]
    b = [notas[i][evs[-1]]["nota"] for i in ids]
    acuerdo = {"evaluadores": evs, "items": len(ids),
               "exacto": sum(1 for x, y in zip(a, b) if x == y) / float(len(a)),
               "a_un_punto": sum(1 for x, y in zip(a, b) if abs(x - y) <= 1) / float(len(a)),
               "kappa": kappa_ponderado(a, b) if len(evs) > 1 else None}
    por_ronda = {}
    for iid in ids:
        c = clave[iid]
        ns = [notas[iid][ev]["nota"] for ev in evs]
        motivos = [notas[iid][ev]["motivo"] for ev in evs]
        por_ronda.setdefault((c["dir"], c["ronda"]), {}).setdefault(c["id"], {})[c["paso"]] = {
            "notas": ns, "nota": sum(ns) / float(len(ns)), "motivo": max(motivos, key=motivos.count), "motivos": motivos, "item": iid}
    for (d, r), datos in por_ronda.items():
        ruta = os.path.join(d, "rondas", r, "embudo", "notas.json")
        previas = _leer_json(ruta) if os.path.exists(ruta) else {}
        for cid, pasos in datos.items():
            previas.setdefault(cid, {}).update(pasos)
        _escribir_json(ruta, previas)
        _escribir_json(os.path.join(d, "rondas", r, "embudo", "acuerdo.json"), acuerdo)
    _escribir_json(os.path.join(salida, "acuerdo.json"), acuerdo)
    return acuerdo, len(por_ronda)


# ── recuento ────────────────────────────────────────────────────────────────────
def categoria(nota):
    if nota >= 4.5:
        return "lo_hace"
    if nota >= 3.5:
        return "probable"
    if nota >= 2.5:
        return "duda"
    return "no"


def _ficha_texto(f):
    return " ".join(str(f.get(k) or "") for k in ("duda", "comportamiento", "comportamiento_como", "contexto")).lower()


def temas_espontaneos(fichas, respuestas, temas, campana):
    """Para cada tema: quién lo nombra entre los que lo llevaban sembrado y entre los que no."""
    estimulo = " ".join(str(campana.get(k) or "") for k in PARTES).lower()
    por_id = {f["id"]: f for f in fichas}
    out = []
    for t in temas:
        pal = [p.lower() for p in t["palabras"]]
        sembrados = [cid for cid in respuestas if any(p in _ficha_texto(por_id[cid]) for p in pal)]
        libres = [cid for cid in respuestas if cid not in sembrados]

        def nombra(cid):
            a = respuestas[cid]
            txt = " ".join(list((a.get("pasos") or {}).values()) + [str(a.get("que_me_haria_seguir") or "")]).lower()
            return any(p in txt for p in pal)
        out.append({"tema": t["tema"], "sembrados": len(sembrados), "sembrados_nombran": sum(1 for c in sembrados if nombra(c)),
                    "libres": len(libres), "libres_nombran": sum(1 for c in libres if nombra(c)),
                    "el_estimulo_lo_nombra": any(p in estimulo for p in pal)})
    return out


TEMAS_DEFECTO = [
    {"tema": "precio", "palabras": ["precio", "cuesta", "cuánto vale", "cuanto vale", "cuota", "€", "euros", "caro"]},
    {"tema": "probarlo antes", "palabras": ["probar", "prueba", "demo", "verlo funcionar", "no se puede usar"]},
    {"tema": "gestoría", "palabras": ["gestor", "gestoría", "gestoria", "asesor"]},
    {"tema": "soporte humano", "palabras": ["una persona", "bot", "chatbot", "soporte", "atención al cliente"]},
    {"tema": "otra app más", "palabras": ["otra app", "otra aplicación", "apps", "ya pago"]},
    {"tema": "comerciales", "palabras": ["comercial", "vendedor", "me llamen", "insistan", "me vendan"]},
]


def recuento(d, ronda=None):
    ed, ronda, estado, fichas = cargar(d, ronda)
    cam = estado["campana"]
    pasos = pasos_de(cam)
    try:
        notas = _leer_json(os.path.join(ed, "notas.json"))
    except FileNotFoundError:
        raise ErrorEmbudo("la ronda %s no está clasificada: embudo.py clasificar preparar, encargos y recoger" % ronda)
    filas, respuestas, fuera = [], {}, []
    for f in fichas:
        ruta = os.path.join(ed, "respuestas", f["id"] + ".json")
        p = _problema(ruta, f["id"], pasos)
        if p or any(k not in notas.get(f["id"], {}) for k in pasos):
            fuera.append((f["id"], p or "sin clasificar"))
            continue
        a = _leer_json(ruta)
        respuestas[f["id"]] = a
        fila = {k: f.get(k) for k in ("id", "nombre", "edad", "segmento", "ingresos", "comportamiento", "duda", "duda_real")}
        fila.update({k: notas[f["id"]][k]["nota"] for k in pasos})
        fila["motivos"] = {k: notas[f["id"]][k]["motivo"] for k in pasos}
        fila["textos"] = {k: _texto_respuesta(a, k) for k in pasos}
        fila["notas_evaluadores"] = {k: notas[f["id"]][k]["notas"] for k in pasos}
        fila["se_baja"] = next((k for k in pasos if fila[k] < 3), "ninguno")
        fila.update({k: a.get(k) for k in ("opcion", "canal_preferido", "precio_max", "que_me_haria_seguir")})
        filas.append(fila)
    if not filas:
        raise ErrorEmbudo("todavía no hay respuestas válidas y clasificadas en %s" % ronda)
    n = len(filas)
    res_pasos = []
    for k in pasos:
        cats = [categoria(r[k]) for r in filas]
        motivos = {}
        for r in filas:
            if r[k] < 3.5:
                motivos[r["motivos"][k]] = motivos.get(r["motivos"][k], 0) + 1
        res_pasos.append({"clave": k, "nombre": NOMBRE[k], "supuesto": k in (cam.get("supuestos") or []),
                          "media": sum(r[k] for r in filas) / n, "lo_hace": cats.count("lo_hace"), "probable": cats.count("probable"),
                          "duda": cats.count("duda"), "no": cats.count("no"),
                          "si_o_probable": cats.count("lo_hace") + cats.count("probable"),
                          "notas": sorted(r[k] for r in filas),
                          "motivos_de_los_que_no": dict(sorted(motivos.items(), key=lambda kv: -kv[1]))})
    temp = None
    if "contacto" in pasos:
        cal = lambda r: r["contacto"] >= 4.5 and r.get("llamada", 5) >= 3.5
        temp = {"caliente": sum(1 for r in filas if cal(r)),
                "templado": sum(1 for r in filas if r["contacto"] >= 3 and not cal(r)),
                "frio": sum(1 for r in filas if r["contacto"] < 3)}
    frenos = {}
    for r in filas:
        frenos.setdefault(r["se_baja"], []).append({"id": r["id"], "texto": r["textos"].get(r["se_baja"], ""), "motivo": r["motivos"].get(r["se_baja"])})
    canales, opciones = {}, {}
    for r in filas:
        c = r.get("canal_preferido") if r.get("canal_preferido") in CANALES else "ninguno"
        canales[c] = canales.get(c, 0) + 1
        o = str(r.get("opcion") or "").strip()
        if o:
            opciones[o] = opciones.get(o, 0) + 1
    precios = sorted(x for x in (numero(r.get("precio_max")) for r in filas) if x is not None)
    temas_cfg = _leer_json(os.path.join(d, "temas.json")) if os.path.exists(os.path.join(d, "temas.json")) else TEMAS_DEFECTO
    acuerdo = _leer_json(os.path.join(ed, "acuerdo.json")) if os.path.exists(os.path.join(ed, "acuerdo.json")) else None
    res = {"ronda": ronda, "instrumento": estado.get("instrumento"), "repartidos": len(fichas), "respondieron": n,
           "fuera": fuera, "pasos": res_pasos, "temperatura": temp,
           "frenos": {k: frenos[k] for k in pasos + ["ninguno"] if k in frenos},
           "canales": canales, "opciones": opciones,
           "precio_max": {"n": len(precios), "mediana": _mediana(precios), "valores": precios},
           "temas": temas_espontaneos(fichas, respuestas, temas_cfg, cam), "acuerdo": acuerdo,
           "compradores": filas, "campana": cam, "supuestos": cam.get("supuestos") or []}
    _escribir_json(os.path.join(ed, "resultados.json"), res)
    with open(os.path.join(ed, "resultados.md"), "w", encoding="utf-8") as fh:
        fh.write(resultados_md(res))
    return res


def _mediana(xs):
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def resultados_md(res):
    n = res["respondieron"]
    L = ["# Embudo · ronda %s" % res["ronda"], "",
         "%d compradores simulados. Cada momento se pregunta por separado y se contesta con palabras; dos clasificadores ciegos lo puntúan del 1 al 5." % n, ""]
    a = res.get("acuerdo")
    if a and a.get("kappa") is not None:
        L += ["Acuerdo entre clasificadores: %.0f%% exacto, %.0f%% a un punto, kappa ponderado %.2f." % (100 * a["exacto"], 100 * a["a_un_punto"], a["kappa"]), ""]
    L += ["| paso | nota media | lo hace | probablemente | duda | no |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for p in res["pasos"]:
        L.append("| %s%s | %.1f | %d | %d | %d | %d |" % (p["nombre"], " (supuesto)" if p["supuesto"] else "", p["media"], p["lo_hace"], p["probable"], p["duda"], p["no"]))
    L += ["", "## Temas: espontáneos frente a sembrados", "", "| tema | sin sembrar que lo nombran | sembrados que lo nombran | ¿lo nombra la campaña? |", "| --- | ---: | ---: | --- |"]
    for t in res["temas"]:
        L.append("| %s | %d de %d | %d de %d | %s |" % (t["tema"], t["libres_nombran"], t["libres"], t["sembrados_nombran"], t["sembrados"], "sí" if t["el_estimulo_lo_nombra"] else "no"))
    L += ["", "_Compradores simulados. Se lee siempre al lado de los controles (una oferta buena y una mala a propósito) y del ruido de repetir la misma campaña._", ""]
    return "\n".join(L)


# ── comparar ────────────────────────────────────────────────────────────────────
DIF_MINIMA = 0.3  # por debajo de 0,3 puntos de media, una diferencia no se cuenta aunque sea constante


def _signos(suben, bajan):
    """Prueba de los signos a dos colas."""
    n = suben + bajan
    if n == 0:
        return 1.0
    k = min(suben, bajan)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2.0 ** n)


def comparar(d, a=None, b=None, d_b=None):
    """Antes y después con los mismos compradores. d_b compara con otra carpeta (un control)."""
    if a is None or b is None:
        rs = _rondas(d, con="resultados.json")
        if d_b is None:
            if len(rs) < 2:
                raise ErrorEmbudo("hacen falta dos rondas con recuento para comparar (hay %d)" % len(rs))
            a, b = a or rs[-2], b or rs[-1]
        else:
            a, b = a or rs[-1], b or _rondas(d_b, con="resultados.json")[-1]
    A = _leer_json(os.path.join(d, "rondas", a, "embudo", "resultados.json"))
    B = _leer_json(os.path.join(d_b or d, "rondas", b, "embudo", "resultados.json"))
    pa = {c["id"]: c for c in A["compradores"]}
    pb = {c["id"]: c for c in B["compradores"]}
    comunes = sorted(set(pa) & set(pb))
    if not comunes:
        raise ErrorEmbudo("las dos rondas no comparten compradores")
    n = len(comunes)
    pasos = []
    for k in [p["clave"] for p in A["pasos"] if p["clave"] in {q["clave"] for q in B["pasos"]}]:
        xa, xb = [pa[i][k] for i in comunes], [pb[i][k] for i in comunes]
        suben = sum(1 for x, y in zip(xa, xb) if y > x)
        bajan = sum(1 for x, y in zip(xa, xb) if y < x)
        azar = _signos(suben, bajan)
        pasos.append({"clave": k, "nombre": NOMBRE[k], "media_antes": sum(xa) / n, "media_despues": sum(xb) / n,
                      "diferencia_media": (sum(xb) - sum(xa)) / n, "suben": suben, "bajan": bajan, "igual": n - suben - bajan,
                      "probabilidad_de_azar": azar, "se_nota": azar < 0.05 and abs(sum(xb) - sum(xa)) / n >= DIF_MINIMA,
                      "si_o_probable_antes": sum(1 for x in xa if x >= 3.5), "si_o_probable_despues": sum(1 for x in xb if x >= 3.5)})
    out = {"antes": a, "despues": b, "otra_carpeta": os.path.abspath(d_b) if d_b else None, "n": n, "pasos": pasos}
    if d_b is None:
        _escribir_json(os.path.join(d, "rondas", b, "embudo", "comparacion.json"), out)
    return out


def comparar_txt(c):
    L = ["%s frente a %s, los mismos %d compradores." % (c["antes"], c["despues"], c["n"]), "",
         "%-24s %16s %8s %12s %s" % ("paso", "nota media", "dif.", "suben/bajan", "")]
    for p in c["pasos"]:
        L.append("%-24s %5.2f -> %5.2f %+8.2f %6d / %-4d %s" % (p["nombre"], p["media_antes"], p["media_despues"], p["diferencia_media"],
                                                             p["suben"], p["bajan"], "se nota" if p["se_nota"] else "puede ser azar"))
    return "\n".join(L)


# ── economía de la campaña (aritmética, sin panel) ──────────────────────────────
def economia(d, ronda=None, cpls=None):
    """Cuentas con los propios objetivos de la campaña. Nada de esto sale del panel."""
    ed, ronda, estado, _ = cargar(d, ronda)
    pre = estado["campana"].get("presupuesto") or {}
    anuncios = numero(pre.get("anuncios"))
    if not anuncios:
        raise ErrorEmbudo("la campaña no dice cuánto se gasta en anuncios (presupuesto.anuncios)")
    objetivo, cpl_obj = numero(pre.get("objetivo_registros")), numero(pre.get("cpl_objetivo"))
    impresiones, ctr = numero(pre.get("impresiones_objetivo")), numero(pre.get("ctr_objetivo"))
    out = {"anuncios": anuncios, "objetivo_registros": objetivo, "cpl_objetivo": cpl_obj,
           "cpl_necesario": anuncios / objetivo if objetivo else None,
           "registros_al_cpl_objetivo": anuncios / cpl_obj if cpl_obj else None,
           "cuadra": None if not (objetivo and cpl_obj) else objetivo * cpl_obj <= anuncios,
           "impresiones_objetivo": impresiones, "ctr_objetivo": ctr}
    if impresiones and ctr:
        out.update({"clics_previstos": impresiones * ctr, "cpm_implicito": anuncios / impresiones * 1000,
                    "conversion_necesaria": (objetivo / (impresiones * ctr)) if objetivo else None})
    cpls_todos = [x for x in [out["cpl_necesario"], cpl_obj, (cpl_obj or 0) * 2] + list(cpls or []) if x]
    out["escenarios"] = [{"cpl": c, "registros": anuncios / c} for c in sorted(set(round(x, 4) for x in cpls_todos))]
    _escribir_json(os.path.join(ed, "economia.json"), out)
    return out


def economia_txt(e, moneda="€"):
    f = lambda x, dec=0: "—" if x is None else ("{:,.%df}" % dec).format(x).replace(",", "§").replace(".", ",").replace("§", ".")
    L = ["Anuncios: %s %s." % (f(e["anuncios"]), moneda)]
    if e["cuadra"] is False:
        L.append("NO CUADRA: %s registros a %s %s son %s %s. Con ese coste salen %s; para el objetivo cada registro tiene que costar %s %s."
                 % (f(e["objetivo_registros"]), f(e["cpl_objetivo"], 2), moneda, f(e["objetivo_registros"] * e["cpl_objetivo"]), moneda,
                    f(e["registros_al_cpl_objetivo"]), f(e["cpl_necesario"], 2), moneda))
    if e.get("conversion_necesaria"):
        L.append("Con %s impresiones y un CTR del %s%% salen %s clics: para %s registros tendría que apuntarse el %s%% de quien hace clic."
                 % (f(e["impresiones_objetivo"]), f(100 * e["ctr_objetivo"], 1), f(e["clics_previstos"]), f(e["objetivo_registros"]), f(100 * e["conversion_necesaria"], 0)))
    for s in e["escenarios"]:
        L.append("  con %s %s por registro: %s registros" % (f(s["cpl"], 2), moneda, f(s["registros"])))
    return "\n".join(L)


# ── línea de órdenes ────────────────────────────────────────────────────────────
def main(argv=None):
    ap = argparse.ArgumentParser(description="Embudo de una campaña, contado con texto libre y clasificación ciega.")
    ap.add_argument("--dir", default="panel")
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("iniciar")
    p.add_argument("--campana", required=True)
    p.add_argument("--ronda")
    p = sub.add_parser("encargos")
    p.add_argument("--tanda", type=int, default=TANDA)
    p.add_argument("--ronda")
    p = sub.add_parser("comprobar")
    p.add_argument("--ronda")
    p = sub.add_parser("guardar")
    p.add_argument("id")
    p.add_argument("--ronda")
    p = sub.add_parser("clasificar")
    p.add_argument("fase", choices=["preparar", "encargos", "recoger"])
    p.add_argument("--dirs", nargs="+")
    p.add_argument("--salida", help="por defecto <dir>/clasificacion")
    p.add_argument("--evaluadores", type=int, default=2)
    p = sub.add_parser("recuento")
    p.add_argument("--ronda")
    p = sub.add_parser("comparar")
    p.add_argument("rondas", nargs="*")
    p.add_argument("--con", help="otra carpeta de panel, para comparar con un control")
    p = sub.add_parser("economia")
    p.add_argument("--cpl", action="append")
    a = ap.parse_args(argv)
    try:
        if a.orden == "iniciar":
            ronda, n = iniciar(a.dir, a.campana, a.ronda)
            print("embudo de la ronda %s: %d compradores. Siguiente: embudo.py encargos" % (ronda, n))
        elif a.orden == "encargos":
            tandas = escribir_encargos(a.dir, a.tanda, a.ronda)
            if not tandas:
                print("no queda ningún encargo pendiente. Siguiente: embudo.py clasificar preparar")
            for i, t in enumerate(tandas, 1):
                print("tanda %d: %s" % (i, " ".join("%s=%s" % x for x in t)))
        elif a.orden == "comprobar":
            mal = comprobar(a.dir, a.ronda)
            print("todas las respuestas están y son válidas" if not mal else "\n".join("%s: %s" % x for x in mal))
            return 1 if mal else 0
        elif a.orden == "guardar":
            print("guardada %s" % guardar(a.dir, a.id, sys.stdin.read(), a.ronda))
        elif a.orden == "clasificar":
            sal = a.salida or os.path.join(a.dir, "clasificacion")
            if a.fase == "preparar":
                n, l = clasificar_preparar(a.dirs or [a.dir], sal)
                print("%d respuestas anonimizadas y barajadas en %d lotes (%s). Siguiente: clasificar encargos" % (n, l, sal))
            elif a.fase == "encargos":
                for ev, l, ruta in clasificar_encargos(sal, a.evaluadores):
                    print("%s %s=%s" % (ev, l, ruta))
            else:
                acu, nr = clasificar_recoger(sal)
                print("notas escritas en %d rondas. Acuerdo: %.0f%% exacto, %.0f%% a un punto, kappa %s"
                      % (nr, 100 * acu["exacto"], 100 * acu["a_un_punto"], "%.2f" % acu["kappa"] if acu["kappa"] is not None else "—"))
        elif a.orden == "recuento":
            print(resultados_md(recuento(a.dir, a.ronda)))
        elif a.orden == "comparar":
            if len(a.rondas) > 2:
                raise ErrorEmbudo("comparar va sin rondas, con una (y --con) o con dos")
            r = a.rondas + [None] * (2 - len(a.rondas))
            print(comparar_txt(comparar(a.dir, r[0], r[1], a.con)))
        elif a.orden == "economia":
            print(economia_txt(economia(a.dir, cpls=[x for x in (numero(c) for c in a.cpl or []) if x])))
    except ErrorEmbudo as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
