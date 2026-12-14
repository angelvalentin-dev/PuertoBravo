"""Pruebas de integración del puente Android ejecutando el motor real de Puerto Bravo (juego/).

Usa exclusivamente los shims de Android (pygame, sounddevice, soundfile, accessible_output2)
colocando android/app/src/main/python al principio de sys.path, sin depender de pygame-ce ni
de ninguna API de Windows.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

RAIZ_ANDROID = Path(__file__).resolve().parents[1]
RAIZ_REPO = RAIZ_ANDROID.parent
SHIMS_PYTHON = str(RAIZ_ANDROID / "app" / "src" / "main" / "python")

# Asegurar que se cargan nuestros shims de Android antes que cualquier paquete del sistema
for mod_name in list(sys.modules):
    if mod_name in ("pygame", "sounddevice", "soundfile", "accessible_output2", "android_host", "puente_android") or \
       mod_name.startswith(("pygame.", "accessible_output2.")):
        del sys.modules[mod_name]

if SHIMS_PYTHON not in sys.path:
    sys.path.insert(0, SHIMS_PYTHON)
if str(RAIZ_REPO) not in sys.path:
    sys.path.insert(1, str(RAIZ_REPO))

import numpy as np  # noqa: E402
import pygame  # noqa: E402
import sounddevice  # noqa: E402
import soundfile  # noqa: E402
import puente_android  # noqa: E402


class _HostFalso:
    def __init__(self):
        self.hablados = []
        self.callado = 0
        self.brailles = []
        self.ajustes = []
        self.vibraciones = []
        self.abiertos = []
        self.portapapeles = ""
        self.audio_iniciado = None
        self.audio_detenido = False
        self.textos_pedidos = []

    def hablar(self, txt, intr):
        self.hablados.append((txt, bool(intr)))

    def callar(self):
        self.callado += 1

    def braille(self, txt):
        self.brailles.append(txt)

    def estaHablando(self):
        return False

    def ajustarVoz(self, v, t, vol):
        self.ajustes.append((v, t, vol))

    def vibrar(self, g, a, ms):
        self.vibraciones.append((g, a, ms))

    def copiarPortapapeles(self, txt):
        self.portapapeles = txt
        return True

    def leerPortapapeles(self):
        return self.portapapeles

    def abrirExterno(self, destino):
        self.abiertos.append(destino)
        return True

    def pedirTextoNativo(self, titulo, inicial, maximo, secreto):
        self.textos_pedidos.append((titulo, inicial, maximo, secreto))
        return True

    def iniciarAudio(self, sr, ch, blk):
        self.audio_iniciado = (sr, ch, blk)

    def detenerAudio(self):
        self.audio_detenido = True


def _preparar_data_temporal():
    tmp = tempfile.mkdtemp(prefix="pb_android_test_")
    data_dir = os.path.join(tmp, "data")
    os.makedirs(data_dir)
    for sub in ("datos", "mods", "idiomas", "docs"):
        os.symlink(str(RAIZ_REPO / "data" / sub), os.path.join(data_dir, sub))
    defecto = os.path.join(data_dir, "sonidos", "por_defecto")
    os.makedirs(defecto)
    shutil.copy2(str(RAIZ_REPO / "data" / "sonidos" / "por_defecto" / "_niveles.json"), os.path.join(defecto, "_niveles.json"))
    shutil.copy2(str(RAIZ_REPO / "data" / "sonidos" / "por_defecto" / "_version.txt"), os.path.join(defecto, "_version.txt"))
    sr = 44100
    t = np.linspace(0, 0.05, int(sr * 0.05), dtype=np.float32)
    onda = (0.35 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    for nombre in (
        "menu_mover", "menu_ok", "menu_atras", "menu_borde", "menu_ajuste", "dialogo",
        "notificacion", "error", "guardado", "baliza", "radar", "cruce", "llegada",
        "norte", "paso_acera0", "paso_acera1", "motor_coche", "disparo_pistola", "amb_ciudad", "claxon",
    ):
        soundfile.write(os.path.join(defecto, nombre + ".flac"), onda, sr)
    return tmp, data_dir


class TestShimsYMotorReal(unittest.TestCase):
    def test_soundfile_wav_lectura_escritura_y_seek(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "prueba.wav")
            sr = 44100
            datos = np.stack([
                np.linspace(-0.5, 0.5, sr // 10, dtype=np.float32),
                np.linspace(0.5, -0.5, sr // 10, dtype=np.float32),
            ], axis=1)
            soundfile.write(ruta, datos, sr)
            inf = soundfile.info(ruta)
            self.assertEqual(inf.samplerate, sr)
            self.assertEqual(inf.channels, 2)
            self.assertEqual(inf.frames, sr // 10)
            with soundfile.SoundFile(ruta) as f:
                f.seek(100)
                trozo = f.read(frames=200, dtype="float32", always_2d=True)
                self.assertEqual(trozo.shape, (200, 2))
                self.assertAlmostEqual(float(trozo[0, 0]), float(datos[100, 0]), places=3)

    def test_pygame_shim_y_portapapeles(self):
        self.assertTrue(pygame.__file__.startswith(SHIMS_PYTHON))
        self.assertTrue(sounddevice.__file__.startswith(SHIMS_PYTHON))
        self.assertTrue(soundfile.__file__.startswith(SHIMS_PYTHON))
        host = _HostFalso()
        puente_android.android_host.registrar(host)
        pygame.scrap.put_text("Puerto Bravo Android")
        self.assertEqual(host.portapapeles, "Puerto Bravo Android")
        self.assertEqual(pygame.scrap.get_text(), "Puerto Bravo Android")

    def test_decodificar_bytes_java_con_signo(self):
        import array

        class _ResJava:
            def getDatos(self):
                return array.array("b", [-128, -1, 0, 127, -2, 1])

            def getFrecuencia(self):
                return 44100

            def getCanales(self):
                return 1

        class _HostJava(_HostFalso):
            def decodificarAudio(self, ruta, desde, maximo):
                return _ResJava()

        puente_android.android_host.registrar(_HostJava())
        datos, sr, ch = puente_android.android_host.decodificar_audio("demo.flac")
        self.assertEqual(datos, b"\x80\xff\x00\x7f\xfe\x01")
        self.assertEqual(sr, 44100)
        self.assertEqual(ch, 1)

    def test_flujo_completo_motor_real(self):
        tmp, data_dir = _preparar_data_temporal()
        host = _HostFalso()
        puente = puente_android.PuentePuertoBravo()
        try:
            os.environ.pop("PUERTOBRAVO_IDIOMA", None)
            st = json.loads(puente.iniciar(data_dir, "es_ES", host, pruebas=False))
            self.assertTrue(st["activo"])
            self.assertEqual(st["idioma"], "es")
            self.assertIsNotNone(host.audio_iniciado)
            self.assertEqual(host.audio_iniciado[0], 44100)
            self.assertFalse(puente.app.mez.con_dispositivo)

            # Saltar asistente inicial si aparece
            if "Asistente" in st["titulo"]:
                idx_skip = next((i for i, m in enumerate(st["menus"]) if "Saltar" in m), 1)
                st = json.loads(puente.elegir_opcion_menu(idx_skip))

            self.assertEqual(st["contexto"], "menu")
            self.assertTrue(any("Nueva partida" in m for m in st["menus"]))

            # Probar navegación en menú y ayuda F1 con gestos táctiles
            st_sig = json.loads(puente.gesto("DERECHA"))
            self.assertEqual(st_sig["indice_menu"], 1)
            n_antes = len(host.hablados)
            puente.gesto("ARRIBA2")
            self.assertGreater(len(host.hablados), n_antes)

            # Volver a Nueva partida y entrar al juego real
            puente.gesto("IZQUIERDA")
            st = json.loads(puente.gesto("DOBLE"))  # Nueva partida -> personajes
            st = json.loads(puente.gesto("DOBLE"))  # Dani Roca -> género
            st = json.loads(puente.gesto("DOBLE"))  # Masculino -> escena intro
            self.assertEqual(st["contexto"], "dialogo")
            st = json.loads(puente.gesto("ABAJO2"))  # Saltar intro
            if st["contexto"] == "menu" and "tutorial" in st["titulo"].lower():
                st = json.loads(puente.elegir_opcion_menu(1))  # No, ya sé jugar
            if st["contexto"] == "dialogo":
                st = json.loads(puente.gesto("ABAJO2"))

            self.assertEqual(st["contexto"], "pie")
            self.assertIsNotNone(st["brujula"])

            # Caminar manteniendo pulsado y verificar movimiento real + audio 3D mezclado
            x0, y0 = puente.app.partida.j.x, puente.app.partida.j.y
            puente.gesto("MANTENER")
            for _ in range(20):
                puente.paso(0.05)
            puente.gesto("SOLTAR")
            x1, y1 = puente.app.partida.j.x, puente.app.partida.j.y
            self.assertGreater(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5, 0.5)

            pcm = puente_android.leer_audio_pcm16(1024)
            self.assertEqual(len(pcm), 4096)
            arr = np.frombuffer(pcm, dtype="<i2")
            self.assertGreater(int(np.max(np.abs(arr))), 0)

            # Radar, posición, móvil y guardado rápido
            puente.gesto("DERECHA2")
            puente.gesto("ABAJO")
            st_movil = json.loads(puente.tecla(pygame.K_m, 0, "m", True))
            puente.tecla(pygame.K_m, 0, "m", False)
            self.assertEqual(st_movil["contexto"], "menu")
            self.assertGreater(len(st_movil["menus"]), 10)
            st_vuelta = json.loads(puente.gesto("ABAJO2"))
            self.assertEqual(st_vuelta["contexto"], "pie")

            puente.tecla(pygame.K_F5, 0, "", True)
            puente.tecla(pygame.K_F5, 0, "", False)
            partidas = json.loads(puente.listar_partidas_json())
            self.assertGreaterEqual(len(partidas), 1)

            # Probar cuadro de texto nativo (EntradaTexto)
            from juego.menus import EntradaTexto
            recibido = []
            puente.app.abrir(EntradaTexto(puente.app, "Nombre de prueba", recibido.append, maximo=40))
            st_txt = json.loads(puente.estado_json())
            self.assertEqual(st_txt["contexto"], "texto")
            self.assertIsNotNone(st_txt["entrada_texto"])
            puente.aceptar_entrada_texto("PuertoBravoAndroid")
            self.assertEqual(recibido, ["PuertoBravoAndroid"])

            # Probar pérdida de foco -> abre menú de pausa automáticamente
            st_foco = json.loads(puente.foco(False))
            self.assertEqual(st_foco["contexto"], "menu")

            # Probar conexión de mando Android
            puente.mando_conectar(7, "Xbox Wireless Controller")
            puente.paso(0.032)
            self.assertTrue(puente.app.mando.conectado)
            puente.mando_desconectar(7)
            puente.paso(0.032)

            # Probar panel completo de acciones rápidas
            acciones = json.loads(puente.acciones_rapidas_json())
            self.assertGreaterEqual(len(acciones), 5)
            total_acciones = sum(len(c["acciones"]) for c in acciones)
            self.assertGreaterEqual(total_acciones, 45)

            # Probar manual local e importación de partida, mod, música y ZIP
            self.assertTrue(os.path.isfile(puente.ruta_manual()))
            f_save = os.path.join(tmp, "mi_partida.json")
            open(f_save, "w", encoding="utf-8").write('{"jugador": {"dinero": 100}}')
            self.assertIn("Partida importada", puente.importar_archivo(f_save, "mi_partida.json"))
            self.assertTrue(os.path.isfile(os.path.join(data_dir, "partidas", "mi_partida.json")))

            f_mod = os.path.join(tmp, "mi_mod.json")
            open(f_mod, "w", encoding="utf-8").write('{"nombre": "Mod de prueba", "lugares": []}')
            self.assertIn("Mod importado", puente.importar_archivo(f_mod, "mi_mod.json"))

            f_mp3 = os.path.join(tmp, "tema.mp3")
            open(f_mp3, "wb").write(b"ID3")
            self.assertIn("Mi música", puente.importar_archivo(f_mp3, "tema.mp3"))
            self.assertTrue(os.path.isfile(os.path.join(data_dir, "radio", "mi_musica", "tema.mp3")))

            f_zip = os.path.join(tmp, "malicioso.zip")
            with zipfile.ZipFile(f_zip, "w") as z:
                z.writestr("../escape.txt", "no")
            self.assertIn("rechazado", puente.importar_archivo(f_zip, "malicioso.zip"))
        finally:
            puente.cerrar()
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
