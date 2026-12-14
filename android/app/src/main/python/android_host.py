"""Puente de funciones nativas entre el motor Python de Puerto Bravo y el host Android (Kotlin).

Cuando el juego corre en Android, Kotlin registra su objeto host mediante ``registrar(host)``.
En pruebas locales en Linux/Windows sin JVM, cualquier función no registrada usa un respaldo
seguro en memoria.
"""
import threading

_lock = threading.Lock()
_host = None
_stream_activo = None
_ultimo_texto = ""
_registro_voz = []


def registrar(host):
    """Registra el objeto puente de Kotlin (VozAndroid, MotorAudio, DecodificadorAudio, etc.)."""
    global _host
    with _lock:
        _host = host


def obtener():
    return _host


def hablar(texto, interrumpir=False):
    global _ultimo_texto
    texto = str(texto or "")
    _ultimo_texto = texto
    _registro_voz.append((texto, bool(interrumpir)))
    if len(_registro_voz) > 200:
        del _registro_voz[:100]
    h = _host
    if h is not None and hasattr(h, "hablar"):
        try:
            h.hablar(texto, bool(interrumpir))
        except Exception:
            pass


def callar():
    h = _host
    if h is not None and hasattr(h, "callar"):
        try:
            h.callar()
        except Exception:
            pass


def braille(texto):
    h = _host
    if h is not None and hasattr(h, "braille"):
        try:
            h.braille(str(texto or ""))
        except Exception:
            pass


def esta_hablando():
    h = _host
    if h is not None and hasattr(h, "estaHablando"):
        try:
            return bool(h.estaHablando())
        except Exception:
            return None
    return None


def ajustar_voz(velocidad, tono, volumen):
    h = _host
    if h is not None and hasattr(h, "ajustarVoz"):
        try:
            h.ajustarVoz(int(velocidad), int(tono), int(volumen))
        except Exception:
            pass


def vibrar(grave, agudo, ms):
    h = _host
    if h is not None and hasattr(h, "vibrar"):
        try:
            h.vibrar(float(grave), float(agudo), int(ms))
        except Exception:
            pass


def copiar_portapapeles(texto):
    h = _host
    if h is not None and hasattr(h, "copiarPortapapeles"):
        try:
            return bool(h.copiarPortapapeles(str(texto)))
        except Exception:
            return False
    return False


def leer_portapapeles():
    h = _host
    if h is not None and hasattr(h, "leerPortapapeles"):
        try:
            r = h.leerPortapapeles()
            return str(r) if r is not None else ""
        except Exception:
            return ""
    return ""


def abrir_externo(destino):
    h = _host
    if h is not None and hasattr(h, "abrirExterno"):
        try:
            return bool(h.abrirExterno(str(destino)))
        except Exception:
            return False
    return False


def pedir_texto_nativo(titulo, inicial="", maximo=120, secreto=False):
    h = _host
    if h is not None and hasattr(h, "pedirTextoNativo"):
        try:
            h.pedirTextoNativo(str(titulo), str(inicial or ""), int(maximo), bool(secreto))
            return True
        except Exception:
            return False
    return False


def solicitar_importar():
    h = _host
    if h is not None and hasattr(h, "solicitarImportar"):
        try:
            h.solicitarImportar()
            return True
        except Exception:
            return False
    return False


def solicitar_exportar(ruta, nombre):
    h = _host
    if h is not None and hasattr(h, "solicitarExportar"):
        try:
            h.solicitarExportar(str(ruta), str(nombre))
            return True
        except Exception:
            return False
    return False


def aplicar_ajustes_android(sensibilidad, orientacion):
    h = _host
    if h is not None and hasattr(h, "aplicarAjustesAndroid"):
        try:
            h.aplicarAjustesAndroid(int(sensibilidad), int(orientacion))
            return True
        except Exception:
            return False
    return False


def registrar_stream(stream):
    global _stream_activo
    with _lock:
        _stream_activo = stream
    h = _host
    if h is not None and hasattr(h, "iniciarAudio"):
        try:
            h.iniciarAudio(int(stream.samplerate), int(stream.channels), int(stream.blocksize or 1024))
        except Exception:
            pass


def quitar_stream(stream):
    global _stream_activo
    with _lock:
        if _stream_activo is stream:
            _stream_activo = None
    h = _host
    if h is not None and hasattr(h, "detenerAudio"):
        try:
            h.detenerAudio()
        except Exception:
            pass


def leer_audio_pcm16(frames):
    """Llamado desde el hilo de AudioTrack en Kotlin: obtiene un bloque mezclado en PCM16 estéreo."""
    s = _stream_activo
    if s is None:
        return b"\x00" * (int(frames) * 4)
    return s.leer_pcm16(int(frames))


def decodificar_audio(ruta, desde_seg=0.0, maximo_seg=-1.0):
    """Decodifica FLAC/OGG/MP3/WAV usando MediaExtractor + MediaCodec de Android.

    Devuelve (bytes_pcm16_le, samplerate, canales) o None si el host no dispone de decodificador.
    """
    h = _host
    if h is not None and hasattr(h, "decodificarAudio"):
        res = h.decodificarAudio(str(ruta), float(desde_seg), float(maximo_seg))
        if res is None:
            return None
        # En Chaquopy, byte[] de Java es un jarray con signo (-128..127); memoryview/int8 evita ValueError.
        crudos = res.getDatos()
        if isinstance(crudos, (bytes, bytearray)):
            datos = bytes(crudos)
        else:
            try:
                datos = memoryview(crudos).tobytes()
            except TypeError:
                import numpy as _np
                datos = _np.asarray(crudos, dtype=_np.int8).tobytes()
        return datos, int(res.getFrecuencia()), int(res.getCanales())
    return None


def info_audio(ruta):
    """Obtiene (samplerate, canales, duracion_seg) sin decodificar el archivo entero."""
    h = _host
    if h is not None and hasattr(h, "infoAudio"):
        res = h.infoAudio(str(ruta))
        if res is None:
            return None
        return int(res.getFrecuencia()), int(res.getCanales()), float(res.getDuracion())
    return None
