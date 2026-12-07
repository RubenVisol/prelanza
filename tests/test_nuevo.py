import json
import os
import re
import tempfile
import unittest

from _cargar import cargar

nuevo = cargar("panel-evaluar", "nuevo.py")


class Nuevo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.tmp.name, "panel")

    def tearDown(self):
        self.tmp.cleanup()

    def test_hay_cuatro_tipos_y_todos_validan_al_rellenar(self):
        self.assertEqual(nuevo.tipos(), ["infoproducto-curso", "lista-espera-saas", "negocio-local", "servicio-b2b"])
        for t in nuevo.tipos():
            d = os.path.join(self.tmp.name, t)
            nuevo.crear(t, d)
            faltas, _ = nuevo.comprobar(d)
            self.assertTrue(faltas, t)          # recién creada, falta todo

    def test_no_pisa_lo_que_existe(self):
        os.makedirs(self.d)
        with open(os.path.join(self.d, "oferta.md"), "w", encoding="utf-8") as fh:
            fh.write("mía")
        hechos, saltados = nuevo.crear("negocio-local", self.d)
        self.assertEqual(saltados, ["oferta.md"])
        with open(os.path.join(self.d, "oferta.md"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "mía")

    def test_avisa_si_el_publico_no_es_el_mismo(self):
        nuevo.crear("servicio-b2b", self.d)
        p = os.path.join(self.d, "oferta.md")
        with open(p, encoding="utf-8") as fh:
            s = fh.read().replace("RELLENAR", "x")
        s = re.sub(r"(¿Son el mismo público\?[^:]*:).*", r"\1 no", s)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(s)
        os.remove(os.path.join(self.d, "campana.json"))
        c = json.load(open(os.path.join(self.d, "cliente.json"), encoding="utf-8"))
        c.update(negocio="X", objetivo="Y", objeciones=[{"texto": "caro", "fuente": "suposicion", "peso": 1}], contexto=["z"])
        for s_ in c["segmentos"]:
            s_["ingresos"] = [1000, 2000]
        json.dump(c, open(os.path.join(self.d, "cliente.json"), "w", encoding="utf-8"))
        faltas, avisos = nuevo.comprobar(self.d)
        self.assertEqual(faltas, [])
        self.assertTrue(any("NO son el mismo" in a for a in avisos))


if __name__ == "__main__":
    unittest.main()
