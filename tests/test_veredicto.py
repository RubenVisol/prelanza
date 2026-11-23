import copy
import json
import os
import shutil
import tempfile
import unittest

from _cargar import cargar, ejemplo

panel = cargar("panel-compradores", "panel.py")
veredicto = cargar("panel-veredicto", "veredicto.py")
calibrar = cargar("panel-calibrar", "calibrar.py")
CLIENTE = ejemplo("panel-compradores", "cliente.ejemplo.json")
PITCH = ejemplo("panel-compradores", "pitch.ejemplo.md")
NUMEROS = ejemplo("panel-cfo", "numeros.ejemplo.json")


class Veredicto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.tmp.name, "panel")
        os.makedirs(self.d)

    def tearDown(self):
        self.tmp.cleanup()

    def _panel(self, compran, cliente=CLIENTE, n=20):
        panel.iniciar(self.d, cliente, PITCH, n, 7)
        rd, _, _, fichas = panel.cargar(self.d)
        for i, f in enumerate(fichas):
            with open(os.path.join(rd, "respuestas", f["id"] + ".json"), "w", encoding="utf-8") as fh:
                json.dump({"id": f["id"], "intencion": 5 if i < compran else 2, "motivo_codigo": "precio", "motivo": "m"}, fh)
        rd, res = panel.recuento(self.d)
        with open(os.path.join(rd, "resultados.md"), "w", encoding="utf-8") as fh:
            fh.write(panel.resultados_md(res))
        with open(os.path.join(rd, "resultados.json"), "w", encoding="utf-8") as fh:
            json.dump(res, fh)

    def _cliente_real(self):
        with open(CLIENTE, encoding="utf-8") as fh:
            c = json.load(fh)
        for o in c["objeciones"]:
            o["fuente"], o["origen"] = "dato-propio", "llamadas"
        ruta = os.path.join(self.tmp.name, "cliente.json")
        with open(ruta, "w", encoding="utf-8") as fh:
            json.dump(c, fh)
        return ruta

    def test_incompleto_sin_numeros_o_sin_panel(self):
        self.assertEqual(veredicto.veredicto(self.d)[0], "Incompleto")
        shutil.copy(NUMEROS, os.path.join(self.d, "numeros.json"))
        self.assertEqual(veredicto.veredicto(self.d)[0], "Incompleto")

    def test_listo_solo_si_todo_pasa(self):
        shutil.copy(NUMEROS, os.path.join(self.d, "numeros.json"))
        self._panel(4, self._cliente_real())
        v, checks, _, _ = veredicto.veredicto(self.d)
        self.assertEqual(v, "Listo para un test real", checks)
        self.assertEqual(len(checks), 7)

    def test_panel_de_suposiciones_no_pasa(self):
        shutil.copy(NUMEROS, os.path.join(self.d, "numeros.json"))
        self._panel(4)  # el ejemplo tiene sobre todo suposiciones
        v, checks, _, _ = veredicto.veredicto(self.d)
        self.assertEqual(v, "Todavía no")
        self.assertFalse(checks[-1][0])

    def test_pocas_compras_no_pasa(self):
        shutil.copy(NUMEROS, os.path.join(self.d, "numeros.json"))
        self._panel(1, self._cliente_real())
        v, checks, _, _ = veredicto.veredicto(self.d)
        self.assertEqual(v, "Todavía no")
        self.assertEqual(veredicto.veredicto(self.d, min_compra=0.05)[0], "Listo para un test real")

    def test_malos_numeros_no_pasan(self):
        with open(NUMEROS, encoding="utf-8") as fh:
            s = json.load(fh)
        s["captacion"] = {"coste_por_cliente": 3000}
        with open(os.path.join(self.d, "numeros.json"), "w", encoding="utf-8") as fh:
            json.dump(s, fh)
        self._panel(4, self._cliente_real())
        v, checks, _, _ = veredicto.veredicto(self.d)
        self.assertEqual(v, "Todavía no")
        self.assertFalse(checks[1][0])

    def test_usa_la_compra_calibrada_si_la_hay(self):
        shutil.copy(NUMEROS, os.path.join(self.d, "numeros.json"))
        for n in "abc":
            calibrar.anadir(self.d, n, 0.40, 100, 4)   # el panel exagera 10 veces
        self._panel(4, self._cliente_real())           # 20 % estricta -> 2 % calibrada
        v, checks, _, _ = veredicto.veredicto(self.d)
        self.assertEqual(v, "Todavía no")
        self.assertTrue(any("calibrada" in t and not ok for ok, t in checks))

    def test_nunca_dice_rentable(self):
        shutil.copy(NUMEROS, os.path.join(self.d, "numeros.json"))
        self._panel(4, self._cliente_real())
        v, _, texto = veredicto.compilar(self.d)
        self.assertEqual(v, "Listo para un test real")
        self.assertIn("NO significa que sea rentable", texto)
        self.assertIn("El panel de compradores", texto)
        self.assertIn("Lo que falta", texto)

    def test_cli(self):
        self.assertEqual(veredicto.main(["--dir", os.path.join(self.tmp.name, "nada")]), 2)
        shutil.copy(NUMEROS, os.path.join(self.d, "numeros.json"))
        self._panel(4, self._cliente_real())
        self.assertEqual(veredicto.main(["--dir", self.d, "--comprobar"]), 0)
        self.assertFalse(os.path.exists(os.path.join(self.d, "evaluacion.md")))
        self.assertEqual(veredicto.main(["--dir", self.d]), 0)
        self.assertTrue(os.path.exists(os.path.join(self.d, "evaluacion.md")))


if __name__ == "__main__":
    unittest.main()
