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
from unittest.mock import patch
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
        self.importaciones_pedidas = 0
        self.exportaciones_pedidas = []
        self.ajustes_android = []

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

    def solicitarImportar(self):
        self.importaciones_pedidas += 1
        return True

    def solicitarExportar(self, ruta, nombre):
        self.exportaciones_pedidas.append((ruta, nombre))
        return True

    def aplicarAjustesAndroid(self, sensibilidad, orientacion):
        self.ajustes_android.append((sensibilidad, orientacion))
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
        shutil.copytree(RAIZ_REPO / "data" / sub, os.path.join(data_dir, sub))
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
    @classmethod
    def setUpClass(cls):
        cls._tmp_dir, cls._data_dir = _preparar_data_temporal()
        # Aísla también el inventario de mods que se crea al abrir una partida real.
        entorno = patch.dict(os.environ, PUERTOBRAVO_DATA=cls._data_dir, PUERTOBRAVO_IDIOMA="es")
        entorno.start()
        cls.addClassCleanup(entorno.stop)
        programa = patch("juego.actualizador.carpeta_programa", return_value=cls._tmp_dir)
        programa.start()
        cls.addClassCleanup(programa.stop)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._tmp_dir, ignore_errors=True)

    def _limpiar_estado_temporal(self):
        for sub in ("config", "partidas", "mods", os.path.join("radio", "mi_musica")):
            ruta = os.path.join(self._data_dir, sub)
            if os.path.isdir(ruta) and not os.path.islink(ruta):
                shutil.rmtree(ruta, ignore_errors=True)
            if not os.path.islink(ruta):
                os.makedirs(ruta, exist_ok=True)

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
        self._limpiar_estado_temporal()
        tmp, data_dir = self._tmp_dir, self._data_dir
        host = _HostFalso()
        puente = puente_android.PuentePuertoBravo()
        try:
            os.environ["PUERTOBRAVO_IDIOMA"] = "es"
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
            from juego import menus_partidas
            ocupadas = [n for n in menus_partidas.NUMERADAS if not menus_partidas.ranura_libre(n)]
            self.assertEqual(len(ocupadas), 2)
            nueva = next(n for n in ocupadas if n != "1")
            self.assertEqual(menus_partidas.leer_ranura(nueva)["jugador"]["dinero"], 100)
            anterior = menus_partidas.leer_ranura("1")
            self.assertIn("Partida importada", puente.importar_archivo(f_save, "partida_1.json"))
            self.assertEqual(menus_partidas.leer_ranura("1"), anterior)
            Path(f_save).write_bytes(b"")
            self.assertIn("No se pudo importar", puente.importar_archivo(f_save, "partida_4.pbs"))
            Path(f_save).write_text('{"version":99999,"jugador":{"dinero":100}}', encoding="utf-8")
            self.assertIn("No se pudo importar", puente.importar_archivo(f_save, "partida_4.json"))
            self.assertTrue(menus_partidas.ranura_libre("4"))
            with patch.object(menus_partidas, "ranura_libre", return_value=False):
                self.assertIn("No hay ranuras", puente.importar_archivo(partidas[0]["ruta"], "partida_1.json"))
            self.assertEqual(menus_partidas.leer_ranura("1"), anterior)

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
            with zipfile.ZipFile(f_zip, "w") as z:
                z.writestr("data/config/intruso.json", "{}")
            self.assertIn("rechazado", puente.importar_archivo(f_zip, "malicioso.zip"))
            self.assertFalse(os.path.exists(os.path.join(data_dir, "config", "intruso.json")))
        finally:
            puente.cerrar()

    def _arrancar_en_partida(self):
        self._limpiar_estado_temporal()
        tmp, data_dir = self._tmp_dir, self._data_dir
        host = _HostFalso()
        puente = puente_android.PuentePuertoBravo()
        os.environ["PUERTOBRAVO_IDIOMA"] = "es"
        st = json.loads(puente.iniciar(data_dir, "es_ES", host, pruebas=False))
        if "Asistente" in st["titulo"]:
            idx_skip = next((i for i, m in enumerate(st["menus"]) if "Saltar" in m), 1)
            st = json.loads(puente.elegir_opcion_menu(idx_skip))
        idx_nueva = next(i for i, m in enumerate(st["menus"]) if "Nueva partida" in m)
        puente.elegir_opcion_menu(idx_nueva)
        puente.gesto("DOBLE")  # personaje
        puente.gesto("DOBLE")  # género
        st = json.loads(puente.gesto("ABAJO2"))  # saltar intro
        if st["contexto"] == "menu" and "tutorial" in st["titulo"].lower():
            st = json.loads(puente.elegir_opcion_menu(1))
        if st["contexto"] == "dialogo":
            st = json.loads(puente.gesto("ABAJO2"))
        return tmp, data_dir, host, puente, st

    def test_menus_integrados_ayudas_opciones_y_gestos_personalizables(self):
        tmp, data_dir, host, puente, st = self._arrancar_en_partida()
        try:
            self.assertEqual(st["contexto"], "pie")

            # 1) Toque con 3 dedos abre el menú integrado Acciones dentro del motor hablado
            st_acc = json.loads(puente.gesto("TOQUE3"))
            self.assertEqual(st_acc["contexto"], "menu")
            self.assertEqual(st_acc["titulo"], "Acciones de Puerto Bravo")
            self.assertTrue(any("Ayudas" in m for m in st_acc["menus"]))
            self.assertTrue(any("Teclado virtual" in m for m in st_acc["menus"]))
            self.assertTrue(any("Herramientas" in m for m in st_acc["menus"]))

            # Volver a pie con 2 dedos abajo
            st_pie = json.loads(puente.gesto("ABAJO2"))
            self.assertEqual(st_pie["contexto"], "pie")

            # 2) 3 dedos arriba abre el menú integrado de Ayudas y asistencias
            st_ayu = json.loads(puente.gesto("ARRIBA3"))
            self.assertEqual(st_ayu["contexto"], "menu")
            self.assertEqual(st_ayu["titulo"], "Ayudas y asistencias")
            n_voz = len(host.hablados)
            st_guia = json.loads(puente.elegir_opcion_menu(0))  # Escuchar guía táctil
            self.assertEqual(st_guia["contexto"], "pie")
            ultimo_hablado = host.hablados[-1][0].lower()
            self.assertGreater(len(host.hablados), n_voz)
            self.assertIn("desliza", ultimo_hablado)

            # 3) Verificar sección de Controles táctiles integrada dentro de Opciones del juego
            puente.gesto("ABAJO2")  # Menú de pausa
            st_pausa = json.loads(puente.estado_json())
            idx_op = next(i for i, m in enumerate(st_pausa["menus"]) if m.startswith("Opciones"))
            st_op = json.loads(puente.elegir_opcion_menu(idx_op))
            self.assertTrue(any("Android" in m for m in st_op["menus"]))

            # Entrar a Controles táctiles -> Personalizar gestos
            idx_and = next(i for i, m in enumerate(st_op["menus"]) if "Android" in m)
            st_herr = json.loads(puente.elegir_opcion_menu(idx_and))
            idx_pers = next(i for i, m in enumerate(st_herr["menus"]) if "Personalizar gestos" in m)
            st_gest = json.loads(puente.elegir_opcion_menu(idx_pers))
            self.assertEqual(st_gest["titulo"], "Personalizar gestos")

            # Proteger que no se pueda quitar el único gesto de Acciones (TOQUE3)
            st_sel = json.loads(puente.elegir_opcion_menu(0))  # TOQUE3
            idx_estado = next(i for i, m in enumerate(st_sel["menus"]) if m.startswith("Estado del personaje"))
            puente.elegir_opcion_menu(idx_estado)
            self.assertIn("acciones", puente._ajustes["gestos"].values())
            puente.gesto("ABAJO2")  # cerrar submenú TOQUE3

            # Reasignar IZQUIERDA3 a Guardar rápido y comprobar persistencia en android_tactil.json
            idx_izq3 = next(i for i, m in enumerate(st_gest["menus"]) if "Tres dedos a la izquierda" in m)
            st_sel3 = json.loads(puente.elegir_opcion_menu(idx_izq3))
            idx_save = next(i for i, m in enumerate(st_sel3["menus"]) if m.startswith("Guardado rápido"))
            puente.elegir_opcion_menu(idx_save)
            self.assertEqual(puente._ajustes["gestos"]["IZQUIERDA3"], "guardar_rapido")
            ruta_cfg = os.path.join(data_dir, "config", "android_tactil.json")
            self.assertTrue(os.path.isfile(ruta_cfg))
            with open(ruta_cfg, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["gestos"]["IZQUIERDA3"], "guardar_rapido")

            # Restablecer gestos de serie
            st_gest2 = json.loads(puente.estado_json())
            idx_rest = next(i for i, m in enumerate(st_gest2["menus"]) if "Restablecer" in m)
            puente.elegir_opcion_menu(idx_rest)
            self.assertEqual(puente._ajustes["gestos"]["IZQUIERDA3"], "extra_izq")

            # 4) Exportar partida desde el menú hablado integrado (sin AlertDialog)
            puente.gesto("ABAJO2")  # volver a Herramientas de Android
            puente.gesto("ABAJO2")  # volver a Opciones
            puente.gesto("ABAJO2")  # volver a Pausa
            puente.gesto("ABAJO2")  # volver a pie
            puente.tecla(pygame.K_F5, 0, "", True)
            puente.tecla(pygame.K_F5, 0, "", False)
            st_acc2 = json.loads(puente.gesto("TOQUE3"))
            idx_h2 = next(i for i, m in enumerate(st_acc2["menus"]) if "Herramientas" in m)
            st_herr2 = json.loads(puente.elegir_opcion_menu(idx_h2))
            idx_exp = next(i for i, m in enumerate(st_herr2["menus"]) if "Exportar" in m)
            st_exp = json.loads(puente.elegir_opcion_menu(idx_exp))
            self.assertEqual(st_exp["titulo"], "Exportar partida")
            puente.elegir_opcion_menu(0)
            self.assertEqual(len(host.exportaciones_pedidas), 1)
        finally:
            puente.cerrar()

    def test_conduccion_niveles_pedal_asistida_y_libre(self):
        tmp, data_dir, host, puente, st = self._arrancar_en_partida()
        try:
            p = puente.app.partida
            p.app.cfg["conduccion"] = "asistida"
            p.app.cfg["piloto_gps"] = False
            # Colocar un coche real junto al jugador en un cruce de la calle y subir como un jugador real
            from juego import mundo as M
            p.app.cfg["motor_al_subir"] = True
            via_x = round(p.j.x / M.B) * M.B
            via_y = round(p.j.y / M.B) * M.B
            p.j.x, p.j.y = float(via_x), float(via_y)
            v = p.crear_vehiculo("utilitario", float(via_x), float(via_y), 0, ia=None)
            v.puente = False
            v.mio = True
            puente.tecla(pygame.K_f, 0, "f", True)
            puente.tecla(pygame.K_f, 0, "f", False)
            puente.paso(0.05)
            self.assertIs(p.j.veh, v)
            self.assertTrue(any("Controles táctiles" in txt for txt, _ in host.hablados[-4:]))

            # Modo niveles por defecto: subir a nivel 2 y mantener velocidad estable
            st2 = json.loads(puente.gesto("ARRIBA"))
            self.assertEqual(st2["nivel_coche"], 1)
            st2 = json.loads(puente.gesto("ARRIBA"))
            self.assertEqual(st2["nivel_coche"], 2)
            for _ in range(30):
                puente.paso(0.05)
            self.assertGreater(v.vel, 3.0)

            # En asistida: deslizar derecha pone intermitente y ARRASTRE NO lo quita por accidente
            puente.gesto("DERECHA")
            self.assertEqual(v.giro, 1)
            puente.gesto("ARRASTRE", 85.0)
            self.assertEqual(v.giro, 1)

            # Un toque acciona freno de mano y detiene el vehículo
            st_freno = json.loads(puente.gesto("TOCAR"))
            self.assertEqual(st_freno["nivel_coche"], 0)
            for _ in range(35):
                puente.paso(0.05)
            self.assertLess(abs(v.vel), 0.5)

            # Estando parado en nivel 0, deslizar abajo mete marcha atrás
            st_rev = json.loads(puente.gesto("ABAJO"))
            self.assertEqual(st_rev["nivel_coche"], -1)
            for _ in range(25):
                puente.paso(0.05)
            self.assertLess(v.vel, -0.5)
            puente.gesto("TOCAR")
            for _ in range(30):
                puente.paso(0.05)

            # Cambiar a modo pedal manteniendo pulsado
            puente.configurar_tactil(modo_conduccion_tactil="pedal")
            puente.gesto("MANTENER")
            for _ in range(15):
                puente.paso(0.05)
            self.assertGreater(v.vel, 1.5)
            puente.gesto("SOLTAR")
            self.assertNotIn(pygame.K_UP, puente.app.teclas)

            # Conducción libre: giro por pasos limpios (30°) y arrastre continuo
            p.app.cfg["conduccion"] = "libre"
            v.rumbo = 90.0
            puente.gesto("DERECHA")
            self.assertAlmostEqual(v.rumbo, 120.0, places=1)
            puente.gesto("ARRASTRE", 40.0)
            self.assertAlmostEqual(v.rumbo, 138.0, places=1)
        finally:
            puente.cerrar()

    def test_pie_seguro_sin_ataque_accidental_texto_y_mapa(self):
        tmp, data_dir, host, puente, st = self._arrancar_en_partida()
        try:
            p = puente.app.partida
            # Un toque quieto a pie calla la voz y nunca dispara ni golpea
            callado_antes = host.callado
            ataco = []
            orig_atacar = p.atacar
            p.atacar = lambda *a, **kw: (ataco.append(True), orig_atacar(*a, **kw))
            puente.gesto("TOCAR")
            self.assertEqual(ataco, [])
            self.assertGreater(host.callado, callado_antes)

            # Tres dedos a la derecha sí ejecuta el ataque intencionado
            puente.gesto("DERECHA3")
            self.assertEqual(len(ataco), 1)

            # Modo brújula con caminar automático: deslizar derecha camina al este y tocar detiene
            p.app.cfg["movimiento"] = "brujula"
            puente.configurar_tactil(marcha_auto=True)
            x0 = p.j.x
            puente.gesto("DERECHA")
            for _ in range(15):
                puente.paso(0.05)
            self.assertGreater(p.j.x, x0 + 0.3)
            puente.gesto("TOCAR")
            self.assertFalse(puente._caminando_tactil)

            # EntradaTexto: deslizar abajo abre propuestas habladas integradas (sin teclado Android)
            from juego.menus import EntradaTexto
            recibido = []
            puente.app.abrir(EntradaTexto(puente.app, "Nombre", recibido.append, maximo=30, propuestas=["Alfa", "Beta"]))
            self.assertEqual(len(host.textos_pedidos), 0)
            st_prop = json.loads(puente.gesto("ABAJO"))
            self.assertEqual(st_prop["contexto"], "menu")
            self.assertIn("Propuestas", st_prop["titulo"])
            puente.gesto("DERECHA")  # Beta
            puente.gesto("DOBLE")
            self.assertEqual(recibido, ["Beta"])
            self.assertEqual(len(host.textos_pedidos), 0)

            # Doble toque explícito en EntradaTexto sí pide el teclado nativo de Android
            puente.app.abrir(EntradaTexto(puente.app, "Libre", recibido.append, maximo=30))
            puente.gesto("DOBLE")
            self.assertEqual(len(host.textos_pedidos), 1)
            puente.cancelar_entrada_texto()

            # Explorador de mapa (F9): gestos direccionales, distancia y marcar en GPS
            puente.tecla(pygame.K_F9, 0, "", True)
            puente.tecla(pygame.K_F9, 0, "", False)
            st_mapa = json.loads(puente.estado_json())
            self.assertEqual(st_mapa["contexto"], "mapa")
            puente.gesto("ARRIBA")
            puente.gesto("ARRIBA2")  # distancia
            st_gps = json.loads(puente.gesto("DOBLE"))  # marcar GPS y salir
            self.assertEqual(st_gps["contexto"], "pie")
            self.assertIsNotNone(p.gps)
        finally:
            puente.cerrar()

    def test_audio_instalado_gestos_y_foco(self):
        import android_menus
        tmp, data_dir, host, puente, _ = self._arrancar_en_partida()
        origen = Path(data_dir, "sonidos/por_defecto/claxon.flac")
        archivo = Path(tmp, "prueba.zip")
        try:
            with zipfile.ZipFile(archivo, "w") as z:
                z.write(origen, "data/sonidos/prueba/claxon.flac")
                z.writestr("data/sonidos/prueba/menu_ok.flac", b"corrupto")
                z.write(origen, "data/voces/historia_principal_es/prueba.flac")
            self.assertIn("Voces importadas", puente.importar_archivo(str(archivo), archivo.name))
            puente.gesto("ABAJO2")
            android_menus.abrir_audio(puente)
            puente.gesto("DOBLE")
            puente.gesto("ABAJO")
            self.assertEqual(puente.app.cfg["pack_sonidos"], "")
            puente.gesto("DOBLE")
            self.assertEqual(puente.app.cfg["pack_sonidos"], "prueba")
            self.assertGreater(len(puente.app.mez.sonidos["menu_ok"]), 8)
            puente.gesto("ARRIBA")
            puente.gesto("DOBLE")
            self.assertEqual(puente.app.cfg["pack_sonidos"], "")
            puente.gesto("ABAJO2")
            for _ in range(3):
                puente.gesto("ABAJO")
            puente.gesto("DERECHA2")
            self.assertEqual(puente.app.cfg["voces_idioma"], "es")
            self.assertTrue(puente.app.cfg["voces_grabadas"])
            puente.mando_conectar(27, "Mando USB")
            puente.paso(0.03)
            puente.mando_eje(0, 1.0)
            puente.paso(0.03)
            self.assertIn(1.0, puente.app.mando.ejes.values())
            puente.foco(False)
            self.assertFalse(any(puente.app.mando.ejes.values()))
            puente.mando_desconectar(27)
            puente.paso(0.03)
        finally:
            puente.cerrar()
            shutil.rmtree(Path(data_dir, "sonidos/prueba"), ignore_errors=True)
            shutil.rmtree(Path(data_dir, "voces/historia_principal_es"), ignore_errors=True)

    def test_opciones_ajustables_pack_sonidos_y_audio_fluido(self):
        tmp, data_dir, host, puente, st = self._arrancar_en_partida()
        pack_dir = os.path.join(data_dir, "sonidos", "realista_prueba")
        try:
            # 1) Audio configurado holgado, bloque >= 2048 y límite reducido para evitar trabones
            from juego import audio as mod_audio
            self.assertTrue(puente.app.mez.holgado)
            self.assertEqual(puente.app.mez.limites, mod_audio.LIMITES["reducido"])
            self.assertGreaterEqual(puente.app.mez.stream.blocksize, 2048)

            # 2) Desde Pausa (menú), Acciones solo muestra categorías válidas para menú
            puente.gesto("ABAJO2")  # Pausa
            st_acc_menu = json.loads(puente.gesto("TOQUE3"))
            self.assertEqual(st_acc_menu["titulo"], "Acciones de Puerto Bravo")
            self.assertTrue(any("Acciones del menú" in m for m in st_acc_menu["menus"]))
            self.assertFalse(any("Orientarse y escáner" in m for m in st_acc_menu["menus"]))
            puente.gesto("ABAJO2")  # volver a Pausa

            # 3) Entrar en Opciones -> Sonido y música: textos adaptados a Android (sin flechas)
            st_pausa = json.loads(puente.estado_json())
            idx_op = next(i for i, m in enumerate(st_pausa["menus"]) if m.startswith("Opciones"))
            st_op = json.loads(puente.elegir_opcion_menu(idx_op))
            idx_son = next(i for i, m in enumerate(st_op["menus"]) if "Sonido" in m)
            n_antes = len(host.hablados)
            st_son = json.loads(puente.elegir_opcion_menu(idx_son))
            intro_son = " ".join(txt for txt, _ in host.hablados[n_antes:]).lower()
            self.assertNotIn("flechas izquierda y derecha", intro_son)
            self.assertIn("doble toque", intro_son)

            # 4) Cambiar Volumen general con doble toque y con 2 dedos izquierda/derecha
            vol0 = puente.app.cfg["vol_maestro"]
            puente.gesto("DOBLE")
            self.assertNotEqual(puente.app.cfg["vol_maestro"], vol0)
            puente.gesto("IZQUIERDA2")
            self.assertAlmostEqual(puente.app.cfg["vol_maestro"], vol0, places=2)

            # 5) Pack de sonidos sin packs instalados: el aviso NO se corta con leer() y menciona Android
            idx_pack = next(i for i, m in enumerate(st_son["menus"]) if m.startswith("Pack de sonidos"))
            puente.app.pila[-1].i = idx_pack
            n_antes_p = len(host.hablados)
            puente.gesto("DOBLE")
            avisos_pack = " ".join(txt for txt, _ in host.hablados[n_antes_p:]).lower()
            self.assertIn("componentes", avisos_pack)

            # 6) Con un pack instalado en data/sonidos/, cambiar con doble toque y 2 dedos funciona
            #    y la recarga usa carga diferida (_BancoDiferido) sin bloquear la interfaz
            os.makedirs(pack_dir, exist_ok=True)
            shutil.copy2(
                os.path.join(data_dir, "sonidos", "por_defecto", "claxon.flac"),
                os.path.join(pack_dir, "claxon.flac"),
            )
            puente.gesto("DOBLE")
            self.assertEqual(puente.app.cfg["pack_sonidos"], "realista_prueba")
            info_pack = puente.app.recargar_sonidos()
            self.assertEqual(info_pack["pack"], "realista_prueba")
            self.assertEqual(info_pack["del_pack"], 1)
            self.assertIsInstance(puente.app.mez.sonidos, puente_android._BancoDiferido)
            self.assertIn("claxon", puente.app.mez.sonidos)
            self.assertGreater(len(puente.app.mez.sonidos["claxon"]), 8)
            puente.gesto("IZQUIERDA2")
            self.assertEqual(puente.app.cfg["pack_sonidos"], "")
        finally:
            puente.cerrar()
            shutil.rmtree(pack_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
