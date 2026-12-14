"""Puente de sounddevice para Android.

Conecta directamente el mezclador 3D de ``juego/audio.py`` (Mezclador.render) con el hilo nativo
``AudioTrack`` de Android para reproducir exactamente el mismo audio espacial, ITD, oclusión,
Doppler, radio, música de ambiente, voces y packs que en Windows.
"""
import threading
import numpy as np

import android_host


class WasapiSettings:
    def __init__(self, auto_convert=True, exclusive=False):
        self.auto_convert = auto_convert
        self.exclusive = exclusive


def query_hostapis():
    return [{"name": "Android AudioTrack", "default_output_device": 0, "devices": [0]}]


def query_devices(device=None):
    info = {
        "name": "Android Audio",
        "max_input_channels": 0,
        "max_output_channels": 2,
        "default_samplerate": 44100.0,
    }
    return info if device is not None else [info]


def _terminate():
    pass


def _initialize():
    pass


class OutputStream:
    def __init__(self, samplerate=44100, channels=2, dtype="float32", blocksize=2048,
                 callback=None, latency="low", device=None, extra_settings=None):
        self.samplerate = int(samplerate or 44100)
        self.channels = int(channels or 2)
        self.dtype = dtype
        self.blocksize = max(2048, int(blocksize or 2048))
        self._callback = callback
        self.latency = latency
        self.device = 0 if device is None else device
        self.active = False
        self._lock = threading.Lock()
        self._buf = np.zeros((self.blocksize, self.channels), dtype=np.float32)
        self._pcm = np.zeros((self.blocksize, self.channels), dtype="<i2")

    def start(self):
        self.active = True
        android_host.registrar_stream(self)

    def stop(self):
        self.active = False
        android_host.quitar_stream(self)

    def close(self):
        self.stop()

    def leer_pcm16(self, frames):
        """Invoca el callback del mezclador de Puerto Bravo y devuelve PCM16 estéreo little-endian."""
        n = max(1, int(frames))
        with self._lock:
            if not self.active or self._callback is None:
                return b"\x00" * (n * self.channels * 2)
            if self._buf.shape != (n, self.channels):
                self._buf = np.zeros((n, self.channels), dtype=np.float32)
                self._pcm = np.zeros((n, self.channels), dtype="<i2")
            else:
                self._buf.fill(0.0)
            try:
                self._callback(self._buf, n, None, None)
            except Exception:
                self._buf.fill(0.0)
            np.clip(self._buf, -1.0, 1.0, out=self._buf)
            np.multiply(self._buf, 32767.0, out=self._buf)
            np.copyto(self._pcm, self._buf, casting="unsafe")
            return self._pcm.tobytes()
