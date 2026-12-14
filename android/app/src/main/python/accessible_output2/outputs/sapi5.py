"""Salida de voz Android TextToSpeech compatible con la interfaz SAPI5 de juego/voz.py."""
import android_host
from .base import Output


class _EstadoTTS:
    @property
    def RunningState(self):
        h = android_host.esta_hablando()
        if h is None:
            return 1
        return 2 if h else 1


class _ObjetoTTS:
    def __init__(self):
        self.Status = _EstadoTTS()


class SAPI5(Output):
    name = "AndroidTTS"

    def __init__(self):
        self._vel = 0
        self._tono = 0
        self._vol = 100
        self.object = _ObjetoTTS()

    def is_active(self):
        return True

    def speak(self, text, interrupt=False):
        android_host.hablar(text, interrupt)

    def output(self, text, interrupt=False):
        android_host.hablar(text, interrupt)

    def braille(self, text):
        android_host.braille(text)

    def silence(self):
        android_host.callar()

    def callar(self):
        android_host.callar()

    def set_rate(self, value):
        self._vel = int(value)
        android_host.ajustar_voz(self._vel, self._tono, self._vol)

    def set_pitch(self, value):
        self._tono = int(value)
        android_host.ajustar_voz(self._vel, self._tono, self._vol)

    def set_volume(self, value):
        self._vol = int(value)
        android_host.ajustar_voz(self._vel, self._tono, self._vol)
