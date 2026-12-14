"""Salida accesible de voz y braille en Android compatible con accessible_output2."""
from .outputs.sapi5 import SAPI5


def get_output_classes():
    return [SAPI5]
