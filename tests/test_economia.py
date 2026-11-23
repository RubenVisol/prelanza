import copy
import json
import math
import unittest

from _cargar import cargar, ejemplo

eco = cargar("panel-cfo", "economia.py")
with open(ejemplo("panel-cfo", "numeros.ejemplo.json"), encoding="utf-8") as fh:
    BASE = json.load(fh)


class Economia(unittest.TestCase):
    def test_ejemplo_a_mano(self):
        a = eco.analizar(BASE)
        self.assertAlmostEqual(a["margen"], 490 - 45 - 9.8 - 4 * 25)      # 335,20
        self.assertAlmostEqual(a["vida_meses"], 12.5)                     # 1 / 0,08
        self.assertAlmostEqual(a["ltv"], 335.2 * 12.5)                    # 4.190
        self.assertAlmostEqual(a["cac"], 450.0)                           # 900 / 2
        self.assertAlmostEqual(a["ltv_cac"], 4190 / 450)
        self.assertAlmostEqual(a["recupero_meses"], 450 / 335.2)
        self.assertAlmostEqual(a["equilibrio_clientes"], 410 / 335.2)
        self.assertEqual(a["capacidad_clientes"], 20)
        self.assertEqual(len(a["meses"]), 12)

    def test_primer_mes_a_mano(self):
        m = eco.analizar(BASE)["meses"][0]
        self.assertAlmostEqual(m["clientes"], 1.0)
        self.assertAlmostEqual(m["ingresos"], 490.0)
        self.assertAlmostEqual(m["gastos"], 154.8 + 410 + 450)
        self.assertAlmostEqual(m["caja"], -1500 + 490 - 1014.8)

    def test_las_bajas_se_aplican_antes_de_las_altas(self):
        m = eco.analizar(BASE)["meses"]
        self.assertAlmostEqual(m[1]["clientes"], 1 * 0.92 + 1)
        self.assertAlmostEqual(m[2]["clientes"], (1 * 0.92 + 1) * 0.92 + 2)

    def test_lista_que_falta_es_error_no_cero(self):
        """El fallo del original: un plan sin lista de costes salía rentable."""
        for campo in eco.LISTAS:
            s = copy.deepcopy(BASE)
            del s[campo]
            with self.assertRaises(eco.ErrorNumeros):
                eco.analizar(s)

    def test_lista_vacia_necesita_confirmacion(self):
        s = copy.deepcopy(BASE)
        s["costes_fijos_mes"] = []
        with self.assertRaises(eco.ErrorNumeros):
            eco.analizar(s)
        s["confirmo_listas_vacias"] = True
        self.assertEqual(eco.analizar(s)["fijos"], 0.0)

    def test_campos_obligatorios(self):
        for campo in ("precio_mes", "horas_por_cliente_mes", "baja_mensual", "captacion", "clientes_nuevos_por_mes"):
            s = copy.deepcopy(BASE)
            del s[campo]
            with self.assertRaises(eco.ErrorNumeros, msg=campo):
                eco.analizar(s)

    def test_importes_escritos_a_la_espanola(self):
        s = copy.deepcopy(BASE)
        s["precio_mes"] = "490,00 €"
        s["costes_fijos_mes"] = [{"concepto": "Todo", "importe": "1.250,50"}]
        a = eco.analizar(s)
        self.assertEqual(a["precio_mes"], 490.0)
        self.assertEqual(a["fijos"], 1250.5)

    def test_cliente_que_pierde_dinero(self):
        s = copy.deepcopy(BASE)
        s["precio_mes"] = 100
        a = eco.analizar(s)
        self.assertLess(a["margen"], 0)
        self.assertTrue(math.isinf(a["equilibrio_clientes"]))
        self.assertTrue(math.isinf(a["recupero_meses"]))
        self.assertTrue(any("pierdes" in x for x in a["avisos"]))

    def test_las_altas_no_pasan_de_la_capacidad(self):
        s = copy.deepcopy(BASE)
        s["clientes_nuevos_por_mes"] = 30
        a = eco.analizar(s)
        self.assertTrue(a["altas_recortadas"])
        self.assertTrue(all(x["clientes"] <= 20 + 1e-9 for x in a["meses"]))
        self.assertTrue(all(x["horas"] <= 80 + 1e-9 for x in a["meses"]))

    def test_baja_cero_no_da_vida_infinita(self):
        s = copy.deepcopy(BASE)
        s["baja_mensual"] = 0
        a = eco.analizar(s)
        self.assertEqual(a["vida_meses"], eco.VIDA_MAX)
        with self.assertRaises(eco.ErrorNumeros):
            eco.analizar(BASE, baja=1.2)

    def test_escenarios_son_peores(self):
        base = eco.analizar(BASE)["resultado_ano"]
        esc = eco.y_si(BASE)
        self.assertEqual(len(esc), 4)
        self.assertTrue(all(e["resultado_ano"] < base for e in esc))

    def test_informe(self):
        texto = eco.informe_md(eco.analizar(BASE), eco.y_si(BASE))
        self.assertIn("335,20 €", texto)
        self.assertIn("(estimado)", texto)
        self.assertIn("¿Y si sale peor?", texto)


if __name__ == "__main__":
    unittest.main()
