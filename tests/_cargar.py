"""Carga un script de skills/ como módulo, sin instalar nada."""
import importlib.util
import os

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cargar(skill, archivo):
    ruta = os.path.join(RAIZ, "skills", skill, archivo)
    spec = importlib.util.spec_from_file_location(archivo[:-3] + "_" + skill.replace("-", "_"), ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ejemplo(skill, archivo):
    return os.path.join(RAIZ, "skills", skill, archivo)
