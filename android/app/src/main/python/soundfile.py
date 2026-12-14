"""Capa de compatibilidad de soundfile para Android.

- Archivos WAV (RIFF): lectura, escritura, búsqueda (seek) y metadatos ultrarrápidos en Python/numpy.
- Archivos FLAC, OGG, MP3, M4A y otros formatos: decodificación nativa mediante MediaExtractor y
  MediaCodec de Android (a través de ``android_host``).
"""
import io
import os
import struct
import wave
import numpy as np

import android_host


class _Info:
    def __init__(self, samplerate, channels, frames):
        self.samplerate = int(samplerate)
        self.channels = int(channels)
        self.frames = int(frames)
        self.duration = (self.frames / float(self.samplerate)) if self.samplerate > 0 else 0.0


def _ruta_de(archivo):
    if isinstance(archivo, (str, bytes, os.PathLike)):
        return os.fspath(archivo)
    return getattr(archivo, "name", None)


def _es_wav(archivo):
    if isinstance(archivo, (str, bytes, os.PathLike)):
        try:
            with open(archivo, "rb") as f:
                return f.read(4) == b"RIFF"
        except OSError:
            return False
    pos = archivo.tell()
    try:
        cab = archivo.read(4)
        return cab == b"RIFF"
    finally:
        archivo.seek(pos)


def _leer_wav_header(f):
    """Analiza cabeceras RIFF WAV soportando PCM 8/16/24/32 y IEEE float 32."""
    f.seek(0)
    cab = f.read(12)
    if len(cab) < 12 or cab[:4] != b"RIFF" or cab[8:12] != b"WAVE":
        raise ValueError("No es un archivo WAV válido")
    fmt_tag = 1
    canales = 1
    sr = 44100
    bits = 16
    data_offset = None
    data_size = 0
    while True:
        chunk = f.read(8)
        if len(chunk) < 8:
            break
        cid, csize = chunk[:4], struct.unpack("<I", chunk[4:8])[0]
        if cid == b"fmt ":
            fmt = f.read(csize)
            if len(fmt) >= 16:
                fmt_tag, canales, sr, _, _, bits = struct.unpack("<HHIIHH", fmt[:16])
                if fmt_tag == 0xFFFE and len(fmt) >= 26:
                    fmt_tag = struct.unpack("<H", fmt[24:26])[0]
        elif cid == b"data":
            data_offset = f.tell()
            data_size = csize
            break
        else:
            f.seek(csize, os.SEEK_CUR)
        if csize & 1:
            f.seek(1, os.SEEK_CUR)
    if data_offset is None:
        raise ValueError("WAV sin bloque de datos")
    bytes_muestra = max(1, bits // 8)
    frames = data_size // (bytes_muestra * max(1, canales))
    return fmt_tag, sr, canales, bits, data_offset, frames


def _decodificar_bytes_wav(crudos, fmt_tag, canales, bits, dtype):
    if not crudos:
        arr = np.zeros((0, canales), dtype=np.float32)
    elif fmt_tag == 3 and bits == 32:
        arr = np.frombuffer(crudos, dtype="<f4").reshape(-1, canales).copy()
    elif bits == 16:
        arr = np.frombuffer(crudos, dtype="<i2").reshape(-1, canales).astype(np.float32) / 32768.0
    elif bits == 8:
        arr = (np.frombuffer(crudos, dtype=np.uint8).reshape(-1, canales).astype(np.float32) - 128.0) / 128.0
    elif bits == 24:
        raw = np.frombuffer(crudos, dtype=np.uint8).reshape(-1, 3)
        ext = np.zeros((len(raw), 4), dtype=np.uint8)
        ext[:, 1:4] = raw
        arr = (ext.view("<i4").reshape(-1, canales).astype(np.float32)) / 2147483648.0
    elif bits == 32:
        arr = np.frombuffer(crudos, dtype="<i4").reshape(-1, canales).astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Formato WAV no soportado: tag={fmt_tag} bits={bits}")
    if dtype == "int16":
        return np.clip(arr * 32767.0, -32768, 32767).astype(np.int16)
    return arr.astype(np.float32, copy=False)


def _escribir_wav_stream(f, datos, samplerate):
    arr = np.asarray(datos)
    if arr.ndim == 1:
        canales = 1
    else:
        canales = arr.shape[1]
    if arr.dtype != np.int16:
        arr = np.clip(arr, -1.0, 1.0)
        pcm = (arr * 32767.0).astype("<i2")
    else:
        pcm = arr.astype("<i2", copy=False)
    crudos = pcm.tobytes()
    with wave.open(f, "wb") as w:
        w.setnchannels(canales)
        w.setsampwidth(2)
        w.setframerate(int(samplerate))
        w.writeframes(crudos)


def info(archivo):
    if _es_wav(archivo):
        if isinstance(archivo, (str, bytes, os.PathLike)):
            with open(archivo, "rb") as f:
                _, sr, canales, _, _, frames = _leer_wav_header(f)
        else:
            pos = archivo.tell()
            try:
                _, sr, canales, _, _, frames = _leer_wav_header(archivo)
            finally:
                archivo.seek(pos)
        return _Info(sr, canales, frames)
    ruta = _ruta_de(archivo)
    if ruta:
        res = android_host.info_audio(ruta)
        if res is not None:
            sr, canales, dur = res
            return _Info(sr, canales, int(round(dur * sr)))
    raise RuntimeError(f"No se puede consultar la información de audio: {ruta or archivo}")


class SoundFile:
    def __init__(self, file, mode="r", samplerate=None, channels=None, subtype=None, format=None):
        self._propio = isinstance(file, (str, bytes, os.PathLike))
        self._ruta = _ruta_de(file)
        self._mode = mode
        self._pos = 0
        self._wav = None
        self._f = None
        self._es_escritura = "w" in mode or "+" in mode
        if self._es_escritura:
            self._f = open(file, "wb") if self._propio else file
            self.samplerate = int(samplerate or 44100)
            self.channels = int(channels or 1)
            self.frames = 0
            self._chunks = []
            return
        if _es_wav(file):
            self._f = open(file, "rb") if self._propio else file
            fmt_tag, sr, canales, bits, data_offset, frames = _leer_wav_header(self._f)
            self._wav = (fmt_tag, sr, canales, bits, data_offset, frames)
            self.samplerate = sr
            self.channels = canales
            self.frames = frames
        else:
            res = android_host.info_audio(self._ruta) if self._ruta else None
            if res is not None:
                sr, canales, dur = res
                self.samplerate = sr
                self.channels = canales
                self.frames = int(round(dur * sr))
            else:
                self.samplerate = 44100
                self.channels = 1
                self.frames = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def seek(self, frame):
        self._pos = max(0, int(frame))
        return self._pos

    def read(self, frames=-1, dtype="float32", always_2d=False):
        if self._wav is not None:
            fmt_tag, sr, canales, bits, data_offset, total = self._wav
            inicio = min(self._pos, total)
            disponibles = max(0, total - inicio)
            pedir = disponibles if frames is None or frames < 0 else min(disponibles, int(frames))
            bytes_frame = max(1, bits // 8) * canales
            self._f.seek(data_offset + inicio * bytes_frame)
            crudos = self._f.read(pedir * bytes_frame)
            self._pos = inicio + pedir
            arr = _decodificar_bytes_wav(crudos, fmt_tag, canales, bits, dtype)
        else:
            desde_seg = self._pos / float(self.samplerate) if self.samplerate > 0 else 0.0
            maximo_seg = (frames / float(self.samplerate)) if (frames is not None and frames > 0 and self.samplerate > 0) else -1.0
            res = android_host.decodificar_audio(self._ruta, desde_seg, maximo_seg) if self._ruta else None
            if res is None:
                raise RuntimeError(f"No se pudo decodificar el archivo de audio: {self._ruta}")
            crudos, sr, canales = res
            self.samplerate = sr
            self.channels = canales
            pcm = np.frombuffer(crudos, dtype="<i2")
            if canales > 1:
                n = (len(pcm) // canales) * canales
                pcm = pcm[:n].reshape(-1, canales)
            else:
                pcm = pcm.reshape(-1, 1)
            if frames is not None and frames >= 0:
                pcm = pcm[:int(frames)]
            self._pos += len(pcm)
            if dtype == "int16":
                arr = pcm.astype(np.int16, copy=True)
            else:
                arr = pcm.astype(np.float32) / 32768.0
        if not always_2d and arr.ndim == 2 and arr.shape[1] == 1:
            return arr[:, 0]
        return arr

    def write(self, data):
        arr = np.asarray(data)
        self._chunks.append(arr)
        self.frames += len(arr)

    def close(self):
        if self._es_escritura and self._f is not None:
            if self._chunks:
                todo = np.concatenate(self._chunks, axis=0) if len(self._chunks) > 1 else self._chunks[0]
                _escribir_wav_stream(self._f, todo, self.samplerate)
            self._chunks = []
        if self._propio and self._f is not None:
            try:
                self._f.close()
            except OSError:
                pass
        self._f = None


def read(file, frames=-1, start=0, dtype="float32", always_2d=False):
    with SoundFile(file, "r") as f:
        if start:
            f.seek(start)
        return f.read(frames=frames, dtype=dtype, always_2d=always_2d), f.samplerate


def write(file, data, samplerate, subtype=None, format=None):
    if isinstance(file, (str, bytes, os.PathLike)):
        with open(file, "wb") as f:
            _escribir_wav_stream(f, data, samplerate)
    else:
        _escribir_wav_stream(file, data, samplerate)
