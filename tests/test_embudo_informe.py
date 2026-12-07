"""El embudo cuenta bien y el informe se genera con lo que haya."""
import json
import os
import tempfile
import unittest

from _cargar import cargar, ejemplo

panel = cargar("panel-compradores", "panel.py")
embudo = cargar("panel-embudo", "embudo.py")
informe = cargar("panel-informe", "informe.py")

CAMPANA = {"anuncio": "Un anuncio", "pagina": "Una página", "seguimiento": "Te escribe alguien",
           "opciones": ["A", "B"], "precio": None,
           "presupuesto": {"anuncios": 2400, "objetivo_registros": 1500, "cpl_objetivo": 4}}


def _respuesta(cid, clic, registro, contacto, llamada, pago, freno="pagina"):
    return {"id": cid, "clic": clic, "registro": registro, "opcion": "A", "contacto": contacto, "llamada": llamada,
            "pago": pago, "canal_preferido": "email", "precio_max": "12,50", "freno_paso": freno,
            "freno": "no dice el precio", "que_me_haria_seguir": "ver el precio"}


class Embudo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.tmp.name, "panel")
        os.makedirs(self.d)
        pitch = os.path.join(self.d, "pitch.md")
        with open(pitch, "w", encoding="utf-8") as fh:
            fh.write("Un pitch")
        panel.iniciar(self.d, ejemplo("panel-compradores", "cliente.ejemplo.json"), pitch, n=10, semilla=3)
        self.camp = os.path.join(self.d, "campana.json")
        with open(self.camp, "w", encoding="utf-8") as fh:
            json.dump(CAMPANA, fh)
        embudo.iniciar(self.d, self.camp)

    def tearDown(self):
        self.tmp.cleanup()

    def _responder(self, filas):
        ed, _ = embudo.dir_embudo(self.d)
        for i, f in enumerate(filas, 1):
            cid = "C%03d" % i
            with open(os.path.join(ed, "respuestas", cid + ".json"), "w", encoding="utf-8") as fh:
                json.dump(_respuesta(cid, *f), fh)

    def test_una_campana_sin_textos_no_vale(self):
        with self.assertRaises(embudo.ErrorEmbudo):
            embudo.validar_campana({"anuncio": "x", "pagina": "", "seguimiento": "y"})

    def test_el_encargo_pregunta_en_condicional_y_no_inventa_precio(self):
        tandas = embudo.escribir_encargos(self.d)
        self.assertEqual(sum(map(len, tandas)), 10)
        with open(tandas[0][0][1], encoding="utf-8") as fh:
            texto = fh.read()
        self.assertIn("POR SEPARADO", texto)
        self.assertIn("El precio no se ha dicho", texto)
        self.assertIn('"A" / "B" / "ninguna"', texto)

    def test_solo_cuenta_el_cinco_y_el_cuatro_va_aparte(self):
        self._responder([(5, 5, 5, 4, 5)] * 2 + [(4, 4, 3, 2, 1)] * 3 + [(2, 2, 2, 1, 1)] * 5)
        r = embudo.recuento(self.d)
        reg = r["pasos"][1]
        self.assertEqual((reg["si"], reg["amplio"]), (2, 5))
        self.assertEqual(r["pasos"][3]["si"], 0)          # nadie puso un 5 en la llamada
        self.assertEqual(r["temperatura"], {"frio": 5, "templado": 3, "caliente": 2})
        self.assertEqual(r["precio_max"]["mediana"], 12.5)  # la coma es una coma decimal

    def test_una_respuesta_mal_formada_se_queda_fuera(self):
        self._responder([(5, 5, 5, 5, 5)] * 10)
        ed, _ = embudo.dir_embudo(self.d)
        with open(os.path.join(ed, "respuestas", "C001.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(_respuesta("C001", 5, 5, 5, 5, 5), clic=7), fh)
        self.assertEqual([x[0] for x in embudo.comprobar(self.d)], ["C001"])
        self.assertEqual(embudo.recuento(self.d)["respondieron"], 9)

    def test_no_se_pisan_respuestas_de_una_ronda(self):
        self._responder([(2, 2, 2, 2, 2)] * 10)
        with self.assertRaises(embudo.ErrorEmbudo):
            embudo.iniciar(self.d, self.camp)

    def test_las_cuentas_que_no_cuadran_se_dicen(self):
        self._responder([(5, 5, 5, 5, 5)] * 5 + [(1, 1, 1, 1, 1)] * 5)
        embudo.recuento(self.d)
        e = embudo.economia(self.d)
        self.assertIs(e["cuadra"], False)
        self.assertAlmostEqual(e["cpl_necesario"], 1.6)
        self.assertAlmostEqual(e["registros_al_cpl_objetivo"], 600)
        self.assertAlmostEqual(e["escenarios"][1]["pago"], 600 * 0.5 ** 3)
        self.assertIn("NO CUADRAN", embudo.economia_txt(e))


class Comparar(Embudo):
    def test_antes_y_despues_con_los_mismos_compradores(self):
        self._responder([(2, 2, 2, 2, 1)] * 10)
        embudo.recuento(self.d)
        pitch = os.path.join(self.d, "pitch.md")
        panel.iniciar(self.d, ejemplo("panel-compradores", "cliente.ejemplo.json"), pitch, n=10)   # hereda la semilla
        embudo.iniciar(self.d, self.camp)
        self._responder([(4, 3, 3, 2, 2)] * 9 + [(2, 2, 2, 2, 1)])
        embudo.recuento(self.d)
        c = embudo.comparar(self.d)
        self.assertEqual((c["antes"], c["despues"], c["n"]), ("R01", "R02", 10))
        clic, llamada = c["pasos"][0], c["pasos"][3]
        self.assertEqual((clic["suben"], clic["bajan"], clic["amplio_despues"]), (9, 0, 9))
        self.assertTrue(clic["se_nota"])
        self.assertFalse(llamada["se_nota"])               # nadie se movió en la llamada

    def test_la_prueba_de_los_signos(self):
        self.assertAlmostEqual(embudo._signos(5, 5), 1.0)
        self.assertLess(embudo._signos(15, 0), 0.001)
        self.assertGreater(embudo._signos(3, 1), 0.05)


class Informe(Embudo):
    def test_se_genera_con_un_caso_completo(self):
        rd, _, _, fichas = panel.cargar(self.d)
        for f in fichas:
            with open(os.path.join(rd, "respuestas", f["id"] + ".json"), "w", encoding="utf-8") as fh:
                json.dump({"id": f["id"], "intencion": 2, "motivo_codigo": "precio", "motivo": "no dice el precio",
                           "precio_demasiado_barato": 5, "precio_ganga": 12, "precio_caro": 30,
                           "precio_demasiado_caro": 50}, fh)
        panel.main(["--dir", self.d, "recuento"])
        self._responder([(3, 2, 2, 2, 1)] * 10)
        embudo.recuento(self.d)
        embudo.economia(self.d)
        datos = informe.reunir(self.d)
        self.assertEqual(datos["semaforo"]["color"], "rojo")
        self.assertEqual({s["clave"]: s["estado"] for s in datos["senales"]}["cuentas"], "falla")
        self.assertIsNotNone(datos["precio"]["suelo"])
        json.dumps(datos)                                   # todo lo que se junta se puede guardar
        for f in (informe.render_dashboard, informe.render_informe):
            pagina = f(datos)
            self.assertTrue(pagina.startswith("<!DOCTYPE html>"))
            self.assertNotIn("src=\"http", pagina)          # nada cargado de fuera

    def test_el_prompt_pregunta_antes_de_corregir(self):
        datos = {"meta": {"n": 20, "negocio": "X", "moneda": "€", "periodo": "al mes"},
                 "hallazgos": {"cambios": [{"titulo": "Enseñar un precio", "por_que": "No lo dice", "evidencia": "20 de 20",
                                            "tipo": "simulado", "pregunta": "¿Cuál es el precio?"}],
                               "avisos": [{"titulo": "a", "detalle": "b", "tipo": "dato", "instruccion": "Quita «únicos»."}]}}
        p = informe.prompt_correccion(datos)
        self.assertLess(p.index("¿Cuál es el precio?"), p.index("APLICA ESTOS CAMBIOS"))
        self.assertIn("No inventes precios", p)
        self.assertIn('"anuncio"', p)                      # devuelve la campaña en el formato de campana.json
        self.assertIn("Quita «únicos».", p)
        self.assertEqual(informe.prompt_correccion({"meta": datos["meta"], "hallazgos": {}}), "")

    def test_sin_panel_avisa(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(informe.ErrorInforme):
                informe.reunir(t)

    def test_los_numeros_se_escriben_como_aqui(self):
        self.assertEqual(informe._n(1500), "1.500")
        self.assertEqual(informe._n(14.5, 2), "14,50")


if __name__ == "__main__":
    unittest.main()
