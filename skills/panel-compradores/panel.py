#!/usr/bin/env python3
"""Panel de compradores simulados. Solo librería estándar, sin red.

Lleva la contabilidad de un panel de compradores simulados: reparte una ficha por
comprador a partir del perfil de tu cliente, escribe un encargo por comprador para
que lo responda un subagente, valida las respuestas y hace el recuento.

    python3 panel.py iniciar --cliente panel/cliente.json --pitch panel/pitch.md [--n 100 | --rapido] [--semilla 7]
    python3 panel.py encargos [--tanda 10]     # un encargo por comprador pendiente, en tandas
    python3 panel.py comprobar                 # qué respuestas faltan o están mal
    python3 panel.py guardar C003 < respuesta.txt
    python3 panel.py recuento
    python3 panel.py comparar [R01 R02]        # antes y después entre dos rondas
    python3 panel.py estado

Cada `iniciar` abre una RONDA nueva (panel/rondas/R01, R02...). Una ronda nunca
reutiliza las respuestas de otra: si cambias el pitch, todos los compradores vuelven
a responder. Si no das semilla, la ronda nueva hereda la de la anterior, así
comparas las mismas fichas con dos pitches distintos.

El script nunca responde por un comprador. Todo número del recuento sale de contar
los archivos que escribieron los subagentes. Un comprador simulado sirve para
encontrar objeciones y puntos débiles; no es un cliente. Lo que importe se confirma
con gente real (preventa, lista de espera, página con precio).
"""

import argparse
import json
import os
import random
import re
import sys

NOMBRES = [
    "Lucía", "Mateo", "Sofía", "Hugo", "Martina", "Leo", "Valeria", "Daniel", "Paula", "Pablo", "Carmen", "Álvaro",
    "Julia", "Adrián", "Elena", "Diego", "Sara", "Javier", "Noa", "Marcos", "Irene", "Sergio", "Claudia", "Iván",
    "Marta", "Rubén", "Alba", "Jorge", "Laura", "Andrés", "Nuria", "Carlos", "Rocío", "Miguel", "Inés", "Raúl",
    "Lola", "Óscar", "Ana", "Víctor", "Eva", "Tomás", "Pilar", "Gonzalo", "Teresa", "Fernando", "Silvia", "Ricardo",
    "Beatriz", "Emilio", "Patricia", "Ramón", "Cristina", "Luis", "Mónica", "Alberto", "Raquel", "Ignacio", "Olga",
    "Jesús", "Natalia", "Enrique", "Verónica", "Francisco", "Lorena", "Antonio", "Yolanda", "Manuel", "Esther",
    "Rafael", "Gloria", "Ángel", "Rosa", "José", "Mercedes", "Samuel", "Daniela", "Nicolás", "Camila", "Santiago",
    "Isabella", "Sebastián", "Valentina", "Emiliano", "Renata", "Joaquín", "Ximena", "Felipe", "Regina", "Gael",
    "Fernanda", "Rodrigo", "Mariana", "Esteban", "Gabriela", "Cristian", "Alejandra", "Mauricio", "Carolina",
    "Héctor", "Paola", "Eduardo", "Adriana", "Gustavo", "Liliana", "Arturo", "Susana", "Guillermo", "Lidia",
    "Ernesto", "Miriam", "Julián", "Aitana", "Bruno", "Vega", "Darío", "Abril", "Unai", "Candela",
]
MOTIVOS = ["precio", "costumbre", "necesidad", "confianza", "calidad", "comodidad", "momento", "valores", "otro"]
INTENCION = {
    1: "No, ni me lo planteo",
    2: "Probablemente no",
    3: "No lo sé, me lo pensaría",
    4: "Probablemente sí, pero no hoy",
    5: "Sí, pagaría hoy",
}
FUENTES_REALES = {"reseña", "resena", "entrevista", "dato-propio", "encuesta"}
FUENTES = FUENTES_REALES | {"suposicion", "suposición"}
CAMPOS = {"id", "intencion", "motivo_codigo", "motivo"}
TANDA = 10
LIBRES = 0.2  # parte del panel que no recibe ninguna duda sembrada


class ErrorPanel(Exception):
    pass


# ── números escritos por personas ───────────────────────────────────────────────
def numero(v):
    """Lee un importe como lo escribe la gente: 12,50 · 1.250,00 · 1,250.00 · $997 · 997 €.

    Devuelve float o None. La coma decimal española NO se lee como separador de miles.
    """
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):  # 1.250,00
            s = s.replace(".", "").replace(",", ".")
        else:  # 1,250.00
            s = s.replace(",", "")
    elif "," in s:
        partes = s.split(",")
        if len(partes) == 2 and len(partes[1]) != 3:  # 12,50 · 12,5
            s = s.replace(",", ".")
        elif len(partes) == 2 and partes[0] in ("", "0", "-", "-0"):  # 0,125
            s = s.replace(",", ".")
        else:  # 1,250 · 1,250,000
            s = s.replace(",", "")
    elif s.count(".") > 1:  # 1.250.000
        s = s.replace(".", "")
    elif "." in s:
        ent, dec = s.split(".")
        if len(dec) == 3 and ent not in ("", "0", "-", "-0"):  # 1.250 escrito a la española
            s = ent + dec
    try:
        return float(s)
    except ValueError:
        return None


# ── reparto ─────────────────────────────────────────────────────────────────────
def _cuota(items, n, clave="peso"):
    """Reparte n entre los items según su peso, de forma exacta (resto mayor)."""
    total = sum(float(it.get(clave, 1)) for it in items) or 1.0
    bruto = [n * float(it.get(clave, 1)) / total for it in items]
    cuenta = [int(b) for b in bruto]
    orden = sorted(range(len(items)), key=lambda i: bruto[i] - cuenta[i], reverse=True)
    for i in orden[: n - sum(cuenta)]:
        cuenta[i] += 1
    return cuenta


def normalizar_objeciones(lista):
    """Acepta textos sueltos o {texto, fuente, url, peso}. Un texto suelto es una suposición."""
    out = []
    for o in lista:
        if isinstance(o, str):
            o = {"texto": o}
        if not isinstance(o, dict) or not str(o.get("texto", "")).strip():
            raise ErrorPanel("cada objeción necesita un 'texto'")
        fuente = str(o.get("fuente", "suposicion")).strip().lower()
        if fuente not in FUENTES:
            raise ErrorPanel("fuente %r no válida en la objeción %r: usa reseña, entrevista, encuesta, "
                             "dato-propio o suposicion" % (o.get("fuente"), o["texto"]))
        out.append({"texto": str(o["texto"]).strip(), "fuente": fuente, "url": o.get("url", ""),
                    "peso": float(o.get("peso", 1)), "real": fuente in FUENTES_REALES})
    return out


def validar_cliente(c):
    for k in ("negocio", "objetivo", "segmentos", "comportamientos", "objeciones"):
        if k not in c or c[k] in ("", [], None):
            raise ErrorPanel("a cliente.json le falta '%s'" % k)
    for s in c["segmentos"]:
        if "nombre" not in s or "ingresos" not in s or len(s["ingresos"]) != 2:
            raise ErrorPanel("cada segmento necesita 'nombre' e 'ingresos' [mínimo, máximo]")
    for b in c["comportamientos"]:
        if "nombre" not in b:
            raise ErrorPanel("cada comportamiento necesita 'nombre'")
    libres = float(c.get("compradores_libres", LIBRES))
    if not 0 <= libres <= 0.5:
        raise ErrorPanel("'compradores_libres' va entre 0 y 0.5")
    return normalizar_objeciones(c["objeciones"])


def repartir(cliente, n=100, semilla=7):
    """Reparte n fichas. Mismo cliente + n + semilla = las mismas fichas, siempre."""
    objeciones = validar_cliente(cliente)
    if n < 1:
        raise ErrorPanel("--n tiene que ser 1 o más")
    rng = random.Random(semilla)
    edad = cliente.get("edad", [25, 55])
    segs, comps = [], []
    for s, k in zip(cliente["segmentos"], _cuota(cliente["segmentos"], n)):
        segs += [s] * k
    for b, k in zip(cliente["comportamientos"], _cuota(cliente["comportamientos"], n)):
        comps += [b] * k
    n_libres = int(round(n * float(cliente.get("compradores_libres", LIBRES))))
    dudas = [None] * n_libres
    for o, k in zip(objeciones, _cuota(objeciones, n - n_libres)):
        dudas += [o] * k
    rng.shuffle(segs)
    rng.shuffle(comps)
    rng.shuffle(dudas)
    nombres = NOMBRES[:]
    rng.shuffle(nombres)
    base = nombres[:]
    while len(nombres) < n:
        nombres += ["%s %d" % (x, len(nombres) // len(base) + 1) for x in base]
    contexto = cliente.get("contexto") or []
    fichas = []
    for i in range(n):
        s, b, d = segs[i], comps[i], dudas[i]
        lo, hi = float(s["ingresos"][0]), float(s["ingresos"][1])
        fichas.append({
            "id": "C%03d" % (i + 1),
            "nombre": nombres[i],
            "edad": rng.randint(int(edad[0]), int(edad[1])),
            "segmento": s["nombre"],
            "ingresos": int(round(rng.uniform(lo, hi), -3)),
            "comportamiento": b["nombre"],
            "comportamiento_como": b.get("como", ""),
            "duda": d["texto"] if d else "",
            "duda_fuente": d["fuente"] if d else "libre",
            "duda_real": bool(d and d["real"]),
            "contexto": contexto[rng.randrange(len(contexto))] if contexto else "",
        })
    return fichas


# ── estado y rondas ─────────────────────────────────────────────────────────────
def _leer_json(ruta):
    with open(ruta, encoding="utf-8") as fh:
        return json.load(fh)


def _escribir_json(ruta, obj):
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, ensure_ascii=False)
        fh.write("\n")


def rondas(d):
    base = os.path.join(d, "rondas")
    if not os.path.isdir(base):
        return []
    return sorted(x for x in os.listdir(base) if re.fullmatch(r"R\d{2,}", x))


def dir_ronda(d, ronda=None):
    rs = rondas(d)
    if not rs:
        raise ErrorPanel("no hay ningún panel en %s: empieza con 'iniciar'" % d)
    if ronda is None:
        ronda = rs[-1]
    if ronda not in rs:
        raise ErrorPanel("no existe la ronda %s (hay: %s)" % (ronda, ", ".join(rs)))
    return os.path.join(d, "rondas", ronda), ronda


def iniciar(d, ruta_cliente, ruta_pitch, n=100, semilla=None):
    try:
        cliente = _leer_json(ruta_cliente)
    except FileNotFoundError:
        raise ErrorPanel("no existe %s" % ruta_cliente)
    try:
        with open(ruta_pitch, encoding="utf-8") as fh:
            pitch = fh.read().strip()
    except FileNotFoundError:
        raise ErrorPanel("no existe %s (escribe primero el pitch: qué vendes, a qué precio, dónde)" % ruta_pitch)
    if not pitch:
        raise ErrorPanel("el pitch está vacío")
    previas = rondas(d)
    heredada = False
    if semilla is None and previas:
        semilla = _leer_json(os.path.join(d, "rondas", previas[-1], "panel.json"))["semilla"]
        heredada = True
    if semilla is None:
        semilla = random.SystemRandom().randrange(1, 10 ** 6)
    fichas = repartir(cliente, n, semilla)
    ronda = "R%02d" % (len(previas) + 1)
    rd = os.path.join(d, "rondas", ronda)
    _escribir_json(os.path.join(rd, "panel.json"),
                   {"ronda": ronda, "n": n, "semilla": semilla, "semilla_heredada": heredada,
                    "cliente": cliente, "pitch": pitch})
    _escribir_json(os.path.join(rd, "fichas.json"), fichas)
    os.makedirs(os.path.join(rd, "encargos"), exist_ok=True)
    os.makedirs(os.path.join(rd, "respuestas"), exist_ok=True)
    return ronda, semilla, fichas


def cargar(d, ronda=None):
    rd, ronda = dir_ronda(d, ronda)
    return rd, ronda, _leer_json(os.path.join(rd, "panel.json")), _leer_json(os.path.join(rd, "fichas.json"))


ENCARGO = """Eres un comprador simulado en un panel. Alguien quiere saber, antes de gastar dinero, si personas como tú comprarían de verdad. Tu respuesta solo sirve si es sincera: la mayoría de la gente no compra la mayoría de las cosas que le ofrecen, y un sí por educación es peor que un no claro.

=== QUIÉN ERES ===
{nombre}, {edad} años. {segmento}. {etiqueta_ingresos}: unos {ingresos_txt} al año.
Cómo compras: {comportamiento}. {comportamiento_como}
{linea_contexto}{linea_duda}
Eres una de estas personas: {objetivo}.
=== FIN ===

=== LO QUE TE OFRECEN (lo ves por primera vez, como quien pasa por delante o hace scroll) ===
{pitch}
=== FIN ===

Decide como decidiría {nombre}, con su dinero, sus costumbres y sus dudas, en una semana normal. No seas complaciente. No inventes datos del negocio que no estén escritos arriba. Si te falta información para decidir, eso también es un motivo para no comprar: dilo.

Antes de contestar, pregúntate: ¿sacaría la tarjeta HOY, o solo me parece bien? Que algo te parezca bien es un 3 o un 4, no un 5.

Crea el archivo {salida} con tu herramienta de escribir archivos (no te limites a imprimir la respuesta) y pon dentro SOLO este JSON, sin bloque de código ni nada más:
{{
  "id": "{id}",
  "intencion": un número del 1 al 5 (1 = no, ni me lo planteo · 2 = probablemente no · 3 = no lo sé, me lo pensaría · 4 = probablemente sí, pero no hoy · 5 = sí, pagaría hoy),
  "motivo_codigo": uno de {motivos},
  "motivo": "por qué, en una o dos frases, con tu forma de hablar",
  "objecion": "la duda que más te pesa, con tus palabras",
  "que_me_haria_cambiar": "lo único que cambiaría tu respuesta, o vacío",
  "compras_primer_mes": cuántas veces comprarías el primer mes (0 si no comprarías),
  "precio_demasiado_barato": precio al que te parecería tan barato que desconfiarías (un número),
  "precio_ganga": precio al que te parecería una ganga (un número),
  "precio_caro": precio al que empieza a parecerte caro pero aún te lo pensarías (un número),
  "precio_demasiado_caro": precio al que ya no lo comprarías (un número)
}}
"""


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
    it = a.get("intencion")
    if isinstance(it, float) and it.is_integer():
        it = int(it)
    if isinstance(it, bool) or not isinstance(it, int) or it not in INTENCION:
        return "'intencion' tiene que ser un entero del 1 al 5"
    if a.get("motivo_codigo") not in MOTIVOS:
        return "motivo_codigo %r no es uno de %s" % (a.get("motivo_codigo"), ", ".join(MOTIVOS))
    return None


def escribir_encargos(d, tanda=TANDA):
    rd, _, estado, fichas = cargar(d)
    cli = estado["cliente"]
    moneda = cli.get("moneda", "$")
    pendientes = []
    for f in fichas:
        salida = os.path.join(rd, "respuestas", f["id"] + ".json")
        if _problema(salida, f["id"]) is None:
            continue
        if f["duda"]:
            linea_duda = 'Lo primero que se te pasa por la cabeza con una oferta así: "%s"' % f["duda"]
        else:
            linea_duda = ("Nadie te ha dicho qué pensar de esto. Si algo te frena, es una duda tuya: "
                          "búscala en tu situación, no en lo que suelen decir los anuncios.")
        texto = ENCARGO.format(
            pitch=estado["pitch"], objetivo=cli["objetivo"], salida=os.path.abspath(salida),
            etiqueta_ingresos=cli.get("etiqueta_ingresos", "Ingresos"),
            ingresos_txt="%s %s" % ("{:,}".format(f["ingresos"]).replace(",", "."), moneda),
            linea_contexto=("Tu día a día: %s.\n" % f["contexto"]) if f.get("contexto") else "",
            linea_duda=linea_duda, motivos=" / ".join(MOTIVOS),
            **{k: f[k] for k in ("id", "nombre", "edad", "segmento", "comportamiento", "comportamiento_como")})
        ruta = os.path.join(rd, "encargos", f["id"] + ".md")
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(texto)
        pendientes.append((f["id"], os.path.abspath(ruta)))
    return [pendientes[i:i + tanda] for i in range(0, len(pendientes), tanda)]


def guardar(d, cid, texto):
    """Archiva la respuesta PROPIA de un comprador que la imprimió en vez de escribirla."""
    rd, _, _, fichas = cargar(d)
    if cid not in {f["id"] for f in fichas}:
        raise ErrorPanel("no hay ningún comprador %s en este panel" % cid)
    ini = texto.find("{")
    if ini < 0:
        raise ErrorPanel("no hay ningún objeto JSON en la respuesta")
    try:
        obj, _ = json.JSONDecoder().raw_decode(texto[ini:])
    except json.JSONDecodeError as e:
        raise ErrorPanel("el JSON de la respuesta no se puede leer: %s" % e)
    ruta = os.path.join(rd, "respuestas", cid + ".json")
    _escribir_json(ruta, obj)
    prob = _problema(ruta, cid)
    if prob:
        os.remove(ruta)
        raise ErrorPanel("la respuesta de %s no vale (%s); vuelve a lanzar su encargo" % (cid, prob))
    return ruta


def comprobar(d):
    rd, _, _, fichas = cargar(d)
    return [(f["id"], p) for f in fichas
            for p in [_problema(os.path.join(rd, "respuestas", f["id"] + ".json"), f["id"])] if p]


# ── recuento ────────────────────────────────────────────────────────────────────
def _tasa(filas, minimo=5):
    return (sum(1 for r in filas if r["intencion"] >= minimo) / len(filas)) if filas else 0.0


def _filas(d, ronda=None):
    rd, ronda, estado, fichas = cargar(d, ronda)
    filas, fuera = [], []
    for f in fichas:
        ruta = os.path.join(rd, "respuestas", f["id"] + ".json")
        p = _problema(ruta, f["id"])
        if p:
            fuera.append((f["id"], p))
            continue
        a = _leer_json(ruta)
        filas.append(dict(f, **{k: v for k, v in a.items() if k != "id"}))
    return rd, ronda, estado, fichas, filas, fuera


def _calibracion(d):
    """Lee panel/calibracion.json si existe. Solo se aplica con 3 casos reales o más."""
    try:
        c = _leer_json(os.path.join(d, "calibracion.json"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    return c.get("resumen")


def recuento(d, ronda=None):
    rd, ronda, estado, fichas, filas, fuera = _filas(d, ronda)
    if not filas:
        raise ErrorPanel("todavía no hay respuestas válidas: lanza primero los encargos")

    def grupo(clave):
        g = {}
        for r in filas:
            g.setdefault(r[clave], []).append(r)
        return sorted(((k, len(v), _tasa(v), _tasa(v, 4)) for k, v in g.items()), key=lambda t: (-t[2], -t[3]))

    ing = sorted(r["ingresos"] for r in filas)
    c1, c2 = ing[len(ing) // 3], ing[2 * len(ing) // 3]
    fmt = lambda x: "{:,}".format(x).replace(",", ".")
    for r in filas:
        r["tramo"] = ("menos de %s" % fmt(c1)) if r["ingresos"] < c1 else (
            ("%s o más" % fmt(c2)) if r["ingresos"] >= c2 else "de %s a %s" % (fmt(c1), fmt(c2)))

    si = [r for r in filas if r["intencion"] == 5]
    casi = [r for r in filas if r["intencion"] == 4]
    no = [r for r in filas if r["intencion"] <= 3]

    def motivos(rs):
        g = {}
        for r in rs:
            g.setdefault(r["motivo_codigo"], []).append(r)
        return sorted(g.items(), key=lambda kv: -len(kv[1]))

    def media(vs):
        vs = [v for v in vs if v is not None]
        return sum(vs) / len(vs) if vs else None

    libres = [r for r in filas if r["duda_fuente"] == "libre"]
    sembrados = [r for r in filas if r["duda_fuente"] != "libre"]
    reales = [r for r in sembrados if r["duda_real"]]
    precios = sum(1 for r in filas if all(numero(r.get(k)) is not None for k in (
        "precio_demasiado_barato", "precio_ganga", "precio_caro", "precio_demasiado_caro")))
    tasa = len(si) / len(filas)
    cal = _calibracion(d)
    res = {
        "ronda": ronda, "negocio": estado["cliente"]["negocio"], "semilla": estado["semilla"],
        "repartidos": len(fichas), "respondieron": len(filas), "fuera": fuera,
        "compran": len(si), "casi": len(casi), "no_compran": len(no),
        "tasa_compra": tasa, "tasa_amplia": (len(si) + len(casi)) / len(filas),
        "reparto_intencion": {str(k): sum(1 for r in filas if r["intencion"] == k) for k in INTENCION},
        "por_segmento": grupo("segmento"), "por_comportamiento": grupo("comportamiento"), "por_tramo": grupo("tramo"),
        "por_que_no": [(k, len(v), [r["motivo"] for r in v[:2]], [r["id"] for r in v[:2]]) for k, v in motivos(no + casi)],
        "por_que_si": [(k, len(v), [r["motivo"] for r in v[:2]], [r["id"] for r in v[:2]]) for k, v in motivos(si)],
        "cambiaria": [r["que_me_haria_cambiar"] for r in no + casi if str(r.get("que_me_haria_cambiar") or "").strip()],
        "dudas_nuevas": [(r["id"], r.get("objecion", "")) for r in libres if str(r.get("objecion") or "").strip()],
        "evidencia": {
            "libres": len(libres), "sembrados": len(sembrados), "sembrados_reales": len(reales),
            "parte_real": (len(reales) / len(sembrados)) if sembrados else None,
            "tasa_libres": _tasa(libres) if libres else None,
            "tasa_sembrados": _tasa(sembrados) if sembrados else None,
        },
        "compras_primer_mes": media([numero(r.get("compras_primer_mes")) for r in si]),
        "algo_primer_mes": sum(1 for r in filas if (numero(r.get("compras_primer_mes")) or 0) > 0),
        "respuestas_precio": precios,
        "calibracion": None,
    }
    if cal and cal.get("aplicable"):
        res["calibracion"] = {"factor": cal["factor"], "casos": cal["casos"],
                              "tasa_calibrada": min(1.0, tasa * cal["factor"]),
                              "tasa_min": min(1.0, tasa * cal["factor_min"]),
                              "tasa_max": min(1.0, tasa * cal["factor_max"])}
    elif cal:
        res["calibracion"] = {"factor": None, "casos": cal.get("casos", 0)}
    return rd, res


def _agrupar(pares):
    """[(id, texto)] -> [(texto, [ids])], lo más repetido primero, sin distinguir mayúsculas ni espacios."""
    g, orden = {}, []
    for cid, txt in pares:
        clave = " ".join(str(txt).lower().split())
        if clave not in g:
            g[clave] = (str(txt).strip(), [])
            orden.append(clave)
        g[clave][1].append(cid)
    return sorted((g[k] for k in orden), key=lambda t: -len(t[1]))


def resultados_md(res):
    pct = lambda x: "%.0f%%" % (x * 100)
    ev = res["evidencia"]
    L = ["# Panel de compradores · %s · ronda %s" % (res["negocio"], res["ronda"]), ""]
    L.append("**%d pagarían hoy · %d probablemente sí, pero no hoy · %d no** (compra estricta %s; %d respuestas; semilla %s)" % (
        res["compran"], res["casi"], res["no_compran"], pct(res["tasa_compra"]), res["respondieron"], res["semilla"]))
    L += ["", "Solo cuenta como compra quien dice «pagaría hoy». El «probablemente sí» casi nunca se convierte en una "
              "venta, así que va aparte (compra amplia: %s)." % pct(res["tasa_amplia"])]
    algo = res.get("algo_primer_mes", 0)
    if algo > res["compran"]:
        L += ["", "**%d de %d dicen que comprarían algo el primer mes** aunque no pagarían hoy el precio completo. Si tu "
                  "pitch tiene una prueba o una entrada barata, eso es lo que están comprando: mira si la prueba es tu "
                  "verdadero producto de entrada." % (algo, res["respondieron"])]
    cal = res["calibracion"]
    if cal and cal.get("factor") is not None:
        L += ["", "**Estimación calibrada con tus %d casos reales: %s** (entre %s y %s). Sale de multiplicar la compra "
                  "estricta por %s, que es lo que tus paneles anteriores acertaron de media." % (
                      cal["casos"], pct(cal["tasa_calibrada"]), pct(cal["tasa_min"]), pct(cal["tasa_max"]),
                      ("%.2f" % cal["factor"]).replace(".", ","))]
    else:
        n = cal["casos"] if cal else 0
        L += ["", "**Sin calibrar** (%d de 3 casos reales registrados). Lee la compra estricta como un techo: lo normal "
                  "es que la venta real quede por debajo. Registra casos reales con `/panel-calibrar`." % n]
    if res["fuera"]:
        L += ["", "%d de %d compradores no tienen respuesta válida y se quedan fuera: %s." % (
            len(res["fuera"]), res["repartidos"], ", ".join("%s (%s)" % f for f in res["fuera"][:10]))]
    L += ["", "Son compradores simulados, no clientes. Sirve para encontrar objeciones y puntos débiles; lo importante "
              "se confirma con gente real antes de gastar."]
    L += ["", "## De qué está hecho este panel", ""]
    if ev["parte_real"] is None:
        L.append("- Ningún comprador recibió una duda sembrada.")
    else:
        L.append("- %d de %d compradores con duda sembrada la recibieron de una fuente real (reseñas, entrevistas o "
                 "datos tuyos): **%s**. El resto son suposiciones." % (ev["sembrados_reales"], ev["sembrados"], pct(ev["parte_real"])))
        if ev["parte_real"] < 0.5:
            L.append("- Más de la mitad del panel descansa en suposiciones. Antes de fiarte, saca objeciones reales con "
                     "`/panel-objeciones`.")
    if ev["libres"]:
        L.append("- %d compradores no recibieron ninguna duda: compra estricta %s entre ellos y %s entre los demás." % (
            ev["libres"], pct(ev["tasa_libres"]), pct(ev["tasa_sembrados"] or 0)))
    for titulo, clave in (("Por segmento", "por_segmento"), ("Por forma de comprar", "por_comportamiento"),
                          ("Por ingresos", "por_tramo")):
        L += ["", "## %s" % titulo, "", "| grupo | compradores | pagarían hoy | hoy o casi |", "| --- | ---: | ---: | ---: |"]
        for k, n, t, ta in res[clave]:
            L.append("| %s | %d | %s%s | %s |" % (k, n, pct(t), "  (pocos)" if n < 8 else "", pct(ta)))
    L += ["", "## Por qué no compran", "", "| motivo | compradores | con sus palabras |", "| --- | ---: | --- |"]
    for k, n, citas, ids in res["por_que_no"]:
        L.append("| %s | %d | %s |" % (k, n, " · ".join('«%s» (%s)' % (str(c).replace("|", "/"), i) for c, i in zip(citas, ids))))
    L += ["", "## Por qué compran", ""]
    if not res["por_que_si"]:
        L.append("Nadie pagaría hoy.")
    else:
        L += ["| motivo | compradores | con sus palabras |", "| --- | ---: | --- |"]
    for k, n, citas, ids in res["por_que_si"]:
        L.append("| %s | %d | %s |" % (k, n, " · ".join('«%s» (%s)' % (str(c).replace("|", "/"), i) for c, i in zip(citas, ids))))
    if res["dudas_nuevas"]:
        L += ["", "## Dudas que no estaban en tu lista", "",
              "Las de los compradores a los que no se les sembró ninguna. Si alguna se repite, añádela a `cliente.json`.", ""]
        for txt, ids in _agrupar(res["dudas_nuevas"])[:15]:
            L.append("- %s (%s)" % (txt, ", ".join(ids[:4]) + ("…" if len(ids) > 4 else "")))
    if res["cambiaria"]:
        L += ["", "## Qué les haría cambiar de opinión", ""]
        for txt, ids in _agrupar([(None, c) for c in res["cambiaria"]])[:12]:
            L.append("- %s%s" % (txt, (" (×%d)" % len(ids)) if len(ids) > 1 else ""))
    if res["compras_primer_mes"] is not None:
        L += ["", "Quien compra dice que lo haría **%s veces** el primer mes de media." % ("%.1f" % res["compras_primer_mes"]).replace(".", ",")]
    if res["respuestas_precio"]:
        L += ["", "%d compradores dieron las cuatro respuestas de precio. Pásalas por `/panel-precio`." % res["respuestas_precio"]]
    return "\n".join(L) + "\n"


def comparar(d, a=None, b=None):
    rs = rondas(d)
    if a is None or b is None:
        if len(rs) < 2:
            raise ErrorPanel("hacen falta dos rondas para comparar (hay %d)" % len(rs))
        a, b = rs[-2], rs[-1]
    _, _, ea, _, fa, _ = _filas(d, a)
    _, _, eb, _, fb, _ = _filas(d, b)
    if not fa or not fb:
        raise ErrorPanel("una de las dos rondas no tiene respuestas válidas")
    pct = lambda x: "%.0f%%" % (x * 100)
    L = ["# Antes y después · %s → %s" % (a, b), "",
         "| | %s | %s | cambio |" % (a, b), "| --- | ---: | ---: | ---: |"]
    for nombre, minimo in (("Pagarían hoy", 5), ("Hoy o casi", 4)):
        ta, tb = _tasa(fa, minimo), _tasa(fb, minimo)
        L.append("| %s | %s | %s | %+.0f puntos |" % (nombre, pct(ta), pct(tb), (tb - ta) * 100))
    algo = lambda fs: sum(1 for r in fs if (numero(r.get("compras_primer_mes")) or 0) > 0)
    L.append("| Comprarían algo el primer mes | %d | %d | %+d |" % (algo(fa), algo(fb), algo(fb) - algo(fa)))
    L.append("| Respuestas | %d | %d | |" % (len(fa), len(fb)))
    mismas = ea["semilla"] == eb["semilla"] and ea["n"] == eb["n"] and ea["cliente"] == eb["cliente"]
    info = {"a": a, "b": b, "tasa_a": _tasa(fa), "tasa_b": _tasa(fb), "mismas_fichas": mismas, "suben": [], "bajan": [],
            "algo_a": algo(fa), "algo_b": algo(fb)}
    if mismas:
        pa = {r["id"]: r for r in fa}
        for r in fb:
            antes = pa.get(r["id"])
            if antes is None:
                continue
            if antes["intencion"] < 5 <= r["intencion"]:
                info["suben"].append(r["id"])
            elif r["intencion"] < 5 <= antes["intencion"]:
                info["bajan"].append(r["id"])
        L += ["", "Mismas fichas en las dos rondas: **%d pasan a comprar, %d dejan de comprar**." % (
            len(info["suben"]), len(info["bajan"]))]
        pb = {r["id"]: r for r in fb}
        if info["suben"]:
            L += ["", "## Quién pasa a comprar y por qué", ""]
            for cid in info["suben"][:8]:
                L.append("- %s (%s, %s): «%s»" % (cid, pb[cid]["segmento"], pb[cid]["comportamiento"], pb[cid]["motivo"]))
    else:
        L += ["", "Las dos rondas no usan las mismas fichas (cambió la semilla, el tamaño o el perfil del cliente), así "
                  "que parte de la diferencia puede ser del reparto y no del pitch."]

    def cuenta(fs):
        g = {}
        for r in fs:
            if r["intencion"] < 5:
                g[r["motivo_codigo"]] = g.get(r["motivo_codigo"], 0) + 1
        return g

    ca, cb = cuenta(fa), cuenta(fb)
    L += ["", "## Motivos para no comprar", "", "| motivo | %s | %s |" % (a, b), "| --- | ---: | ---: |"]
    for k in sorted(set(ca) | set(cb), key=lambda k: -(ca.get(k, 0) + cb.get(k, 0))):
        L.append("| %s | %d | %d |" % (k, ca.get(k, 0), cb.get(k, 0)))
    n = min(len(fa), len(fb))
    L += ["", "Con %d compradores, cada uno mueve la tasa %.0f puntos. Una diferencia de menos de %.0f puntos no "
              "demuestra nada: repite con un panel más grande." % (n, 100.0 / n, 300.0 / n)]
    return info, "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Panel de compradores simulados.")
    ap.add_argument("--dir", default="panel", help="carpeta de trabajo (por defecto: panel)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("iniciar")
    i.add_argument("--cliente", required=True)
    i.add_argument("--pitch", required=True)
    i.add_argument("--n", type=int, default=100)
    i.add_argument("--rapido", action="store_true", help="20 compradores, para una primera mirada")
    i.add_argument("--semilla", type=int)
    e = sub.add_parser("encargos")
    e.add_argument("--tanda", type=int, default=TANDA)
    sub.add_parser("comprobar")
    g = sub.add_parser("guardar")
    g.add_argument("id")
    r = sub.add_parser("recuento")
    r.add_argument("--ronda")
    c = sub.add_parser("comparar")
    c.add_argument("rondas", nargs="*")
    sub.add_parser("estado")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "iniciar":
            ronda, semilla, fichas = iniciar(a.dir, a.cliente, a.pitch, 20 if a.rapido else a.n, a.semilla)
            print("ronda %s: %d compradores repartidos (semilla %s). Siguiente: panel.py encargos" % (ronda, len(fichas), semilla))
        elif a.cmd == "encargos":
            tandas = escribir_encargos(a.dir, a.tanda)
            n = sum(len(t) for t in tandas)
            if not n:
                print("todos los compradores tienen respuesta válida. Siguiente: panel.py recuento")
            else:
                print("%d encargos en %d tandas de hasta %d. Lanza una tanda cada vez:" % (n, len(tandas), a.tanda))
                for k, t in enumerate(tandas, 1):
                    print("tanda %d: %s" % (k, " ".join("%s=%s" % x for x in t)))
        elif a.cmd == "comprobar":
            probs = comprobar(a.dir)
            if not probs:
                print("todas las respuestas están y son válidas")
            for cid, p in probs:
                print("%s: %s" % (cid, p))
            return 1 if probs else 0
        elif a.cmd == "guardar":
            print("guardada %s" % guardar(a.dir, a.id, sys.stdin.read()))
        elif a.cmd == "recuento":
            rd, res = recuento(a.dir, a.ronda)
            with open(os.path.join(rd, "resultados.md"), "w", encoding="utf-8") as fh:
                fh.write(resultados_md(res))
            _escribir_json(os.path.join(rd, "resultados.json"), res)
            print("%d pagarían hoy · %d casi · %d no (compra estricta %.0f%%). Escrito %s" % (
                res["compran"], res["casi"], res["no_compran"], res["tasa_compra"] * 100, os.path.join(rd, "resultados.md")))
        elif a.cmd == "comparar":
            if len(a.rondas) not in (0, 2):
                raise ErrorPanel("comparar va sin rondas (las dos últimas) o con dos: comparar R01 R02")
            _, texto = comparar(a.dir, *(a.rondas or [None, None]))
            ruta = os.path.join(a.dir, "comparacion.md")
            with open(ruta, "w", encoding="utf-8") as fh:
                fh.write(texto)
            print(texto)
            print("Escrito %s" % ruta)
        elif a.cmd == "estado":
            _, ronda, estado, fichas = cargar(a.dir)
            probs = comprobar(a.dir)
            print("ronda %s: %d compradores (semilla %s), %d con respuesta, %d pendientes" % (
                ronda, len(fichas), estado["semilla"], len(fichas) - len(probs), len(probs)))
    except ErrorPanel as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
