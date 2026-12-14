"""Puente de mandos Android (Bluetooth / USB) hacia la API pygame._sdl2.controller de juego/mando.py."""
import android_host

_iniciado = False
_mandos = {}  # device_index -> nombre


def init():
    global _iniciado
    _iniciado = True


def quit():
    global _iniciado
    _iniciado = False
    _mandos.clear()


def registrar_mando(indice, nombre):
    _mandos[int(indice)] = str(nombre or "Mando Android")


def quitar_mando(indice):
    _mandos.pop(int(indice), None)


def get_count():
    return len(_mandos)


def is_controller(indice):
    return int(indice) in _mandos


class Controller:
    def __init__(self, indice):
        idx = int(indice)
        if idx not in _mandos:
            raise ValueError(f"Mando no conectado: {idx}")
        self.id = idx
        self.name = _mandos[idx]

    def rumble(self, low_frequency, high_frequency, duration):
        android_host.vibrar(float(low_frequency), float(high_frequency), int(duration))
        return True

    def quit(self):
        pass
