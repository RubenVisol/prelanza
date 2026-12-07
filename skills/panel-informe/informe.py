#!/usr/bin/env python3
"""El informe visual: un dashboard y un documento para imprimir, de un solo archivo de datos.

    python3 informe.py --dir panel            # panel/informe/datos.json, dashboard.html, informe.html
    python3 informe.py --dir panel --pdf      # además informe.pdf (necesita Chrome o Chromium)

Solo librería estándar. Lee lo que dejaron las otras skills en la carpeta `panel/`
y no calcula nada que no esté ya contado por sus scripts: junta, dibuja y explica.
Las gráficas son SVG escrito a mano, así que el dashboard no carga nada de fuera y
el PDF sale igual que la pantalla.

Lo único que no sale de un script es `panel/hallazgos.json`: los cambios que
propone el analista, los avisos y el test real. Cada uno lleva un `tipo` que dice de
dónde sale (dato, cálculo, simulado, supuesto o sin-verificar) y el informe lo enseña.
"""

import argparse
import datetime
import html
import importlib.util
import json
import os
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
TIPOS = {
    "dato": ("Dato", "Sale de una fuente que se puede abrir."),
    "calculo": ("Cálculo", "Aritmética con cifras de la propia campaña."),
    "simulado": ("Simulado", "Lo dicen compradores simulados, no clientes."),
    "supuesto": ("Supuesto", "No estaba escrito; se ha supuesto para poder probar."),
    "sin-verificar": ("Sin verificar", "No se ha comprobado en este análisis."),
}
ESCALA = {1: "No", 2: "Probablemente no", 3: "Quizá", 4: "Probablemente sí", 5: "Sí"}
NOMBRE_FRENO = {"anuncio": "En el anuncio", "pagina": "En la página", "contacto": "Cuando le escribe el equipo",
                "llamada": "Ante la llamada", "pago": "A la hora de pagar", "ninguno": "No se baja"}


class ErrorInforme(Exception):
    pass


# ── leer ────────────────────────────────────────────────────────────────────────
def _hermano(skill, archivo):
    ruta = os.path.join(os.path.dirname(AQUI), skill, archivo)
    spec = importlib.util.spec_from_file_location(archivo[:-3] + "_inf", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _json(ruta, defecto=None):
    try:
        with open(ruta, encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return defecto


def _ultima_ronda(d):
    base = os.path.join(d, "rondas")
    rs = sorted(r for r in (os.listdir(base) if os.path.isdir(base) else [])
                if os.path.exists(os.path.join(base, r, "resultados.json")))
    return rs[-1] if rs else None


def reunir(d, min_compra=0.10, min_registro=0.20, min_evidencia=0.5):
    """Junta en un solo diccionario todo lo que hay en la carpeta del panel."""
    ronda = _ultima_ronda(d)
    if not ronda:
        raise ErrorInforme("no hay ningún recuento del panel en %s: pasa primero /panel-compradores" % d)
    rd = os.path.join(d, "rondas", ronda)
    panel = _json(os.path.join(rd, "resultados.json"))
    cliente = (_json(os.path.join(rd, "panel.json")) or {}).get("cliente", {})
    base = os.path.join(d, "rondas")
    con_embudo = sorted(r for r in os.listdir(base) if os.path.exists(os.path.join(base, r, "embudo", "resultados.json")))
    # El informe describe la ronda que tiene el panel de compra; la comparación, la última que la tenga.
    principal = ronda if ronda in con_embudo else (con_embudo[-1] if con_embudo else None)
    re_ = os.path.join(base, principal, "embudo") if principal else None
    embudo = _json(os.path.join(re_, "resultados.json")) if re_ else None
    economia = _json(os.path.join(re_, "economia.json")) if re_ else None
    comparacion = None
    for r in reversed(con_embudo):
        comparacion = _json(os.path.join(base, r, "embudo", "comparacion.json"))
        if comparacion:
            break
    objeciones = (_json(os.path.join(d, "objeciones.json")) or {}).get("objeciones", [])
    hallazgos = _json(os.path.join(d, "hallazgos.json"), {})
    precio = None
    try:
        pm = _hermano("panel-precio", "precio.py")
        filas, _ = pm.leer(os.path.join(rd, "respuestas"))
        a = pm.analizar(filas)
        precio = {"n": a["n"], "suelo": a["minimo"], "optimo": a["optimo"], "normal": a["indiferencia"], "techo": a["maximo"]}
    except Exception:
        precio = None
    campana = (embudo or {}).get("campana") or {}
    moneda = campana.get("moneda") or cliente.get("moneda", "€")
    n = panel["respondieron"]

    senales = []

    def senal(ok, titulo, detalle, clave):
        senales.append({"estado": "bien" if ok else "falla", "titulo": titulo, "detalle": detalle, "clave": clave})

    ev = (panel.get("evidencia") or {}).get("parte_real")
    if ev is not None:
        senal(ev >= min_evidencia, "El panel duda con motivos reales",
              "%.0f%% de las dudas sembradas salen de reseñas o datos, no de suposiciones (el listón es %.0f%%)." % (100 * ev, 100 * min_evidencia), "evidencia")
    senal(panel["tasa_compra"] >= min_compra, "Alguien pagaría hoy",
          "%d de %d pagarían hoy (el listón es %.0f%%)." % (panel["compran"], n, 100 * min_compra), "compra")
    if embudo:
        reg = embudo["pasos"][1]
        senal(reg["tasa_amplia"] >= min_registro, "Quien llega a la página deja su email",
              "%d de %d lo dejarían, contando el «probablemente sí» (el listón es %.0f%%)." % (reg["amplio"], embudo["respondieron"], 100 * min_registro), "registro")
        cal = embudo["temperatura"]["caliente"]
        senal(cal > 0, "Salen leads calientes para el equipo comercial",
              "%d calientes, %d templados y %d fríos entre %d." % (cal, embudo["temperatura"]["templado"], embudo["temperatura"]["frio"], embudo["respondieron"]), "calientes")
        senal(campana.get("precio") is not None, "El comprador ve un precio",
              "La campaña %s." % ("enseña el precio" if campana.get("precio") is not None else "no dice cuánto cuesta en ningún paso"), "precio")
    if economia and economia.get("cuadra") is not None:
        senal(economia["cuadra"], "El objetivo cabe en el presupuesto",
              ("Cabe." if economia["cuadra"] else "%s registros a %s %s no caben en %s %s de anuncios."
               % (_n(economia["objetivo_registros"]), _n(economia["cpl_objetivo"], 2), moneda, _n(economia["anuncios"]), moneda)), "cuentas")
    fallan = sum(1 for s in senales if s["estado"] == "falla")
    if fallan == 0:
        semaforo = {"color": "verde", "texto": "Listo para un test real", "explica": "Todas las señales pasan. Eso no lo hace rentable: lo hace digno de probarse con gente de verdad."}
    elif fallan <= 2:
        semaforo = {"color": "ambar", "texto": "Ajustar antes de gastar", "explica": "Hay %d señal%s que no pasa%s. Se corrige y se repite la ronda." % (fallan, "" if fallan == 1 else "es", "" if fallan == 1 else "n")}
    else:
        semaforo = {"color": "rojo", "texto": "No lanzar así", "explica": "%d de %d señales no pasan. Gastar el presupuesto ahora es pagar por averiguar lo que ya se ve aquí." % (fallan, len(senales))}

    datos = {
        "meta": {"hecho": datetime.date.today().isoformat(), "ronda": ronda, "n": n, "negocio": panel.get("negocio", ""),
                 "moneda": moneda, "periodo": campana.get("periodo", "al mes"), "objetivo": cliente.get("objetivo", ""),
                 "listones": {"compra": min_compra, "registro": min_registro, "evidencia": min_evidencia}},
        "hallazgos": hallazgos, "semaforo": semaforo, "senales": senales,
        "panel": {k: panel.get(k) for k in ("compran", "casi", "no_compran", "tasa_compra", "reparto_intencion", "por_que_no",
                                             "por_segmento", "por_comportamiento", "dudas_nuevas", "cambiaria", "evidencia")},
        "embudo": embudo, "economia": economia, "precio": precio, "objeciones": objeciones, "campana": campana,
        "comparacion": comparacion,
    }
    datos["meta"]["ronda_embudo"] = principal
    datos["prompt"] = prompt_correccion(datos)
    return datos


# ── números y texto ─────────────────────────────────────────────────────────────
def _n(x, dec=0):
    if x is None:
        return "—"
    s = ("{:,.%df}" % dec).format(x)
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def e(s):
    return html.escape(str(s), quote=True)


# ── gráficas (SVG) ──────────────────────────────────────────────────────────────
def _svg(w, h, cuerpo, titulo):
    return ('<div class="gw"><svg class="g" style="max-width:%dpx;min-width:%dpx" viewBox="0 0 %d %d" role="img" aria-label="%s">%s</svg></div>'
            % (int(w * 1.45), min(w, 280), w, h, e(titulo), cuerpo))


def _barra(x, y, w, h, clase, tip="", r=4):
    """Barra horizontal con el extremo del dato redondeado y el arranque recto."""
    if w <= 0:
        return ""
    r = min(r, w, h / 2)
    d = "M%.1f %.1f h%.1f a%.1f %.1f 0 0 1 %.1f %.1f v%.1f a%.1f %.1f 0 0 1 -%.1f %.1f h-%.1f z" % (
        x, y, w - r, r, r, r, r, h - 2 * r, r, r, r, r, w - r)
    return '<path class="%s" d="%s" data-tip="%s"/>' % (clase, d, e(tip))


def barras_apiladas(filas, titulo, ancho=420, clase="s1", maximo=None):
    """Como `barras`, con el nombre encima de la barra: para nombres largos y pantallas estrechas."""
    mx = maximo or max([f[1] for f in filas] + [1])
    zona, alto_f, out = ancho - 44, 46, []
    for i, f in enumerate(filas):
        y = 4 + i * alto_f
        out.append('<text class="t-eje" x="0" y="%d">%s</text>' % (y + 13, e(f[0])))
        w = zona * f[1] / mx
        out.append('<line class="base" x1="0" y1="%d" x2="0" y2="%d"/>' % (y + 19, y + 39))
        out.append(_barra(0, y + 21, w, 16, f[3] if len(f) > 3 and f[3] else clase, f[2] if len(f) > 2 else ""))
        out.append('<text class="t-val" x="%.1f" y="%d">%s</text>' % (w + 8, y + 34, _n(f[1])))
    return _svg(ancho, 4 + len(filas) * alto_f, "".join(out), titulo)


def barras(filas, titulo, unidad="", ancho=560, etiqueta=190, clase="s1", maximo=None, nota=None):
    """filas: [(nombre, valor, tip, clase_opcional)]. Una sola serie: sin leyenda."""
    alto_f, y0 = 34, 6
    mx = maximo or max([v for _, v, *_ in filas] + [1])
    zona = ancho - etiqueta - 46 - 7 * len(_n(mx)) - (8 * len(unidad) + 6 if unidad else 0)
    out = []
    for i, f in enumerate(filas):
        nombre, v = f[0], f[1]
        tip = f[2] if len(f) > 2 and f[2] else "%s: %s %s" % (nombre, _n(v), unidad)
        cl = f[3] if len(f) > 3 and f[3] else clase
        y = y0 + i * alto_f
        out.append('<text class="t-eje" x="%d" y="%d" text-anchor="end">%s</text>' % (etiqueta - 10, y + 16, e(nombre)))
        out.append('<line class="base" x1="%d" y1="%d" x2="%d" y2="%d"/>' % (etiqueta, y, etiqueta, y + 22))
        w = zona * v / mx if mx else 0
        out.append(_barra(etiqueta, y + 2, max(w, 0), 18, cl, tip))
        out.append('<text class="t-val" x="%.1f" y="%d">%s%s</text>' % (etiqueta + max(w, 0) + 8, y + 16, _n(v), (" " + unidad) if unidad else ""))
    h = y0 + len(filas) * alto_f
    return _svg(ancho, h, "".join(out), titulo) + (('<p class="evi" style="margin:8px 0 0">%s</p>' % e(nota)) if nota else "")


def likert(pasos, n, titulo, ancho=560, etiqueta=170):
    """Una fila por paso; cinco tramos del no (rojo) al sí (azul) con gris en medio."""
    alto_f, y0, zona = 40, 4, ancho - etiqueta - 8
    out = []
    for i, p in enumerate(pasos):
        y = y0 + i * alto_f
        out.append('<text class="t-eje" x="%d" y="%d" text-anchor="end">%s</text>' % (etiqueta - 10, y + 19, e(p["nombre"])))
        x = etiqueta
        for v in range(1, 6):
            c = p["reparto"].get(str(v), 0)
            if not c:
                continue
            w = zona * c / n
            out.append('<rect class="l%d" x="%.1f" y="%d" width="%.1f" height="24" rx="2" data-tip="%s"/>' % (
                v, x + 1, y + 2, max(w - 2, 1), e("%s · %s: %d de %d" % (p["nombre"], ESCALA[v], c, n))))
            if w > 26:
                out.append('<text class="t-dentro l%dt" x="%.1f" y="%d" text-anchor="middle">%d</text>' % (v, x + w / 2, y + 19, c))
            x += w
    return _svg(ancho, y0 + len(pasos) * alto_f, "".join(out), titulo)


def leyenda_likert():
    return '<div class="ley">' + "".join('<span><i class="l%d"></i>%s</span>' % (v, ESCALA[v]) for v in range(1, 6)) + "</div>"


def rango_precio(pr, puntos, moneda, titulo, ancho=560):
    """Banda del suelo al techo, marca del óptimo y un punto por comprador."""
    suelo, techo, opt = pr.get("suelo"), pr.get("techo"), pr.get("optimo")
    if suelo is None or techo is None:
        return ""
    mx = max([techo * 1.35] + puntos) if puntos else techo * 1.35
    x0, x1, y = 20, ancho - 20, 62
    sx = lambda v: x0 + (x1 - x0) * v / mx
    out = ['<line class="eje" x1="%d" y1="%d" x2="%d" y2="%d"/>' % (x0, y, x1, y)]
    paso = 10 if mx <= 80 else (25 if mx <= 250 else 100)
    v = 0
    while v <= mx:
        out.append('<line class="eje" x1="%.1f" y1="%d" x2="%.1f" y2="%d"/><text class="t-nota" x="%.1f" y="%d" text-anchor="middle">%s</text>'
                   % (sx(v), y, sx(v), y + 5, sx(v), y + 19, _n(v)))
        v += paso
    out.append('<rect class="banda" x="%.1f" y="%d" width="%.1f" height="26" rx="4" data-tip="%s"/>' % (
        sx(suelo), y - 34, sx(techo) - sx(suelo), e("Rango aceptable: de %s a %s %s" % (_n(suelo, 2), _n(techo, 2), moneda))))
    if opt is not None:
        out.append('<line class="marca" x1="%.1f" y1="%d" x2="%.1f" y2="%d"/>' % (sx(opt), y - 40, sx(opt), y - 2))
        out.append('<text class="t-val" x="%.1f" y="%d" text-anchor="middle">óptimo %s</text>' % (sx(opt), y - 46, _n(opt, 2)))
    out.append('<text class="t-nota" x="%.1f" y="%d" text-anchor="end">suelo %s</text>' % (sx(suelo) - 6, y - 17, _n(suelo, 2)))
    out.append('<text class="t-nota" x="%.1f" y="%d">techo %s</text>' % (sx(techo) + 6, y - 17, _n(techo, 2)))
    vistos = {}
    for p in sorted(puntos):
        k = vistos.get(p, 0)
        vistos[p] = k + 1
        out.append('<circle class="punto" cx="%.1f" cy="%.1f" r="4" data-tip="%s"/>' % (
            sx(p), y + 34 + k * 10, e("Un comprador: lo máximo que pagaría son %s %s" % (_n(p), moneda))))
    alto = y + 44 + (max(vistos.values()) if vistos else 0) * 10
    out.append('<text class="t-nota" x="%d" y="%d">Cada punto es lo máximo que pagaría un comprador (%s).</text>' % (x0, alto + 8, e(moneda)))
    return _svg(ancho, alto + 16, "".join(out), titulo)


# ── piezas de página ────────────────────────────────────────────────────────────
ICONO = {"bien": "✓", "falla": "✕", "verde": "●", "ambar": "▲", "rojo": "■"}


def chip(tipo):
    nombre, expl = TIPOS.get(tipo, (tipo, ""))
    return '<span class="chip chip-%s" title="%s">%s</span>' % (e(tipo), e(expl), e(nombre))


def bloque_semaforo(d):
    s = d["semaforo"]
    return ('<div class="semaforo sem-%s"><div class="sem-ico" aria-hidden="true">%s</div><div><div class="sem-t">%s</div>'
            '<div class="sem-e">%s</div></div></div>' % (s["color"], ICONO[s["color"]], e(s["texto"]), e(s["explica"])))


def bloque_senales(d):
    return '<ul class="senales">' + "".join(
        '<li class="sen-%s"><span class="sen-ico" aria-hidden="true">%s</span><div><b>%s</b><span>%s</span></div><em>%s</em></li>'
        % (s["estado"], ICONO[s["estado"]], e(s["titulo"]), e(s["detalle"]), "Pasa" if s["estado"] == "bien" else "No pasa")
        for s in d["senales"]) + "</ul>"


def cifras(d):
    m, p, emb, pr, ec = d["meta"], d["panel"], d["embudo"], d["precio"], d["economia"]
    c = [("%d de %d" % (p["compran"], m["n"]), "pagarían hoy", "simulado")]
    if emb:
        reg = emb["pasos"][1]
        c.append(("%d de %d" % (reg["amplio"], emb["respondieron"]), "dejarían su email al llegar a la página", "simulado"))
        c.append(("%d" % emb["temperatura"]["caliente"], "leads calientes para el equipo comercial", "simulado"))
    if pr and pr.get("suelo") is not None:
        c.append(("%s – %s %s" % (_n(pr["suelo"], 2), _n(pr["techo"], 2), m["moneda"]), "rango de precio aceptable, %s" % m["periodo"], "simulado"))
    if ec and ec.get("cpl_necesario"):
        c.append(("%s %s" % (_n(ec["cpl_necesario"], 2), m["moneda"]), "coste por registro que exige el objetivo", "calculo"))
    return '<div class="cifras">' + "".join(
        '<div class="cifra"><div class="num">%s</div><div class="que">%s</div>%s</div>' % (e(a), e(b), chip(t)) for a, b, t in c) + "</div>"


def g_embudo(d, ancho=560):
    emb = d["embudo"]
    if not emb:
        return ""
    return likert(emb["pasos"], emb["respondieron"], "Qué contestan en cada paso del embudo", ancho, 170 if ancho >= 520 else 132) + leyenda_likert()


def g_frenos(d, ancho=560):
    emb = d["embudo"]
    if not emb:
        return ""
    orden = ["anuncio", "pagina", "contacto", "llamada", "pago", "ninguno"]
    filas = [(NOMBRE_FRENO[k], len(emb["frenos"].get(k, [])), "%s: %d de %d" % (NOMBRE_FRENO[k], len(emb["frenos"].get(k, [])), emb["respondieron"]))
             for k in orden]
    return barras(filas, "Dónde se baja cada comprador", maximo=emb["respondieron"], etiqueta=200, ancho=ancho)


def g_temperatura(d, ancho=560):
    emb = d["embudo"]
    if not emb:
        return ""
    t, n = emb["temperatura"], emb["respondieron"]
    filas = [("Fríos · no contestarían", t["frio"]), ("Templados · quizá contestan", t["templado"]), ("Calientes · aceptan la llamada", t["caliente"])]
    return barras([(a, b, "%s: %d de %d" % (a, b, n)) for a, b in filas], "Temperatura de los leads", maximo=n, etiqueta=210, ancho=ancho)


def g_canales(d, ancho=560):
    emb = d["embudo"]
    if not emb:
        return ""
    nombres = {"email": "Email", "whatsapp": "WhatsApp", "llamada": "Llamada", "ninguno": "Que no me hablen"}
    filas = [(nombres[k], emb["canales"].get(k, 0)) for k in ("email", "whatsapp", "llamada", "ninguno")]
    return barras([(a, b, "%s: %d de %d" % (a, b, emb["respondieron"])) for a, b in filas], "Por dónde prefieren que les hablen", maximo=emb["respondieron"], etiqueta=150, ancho=ancho)


def g_opciones(d, ancho=560):
    emb = d["embudo"]
    if not emb or not emb.get("opciones"):
        return ""
    filas = sorted(emb["opciones"].items(), key=lambda kv: -kv[1])
    return barras([(k.capitalize(), v, "%s: %d de %d" % (k, v, emb["respondieron"])) for k, v in filas], "Qué elegirían en el formulario", maximo=emb["respondieron"], etiqueta=150, ancho=ancho)


def g_motivos(d, ancho=560):
    pq = d["panel"].get("por_que_no") or []
    filas = [(str(x[0]).capitalize(), x[1]) for x in pq]
    if not filas:
        return ""
    return barras([(a, b, "%s: %d de %d" % (a, b, d["meta"]["n"])) for a, b in filas], "Por qué no pagarían hoy", maximo=d["meta"]["n"], etiqueta=150, ancho=ancho)


def g_objeciones(d, ancho=560):
    ob = sorted(d["objeciones"], key=lambda o: -int(o.get("veces", 1)))
    if not ob:
        return ""
    filas = []
    for o in ob:
        real = o.get("fuente") not in ("suposicion", "suposición")
        filas.append((_corta(o["texto"], int(ancho / 6.4)), int(o.get("veces", 1)),
                      "%s · %s · visto %d veces" % (o["texto"], "de reseñas reales" if real else "suposición", int(o.get("veces", 1))),
                      "s1" if real else "hueca"))
    return (barras_apiladas(filas, "De qué se queja la gente en lo que ya existe", ancho=ancho)
            + '<div class="ley"><span><i class="s1"></i>Sale de reseñas reales</span><span><i class="hueca"></i>Suposición de la campaña</span></div>')


def g_cuentas(d, ancho=560):
    ec, m = d["economia"], d["meta"]
    if not ec or not ec.get("objetivo_registros"):
        return ""
    filas = [("Lo que promete la campaña", ec["objetivo_registros"], "", "hueca")]
    for r in ec["escenarios"][1:]:
        filas.append(("Con %s %s por registro" % (_n(r["cpl"], 2), m["moneda"]), r["registros"]))
    filas = [(a, b, "%s: %s registros con %s %s de anuncios" % (a, _n(b), _n(ec["anuncios"]), m["moneda"]), (c[0] if c else None)) for a, b, *c in
             [(f[0], f[1]) + ((f[3],) if len(f) > 3 else ()) for f in filas]]
    return barras(filas, "Registros que salen del presupuesto", unidad="registros", etiqueta=200, ancho=ancho,
                  nota="%s %s en anuncios. El coste por registro es un supuesto: no sale del panel." % (_n(ec["anuncios"]), m["moneda"]))


def g_precio(d, ancho=560):
    pr, emb = d["precio"], d["embudo"]
    if not pr:
        return ""
    puntos = (emb or {}).get("precio_max", {}).get("valores") or []
    return rango_precio(pr, puntos, d["meta"]["moneda"], "Rango de precio aceptable", ancho)


def prompt_correccion(d):
    """El prompt que el dueño del proyecto pega en su IA para corregir lo encontrado."""
    h, m = d.get("hallazgos") or {}, d["meta"]
    cambios = h.get("cambios") or []
    if not cambios:
        return ""
    decisiones = [c for c in cambios if c.get("pregunta")]
    L = ["Vas a corregir una campaña a partir de una evaluación hecha con un panel de %d compradores simulados y con reseñas reales de productos parecidos." % m["n"],
         "Proyecto: %s." % (h.get("titulo") or m["negocio"])]
    if h.get("para_quien"):
        L.append("Público: %s." % h["para_quien"])
    L += ["", "Trabaja sobre la campaña que ya tienes en esta conversación (anuncio, página de registro y mensajes de seguimiento). Si no la tienes, pídemela antes de empezar y no escribas nada todavía.", ""]
    if decisiones:
        L += ["PRIMERO, PREGÚNTAME ESTO. Son decisiones mías, no tuyas. No inventes ninguna respuesta; si no te contesto a una, deja ese cambio sin hacer y dímelo al final.", ""]
        L += ["%d. %s" % (i, c["pregunta"]) for i, c in enumerate(decisiones, 1)]
        L.append("")
    L += ["DESPUÉS, APLICA ESTOS CAMBIOS, por este orden. Cada uno lleva el motivo y lo que se ha contado.", ""]
    for i, c in enumerate(cambios, 1):
        L.append("%d. %s" % (i, c["titulo"]))
        L.append("   Por qué: %s" % c.get("por_que", ""))
        if c.get("evidencia"):
            L.append("   Lo que se ha visto: %s (%s)" % (c["evidencia"], TIPOS.get(c.get("tipo", "simulado"), ("",))[0].lower()))
        if c.get("instruccion"):
            L.append("   Qué hacer: %s" % c["instruccion"])
        L.append("")
    extra = [a for a in (h.get("avisos") or []) if a.get("instruccion")]
    if extra:
        L += ["ADEMÁS, CORRIGE ESTO:", ""] + ["- %s" % a["instruccion"] for a in extra] + [""]
    L += ["REGLAS",
          "- No inventes precios, plazos, funciones, cifras, clientes ni testimonios. Lo que no esté en la campaña o no te haya dicho yo, no existe.",
          "- No prometas nada que el producto no haga hoy. Si un cambio lo exige, pregúntame.",
          "- No toques lo que nadie ha criticado: el tono, la marca y lo que ya funciona se quedan como están.",
          "- Frases cortas y palabras llanas, como le hablarías a un cliente en persona.",
          "",
          "ENTRÉGAME TRES COSAS",
          "1. La campaña corregida en este formato, para poder evaluarla otra vez con los mismos compradores:",
          '   {"anuncio": "...", "pagina": "...", "seguimiento": "...", "oferta_final": "...", "precio": número o null, "moneda": "%s", "periodo": "%s"}' % (m["moneda"], m["periodo"]),
          "2. Una lista de lo que has cambiado y a qué punto de arriba responde cada cambio.",
          "3. Lo que no has podido cambiar porque faltaba una decisión mía."]
    return "\n".join(L)


def g_comparacion(d, ancho=560):
    c = d.get("comparacion")
    if not c:
        return ""
    filas = []
    for p in c["pasos"]:
        filas.append({"nombre": p["nombre"], "reparto": p["reparto_antes"]})
        filas.append({"nombre": "↳ después", "reparto": p["reparto_despues"]})
    return likert(filas, c["n"], "El embudo antes y después de los cambios", ancho, 170 if ancho >= 520 else 132) + leyenda_likert() + '<p class="evi" style="margin:6px 0 0">En cada paso, la barra de arriba es la campaña original y la de abajo, la corregida.</p>'


def tabla_comparacion(d):
    c = d.get("comparacion")
    if not c:
        return ""
    f = "".join('<tr><td>%s</td><td class="n">%s → %s</td><td class="n">%d → %d</td><td class="n">%d</td><td>%s</td></tr>' % (
        e(p["nombre"]), _n(p["media_antes"], 1), _n(p["media_despues"], 1), p["amplio_antes"], p["amplio_despues"], p["suben"],
        "Se nota" if p["se_nota"] else "Puede ser azar") for p in c["pasos"])
    ta, tb = c["temperatura_antes"], c["temperatura_despues"]
    return ('<div class="gw"><table class="comp"><thead><tr><th>Paso</th><th>Nota media (1 a 5)</th><th>Sí o probablemente sí</th><th>Suben de nota</th><th>¿Es de fiar?</th></tr></thead><tbody>%s</tbody></table></div>'
            '<p class="evi">Leads calientes: %d → %d · templados: %d → %d · fríos: %d → %d. Son los mismos %d compradores con las dos versiones de la campaña. «Se nota» cuando suben tantos más de los que bajan que el azar lo explicaría menos de 1 vez de cada 20. Que la nota suba no significa que digan que sí: eso es la columna del medio.</p>'
            % (f, ta["caliente"], tb["caliente"], ta["templado"], tb["templado"], ta["frio"], tb["frio"], c["n"]))


def bloque_prompt(d, boton=True):
    if not d.get("prompt"):
        return ""
    b = '<button class="btn" id="copiar" type="button">Copiar el prompt</button><span class="evi" id="copiado" role="status"></span>' if boton else ""
    return '<div class="prompt">%s<pre id="prompt">%s</pre></div>' % (b, e(d["prompt"]))


def _corta(s, n):
    s = str(s)
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def lista_cambios(d, numerada=True):
    cs = (d["hallazgos"] or {}).get("cambios") or []
    return '<ol class="cambios">' + "".join(
        '<li><div class="cab"><b>%s</b>%s</div><p>%s</p><p class="evi">%s</p></li>' % (e(c["titulo"]), chip(c.get("tipo", "simulado")), e(c.get("por_que", "")), e(c.get("evidencia", "")))
        for c in cs) + "</ol>"


def lista_avisos(d):
    out = []
    for a in (d["hallazgos"] or {}).get("avisos") or []:
        fuente = ""
        if a.get("fuente"):
            fuente = ' <a href="%s" target="_blank" rel="noopener">Fuente</a>' % e(a["fuente"])
        elif a.get("fuente_texto"):
            fuente = " <span class='evi'>%s</span>" % e(a["fuente_texto"])
        out.append('<li><div class="cab"><b>%s</b>%s</div><p>%s%s</p></li>' % (e(a["titulo"]), chip(a.get("tipo", "supuesto")), e(a["detalle"]), fuente))
    return '<ul class="avisos">' + "".join(out) + "</ul>"


def citas_frenos(d, por_paso=2):
    emb = d["embudo"]
    if not emb:
        return ""
    out = []
    for k, items in emb["frenos"].items():
        out.append('<div class="freno"><h4>%s <span>%d</span></h4>%s</div>' % (
            e(NOMBRE_FRENO[k]), len(items), "".join('<blockquote>%s<cite>%s</cite></blockquote>' % (e(i["texto"]), e(i["id"])) for i in items[:por_paso])))
    return '<div class="frenos">' + "".join(out) + "</div>"


def bloque_test(d):
    t = (d["hallazgos"] or {}).get("test_real")
    if not t:
        return ""
    return ('<div class="test"><h3>%s</h3><p>%s</p><p class="decide"><b>El número que decide.</b> %s</p><p>%s</p></div>'
            % (e(t.get("nombre", "")), e(t.get("como", "")), e(t.get("numero", "")), e(t.get("despues", ""))))


CSS = r"""
:root{color-scheme:light;--fondo:#f6f5f1;--sup:#ffffff;--tinta:#16181d;--tinta2:#5d6168;--linea:#e3e1da;--acento:#1b64be;
--s1:#257de0;--l1:#dc3c3d;--l2:#e98383;--l3:#d2d2d2;--l4:#84b9f3;--l5:#1b64be;--banda:#cce3fd;
--bien:#0aac23;--aviso:#fbb315;--mal:#dc3c3d;--bien-t:#006c10;--mal-t:#a51f20;--aviso-t:#7a5200}
:root[data-theme="dark"]{color-scheme:dark;--fondo:#121316;--sup:#1b1d21;--tinta:#efefef;--tinta2:#a3a6ad;--linea:#2e3137;--acento:#6aabf1;
--s1:#338ced;--l1:#eb6263;--l2:#a84a4b;--l3:#4a4d54;--l4:#2a62a8;--l5:#6aabf1;--banda:#1d3a5f;
--bien-t:#4fd266;--mal-t:#f08c8d;--aviso-t:#fbb315}
*{box-sizing:border-box}
body{margin:0;background:var(--fondo);color:var(--tinta);font:15px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;-webkit-font-smoothing:antialiased}
h1,h2,h3,h4{margin:0;line-height:1.2;letter-spacing:-.01em}
h1{font-size:30px;font-weight:700}h2{font-size:20px;font-weight:650}h3{font-size:16px;font-weight:650}h4{font-size:14px}
p{margin:.5em 0}a{color:var(--acento)}
.num,.t-val,.t-dentro,td.n{font-variant-numeric:tabular-nums}
.ceja{font-size:12px;letter-spacing:.09em;text-transform:uppercase;color:var(--tinta2);font-weight:600}
.tarjeta{background:var(--sup);border:1px solid var(--linea);border-radius:14px;padding:20px}
.tarjeta>h3{margin-bottom:4px}.tarjeta>.sub{color:var(--tinta2);font-size:13.5px;margin:0 0 14px}
.semaforo{display:flex;gap:16px;align-items:center;border-radius:14px;padding:18px 20px;border:1px solid var(--linea);background:var(--sup)}
.sem-ico{width:52px;height:52px;border-radius:50%;display:grid;place-items:center;font-size:22px;color:#fff;flex:none}
.sem-rojo .sem-ico{background:var(--mal)}.sem-ambar .sem-ico{background:var(--aviso);color:#3a2a00}.sem-verde .sem-ico{background:var(--bien)}
.sem-t{font-size:24px;font-weight:700;letter-spacing:-.015em}.sem-e{color:var(--tinta2)}
.senales{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.senales li{display:grid;grid-template-columns:28px 1fr auto;gap:10px;align-items:start;padding:10px 12px;border:1px solid var(--linea);border-radius:10px;background:var(--sup)}
.senales b{display:block}.senales span{color:var(--tinta2);font-size:13.5px}
.sen-ico{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;color:#fff;font-size:13px;font-weight:700;margin-top:1px}
.sen-bien .sen-ico{background:var(--bien)}.sen-falla .sen-ico{background:var(--mal)}
.senales em{font-style:normal;font-size:12px;font-weight:650;white-space:nowrap;margin-top:3px}
.sen-bien em{color:var(--bien-t)}.sen-falla em{color:var(--mal-t)}
.cifras{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}
.cifra{background:var(--sup);border:1px solid var(--linea);border-radius:14px;padding:16px}
.cifra .num{font-size:24px;white-space:nowrap;font-weight:700;letter-spacing:-.02em;line-height:1.1}
.cifra .que{color:var(--tinta2);font-size:13.5px;margin:6px 0 10px}
.chip{display:inline-block;font-size:11px;font-weight:650;letter-spacing:.03em;padding:2px 8px;border-radius:99px;border:1px solid var(--linea);color:var(--tinta2);white-space:nowrap}
.chip-dato{color:var(--bien-t);border-color:currentColor}.chip-calculo{color:var(--acento);border-color:currentColor}
.chip-sin-verificar{color:var(--mal-t);border-color:currentColor}.chip-supuesto{color:var(--aviso-t);border-color:currentColor}
.gw{overflow-x:auto;overflow-y:hidden}svg.g{width:100%;height:auto;display:block}
.t-eje{font-size:13px;fill:var(--tinta)}.t-val{font-size:13px;font-weight:650;fill:var(--tinta)}.t-nota{font-size:11.5px;fill:var(--tinta2)}
.t-dentro{font-size:12.5px;font-weight:700}
.base,.eje{stroke:var(--linea);stroke-width:1}
.s1{fill:var(--s1)}.hueca{fill:transparent;stroke:var(--s1);stroke-width:1.5;stroke-dasharray:4 3}
.l1{fill:var(--l1)}.l2{fill:var(--l2)}.l3{fill:var(--l3)}.l4{fill:var(--l4)}.l5{fill:var(--l5)}
.l1t,.l5t{fill:#fff}.l2t,.l3t,.l4t{fill:#16181d}
:root[data-theme="dark"] .l2t,:root[data-theme="dark"] .l3t,:root[data-theme="dark"] .l4t{fill:#fff}:root[data-theme="dark"] .l5t{fill:#10151c}
.banda{fill:var(--banda)}.marca{stroke:var(--tinta);stroke-width:2}.punto{fill:var(--s1);stroke:var(--sup);stroke-width:2}
[data-tip]{cursor:default}
.ley{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:10px;font-size:12.5px;color:var(--tinta2)}
.ley i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.ley i.l1{background:var(--l1)}.ley i.l2{background:var(--l2)}.ley i.l3{background:var(--l3)}.ley i.l4{background:var(--l4)}.ley i.l5{background:var(--l5)}
.ley i.s1{background:var(--s1)}.ley i.hueca{border:1.5px dashed var(--s1)}
.cambios{margin:0;padding:0;list-style:none;counter-reset:c;display:grid;gap:12px}
.cambios li{counter-increment:c;position:relative;padding:14px 16px 14px 56px;background:var(--sup);border:1px solid var(--linea);border-radius:12px}
.cambios li::before{content:counter(c);position:absolute;left:16px;top:14px;width:28px;height:28px;border-radius:50%;background:var(--tinta);color:var(--sup);display:grid;place-items:center;font-weight:700;font-size:14px}
.cab{display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap}
.evi{color:var(--tinta2);font-size:13px}
.avisos{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.avisos li{padding:12px 14px;border-left:3px solid var(--linea);background:var(--sup);border-radius:0 10px 10px 0}
.frenos{display:grid;gap:14px}.freno h4 span{color:var(--tinta2);font-weight:500;margin-left:4px}
blockquote{margin:8px 0 0;padding:8px 12px;border-left:3px solid var(--l2);background:var(--fondo);border-radius:0 8px 8px 0;font-size:13.5px}
cite{display:block;font-style:normal;color:var(--tinta2);font-size:12px;margin-top:2px}
.test{background:var(--sup);border:1px solid var(--linea);border-radius:14px;padding:18px}
.test .decide{padding:10px 12px;border-radius:10px;background:var(--banda);color:#10294a}
:root[data-theme="dark"] .test .decide{color:#e6f0fd}
.pie{color:var(--tinta2);font-size:12.5px}
.prompt pre{white-space:pre-wrap;word-break:break-word;font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--sup);border:1px solid var(--linea);border-radius:12px;padding:14px;margin:10px 0 0;max-height:420px;overflow:auto}
.prompt .btn{margin-right:10px}
table.comp{border-collapse:collapse;width:100%;min-width:430px;font-size:13px;margin-top:12px}table.comp th{text-align:left;color:var(--tinta2);font-weight:600;font-size:12px;padding:6px 8px;border-bottom:1px solid var(--linea)}
table.comp td{padding:7px 8px;border-bottom:1px solid var(--linea)}table.comp td.n{text-align:left;font-variant-numeric:tabular-nums}
"""

CSS_DASH = r"""
.marco{max-width:1180px;margin:0 auto;padding:22px 18px 60px}
header.cab-p{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;flex-wrap:wrap;margin-bottom:18px}
header.cab-p p{color:var(--tinta2);margin:.3em 0 0;max-width:70ch}
.btn{font:inherit;font-size:13px;padding:7px 12px;border-radius:9px;border:1px solid var(--linea);background:var(--sup);color:var(--tinta);cursor:pointer}
.rej{display:grid;gap:14px;grid-template-columns:repeat(12,minmax(0,1fr));margin-top:14px}.rej>*{min-width:0}
.c12{grid-column:span 12}.c7{grid-column:span 7}.c5{grid-column:span 5}.c6{grid-column:span 6}.c4{grid-column:span 4}.c8{grid-column:span 8}
@media(max-width:860px){.c7,.c5,.c6,.c4,.c8{grid-column:span 12}h1{font-size:24px}.tarjeta{padding:16px 14px}.marco{padding:16px 12px 50px}.sem-t{font-size:20px}.senales li{grid-template-columns:28px 1fr}.senales em{grid-column:2}}
h2.sec{margin:30px 0 4px}p.sec{color:var(--tinta2);margin:0 0 4px;max-width:75ch}
.filtros{display:flex;gap:10px;flex-wrap:wrap;margin:6px 0 12px}
select{max-width:100%;font:inherit;font-size:13px;padding:6px 10px;border-radius:9px;border:1px solid var(--linea);background:var(--sup);color:var(--tinta)}
.tabla{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}
th{text-align:left;color:var(--tinta2);font-weight:600;font-size:12px;padding:8px 10px;border-bottom:1px solid var(--linea);white-space:nowrap}
td{padding:9px 10px;border-bottom:1px solid var(--linea);vertical-align:top}td.n{text-align:center}
td .p{display:inline-grid;place-items:center;width:22px;height:22px;border-radius:6px;font-weight:700;font-size:12px}
.p1{background:var(--l1);color:#fff}.p2{background:var(--l2);color:#16181d}.p3{background:var(--l3);color:#16181d}.p4{background:var(--l4);color:#16181d}.p5{background:var(--l5);color:#fff}
:root[data-theme="dark"] .p2,:root[data-theme="dark"] .p3,:root[data-theme="dark"] .p4{color:#fff}
td.q{min-width:260px;color:var(--tinta2)}td.q b{color:var(--tinta);font-weight:600}
#tip{position:fixed;pointer-events:none;z-index:9;background:var(--tinta);color:var(--sup);font-size:12.5px;padding:6px 9px;border-radius:8px;max-width:300px;opacity:0;transition:opacity .08s}
"""

JS_DASH = r"""
(function(){
 var raiz=document.documentElement,tip=document.getElementById('tip');
 try{var g=localStorage.getItem('tema');if(g)raiz.dataset.theme=g}catch(e){}
 document.getElementById('tema').addEventListener('click',function(){
  var o=raiz.dataset.theme==='dark'||(!raiz.dataset.theme&&matchMedia('(prefers-color-scheme: dark)').matches);
  raiz.dataset.theme=o?'light':'dark';try{localStorage.setItem('tema',raiz.dataset.theme)}catch(e){}});
 if(!raiz.dataset.theme&&matchMedia('(prefers-color-scheme: dark)').matches)raiz.dataset.theme='dark';
 document.addEventListener('pointermove',function(ev){
  var t=ev.target.closest&&ev.target.closest('[data-tip]');
  if(!t||!t.dataset.tip){tip.style.opacity=0;return}
  tip.textContent=t.dataset.tip;tip.style.opacity=1;
  var x=Math.min(ev.clientX+14,innerWidth-tip.offsetWidth-8),y=ev.clientY+16;
  if(y+tip.offsetHeight>innerHeight-8)y=ev.clientY-tip.offsetHeight-10;
  tip.style.left=x+'px';tip.style.top=y+'px'});
 var D=JSON.parse(document.getElementById('datos').textContent),C=(D.embudo||{}).compradores||[];
 var fs=document.getElementById('f-seg'),ff=document.getElementById('f-fre'),tb=document.getElementById('cuerpo'),cu=document.getElementById('cuantos');
 var NF=%s;
 function op(sel,vals,et){vals.forEach(function(v){var o=document.createElement('option');o.value=v;o.textContent=et?et[v]||v:v;sel.appendChild(o)})}
 if(tb){op(fs,Array.from(new Set(C.map(function(c){return c.segmento}))));
 op(ff,Array.from(new Set(C.map(function(c){return c.freno_paso}))),NF)}
 function esc(s){var d=document.createElement('div');d.textContent=s==null?'':s;return d.innerHTML}
 function pinta(){if(!tb)return;
  var s=fs.value,f=ff.value,L=C.filter(function(c){return(!s||c.segmento===s)&&(!f||c.freno_paso===f)});
  cu.textContent=L.length+' de '+C.length+' compradores';
  tb.innerHTML=L.map(function(c){
   var ps=['clic','registro','contacto','llamada','pago'].map(function(k){return '<td class="n"><span class="p p'+c[k]+'">'+c[k]+'</span></td>'}).join('');
   return '<tr><td><b>'+esc(c.nombre)+'</b>, '+c.edad+'<br><span class="evi">'+esc(c.segmento)+'</span></td>'+ps+
    '<td>'+esc(NF[c.freno_paso]||c.freno_paso)+'</td><td class="q"><b>Por qué se baja.</b> '+esc(c.freno)+(c.que_me_haria_seguir?'<br><b>Qué le haría seguir.</b> '+esc(c.que_me_haria_seguir):'')+'</td></tr>'}).join('')}
 if(tb){fs.addEventListener('change',pinta);ff.addEventListener('change',pinta);pinta()}
 var bc=document.getElementById('copiar');
 if(bc)bc.addEventListener('click',function(){
  var t=document.getElementById('prompt'),m=document.getElementById('copiado');
  function sel(){var r=document.createRange();r.selectNodeContents(t);var s=getSelection();s.removeAllRanges();s.addRange(r);m.textContent='Seleccionado: cópialo con el menú del teléfono o con Ctrl+C.'}
  try{navigator.clipboard.writeText(t.textContent).then(function(){m.textContent='Copiado.'},sel)}catch(e){sel()}});
})();
"""


def _tarjeta(clase, titulo, sub, cuerpo):
    if not cuerpo:
        return ""
    return '<section class="tarjeta %s"><h3>%s</h3><p class="sub">%s</p>%s</section>' % (clase, e(titulo), e(sub), cuerpo)


def render_dashboard(d):
    h, m = d["hallazgos"] or {}, d["meta"]
    emb = d["embudo"]
    piezas = [
        _tarjeta("c7", "Qué contestan en cada paso", "Cada paso se pregunta por separado: «si has llegado hasta aquí, ¿sigues?». Toca o pasa el cursor por los tramos.", g_embudo(d, 440)),
        _tarjeta("c5", "Dónde se bajan", "El primer momento en el que cada comprador dice que lo deja.", g_frenos(d, 420)),
        _tarjeta("c6", "Temperatura de los leads", "Cómo llegarían al equipo comercial si estuvieran en la lista.", g_temperatura(d, 420)),
        _tarjeta("c6", "Por dónde prefieren que les hablen", "Compáralo con el canal que piensa usar el equipo.", g_canales(d, 420)),
        _tarjeta("c7", "Precio", "Rango en el que el precio no es el problema, según las cuatro preguntas de precio del panel.", g_precio(d, 440)),
        _tarjeta("c5", "Las cuentas de la campaña", "Lo que promete frente a lo que da el presupuesto.", g_cuentas(d, 420)),
        _tarjeta("c12", "De qué se queja la gente en lo que ya existe", "Quejas de reseñas públicas de productos parecidos, por veces que aparecen.", g_objeciones(d, 440)),
        _tarjeta("c6", "Por qué no pagarían hoy", "El motivo principal de cada comprador.", g_motivos(d, 420)),
        _tarjeta("c6", "Qué elegirían en el formulario", "El camino que marcarían, o ninguno.", g_opciones(d, 420)),
    ]
    tabla = ""
    if emb:
        tabla = ('<h2 class="sec">Los %d compradores, uno por uno</h2><p class="sec">Qué puntuó cada uno en cada paso, del 1 (no) al 5 (sí), y con sus palabras.</p>'
                 '<div class="filtros"><select id="f-seg" aria-label="Tipo de negocio"><option value="">Todos los tipos de negocio</option></select>'
                 '<select id="f-fre" aria-label="Dónde se baja"><option value="">Cualquier paso</option></select><span class="evi" id="cuantos" style="align-self:center"></span></div>'
                 '<div class="tarjeta tabla"><table><thead><tr><th>Comprador</th><th>Anuncio</th><th>Email</th><th>Contesta</th><th>Llamada</th><th>Paga</th><th>Se baja</th><th>Con sus palabras</th></tr></thead><tbody id="cuerpo"></tbody></table></div>'
                 % emb["respondieron"])
    datos_js = json.dumps({"embudo": {"compradores": (emb or {}).get("compradores", [])}}, ensure_ascii=False).replace("</", "<\\/")
    return """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%s · Panel de compradores</title><style>%s%s</style></head><body>
<div class="marco">
<header class="cab-p"><div><div class="ceja">Panel de compradores · radiografía</div><h1>%s</h1><p>%s</p></div>
<button class="btn" id="tema" type="button">Claro / oscuro</button></header>
%s
<div class="rej"><div class="c12">%s</div></div>
<h2 class="sec">Las señales</h2><p class="sec">Seis comprobaciones calculadas con los números del panel. Los listones son reglas prácticas, no leyes, y se pueden cambiar.</p>
%s
<h2 class="sec">Qué cambiar, por orden</h2><p class="sec">Cada cambio dice de dónde sale: de un dato, de una cuenta o de lo que dijeron compradores simulados.</p>
%s
%s
<h2 class="sec">El embudo, paso a paso</h2><p class="sec">%s</p>
<div class="rej">%s</div>
<h2 class="sec">Con sus palabras</h2><p class="sec">Por qué se bajan, agrupado por el paso en el que lo hacen.</p>
<div class="tarjeta">%s</div>
%s
<h2 class="sec">A tener en cuenta</h2>
%s
<h2 class="sec">El test con gente real</h2><p class="sec">Lo más barato que confirma o tumba todo lo anterior.</p>
%s
%s
<p class="pie" style="margin-top:28px">%s compradores simulados, ronda %s, %s. Son compradores simulados, no clientes: sirven para ver dónde se rompe una oferta, no para prever ventas. Las citas son investigación y no se usan como testimonios. No es asesoramiento financiero, legal ni fiscal.</p>
</div><div id="tip" role="tooltip"></div>
<script type="application/json" id="datos">%s</script><script>%s</script></body></html>""" % (
        e(h.get("titulo") or m["negocio"]), CSS, CSS_DASH, e(h.get("titulo") or m["negocio"]), e(h.get("en_una_frase") or h.get("subtitulo") or ""),
        bloque_semaforo(d), cifras(d), bloque_senales(d), lista_cambios(d),
        (('<h2 class="sec">Antes y después</h2><p class="sec">%s</p><div class="tarjeta">%s%s</div>' % (
            e((d["hallazgos"] or {}).get("comparacion_texto") or "Los mismos compradores, con la campaña original y con la corregida."),
            g_comparacion(d, 440), tabla_comparacion(d))) if d.get("comparacion") else ""),
        e("El primer paso (tocar el anuncio) no se puede medir con un panel pequeño: en frío lo hace del orden de 1 de cada 100 personas. Lo que enseña el panel es qué pasa después."),
        "".join(piezas), citas_frenos(d, 3), tabla, lista_avisos(d), bloque_test(d),
        (('<h2 class="sec">El prompt para corregirlo</h2><p class="sec">Se pega en la IA con la que se hizo la campaña. Primero pregunta las decisiones que solo puede tomar el dueño; después corrige y devuelve la campaña lista para evaluarla otra vez.</p>' + bloque_prompt(d)) if d.get("prompt") else ""),
        m["n"], e(m["ronda"]), e(_fecha(m["hecho"])), datos_js, JS_DASH % json.dumps(NOMBRE_FRENO, ensure_ascii=False))


CSS_PDF = r"""
@page{size:A4;margin:16mm 15mm 17mm}
body{background:#fff;font-size:10.5pt;line-height:1.5}
.pag{break-after:page}.pag:last-child{break-after:auto}
.portada{height:255mm;display:flex;flex-direction:column;justify-content:space-between}
.portada h1{font-size:34pt;line-height:1.05;margin:10mm 0 5mm;max-width:16ch}
.portada .sub{font-size:14pt;color:var(--tinta2);max-width:36ch}
.barra{height:6px;width:64px;background:var(--tinta);border-radius:3px}
h2{font-size:16pt;margin:0 0 2mm}h2+p.ent{color:var(--tinta2);margin:0 0 5mm;max-width:80ch}
h3{font-size:11.5pt;margin:6mm 0 2mm}
.dos{display:grid;grid-template-columns:1fr 1fr;gap:7mm}.dos>div{min-width:0}
.tarjeta,.cifra,.senales li,.cambios li,.test,.semaforo{break-inside:avoid}
.cifras{grid-template-columns:repeat(3,1fr);gap:3mm}.cifra{padding:4mm}svg.g{min-width:0!important}.gw{overflow:visible}.cifra .num{font-size:17pt}
.semaforo{margin:5mm 0}.caja{border:1px solid var(--linea);border-radius:10px;padding:5mm;break-inside:avoid}
.metodo li{margin:.3em 0}.metodo{padding-left:1.1em}
.prompt pre{max-height:none;overflow:visible;font-size:8.3pt;line-height:1.42;padding:4mm}
blockquote{font-size:9pt;margin-top:1.5mm;padding:1.5mm 3mm}.freno h4{font-size:10pt}.frenos{gap:3mm}.pie{font-size:8.5pt}
.ceja{font-size:8.5pt}
"""


def _fecha(iso):
    meses = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
    a, m, dd = iso.split("-")
    return "%d de %s de %s" % (int(dd), meses[int(m) - 1], a)


def render_informe(d):
    h, m, emb, ec, pr = d["hallazgos"] or {}, d["meta"], d["embudo"], d["economia"], d["precio"]
    titulo = h.get("titulo") or m["negocio"]
    n = m["n"]
    P = []
    P.append("""<section class="pag portada"><div><div class="ceja">Panel de compradores · radiografía de un lanzamiento</div><div class="barra" style="margin-top:6mm"></div>
<h1>%s</h1><p class="sub">%s</p></div>
<div>%s<p style="color:var(--tinta2)">%s</p>
<p class="pie">%s · %d compradores simulados · ronda %s<br>Para: %s</p></div></section>""" % (
        e(titulo), e(h.get("subtitulo", "")), bloque_semaforo(d), e(h.get("en_una_frase", "")), e(_fecha(m["hecho"])), n, e(m["ronda"]), e(h.get("para_quien") or m["objetivo"])))

    P.append("""<section class="pag"><div class="ceja">1 · El resultado</div><h2>Qué ha salido, en una página</h2>
<p class="ent">Cinco cifras y seis comprobaciones. Todas están calculadas con las respuestas del panel o con los números de la propia campaña; ninguna está escrita a mano.</p>
%s<h3>Las señales</h3>%s
<p class="pie" style="margin-top:4mm">Los listones (%.0f%% de compra, %.0f%% de registro, %.0f%% de dudas reales) son reglas prácticas, no leyes. Se cambian con una opción al generar el informe.</p></section>""" % (
        cifras(d), bloque_senales(d), 100 * m["listones"]["compra"], 100 * m["listones"]["registro"], 100 * m["listones"]["evidencia"]))

    P.append("""<section class="pag"><div class="ceja">2 · Qué cambiar</div><h2>Los cambios, por orden</h2>
<p class="ent">Cada cambio lleva una etiqueta que dice de dónde sale. «Simulado» significa que lo dicen compradores simulados: orienta, pero se confirma con gente real.</p>
%s</section>""" % lista_cambios(d))

    if emb:
        P.append("""<section class="pag"><div class="ceja">3 · El embudo</div><h2>Dónde se rompe la campaña</h2>
<p class="ent">A cada comprador se le enseñó el anuncio, la página, el mensaje del equipo comercial y el día del lanzamiento, y se le preguntó cada paso por separado: «si has llegado hasta aquí, ¿sigues?». Del 1 (no) al 5 (sí).</p>
<div class="caja">%s</div>
<p class="pie">El primer paso no se puede medir con un panel pequeño: en frío, toca un anuncio del orden de 1 de cada 100 personas. Lo útil está en los otros cuatro.</p>
<div class="dos" style="margin-top:5mm"><div><h3>Dónde se baja cada uno</h3>%s</div><div><h3>Temperatura de los leads</h3>%s<h3>Por dónde prefieren que les hablen</h3>%s</div></div></section>""" % (
            g_embudo(d), g_frenos(d, 400), g_temperatura(d, 400), g_canales(d, 400)))
        P.append("""<section class="pag"><div class="ceja">4 · Con sus palabras</div><h2>Por qué se bajan</h2>
<p class="ent">Dos respuestas por cada paso en el que alguien se baja. Son investigación: enseñan qué frase falta en la campaña. No son testimonios y no se publican.</p>
%s</section>""" % citas_frenos(d, 2))

    if d.get("comparacion"):
        P.append("""<section class="pag"><div class="ceja">Antes y después</div><h2>Qué cambia con la campaña corregida</h2>
<p class="ent">%s</p><div class="caja">%s</div>%s</section>""" % (
            e(h.get("comparacion_texto") or "Los mismos compradores, con la campaña original y con la corregida."), g_comparacion(d), tabla_comparacion(d)))
    cuentas = ""
    if ec and ec.get("cuadra") is False:
        cuentas = "<p>La campaña se propone %s registros con un coste por registro de hasta %s %s. Eso son %s %s, y en anuncios hay %s %s. Con ese coste salen %s registros; para llegar al objetivo, cada registro tendría que costar %s %s.</p>" % (
            _n(ec["objetivo_registros"]), _n(ec["cpl_objetivo"], 2), m["moneda"], _n(ec["objetivo_registros"] * ec["cpl_objetivo"]), m["moneda"],
            _n(ec["anuncios"]), m["moneda"], _n(ec["registros_al_cpl_objetivo"]), _n(ec["cpl_necesario"], 2), m["moneda"])
    precio_txt = ""
    if pr and pr.get("suelo") is not None:
        precio_txt = "<p>Por debajo de %s %s desconfían; por encima de %s %s lo rechazan. El punto en el que menos gente lo descarta es %s %s %s. Sirve para acotar qué precios probar, no para fijar el precio.</p>" % (
            _n(pr["suelo"], 2), m["moneda"], _n(pr["techo"], 2), m["moneda"], _n(pr["optimo"], 2), m["moneda"], e(m["periodo"]))
    P.append("""<section class="pag"><div class="ceja">5 · Dinero</div><h2>El precio y las cuentas</h2>
<p class="ent">Dos preguntas distintas: cuánto estaría dispuesto a pagar el comprador y si el objetivo de la campaña cabe en su presupuesto.</p>
<h3>Rango de precio aceptable</h3><div class="caja">%s</div>%s
<h3>Lo que promete la campaña frente a lo que da el presupuesto</h3><div class="caja">%s</div>%s
<div class="dos"><div><h3>Por qué no pagarían hoy</h3>%s</div><div>%s</div></div></section>""" % (
        g_precio(d), precio_txt, g_cuentas(d), cuentas, g_motivos(d, 400),
        ("<h3>Qué elegirían en el formulario</h3>" + g_opciones(d, 400)) if g_opciones(d) else ""))

    P.append("""<section class="pag"><div class="ceja">6 · El mercado</div><h2>De qué se queja la gente en lo que ya existe</h2>
<p class="ent">Quejas sacadas de reseñas públicas de productos parecidos, contadas por las veces que aparecen. Cada una es un punto en el que un producto nuevo puede entrar mejor. Las barras de trazo discontinuo no salen de reseñas: son las objeciones que la propia campaña daba por hechas.</p>
<div class="caja">%s</div>
<h3>Las fuentes</h3><ul class="metodo">%s</ul></section>""" % (
        g_objeciones(d),
        "".join('<li>%s — <a href="%s">%s</a></li>' % (e(o["texto"]), e(o["url"]), e(o["url"].replace("https://www.", ""))) for o in d["objeciones"] if o.get("url"))))

    P.append("""<section class="pag"><div class="ceja">7 · Antes de decidir</div><h2>Avisos y test con gente real</h2>
<p class="ent">Lo que conviene saber antes de publicar, y la prueba más barata que confirma o tumba este informe.</p>
%s<div style="break-inside:avoid"><h3>El test</h3>%s</div>%s</section>""" % (lista_avisos(d), bloque_test(d), ("<p><b>Siguiente paso del análisis.</b> %s</p>" % e(h["siguiente"])) if h.get("siguiente") else ""))

    if d.get("prompt"):
        P.append("""<section class="pag"><div class="ceja">El prompt para corregirlo</div><h2>Para pegar en tu IA</h2>
<p class="ent">Copia este texto en la IA con la que hiciste la campaña. Primero te preguntará las decisiones que solo puedes tomar tú; después corregirá los textos y te devolverá la campaña en un formato que se puede volver a evaluar con los mismos compradores.</p>
%s</section>""" % bloque_prompt(d, boton=False))
    P.append("""<section class="pag"><div class="ceja">8 · Cómo se ha hecho</div><h2>El método, y lo que no dice</h2>
<ol class="metodo">
<li><b>Objeciones reales.</b> Se leen reseñas públicas de productos parecidos y se cuentan las quejas. Cada una lleva su enlace.</li>
<li><b>El panel.</b> %d compradores simulados, cada uno con su tipo de negocio, sus ingresos, su forma de comprar y una duda. Cada comprador responde por separado, sin ver a los demás. El reparto es reproducible: con la misma semilla salen las mismas fichas.</li>
<li><b>La compra.</b> Todos ven el mismo texto y dicen, del 1 al 5, si pagarían hoy. Solo cuenta el 5.</li>
<li><b>El embudo.</b> Los mismos compradores recorren la campaña paso a paso. Cada paso se pregunta en condicional.</li>
<li><b>El precio.</b> Cuatro preguntas de precio a cada comprador (método Van Westendorp) dan el suelo, el óptimo y el techo.</li>
<li><b>Las cuentas.</b> Aritmética con el presupuesto y los objetivos de la propia campaña.</li>
</ol>
<h3>Qué significa cada etiqueta</h3><ul class="metodo">%s</ul>
<h3>Lo que este informe no dice</h3>
<ul class="metodo"><li>No dice si el negocio va a ser rentable. Ningún panel simulado puede.</li>
<li>No prevé ventas ni registros. Los modelos de lenguaje no son clientes; las tasas se leen como orden de magnitud y como comparación entre versiones de la misma oferta.</li>
<li>No mide cuánta gente toca el anuncio ni cuánto cuesta un registro. Eso sale de la campaña real.</li>
<li>Con %d compradores, una diferencia pequeña entre dos grupos no significa nada.</li>
<li>No es asesoramiento financiero, legal ni fiscal.</li></ul>
<p class="pie">Hecho con Panel de compradores · github.com/RubenVisol/panel-de-compradores</p></section>""" % (
        n, "".join("<li>%s %s</li>" % (chip(k), e(v[1])) for k, v in TIPOS.items()), n))

    return """<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>%s · Informe</title><style>%s%s</style></head><body>%s</body></html>""" % (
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
    ap = argparse.ArgumentParser(description="Dashboard e informe visual del panel.")
    ap.add_argument("--dir", default="panel")
    ap.add_argument("--pdf", action="store_true", help="además escribe informe.pdf (necesita Chrome o Chromium)")
    ap.add_argument("--min-compra", type=float, default=0.10)
    ap.add_argument("--min-registro", type=float, default=0.20)
    ap.add_argument("--min-evidencia", type=float, default=0.5)
    a = ap.parse_args(argv)
    try:
        d = reunir(a.dir, a.min_compra, a.min_registro, a.min_evidencia)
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
        print("Semáforo: %s (%d de %d señales no pasan)" % (d["semaforo"]["texto"], sum(1 for s in d["senales"] if s["estado"] == "falla"), len(d["senales"])))
        if a.pdf:
            print("Escrito %s" % a_pdf(os.path.join(sal, "informe.html"), os.path.join(sal, "informe.pdf")))
    except ErrorInforme as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
