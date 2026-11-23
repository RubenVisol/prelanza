import json
import os
import tempfile
import unittest

from _cargar import cargar, ejemplo

panel = cargar("panel-compradores", "panel.py")
calibrar = cargar("panel-calibrar", "calibrar.py")
CLIENTE = ejemplo("panel-compradores", "cliente.ejemplo.json")
PITCH = ejemplo("panel-compradores", "pitch.ejemplo.md")


def responder(d, intencion, ronda=None):
    """Escribe una respuesta por comprador. intencion: función ficha -> 1..5."""
    rd, _, _, fichas = panel.cargar(d, ronda)
    for f in fichas:
        it = intencion(f)
        with open(os.path.join(rd, "respuestas", f["id"] + ".json"), "w", encoding="utf-8") as fh:
            json.dump({"id": f["id"], "intencion": it, "motivo_codigo": "precio" if it < 5 else "necesidad",
                       "motivo": "motivo de %s" % f["id"], "objecion": "duda de %s" % f["id"],
                       "que_me_haria_cambiar": "una prueba" if it < 5 else "", "compras_primer_mes": 1 if it == 5 else 0,
                       "precio_demasiado_barato": 100, "precio_ganga": 300, "precio_caro": 600,
                       "precio_demasiado_caro": 900}, fh)


class Numero(unittest.TestCase):
    def test_coma_decimal_no_es_miles(self):
        self.assertEqual(panel.numero("12,50"), 12.5)
        self.assertEqual(panel.numero("12,5"), 12.5)
        self.assertEqual(panel.numero("0,125"), 0.125)

    def test_miles(self):
        self.assertEqual(panel.numero("1.250,00"), 1250.0)
        self.assertEqual(panel.numero("1,250.00"), 1250.0)
        self.assertEqual(panel.numero("1.250.000"), 1250000.0)
        self.assertEqual(panel.numero("1,250"), 1250.0)

    def test_simbolos_y_basura(self):
        self.assertEqual(panel.numero("$997"), 997.0)
        self.assertEqual(panel.numero("997 €"), 997.0)
        self.assertEqual(panel.numero(6.5), 6.5)
        self.assertIsNone(panel.numero("gratis"))
        self.assertIsNone(panel.numero(True))
        self.assertIsNone(panel.numero(None))


class Reparto(unittest.TestCase):
    def setUp(self):
        with open(CLIENTE, encoding="utf-8") as fh:
            self.cliente = json.load(fh)

    def test_misma_semilla_mismas_fichas(self):
        self.assertEqual(panel.repartir(self.cliente, 50, 7), panel.repartir(self.cliente, 50, 7))
        self.assertNotEqual(panel.repartir(self.cliente, 50, 7), panel.repartir(self.cliente, 50, 8))

    def test_cuotas_exactas(self):
        fichas = panel.repartir(self.cliente, 100, 3)
        self.assertEqual(len(fichas), 100)
        self.assertEqual(len({f["id"] for f in fichas}), 100)
        self.assertEqual(sum(1 for f in fichas if f["segmento"] == "Clínica de un solo dentista"), 50)
        self.assertEqual(sum(1 for f in fichas if f["duda_fuente"] == "libre"), 20)
        self.assertTrue(all(f["duda"] == "" for f in fichas if f["duda_fuente"] == "libre"))

    def test_objeciones_por_peso_y_procedencia(self):
        fichas = panel.repartir(self.cliente, 100, 3)
        chatgpt = [f for f in fichas if f["duda"] == "Eso lo hago yo con ChatGPT"]
        self.assertEqual(len(chatgpt), 20)  # 80 sembrados × 3/12
        self.assertTrue(all(f["duda_real"] for f in chatgpt))
        self.assertFalse(any(f["duda_real"] for f in fichas if f["duda_fuente"] == "suposicion"))

    def test_objecion_suelta_es_suposicion(self):
        o = panel.normalizar_objeciones(["es caro"])[0]
        self.assertEqual(o["fuente"], "suposicion")
        self.assertFalse(o["real"])

    def test_fuente_desconocida_es_error(self):
        with self.assertRaises(panel.ErrorPanel):
            panel.normalizar_objeciones([{"texto": "x", "fuente": "me lo invento"}])

    def test_cliente_incompleto_es_error(self):
        del self.cliente["objeciones"]
        with self.assertRaises(panel.ErrorPanel):
            panel.repartir(self.cliente, 10, 1)


class Rondas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.tmp.name, "panel")

    def tearDown(self):
        self.tmp.cleanup()

    def test_encargos_y_recuento(self):
        panel.iniciar(self.d, CLIENTE, PITCH, 20, 7)
        tandas = panel.escribir_encargos(self.d)
        self.assertEqual(sum(len(t) for t in tandas), 20)
        self.assertEqual(len(tandas), 2)
        with open(tandas[0][0][1], encoding="utf-8") as fh:
            encargo = fh.read()
        self.assertIn("490 € al mes", encargo)
        self.assertIn("No seas complaciente", encargo)
        self.assertNotIn("{", encargo.split("pon dentro SOLO este JSON")[0])  # no quedan huecos sin rellenar
        responder(self.d, lambda f: 5 if f["id"] in ("C001", "C002") else (4 if f["id"] == "C003" else 2))
        self.assertEqual(panel.comprobar(self.d), [])
        self.assertEqual(panel.escribir_encargos(self.d), [])
        _, res = panel.recuento(self.d)
        self.assertEqual((res["compran"], res["casi"], res["no_compran"]), (2, 1, 17))
        self.assertAlmostEqual(res["tasa_compra"], 0.10)
        self.assertAlmostEqual(res["tasa_amplia"], 0.15)
        self.assertEqual(res["evidencia"]["libres"], 4)
        texto = panel.resultados_md(res)
        self.assertIn("Sin calibrar", texto)
        self.assertIn("Dudas que no estaban en tu lista", texto)

    def test_cuenta_quien_compraria_algo_aunque_no_pague_hoy(self):
        """Con una prueba barata en el pitch, muchos dicen 4 pero comprarían la prueba: tiene que verse."""
        panel.iniciar(self.d, CLIENTE, PITCH, 10, 7)
        rd, _, _, fichas = panel.cargar(self.d)
        for i, f in enumerate(fichas):
            with open(os.path.join(rd, "respuestas", f["id"] + ".json"), "w", encoding="utf-8") as fh:
                json.dump({"id": f["id"], "intencion": 4, "motivo_codigo": "confianza", "motivo": "m",
                           "compras_primer_mes": 1 if i < 6 else 0}, fh)
        _, res = panel.recuento(self.d)
        self.assertEqual(res["compran"], 0)
        self.assertEqual(res["algo_primer_mes"], 6)
        texto = panel.resultados_md(res)
        self.assertIn("6 de 10 dicen que comprarían algo el primer mes", texto)
        self.assertIn("Nadie pagaría hoy.", texto)

    def test_el_probablemente_si_no_cuenta_como_compra(self):
        panel.iniciar(self.d, CLIENTE, PITCH, 10, 7)
        responder(self.d, lambda f: 4)
        _, res = panel.recuento(self.d)
        self.assertEqual(res["compran"], 0)
        self.assertEqual(res["tasa_compra"], 0.0)
        self.assertEqual(res["tasa_amplia"], 1.0)

    def test_ronda_nueva_no_reutiliza_respuestas(self):
        """El fallo del original: al volver a probar la oferta se reciclaban las respuestas de antes."""
        panel.iniciar(self.d, CLIENTE, PITCH, 10, 7)
        responder(self.d, lambda f: 2)
        ronda, semilla, _ = panel.iniciar(self.d, CLIENTE, PITCH, 10)
        self.assertEqual(ronda, "R02")
        self.assertEqual(semilla, 7)  # hereda la semilla: mismas fichas
        self.assertEqual(sum(len(t) for t in panel.escribir_encargos(self.d)), 10)  # todos vuelven a responder
        self.assertEqual(len(panel.comprobar(self.d)), 10)
        with self.assertRaises(panel.ErrorPanel):
            panel.recuento(self.d)
        _, res = panel.recuento(self.d, "R01")  # la ronda anterior sigue intacta
        self.assertEqual(res["respondieron"], 10)

    def test_comparar_mismas_fichas(self):
        panel.iniciar(self.d, CLIENTE, PITCH, 10, 7)
        responder(self.d, lambda f: 5 if f["id"] == "C001" else 2)
        panel.iniciar(self.d, CLIENTE, PITCH, 10)
        responder(self.d, lambda f: 5 if f["id"] in ("C002", "C003", "C004") else 2)
        info, texto = panel.comparar(self.d)
        self.assertTrue(info["mismas_fichas"])
        self.assertEqual(info["suben"], ["C002", "C003", "C004"])
        self.assertEqual(info["bajan"], ["C001"])
        self.assertIn("+20 puntos", texto)

    def test_comparar_avisa_si_cambian_las_fichas(self):
        panel.iniciar(self.d, CLIENTE, PITCH, 10, 7)
        responder(self.d, lambda f: 2)
        panel.iniciar(self.d, CLIENTE, PITCH, 10, 99)
        responder(self.d, lambda f: 2)
        info, texto = panel.comparar(self.d)
        self.assertFalse(info["mismas_fichas"])
        self.assertIn("no usan las mismas fichas", texto)

    def test_respuesta_invalida_se_queda_fuera(self):
        panel.iniciar(self.d, CLIENTE, PITCH, 5, 7)
        responder(self.d, lambda f: 2)
        rd, _, _, _ = panel.cargar(self.d)
        with open(os.path.join(rd, "respuestas", "C001.json"), "w", encoding="utf-8") as fh:
            fh.write('{"id": "C001", "intencion": true, "motivo_codigo": "precio", "motivo": "x"}')
        with open(os.path.join(rd, "respuestas", "C002.json"), "w", encoding="utf-8") as fh:
            fh.write("esto no es json")
        probs = dict(panel.comprobar(self.d))
        self.assertIn("C001", probs)
        self.assertIn("C002", probs)
        _, res = panel.recuento(self.d)
        self.assertEqual(res["respondieron"], 3)
        self.assertEqual(len(res["fuera"]), 2)

    def test_guardar_solo_acepta_respuestas_validas(self):
        panel.iniciar(self.d, CLIENTE, PITCH, 5, 7)
        buena = 'Aquí va: {"id": "C001", "intencion": 5, "motivo_codigo": "necesidad", "motivo": "lo necesito"} gracias'
        self.assertTrue(os.path.exists(panel.guardar(self.d, "C001", buena)))
        with self.assertRaises(panel.ErrorPanel):
            panel.guardar(self.d, "C002", '{"id": "C002", "intencion": 9, "motivo_codigo": "precio", "motivo": "x"}')
        rd, _, _, _ = panel.cargar(self.d)
        self.assertFalse(os.path.exists(os.path.join(rd, "respuestas", "C002.json")))
        with self.assertRaises(panel.ErrorPanel):
            panel.guardar(self.d, "C999", buena)

    def test_calibracion_solo_con_tres_casos(self):
        panel.iniciar(self.d, CLIENTE, PITCH, 10, 7)
        responder(self.d, lambda f: 5 if f["id"] in ("C001", "C002", "C003", "C004") else 2)
        calibrar.anadir(self.d, "caso 1", 0.40, 100, 4)
        calibrar.anadir(self.d, "caso 2", 0.20, 100, 2)
        _, res = panel.recuento(self.d)
        self.assertIsNone(res["calibracion"]["factor"])
        self.assertIn("Sin calibrar", panel.resultados_md(res))
        calibrar.anadir(self.d, "caso 3", 0.40, 100, 4)
        _, res = panel.recuento(self.d)
        self.assertAlmostEqual(res["calibracion"]["factor"], 0.10)
        self.assertAlmostEqual(res["calibracion"]["tasa_calibrada"], 0.04)
        self.assertIn("Estimación calibrada", panel.resultados_md(res))

    def test_cli(self):
        self.assertEqual(panel.main(["--dir", self.d, "iniciar", "--cliente", CLIENTE, "--pitch", PITCH, "--rapido", "--semilla", "5"]), 0)
        self.assertEqual(len(panel.cargar(self.d)[3]), 20)
        self.assertEqual(panel.main(["--dir", self.d, "encargos"]), 0)
        self.assertEqual(panel.main(["--dir", self.d, "comprobar"]), 1)
        self.assertEqual(panel.main(["--dir", self.d, "recuento"]), 2)
        responder(self.d, lambda f: 3)
        self.assertEqual(panel.main(["--dir", self.d, "recuento"]), 0)
        self.assertEqual(panel.main(["--dir", self.d, "comparar"]), 2)


if __name__ == "__main__":
    unittest.main()
