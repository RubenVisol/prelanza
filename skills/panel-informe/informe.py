#!/usr/bin/env python3
"""El informe visual del panel: un PDF que se entiende en un segundo y un dashboard con faders.

    python3 informe.py --dir panel                 # panel/informe/datos.json, dashboard.html, informe.html
    python3 informe.py --dir panel --pdf           # además informe.pdf (necesita Chrome o Chromium)

Lee lo que dejó /panel-embudo (instrumento «texto-rubrica-v1») en `panel/rondas/*/embudo/`,
los controles en `panel/controles/positivo` y `panel/controles/negativo`, la repetición A/A
(otra ronda con la misma campaña) y `panel/hallazgos.json`, que escribe el analista.
Las medias de mercado de los faders están en `medias.json`, junto a este archivo, con sus fuentes.

Solo librería estándar. Las gráficas son SVG escrito a mano: el dashboard no carga nada de fuera
y el PDF sale igual que la pantalla. Todo número del informe sale de un archivo o de una cuenta
hecha aquí; el texto del analista va aparte y dice de dónde sale cada cosa.
"""

import argparse
import datetime
import html
import json
import os
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
INSTRUMENTO = "texto-rubrica-v1"

TIPOS = {
    "dato": ("Dato comprobado", "Sale de una fuente que cualquiera puede abrir (hay enlace)."),
    "calculo": ("Cuenta", "Una cuenta con las cifras de tu campaña o con las cifras habituales del sector."),
    "simulado": ("Simulación", "Lo dicen las personas simuladas, no clientes reales."),
    "supuesto": ("Suposición", "No venía en la campaña: lo hemos supuesto nosotros para poder probarla."),
    "sin-verificar": ("Sin comprobar", "Lo hemos visto pero no lo hemos podido comprobar."),
}
SOLIDEZ = {
    "firme": ("Seguro", "Son cuentas o datos comprobados: no dependen de la simulación."),
    "probable": ("Bastante seguro", "Lo dicen las personas simuladas sobre los textos reales de la campaña."),
    "por-probar": ("Hay que comprobarlo", "Lo dicen sobre un paso que la campaña aún no tiene y que hemos imaginado nosotros."),
}
CATS = [("no", "No", "c1"), ("duda", "No lo sabe", "c3"), ("probable", "Probablemente sí", "c4"), ("lo_hace", "Sí", "c5")]
MOTIVOS_PL = {"precio": "por el precio", "confianza": "no se fían", "necesidad": "no lo necesitan", "momento": "no es buen momento",
              "esfuerzo": "les da pereza", "terceros": "lo tienen que consultar con alguien", "producto": "el producto no les encaja",
              "informacion": "les falta información", "otro": "otros motivos", "ninguno": "—"}
VERBO = {"clic": "pincharían en el anuncio para saber más", "registro": "dejarían su email en la página",
         "contacto": "contestarían al mensaje del equipo", "llamada": "aceptarían la videollamada o la demostración",
         "pago": "pagarían el primer mes el día que salga a la venta"}
PALABRA = {"verde": "Bien", "ambar": "Regular", "rojo": "Mal", "gris": "Sin datos"}
MOTIVO = {"precio": "el precio", "confianza": "no se fía", "necesidad": "no lo necesita", "momento": "no es el momento",
          "esfuerzo": "le da pereza", "terceros": "lo consulta con alguien", "producto": "el producto no le encaja",
          "informacion": "le falta información", "otro": "otro motivo", "ninguno": "—"}
TEMA = {"precio": "El precio", "probarlo antes": "Probarlo antes de pagar", "gestoría": "La gestoría",
        "soporte humano": "Que les atienda una persona", "otra app más": "Otra aplicación más", "comerciales": "Que no les agobien los comerciales"}
APARTADO = {"clic": "El anuncio", "registro": "La página de registro", "contacto": "El mensaje del equipo", "llamada": "La videollamada", "pago": "El pago"}


class ErrorInforme(Exception):
    pass


# ── leer ────────────────────────────────────────────────────────────────────────
def _json(ruta, defecto=None):
    try:
        with open(ruta, encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return defecto


def rondas_embudo(d):
    base = os.path.join(d, "rondas")
    if not os.path.isdir(base):
        return []
    return sorted(r for r in os.listdir(base) if os.path.exists(os.path.join(base, r, "embudo", "resultados.json")))


def _resultados(d, ronda=None):
    rs = rondas_embudo(d)
    if not rs:
        return None
    ronda = ronda or rs[0]
    r = _json(os.path.join(d, "rondas", ronda, "embudo", "resultados.json"))
    if r and r.get("instrumento") != INSTRUMENTO:
        raise ErrorInforme("la ronda %s de %s es de otro instrumento (%s); este informe necesita %s"
                           % (ronda, d, r.get("instrumento"), INSTRUMENTO))
    return r


def numero(v):
    """«2.400», «2,5», «4 €» o 2400 → número. Igual que en panel-embudo."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    t = "".join(ch for ch in str(v) if ch.isdigit() or ch in ".,-")
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif t.count(".") == 1 and len(t.split(".")[1]) == 3:
        t = t.replace(".", "")
    elif t.count(".") > 1:
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def _medias(ruta=None):
    m = _json(ruta or os.path.join(AQUI, "medias.json"))
    if not m:
        raise ErrorInforme("no encuentro medias.json")
    return m


# ── números ─────────────────────────────────────────────────────────────────────
def _n(x, dec=0):
    if x is None:
        return "—"
    s = ("{:,.%df}" % dec).format(x)
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def e(s):
    return html.escape(str(s), quote=True)


def indice(media, neg, pos):
    """Dónde cae la campaña entre la oferta mala (0) y la buena (100) de control."""
    if None in (media, neg, pos) or pos - neg < 0.5:
        return None
    return max(0.0, min(100.0, 100.0 * (media - neg) / (pos - neg)))


def color(idx):
    if idx is None:
        return "gris"
    return "verde" if idx >= 66 else ("ambar" if idx >= 33 else "rojo")


def modelo(p, anuncios):
    """El embudo de dinero. La misma fórmula que los faders del dashboard (JS_FADERS)."""
    imp = anuncios / p["cpm"] * 1000 if p["cpm"] else 0
    clics = imp * p["ctr"] / 100
    reg = clics * p["conversion"] / 100
    cont = reg * p["contestan"] / 100
    demos = cont * p["demo"] / 100
    clientes = demos * p["cierre"] / 100
    ltv = p["precio"] / (p["churn"] / 100) if p["churn"] else None
    cac = anuncios / clientes if clientes else None
    return {"impresiones": imp, "clics": clics, "registros": reg, "contestan": cont, "demos": demos, "clientes": clientes,
            "cpc": anuncios / clics if clics else None, "cpl": anuncios / reg if reg else None, "cac": cac,
            "mrr": clientes * p["precio"], "ltv": ltv, "ltv_cac": (ltv / cac) if (ltv and cac) else None,
            "meses": (cac / p["precio"]) if (cac and p["precio"]) else None}


# ── juntar ──────────────────────────────────────────────────────────────────────
def reunir(d, ronda=None, repeticion=None, positivo=None, negativo=None, medias=None):
    rs = rondas_embudo(d)
    if not rs:
        raise ErrorInforme("no hay ningún recuento del embudo en %s: pasa primero /panel-embudo" % d)
    ronda = ronda or rs[0]
    res = _resultados(d, ronda)
    if repeticion is None:
        otras = [r for r in rs if r != ronda]
        repeticion = otras[0] if otras else None
    rep = _resultados(d, repeticion) if repeticion else None
    if rep and (rep.get("campana") or {}).get("nombre") != (res.get("campana") or {}).get("nombre"):
        rep = None  # no es una repetición de la misma campaña
    positivo = positivo or os.path.join(d, "controles", "positivo")
    negativo = negativo or os.path.join(d, "controles", "negativo")
    def _control(dc):
        for r in reversed(rondas_embudo(dc)):
            x = _resultados(dc, r)
            if x and x.get("respondieron") == res.get("respondieron"):
                return x
        return _resultados(dc)
    pos, neg = _control(positivo), _control(negativo)
    med = _medias(medias)
    hall = _json(os.path.join(d, "hallazgos.json"), {}) or {}
    mercado = _json(os.path.join(d, "mercado.json"))
    analistas = _json(os.path.join(d, "analistas.json"))
    antes_despues = _json(os.path.join(d, "antes_despues.json"))
    real = _json(os.path.join(d, "real.json"))
    parte2 = _json(os.path.join(d, "parte2.json"))
    if parte2:
        for g in parte2.get("grupos", []):
            g["res"] = _json(os.path.normpath(os.path.join(d, g["resultados"])))
        if parte2.get("expertos"):
            parte2["exp"] = _json(os.path.normpath(os.path.join(d, parte2["expertos"])))
    campana = res.get("campana") or {}
    moneda = campana.get("moneda", "€")
    n = res["respondieron"]
    supuestos = set(res.get("supuestos") or campana.get("supuestos") or [])
    pmap = lambda r: {p["clave"]: p for p in (r or {}).get("pasos", [])}
    P, PP, PN, PR = pmap(res), pmap(pos), pmap(neg), pmap(rep)

    pasos = []
    for p in res["pasos"]:
        k = p["clave"]
        i = indice(p["media"], PN.get(k, {}).get("media"), PP.get(k, {}).get("media"))
        ir = indice(PR[k]["media"], PN.get(k, {}).get("media"), PP.get(k, {}).get("media")) if k in PR else None
        top = sorted(((m, c) for m, c in (p.get("motivos_de_los_que_no") or {}).items() if m != "ninguno"), key=lambda x: -x[1])
        citas = []
        motivo_top = top[0][0] if top else None
        for c in sorted(res.get("compradores", []), key=lambda c: (c["motivos"].get(k) != motivo_top, c.get(k) or 9)):
            if c.get(k) is not None and c[k] < 3 and c.get("textos", {}).get(k):
                citas.append({"id": c["id"], "nombre": c["nombre"], "texto": c["textos"][k], "motivo": c["motivos"].get(k)})
            if len(citas) == 2:
                break
        pasos.append({
            "clave": k, "nombre": p["nombre"], "apartado": APARTADO.get(k, p["nombre"]), "supuesto": k in supuestos or p.get("supuesto"),
            "media": p["media"], "media_rep": PR.get(k, {}).get("media"), "media_pos": PP.get(k, {}).get("media"), "media_neg": PN.get(k, {}).get("media"),
            "indice": i, "indice_rep": ir, "color": color(i),
            "si": p["si_o_probable"], "reparto": {c: p[c] for c, _, _ in CATS}, "motivos": top, "citas": citas,
            "solidez": "por-probar" if (k in supuestos or p.get("supuesto")) else "probable",
        })
    validos = [p["indice"] for p in pasos if p["indice"] is not None]
    validos_rep = [p["indice_rep"] for p in pasos if p["indice_rep"] is not None]
    global_ = sum(validos) / len(validos) if validos else None
    global_rep = sum(validos_rep) / len(validos_rep) if len(validos_rep) == len(validos) and validos_rep else None

    # Fiabilidad: ¿distingue la buena de la mala? ¿cuánto se mueve al repetir?
    separa = sum(1 for p in pasos if p["media_pos"] is not None and p["media_neg"] is not None and p["media_pos"] - p["media_neg"] >= 0.5)
    ruido = max((abs(p["media"] - p["media_rep"]) for p in pasos if p["media_rep"] is not None), default=None)
    comp = {}
    for nombre, otro in (("repeticion", rep), ("positivo", pos), ("negativo", neg)):
        if otro:
            comp[nombre] = _signos(res, otro)
    fiab = {"pasos": len(pasos), "separa": separa, "ruido": ruido, "acuerdo": res.get("acuerdo"),
            "comparaciones": comp, "n_controles": (pos or {}).get("respondieron"),
            "control_positivo": (pos or {}).get("campana", {}).get("nombre"), "control_negativo": (neg or {}).get("campana", {}).get("nombre")}

    # Cuentas del plan y escenarios con medias de mercado.
    pre = {k: numero(v) for k, v in (campana.get("presupuesto") or {}).items()}
    anuncios = pre.get("anuncios")
    eco = None
    if anuncios:
        obj, cpl_obj, imp, ctr = pre.get("objetivo_registros"), pre.get("cpl_objetivo"), pre.get("impresiones_objetivo"), pre.get("ctr_objetivo")
        eco = {"total": pre.get("total"), "anuncios": anuncios, "objetivo": obj, "cpl_objetivo": cpl_obj,
               "cuadra": (obj * cpl_obj <= anuncios) if (obj and cpl_obj) else None,
               "registros_al_cpl": anuncios / cpl_obj if cpl_obj else None, "cpl_necesario": anuncios / obj if obj else None,
               "impresiones": imp, "ctr": ctr}
        if imp and ctr:
            eco.update({"clics": imp * ctr, "cpm_implicito": anuncios / imp * 1000, "conversion_implicita": obj / (imp * ctr) if obj else None})
    base = {p["clave"]: p["media"] for p in med["parametros"]}
    escenarios = []
    if eco:
        plan = dict(base)
        if eco.get("cpm_implicito"):
            plan.update({"cpm": round(eco["cpm_implicito"], 2), "ctr": round(100 * eco["ctr"], 2)})
        if eco.get("conversion_implicita"):
            plan["conversion"] = round(100 * eco["conversion_implicita"], 2)
        mejor = dict(base, ctr=2.0, conversion=8.0)
        for clave, nombre, desc, p in (
                ("plan", "Lo que espera tu plan", "Los números que harían falta para llegar al objetivo del plan.", plan),
                ("mercado", "Con las cifras habituales", "Con las cifras habituales del sector, cada uno con su fuente.", base),
                ("mejorado", "Si se arreglan anuncio y página", "Una meta, no un dato medido: que pinchen en el anuncio 2 de cada 100 y se apunten 8 de cada 100 visitas, lo que consigue una lista de espera muy buena.", mejor)):
            escenarios.append({"clave": clave, "nombre": nombre, "desc": desc, "p": p, "r": modelo(p, anuncios)})
        if real and real.get("parametros"):
            pr = dict(base, **real["parametros"])
            escenarios.append({"clave": "real", "nombre": "Con los datos reales de la prueba",
                               "desc": "Coste por mil, clics y registro medidos en el test de %s %s; lo que el test no midió, medias." % (_n(real["gasto"]), moneda),
                               "p": pr, "r": modelo(pr, anuncios)})

    # Precio y temas.
    sin_precio = campana.get("precio") is None
    temas = []
    for t in res.get("temas", []):
        libres = t.get("libres") or 0
        tasa = (t["libres_nombran"] / libres) if libres else 0
        tasa_s = (t["sembrados_nombran"] / t["sembrados"]) if t.get("sembrados") else None
        if tasa >= 0.3 and not t.get("el_estimulo_lo_nombra"):
            clase = ("espontaneo", "Lo sacan solos")
        elif tasa >= 0.3:
            clase = ("reaccion", "Lo sacan al leer la campaña")
        elif tasa_s is not None and tasa_s >= 0.5 and tasa < 0.1:
            clase = ("artefacto", "Lo pusimos nosotros: no cuenta")
        else:
            clase = ("debil", "Lo dicen pocos")
        temas.append(dict(t, tasa=tasa, tasa_sembrados=tasa_s, clase=clase[0], clase_txt=clase[1]))
    tprecio = next((t for t in temas if t["tema"] == "precio"), None)

    # Semáforos por apartado.
    tiles = []
    for p in pasos:
        tiles.append({"clave": p["clave"], "titulo": p["apartado"], "color": p["color"], "num": p["indice"],
                      "num_txt": "%d de %d" % (p["si"], n),
                      "detalle": "personas %s (sí o probablemente sí)" % VERBO.get(p["clave"], "dirían que sí"), "solidez": p["solidez"]})
    if sin_precio:
        det = "La campaña no dice cuánto cuesta en ningún momento"
        if tprecio and tprecio.get("libres"):
            det += ", y %d de %d personas lo preguntan sin que se lo sugiramos" % (tprecio["libres_nombran"], tprecio["libres"])
        tiles.append({"clave": "precio", "titulo": "El precio", "color": "rojo", "num": None, "num_txt": "No se dice", "detalle": det, "solidez": "probable"})
    if mercado and mercado.get("temas"):
        top = mercado["temas"][0]
        tiles.append({"clave": "mercado", "titulo": "La competencia", "color": "ambar", "num": None, "num_txt": "Hay hueco",
                      "detalle": "Hemos leído %d quejas reales de clientes de %d programas parecidos. Lo que más odian se puede aprovechar, y la campaña aún no lo hace"
                      % (mercado.get("n_total", 0), len(mercado.get("por_producto") or {})), "solidez": "firme"})
    if eco and eco.get("cuadra") is not None:
        conv = eco.get("conversion_implicita")
        det = ("Lo que espera el plan cabe en el presupuesto" if eco["cuadra"] else
               "El plan espera %s personas apuntadas con %s %s de anuncios" % (_n(eco["objetivo"]), _n(anuncios), moneda))
        if conv:
            det += ": haría falta que se apuntaran %s de cada 100 visitas, y lo normal es unas 4" % _n(100 * conv)
        tiles.append({"clave": "cuentas", "titulo": "Las cuentas", "color": "verde" if eco["cuadra"] and (not conv or conv <= 0.12) else "rojo",
                      "num": None, "num_txt": ("Salen" if eco["cuadra"] and (not conv or conv <= 0.12) else "No salen"), "detalle": det, "solidez": "firme"})
    rojos = sum(1 for t in tiles if t["color"] == "rojo")
    if global_ is None:
        sem = {"color": "gris", "texto": "Sin controles", "explica": "Faltan los controles: sin ellos no se puede situar la campaña."}
    elif global_ < 33 or rojos >= 3:
        sem = {"color": "rojo", "texto": "Todavía no: hay que arreglarla antes de gastar",
               "explica": "%d de las %d partes de la campaña están en rojo. Tiene arreglo: los cambios están en este informe y después se vuelve a probar." % (rojos, len(tiles))}
    elif global_ < 66 or rojos:
        sem = {"color": "ambar", "texto": "Retocar antes de gastar", "explica": "%d parte%s de la campaña en rojo. Con los cambios de este informe se puede arreglar." % (rojos, "" if rojos == 1 else "s")}
    else:
        sem = {"color": "verde", "texto": "Lista para probarla con poco dinero real", "explica": "Ninguna parte en rojo. Eso no garantiza ventas, pero merece la pena probarla."}

    datos = {
        "meta": {"hecho": datetime.date.today().isoformat(), "ronda": ronda, "repeticion": repeticion if rep else None, "n": n,
                 "moneda": moneda, "periodo": campana.get("periodo", "al mes"), "instrumento": res.get("instrumento"),
                 "sin_precio": sin_precio, "supuestos": sorted(supuestos)},
        "hallazgos": hall, "semaforo": sem, "tiles": tiles, "global": global_, "global_rep": global_rep,
        "pasos": pasos, "fiabilidad": fiab, "economia": eco, "escenarios": escenarios, "medias": med,
        "temas": temas, "temperatura": res.get("temperatura"), "canales": res.get("canales"), "opciones": res.get("opciones"),
        "precio_max": res.get("precio_max"), "compradores": res.get("compradores", []), "campana": campana,
        "mercado": mercado, "analistas": analistas, "antes_despues": antes_despues, "real": real, "parte2": parte2,
    }
    datos["prompt"] = prompt_correccion(datos)
    return datos


def _signos(a, b):
    """Prueba de los signos por paso entre dos rondas con los mismos compradores."""
    from math import comb
    ca = {c["id"]: c for c in a.get("compradores", [])}
    cb = {c["id"]: c for c in b.get("compradores", [])}
    out = []
    for p in a["pasos"]:
        k = p["clave"]
        sube = baja = 0
        for i, c in ca.items():
            if i in cb and c.get(k) is not None and cb[i].get(k) is not None:
                if cb[i][k] > c[k]:
                    sube += 1
                elif cb[i][k] < c[k]:
                    baja += 1
        m = sube + baja
        comunes = [i for i in ca if i in cb and ca[i].get(k) is not None and cb[i].get(k) is not None]
        dif = (sum(cb[i][k] for i in comunes) - sum(ca[i][k] for i in comunes)) / len(comunes) if comunes else 0
        pv = min(1.0, 2 * sum(comb(m, j) for j in range(0, min(sube, baja) + 1)) / 2 ** m) if m else 1.0
        out.append({"clave": k, "sube": sube, "baja": baja, "p": pv, "dif": dif, "se_nota": pv < 0.05 and abs(dif) >= 0.3})
    return out


# ── gráficas (SVG) ──────────────────────────────────────────────────────────────
def _svg(w, h, cuerpo, titulo, ancho_max=None):
    return ('<div class="gw"><svg class="g" style="max-width:%dpx" viewBox="0 0 %d %d" role="img" aria-label="%s">%s</svg></div>'
            % (ancho_max or int(w * 1.4), w, h, e(titulo), cuerpo))


def _barra(x, y, w, h, clase, tip="", r=4):
    if w <= 0:
        return ""
    r = min(r, w, h / 2)
    d = "M%.1f %.1f h%.1f a%.1f %.1f 0 0 1 %.1f %.1f v%.1f a%.1f %.1f 0 0 1 -%.1f %.1f h-%.1f z" % (
        x, y, w - r, r, r, r, r, h - 2 * r, r, r, r, r, w - r)
    return '<path class="%s" d="%s" data-tip="%s"/>' % (clase, d, e(tip))


def g_regla(d, ancho=640):
    """La campaña entre la oferta mala (0) y la buena (100) de control."""
    g, gr = d["global"], d["global_rep"]
    if g is None:
        return ""
    x0, x1, y = 16, ancho - 16, 46
    sx = lambda v: x0 + (x1 - x0) * v / 100
    out = []
    for a, b, cl in ((0, 33, "z-rojo"), (33, 66, "z-ambar"), (66, 100, "z-verde")):
        out.append('<rect class="%s" x="%.1f" y="%d" width="%.1f" height="14" rx="3"/>' % (cl, sx(a) + (1 if a else 0), y, sx(b) - sx(a) - (2 if a or b < 100 else 0), ))
    out.append('<text class="t-nota" x="%d" y="%d">0 · una campaña malísima (de prueba)</text>' % (x0, y + 32))
    out.append('<text class="t-nota" x="%d" y="%d" text-anchor="end">una campaña buenísima (de prueba) · 100</text>' % (x1, y + 32))
    if gr is not None:
        out.append('<line class="marca-rep" x1="%.1f" y1="%d" x2="%.1f" y2="%d" data-tip="%s"/>' % (
            sx(gr), y - 6, sx(gr), y + 20, e("Repitiendo la prueba con tu campaña: %s" % _n(gr))))
    out.append('<path class="marca" d="M%.1f %d l-7 -11 h14 z" data-tip="%s"/>' % (sx(g), y - 2, e("La campaña: %s sobre 100" % _n(g))))
    out.append('<text class="t-grande" x="%.1f" y="%d" text-anchor="middle">%s</text>' % (min(max(sx(g), x0 + 30), x1 - 30), y - 17, _n(g)))
    return _svg(ancho, y + 40, "".join(out), "Dónde cae la campaña entre una oferta mala y una buena", ancho_max=ancho * 1.2)


def g_controles(d, ancho=600, etiqueta=170):
    """Por paso: nota media de la oferta mala, la campaña (y su repetición) y la buena, en la escala 1–5."""
    filas = d["pasos"]
    x0, x1 = etiqueta, ancho - 14
    sx = lambda v: x0 + (x1 - x0) * (v - 1) / 4
    alto, y0 = 36, 26
    out = []
    for v in range(1, 6):
        out.append('<line class="eje" x1="%.1f" y1="%d" x2="%.1f" y2="%d"/>' % (sx(v), y0 - 6, sx(v), y0 + alto * len(filas) - 10))
        out.append('<text class="t-nota" x="%.1f" y="%d" text-anchor="middle">%d</text>' % (sx(v), y0 - 10, v))
    for i, p in enumerate(filas):
        y = y0 + i * alto + 8
        out.append('<text class="t-eje" x="%d" y="%d" text-anchor="end">%s%s</text>' % (etiqueta - 12, y + 4, e(p["nombre"]), " *" if p["supuesto"] else ""))
        vals = [v for v in (p["media_neg"], p["media"], p["media_pos"]) if v is not None]
        if len(vals) > 1:
            out.append('<line class="rango" x1="%.1f" y1="%d" x2="%.1f" y2="%d"/>' % (sx(min(vals)), y, sx(max(vals)), y))
        if p["media_rep"] is not None:
            out.append('<circle class="d-rep" cx="%.1f" cy="%d" r="6" data-tip="%s"/>' % (sx(p["media_rep"]), y, e("%s · repetición: %s" % (p["nombre"], _n(p["media_rep"], 2)))))
        for v, cl, nom in ((p["media_neg"], "d-neg", "campaña malísima"), (p["media_pos"], "d-pos", "campaña buenísima"), (p["media"], "d-cam", "tu campaña")):
            if v is not None:
                out.append('<circle class="%s" cx="%.1f" cy="%d" r="6.5" data-tip="%s"/>' % (cl, sx(v), y, e("%s · %s: %s de 5" % (p["nombre"], nom, _n(v, 1)))))
    svg = _svg(ancho, y0 + alto * len(filas), "".join(out), "Nota media por paso: oferta mala, campaña y oferta buena")
    ley = ('<div class="ley"><span><i class="d-neg"></i>Campaña malísima (de prueba)</span><span><i class="d-cam"></i>Tu campaña</span>'
           '<span><i class="d-pos"></i>Campaña buenísima (de prueba)</span>%s</div>' % ('<span><i class="d-rep"></i>Tu campaña, repetida</span>' if d["global_rep"] is not None else ""))
    return svg + ley


def g_embudo(d, ancho=600, etiqueta=170):
    """Una fila por paso: cuántos dicen no, no lo saben, probablemente sí y sí."""
    n = d["meta"]["n"]
    alto, y0, zona = 40, 4, ancho - etiqueta - 8
    out = []
    for i, p in enumerate(d["pasos"]):
        y = y0 + i * alto
        out.append('<text class="t-eje" x="%d" y="%d" text-anchor="end">%s%s</text>' % (etiqueta - 10, y + 19, e(p["nombre"]), " *" if p["supuesto"] else ""))
        x = etiqueta
        for c, nom, cl in CATS:
            v = p["reparto"].get(c, 0)
            if not v:
                continue
            w = zona * v / n
            out.append('<rect class="%s" x="%.1f" y="%d" width="%.1f" height="24" rx="3" data-tip="%s"/>' % (cl, x + 1, y + 2, max(w - 2, 1), e("%s · %s: %d de %d" % (p["nombre"], nom, v, n))))
            if w > 24:
                out.append('<text class="t-dentro %st" x="%.1f" y="%d" text-anchor="middle">%d</text>' % (cl, x + w / 2, y + 19, v))
            x += w
    ley = '<div class="ley">' + "".join('<span><i class="%s"></i>%s</span>' % (cl, nom) for _, nom, cl in CATS) + "</div>"
    return _svg(ancho, y0 + len(d["pasos"]) * alto, "".join(out), "Qué contestan en cada paso") + ley


def g_temas(d, ancho=600, etiqueta=170):
    """Qué parte de los compradores que NO traían el tema en su ficha lo nombran solos."""
    ts = [t for t in d["temas"] if t.get("libres")]
    if not ts:
        return ""
    alto, y0, zona = 40, 4, ancho - etiqueta - 70
    out = []
    for i, t in enumerate(sorted(ts, key=lambda t: -t["tasa"])):
        y = y0 + i * alto
        out.append('<text class="t-eje" x="%d" y="%d" text-anchor="end">%s</text>' % (etiqueta - 10, y + 14, e(TEMA.get(t["tema"], t["tema"].capitalize()))))
        out.append('<text class="t-nota" x="%d" y="%d" text-anchor="end">%s</text>' % (etiqueta - 10, y + 29, e(t["clase_txt"])))
        out.append('<rect class="pista" x="%d" y="%d" width="%d" height="16" rx="4"/>' % (etiqueta, y + 6, zona))
        cl = {"espontaneo": "s1", "reaccion": "s2", "artefacto": "s0", "debil": "s0"}[t["clase"]]
        out.append(_barra(etiqueta, y + 6, zona * t["tasa"], 16, cl, "%s: lo nombran %d de los %d que no lo traían en su ficha%s" % (
            t["tema"], t["libres_nombran"], t["libres"], " · la campaña lo menciona" if t.get("el_estimulo_lo_nombra") else "")))
        out.append('<text class="t-val" x="%d" y="%d">%d de %d</text>' % (etiqueta + zona + 8, y + 19, t["libres_nombran"], t["libres"]))
    ley = ('<div class="ley"><span><i class="s1"></i>Lo sacan solos: la campaña ni lo menciona</span><span><i class="s2"></i>Lo sacan al leer algo de la campaña</span>'
           '<span><i class="s0"></i>No cuenta</span></div>')
    return _svg(ancho, y0 + len(ts) * alto, "".join(out), "Temas que salen solos") + ley


def g_escenarios(d, ancho=600, etiqueta=230):
    esc, eco = d["escenarios"], d["economia"]
    if not esc:
        return ""
    obj = eco.get("objetivo") or 0
    mx = max([obj] + [s["r"]["registros"] for s in esc]) * 1.08
    alto, y0, zona = 40, 8, ancho - etiqueta - 80
    out = []
    for i, s in enumerate(esc):
        y = y0 + i * alto
        out.append('<text class="t-eje" x="%d" y="%d" text-anchor="end">%s</text>' % (etiqueta - 10, y + 17, e(s["nombre"])))
        out.append('<line class="eje" x1="%d" y1="%d" x2="%d" y2="%d"/>' % (etiqueta, y, etiqueta, y + 26))
        cl = {"plan": "hueca", "mercado": "s1", "mejorado": "s2", "real": "real-b"}[s["clave"]]
        out.append(_barra(etiqueta, y + 4, zona * s["r"]["registros"] / mx, 18, cl, "%s: %s registros a %s %s cada uno" % (
            s["nombre"], _n(s["r"]["registros"]), _n(s["r"]["cpl"], 2), d["meta"]["moneda"])))
        out.append('<text class="t-val" x="%.1f" y="%d">%s</text>' % (etiqueta + zona * s["r"]["registros"] / mx + 8, y + 18, _n(s["r"]["registros"])))
    if obj:
        xo = etiqueta + zona * obj / mx
        out.append('<line class="objetivo" x1="%.1f" y1="%d" x2="%.1f" y2="%d"/>' % (xo, 0, xo, y0 + alto * len(esc) - 8))
    return _svg(ancho, y0 + alto * len(esc), "".join(out), "Registros que salen de los anuncios en cada escenario") + (
        '<p class="evi">La línea vertical es el objetivo de la campaña: %s registros.</p>' % _n(obj) if obj else "")


# ── piezas de página ────────────────────────────────────────────────────────────
ICONO = {"verde": "●", "ambar": "▲", "rojo": "■", "gris": "○"}


def chip(tipo):
    nombre, expl = TIPOS.get(tipo, (tipo, ""))
    return '<span class="chip chip-%s" title="%s">%s</span>' % (e(tipo), e(expl), e(nombre))


def chip_solidez(s):
    nombre, expl = SOLIDEZ.get(s, (s, ""))
    return '<span class="sol sol-%s" title="%s">%s</span>' % (e(s), e(expl), e(nombre))


def bloque_semaforo(d):
    s = d["semaforo"]
    return ('<div class="semaforo sem-%s"><div class="sem-ico" aria-hidden="true">%s</div><div><div class="sem-t">%s</div>'
            '<div class="sem-e">%s</div></div></div>' % (s["color"], ICONO[s["color"]], e(s["texto"]), e(s["explica"])))


def bloque_tiles(d):
    out = []
    for t in d["tiles"]:
        out.append('<div class="tile t-%s"><div class="tile-cab"><span class="luz" aria-hidden="true">%s</span><b>%s</b><span class="tile-pal">%s</span></div>'
                   '<div class="tile-num">%s</div><div class="tile-det">%s</div></div>'
                   % (t["color"], ICONO[t["color"]], e(t["titulo"]), PALABRA.get(t["color"], ""), e(t["num_txt"]), e(t["detalle"])))
    f = d["fiabilidad"]
    if f["pasos"]:
        ok = f["separa"] == f["pasos"]
        det = ("Las personas simuladas distinguen una campaña buenísima de una malísima (las dos inventadas para comparar) en %d de %d pasos"
               % (f["separa"], f["pasos"]))
        if f["ruido"] is not None:
            det += ", y si se repite la prueba sale casi igual"
        out.append('<div class="tile t-%s t-fiab"><div class="tile-cab"><span class="luz" aria-hidden="true">%s</span><b>¿Nos podemos fiar?</b></div>'
                   '<div class="tile-num">%s</div><div class="tile-det">%s</div></div>'
                   % ("verde" if ok else "ambar", "✓" if ok else "▲", "Sí" if ok else "En parte", e(det)))
    return '<div class="tiles">' + "".join(out) + "</div>"


def cifras(d):
    """Qué hemos hecho, en cuatro cajas: lo primero que tiene que entender quien abre el informe."""
    m, mk, an = d["meta"], d.get("mercado"), d.get("analistas")
    c = [("%d personas" % m["n"], "simuladas, del público de la campaña, han dicho con sus palabras qué harían en cada paso")]
    if mk:
        c.append(("%d opiniones" % mk.get("n_total", 0), "reales de clientes de %d programas de la competencia" % len(mk.get("por_producto") or {})))
    if an and an.get("analistas"):
        c.append(("%d expertos" % len(an["analistas"]), "simulados la han puntuado por separado"))
    if d["economia"]:
        c.append(("Las cuentas", "de tu presupuesto, con las cifras habituales del sector"))
    return '<div class="cifras">' + "".join('<div class="cifra"><div class="num">%s</div><div class="que">%s</div></div>' % (e(a), e(b)) for a, b in c) + "</div>"


def lista_cambios(d):
    cs = (d["hallazgos"] or {}).get("cambios") or []
    out = []
    for c in cs:
        out.append('<li><div class="cab"><b>%s</b><span class="chips">%s</span></div><p>%s</p><p class="evi"><b>Lo que hemos visto.</b> %s</p>%s</li>'
                   % (e(c["titulo"]), chip_solidez(c.get("solidez", "probable")), e(c.get("por_que", "")),
                      e(c.get("evidencia", "")) + (('</p><p class="evi"><b>En la competencia.</b> %s' % e(c["mercado"])) if c.get("mercado") else ""),
                      ('<p class="gana"><b>Qué ganas.</b> %s</p>' % e(c["gana"])) if c.get("gana") else ""))
    return '<ol class="cambios">' + "".join(out) + "</ol>"


def lista_avisos(d):
    out = []
    for a in (d["hallazgos"] or {}).get("avisos") or []:
        fuente = ""
        if a.get("fuente"):
            fuente = ' <a href="%s" target="_blank" rel="noopener">Fuente</a>' % e(a["fuente"])
        elif a.get("fuente_texto"):
            fuente = " <span class='evi'>(%s)</span>" % e(a["fuente_texto"])
        out.append('<li><div class="cab"><b>%s</b>%s</div><p>%s%s</p></li>' % (e(a["titulo"]), chip(a.get("tipo", "supuesto")), e(a["detalle"]), fuente))
    return '<ul class="avisos">' + "".join(out) + "</ul>"


def lista_descartados(d):
    ds = (d["hallazgos"] or {}).get("descartados") or []
    if not ds:
        return ""
    return '<ul class="descartes">' + "".join('<li><b>%s.</b> %s</li>' % (e(x["tema"]), e(x["por_que"])) for x in ds) + "</ul>"


def bloque_paso(p, n, citas_max=2):
    no = n - p["si"]
    mot = ", ".join("%s (%d)" % (MOTIVOS_PL.get(m, m), c) for m, c in p["motivos"][:3])
    por_que = ("<b>Los otros %d, ¿por qué no?</b> %s." % (no, mot[:1].upper() + mot[1:])) if (mot and no) else ""
    corta = lambda t, k=260: t if len(t) <= k else t[:t.rfind(" ", 0, k)] + "…"
    citas = "".join('<blockquote>«%s»<cite>%s, una de las %d personas</cite></blockquote>' % (e(corta(c["texto"])), e(c["nombre"]), n) for c in p["citas"][:citas_max])
    sup = (' <span class="sol sol-por-probar">Este paso no está en la campaña: lo hemos imaginado con el plan</span>' if p["supuesto"] else "")
    return ('<div class="paso"><div class="cab"><h4>%s%s</h4><span class="luz-txt t-%s">%s %s</span></div>'
            '<p class="evi"><b>%d de cada %d</b> %s. %s</p>%s</div>'
            % (e(APARTADO.get(p["clave"], p["nombre"])), sup, p["color"], ICONO[p["color"]], PALABRA.get(p["color"], ""),
               p["si"], n, e(VERBO.get(p["clave"], "dirían que sí")), por_que, citas))


def g_quejas(d, ancho=600, etiqueta=250, clave="temas"):
    m = d.get("mercado") or {}
    ts = m.get(clave) or []
    if not ts:
        return ""
    mx = max(t["pct"] for t in ts)
    alto, y0, zona = 30, 4, ancho - etiqueta - 70
    out = []
    for i, t in enumerate(ts):
        y = y0 + i * alto
        out.append('<text class="t-eje" x="%d" y="%d" text-anchor="end">%s</text>' % (etiqueta - 10, y + 15, e(t["tema"])))
        out.append('<line class="eje" x1="%d" y1="%d" x2="%d" y2="%d"/>' % (etiqueta, y, etiqueta, y + 22))
        out.append(_barra(etiqueta, y + 3, zona * t["pct"] / mx, 16, "s1", "%s: %d reseñas (%s %%)" % (t["tema"], t["n"], _n(100 * t["pct"]))))
        out.append('<text class="t-val" x="%.1f" y="%d">%s %%</text>' % (etiqueta + zona * t["pct"] / mx + 8, y + 16, _n(100 * t["pct"])))
    return _svg(ancho, y0 + len(ts) * alto, "".join(out), "De qué se queja la gente de la competencia")


def tabla_competidores(d):
    m = d.get("mercado") or {}
    cs = m.get("competidores") or []
    if not cs:
        return ""
    val = {v["producto"].split(" (")[0]: v for v in m.get("valoraciones", [])}
    f = []
    for c in cs:
        v = val.get(c["producto"].split(" (")[0]) or {}
        f.append('<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td class="n">%s</td><td class="evi">%s %s <a href="%s" target="_blank" rel="noopener">fuente</a></td></tr>' % (
            e(c["producto"]), e(c["precio"]), e(c["prueba"]), e(" / ".join(x for x in (v.get("trustpilot"), v.get("google_play")) if x and x != "—") or "—"),
            e(c.get("nota", "")), chip(c.get("tipo", "dato")) if c.get("tipo") != "dato" else "", e(c["url"])))
    return ('<div class="gw"><table class="esc comp-t"><thead><tr><th>Producto</th><th>Precio</th><th>Prueba</th><th>Nota (Trustpilot / Google Play)</th><th>A tener en cuenta</th></tr></thead><tbody>%s</tbody></table></div>' % "".join(f))


def bloque_huecos(d):
    m = d.get("mercado") or {}
    hs = m.get("huecos") or []
    if not hs:
        return ""
    return '<div class="huecos">' + "".join('<div class="hueco"><b>%s</b><p>%s</p><p class="evi"><b>CRMe.</b> %s</p></div>' % (e(h["hueco"]), e(h["por_que"]), e(h["crme"])) for h in hs) + "</div>"


def bloque_citas_mercado(d):
    m = d.get("mercado") or {}
    cs = m.get("citas") or []
    if not cs:
        return ""
    return "".join('<blockquote class="cm">«%s»%s<cite>%s · <a href="%s" target="_blank" rel="noopener">reseña</a></cite></blockquote>' % (
        e(c["texto"]), (' <span class="evi">(en español: «%s»)</span>' % e(c["traduccion"])) if c.get("traduccion") else "", e(c["producto"]), e(c["url"])) for c in cs)


def coinciden_precio(an):
    xs = [a for a in an.get("analistas", []) if any("precio" in (c or "").lower() for c in a.get("cambios_todas", [a.get("cambio_prioritario", "")]))]
    return len(xs), len(an.get("analistas", []))


def g_analistas(d, ancho=600, etiqueta=250):
    an = d.get("analistas") or {}
    xs = an.get("analistas") or []
    if not xs:
        return ""
    alto, y0, zona = 34, 4, ancho - etiqueta - 90
    out = []
    for i, a in enumerate(xs):
        y = y0 + i * alto
        out.append('<text class="t-eje" x="%d" y="%d" text-anchor="end">%s</text>' % (etiqueta - 10, y + 17, e(nombre_experto(a))))
        out.append('<rect class="pista" x="%d" y="%d" width="%d" height="18" rx="4"/>' % (etiqueta, y + 4, zona))
        cl = "s1" if a["nota"] >= 5 else "c1"
        out.append(_barra(etiqueta, y + 4, zona * a["nota"] / 10, 18, cl, "%s: %s de 10 (de %s a %s en %d respuestas)" % (a["nombre"], _n(a["nota"], 1), _n(a["min"], 1), _n(a["max"], 1), a["veces"])))
        out.append('<text class="t-val" x="%d" y="%d">%s</text>' % (etiqueta + zona + 8, y + 18, _n(a["nota"], 1)))
    out.append('<line class="objetivo" x1="%.1f" y1="0" x2="%.1f" y2="%d"/>' % (etiqueta + zona / 2, etiqueta + zona / 2, y0 + alto * len(xs)))
    return _svg(ancho, y0 + alto * len(xs), "".join(out), "Nota de cada experto, de 0 a 10") + '<p class="evi">La línea discontinua marca el 5, el aprobado. Cada barra es la media de las tres opiniones de ese experto.</p>'


def tabla_analistas(d):
    an = d.get("analistas") or {}
    xs = an.get("analistas") or []
    if not xs:
        return ""
    f = []
    for a in xs:
        crit = "".join("<li>%s: <b>%s</b> · %s</li>" % (e(c["nombre"]), _n(c["media"], 1), e(c["por_que"])) for c in a["criterios"])
        f.append('<div class="analista"><div class="cab"><b>%s</b><span class="luz-txt t-%s">%s / 10</span></div><ul class="crit">%s</ul>'
                 '<p class="evi"><b>Lo mejor.</b> %s</p><p class="evi"><b>Lo peor.</b> %s</p><p><b>El cambio que haría primero.</b> %s</p></div>'
                 % (e(a["nombre"]), "verde" if a["nota"] >= 6.6 else ("ambar" if a["nota"] >= 3.3 else "rojo"), _n(a["nota"], 1), crit,
                    e(a["lo_mejor"]), e(a["lo_peor"]), e(a["cambio_prioritario"])))
    return '<div class="analistas">' + "".join(f) + "</div>"


EXPERTO = {"marketing": "Experto en anuncios", "ventas": "Director comercial", "finanzas": "Analista financiero",
           "producto": "Experto en producto", "auditor": "Experto legal y de reputación"}


def nombre_experto(a):
    return EXPERTO.get(a.get("clave"), a.get("nombre", ""))


def tabla_analistas_compacta(d):
    an = d.get("analistas") or {}
    xs = an.get("analistas") or []
    if not xs:
        return ""
    f = []
    for a in xs:
        f.append('<tr><td><b>%s</b></td><td class="n"><b>%s</b></td><td>%s</td></tr>'
                 % (e(nombre_experto(a)), _n(a["nota"], 1), e(a["cambio_prioritario"])))
    return '<table class="esc comp-t an-t"><thead><tr><th style="width:24%%">Experto</th><th>Nota sobre 10</th><th>Lo primero que cambiaría</th></tr></thead><tbody>%s</tbody></table>' % "".join(f)


def g_antes_despues(d, ancho=640, etiqueta=190):
    """Índice 0-100 por paso: la campaña original y la corregida, con las zonas del semáforo detrás."""
    ad = d.get("antes_despues")
    if not ad:
        return ""
    filas = ad["pasos"]
    x0, x1 = etiqueta, ancho - 40
    sx = lambda v: x0 + (x1 - x0) * max(0, min(104, v)) / 100
    alto, y0 = 27, 26
    out = []
    for a, b, cl in ((0, 33, "z-rojo"), (33, 66, "z-ambar"), (66, 100, "z-verde")):
        out.append('<rect class="%s" x="%.1f" y="%d" width="%.1f" height="%d" rx="3" opacity=".45"/>' % (cl, sx(a) + 1, y0 - 8, sx(b) - sx(a) - 2, alto * len(filas)))
    for v in (0, 33, 66, 100):
        out.append('<text class="t-nota" x="%.1f" y="%d" text-anchor="middle">%d</text>' % (sx(v), y0 - 13, v))
    for i, p in enumerate(filas):
        y = y0 + i * alto + 11
        out.append('<text class="t-eje" x="%d" y="%d" text-anchor="end">%s%s</text>' % (etiqueta - 12, y + 4, e(p["nombre"]), " *" if p.get("supuesto") else ""))
        a, b = p["idx_antes"], p["idx_despues"]
        out.append('<line class="ad-l%s" x1="%.1f" y1="%d" x2="%.1f" y2="%d"/>' % ("" if p["se_nota"] else " ad-azar", sx(a), y, sx(b), y))
        out.append('<circle class="d-rep" cx="%.1f" cy="%d" r="6" data-tip="%s"/>' % (sx(a), y, e("%s · antes: %d" % (p["nombre"], a))))
        out.append('<circle class="d-cam" cx="%.1f" cy="%d" r="7" data-tip="%s"/>' % (sx(b), y, e("%s · después: %d · %s" % (p["nombre"], b, p["nota"]))))
        out.append('<text class="t-val" x="%.1f" y="%d" text-anchor="%s">%d</text>' % (sx(b) + (12 if (b >= a or b < 8) else -12), y + 4, "start" if (b >= a or b < 8) else "end", b))
    svg = _svg(ancho, y0 + alto * len(filas), "".join(out), "Índice por paso, antes y después de corregir la campaña")
    ley = '<div class="ley"><span><i class="d-rep"></i>Campaña de ahora</span><span><i class="d-cam"></i>Campaña con los cambios</span><span>Línea continua: el cambio es claro · discontinua: puede ser casualidad</span></div>'
    return svg + ley


def bloque_antes_despues(d, pdf=False):
    ad = d.get("antes_despues")
    if not ad:
        return ""
    pr = ad["prueba"]
    cif = [("%d → %d" % (ad["global_antes"], ad["global_despues"]), "la nota de la campaña, sobre 100"),
           ("%d → %d" % (ad["pasos"][0]["si_antes"], ad["pasos"][0]["si_despues"]), "de cada 100 personas pincharían en el anuncio"),
           ("%d → %d" % (ad["pasos"][1]["si_antes"], ad["pasos"][1]["si_despues"]), "de cada 100 dejarían su email"),
           ("%d + %d" % (pr["firme"], pr["con_condicion"]), "de cada 100 empezarían la prueba gratis: seguro, o «si me acuerdo»")]
    cifras_html = '<div class="cifras">' + "".join('<div class="cifra"><div class="num">%s</div><div class="que">%s</div></div>' % (e(a), e(b)) for a, b in cif) + "</div>"
    filas = "".join('<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td><td>%s</td></tr>' % (
        e(n["tema"]), "—" if n["antes"] is None else n["antes"], "—" if n["despues"] is None else n["despues"], e(n["cambio"])) for n in ad["nuevas"])
    tabla = '<table class="comp-t"><thead><tr><th>Lo que les preocupa ahora</th><th class="num">antes</th><th class="num">después</th><th>Qué haríamos</th></tr></thead><tbody>%s</tbody></table>' % filas
    return ("""<p class="ent">Aplicamos los cambios de este informe a la campaña y se la volvimos a enseñar a las mismas personas. Así se ve si los cambios funcionan antes de gastar un euro.</p>
<div class="aviso-h"><b>Ojo: es una versión de ejemplo.</b> {hipo}</div>{cif}
<div class="caja">{g}</div>
<p>{lectura}</p>
<p class="cautela"><b>Lo que esto no demuestra.</b> {cautela}</p>
<h3>Lo que les frena ahora que el anuncio funciona</h3>
{tabla}<p class="pie">«Antes» y «después»: de cada 100 personas, cuántas lo mencionan por su cuenta («—»: no se puede contar). Para comprobar que los revisores puntuaban igual que la primera vez, les volvimos a pasar 20 respuestas antiguas mezcladas con las nuevas: la nota apenas se movió ({der} sobre 5).</p>""").format(
        hipo=e(ad["hipotetica"]), cif=cifras_html, g=g_antes_despues(d, 640, 200), lectura=e(ad["lectura"]), contesta=e(ad["contesta_mejor"]),
        cautela=e(ad["cautela"]), tabla=tabla, k="0,98", der=_n(ad["deriva_clasificador"], 2), coste=_n(ad["coste_usd"], 2))


def g_parte2(d, ancho=640, etiqueta=200):
    """Cuántos pagarían el básico (sí o probablemente) a cada precio, por público."""
    p2 = d.get("parte2") or {}
    gs = [g for g in p2.get("grupos", []) if g.get("res")]
    if not gs:
        return ""
    CORTO = {"mitad": "A mitad de precio", "previsto": "Al precio de referencia", "alto": "Un 50 % más caro"}
    vs = [CORTO.get(v["clave"], v["nombre"]) for v in gs[0]["res"]["variantes"]]
    mx = max(max(v["pago_si_o_probable"] for v in g["res"]["variantes"]) for g in gs) or 1
    mx = max(mx, 20)
    zona, alto, y0 = ancho - etiqueta - 60, 22, 6
    out, y = [], y0
    cls = ["s1", "s2"]
    for vi, vn in enumerate(vs):
        out.append('<text class="t-eje" x="%d" y="%d" text-anchor="end">%s</text>' % (etiqueta - 10, y + alto + 4, e(vn)))
        for gi, g in enumerate(gs):
            v = g["res"]["variantes"][vi]
            w = zona * v["pago_si_o_probable"] / mx
            out.append(_barra(etiqueta, y + gi * alto, max(w, 1.5), alto - 4, cls[gi % 2], "%s · %s: %d de %d" % (g["nombre"], vn, v["pago_si_o_probable"], v["n"])))
            out.append('<text class="t-val" x="%.1f" y="%d">%d de %d</text>' % (etiqueta + max(w, 1.5) + 6, y + gi * alto + alto - 8, v["pago_si_o_probable"], v["n"]))
        y += alto * len(gs) + 12
    svg = _svg(ancho, y, "".join(out), "Cuántos pagarían el plan básico a cada precio")
    ley = '<div class="ley">' + "".join('<span><i class="%s"></i>%s</span>' % (cls[i % 2], e(g["nombre"])) for i, g in enumerate(gs)) + '</div>'
    return svg + ley


def bloque_parte2(d, pdf=False):
    p2 = d.get("parte2")
    if not p2:
        return ""
    gs = [g for g in p2.get("grupos", []) if g.get("res")]
    exp = p2.get("exp") or {}
    m = d["meta"]
    def var(g, clave="previsto"):
        return next((v for v in g["res"]["variantes"] if v["clave"] == clave), g["res"]["variantes"][len(g["res"]["variantes"]) // 2])
    def top(dic, k=2, fmt="%s (%d)"):
        xs = [(a, b) for a, b in sorted(dic.items(), key=lambda x: -x[1]) if b]
        return ", ".join(fmt % (a, b) for a, b in xs[:k]) or "—"
    filas = [
        ("Qué producto vieron", lambda g: e(g["producto"])),
        ("Lo probarían gratis (sí o probablemente)", lambda g: "%d de %d" % (var(g)["prueba_si_o_probable"], var(g)["n"])),
        ("Pagarían el plan básico al precio previsto (sí o probablemente)", lambda g: "<b>%d de %d</b> (seguro: %d)" % (var(g)["pago_si_o_probable"], var(g)["n"], var(g)["pago_si"])),
        ("Lo máximo que pagarían al mes, lo más típico", lambda g: "%s %s" % (_n(var(g)["precio_max_mediana"]), m["moneda"])),
        ("Los módulos que más pagarían", lambda g: e(top(var(g)["modulos"], 2, "%s (%d de 100)"))),
        ("Lo que más valoran", lambda g: e(top(g["temas"].get("lo_que_mas_sirve", {}), 2, "%s (%d)"))),
        ("Lo que les sobra", lambda g: e(top(g["temas"].get("lo_que_sobra", {}), 2, "%s (%d)"))),
        ("Lo que más les frena", lambda g: e(top(g["temas"].get("duda_principal", {}), 2, "%s (%d)"))),
        ("Con qué lo comparan", lambda g: e(top(g["temas"].get("lo_compara_con", {}), 2, "%s (%d)"))),
        ("Nota de los cinco expertos", lambda g: ("<b>%s sobre 10</b>" % _n(exp[g["clave"]]["_media"], 1)) if g["clave"] in exp else "—"),
    ]
    cab = "".join("<th>%s</th>" % e(g["nombre"]) for g in gs)
    tabla = '<table class="esc comp-t p2-t"><thead><tr><th></th>%s</tr></thead><tbody>%s</tbody></table>' % (
        cab, "".join("<tr><td>%s</td>%s</tr>" % (e(a), "".join("<td>%s</td>" % f(g) for g in gs)) for a, f in filas))
    hall = "".join('<li><b>%s</b><p>%s</p></li>' % (e(h["titulo"]), e(h["texto"])) for h in p2.get("hallazgos", []))
    rec = "".join("<li>%s</li>" % e(r) for r in p2.get("recomendaciones", []))
    cau = "".join("<li>%s</li>" % e(c) for c in p2.get("cautelas", []))
    n = gs[0]["n"] if gs else m["n"]
    intro = ("<p class=\"ent\">Hasta aquí hemos probado la campaña. Aquí probamos el producto: enseñamos CRMe, con sus funciones y sus precios, a dos grupos de %d personas simuladas. "
             "Uno son autónomos, emprendedores y pymes (el público del documento de Fran) y el otro, directivos de grupos de hostelería y ocio con varios locales (como Costa Este). "
             "Cada persona vio el producto con tres precios distintos, cada vez por separado, y nos dijo si lo probaría, si pagaría, qué módulos contrataría, qué le sobra y qué le frena. "
             "Y los cinco expertos opinaron de las dos versiones.</p>" % n)
    return ("""{intro}<div class="aviso-h"><b>Sobre qué se ha hecho.</b> {base}</div>
<h3>Los dos públicos, cara a cara</h3>{tabla}
<div style="break-inside:avoid"><h3>Cuántos pagarían a cada precio</h3><p class="pie" style="margin:0 0 2mm">El precio de referencia es el de Fran para autónomos y pymes, y una hipótesis nuestra para los directivos.</p><div class="caja">{g}</div></div>
<p class="pie">Que cuantos más sube el precio, menos pagarían, es lo esperable: sirve también para comprobar que la prueba distingue algo.{baja}</p>
<h3>Lo que hemos visto</h3><ol class="cambios p2-h">{hall}</ol>
<div style="break-inside:avoid"><h3>Lo que recomendamos</h3><ol class="metodo">{rec}</ol></div>
<h3>Lo que esta parte no dice</h3><ul class="metodo">{cau}</ul>""").format(
        intro=intro, base=e(p2.get("base", "")), tabla=tabla, g=g_parte2(d, 640, 230),
        baja=(" Aquí se cumple en los dos públicos." if all(g["res"].get("baja_con_el_precio") for g in gs) else " Ojo: no se cumple en todos los públicos."),
        hall=hall, rec=rec, cau=cau)


def tabla_escenarios(d):
    esc, m = d["escenarios"], d["meta"]
    if not esc:
        return ""
    filas = [("Lo que cuesta que el anuncio se vea 1.000 veces", "cpm", lambda v: "%s %s" % (_n(v, 2), m["moneda"])),
             ("De cada 100 que lo ven, cuántos pinchan en él", "ctr", lambda v: "%s" % _n(v, 1)),
             ("De cada 100 que llegan a la página, cuántos se apuntan", "conversion", lambda v: "%s" % _n(v, 1))]
    res = [("Visitas a la página", "clics", lambda v: _n(v)), ("Personas apuntadas", "registros", lambda v: _n(v)),
           ("Lo que cuesta cada persona apuntada", "cpl", lambda v: "%s %s" % (_n(v, 2), m["moneda"])),
           ("Clientes que acaban pagando", "clientes", lambda v: _n(v, 1)),
           ("Lo que cuesta en anuncios cada cliente", "cac", lambda v: "%s %s" % (_n(v), m["moneda"])),
           ("Lo que paga en total un cliente mientras sigue siéndolo", "ltv", lambda v: "%s %s" % (_n(v), m["moneda"])),
           ("Veces que recuperas lo gastado por cliente", "ltv_cac", lambda v: _n(v, 1))]
    cab = "".join("<th>%s</th>" % e(s["nombre"]) for s in esc)
    cuerpo = "".join("<tr><td>%s</td>%s</tr>" % (e(a), "".join('<td class="n">%s</td>' % f(s["p"][k]) for s in esc)) for a, k, f in filas)
    cuerpo += '<tr class="sep"><td colspan="%d"></td></tr>' % (len(esc) + 1)
    cuerpo += "".join("<tr><td>%s</td>%s</tr>" % (e(a), "".join('<td class="n">%s</td>' % (f(s["r"][k]) if s["r"][k] is not None else "—") for s in esc)) for a, k, f in res)
    return '<div class="gw"><table class="esc"><thead><tr><th></th>%s</tr></thead><tbody>%s</tbody></table></div>' % (cab, cuerpo)


def bloque_test(d):
    t = (d["hallazgos"] or {}).get("test_real")
    if not t:
        return ""
    return ('<div class="test"><h3>%s</h3><p>%s</p><p class="decide"><b>El número que decide.</b> %s</p><p>%s</p></div>'
            % (e(t.get("nombre", "")), e(t.get("como", "")), e(t.get("numero", "")), e(t.get("despues", ""))))


def fuentes_medias(d):
    out = []
    for p in d["medias"]["parametros"]:
        fs = " · ".join('<a href="%s" target="_blank" rel="noopener">%s</a>' % (e(f["u"]), e(f["t"])) for f in p["fuentes"]) or "sin fuente: supuesto"
        out.append("<li><b>%s</b> %s. %s. %s</li>" % (e(p["nombre"]), chip(p["tipo"]), e(p["rango_publicado"].rstrip(". ")), fs))
    return '<ul class="metodo fuentes">' + "".join(out) + "</ul>"


# ── el prompt ───────────────────────────────────────────────────────────────────
def prompt_correccion(d):
    """El texto que el dueño del proyecto pega en su IA para corregir lo encontrado."""
    h, m = d.get("hallazgos") or {}, d["meta"]
    cambios = h.get("cambios") or []
    if not cambios:
        return ""
    firma = (h.get("firma") or {}).get("nombre") or "quien te preparó el informe"
    decisiones = [c for c in cambios if c.get("pregunta")]
    L = ["Hola. Te paso la evaluación de mi campaña. La han probado %d personas simuladas y la han comparado con una campaña buenísima y otra malísima de prueba. Quiero que me ayudes a corregirla." % m["n"],
         "", "Proyecto: %s." % (h.get("titulo") or "")]
    if h.get("para_quien"):
        L.append("Público: %s." % h["para_quien"])
    L += ["", "Trabaja sobre los textos de la campaña que ya tienes en esta conversación (anuncio, página de la lista de espera, mensajes de seguimiento y mensaje del lanzamiento). Si no los tienes, pídemelos antes de empezar y no escribas nada todavía.", ""]
    if decisiones:
        L += ["PASO 1. ANTES DE ESCRIBIR NADA, HAZME ESTAS PREGUNTAS", "Son decisiones mías. No inventes las respuestas. Si no te contesto alguna, deja ese cambio sin hacer y avísame al final.", ""]
        L += ["%d. %s" % (i, c["pregunta"]) for i, c in enumerate(decisiones, 1)]
        L.append("")
    L += ["PASO 2. CUANDO TE CONTESTE, HAZ ESTOS CAMBIOS, POR ESTE ORDEN", ""]
    for i, c in enumerate(cambios, 1):
        L.append("%d. %s" % (i, c["titulo"]))
        L.append("   Por qué: %s" % c.get("por_que", ""))
        if c.get("instruccion"):
            L.append("   Qué hacer: %s" % c["instruccion"])
        L.append("")
    extra = [a for a in (h.get("avisos") or []) if a.get("instruccion")]
    if extra:
        L += ["ADEMÁS, CORRIGE ESTO", ""] + ["- %s" % a["instruccion"] for a in extra] + [""]
    L += ["REGLAS",
          "- No inventes precios, plazos, funciones, cifras, clientes ni opiniones de clientes. Lo que no esté en la campaña o no te haya dicho yo, no existe.",
          "- No prometas nada que el producto no haga hoy. Si un cambio lo necesita, pregúntame.",
          "- No toques lo que nadie ha criticado: la marca, el tono y lo que ya funciona se quedan como están.",
          "- Frases cortas y palabras de todos los días, como se lo dirías a un cliente en persona.",
          "",
          "PASO 3. DEVUÉLVEMELO ASÍ, CON ESTOS TÍTULOS",
          "ANUNCIO: el texto completo, y qué se ve en la imagen o el vídeo.",
          "PÁGINA DE LA LISTA DE ESPERA: el texto completo, de arriba abajo.",
          "SEGUIMIENTO: cada mensaje después de apuntarse, en orden, diciendo cuándo se envía y por dónde (email o WhatsApp).",
          "MENSAJE DEL LANZAMIENTO: el texto completo.",
          "PRECIO: la cifra y cada cuánto se paga, o «sin precio» si todavía no lo he decidido.",
          "LO QUE HAS CAMBIADO: una lista corta, diciendo a qué cambio de arriba responde cada cosa.",
          "LO QUE NO HAS PODIDO CAMBIAR: lo que dependía de una decisión mía que no te he dado.",
          "",
          "Cuando lo tenga, se lo devolveré a %s para pasarlo otra vez por los mismos compradores y ver si ha mejorado." % firma]
    return "\n".join(L)


def bloque_prompt(d, boton=True):
    if not d.get("prompt"):
        return ""
    b = '<button class="btn" id="copiar" type="button">Copiar el prompt</button><span class="evi" id="copiado" role="status"></span>' if boton else ""
    return '<div class="prompt">%s<pre id="prompt">%s</pre></div>' % (b, e(d["prompt"]))


# ── estilos ─────────────────────────────────────────────────────────────────────
CSS = r"""
:root{color-scheme:light;--fondo:#f5f4f0;--sup:#fff;--tinta:#15171c;--tinta2:#5b5f67;--linea:#e2e0d8;--acento:#1b64be;
--c1:#dc3c3d;--c3:#d4d4d4;--c4:#84b9f3;--c5:#1b64be;--s1:#257de0;--s2:#7c5bd6;--s0:#b9bcc3;--pista:#efeee9;
--verde:#0a9a21;--ambar:#e8a20c;--rojo:#d63637;--gris:#9aa0a8;--verde-t:#006c10;--ambar-t:#7a5200;--rojo-t:#a51f20;
--neg:#dc3c3d;--pos:#1b64be;--cam:#15171c;--rep:#8d929b;--z-rojo:#f6d2d2;--z-ambar:#fbe8bd;--z-verde:#cfeed5}
:root[data-theme="dark"]{color-scheme:dark;--fondo:#111215;--sup:#1a1c20;--tinta:#efefef;--tinta2:#a4a7ae;--linea:#2e3137;--acento:#6aabf1;
--c1:#eb6263;--c3:#4a4d54;--c4:#2a62a8;--c5:#6aabf1;--s1:#338ced;--s2:#9b80ea;--s0:#4a4d54;--pista:#24262b;
--verde-t:#4fd266;--ambar-t:#fbc04a;--rojo-t:#f08c8d;--neg:#eb6263;--pos:#6aabf1;--cam:#efefef;--rep:#7d828b;
--z-rojo:#4a2324;--z-ambar:#4a3a14;--z-verde:#1d3d24}
*{box-sizing:border-box}
body{margin:0;background:var(--fondo);color:var(--tinta);font:15px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;-webkit-font-smoothing:antialiased}
h1,h2,h3,h4{margin:0;line-height:1.2;letter-spacing:-.01em}
h1{font-size:30px;font-weight:750}h2{font-size:20px;font-weight:700}h3{font-size:16px;font-weight:650}h4{font-size:14.5px;font-weight:650}
p{margin:.5em 0}a{color:var(--acento)}
.num,.t-val,.t-dentro,td.n,.tile-num{font-variant-numeric:tabular-nums}
.ceja{font-size:11.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--tinta2);font-weight:650}
.tarjeta{background:var(--sup);border:1px solid var(--linea);border-radius:14px;padding:20px}
.tarjeta>h3{margin-bottom:4px}.tarjeta>.sub{color:var(--tinta2);font-size:13.5px;margin:0 0 14px}
.semaforo{display:flex;gap:16px;align-items:center;border-radius:14px;padding:16px 20px;border:1px solid var(--linea);background:var(--sup)}
.sem-ico{width:50px;height:50px;border-radius:50%;display:grid;place-items:center;font-size:21px;color:#fff;flex:none}
.sem-rojo .sem-ico{background:var(--rojo)}.sem-ambar .sem-ico{background:var(--ambar);color:#3a2a00}.sem-verde .sem-ico{background:var(--verde)}.sem-gris .sem-ico{background:var(--gris)}
.sem-t{font-size:24px;font-weight:750;letter-spacing:-.015em}.sem-e{color:var(--tinta2)}
.tiles{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.tile{background:var(--sup);border:1px solid var(--linea);border-top:5px solid var(--gris);border-radius:12px;padding:12px 13px;display:flex;flex-direction:column;gap:4px}
.tile.t-verde{border-top-color:var(--verde)}.tile.t-ambar{border-top-color:var(--ambar)}.tile.t-rojo{border-top-color:var(--rojo)}
.tile-cab{display:flex;gap:7px;align-items:center;font-size:13.5px}.tile-pal{margin-left:auto;font-size:.8em;font-weight:600;color:var(--tinta2)}
.luz{font-size:12px}.t-verde .luz{color:var(--verde)}.t-ambar .luz{color:var(--ambar)}.t-rojo .luz{color:var(--rojo)}
.tile-num{font-size:25px;font-weight:750;letter-spacing:-.02em;line-height:1.1}
.tile-det{color:var(--tinta2);font-size:12.5px;line-height:1.4;flex:1}
.tile .sol{align-self:flex-start}
.luz-txt{font-weight:700;font-size:13px;white-space:nowrap}.luz-txt.t-verde{color:var(--verde-t)}.luz-txt.t-ambar{color:var(--ambar-t)}.luz-txt.t-rojo{color:var(--rojo-t)}
.cifras{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}
.cifra{background:var(--sup);border:1px solid var(--linea);border-radius:12px;padding:14px}
.cifra .num{font-size:23px;white-space:nowrap;font-weight:750;letter-spacing:-.02em;line-height:1.1}
.cifra .que{color:var(--tinta2);font-size:13px;margin:6px 0 8px}
.chip,.sol{display:inline-block;font-size:10.5px;font-weight:700;letter-spacing:.03em;padding:2px 8px;border-radius:99px;border:1px solid var(--linea);color:var(--tinta2);white-space:nowrap}
.chip-dato{color:var(--verde-t);border-color:currentColor}.chip-calculo{color:var(--acento);border-color:currentColor}
.chip-sin-verificar{color:var(--rojo-t);border-color:currentColor}.chip-supuesto{color:var(--ambar-t);border-color:currentColor}
.sol{border:0;color:#fff}.sol-firme{background:var(--verde-t)}.sol-probable{background:var(--acento)}.sol-por-probar{background:var(--ambar);color:#2e2100}
.chips{display:flex;gap:6px;flex-wrap:wrap}
.gw{overflow-x:auto;overflow-y:hidden}svg.g{width:100%;height:auto;display:block}
.t-eje{font-size:13px;fill:var(--tinta)}.t-val{font-size:13px;font-weight:650;fill:var(--tinta)}.t-nota{font-size:11.5px;fill:var(--tinta2)}
.t-dentro{font-size:12.5px;font-weight:700}.t-grande{font-size:22px;font-weight:800;fill:var(--tinta)}
.eje{stroke:var(--linea);stroke-width:1}.rango{stroke:var(--tinta2);stroke-width:2;opacity:.35}.objetivo{stroke:var(--tinta);stroke-width:2;stroke-dasharray:5 4}
.c1{fill:var(--c1)}.c3{fill:var(--c3)}.c4{fill:var(--c4)}.c5{fill:var(--c5)}.c1t,.c5t{fill:#fff}.c3t,.c4t{fill:#15171c}
:root[data-theme="dark"] .c3t,:root[data-theme="dark"] .c4t{fill:#fff}:root[data-theme="dark"] .c5t{fill:#10151c}
.real-b{fill:var(--tinta)}.s1{fill:var(--s1)}.s2{fill:var(--s2)}.s0{fill:var(--s0)}.pista{fill:var(--pista)}.hueca{fill:transparent;stroke:var(--tinta2);stroke-width:1.5;stroke-dasharray:4 3}
.d-neg{fill:var(--neg);stroke:var(--sup);stroke-width:2}.d-pos{fill:var(--pos);stroke:var(--sup);stroke-width:2}.d-cam{fill:var(--cam);stroke:var(--sup);stroke-width:2}
.d-rep{fill:none;stroke:var(--rep);stroke-width:2;stroke-dasharray:3 2}
.ad-l{stroke:var(--cam);stroke-width:3}.ad-azar{stroke-dasharray:4 4;opacity:.55}
.aviso-h{border-left:4px solid var(--ambar);background:color-mix(in srgb,var(--ambar) 12%,transparent);padding:8px 12px;border-radius:6px;margin:0 0 10px;font-size:.92em}.cautela{border:1px dashed var(--linea);border-radius:8px;padding:8px 12px}
.z-rojo{fill:var(--z-rojo)}.z-ambar{fill:var(--z-ambar)}.z-verde{fill:var(--z-verde)}.marca{fill:var(--tinta)}.marca-rep{stroke:var(--rep);stroke-width:3;stroke-dasharray:3 2}
.ley{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:10px;font-size:12.5px;color:var(--tinta2)}
.ley i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.ley i.c1{background:var(--c1)}.ley i.c3{background:var(--c3)}.ley i.c4{background:var(--c4)}.ley i.c5{background:var(--c5)}
.ley i.s1{background:var(--s1)}.ley i.s2{background:var(--s2)}.ley i.s0{background:var(--s0)}
.ley i.d-neg,.ley i.d-pos,.ley i.d-cam,.ley i.d-rep{border-radius:50%}.ley i.d-neg{background:var(--neg)}.ley i.d-pos{background:var(--pos)}.ley i.d-cam{background:var(--cam)}.ley i.d-rep{border:2px dashed var(--rep)}
.cambios{margin:0;padding:0;list-style:none;counter-reset:c;display:grid;gap:10px}
.cambios li{counter-increment:c;position:relative;padding:14px 16px 12px 56px;background:var(--sup);border:1px solid var(--linea);border-radius:12px}
.cambios li::before{content:counter(c);position:absolute;left:16px;top:14px;width:28px;height:28px;border-radius:50%;background:var(--tinta);color:var(--sup);display:grid;place-items:center;font-weight:750;font-size:14px}
.cab{display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap}
.evi{color:var(--tinta2);font-size:13px}.gana{font-size:13.5px}
.avisos,.descartes{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.avisos li{padding:12px 14px;border-left:3px solid var(--linea);background:var(--sup);border-radius:0 10px 10px 0}
.descartes li{font-size:13.5px;color:var(--tinta2);padding:8px 12px;border:1px dashed var(--linea);border-radius:10px}
.descartes b{color:var(--tinta)}
.paso{padding:12px 0;border-bottom:1px solid var(--linea)}.paso:last-child{border-bottom:0}
blockquote{margin:7px 0 0;padding:7px 12px;border-left:3px solid var(--c1);background:var(--fondo);border-radius:0 8px 8px 0;font-size:13.5px}
cite{display:block;font-style:normal;color:var(--tinta2);font-size:12px;margin-top:2px}
.test{background:var(--sup);border:1px solid var(--linea);border-radius:14px;padding:16px 18px}
.test .decide{padding:10px 12px;border-radius:10px;background:var(--z-verde)}
.pie{color:var(--tinta2);font-size:12.5px}
.prompt pre{white-space:pre-wrap;word-break:break-word;font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--sup);border:1px solid var(--linea);border-radius:12px;padding:14px;margin:10px 0 0;max-height:440px;overflow:auto}
table.esc{border-collapse:collapse;width:100%;min-width:520px;font-size:13px}
table.esc th{text-align:right;color:var(--tinta2);font-weight:650;font-size:12px;padding:6px 8px;border-bottom:1px solid var(--linea);vertical-align:bottom}
table.esc th:first-child{text-align:left}table.esc td{padding:6px 8px;border-bottom:1px solid var(--linea)}table.esc td.n{text-align:right;font-variant-numeric:tabular-nums}
table.esc tr.sep td{border:0;padding:3px}
.metodo{padding-left:1.1em}.metodo li{margin:.35em 0}.fuentes li{font-size:13px}
.dentro{display:grid;grid-template-columns:1fr;gap:10px}.pieza .ej{color:var(--tinta);background:var(--fondo);border-radius:8px;padding:6px 10px;margin-top:6px}.pn{display:inline-grid;place-items:center;width:22px;height:22px;border-radius:50%;background:var(--acento);color:#fff;font-size:12px;margin-right:8px;vertical-align:1px}.pieza{border:1px solid var(--linea);border-left:4px solid var(--acento);border-radius:10px;padding:10px 14px;background:var(--sup)}.pieza b{font-size:14.5px}.pieza p{margin:.3em 0 0;font-size:13px;color:var(--tinta2)}
.p2-t td:first-child{color:var(--tinta2);width:30%}.p2-h{margin-top:6px}
.huecos{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.hueco{border:1px solid var(--linea);border-radius:12px;padding:12px 14px;background:var(--sup)}.hueco p{margin:.35em 0;font-size:13.5px}
blockquote.cm{border-left-color:var(--s1)}table.comp-t td{vertical-align:top;font-size:12.5px}table.comp-t th{text-align:left}table.comp-t td.n{text-align:left}
.analistas{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.analista{border:1px solid var(--linea);border-radius:12px;padding:12px 14px;background:var(--sup)}
.analista p{margin:.35em 0;font-size:13px}.crit{margin:6px 0;padding-left:1.1em;font-size:12.5px;color:var(--tinta2)}.crit b{color:var(--tinta)}
.firma{display:flex;justify-content:space-between;gap:10px;align-items:flex-end;color:var(--tinta2);font-size:12.5px}
.firma b{color:var(--tinta)}
"""

CSS_DASH = r"""
.marco{max-width:1180px;margin:0 auto;padding:22px 18px 60px}
header.cab-p{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;flex-wrap:wrap;margin-bottom:16px}
header.cab-p p{color:var(--tinta2);margin:.3em 0 0;max-width:72ch}
.btn{font:inherit;font-size:13px;padding:7px 12px;border-radius:9px;border:1px solid var(--linea);background:var(--sup);color:var(--tinta);cursor:pointer}
.btn[aria-pressed="true"]{background:var(--tinta);color:var(--sup);border-color:var(--tinta)}
.rej{display:grid;gap:14px;grid-template-columns:repeat(12,minmax(0,1fr));margin-top:14px}.rej>*{min-width:0}
.c12{grid-column:span 12}.c7{grid-column:span 7}.c5{grid-column:span 5}.c6{grid-column:span 6}.c4{grid-column:span 4}.c8{grid-column:span 8}
.pasos2{columns:2 420px;column-gap:28px}.pasos2 .paso{break-inside:avoid}
h2.sec{margin:34px 0 4px}p.sec{color:var(--tinta2);margin:0 0 10px;max-width:78ch}
.mesa{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:16px}
.fader{padding:10px 0;border-bottom:1px solid var(--linea)}.fader:last-child{border-bottom:0}
.fader-cab{display:flex;justify-content:space-between;gap:8px;align-items:baseline}
.fader label{font-weight:650;font-size:13.5px}.fader output{font-weight:750;font-variant-numeric:tabular-nums;font-size:15px}
.fader input[type=range]{width:100%;accent-color:var(--tinta);margin:6px 0 2px}
.fader .ref{font-size:11.5px;color:var(--tinta2);display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.fader .ref .chip{font-size:10px;padding:1px 6px}
.presets{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px}
.kpis{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.kpi{background:var(--fondo);border-radius:10px;padding:10px 12px}.kpi .v{font-size:22px;font-weight:750;font-variant-numeric:tabular-nums;letter-spacing:-.02em}.kpi .k{font-size:12px;color:var(--tinta2)}
.veredicto{margin-top:12px;padding:12px 14px;border-radius:10px;font-size:14px}
.veredicto.bien{background:var(--z-verde)}.veredicto.medio{background:var(--z-ambar)}.veredicto.mal{background:var(--z-rojo)}
.filtros{display:flex;gap:10px;flex-wrap:wrap;margin:6px 0 12px}
select{max-width:100%;font:inherit;font-size:13px;padding:6px 10px;border-radius:9px;border:1px solid var(--linea);background:var(--sup);color:var(--tinta)}
.tabla{overflow-x:auto;padding:6px 10px}table.comp{border-collapse:collapse;width:100%;font-size:13px}
table.comp th{text-align:left;color:var(--tinta2);font-weight:650;font-size:12px;padding:8px 8px;border-bottom:1px solid var(--linea);white-space:nowrap}
table.comp td{padding:8px 8px;border-bottom:1px solid var(--linea);vertical-align:top}table.comp td.n{text-align:center}
tr.fila{cursor:pointer}tr.fila:hover td{background:var(--fondo)}tr.det td{background:var(--fondo);font-size:13px}
tr.det dl{display:grid;grid-template-columns:150px 1fr;gap:6px 12px;margin:4px 0}tr.det dt{font-weight:650}tr.det dd{margin:0;color:var(--tinta2)}
.p{display:inline-grid;place-items:center;min-width:28px;height:22px;padding:0 4px;border-radius:6px;font-weight:750;font-size:12px}
.p1{background:var(--c1);color:#fff}.p2{background:#ec9c9c;color:#15171c}.p3{background:var(--c3);color:#15171c}.p4{background:var(--c4);color:#15171c}.p5{background:var(--c5);color:#fff}
:root[data-theme="dark"] .p2{background:#8f4546;color:#fff}:root[data-theme="dark"] .p3,:root[data-theme="dark"] .p4{color:#fff}
#tip{position:fixed;pointer-events:none;z-index:9;background:var(--tinta);color:var(--sup);font-size:12.5px;padding:6px 9px;border-radius:8px;max-width:300px;opacity:0;transition:opacity .08s}
@media(max-width:860px){.huecos,.analistas{grid-template-columns:1fr}.c7,.c5,.c6,.c4,.c8{grid-column:span 12}.mesa{grid-template-columns:1fr}.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}h1{font-size:24px}.tarjeta{padding:16px 14px}.marco{padding:16px 12px 50px}.sem-t{font-size:20px}tr.det dl{grid-template-columns:1fr}}
"""

JS_COMUN = r"""
(function(){
 var raiz=document.documentElement,tip=document.getElementById('tip');
 try{var g=localStorage.getItem('tema');if(g)raiz.dataset.theme=g}catch(e){}
 if(!raiz.dataset.theme&&matchMedia('(prefers-color-scheme: dark)').matches)raiz.dataset.theme='dark';
 document.getElementById('tema').addEventListener('click',function(){
  raiz.dataset.theme=raiz.dataset.theme==='dark'?'light':'dark';try{localStorage.setItem('tema',raiz.dataset.theme)}catch(e){}});
 document.addEventListener('pointermove',function(ev){
  var t=ev.target.closest&&ev.target.closest('[data-tip]');
  if(!t||!t.dataset.tip){tip.style.opacity=0;return}
  tip.textContent=t.dataset.tip;tip.style.opacity=1;
  var x=Math.min(ev.clientX+14,innerWidth-tip.offsetWidth-8),y=ev.clientY+16;
  if(y+tip.offsetHeight>innerHeight-8)y=ev.clientY-tip.offsetHeight-10;
  tip.style.left=x+'px';tip.style.top=y+'px'});
 var bc=document.getElementById('copiar');
 if(bc)bc.addEventListener('click',function(){
  var t=document.getElementById('prompt'),m=document.getElementById('copiado');
  function sel(){var r=document.createRange();r.selectNodeContents(t);var s=getSelection();s.removeAllRanges();s.addRange(r);m.textContent='Seleccionado: cópialo con Ctrl+C o con el menú del teléfono.'}
  try{navigator.clipboard.writeText(t.textContent).then(function(){m.textContent='Copiado.'},sel)}catch(e){sel()}});
})();
"""

JS_FADERS = r"""
(function(){
 var D=JSON.parse(document.getElementById('datos').textContent);
 if(!D.fader)return;
 var F=D.fader,P=F.parametros,A=F.anuncios,M=F.moneda,val={},cont=document.getElementById('faders');
 function n(x,d){if(x==null||!isFinite(x))return '—';d=d||0;var s=Math.abs(x).toFixed(d).split('.');s[0]=s[0].replace(/\B(?=(\d{3})+(?!\d))/g,'.');return (x<0?'-':'')+s.join(',')}
 function esc(s){var d=document.createElement('div');d.textContent=s==null?'':s;return d.innerHTML}
 var NT={dato:'Dato',supuesto:'Supuesto',simulado:'Simulado',calculo:'Cálculo'};
 function fmt(p,v){var d=p.paso<1?1:0;if(p.unidad==='%')return n(v,d)+' %';return n(v,p.paso<1?2:0)+' '+p.unidad}
 P.forEach(function(p){
  val[p.clave]=p.media;
  var el=document.createElement('div');el.className='fader';
  el.innerHTML='<div class="fader-cab"><label for="f-'+p.clave+'">'+esc(p.nombre)+'</label><output id="o-'+p.clave+'"></output></div>'+
   '<input type="range" id="f-'+p.clave+'" min="'+p.min+'" max="'+p.max+'" step="'+p.paso+'" value="'+p.media+'">'+
   '<div class="ref"><span class="chip chip-'+p.tipo+'">'+(NT[p.tipo]||p.tipo)+'</span><span>Media: '+esc(fmt(p,p.media))+'. '+esc(p.rango_publicado)+'</span></div>';
  cont.appendChild(el);
  el.querySelector('input').addEventListener('input',function(ev){val[p.clave]=+ev.target.value;marcar(null);pinta()})});
 var ia=document.getElementById('f-anuncios'),oa=document.getElementById('o-anuncios');
 ia.addEventListener('input',function(){A=+ia.value;pinta()});
 function modelo(p){var imp=p.cpm?A/p.cpm*1000:0,cl=imp*p.ctr/100,reg=cl*p.conversion/100,co=reg*p.contestan/100,de=co*p.demo/100,cli=de*p.cierre/100,
  ltv=p.churn?p.precio/(p.churn/100):null,cac=cli?A/cli:null;
  return {impresiones:imp,clics:cl,registros:reg,contestan:co,demos:de,clientes:cli,cpl:reg?A/reg:null,cac:cac,mrr:cli*p.precio,ltv:ltv,ltv_cac:(ltv&&cac)?ltv/cac:null,meses:(cac&&p.precio)?cac/p.precio:null}}
 function marcar(k){document.querySelectorAll('[data-preset]').forEach(function(b){b.setAttribute('aria-pressed',b.dataset.preset===k?'true':'false')})}
 document.querySelectorAll('[data-preset]').forEach(function(b){b.addEventListener('click',function(){
  var pr=F.presets[b.dataset.preset];Object.keys(pr).forEach(function(k){val[k]=pr[k];var i=document.getElementById('f-'+k);if(i)i.value=pr[k]});marcar(b.dataset.preset);pinta()})});
 function barras(r){
  var etapas=[['Clics',r.clics],['Registros',r.registros],['Contestan',r.contestan],['Demos',r.demos],['Clientes',r.clientes]];
  var W=520,et=96,z=W-et-70,mx=Math.max(r.clics,1),h=etapas.length*36+8,o='';
  etapas.forEach(function(e,i){var y=6+i*36,w=Math.max(z*Math.sqrt(e[1]/mx),e[1]>0?2:0);
   o+='<text class="t-eje" x="'+(et-10)+'" y="'+(y+17)+'" text-anchor="end">'+e[0]+'</text>'+
      '<rect class="s1" x="'+et+'" y="'+(y+4)+'" width="'+w.toFixed(1)+'" height="18" rx="4" data-tip="'+e[0]+': '+n(e[1],e[1]<10?1:0)+'"></rect>'+
      '<text class="t-val" x="'+(et+w+8).toFixed(1)+'" y="'+(y+18)+'">'+n(e[1],e[1]<10?1:0)+'</text>'});
  if(F.objetivo){var xo=et+z*Math.sqrt(Math.min(F.objetivo/mx,1));o+='<line class="objetivo" x1="'+xo.toFixed(1)+'" y1="38" x2="'+xo.toFixed(1)+'" y2="68"></line><text class="t-nota" x="'+(xo+4).toFixed(1)+'" y="78">objetivo '+n(F.objetivo)+'</text>'}
  document.getElementById('f-embudo').innerHTML='<svg class="g" viewBox="0 0 '+W+' '+(h+14)+'" role="img" aria-label="Embudo del escenario">'+o+'</svg>'+
   '<p class="evi">Barras en escala de raíz cuadrada para que se vean las etapas pequeñas; las cifras son las reales.</p>'}
 function pinta(){
  oa.textContent=n(A)+' '+M;
  P.forEach(function(p){document.getElementById('o-'+p.clave).textContent=fmt(p,val[p.clave])});
  var r=modelo(val),k=document.getElementById('kpis');
  k.innerHTML=[['Registros',n(r.registros)],['Coste por registro',r.cpl?n(r.cpl,2)+' '+M:'—'],['Clientes',n(r.clientes,1)],['Coste de anuncios por cliente',r.cac?n(r.cac)+' '+M:'—'],
   ['Ingreso mensual de esos clientes',n(r.mrr)+' '+M],['Lo que deja un cliente (LTV)',r.ltv?n(r.ltv)+' '+M:'—']].map(function(x){return '<div class="kpi"><div class="v">'+x[1]+'</div><div class="k">'+x[0]+'</div></div>'}).join('');
  barras(r);
  var v=document.getElementById('veredicto'),q=r.ltv_cac;
  if(q==null){v.className='veredicto mal';v.textContent='Con estos valores no sale ningún cliente.'}
  else{v.className='veredicto '+(q>=3?'bien':(q>=1?'medio':'mal'));
   v.innerHTML='<b>Cada euro en anuncios devuelve '+n(q,1)+' € a lo largo de la vida del cliente.</b> '+(q>=3?'Por encima de 3: un margen sano.':(q>=1?'Entre 1 y 3: se recupera, pero justo.':'Por debajo de 1: cada cliente cuesta más de lo que deja.'))+
    (r.meses?' Se tarda '+n(r.meses,1)+' meses en recuperar lo que costó traerlo.':'')+' Solo cuenta el gasto en anuncios, no el del equipo.'}}
 marcar('mercado');pinta();
})();
"""

JS_TABLA = r"""
(function(){
 var D=JSON.parse(document.getElementById('datos').textContent),C=D.compradores||[],PS=D.pasos||[];
 var fs=document.getElementById('f-seg'),fb=document.getElementById('f-baja'),tb=document.getElementById('cuerpo'),cu=document.getElementById('cuantos');
 if(!tb)return;
 function esc(s){var d=document.createElement('div');d.textContent=s==null?'':s;return d.innerHTML}
 var NB={};PS.forEach(function(p){NB[p.clave]=p.nombre});NB['ninguno']='No se baja';
 function op(sel,vals,et){vals.forEach(function(v){var o=document.createElement('option');o.value=v;o.textContent=et?et[v]||v:v;sel.appendChild(o)})}
 op(fs,Array.from(new Set(C.map(function(c){return c.segmento}))));
 op(fb,PS.map(function(p){return p.clave}).concat(['ninguno']).filter(function(k){return C.some(function(c){return (c.se_baja||'ninguno')===k})}),NB);
 function nota(v){if(v==null)return '<span class="p">—</span>';var r=Math.round(v);return '<span class="p p'+r+'">'+String(v).replace('.',',')+'</span>'}
 function pinta(){
  var s=fs.value,b=fb.value,L=C.filter(function(c){return(!s||c.segmento===s)&&(!b||(c.se_baja||'ninguno')===b)});
  cu.textContent=L.length+' de '+C.length+' compradores · toca una fila para leer lo que dijo';
  tb.innerHTML=L.map(function(c,i){
   var ps=PS.map(function(p){return '<td class="n">'+nota(c[p.clave])+'</td>'}).join('');
   var det='<dl>'+PS.map(function(p){return '<dt>'+esc(p.nombre)+'</dt><dd>'+esc((c.textos||{})[p.clave]||'')+'</dd>'}).join('')+
    '<dt>Qué le haría seguir</dt><dd>'+esc(c.que_me_haria_seguir||'')+'</dd><dt>Su duda de partida</dt><dd>'+esc(c.duda||'')+'</dd></dl>';
   return '<tr class="fila" data-i="'+i+'" tabindex="0" aria-expanded="false"><td><b>'+esc(c.nombre)+'</b>, '+c.edad+'<br><span class="evi">'+esc(c.segmento)+'</span></td>'+ps+
    '<td>'+esc(NB[c.se_baja||'ninguno']||'')+'</td><td>'+esc(c.opcion||'')+'</td><td class="n">'+(c.precio_max!=null?c.precio_max+' '+(D.meta.moneda||''):'—')+'</td></tr>'+
    '<tr class="det" hidden><td colspan="'+(PS.length+4)+'">'+det+'</td></tr>'}).join('')}
 tb.addEventListener('click',function(ev){var f=ev.target.closest('tr.fila');if(!f)return;var d=f.nextElementSibling;d.hidden=!d.hidden;f.setAttribute('aria-expanded',String(!d.hidden))});
 tb.addEventListener('keydown',function(ev){if(ev.key==='Enter'||ev.key===' '){var f=ev.target.closest('tr.fila');if(f){ev.preventDefault();f.click()}}});
 fs.addEventListener('change',pinta);fb.addEventListener('change',pinta);pinta();
})();
"""


def _fecha(iso):
    meses = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
    a, m, dd = iso.split("-")
    return "%d de %s de %s" % (int(dd), meses[int(m) - 1], a)


def _tarjeta(clase, titulo, sub, cuerpo):
    if not cuerpo:
        return ""
    return '<section class="tarjeta %s"><h3>%s</h3><p class="sub">%s</p>%s</section>' % (clase, e(titulo), e(sub), cuerpo)


def bloque_dentro(d):
    """Qué hay dentro de Prelanza, explicado sin dar nada por sabido: qué es cada pieza, para qué sirve y un ejemplo de esta campaña."""
    m, mk, an, f, eco = d["meta"], d.get("mercado"), d.get("analistas"), d["fiabilidad"], d["economia"]
    n, a = m["n"], f.get("acuerdo") or {}
    P = []
    cita = next((c for p in d["pasos"] for c in p["citas"]), None)
    ej = ""
    if cita:
        t = cita["texto"]
        t = t if len(t) <= 170 else t[:t.rfind(" ", 0, 170)] + "…"
        ej = "%s, una de ellas, dijo ante el anuncio: «%s»" % (cita["nombre"], t)
    P.append(("%d personas inventadas, pero realistas" % n,
              "Con inteligencia artificial creamos %d personas que se parecen al público de la campaña. Cada una tiene su negocio, lo que factura al año y su manera de comprar: una mira primero el precio, otra lo deja todo para luego, otra no decide nada sin preguntar a su gestor. "
              "A cada una le enseñamos la campaña por separado, sin que vea lo que dicen las demás, y nos cuenta con sus palabras qué haría en cada paso y por qué." % n, ej))
    if a.get("exacto") is not None:
        P.append(("Dos revisores que no saben de quién es cada respuesta",
                  "Las personas no ponen nota: escriben lo que harían. Para convertir eso en números, dos revisores leen cada respuesta y la puntúan del 1 («no lo haría») al 5 («lo haría seguro»). "
                  "No saben si la respuesta es de tu campaña o de las campañas de prueba que explicamos abajo, así que no pueden favorecer a nadie.",
                  "Puntuaron %s respuestas y pusieron exactamente la misma nota en %s de cada 100. Cuando dos personas que trabajan por separado coinciden tanto, la nota es de fiar." % (_n(a.get("items", 0)), _n(100 * a["exacto"]))))
    if f["pasos"]:
        P.append(("Una campaña buenísima y otra malísima, para comparar",
                  "Es como comprobar una báscula con una pesa que sabes que pesa un kilo. Nos inventamos una campaña muy buena (precio claro y barato, prueba gratis, sin permanencia, una persona que te atiende) "
                  "y otra muy mala (cara, con permanencia, llena de palabras técnicas, que no se puede usar hasta dentro de meses y con llamadas insistentes), y se las enseñamos a las mismas personas. "
                  "Si no vieran la diferencia entre las dos, no servirían para juzgar la tuya.",
                  "Ven la diferencia en %d de los %d pasos. Y así sale la nota: la malísima es el 0, la buenísima el 100, y esta campaña cae en el %s." % (f["separa"], f["pasos"], _n(d["global"]))))
    if f["ruido"] is not None and d.get("global_rep") is not None:
        P.append(("La misma prueba, dos veces",
                  "Si tiras una moneda dos veces, no siempre sale lo mismo. Con estas personas pasa algo parecido: un día contestan un poco distinto que otro. "
                  "Por eso pasamos la campaña dos veces por las mismas personas, sin tocar nada, y miramos cuánto se mueve la nota. Ese pequeño baile es el margen de error: un cambio más pequeño que eso no lo contamos como cambio de verdad.",
                  "Salió %s la primera vez y %s la segunda: casi igual. El resultado es estable." % (_n(d["global"]), _n(d["global_rep"]))))
    esp = sorted([t for t in d["temas"] if t["clase"] == "espontaneo"], key=lambda t: -t["tasa"])
    art = [t for t in d["temas"] if t["clase"] == "artefacto"]
    ej = []
    if art:
        t = art[0]
        ej.append("A %d personas les dimos de serie la preocupación de «%s». La mencionan %d de ellas, pero ninguna de las otras %d. Conclusión: esa duda la pusimos nosotros, no la provoca la campaña, y no la contamos."
                  % (t["sembrados"], t["tema"], t["sembrados_nombran"], t["libres"]))
    if esp:
        t = esp[0]
        ej.append("En cambio, de las %d personas que no traían el %s como preocupación, lo sacaron por su cuenta %d. Eso sí es real." % (t["libres"], t["tema"], t["libres_nombran"]))
    P.append(("Lo que preocupa de verdad, y lo que no",
              "En la vida real cada uno viene con sus manías, así que al crear a las personas les dimos a algunas una preocupación de serie, por ejemplo «mi gestoría tiene que dar el visto bueno a todo». "
              "El riesgo es que luego esas personas hablen de su preocupación y creamos que la campaña la provoca. Para no caer en esa trampa, separamos a quien ya traía la preocupación de quien no, "
              "y solo damos por buena una preocupación cuando la sacan por su cuenta personas que no la traían.", " ".join(ej)))
    if mk:
        prods = list((mk.get("por_producto") or {}).keys())
        P.append(("%d opiniones reales de clientes de la competencia" % mk.get("n_total", 0),
                  "Esto no es simulado. Leímos una por una %d opiniones de clientes reales de %d programas parecidos (%s…), sobre todo las de 1 a 3 estrellas, y apuntamos de qué se quejaba cada una. "
                  "También miramos lo que cobran y cuántos días dejan probar gratis. Así sabemos qué odia la gente de lo que ya existe y qué hueco se puede ocupar. Cada opinión que citamos lleva su enlace para que cualquiera la pueda ver."
                  % (mk.get("n_total", 0), len(prods), ", ".join(prods[:3])),
                  "Lo que más se repite: fallos y lentitud, que la atención al cliente tarda o solo responde un robot, y cobros inesperados."))
    if an and an.get("analistas"):
        cp, ct = coinciden_precio(an)
        P.append(("Cinco expertos que opinan cada uno por su cuenta",
                  "Además de las %d personas, cinco expertos simulados revisan la campaña como lo haría un profesional: uno de anuncios, un director comercial, un analista financiero, uno de producto (cómo es el programa, su precio y su prueba gratis) y un experto legal, que busca promesas que no se pueden cumplir o problemas con la ley. "
                  "Ninguno ve lo que dijeron las personas, para que no se dejen influir. Cada uno la revisa tres veces por separado y damos la media. Si los expertos y las personas llegan a lo mismo por caminos distintos, es una señal muy fuerte." % n,
                  "Los %d de %d dijeron que lo primero que hay que arreglar es el precio, igual que las personas. Y el experto legal vio algo que nadie más había visto: para escribir a alguien por WhatsApp hace falta su permiso." % (cp, ct)))
    if eco:
        ej = ""
        if eco.get("objetivo") and d["escenarios"]:
            ej = "El plan espera %s personas apuntadas con %s %s de anuncios. Con las cifras habituales del sector salen unas %s." % (
                _n(eco["objetivo"]), _n(eco["anuncios"]), m["moneda"], _n(d["escenarios"][1]["r"]["registros"]))
        P.append(("Las cuentas, con cifras de verdad",
                  "Comprobamos si lo que promete el plan es posible con el dinero que hay. Para eso usamos las cifras habituales del sector: cuánto cuesta que un anuncio se vea mil veces, cuánta gente pincha en él y cuánta se apunta al llegar a la página. "
                  "Esos números no nos los inventamos: salen de estudios publicados, y al final del informe tienes el enlace de cada uno.", ej))
    P.append(("Cada cifra dice de dónde sale",
              "Al lado de los datos hay una etiqueta. «Dato comprobado»: algo que puedes abrir y ver tú mismo. «Cuenta»: una operación con las cifras de la campaña. «Simulación»: lo que dicen las personas inventadas. «Suposición»: algo que no venía en la campaña y que tuvimos que imaginar para poder probarla. "
              "Así nunca se mezcla lo seguro con lo que solo es una pista, y sabes cuánto fiarte de cada cosa.", ""))
    P.append(("El propio programa también pasa revisión",
              "Igual que un coche pasa la ITV, Prelanza tiene más de 80 comprobaciones automáticas que se ejecutan cada vez que lo tocamos: que las sumas salen bien, que no se cuenta a nadie dos veces, que un precio escrito con coma no se lee mal o que un dato que falta no se cuenta como cero. "
              "Si alguna falla, se arregla antes de entregar nada.", ""))
    out = []
    for i, (t, x, ejemplo) in enumerate(P, 1):
        out.append('<div class="pieza"><b><span class="pn">%d</span>%s</b><p>%s</p>%s</div>' % (
            i, e(t), e(x), ('<p class="ej"><b>En esta campaña:</b> %s</p>' % e(ejemplo)) if ejemplo else ""))
    return '<div class="dentro">' + "".join(out) + "</div>"

def texto_fiabilidad(d):
    f, m = d["fiabilidad"], d["meta"]
    partes = []
    if f["separa"] is not None and f["pasos"]:
        partes.append("<b>Saben distinguir.</b> Las %d personas puntuaron mejor la campaña buenísima que la malísima en %d de los %d pasos. "
                      "Si no supieran ver la diferencia, este informe no valdría nada." % (m["n"], f["separa"], f["pasos"]))
    if f["ruido"] is not None:
        sr = sum(1 for x in f["comparaciones"].get("repeticion", []) if x["se_nota"])
        partes.append("<b>No es casualidad.</b> Repetimos la prueba con tu campaña y las mismas personas, y la nota %s. "
                      "Por eso, en este informe, un cambio pequeño no lo contamos como cambio." % (
                          "salió casi igual" if sr == 0 else "cambió en %d paso%s: esos pasos se leen con cuidado" % (sr, "" if sr == 1 else "s")))
    a = f.get("acuerdo") or {}
    if a.get("exacto") is not None:
        partes.append("<b>Nadie hace trampa.</b> Las respuestas las puntuaron dos revisores que no sabían de qué campaña eran. "
                      "Pusieron exactamente la misma nota en %s de cada 100 respuestas." % _n(100 * a["exacto"]))
    return partes


# ── dashboard ───────────────────────────────────────────────────────────────────
def bloque_antes_despues_dash(d):
    if not d.get("antes_despues"):
        return ""
    return ('<h2 class="sec">Antes y después</h2><p class="sec">Qué pasa si se aplican los cambios: la campaña corregida, vista por las mismas personas.</p>'
            '<section class="tarjeta">%s</section>' % bloque_antes_despues(d))


def bloque_analistas_dash(d):
    an = d.get("analistas")
    if not an or not an.get("analistas"):
        return ""
    cp, ct = coinciden_precio(an)
    return ('<h2 class="sec">Los expertos: %s sobre 10</h2><p class="sec">%s</p>'
            '<div class="rej"><section class="tarjeta c12"><h3>La nota de cada uno</h3><p class="sub">%d de %d dicen que lo primero es el precio, sin saber lo que dijeron las personas simuladas.</p>%s</section>'
            '<section class="c12">%s</section></div>' % (_n(an["nota"], 1), e("Cinco expertos simulados (anuncios, ventas, finanzas, producto y legal) que solo vieron la campaña, el presupuesto y los precios de la competencia. Cada uno opinó tres veces por separado; damos la media."), cp, ct, g_analistas(d, 700, 280), tabla_analistas(d)))


def bloque_mercado_dash(d):
    m = d.get("mercado")
    if not m:
        return ""
    return ('<h2 class="sec">El mercado</h2><p class="sec">%s</p>'
            '<div class="rej"><section class="tarjeta c7"><h3>De qué se quejan, desde 2024</h3><p class="sub">%d reseñas con motivo. Toca las barras.</p>%s</section>'
            '<section class="tarjeta c5"><h3>Con sus palabras</h3>%s<p class="evi" style="margin-top:10px">%s</p></section>'
            '<section class="tarjeta c12"><h3>Los huecos que CRMe puede ocupar</h3><p class="sub">Lo que el mercado pide y la campaña todavía no dice.</p>%s</section>'
            '<section class="tarjeta c12"><h3>Con quién se compara</h3><p class="sub">Precios publicados, sin IVA.</p>%s</section></div>'
            % (e(m.get("metodo", "")), m.get("n_2024", 0), g_quejas(d, 600, 260), bloque_citas_mercado(d), e((m.get("elogios") or {}).get("texto", "")),
               bloque_huecos(d), tabla_competidores(d)))


def render_dashboard(d):
    h, m = d["hallazgos"] or {}, d["meta"]
    titulo = h.get("titulo") or "Panel de compradores"
    firma = h.get("firma") or {}
    fader = None
    if d["economia"]:
        pres = {s["clave"]: s["p"] for s in d["escenarios"]}
        fader = {"parametros": d["medias"]["parametros"], "anuncios": d["economia"]["anuncios"], "objetivo": d["economia"].get("objetivo"),
                 "moneda": m["moneda"], "presets": pres}
    datos_js = json.dumps({"fader": fader, "compradores": d["compradores"], "meta": {"moneda": m["moneda"]},
                           "pasos": [{"clave": p["clave"], "nombre": p["nombre"]} for p in d["pasos"]]}, ensure_ascii=False).replace("</", "<\\/")
    mesa = ""
    if fader:
        an = d["economia"]["anuncios"]
        mesa = ('<h2 class="sec">Haz tus propias cuentas</h2><p class="sec">Mueve cada control y mira qué sale. Empieza con las cifras habituales del sector; '
                'el botón «Lo que supone el plan» pone los valores que necesita la campaña para llegar a su objetivo. Cada fader dice si su media es un dato con fuente o un supuesto.</p>'
                '<div class="mesa"><section class="tarjeta"><div class="presets">%s</div>'
                '<div class="fader"><div class="fader-cab"><label for="f-anuncios">Presupuesto de anuncios</label><output id="o-anuncios"></output></div>'
                '<input type="range" id="f-anuncios" min="200" max="%d" step="100" value="%d"><div class="ref"><span class="chip chip-dato">Campaña</span><span>El de la campaña: %s %s de anuncios (%s %s en total).</span></div></div>'
                '<div id="faders"></div></section>'
                '<section class="tarjeta"><h3>Lo que sale</h3><p class="sub">Calculado al momento con los valores de la izquierda.</p><div class="kpis" id="kpis"></div>'
                '<div id="f-embudo" style="margin-top:12px"></div><div class="veredicto" id="veredicto" role="status"></div></section></div>'
                % ("".join('<button class="btn" type="button" data-preset="%s" aria-pressed="false">%s</button>' % (e(s["clave"]), e(s["nombre"])) for s in d["escenarios"]),
                   max(10000, int(an * 3)), int(an), _n(an), m["moneda"], _n(d["economia"].get("total")), m["moneda"]))
    tabla = ('<h2 class="sec">Las %d personas, una por una</h2><p class="sec">La nota de cada paso es la media de los dos revisores, de 1 («no») a 5 («sí»).</p>'
             '<div class="filtros"><select id="f-seg" aria-label="Tipo de negocio"><option value="">Todos los tipos de negocio</option></select>'
             '<select id="f-baja" aria-label="Dónde se baja"><option value="">Se bajen donde se bajen</option></select><span class="evi" id="cuantos" style="align-self:center"></span></div>'
             '<div class="tarjeta tabla"><table class="comp"><thead><tr><th>Comprador</th>%s<th>Se baja en</th><th>Elegiría</th><th>Pagaría como mucho</th></tr></thead><tbody id="cuerpo"></tbody></table></div>'
             % (m["n"], "".join("<th>%s</th>" % e(p["apartado"].replace("El ", "").replace("La ", "").capitalize()) for p in d["pasos"])))
    fiab = "".join("<p>%s</p>" % x for x in texto_fiabilidad(d))
    pasos_html = "".join(bloque_paso(p, m["n"]) for p in d["pasos"])
    sup = ' Los pasos con asterisco los hemos escrito nosotros porque la campaña aún no los tiene.' if m["supuestos"] else ""
    return """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titulo} · Radiografía</title><style>{css}{cssd}</style></head><body>
<div class="marco">
<header class="cab-p"><div><div class="ceja">Radiografía de lanzamiento · Prelanza</div><h1>{titulo}</h1><p>{frase}</p></div>
<button class="btn" id="tema" type="button">Claro / oscuro</button></header>
{semaforo}
<div class="rej"><section class="tarjeta c12"><h3>La nota de la campaña</h3><p class="sub">El 0 es una campaña malísima y el 100 una buenísima, las dos inventadas para comparar y vistas por las mismas {n} personas.{rep}</p>{regla}</section></div>
<div style="margin-top:14px">{tiles}</div>
<div style="margin-top:14px">{cifras}</div>
{mesa}
<h2 class="sec">Qué hay dentro de Prelanza</h2><p class="sec">10 herramientas que trabajan juntas: crean y entrevistan a las personas simuladas, leen la competencia, hacen de expertos y vigilan que los resultados sean fiables.</p>{dentro}
<h2 class="sec">¿Nos podemos fiar?</h2><p class="sec">Antes de creernos lo que dicen las personas simuladas, comprobamos que saben distinguir una campaña buena de una mala.</p>
<div class="rej"><section class="tarjeta c7"><h3>Tu campaña frente a las de prueba</h3><p class="sub">Nota media de cada paso, del 1 al 5.{sup}</p>{gcontroles}</section>
<section class="tarjeta c5"><h3>Qué hemos comprobado</h3>{fiab}</section></div>
<h2 class="sec">Paso a paso: dónde se pierde la gente</h2><p class="sec">Cada persona dice con sus palabras qué haría en cada paso; dos revisores que no saben de qué campaña se trata lo puntúan de «no» a «sí».</p>
<div class="rej"><section class="tarjeta c12"><h3>Qué contestan</h3><p class="sub">Toca los tramos para ver las cifras.</p>{gembudo}</section>
<section class="tarjeta c12"><h3>Por qué dicen que no, con sus palabras</h3><div class="pasos2">{pasos}</div></section></div>
<h2 class="sec">Lo que preocupa de verdad</h2><p class="sec">Algunas personas venían ya con una preocupación de serie. Aquí solo contamos a las que lo sacaron por su cuenta.</p>
<div class="rej"><section class="tarjeta c7"><h3>Lo que sacan sin que se lo preguntemos</h3>{gtemas}</section><section class="tarjeta c5"><h3>Lo que parecía importante pero no cuenta</h3>{descartes}</section></div>
{mercado}
{analistas}
<h2 class="sec">Las cuentas</h2><p class="sec">Con las cifras de tu campaña y las cifras habituales del sector.</p>
<div class="rej"><section class="tarjeta c6">{gesc}</section><section class="tarjeta c6">{tesc}</section></div>
<h2 class="sec">Qué cambiar, de más a menos importante</h2><p class="sec">En cada uno: por qué, qué hemos visto y qué ganas.</p>{cambios}
{tabla}
<h2 class="sec">A tener en cuenta</h2>{avisos}
<h2 class="sec">La prueba barata con dinero real</h2>{test}
<h2 class="sec">El texto para corregir la campaña con tu IA</h2><p class="sec">Cópialo en la IA con la que hiciste la campaña. Primero te pregunta lo que solo puedes decidir tú; después corrige los textos y te los devuelve listos para volver a probarlos.</p>{prompt}
<h2 class="sec">De dónde salen las medias</h2>{fuentes}
<div class="firma" style="margin-top:30px"><p class="pie">{n} personas simuladas · {fecha}. No son clientes reales: sirven para ver dónde falla una campaña y para comparar versiones, no para saber cuánto se va a vender. Sus frases son para entender, no testimonios para publicar. No es asesoramiento financiero, legal ni fiscal.</p><p><b>{firma}</b><br>{contacto}</p></div>
</div><div id="tip" role="tooltip"></div>
<script type="application/json" id="datos">{datos}</script><script>{js1}</script><script>{js2}</script><script>{js3}</script></body></html>""".format(
        titulo=e(titulo), css=CSS, cssd=CSS_DASH, frase=e(h.get("en_una_frase") or h.get("subtitulo") or ""),
        semaforo=bloque_semaforo(d), n=m["n"], dentro=bloque_dentro(d), rep=(" La línea discontinua es la misma campaña repetida." if d["global_rep"] is not None else ""),
        regla=g_regla(d, 760), tiles=bloque_tiles(d), cifras=cifras(d), mesa=mesa, sup=sup, gcontroles=g_controles(d, 600), fiab=fiab,
        gembudo=g_embudo(d, 900, 200), pasos=pasos_html, gtemas=g_temas(d, 600), descartes=lista_descartados(d) or '<p class="evi">Nada descartado.</p>',
        mercado=bloque_mercado_dash(d), analistas=bloque_analistas_dash(d) + bloque_antes_despues_dash(d) + (('<h2 class="sec">Parte 2 · El producto</h2><section class="tarjeta">%s</section>' % bloque_parte2(d)) if d.get("parte2") else ""), gesc=g_escenarios(d, 600, 260), tesc=tabla_escenarios(d), cambios=lista_cambios(d), tabla=tabla, avisos=lista_avisos(d), test=bloque_test(d),
        prompt=bloque_prompt(d), fuentes=fuentes_medias(d), ronda=e(m["ronda"]), fecha=e(_fecha(m["hecho"])),
        firma=e(firma.get("nombre", "")), contacto=e(firma.get("contacto", "")), datos=datos_js, js1=JS_COMUN, js2=JS_FADERS, js3=JS_TABLA)


# ── informe para imprimir ───────────────────────────────────────────────────────
CSS_PDF = r"""
@page{size:A4;margin:13mm 13mm 14mm}
body{background:#fff;font-size:10pt;line-height:1.48}
.pag{break-after:page}.pag:last-child{break-after:auto}
h1{font-size:24pt;line-height:1.08;margin:2mm 0 1.5mm}.sub-p{color:var(--tinta2);font-size:11.5pt;margin:0 0 4mm}
h2{font-size:15pt;margin:0 0 1.5mm}h2+p.ent{color:var(--tinta2);margin:0 0 4mm;max-width:84ch}
h3{font-size:11pt;margin:5mm 0 2mm}
.dos{display:grid;grid-template-columns:1fr 1fr;gap:6mm}.dos>div{min-width:0}
.tarjeta,.cifra,.tile,.cambios li,.test,.semaforo,.paso,.avisos li,.caja{break-inside:avoid}
.semaforo{padding:3.5mm 5mm;margin:0 0 3mm}.sem-ico{width:12mm;height:12mm;font-size:15pt}.sem-t{font-size:17pt}
.tiles{gap:2mm}.tile{padding:2.2mm 2.8mm;border-top-width:4px;gap:1mm}.tile-num{font-size:15pt}.tile-det{font-size:8.2pt;line-height:1.32}.tile-cab{font-size:9.4pt}
table.an-t td{font-size:8.3pt}.an-t .evi{font-size:7.6pt}
.avisos li{padding:2.5mm 3.5mm}.avisos li p{font-size:9pt;margin:.25em 0}.avisos{gap:2mm}
.analistas{gap:2.5mm}.analista{padding:2.5mm 3mm}.analista p{font-size:8.6pt;margin:.2em 0}.crit{font-size:8.2pt;margin:1mm 0}
.huecos{gap:2.5mm}.hueco{padding:2.5mm 3mm}.hueco p{font-size:8.8pt;line-height:1.38}table.comp-t td{font-size:8.4pt;padding:4px 6px}blockquote.cm{font-size:8.6pt}
.cifras{grid-template-columns:repeat(4,1fr);gap:2mm;margin-top:3mm}.cifra{padding:3mm}.cifra .num{font-size:15pt}.cifra .que{font-size:8.8pt;margin:1.5mm 0 2mm}
.caja{border:1px solid var(--linea);border-radius:10px;padding:4mm}
.regla{border:1px solid var(--linea);border-radius:10px;padding:2.5mm 4mm 0;margin:0 0 3mm}.regla .cab b{font-size:10pt}
svg.g{max-width:100%!important}.gw{overflow:visible}
.prompt pre{max-height:none;overflow:visible;font-size:8.2pt;line-height:1.42;padding:4mm}
blockquote{font-size:8.3pt;line-height:1.38;margin-top:1mm;padding:1.2mm 3mm}.paso{padding:1.6mm 0}.paso h4{font-size:10pt}.paso p.evi{margin:.25em 0;font-size:8.6pt}
.cambios li{padding:3.5mm 4mm 3mm 13mm}.cambios li::before{left:3.5mm;top:3.5mm;width:7mm;height:7mm;font-size:10pt}
.pie,.firma{font-size:8.3pt}.ceja{font-size:8pt}.chip,.sol{font-size:7.5pt}
table.esc{font-size:9pt;min-width:0}
.cambios li p{font-size:8.8pt;margin:.25em 0;line-height:1.4}.cambios{gap:2.5mm}.fuentes li{font-size:8pt;margin:.1em 0}.metodo li{margin:.05em 0;font-size:8.7pt}.fuentes li{font-size:7.8pt}.metodo+h3,ul.metodo+h3{margin-top:3.5mm}
.resumen{font-size:10.5pt;margin:0 0 2mm}.h-port{margin:3mm 0 1.5mm;font-size:10.5pt}
.dentro{gap:2.5mm}.pieza{padding:2.6mm 4mm;break-inside:avoid}.pieza b{font-size:10.3pt}.pieza p{font-size:8.9pt;line-height:1.42}.pieza .ej{padding:1.6mm 3mm;margin-top:1.5mm}.pn{width:5mm;height:5mm;font-size:8pt}
h3{break-after:avoid}.p2-t td{font-size:8.6pt}.p2-h li{padding:2.5mm 4mm 2mm 12mm}.p2-h li p{font-size:8.8pt}
.leer{display:grid;grid-template-columns:repeat(3,1fr);gap:3mm;margin-top:2mm}.leer div{border:1px solid var(--linea);border-radius:10px;padding:3mm;font-size:9pt}
"""


def render_informe(d):
    h, m = d["hallazgos"] or {}, d["meta"]
    titulo = h.get("titulo") or "Radiografía de lanzamiento"
    marca = h.get("producto") or titulo.split(" · ")[0]
    firma = h.get("firma") or {}
    n = m["n"]
    P = []
    pag_prompt = "el final"
    # Portada: qué hemos hecho, qué ha salido y en qué se traduce
    P.append("""<section class="pag"><div class="ceja">Prelanza · Radiografía de lanzamiento · {fecha}</div>
<h1>{titulo}</h1><p class="sub-p">{sub}</p>
{semaforo}
<p class="resumen"><b>En resumen.</b> {frase} <span class="evi">Las personas y los expertos son simulados: dicen dónde falla, no cuánto se va a vender.</span></p>
<h3 class="h-port">Qué hemos hecho</h3>{cifras}
<div class="regla"><div class="cab"><b>La nota de la campaña: {g} sobre 100</b><span class="evi">El 0 es una campaña malísima y el 100 una buenísima, las dos inventadas para comparar. {rep}</span></div>{regla}</div>
<h3 class="h-port">Qué ha salido en cada parte</h3>{tiles}
</section>""".format(fecha=e(_fecha(m["hecho"])), titulo=e(titulo), sub=e(h.get("subtitulo", "")), semaforo=bloque_semaforo(d),
                     g=_n(d["global"]) if d["global"] is not None else "—",
                     rep=("Al repetir la prueba, salió %s: el resultado es estable." % _n(d["global_rep"])) if d["global_rep"] is not None else "",
                     regla=g_regla(d, 900), tiles=bloque_tiles(d), cifras=cifras(d), frase=e(h.get("en_una_frase", "")),
                     sup=("Las personas y los expertos son simulados: dicen dónde falla la campaña, no cuánto se va a vender."),
                     firma=e(firma.get("nombre", "")), contacto=e(firma.get("contacto", ""))))

    # Qué hay dentro
    P.append("""<section class="pag"><div class="ceja">Qué hay dentro de Prelanza</div><h2>No es una pregunta a ChatGPT: es un sistema que se comprueba a sí mismo</h2>
<p class="ent">Prelanza no es preguntarle a una IA «¿qué te parece mi campaña?». Son 10 herramientas que trabajan juntas: unas crean y entrevistan a las personas simuladas, otras leen lo que dicen los clientes de la competencia, otras hacen de expertos y otras vigilan que los resultados sean de fiar. Aquí explicamos cada pieza, para qué sirve y qué ha salido con esta campaña. Lo que no hace ninguna: decir cuánto vas a vender. Eso solo lo dice el dinero real.</p>
{dentro}</section>""".format(dentro=bloque_dentro(d)))

    # 1 · Cómo funciona la prueba
    P.append("""<section class="pag"><div class="ceja">1 · Cómo funciona esta prueba</div><h2>Por qué te puedes fiar de estos números</h2>
<p class="ent">Creamos {n} personas simuladas del público de la campaña: cada una con su negocio, sus ingresos y su forma de decidir. Les enseñamos tu campaña y les preguntamos qué harían en cada paso. Antes de creernos lo que dicen, comprobamos tres cosas.</p>
<div class="caja">{gcon}</div>
<p class="pie">Cada punto es la nota media de las {n} personas en ese paso, de 1 («no») a 5 («sí»). A la izquierda, la campaña malísima; a la derecha, la buenísima; en medio, la tuya.</p>
{fiab}
<h3>Las etiquetas que verás en el informe</h3>
<div class="leer"><div>{s1}<p>Son cuentas o datos comprobados. No dependen de la simulación.</p></div>
<div>{s2}<p>Lo dicen las personas simuladas sobre los textos reales de tu campaña. Es una pista fuerte, pero hay que confirmarla con clientes reales.</p></div>
<div>{s3}<p>Lo dicen sobre un paso que tu campaña aún no tiene y que hemos imaginado nosotros a partir del plan.</p></div></div></section>""".format(
        n=n, gcon=g_controles(d, 640), fiab="".join("<p>%s</p>" % x for x in texto_fiabilidad(d)),
        s1=chip_solidez("firme"), s2=chip_solidez("probable"), s3=chip_solidez("por-probar")))

    # 2 · Paso a paso
    P.append("""<section><div class="ceja">2 · Paso a paso</div><h2>Dónde se pierde la gente</h2>
<p class="ent">Una campaña es un camino: ver el anuncio, entrar en la página, apuntarse, hablar con el equipo y pagar. Preguntamos a cada persona qué haría en cada paso, como si hubiera llegado hasta ahí, y contestó con sus palabras. Después clasificamos cada respuesta de «no» a «sí».</p>
<div class="caja">{gemb}</div>
{pasos}</section>""".format(gemb=g_embudo(d, 640, 190), pasos="".join(bloque_paso(p, n, 1) for p in d["pasos"])))

    # 3 · Lo que preocupa de verdad
    P.append("""<section class="pag" style="margin-top:7mm"><div class="ceja">3 · Lo que preocupa de verdad</div><h2>Lo que la gente saca sin que se lo preguntemos</h2>
<p class="ent">Como en la vida real, algunas de las {n} personas venían ya con una preocupación de serie (por ejemplo, el precio o la gestoría). Para saber qué preocupa de verdad, aquí solo contamos a las que lo sacaron por su cuenta. La barra dice cuántas de ellas lo mencionan.</p>
<div class="caja">{gt}</div>
<h3>Lo que parecía importante pero no cuenta</h3>{desc}
<h3>Otros datos</h3>
<ul class="metodo"><li><b>Cómo prefieren que les contacten:</b> {canales}.</li>{opciones}
<li><b>Lo máximo que pagarían al mes:</b> la respuesta más típica fue {pm}. Sirve para decidir qué precios probar, no para fijar el precio.</li></ul></section>""".format(
        n=n, gt=g_temas(d, 640), desc=lista_descartados(d) or "<p class='evi'>Nada.</p>",
        canales=e(", ".join("%s %d" % ({"whatsapp": "WhatsApp", "llamada": "teléfono", "ninguno": "nada"}.get(k, k), v) for k, v in sorted((d["canales"] or {}).items(), key=lambda x: -x[1]))),
        opciones=("<li><b>Qué opción elegirían en el formulario:</b> %s.</li>" % e(", ".join("%s %d" % (k, v) for k, v in sorted((d["opciones"] or {}).items(), key=lambda x: -x[1])))) if d["opciones"] else "",
        pm=e("%s %s" % (_n((d["precio_max"] or {}).get("mediana")), m["moneda"]))))

    # 4 · La competencia
    if d.get("mercado"):
        mk = d["mercado"]
        P.append("""<section class="pag"><div class="ceja">4 · La competencia</div><h2>Lo que la gente odia de la competencia</h2>
<p class="ent">Aquí no hay simulación: son opiniones reales. {metodo} Contamos las {nq} quejas escritas desde 2024 en las que se entiende el motivo.</p>
<div class="caja">{g}</div>
<p class="pie">En Trustpilot, donde suelen escribir clientes que ya pagan, la queja número uno es la atención al cliente ({s}). En Google Play pesan más los fallos de la app.</p>
<h3>Huecos que {marca} puede aprovechar</h3>{h}
<p style="margin-top:3mm">{el}</p></section>
<section class="pag"><div class="ceja">4 · La competencia</div><h2>Con quién te van a comparar</h2>
<p class="ent">Lo que cobran y cuántos días dejan probar gratis los programas que mirará tu cliente antes de decidirse. Precios sin IVA, sacados de sus webs.</p>
{t}<h3>Con sus propias palabras</h3>{c}</section>""".format(
            metodo=e(mk.get("metodo", "")), nq=mk.get("n_2024", 0), g=g_quejas(d, 820, 300), marca=e(marca),
            s=e(next(("%s %% de sus quejas" % _n(100 * t["pct"]) for t in mk.get("temas_trustpilot", []) if t["clave"] == "S"), "—")),
            h=bloque_huecos(d), el=e((mk.get("elogios") or {}).get("texto", "")), t=tabla_competidores(d), c=bloque_citas_mercado(d)))

    # 5 · Los expertos
    if d.get("analistas") and d["analistas"].get("analistas"):
        an = d["analistas"]
        cp, ct = coinciden_precio(an)
        P.append("""<section class="pag"><div class="ceja">5 · Los expertos</div><h2>Cinco expertos opinan: {nota} sobre 10</h2>
<p class="ent">Además de las {n} personas, pedimos opinión a cinco expertos simulados: marketing, ventas, finanzas, producto y legal. Solo vieron la campaña, el presupuesto y los precios de la competencia, no lo que dijeron las {n} personas. Así comprobamos si llegan a lo mismo por otro camino. Cada uno opinó tres veces por separado y damos la media.</p>
<div class="caja">{g}</div>
<p><b>{cp} de los {ct} expertos</b> dicen que lo primero que hay que cambiar es el precio, sin saber lo que habían dicho las {n} personas. Dos caminos distintos, la misma conclusión.</p>
{t}</section>""".format(n=n, nota=_n(an["nota"], 1), g=g_analistas(d, 760, 280), cp=cp, ct=ct, t=tabla_analistas_compacta(d)))

    # 6 · Las cuentas
    if d["economia"]:
        eco = d["economia"]
        txt = ""
        if eco.get("conversion_implicita"):
            txt = ("<p>Tu plan espera <b>%s personas apuntadas</b> con %s %s de anuncios. Para eso cuenta con que el anuncio se vea %s veces y pinche en él el %s %%: unas %s visitas a la página. "
                   "Para llegar a %s apuntados tendría que apuntarse <b>%s de cada 100 visitas</b>. Lo normal en este tipo de páginas es que se apunten unas %s de cada 100. "
                   "Con las cifras habituales salen unas <b>%s personas apuntadas, y cada una cuesta %s %s</b>.</p>") % (
                _n(eco["objetivo"]), _n(eco["anuncios"]), m["moneda"], _n(eco["impresiones"]), _n(100 * eco["ctr"], 1), _n(eco["clics"]),
                _n(eco["objetivo"]), _n(100 * eco["conversion_implicita"]), _n(next(p["media"] for p in d["medias"]["parametros"] if p["clave"] == "conversion")),
                _n(d["escenarios"][1]["r"]["registros"]), _n(d["escenarios"][1]["r"]["cpl"], 2), m["moneda"])
        P.append("""<section class="pag"><div class="ceja">6 · Las cuentas</div><h2>Lo que promete el plan y lo que da el dinero</h2>
<p class="ent">Aquí tampoco hay simulación: son cuentas con las cifras de tu campaña y con las cifras habituales del sector (cada uno con su fuente, al final). En la versión web del informe puedes mover cada número y ver el resultado al momento.</p>
{txt}<div class="caja">{gesc}</div><h3>Las cuentas, cifra a cifra</h3>{tesc}
<p class="pie">Cuántos contestan al equipo y cuántos aceptan la videollamada no tienen una cifra de referencia publicada para listas de espera: hemos supuesto 30 y 40 de cada 100 hasta tener datos reales. El coste por cliente solo cuenta lo gastado en anuncios.</p></section>""".format(
            txt=txt, gesc=g_escenarios(d, 680, 260), tesc=tabla_escenarios(d)))

    # 7 · Qué cambiar
    P.append("""<section><div class="ceja">7 · Qué cambiar</div><h2>Los cambios, de más a menos importante</h2>
<p class="ent">En cada uno: por qué, qué hemos visto y qué ganas. Todos están también en el texto para pegar en tu IA, al final del informe.</p>
{c}</section>""".format(c=lista_cambios(d)))

    # 8 · Antes de gastar
    P.append("""<section style="margin-top:6mm"><div class="ceja">8 · Antes de gastar</div><h2>Una prueba barata y algunos avisos</h2>
<p class="ent">Las personas simuladas dicen dónde falla la campaña; el dinero real dice cuánto cuesta. Esta es la forma más barata de comprobarlo antes de gastar el resto.</p>
<h3>La prueba</h3>{test}<h3>Avisos</h3>{av}</section>""".format(av=lista_avisos(d), test=bloque_test(d)))

    # 9 · Antes y después
    if d.get("antes_despues"):
        P.append("""<section class="pag" style="break-before:page"><div class="ceja">9 · Antes y después</div><h2>Qué pasa si se aplican los cambios</h2>
{b}</section>""".format(b=bloque_antes_despues(d, pdf=True)))

    # Parte 2 · El producto
    if d.get("parte2"):
        P.append("""<section class="pag" style="break-before:page"><div class="ceja">Parte 2 · El producto</div><h2>¿Y el producto? Lo hemos probado con dos públicos distintos</h2>
{b}</section>""".format(b=bloque_parte2(d, pdf=True)))

    # 10 · El texto para la IA
    if d.get("prompt"):
        P.append("""<section class="pag"><div class="ceja">10 · Para pegar en tu IA</div><h2>El texto para corregir la campaña</h2>
<p class="ent">Copia y pega este texto en la IA con la que hiciste la campaña (ChatGPT, Claude o la que uses). Primero te hará unas preguntas que solo puedes contestar tú; después corregirá los textos y te los devolverá ordenados, listos para volver a probarlos con las mismas personas.</p>
{p}</section>""".format(p=bloque_prompt(d, boton=False)))

    # 11 · Cómo se ha hecho
    P.append("""<section class="pag"><div class="ceja">11 · Cómo se ha hecho</div><h2>El método, y lo que este informe no dice</h2>
<ol class="metodo">{base}
<li><b>Las {n} personas.</b> Simuladas, del público de la campaña, cada una con su negocio, sus ingresos, su forma de decidir y, algunas, una preocupación de partida. Siempre son las mismas, para poder comparar versiones de la campaña.</li>
<li><b>La campaña, tal cual.</b> Ven los textos reales. Lo que la campaña aún no tiene lo imaginamos a partir del plan y lo marcamos.</li>
<li><b>Contestan con sus palabras</b>, cada una sin ver a las demás.</li>
<li><b>Puntuación a ciegas.</b> Dos revisores puntúan cada respuesta de 1 («no») a 5 («sí») sin saber de qué campaña es.</li>
<li><b>Campañas de prueba.</b> Las mismas personas ven también una campaña buenísima y una malísima, inventadas, y tu campaña dos veces. Un cambio solo cuenta si es claro: lo comprobamos con una prueba estadística sencilla y además pedimos al menos 0,3 puntos de diferencia sobre 5.</li>
<li><b>Las cuentas.</b> Con el presupuesto de la campaña y con números publicados del sector, cada uno con su fuente.</li>
</ol>
<h3>Lo que este informe no dice</h3>
<ul class="metodo"><li>No dice cuánto vas a vender: las personas son simuladas, no clientes. Sirve para encontrar dónde falla la campaña y para comparar versiones.</li>
<li>No mide cuánto cuesta de verdad cada clic o cada persona apuntada: eso solo lo dice la campaña real, y por eso proponemos la prueba barata.</li>
<li>No es asesoramiento financiero, legal ni fiscal.</li></ul>
<h3>De dónde salen los números del sector</h3>{fuentes}
<h3>Qué significa cada etiqueta</h3><p class="etiquetas">{tipos} · <b>{firma}</b></p></section>""".format(base=('<li><b>Sobre qué se ha hecho.</b> %s</li>' % e(h["base"]) if h.get("base") else ""),
        n=n, fuentes=fuentes_medias(d), tipos=" ".join("%s %s" % (chip(k), e(v[1])) for k, v in TIPOS.items()),
        firma=e(firma.get("nombre", "")), contacto=e(firma.get("contacto", ""))))
    return """<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>%s · Radiografía</title><style>%s%s</style></head><body>%s</body></html>""" % (
        e(titulo), CSS, CSS_PDF, "".join(P))


def a_pdf(ruta_html, ruta_pdf):
    for nombre in ("google-chrome", "chromium", "chromium-browser", "chrome",
                   "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        exe = shutil.which(nombre) or (nombre if os.path.exists(nombre) else None)
        if exe:
            break
    else:
        raise ErrorInforme("no encuentro Chrome ni Chromium para hacer el PDF. Abre informe.html y usa Imprimir > Guardar como PDF.")
    r = subprocess.run([exe, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                        "--print-to-pdf=" + os.path.abspath(ruta_pdf), "file://" + os.path.abspath(ruta_html)],
                       capture_output=True, text=True, timeout=180)
    if not os.path.exists(ruta_pdf):
        raise ErrorInforme("Chrome no ha escrito el PDF: %s" % (r.stderr.strip()[-300:] or "sin mensaje"))
    return ruta_pdf


def main(argv=None):
    ap = argparse.ArgumentParser(description="Dashboard con faders e informe visual del panel.")
    ap.add_argument("--dir", default="panel")
    ap.add_argument("--ronda", help="ronda principal (por defecto, la primera con embudo)")
    ap.add_argument("--repeticion", help="ronda con la misma campaña para medir el ruido (por defecto, la otra)")
    ap.add_argument("--positivo", help="carpeta del control positivo (por defecto <dir>/controles/positivo)")
    ap.add_argument("--negativo", help="carpeta del control negativo (por defecto <dir>/controles/negativo)")
    ap.add_argument("--medias", help="medias de mercado (por defecto medias.json junto a este script)")
    ap.add_argument("--pdf", action="store_true", help="además escribe informe.pdf (necesita Chrome o Chromium)")
    a = ap.parse_args(argv)
    try:
        d = reunir(a.dir, a.ronda, a.repeticion, a.positivo, a.negativo, a.medias)
        sal = os.path.join(a.dir, "informe")
        os.makedirs(sal, exist_ok=True)
        with open(os.path.join(sal, "datos.json"), "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
        for nombre, f in (("dashboard.html", render_dashboard), ("informe.html", render_informe)):
            with open(os.path.join(sal, nombre), "w", encoding="utf-8") as fh:
                fh.write(f(d))
        if d.get("prompt"):
            with open(os.path.join(sal, "prompt-correccion.md"), "w", encoding="utf-8") as fh:
                fh.write(d["prompt"] + "\n")
        print("Escrito %s/datos.json, dashboard.html e informe.html" % sal)
        print("Semáforo: %s · nota %s/100" % (d["semaforo"]["texto"], _n(d["global"]) if d["global"] is not None else "—"))
        if a.pdf:
            print("Escrito %s" % a_pdf(os.path.join(sal, "informe.html"), os.path.join(sal, "informe.pdf")))
    except ErrorInforme as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
