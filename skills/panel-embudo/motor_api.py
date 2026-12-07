#!/usr/bin/env python3
"""Lanza los compradores y los evaluadores por la API de Claude, sin abrir un asistente por cada uno.

    export ANTHROPIC_API_KEY=...            # o ANTHROPIC_KEY_FILE=/ruta/al/archivo
    export ANTHROPIC_WORKSPACE_ID=wrkspc_... # solo si la clave no está atada a un espacio de trabajo
    python3 motor_api.py compradores --dir panel --ronda R03
    python3 motor_api.py clasificar  --salida panel/clasificacion

Usa los mismos encargos que escribe embudo.py: cada comprador recibe su ficha y la campaña,
contesta solo, y su respuesta pasa la misma validación. La clave nunca se escribe en disco
ni se imprime. Al final dice cuántos tokens se han gastado y cuánto cuestan.
"""

import argparse
import concurrent.futures as cf
import importlib.util
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("embudo_api", os.path.join(AQUI, "embudo.py"))
embudo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(embudo)

PRECIOS = {"claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50), "claude-opus-5-5": (4.0, 20.0)}
FINAL_COMPRADOR = ("\n\nIMPORTANTE: aquí no tienes herramientas para crear archivos. En lugar de crear el archivo, "
                   "responde SOLO con el objeto JSON descrito arriba, sin texto antes ni después y sin bloque de código.")


def _clave():
    k = os.environ.get("ANTHROPIC_API_KEY")
    if not k and os.environ.get("ANTHROPIC_KEY_FILE"):
        with open(os.environ["ANTHROPIC_KEY_FILE"], encoding="utf-8") as fh:
            k = fh.read()
    k = "".join((k or "").split())
    if not k:
        raise SystemExit("falta la clave: ANTHROPIC_API_KEY o ANTHROPIC_KEY_FILE")
    return k


class Cliente:
    def __init__(self, modelo, max_tokens=2000):
        self.modelo, self.max_tokens = modelo, max_tokens
        self.clave, self.ws = _clave(), os.environ.get("ANTHROPIC_WORKSPACE_ID")
        self.entrada = self.salida = self.llamadas = 0

    def pedir(self, texto, intentos=4):
        cuerpo = json.dumps({"model": self.modelo, "max_tokens": self.max_tokens,
                             "messages": [{"role": "user", "content": texto}]}).encode()
        cab = {"x-api-key": self.clave, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        if self.ws:
            cab["anthropic-workspace-id"] = self.ws
        for i in range(intentos):
            try:
                req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=cuerpo, headers=cab)
                with urllib.request.urlopen(req, timeout=180) as r:
                    d = json.loads(r.read())
                u = d.get("usage", {})
                self.entrada += u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
                self.salida += u.get("output_tokens", 0)
                self.llamadas += 1
                return "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
            except urllib.error.HTTPError as e:
                msg = e.read().decode(errors="replace")[:300]
                if e.code in (429, 500, 502, 503, 529) and i < intentos - 1:
                    time.sleep(5 * (i + 1))
                    continue
                raise RuntimeError("API %s: %s" % (e.code, msg))
            except (urllib.error.URLError, TimeoutError) as e:
                if i < intentos - 1:
                    time.sleep(5 * (i + 1))
                    continue
                raise RuntimeError("sin conexión con la API: %s" % e)

    def coste(self):
        pe, ps = PRECIOS.get(self.modelo, (0, 0))
        return self.entrada / 1e6 * pe + self.salida / 1e6 * ps


def _json_de(texto):
    i = texto.find("{")
    if i < 0:
        raise ValueError("no hay JSON en la respuesta")
    obj, _ = json.JSONDecoder().raw_decode(texto[i:])
    return obj


def compradores(d, ronda, modelo, hilos):
    tandas = embudo.escribir_encargos(d, tanda=10 ** 6, ronda=ronda)
    pendientes = [x for t in tandas for x in t]
    cli = Cliente(modelo)
    fallos = []

    def uno(par):
        cid, ruta = par
        with open(ruta, encoding="utf-8") as fh:
            texto = fh.read()
        for intento in range(2):
            try:
                resp = cli.pedir(texto + FINAL_COMPRADOR)
                embudo.guardar(d, cid, resp, ronda=ronda)
                return cid, None
            except Exception as e:
                err = str(e)
        return cid, err

    with cf.ThreadPoolExecutor(hilos) as ex:
        for cid, err in ex.map(uno, pendientes):
            if err:
                fallos.append((cid, err))
    return cli, len(pendientes), fallos


def clasificar(salida, modelo, hilos):
    encargos = embudo.clasificar_encargos(salida)
    cli = Cliente(modelo, max_tokens=12000)
    fallos = []

    def uno(t):
        ev, lote, ruta = t
        with open(ruta, encoding="utf-8") as fh:
            texto = fh.read()
        items = embudo._leer_json(os.path.join(salida, lote))
        texto = texto.replace("Lee %s." % os.path.abspath(os.path.join(salida, lote)), "Estos son los elementos:")
        texto = re.sub(r"Crea el archivo .*? con tu herramienta de escribir archivos y pon dentro SOLO",
                       "Responde SOLO con", texto, flags=re.S)
        texto += "\n\nELEMENTOS:\n" + json.dumps(items, ensure_ascii=False)
        for intento in range(2):
            try:
                obj = _json_de(cli.pedir(texto))
                if len(obj) < len(items) * 0.98:
                    raise ValueError("faltan items (%d de %d)" % (len(obj), len(items)))
                embudo._escribir_json(os.path.join(salida, ev, lote), obj)
                return t, None
            except Exception as e:
                err = str(e)
        return t, err

    with cf.ThreadPoolExecutor(hilos) as ex:
        for t, err in ex.map(uno, encargos):
            if err:
                fallos.append((t[0], t[1], err))
    return cli, len(encargos), fallos


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compradores y evaluadores por la API de Claude.")
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("compradores")
    p.add_argument("--dir", default="panel")
    p.add_argument("--ronda")
    p.add_argument("--modelo", default="claude-sonnet-5-5")
    p.add_argument("--hilos", type=int, default=8)
    p = sub.add_parser("clasificar")
    p.add_argument("--salida", required=True)
    p.add_argument("--modelo", default="claude-sonnet-5-5")
    p.add_argument("--hilos", type=int, default=6)
    a = ap.parse_args(argv)
    t0 = time.time()
    if a.orden == "compradores":
        cli, n, fallos = compradores(a.dir, a.ronda, a.modelo, a.hilos)
    else:
        cli, n, fallos = clasificar(a.salida, a.modelo, a.hilos)
    print(json.dumps({"encargos": n, "llamadas": cli.llamadas, "fallos": fallos, "tokens_entrada": cli.entrada,
                      "tokens_salida": cli.salida, "coste_usd": round(cli.coste(), 4), "modelo": a.modelo,
                      "segundos": round(time.time() - t0)}, ensure_ascii=False, indent=1))
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
