import json
import os
import tempfile
import unittest

from _cargar import cargar

producto = cargar("panel-producto", "producto.py")

P = {"nombre": "X", "descripcion": "d", "prueba": "p",
     "niveles": {"a": {"nombre": "autónomo", "basico": 19, "modulos": [{"nombre": "M1", "precio": 12}], "completo": 99},
                 "b": {"nombre": "pyme", "basico": 129, "modulos": [{"nombre": "M1", "precio": 49}], "completo": 429}},
     "segmento_a_nivel": {"a": "Autónomo", "b": "Pyme"},
     "variantes": [{"clave": "mitad", "factor": 0.5}, {"clave": "previsto", "factor": 1}]}


class Producto(unittest.TestCase):
    def test_nivel_por_segmento(self):
        self.assertEqual(producto.nivel_de({"segmento": "Pyme de 10 a 49"}, P), "b")
        self.assertEqual(producto.nivel_de({"segmento": "Otra cosa"}, P), "a")

    def test_precio_previsto_exacto_y_mitad_redondeada(self):
        f = {"nombre": "Ana", "edad": 40, "segmento": "Autónomo", "ingresos": 30000, "comportamiento": "c"}
        t1 = producto.texto(f, P, P["variantes"][1])
        self.assertIn("Plan Básico: 19 €", t1)
        self.assertIn("M1: 12 €", t1)
        t0 = producto.texto(f, P, P["variantes"][0])
        self.assertIn("Plan Básico: 10 €", t0)

    def test_resumen_cuenta_y_comprueba_que_baja(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "respuestas"))
            def r(i, v, pago, mods):
                o = {"id": i, "variante": v, "nivel": "a", "segmento": "Autónomo", "nombre": i,
                     "prueba": {"decision": "si"}, "pago_basico": {"decision": pago, "motivo": "confianza"},
                     "completo": {"decision": "no"}, "modulos": mods, "precio_max_basico": 15}
                json.dump(o, open(os.path.join(d, "respuestas", "%s_%s.json" % (i, v)), "w"))
            r("C1", "mitad", "si", ["M1"]); r("C2", "mitad", "probable", [])
            r("C1", "previsto", "probable", []); r("C2", "previsto", "no", [])
            out = producto.resumen(d, P)
            self.assertEqual(out["n"], 2)
            v0, v1 = out["variantes"]
            self.assertEqual((v0["pago_si"], v0["pago_si_o_probable"], v0["modulos"]["M1"]), (1, 2, 1))
            self.assertEqual(v1["pago_si_o_probable"], 1)
            self.assertTrue(out["baja_con_el_precio"])
            self.assertEqual(v1["motivos_no_pagar"], {"confianza": 2})


if __name__ == "__main__":
    unittest.main()
