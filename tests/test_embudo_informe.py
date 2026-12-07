"""El embudo con texto libre y clasificación ciega, y el informe con controles y faders."""
import json
import os
import re
import tempfile
import unittest

from _cargar import cargar, ejemplo

panel = cargar("panel-compradores", "panel.py")
embudo = cargar("panel-embudo", "embudo.py")
informe = cargar("panel-informe", "informe.py")

N = 10
PASOS = ["clic", "registro", "contacto", "llamada", "pago"]


def campana(nombre="Campaña de prueba", **extra):
    c = {"nombre": nombre, "anuncio": "Un anuncio con su texto", "pagina": "Una página con su texto",
         "seguimiento": "Te escribe alguien del equipo", "oferta_final": "Ya está disponible",
         "opciones": ["A", "B"], "precio": None, "supuestos": ["contacto", "llamada"],
         "presupuesto": {"total": 3000, "anuncios": "2.400", "objetivo_registros": 1500, "cpl_objetivo": 4,
                         "impresiones_objetivo": 300000, "ctr_objetivo": 0.015}}
    c.update(extra)
    return c


def responder(d, ronda, notas_por_comprador, texto_extra=""):
    """Escribe respuestas cuyo texto lleva la nota que debe salir: «nota=N»."""
    ed, _ = embudo.dir_embudo(d, ronda)
    for i, notas in enumerate(notas_por_comprador, 1):
        cid = "C%03d" % i
        obj = {"id": cid, "pasos": {k: "Lo que haría aquí, nota=%d. %s" % (n, texto_extra) for k, n in zip(PASOS, notas)},
               "opcion": "A", "canal_preferido": "email", "precio_max": "12,50", "que_me_haria_seguir": "ver el precio"}
        with open(os.path.join(ed, "respuestas", cid + ".json"), "w", encoding="utf-8") as fh:
            json.dump(obj, fh)


def clasificar(dirs, salida, desacuerdo=False):
    """Hace de los dos evaluadores: leen la nota del texto (el B baja un punto en algunos)."""
    embudo.clasificar_preparar(dirs, salida)
    for ev, lote, _ in embudo.clasificar_encargos(salida):
        items = json.load(open(os.path.join(salida, lote), encoding="utf-8"))
        out = {}
        for j, it in enumerate(items):
            n = int(re.search(r"nota=(\d)", it["texto"]).group(1))
            if desacuerdo and ev.endswith("B") and j % 4 == 0:
                n = max(1, n - 1)
            out[it["item"]] = {"nota": n, "motivo": "precio" if n < 3 else "ninguno"}
        with open(os.path.join(salida, ev, lote), "w", encoding="utf-8") as fh:
            json.dump(out, fh)
    return embudo.clasificar_recoger(salida)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raiz = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def panel(self, nombre, camp, rondas=1):
        d = os.path.join(self.raiz, nombre)
        os.makedirs(d)
        pitch = os.path.join(d, "pitch.md")
        with open(pitch, "w", encoding="utf-8") as fh:
            fh.write("Un pitch")
        ruta = os.path.join(d, "campana.json")
        with open(ruta, "w", encoding="utf-8") as fh:
            json.dump(camp, fh)
        rs = []
        for _ in range(rondas):
            panel.iniciar(d, ejemplo("panel-compradores", "cliente.ejemplo.json"), pitch, n=N, semilla=3)
            r = panel.rondas(d)[-1]
            embudo.iniciar(d, ruta, r)
            rs.append(r)
        return d, rs


class Embudo(Base):
    def setUp(self):
        super().setUp()
        self.d, (self.r,) = self.panel("panel", campana())

    def test_una_campana_sin_textos_no_vale(self):
        with self.assertRaises(embudo.ErrorEmbudo):
            embudo.validar_campana({"anuncio": "x", "pagina": "", "seguimiento": "y"})

    def test_el_encargo_pide_texto_libre_por_separado_y_sin_notas(self):
        tandas = embudo.escribir_encargos(self.d)
        self.assertEqual(sum(map(len, tandas)), N)
        texto = open(tandas[0][0][1], encoding="utf-8").read()
        self.assertIn("POR SEPARADO", texto)
        self.assertIn("Nada de notas ni de puntuaciones", texto)
        self.assertIn('"A" / "B" / "ninguna"', texto)
        self.assertIn("Un anuncio con su texto", texto)   # la campaña va literal

    def test_una_respuesta_mal_formada_se_queda_fuera(self):
        responder(self.d, self.r, [[3] * 5] * N)
        ed, _ = embudo.dir_embudo(self.d, self.r)
        with open(os.path.join(ed, "respuestas", "C001.json"), "w", encoding="utf-8") as fh:
            json.dump({"id": "C001", "pasos": {"clic": "no"}}, fh)
        self.assertEqual([x[0] for x in embudo.comprobar(self.d)], ["C001"])

    def test_guardar_rescata_un_json_impreso(self):
        obj = {"id": "C002", "pasos": {k: "Lo haría sin dudarlo, nota=5" for k in PASOS}}
        embudo.guardar(self.d, "C002", "Aquí va:\n" + json.dumps(obj) + "\nfin")
        with self.assertRaises(embudo.ErrorEmbudo):
            embudo.guardar(self.d, "C003", '{"id": "C003", "pasos": {}}')

    def test_la_clasificacion_es_ciega_y_mide_el_acuerdo(self):
        responder(self.d, self.r, [[5, 4, 3, 2, 1]] * N)
        salida = os.path.join(self.raiz, "clas")
        embudo.clasificar_preparar([self.d], salida)
        lote = json.load(open(os.path.join(salida, "lote-01.json"), encoding="utf-8"))
        self.assertEqual(len(lote), N * 5)
        self.assertEqual(set(lote[0]), {"item", "momento", "texto"})   # sin id, sin campaña, sin ronda
        self.assertNotIn("Campaña de prueba", json.dumps(lote))
        for f in os.listdir(salida):
            if f.startswith("lote"):
                os.remove(os.path.join(salida, f))
        os.remove(os.path.join(salida, "clave.json"))
        acuerdo, _ = clasificar([self.d], salida, desacuerdo=True)
        self.assertLess(acuerdo["exacto"], 1.0)
        self.assertEqual(acuerdo["a_un_punto"], 1.0)
        self.assertGreater(acuerdo["kappa"], 0.5)

    def test_el_recuento_reparte_por_categorias(self):
        responder(self.d, self.r, [[5, 4, 3, 2, 1]] * 4 + [[1, 1, 1, 1, 1]] * 6)
        clasificar([self.d], os.path.join(self.raiz, "clas"))
        r = embudo.recuento(self.d)
        clic = r["pasos"][0]
        self.assertEqual((clic["lo_hace"], clic["no"]), (4, 6))
        self.assertEqual(r["pasos"][1]["probable"], 4)
        self.assertEqual(r["pasos"][2]["duda"], 4)
        self.assertEqual(r["precio_max"]["mediana"], 12.5)        # la coma es decimal
        self.assertTrue(r["pasos"][2]["supuesto"])                 # el contacto lo escribimos nosotros
        self.assertEqual(r["instrumento"], "texto-rubrica-v1")

    def test_las_cuentas_leen_bien_los_miles(self):
        ec = embudo.economia(self.d)
        self.assertEqual(ec["anuncios"], 2400)                     # «2.400» no es 2,4
        self.assertFalse(ec["cuadra"])
        self.assertAlmostEqual(ec["conversion_necesaria"], 1500 / 4500)


class Comparar(Base):
    def test_una_repeticion_identica_no_se_nota_y_un_cambio_grande_si(self):
        d, (r1, r2) = self.panel("panel", campana(), rondas=2)
        responder(d, r1, [[2] * 5] * N)
        responder(d, r2, [[5] * 5] * N)
        clasificar([d], os.path.join(self.raiz, "clas"))
        embudo.recuento(d, r1)
        embudo.recuento(d, r2)
        c = embudo.comparar(d, r1, r2)
        self.assertTrue(all(p["se_nota"] for p in c["pasos"]))


class Informe(Base):
    def montar(self):
        d, (r1, r2) = self.panel("panel", campana(), rondas=2)
        pos, (rp,) = self.panel("positivo", campana("Oferta buena", precio=9))
        neg, (rn,) = self.panel("negativo", campana("Oferta mala", precio=79))
        responder(d, r1, [[2, 4, 3, 1, 1]] * N, "no dice el precio")
        responder(d, r2, [[2, 4, 3, 1, 1]] * N, "no dice el precio")
        responder(pos, rp, [[5, 5, 5, 4, 4]] * N)
        responder(neg, rn, [[1, 1, 1, 1, 1]] * N)
        clasificar([d, pos, neg], os.path.join(self.raiz, "clas"))
        for x, r in ((d, r1), (d, r2), (pos, rp), (neg, rn)):
            embudo.recuento(x, r)
        os.makedirs(os.path.join(d, "controles"))
        os.rename(pos, os.path.join(d, "controles", "positivo"))
        os.rename(neg, os.path.join(d, "controles", "negativo"))
        with open(os.path.join(d, "hallazgos.json"), "w", encoding="utf-8") as fh:
            json.dump({"titulo": "Prueba", "firma": {"nombre": "Estudio X"},
                       "cambios": [{"titulo": "Poner precio", "por_que": "Lo piden", "solidez": "probable", "tipo": "simulado",
                                    "pregunta": "¿Cuál es el precio?", "instruccion": "Pon el precio"}]}, fh)
        return d

    def test_situa_la_campana_entre_los_controles(self):
        d = informe.reunir(self.montar())
        clic = d["pasos"][0]
        self.assertAlmostEqual(clic["indice"], 25.0)              # 2 entre 1 y 5
        self.assertEqual(d["global_rep"], d["global"])            # la repetición es idéntica
        self.assertEqual(d["fiabilidad"]["separa"], 5)
        self.assertEqual(d["fiabilidad"]["ruido"], 0)
        self.assertEqual(d["pasos"][2]["solidez"], "por-probar")

    def test_semaforos_precio_y_cuentas(self):
        d = informe.reunir(self.montar())
        t = {x["clave"]: x for x in d["tiles"]}
        self.assertEqual(t["precio"]["color"], "rojo")
        self.assertEqual(t["cuentas"]["color"], "rojo")
        self.assertEqual(t["cuentas"]["solidez"], "firme")
        self.assertEqual(d["semaforo"]["color"], "rojo")

    def test_el_modelo_de_los_faders_cuadra(self):
        r = informe.modelo({"cpm": 6, "ctr": 1.4, "conversion": 3.8, "contestan": 30, "demo": 40, "cierre": 20, "precio": 20, "churn": 5}, 2400)
        self.assertAlmostEqual(r["registros"], 212.8)
        self.assertAlmostEqual(r["ltv"], 400)
        d = informe.reunir(self.montar())
        plan = d["escenarios"][0]
        self.assertAlmostEqual(plan["r"]["registros"], 1500, delta=1)   # el plan reproduce su objetivo

    def test_el_prompt_pregunta_antes_y_no_pide_json(self):
        d = informe.reunir(self.montar())
        p = d["prompt"]
        self.assertLess(p.index("¿Cuál es el precio?"), p.index("Pon el precio"))
        self.assertNotIn('{"anuncio"', p)
        self.assertIn("PÁGINA DE LA LISTA DE ESPERA:", p)
        self.assertIn("Estudio X", p)

    def test_se_generan_los_tres_archivos(self):
        d = self.montar()
        self.assertEqual(informe.main(["--dir", d]), 0)
        sal = os.path.join(d, "informe")
        dash = open(os.path.join(sal, "dashboard.html"), encoding="utf-8").read()
        self.assertIn('id="faders"', dash)
        self.assertIn("data-preset", dash)
        html = open(os.path.join(sal, "informe.html"), encoding="utf-8").read()
        self.assertIn("Por qué te puedes fiar de estos números", html)
        self.assertTrue(os.path.exists(os.path.join(sal, "prompt-correccion.md")))

    def test_rechaza_rondas_del_instrumento_viejo(self):
        d = self.montar()
        ruta = os.path.join(d, "rondas", embudo._rondas(d, con="resultados.json")[0], "embudo", "resultados.json")
        r = json.load(open(ruta, encoding="utf-8"))
        r["instrumento"] = "condicional-v0"
        json.dump(r, open(ruta, "w", encoding="utf-8"))
        with self.assertRaises(informe.ErrorInforme):
            informe.reunir(d)


class MotorApi(unittest.TestCase):
    def test_saca_el_json_aunque_venga_con_texto(self):
        motor = cargar("panel-embudo", "motor_api.py")
        self.assertEqual(motor._json_de('Aquí va: {"id": "C001", "pasos": {}} fin'), {"id": "C001", "pasos": {}})
        with self.assertRaises(ValueError):
            motor._json_de("sin json")

    def test_sin_clave_no_arranca(self):
        motor = cargar("panel-embudo", "motor_api.py")
        viejo = {k: os.environ.pop(k, None) for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_KEY_FILE")}
        try:
            with self.assertRaises(SystemExit):
                motor.Cliente("claude-sonnet-5-5")
        finally:
            for k, v in viejo.items():
                if v is not None:
                    os.environ[k] = v

    def test_lote_cobra_la_mitad_y_salta_los_fallidos(self):
        motor = cargar("panel-embudo", "motor_api.py")
        os.environ["ANTHROPIC_API_KEY"] = "prueba"
        try:
            cli = motor.Cliente("claude-sonnet-5-5")
        finally:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        res = "\n".join(json.dumps(x) for x in (
            {"custom_id": "a", "result": {"type": "succeeded", "message": {"content": [{"type": "text", "text": "hola"}],
                                                                            "usage": {"input_tokens": 1000000, "output_tokens": 0}}}},
            {"custom_id": "b", "result": {"type": "errored"}}))
        respuestas = iter([json.dumps({"id": "x", "processing_status": "ended", "results_url": "u"}).encode(), res.encode()])
        cli._http = lambda url, cuerpo=None: next(respuestas)
        self.assertEqual(cli.lote([("a", "t"), ("b", "t")]), {"a": "hola"})
        self.assertAlmostEqual(cli.coste(), 1.0)

    def test_ids_validos_para_el_lote(self):
        motor = cargar("panel-embudo", "motor_api.py")
        self.assertEqual(motor._id("evaluador-A_lote-01.json"), "evaluador-A_lote-01_json")


if __name__ == "__main__":
    unittest.main()
