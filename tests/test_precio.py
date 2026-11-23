import json
import os
import tempfile
import unittest

from _cargar import cargar

precio = cargar("panel-precio", "precio.py")


class Precio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _csv(self, texto):
        ruta = os.path.join(self.tmp.name, "encuesta.csv")
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(texto)
        return ruta

    def test_coma_decimal_en_csv(self):
        """El fallo del original: «12,50» se leía como 1250."""
        ruta = self._csv("demasiado_barato;ganga;caro;demasiado_caro\n5,00;8,50;12,50;18,00\n")
        filas, fuera = precio.leer(ruta)
        self.assertEqual(filas, [(5.0, 8.5, 12.5, 18.0)])
        self.assertEqual(fuera, 0)

    def test_descarta_incoherentes_e_incompletas(self):
        ruta = self._csv("demasiado_barato,ganga,caro,demasiado_caro\n100,300,600,900\n100,700,600,900\n100,300,,900\n")
        filas, fuera = precio.leer(ruta)
        self.assertEqual(len(filas), 1)
        self.assertEqual(fuera, 2)

    def test_lee_respuestas_del_panel(self):
        for i in range(3):
            with open(os.path.join(self.tmp.name, "C%03d.json" % i), "w", encoding="utf-8") as fh:
                json.dump({"precio_demasiado_barato": 100, "precio_ganga": 300, "precio_caro": 600,
                           "precio_demasiado_caro": 900}, fh)
        with open(os.path.join(self.tmp.name, "C999.json"), "w", encoding="utf-8") as fh:
            fh.write("roto")
        filas, fuera = precio.leer(self.tmp.name)
        self.assertEqual(len(filas), 3)
        self.assertEqual(fuera, 1)

    def test_cruces_en_orden(self):
        filas = [(100 + 10 * i, 250 + 10 * i, 450 + 10 * i, 700 + 10 * i) for i in range(20)]
        a = precio.analizar(filas)
        self.assertEqual(a["n"], 20)
        for k in ("minimo", "optimo", "indiferencia", "maximo"):
            self.assertIsNotNone(a[k], k)
        self.assertLessEqual(a["minimo"], a["optimo"])
        self.assertLessEqual(a["optimo"], a["maximo"])
        self.assertLessEqual(a["minimo"], a["indiferencia"])
        self.assertLessEqual(a["indiferencia"], a["maximo"])
        self.assertEqual(a["rechazo"](10000), 1.0)
        self.assertEqual(a["rechazo"](1), 0.0)

    def test_todos_iguales(self):
        a = precio.analizar([(100, 300, 600, 900)] * 6)
        self.assertEqual(a["optimo"], 450)        # entre 300 y 600 nadie desconfía ni lo rechaza: el centro
        self.assertEqual(a["indiferencia"], 450)  # a medio camino entre «ganga» (300) y «caro» (600)

    def test_pocas_respuestas_es_error(self):
        with self.assertRaises(precio.ErrorPrecio):
            precio.analizar([(1, 2, 3, 4)] * 4)

    def test_informe_situa_el_precio(self):
        filas = [(100 + 10 * i, 250 + 10 * i, 450 + 10 * i, 700 + 10 * i) for i in range(20)]
        a = precio.analizar(filas)
        self.assertIn("por encima del techo", precio.informe_md(a, 0, 5000, "€"))
        self.assertIn("por debajo del suelo", precio.informe_md(a, 0, 20, "€"))
        self.assertIn("dentro del rango", precio.informe_md(a, 0, (a["minimo"] + a["maximo"]) / 2, "€"))


if __name__ == "__main__":
    unittest.main()
