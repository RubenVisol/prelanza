import os
import tempfile
import unittest

from _cargar import cargar

calibrar = cargar("panel-calibrar", "calibrar.py")
objeciones = cargar("panel-objeciones", "objeciones.py")


class Calibrar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_un_caso_no_se_aplica(self):
        r = calibrar.anadir(self.d, "salones", 0.30, 120, 0)["resumen"]
        self.assertEqual(r["casos"], 1)
        self.assertEqual(r["factor"], 0.0)
        self.assertFalse(r["aplicable"])
        self.assertIn("Aún no se aplica", calibrar.informe(calibrar.cargar(self.d)))

    def test_tres_casos_factor_y_horquilla(self):
        calibrar.anadir(self.d, "a", 0.40, 100, 4)   # 0,10
        calibrar.anadir(self.d, "b", 0.20, 100, 6)   # 0,30
        r = calibrar.anadir(self.d, "c", 0.40, 200, 20)["resumen"]  # 0,25
        self.assertTrue(r["aplicable"])
        self.assertAlmostEqual(r["factor"], (0.04 + 0.06 + 0.10) / 1.0)
        self.assertAlmostEqual(r["factor_min"], 0.10)
        self.assertAlmostEqual(r["factor_max"], 0.30)

    def test_repetir_nombre_sustituye(self):
        calibrar.anadir(self.d, "a", 0.40, 100, 4)
        datos = calibrar.anadir(self.d, "a", 0.50, 100, 5)
        self.assertEqual(len(datos["casos"]), 1)
        self.assertEqual(datos["casos"][0]["simulada"], 0.50)

    def test_validaciones(self):
        for args in (("a", 1.5, 100, 1), ("a", 0.3, 0, 0), ("a", 0.3, 10, 11), (" ", 0.3, 10, 1)):
            with self.assertRaises(calibrar.ErrorCalibracion):
                calibrar.anadir(self.d, *args)
        with self.assertRaises(calibrar.ErrorCalibracion):
            calibrar.quitar(self.d, "no existe")

    def test_caso_con_panel_a_cero_no_cuenta(self):
        r = calibrar.anadir(self.d, "a", 0.0, 100, 1)["resumen"]
        self.assertEqual(r["casos"], 0)
        self.assertIsNone(r["factor"])

    def test_embudo_real_calcula_los_parametros(self):
        r = calibrar.embudo_real(self.d, 200, 31000, 410, 17)
        self.assertEqual(r["parametros"], {"cpm": 6.45, "ctr": 1.32, "conversion": 4.15})
        self.assertEqual(r["cpl"], 11.76)
        self.assertTrue(os.path.exists(os.path.join(self.d, "real.json")))

    def test_embudo_real_no_acepta_imposibles(self):
        with self.assertRaises(calibrar.ErrorCalibracion):
            calibrar.embudo_real(self.d, 200, 31000, 410, 500)   # más registros que clics
        with self.assertRaises(calibrar.ErrorCalibracion):
            calibrar.embudo_real(self.d, 0, 31000, 410, 17)


class Objeciones(unittest.TestCase):
    def test_resena_sin_url_se_descarta(self):
        limpias, problemas, res = objeciones.validar({"objeciones": [
            {"texto": "tardan mucho", "fuente": "reseña", "veces": 5},
            {"texto": "es caro", "fuente": "reseña", "url": "https://ejemplo.test/r/1", "veces": 3},
            {"texto": "no me fío", "fuente": "suposicion"},
        ]})
        self.assertEqual(len(limpias), 2)
        self.assertEqual(len(problemas), 1)
        self.assertEqual(res["reales"], 1)
        self.assertAlmostEqual(res["parte_real"], 3 / 4.0)

    def test_dato_propio_necesita_origen(self):
        limpias, problemas, _ = objeciones.validar([
            {"texto": "lo hago yo", "fuente": "dato-propio"},
            {"texto": "lo hago yo con IA", "fuente": "dato-propio", "origen": "llamadas"},
        ])
        self.assertEqual([o["texto"] for o in limpias], ["lo hago yo con IA"])
        self.assertEqual(len(problemas), 1)

    def test_fuente_inventada_se_descarta(self):
        limpias, problemas, _ = objeciones.validar([{"texto": "x", "fuente": "intuición"}, {"texto": "y", "fuente": "suposicion"}])
        self.assertEqual(len(limpias), 1)
        self.assertEqual(len(problemas), 1)

    def test_lista_vacia_es_error(self):
        with self.assertRaises(objeciones.ErrorObjeciones):
            objeciones.validar({"objeciones": []})

    def test_volcar_conserva_el_cliente(self):
        limpias, _, _ = objeciones.validar([{"texto": "es caro", "fuente": "suposicion", "veces": 2}])
        cliente = objeciones.volcar(limpias, {"negocio": "N", "objeciones": ["vieja"]})
        self.assertEqual(cliente["negocio"], "N")
        self.assertEqual(cliente["objeciones"], [{"texto": "es caro", "fuente": "suposicion", "peso": 2.0}])


if __name__ == "__main__":
    unittest.main()
