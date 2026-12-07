"""Comprobaciones del repositorio: cada skill tiene lo que dice tener."""
import json
import os
import re
import unittest

from _cargar import RAIZ

SKILLS = ["panel-evaluar", "panel-objeciones", "panel-compradores", "panel-precio", "panel-cfo",
          "panel-calibrar", "panel-veredicto", "panel-embudo", "panel-informe", "panel-analistas", "panel-producto"]


class Repo(unittest.TestCase):
    def test_cada_skill_tiene_cabecera(self):
        for s in SKILLS:
            with open(os.path.join(RAIZ, "skills", s, "SKILL.md"), encoding="utf-8") as fh:
                texto = fh.read()
            m = re.match(r"---\n(.*?)\n---\n", texto, re.S)
            self.assertIsNotNone(m, s)
            self.assertIn("name: %s\n" % s, m.group(1) + "\n")
            self.assertIn("description:", m.group(1))

    def test_no_hay_skills_sin_listar(self):
        self.assertEqual(sorted(os.listdir(os.path.join(RAIZ, "skills"))), sorted(SKILLS))

    def test_los_scripts_que_se_nombran_existen(self):
        for s in SKILLS:
            with open(os.path.join(RAIZ, "skills", s, "SKILL.md"), encoding="utf-8") as fh:
                texto = fh.read()
            for script in re.findall(r"\$\{CLAUDE_SKILL_DIR\}/([\w.]+)", texto):
                self.assertTrue(os.path.exists(os.path.join(RAIZ, "skills", s, script)), "%s/%s" % (s, script))

    def test_los_ejemplos_son_json_valido(self):
        for base, _, archivos in os.walk(os.path.join(RAIZ, "skills")):
            for a in archivos:
                if a.endswith(".json"):
                    with open(os.path.join(base, a), encoding="utf-8") as fh:
                        json.load(fh)

    def test_plugin(self):
        with open(os.path.join(RAIZ, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["name"], "panel-de-compradores")
        with open(os.path.join(RAIZ, ".claude-plugin", "marketplace.json"), encoding="utf-8") as fh:
            json.load(fh)

    def test_licencia_conserva_el_aviso_original(self):
        with open(os.path.join(RAIZ, "LICENSE"), encoding="utf-8") as fh:
            texto = fh.read()
        self.assertIn("Rubén Visol", texto)
        self.assertIn("Jake Schincariol", texto)
        self.assertIn("Permission is hereby granted", texto)

    def test_scripts_solo_libreria_estandar(self):
        permitidos = {"argparse", "statistics", "copy", "csv", "glob", "importlib", "json", "math", "os", "random", "re", "sys", "datetime", "html", "shutil", "subprocess", "concurrent", "time", "urllib"}
        for base, _, archivos in os.walk(os.path.join(RAIZ, "skills")):
            for a in archivos:
                if a.endswith(".py"):
                    with open(os.path.join(base, a), encoding="utf-8") as fh:
                        for mod in re.findall(r"^import ([\w.]+)", fh.read(), re.M):
                            self.assertIn(mod.split(".")[0], permitidos, "%s importa %s" % (a, mod))


if __name__ == "__main__":
    unittest.main()
