"""Puente completo entre la aplicación Android (Kotlin) y el motor real de Puerto Bravo (juego/).

Arranca ``juego.app.App`` intacto con todos sus subsistemas, mapas, misiones, idiomas, mods,
radio, música de ambiente, multijugador, opciones y mezclador 3D, añadiendo:
- arranque rápido con carga progresiva de sonidos en segundo plano sin perder ninguno;
- traducción de gestos táctiles, teclado físico y mando Bluetooth/USB;
- panel categorizado de acciones rápidas con todas las teclas de la versión de Windows;
- integración nativa con cuadro de texto Android, portapapeles, vibración, manuales HTML e
  importación/exportación de partidas, mods y música.
"""
import json
import math
import os
import shutil
import threading
import time
import zipfile

import android_host
import pygame

# Sonidos prioritarios que se cargan de inmediato al abrir para que el menú responda al instante.
_PRIORITARIOS = frozenset((
    "menu_mover", "menu_ok", "menu_atras", "menu_borde", "menu_ajuste", "dialogo",
    "notificacion", "error", "guardado", "baliza", "radar", "cruce", "llegada", "norte",
    "paso_acera0", "paso_acera1", "paso_tierra0", "paso_tierra1", "puerta_abrir",
    "motor_coche", "claxon", "disparo_pistola", "amb_ciudad", "semaforo_verde", "semaforo_rojo",
))

_RUMBOS = ("norte", "noreste", "este", "sureste", "sur", "suroeste", "oeste", "noroeste")


class _BancoDiferido(dict):
    """Diccionario de sonidos que decodifica al vuelo si se pide un sonido aún pendiente."""

    def __init__(self, cargar_uno):
        super().__init__()
        self._cargar_uno = cargar_uno
        self._pendientes = {}
        self._lock = threading.Lock()

    def registrar_pendiente(self, nombre, ruta, mono, maximo):
        with self._lock:
            self._pendientes[nombre] = (ruta, mono, maximo)

    def _asegurar(self, key):
        if super().__contains__(key):
            return True
        with self._lock:
            info = self._pendientes.pop(key, None)
        if info is None:
            return False
        d = self._cargar_uno(*info)
        if d is not None and len(d) > 8:
            super().__setitem__(key, d)
            return True
        return False

    def __contains__(self, key):
        if super().__contains__(key):
            return True
        with self._lock:
            return key in self._pendientes

    def __getitem__(self, key):
        if not super().__contains__(key):
            self._asegurar(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        if not super().__contains__(key):
            self._asegurar(key)
        return super().get(key, default)

    def pendientes_count(self):
        with self._lock:
            return len(self._pendientes)


class PuentePuertoBravo:
    """Controlador principal de la sesión completa de Puerto Bravo en Android."""

    def __init__(self):
        self.app = None
        self._iniciado = False
        self._error = ""
        self._lock = threading.Lock()
        self._sonidos_total = 0
        self._sonidos_listos = 0
        self._banco_dif = None
        self._hilo_sonidos = None
        self._detener_carga = False
        self._marcha_auto = False
        self._correr = False
        self._caminando_tactil = False
        self._arrastre_acum = 0.0
        self._pulsos_temporales = {}  # key -> tiempo_restante_seg
        self._entrada_id = 0
        self._ultima_entrada_obj = None
        self._idioma = "es"
        self._carpeta_data = ""

    # ------------------------------------------------------------------ arranque
    def iniciar(self, carpeta_data, idioma_sistema="es", host=None, pruebas=False):
        with self._lock:
            if self._iniciado:
                return self.estado_json()
            self._carpeta_data = os.path.abspath(str(carpeta_data))
            if host is not None:
                android_host.registrar(host)
            os.environ["PUERTOBRAVO_DATA"] = self._carpeta_data
            if idioma_sistema:
                os.environ["LANG"] = str(idioma_sistema)
                self._aplicar_idioma_android(str(idioma_sistema))
            # os.startfile no existe en Linux/Android: enrutarlo al visor nativo Android
            os.startfile = android_host.abrir_externo
            self._preparar_carpetas()
            self._parchear_carga_sonidos()

            from juego import i18n, registro
            self._idioma = i18n.actual()
            if not pruebas:
                try:
                    registro.iniciar("juego")
                except Exception:
                    pass
            from juego.app import App
            self.app = App(pruebas=pruebas)
            self._configurar_app_android(pruebas)
            self._iniciado = True
            return self.estado_json()

    def _aplicar_idioma_android(self, idioma_sistema):
        """Aplica el idioma del teléfono Android cuando la opción del juego está en «auto»."""
        if os.environ.get("PUERTOBRAVO_IDIOMA"):
            return
        guardado = "auto"
        for nombre in ("config.json", "config.pbc"):
            ruta = os.path.join(self._carpeta_data, "config", nombre)
            if os.path.isfile(ruta):
                try:
                    with open(ruta, encoding="utf-8") as f:
                        guardado = str(json.load(f).get("idioma", "auto") or "auto").lower()
                    break
                except Exception:
                    pass
        if guardado != "auto":
            return
        cod = idioma_sistema.replace("-", "_").split("_")[0].lower()[:2]
        if cod == "es" or not cod:
            os.environ["PUERTOBRAVO_IDIOMA"] = "es"
        elif os.path.isfile(os.path.join(self._carpeta_data, "idiomas", cod, "textos.json")):
            os.environ["PUERTOBRAVO_IDIOMA"] = cod
        elif os.path.isfile(os.path.join(self._carpeta_data, "idiomas", "en", "textos.json")):
            os.environ["PUERTOBRAVO_IDIOMA"] = "en"
        else:
            os.environ["PUERTOBRAVO_IDIOMA"] = "es"

    def _preparar_carpetas(self):
        for sub in ("config", "partidas", "mods", "logs", "radio", os.path.join("radio", "mi_musica"),
                    "musica", "sonidos", os.path.join("sonidos", "por_defecto"), "voces", "docs", "idiomas"):
            os.makedirs(os.path.join(self._carpeta_data, sub), exist_ok=True)

    def _parchear_carga_sonidos(self):
        """Acelera el arranque en Android cargando los sonidos clave al momento y el resto en segundo plano."""
        from juego import sintesis
        if getattr(sintesis, "_android_parcheado", False):
            return
        original_cargar = sintesis.cargar
        puente = self

        def _cargar_uno(ruta, mono, maximo):
            try:
                return sintesis.leer_audio(ruta, mono=mono, maximo=maximo)
            except Exception:
                return None

        def cargar_android(mezclador, carpeta, saltar=()):
            os.makedirs(carpeta, exist_ok=True)
            archivos = sintesis.archivos_de(carpeta)
            marca = os.path.join(carpeta, "_version.txt")
            try:
                al_dia = open(marca, encoding="utf-8").read().strip() == str(sintesis.VERSION_CACHE)
            except OSError:
                al_dia = False
            # Si faltan los archivos de serie (p. ej. instalación sin por_defecto empaquetado), usar síntesis original.
            if not al_dia or len(archivos) < len(sintesis.NOMBRES_BASICOS):
                return original_cargar(mezclador, carpeta, saltar=saltar)

            saltar_set = set(saltar)
            banco = _BancoDiferido(_cargar_uno)
            banco.update(mezclador.sonidos)
            mezclador.sonidos = banco
            puente._banco_dif = banco

            inmediatos = []
            diferidos = []
            for nombre, ruta in archivos.items():
                if nombre in saltar_set:
                    continue
                mono = not sintesis.es_fondo(nombre)
                maximo = sintesis.MAX_FONDO if sintesis.es_fondo(nombre) else sintesis.MAX_EFECTO
                if nombre in _PRIORITARIOS or nombre in sintesis.NOMBRES_BASICOS:
                    inmediatos.append((nombre, ruta, mono, maximo))
                else:
                    diferidos.append((nombre, ruta, mono, maximo))

            puente._sonidos_total = len(inmediatos) + len(diferidos)
            puente._sonidos_listos = 0

            cargados = {}
            for nombre, ruta, mono, maximo in inmediatos:
                d = _cargar_uno(ruta, mono, maximo)
                if d is not None and len(d) > 8:
                    mezclador.registrar(nombre, d)
                    cargados[nombre] = d
                puente._sonidos_listos += 1

            for nombre, ruta, mono, maximo in diferidos:
                banco.registrar_pendiente(nombre, ruta, mono, maximo)

            def _fondo():
                for nombre, ruta, mono, maximo in diferidos:
                    if puente._detener_carga:
                        return
                    if not dict.__contains__(banco, nombre):
                        d = _cargar_uno(ruta, mono, maximo)
                        if d is not None and len(d) > 8:
                            mezclador.registrar(nombre, d)
                    puente._sonidos_listos += 1

            puente._detener_carga = False
            t = threading.Thread(target=_fondo, name="pb-sonidos", daemon=True)
            puente._hilo_sonidos = t
            t.start()
            return cargados

        sintesis.cargar = cargar_android
        sintesis._android_parcheado = True

    def _configurar_app_android(self, pruebas):
        app = self.app
        # En Android el foco de audio y la desconexión de auriculares los gestiona MotorAudio.kt;
        # desactivar la vigilancia de dispositivos WASAPI/PortAudio de Windows evita reaperturas al pausar.
        app.mez.con_dispositivo = False
        # En Android el TTS nativo soporta velocidad, tono, volumen y estado hablando() como SAPI.
        if not pruebas:
            app.voz.sapi = True
            app.aplicar_volumenes()
        # Conectar app.vibrar tanto al mando como al vibrador del teléfono.
        vibrar_orig = app.vibrar

        def _vibrar_android(grave, agudo, ms):
            try:
                vibrar_orig(grave, agudo, ms)
            except Exception:
                pass
            try:
                activar = bool(app.cfg["mando_vibracion"])
            except Exception:
                activar = True
            if activar:
                try:
                    f = max(0.2, min(1.0, float(app.cfg["vibracion_fuerza"])))
                except Exception:
                    f = 1.0
                android_host.vibrar(grave * f, agudo * f, int(ms))

        app.vibrar = _vibrar_android
        # En Android, habilitar ajustes de voz en vivo al cambiar en Opciones.
        from juego import i18n
        self._idioma = i18n.actual()

    # ------------------------------------------------------------------ ciclo
    def paso(self, dt):
        with self._lock:
            if not self._iniciado or self.app is None:
                return self.estado_json()
            dt = max(0.0, min(0.1, float(dt)))
            app = self.app
            # Soltar pulsos breves generados por gestos de giro/paso táctil
            if self._pulsos_temporales:
                vencidas = []
                for k, t in list(self._pulsos_temporales.items()):
                    t -= dt
                    if t <= 0:
                        vencidas.append(k)
                    else:
                        self._pulsos_temporales[k] = t
                for k in vencidas:
                    self._pulsos_temporales.pop(k, None)
                    app.teclas.discard(k)
            # Procesar cola de eventos de pygame (teclado, mando, texto)
            for ev in pygame.event.get():
                if app.mando.evento(ev):
                    continue
                if ev.type == pygame.QUIT:
                    app.activo = False
                elif ev.type == pygame.KEYDOWN:
                    app.evento_tecla(ev)
                elif ev.type == pygame.TEXTINPUT:
                    app.evento_texto(ev.text)
                elif ev.type == pygame.KEYUP:
                    app.teclas.discard(ev.key)
                    if app.cfg["teclas"]:
                        from juego import teclado
                        app.teclas.discard(teclado.traducir(app.cfg, ev.key))
                elif ev.type == pygame.WINDOWFOCUSLOST:
                    app.teclas.clear()
                    app.con_foco = False
                elif ev.type == pygame.WINDOWFOCUSGAINED:
                    app.con_foco = True
            if app.activo:
                app.paso(dt)
            return self.estado_json()

    def foco(self, tiene_foco):
        with self._lock:
            if not self._iniciado or self.app is None:
                return self.estado_json()
            app = self.app
            app.con_foco = bool(tiene_foco)
            if not tiene_foco:
                self._soltar_tactil()
                app.teclas.clear()
                app.voz.callar()
                # Si está jugando y se pierde el foco (llamada, cambio de app, auriculares), abrir pausa
                if self._contexto() in ("pie", "coche"):
                    self._pulsar_tecla(pygame.K_ESCAPE)
            return self.estado_json()

    def cerrar(self):
        with self._lock:
            self._detener_carga = True
            if self.app is not None:
                try:
                    self.app.cerrar_todo()
                except Exception:
                    pass
                self.app = None
            self._iniciado = False

    # ------------------------------------------------------------------ entrada directa
    def _pulsar_tecla(self, key, mod=0, unicode="", mantener=False, pulso_seg=0.0):
        app = self.app
        if app is None:
            return
        from juego.app import EventoFalso
        ev = EventoFalso(int(key), int(mod), str(unicode or ""))
        app.evento_tecla(ev)
        if not mantener:
            if pulso_seg > 0:
                self._pulsos_temporales[int(key)] = pulso_seg
            else:
                app.teclas.discard(int(key))
                if app.cfg["teclas"]:
                    from juego import teclado
                    app.teclas.discard(teclado.traducir(app.cfg, int(key)))

    def _soltar_tecla(self, key):
        app = self.app
        if app is None:
            return
        k = int(key)
        self._pulsos_temporales.pop(k, None)
        app.teclas.discard(k)
        if app.cfg["teclas"]:
            from juego import teclado
            app.teclas.discard(teclado.traducir(app.cfg, k))

    def tecla(self, codigo_pygame, mod=0, unicode="", abajo=True):
        """Recibe una tecla física de teclado Bluetooth/USB o virtual."""
        with self._lock:
            if not self._iniciado or self.app is None:
                return self.estado_json()
            if abajo:
                self._pulsar_tecla(codigo_pygame, mod, unicode, mantener=True)
            else:
                self._soltar_tecla(codigo_pygame)
            return self.estado_json()

    def texto(self, cadena):
        """Recibe entrada de texto (IME / acentos / eñe)."""
        with self._lock:
            if not self._iniciado or self.app is None:
                return self.estado_json()
            if cadena:
                self.app.evento_texto(str(cadena))
            return self.estado_json()

    def aceptar_entrada_texto(self, texto_completo):
        """Completa la pantalla EntradaTexto activa con el texto escrito en el cuadro nativo de Android."""
        with self._lock:
            if not self._iniciado or self.app is None or not self.app.pila:
                return self.estado_json()
            from juego.menus import EntradaTexto
            cima = self.app.pila[-1]
            if isinstance(cima, EntradaTexto):
                limpio = "".join(c for c in str(texto_completo or "") if c.isprintable())[:cima.maximo]
                cima.texto = limpio
                cima.aceptado = True
                self.app.son("menu_ok")
                self.app.cerrar(cima)
            return self.estado_json()

    def cancelar_entrada_texto(self):
        with self._lock:
            if not self._iniciado or self.app is None or not self.app.pila:
                return self.estado_json()
            from juego.menus import EntradaTexto
            cima = self.app.pila[-1]
            if isinstance(cima, EntradaTexto):
                self._pulsar_tecla(pygame.K_ESCAPE)
            return self.estado_json()

    def elegir_opcion_menu(self, indice):
        """Permite elegir directamente una fila del menú (útil con baja visión o TalkBack)."""
        with self._lock:
            if not self._iniciado or self.app is None or not self.app.pila:
                return self.estado_json()
            from juego.menus import Menu
            cima = self.app.pila[-1]
            if isinstance(cima, Menu) and cima.opciones:
                idx = max(0, min(len(cima.opciones) - 1, int(indice)))
                cima.i = idx
                self._pulsar_tecla(pygame.K_RETURN)
            return self.estado_json()

    # ------------------------------------------------------------------ mando Android
    def mando_conectar(self, indice, nombre):
        with self._lock:
            pygame._sdl2.controller.registrar_mando(indice, nombre)
            pygame.event.post(pygame.Event(pygame.CONTROLLERDEVICEADDED, device_index=int(indice)))
            return self.estado_json()

    def mando_desconectar(self, indice):
        with self._lock:
            pygame._sdl2.controller.quitar_mando(indice)
            pygame.event.post(pygame.Event(pygame.CONTROLLERDEVICEREMOVED, instance_id=int(indice)))
            return self.estado_json()

    def mando_boton(self, boton_sdl, abajo):
        with self._lock:
            ev_t = pygame.CONTROLLERBUTTONDOWN if abajo else pygame.CONTROLLERBUTTONUP
            pygame.event.post(pygame.Event(ev_t, button=int(boton_sdl)))
            return self.estado_json()

    def mando_eje(self, eje_sdl, valor_norm):
        with self._lock:
            val = int(max(-1.0, min(1.0, float(valor_norm))) * 32767)
            pygame.event.post(pygame.Event(pygame.CONTROLLERAXISMOTION, axis=int(eje_sdl), value=val))
            return self.estado_json()

    # ------------------------------------------------------------------ gestos táctiles
    def configurar_tactil(self, marcha_auto=None, correr=None):
        with self._lock:
            if marcha_auto is not None:
                self._marcha_auto = bool(marcha_auto)
            if correr is not None:
                self._correr = bool(correr)
                if not self._correr:
                    self._soltar_tecla(pygame.K_LSHIFT)
            return self.estado_json()

    def _soltar_tactil(self):
        self._caminando_tactil = False
        self._arrastre_acum = 0.0
        for k in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_LSHIFT, pygame.K_SPACE):
            self._soltar_tecla(k)

    def _contexto(self):
        app = self.app
        if app is None or not app.pila:
            return "menu"
        from juego.menus import Dialogo, EntradaTexto, Menu
        from juego.partida import Partida
        cima = app.pila[-1]
        if isinstance(cima, Menu):
            return "menu"
        if isinstance(cima, Dialogo):
            return "dialogo"
        if isinstance(cima, EntradaTexto):
            return "texto"
        if isinstance(cima, Partida):
            return "coche" if cima.j.veh else "pie"
        return "pantalla"

    def gesto(self, orden, dx=0.0):
        """Traduce un gesto táctil de Kotlin a la acción exacta de Puerto Bravo según el contexto."""
        with self._lock:
            if not self._iniciado or self.app is None:
                return self.estado_json()
            orden = str(orden or "").upper()
            ctx = self._contexto()
            if ctx == "menu":
                self._gesto_menu(orden)
            elif ctx == "dialogo":
                self._gesto_dialogo(orden)
            elif ctx == "texto":
                self._gesto_texto(orden)
            elif ctx == "pie":
                self._gesto_pie(orden, float(dx))
            elif ctx == "coche":
                self._gesto_coche(orden, float(dx))
            else:
                self._gesto_pantalla(orden)
            return self.estado_json()

    def _gesto_menu(self, o):
        cima = self.app.pila[-1]
        ajustable = bool(cima.opciones and cima.opciones[cima.i].ajuste)
        if o in ("DERECHA", "ABAJO"):
            self._pulsar_tecla(pygame.K_DOWN)
        elif o in ("IZQUIERDA", "ARRIBA"):
            self._pulsar_tecla(pygame.K_UP)
        elif o == "DOBLE":
            self._pulsar_tecla(pygame.K_RETURN)
        elif o == "DERECHA2":
            self._pulsar_tecla(pygame.K_RIGHT if ajustable else pygame.K_PAGEDOWN)
        elif o == "IZQUIERDA2":
            self._pulsar_tecla(pygame.K_LEFT if ajustable else pygame.K_PAGEUP)
        elif o == "ARRIBA2":
            self._pulsar_tecla(pygame.K_F1)
        elif o == "ABAJO2":
            self._pulsar_tecla(pygame.K_ESCAPE)
        elif o == "TOQUE2":
            self._pulsar_tecla(pygame.K_PERIOD)

    def _gesto_dialogo(self, o):
        if o in ("DOBLE", "DERECHA", "ABAJO"):
            self._pulsar_tecla(pygame.K_RETURN)
        elif o == "IZQUIERDA":
            self._pulsar_tecla(pygame.K_LEFT)
        elif o in ("ARRIBA", "TOQUE2"):
            self._pulsar_tecla(pygame.K_UP)
        elif o == "TOCAR":
            self._pulsar_tecla(pygame.K_SPACE)
        elif o == "ARRIBA2":
            self._pulsar_tecla(pygame.K_F1)
        elif o == "ABAJO2":
            self._pulsar_tecla(pygame.K_ESCAPE)

    def _gesto_texto(self, o):
        cima = self.app.pila[-1]
        if o == "DOBLE":
            if not android_host.pedir_texto_nativo(cima.titulo, cima.texto, cima.maximo, cima.secreto):
                self._pulsar_tecla(pygame.K_RETURN)
        elif o == "DERECHA":
            self._pulsar_tecla(pygame.K_TAB)
        elif o == "IZQUIERDA":
            self._pulsar_tecla(pygame.K_TAB, pygame.KMOD_SHIFT)
        elif o in ("ARRIBA", "TOQUE2"):
            self._pulsar_tecla(pygame.K_UP)
        elif o == "ARRIBA2":
            self._pulsar_tecla(pygame.K_F1)
        elif o == "ABAJO2":
            self._pulsar_tecla(pygame.K_ESCAPE)

    def _gesto_pie(self, o, dx):
        p = self.app.partida
        if o == "MANTENER":
            self._caminando_tactil = True
            if self._correr:
                self._pulsar_tecla(pygame.K_LSHIFT, mantener=True)
            self._pulsar_tecla(pygame.K_UP, mantener=True)
        elif o == "SOLTAR":
            self._soltar_tactil()
        elif o == "ARRASTRE":
            self._arrastre_acum += dx
            if abs(self._arrastre_acum) >= 42.0:
                k = pygame.K_RIGHT if self._arrastre_acum > 0 else pygame.K_LEFT
                self._arrastre_acum = 0.0
                self._pulsar_tecla(k, pulso_seg=0.14)
        elif o == "ARRIBA":
            if self._marcha_auto:
                if self._caminando_tactil:
                    self._soltar_tactil()
                else:
                    self._caminando_tactil = True
                    if self._correr:
                        self._pulsar_tecla(pygame.K_LSHIFT, mantener=True)
                    self._pulsar_tecla(pygame.K_UP, mantener=True)
            else:
                self._pulsar_tecla(pygame.K_UP, pulso_seg=0.28)
        elif o == "ABAJO":
            if self._caminando_tactil:
                self._soltar_tactil()
            else:
                self._pulsar_tecla(pygame.K_c)
        elif o == "IZQUIERDA":
            self._pulsar_tecla(pygame.K_LEFT, pulso_seg=0.22)
        elif o == "DERECHA":
            self._pulsar_tecla(pygame.K_RIGHT, pulso_seg=0.22)
        elif o == "TOCAR":
            if self._caminando_tactil:
                self._soltar_tactil()
                self.app.son("menu_atras")
            else:
                self._pulsar_tecla(pygame.K_SPACE)
        elif o == "DOBLE":
            self._soltar_tactil()
            self._pulsar_tecla(pygame.K_RETURN)
        elif o == "DERECHA2":
            self._pulsar_tecla(pygame.K_TAB)
        elif o == "IZQUIERDA2":
            self._pulsar_tecla(pygame.K_TAB, pygame.KMOD_SHIFT)
        elif o == "ARRIBA2":
            self._pulsar_tecla(pygame.K_g if (p and p.gps) else pygame.K_c)
        elif o == "ABAJO2":
            self._soltar_tactil()
            self._pulsar_tecla(pygame.K_ESCAPE)
        elif o == "TOQUE2":
            self._pulsar_tecla(pygame.K_PERIOD)

    def _gesto_coche(self, o, dx):
        if o == "MANTENER":
            self._caminando_tactil = True
            self._pulsar_tecla(pygame.K_UP, mantener=True)
        elif o == "SOLTAR":
            self._soltar_tactil()
        elif o == "ARRASTRE":
            self._arrastre_acum += dx
            if abs(self._arrastre_acum) >= 36.0:
                k = pygame.K_RIGHT if self._arrastre_acum > 0 else pygame.K_LEFT
                self._arrastre_acum = 0.0
                self._pulsar_tecla(k, pulso_seg=0.16)
        elif o == "ARRIBA":
            self._pulsar_tecla(pygame.K_UP, pulso_seg=0.55)
        elif o == "ABAJO":
            self._soltar_tactil()
            self._pulsar_tecla(pygame.K_DOWN, pulso_seg=0.45)
        elif o == "IZQUIERDA":
            self._pulsar_tecla(pygame.K_LEFT, pulso_seg=0.24)
        elif o == "DERECHA":
            self._pulsar_tecla(pygame.K_RIGHT, pulso_seg=0.24)
        elif o == "TOCAR":
            self._soltar_tactil()
            self._pulsar_tecla(pygame.K_SPACE, pulso_seg=0.35)
        elif o == "DOBLE":
            self._soltar_tactil()
            self._pulsar_tecla(pygame.K_f)
        elif o == "DERECHA2":
            self._pulsar_tecla(pygame.K_TAB)
        elif o == "IZQUIERDA2":
            self._pulsar_tecla(pygame.K_TAB, pygame.KMOD_SHIFT)
        elif o == "ARRIBA2":
            self._pulsar_tecla(pygame.K_w)
        elif o == "ABAJO2":
            self._soltar_tactil()
            self._pulsar_tecla(pygame.K_ESCAPE)
        elif o == "TOQUE2":
            self._pulsar_tecla(pygame.K_PERIOD)

    def _gesto_pantalla(self, o):
        mapa = {
            "ARRIBA": pygame.K_UP, "ABAJO": pygame.K_DOWN, "IZQUIERDA": pygame.K_LEFT,
            "DERECHA": pygame.K_RIGHT, "DOBLE": pygame.K_RETURN, "TOCAR": pygame.K_SPACE,
            "DERECHA2": pygame.K_TAB, "ARRIBA2": pygame.K_F1, "ABAJO2": pygame.K_ESCAPE,
            "TOQUE2": pygame.K_PERIOD,
        }
        if o == "IZQUIERDA2":
            self._pulsar_tecla(pygame.K_TAB, pygame.KMOD_SHIFT)
        elif o == "MANTENER":
            self._pulsar_tecla(pygame.K_UP, mantener=True)
        elif o == "SOLTAR":
            self._soltar_tactil()
        elif o in mapa:
            self._pulsar_tecla(mapa[o])

    # ------------------------------------------------------------------ panel completo de acciones rápidas
    def acciones_rapidas_json(self):
        """Devuelve todas las categorías y acciones de Puerto Bravo accesibles por toque."""
        with self._lock:
            ctx = self._contexto()
            S = pygame.KMOD_SHIFT
            C = pygame.KMOD_CTRL

            def a(nombre, pista, key, mod=0, pulso=0.0):
                return {"nombre": nombre, "pista": pista, "key": int(key), "mod": int(mod), "pulso": float(pulso)}

            categorias = []
            if ctx == "menu":
                categorias.append({
                    "titulo": "Acciones del menú",
                    "acciones": [
                        a("Ayuda de esta opción (F1)", "Escucha qué hace la opción elegida.", pygame.K_F1),
                        a("Elegir cantidad (Mayús+Intro)", "Compra o usa varias unidades de una vez.", pygame.K_RETURN, S),
                        a("Subir valor (Derecha)", "Aumenta o cambia el ajuste actual.", pygame.K_RIGHT),
                        a("Bajar valor (Izquierda)", "Disminuye el ajuste actual.", pygame.K_LEFT),
                        a("Ir al principio (Inicio)", "Salta a la primera opción.", pygame.K_HOME),
                        a("Ir al final (Fin)", "Salta a la última opción.", pygame.K_END),
                        a("Repetir opción", "Vuelve a leer la opción actual.", pygame.K_PERIOD),
                        a("Volver (Escape)", "Cierra este menú.", pygame.K_ESCAPE),
                    ],
                })
            elif ctx == "coche":
                categorias.append({
                    "titulo": "Al volante",
                    "acciones": [
                        a("Subir o bajar del vehículo (F)", "Baja o entra en un vehículo cercano.", pygame.K_f),
                        a("Interactuar / Entrar (Intro)", "Entra en un lugar o acepta.", pygame.K_RETURN),
                        a("Piloto automático GPS (Y)", "Conduce automáticamente siguiendo el GPS.", pygame.K_y),
                        a("Estilo del piloto (Mayús+Y)", "Normal, con prisa, mucha prisa o temerario.", pygame.K_y, S),
                        a("Conducción asistida / libre (F2)", "Alterna entre asistida y libre.", pygame.K_F2),
                        a("Velocidad fija / Crucero (Fin)", "Fija o suelta la velocidad actual.", pygame.K_END),
                        a("Velocidad / Altura (W)", "Dice tu velocidad actual o altura.", pygame.K_w),
                        a("Estado del vehículo (Mayús+W)", "Combustible, averías y mejoras.", pygame.K_w, S),
                        a("Arrancar o apagar motor (Mayús+E)", "Enciende o apaga el motor.", pygame.K_e, S),
                        a("Radio siguiente (R)", "Cambia de emisora de radio.", pygame.K_r),
                        a("Apagar radio (Mayús+R)", "Silencia la radio.", pygame.K_r, S),
                        a("Claxon (H)", "Toca el claxon.", pygame.K_h),
                        a("Sirena / Pescar (P)", "Activa la sirena o pesca en el mar.", pygame.K_p),
                        a("Ventanillas (Mayús+P)", "Sube o baja las ventanillas.", pygame.K_p, S),
                        a("Nitro (S)", "Activa el impulso de nitro.", pygame.K_s),
                        a("Paracaídas (Mayús+S)", "Salta en paracaídas en vuelo.", pygame.K_s, S),
                        a("Media vuelta (U)", "Da media vuelta en la calle.", pygame.K_u),
                        a("Cambiar de carril (A)", "Cambia de carril en carretera.", pygame.K_a),
                        a("Arrimarte a la acera (D)", "Te aparta hacia el arcén o acera.", pygame.K_d),
                        a("Trabajo del vehículo (J)", "Empieza o termina un trabajo.", pygame.K_j),
                        a("Disparar desde vehículo (Ctrl)", "Dispara desde la ventanilla.", pygame.K_LCTRL),
                        a("Freno de mano (Espacio)", "Detiene el vehículo en seco.", pygame.K_SPACE, 0, 0.35),
                    ],
                })
            else:
                categorias.append({
                    "titulo": "Acciones principales",
                    "acciones": [
                        a("Interactuar / Entrar (Intro)", "Entra en un sitio, habla o recoge.", pygame.K_RETURN),
                        a("Abrir móvil (M)", "Contactos, mensajes, banco, trabajos, decisiones.", pygame.K_m),
                        a("Abrir portátil (Mayús+M)", "Acceso al ordenador portátil.", pygame.K_m, S),
                        a("Subir o bajar vehículo (F)", "Sube al vehículo más cercano.", pygame.K_f),
                        a("Lista de lugares (L)", "Busca cualquier sitio de la ciudad.", pygame.K_l),
                        a("Marcar radar en GPS (B)", "Marca como destino lo último del radar.", pygame.K_b),
                        a("Caminar solo al GPS (U)", "Camina automáticamente hasta tu destino.", pygame.K_u),
                        a("Hablar con persona (J)", "Habla con quien tengas al lado.", pygame.K_j),
                        a("Guardar rápido (F5)", "Guarda tu partida al instante.", pygame.K_F5),
                        a("Agacharse / Levantarse (X)", "Sigilo o postura normal.", pygame.K_x),
                        a("Modo de movimiento a pie (F3)", "Alterna entre brújula y relativo.", pygame.K_F3),
                        a("Menú de pausa (Escape)", "Pausa, guardar, opciones y salir.", pygame.K_ESCAPE),
                    ],
                })

            categorias.extend([
                {
                    "titulo": "Orientarse y escáner",
                    "acciones": [
                        a("Dónde estoy (C)", "Calle, barrio, rumbo y destino.", pygame.K_c),
                        a("Estado: salud, dinero y arma (V)", "Resumen completo de tu personaje.", pygame.K_v),
                        a("Necesidades (Mayús+V)", "Hambre, sed, sueño e higiene.", pygame.K_v, S),
                        a("Hacia dónde miro (K)", "Rumbo exacto y tono del norte.", pygame.K_k),
                        a("Hora y clima (T)", "Hora, día y tiempo meteorológico.", pygame.K_t),
                        a("Descripción del lugar (N)", "Describe el entorno actual.", pygame.K_n),
                        a("Siguiente cruce (Mayús+N)", "Qué calle viene y a cuántos metros.", pygame.K_n, S),
                        a("Radar siguiente (Tab)", "Siguiente lugar u objeto cercano.", pygame.K_TAB),
                        a("Radar anterior (Mayús+Tab)", "Elemento anterior del radar.", pygame.K_TAB, S),
                        a("Escáner delante (W)", "Qué hay frente a ti.", pygame.K_w),
                        a("Escáner izquierda (A)", "Qué hay a tu izquierda.", pygame.K_a),
                        a("Escáner detrás (S)", "Qué hay detrás de ti.", pygame.K_s),
                        a("Escáner derecha (D)", "Qué hay a tu derecha.", pygame.K_d),
                        a("Dónde está mi vehículo (Mayús+L)", "Ubica y marca tu vehículo en el GPS.", pygame.K_l, S),
                    ],
                },
                {
                    "titulo": "Destinos, GPS y mapa",
                    "acciones": [
                        a("Lista de lugares (L)", "Elige un destino en toda la ciudad.", pygame.K_l),
                        a("Repetir indicación GPS (G)", "Distancia y dirección al destino.", pygame.K_g),
                        a("Cancelar GPS (Mayús+G)", "Quita la ruta actual del GPS.", pygame.K_g, S),
                        a("Marcar radar en GPS (B)", "Fija lo último del radar como destino.", pygame.K_b),
                        a("Objetivo de misión (O)", "Recuerda tu objetivo actual.", pygame.K_o),
                        a("Modo de baliza GPS (F4)", "Cambia el tipo de guía sonora.", pygame.K_F4),
                        a("Explorador de mapa (F9)", "Recorre la ciudad libremente por audio.", pygame.K_F9),
                        a("Caminar solo (U)", "Camina siguiendo el GPS.", pygame.K_u),
                        a("Piloto GPS (Y)", "Conduce automáticamente al destino.", pygame.K_y),
                    ],
                },
                {
                    "titulo": "Armas y combate",
                    "acciones": [
                        a("Atacar / Disparar (Espacio)", "Usa tu arma o golpea.", pygame.K_SPACE),
                        a("Fijar enemigo (Q)", "Apunta al enemigo más cercano.", pygame.K_q),
                        a("Estado del enemigo fijado (Inicio)", "Salud y distancia del objetivo.", pygame.K_HOME),
                        a("Recargar arma (R)", "Recarga el cargador actual.", pygame.K_r),
                        a("Arma siguiente (,)", "Cambia al siguiente arma.", pygame.K_COMMA),
                        a("Arma anterior (Mayús+,)", "Cambia al arma anterior.", pygame.K_COMMA, S),
                        a("Lista de armas (I)", "Abre el inventario de armas.", pygame.K_i),
                        a("Guardar arma (0)", "Funda el arma en la mano.", pygame.K_0),
                        a("Usar botiquín (Z)", "Cura tus heridas.", pygame.K_z),
                        a("Atracar / Desarmar (E)", "Atraca a un peatón o desarma.", pygame.K_e),
                        a("Gritar (H)", "Grita o intimida.", pygame.K_h),
                        a("Rendirse ante la policía (Mayús+H)", "Levanta las manos para entregarte.", pygame.K_h, S),
                    ],
                },
                {
                    "titulo": "Móvil, gente y radio",
                    "acciones": [
                        a("Móvil (M)", "Abre tu teléfono móvil.", pygame.K_m),
                        a("Portátil (Mayús+M)", "Abre el ordenador portátil.", pygame.K_m, S),
                        a("Hablar (J)", "Habla con la persona de al lado.", pygame.K_j),
                        a("Compañero / Jugador (Mayús+J)", "Órdenes al acompañante o mirar jugador.", pygame.K_j, S),
                        a("Chat multijugador (F10)", "Escribe un mensaje a otros jugadores.", pygame.K_F10),
                        a("Reproductor / Radio (Mayús+R)", "Enciende auriculares o apaga radio.", pygame.K_r, S),
                        a("Pescar / Sirena (P)", "Pesca en el mar o activa sirena.", pygame.K_p),
                    ],
                },
                {
                    "titulo": "Historial de voz y ayuda",
                    "acciones": [
                        a("Repetir último mensaje (.)", "Vuelve a oír el último aviso.", pygame.K_PERIOD),
                        a("Mensaje anterior (Re Pág)", "Retrocede en el historial de voz.", pygame.K_PAGEUP),
                        a("Mensaje siguiente (Av Pág)", "Avanza en el historial de voz.", pygame.K_PAGEDOWN),
                        a("Primer mensaje (Ctrl+Re Pág)", "Va al inicio del historial.", pygame.K_PAGEUP, C),
                        a("Último mensaje (Ctrl+Av Pág)", "Va al mensaje más reciente.", pygame.K_PAGEDOWN, C),
                        a("Chat anterior (Mayús+Re Pág)", "Mensaje anterior de jugadores/servidor.", pygame.K_PAGEUP, S),
                        a("Chat siguiente (Mayús+Av Pág)", "Mensaje siguiente de jugadores/servidor.", pygame.K_PAGEDOWN, S),
                        a("Ayuda de teclas (F1)", "Ayuda contextual de la pantalla actual.", pygame.K_F1),
                        a("Marca en el registro (F12)", "Añade una marca al log de diagnóstico.", pygame.K_F12),
                    ],
                },
            ])
            return json.dumps(categorias, ensure_ascii=False)

    # ------------------------------------------------------------------ importación y exportación
    def listar_partidas_json(self):
        carpeta = os.path.join(self._carpeta_data, "partidas")
        out = []
        try:
            for nombre in sorted(os.listdir(carpeta)):
                ruta = os.path.join(carpeta, nombre)
                if os.path.isfile(ruta) and nombre.lower().endswith((".json", ".pbs")):
                    out.append({"nombre": nombre, "ruta": ruta, "tamano": os.path.getsize(ruta)})
        except OSError:
            pass
        return json.dumps(out, ensure_ascii=False)

    def importar_archivo(self, ruta_origen, nombre_archivo):
        """Importa una partida (.json/.pbs), un mod (.pbm/.json), música (.mp3/.ogg/.wav/.flac) o un paquete (.zip)."""
        nombre = os.path.basename(str(nombre_archivo or ruta_origen))
        ext = os.path.splitext(nombre)[1].lower()
        try:
            if ext in (".mp3", ".ogg", ".wav", ".flac"):
                dest = os.path.join(self._carpeta_data, "radio", "mi_musica", nombre)
                shutil.copy2(ruta_origen, dest)
                return f"Música añadida a Mi música: {nombre}."
            if ext == ".pbs":
                dest = os.path.join(self._carpeta_data, "partidas", nombre)
                shutil.copy2(ruta_origen, dest)
                return f"Partida importada: {nombre}."
            if ext == ".pbm":
                dest = os.path.join(self._carpeta_data, "mods", nombre)
                shutil.copy2(ruta_origen, dest)
                return f"Mod importado: {nombre}. Reinicia para aplicarlo."
            if ext == ".json":
                with open(ruta_origen, encoding="utf-8") as f:
                    d = json.load(f)
                # Distinguir partida guardada de mod por sus claves
                if isinstance(d, dict) and ("jugador" in d or "j" in d or "version_guardado" in d or "dinero" in d):
                    dest = os.path.join(self._carpeta_data, "partidas", nombre)
                    shutil.copy2(ruta_origen, dest)
                    return f"Partida importada: {nombre}."
                dest = os.path.join(self._carpeta_data, "mods", nombre)
                shutil.copy2(ruta_origen, dest)
                return f"Mod importado: {nombre}. Reinicia para aplicarlo."
            if ext == ".zip":
                with zipfile.ZipFile(ruta_origen) as z:
                    nombres = z.namelist()
                    # Seguridad: evitar path traversal
                    for n in nombres:
                        if n.startswith("/") or ".." in n.split("/"):
                            return "Archivo ZIP rechazado por contener rutas no válidas."
                    if any(n.startswith("data/") for n in nombres):
                        for n in nombres:
                            if n.startswith("data/") and not n.endswith("/"):
                                rel = n[len("data/"):]
                                dest = os.path.join(self._carpeta_data, rel)
                                os.makedirs(os.path.dirname(dest), exist_ok=True)
                                with z.open(n) as src, open(dest, "wb") as dst:
                                    shutil.copyfileobj(src, dst)
                        return "Paquete de datos importado correctamente."
                    base = os.path.splitext(nombre)[0]
                    dest_pack = os.path.join(self._carpeta_data, "sonidos", base)
                    os.makedirs(dest_pack, exist_ok=True)
                    for n in nombres:
                        if not n.endswith("/"):
                            dest = os.path.join(dest_pack, n)
                            os.makedirs(os.path.dirname(dest), exist_ok=True)
                            with z.open(n) as src, open(dest, "wb") as dst:
                                shutil.copyfileobj(src, dst)
                    return f"Pack de sonidos importado en {base}."
            return f"Formato no reconocido: {ext or nombre}."
        except Exception as e:
            return f"No se pudo importar {nombre}: {e}"

    def ruta_manual(self):
        from juego import i18n
        cod = i18n.actual()
        for c in (cod, "en", "es"):
            r = os.path.join(self._carpeta_data, "docs", f"manual_{c}.html")
            if os.path.isfile(r):
                return r
        return ""

    # ------------------------------------------------------------------ instantánea de estado
    def _brujula(self):
        app = self.app
        p = getattr(app, "partida", None)
        if p is None or not app.pila or app.pila[-1] is not p:
            return None
        j = p.j
        rumbo = float(getattr(j, "rumbo", 0.0) or 0.0) % 360.0
        card = _RUMBOS[int((rumbo + 22.5) / 45.0) % 8]
        out = {"rumbo": round(rumbo, 1), "cardinal": card, "coche": bool(j.veh)}
        gps = getattr(p, "gps", None)
        if isinstance(gps, dict) and "x" in gps and "y" in gps:
            dx = float(gps["x"]) - float(j.x)
            dy = float(gps["y"]) - float(j.y)
            dist = math.hypot(dx, dy)
            ang = (math.degrees(math.atan2(dx, dy)) - rumbo + 180.0) % 360.0 - 180.0
            out["destino_nombre"] = str(gps.get("nombre") or "")
            out["destino_dist"] = round(dist, 1)
            out["destino_angulo"] = round(ang, 1)
        return out

    def _tema_baja_vision(self):
        app = self.app
        from juego import baja_vision
        tema = baja_vision.TEMAS.get(app.cfg["vista_colores"], baja_vision.TEMAS["clasico"])
        escala = baja_vision.TAMANOS.get(app.cfg["vista_letra"], 1.0)
        return {
            "fondo": list(tema["fondo"]),
            "texto": list(tema["texto"]),
            "titulo": list(tema["titulo"]),
            "estado": list(tema["estado"]),
            "banda": list(tema["banda"]),
            "escala": float(escala),
            "linea_estado": bool(app.cfg["vista_estado"]),
        }

    def estado_json(self):
        app = self.app
        if app is None:
            return json.dumps({
                "activo": False,
                "contexto": "cargando",
                "titulo": "Puerto Bravo",
                "principal": "Cargando...",
                "posicion": "",
                "detalle": self._error or "Iniciando motor de Puerto Bravo.",
                "gesto": "",
                "idioma": self._idioma,
            }, ensure_ascii=False)

        from juego import NOMBRE, baja_vision, i18n
        from juego.menus import Dialogo, EntradaTexto, Menu
        from juego.partida import Partida

        ctx = self._contexto()
        cima = app.pila[-1] if app.pila else None
        titulo = NOMBRE
        principal = ""
        posicion = ""
        gesto = ""
        menus = []
        indice_menu = -1
        es_ajustable = False
        entrada = None

        if isinstance(cima, Menu):
            titulo = str(cima.titulo)
            menus = [str(o.texto) for o in cima.opciones]
            indice_menu = int(cima.i)
            if cima.opciones:
                principal = str(cima.opciones[cima.i].texto)
                posicion = f"{cima.i + 1} / {len(cima.opciones)}"
                es_ajustable = cima.opciones[cima.i].ajuste is not None
            gesto = ("Desliza para mover · Doble toque elige · Dos dedos lados cambia valor · Dos dedos arriba F1"
                     if es_ajustable else
                     "Desliza para mover · Doble toque elige · Dos dedos arriba F1 · Dos dedos abajo volver")
        elif isinstance(cima, Dialogo):
            titulo = "Escena"
            if 0 <= cima.i < len(cima.lineas):
                quien, linea = cima.lineas[cima.i]
                principal = str(quien)
                posicion = f"{cima.i + 1} / {len(cima.lineas)}"
            gesto = "Doble toque o derecha avanza · Izquierda anterior · Dos dedos abajo saltar"
        elif isinstance(cima, EntradaTexto):
            if cima is not self._ultima_entrada_obj:
                self._ultima_entrada_obj = cima
                self._entrada_id += 1
            titulo = str(cima.titulo)
            principal = ("*" * len(cima.texto)) if cima.secreto else (cima.texto or "(vacío)")
            posicion = f"{len(cima.texto)} / {cima.maximo}"
            gesto = "Doble toque para teclado Android · Izquierda/Derecha propuestas · Dos dedos abajo cancelar"
            entrada = {
                "id": self._entrada_id,
                "titulo": str(cima.titulo),
                "texto": str(cima.texto),
                "maximo": int(cima.maximo),
                "secreto": bool(cima.secreto),
                "propuestas": cima.propuestas()[:20],
            }
        elif isinstance(cima, Partida):
            j = cima.j
            titulo = "Al volante" if j.veh else "Puerto Bravo"
            try:
                principal = str(cima.mundo.describir(j.x, j.y))
            except Exception:
                principal = titulo
            posicion = baja_vision.estado_txt(app)
            gesto = ("Arriba acelera · Abajo frena · Toque freno mano · Doble toque bajar · Tres dedos acciones"
                     if j.veh else
                     "Mantén para andar · Desliza gira · Doble toque entrar · Tres dedos acciones")
        else:
            titulo = type(cima).__name__ if cima is not None else NOMBRE
            principal = app.texto_ventana()
            gesto = "Tres dedos para acciones · Dos dedos arriba F1 · Dos dedos abajo volver"

        detalle = str(app.texto_ventana() or "")
        return json.dumps({
            "activo": bool(app.activo),
            "idioma": i18n.actual(),
            "contexto": ctx,
            "titulo": titulo,
            "principal": principal,
            "posicion": posicion,
            "detalle": detalle,
            "gesto": gesto,
            "menus": menus,
            "indice_menu": indice_menu,
            "es_ajustable": es_ajustable,
            "entrada_texto": entrada,
            "brujula": self._brujula(),
            "baja_vision": self._tema_baja_vision(),
            "carga_sonidos": {"listos": self._sonidos_listos, "total": self._sonidos_total},
            "marcha_auto": self._marcha_auto,
            "correr": self._correr,
        }, ensure_ascii=False)


_instancia = None


def sesion():
    global _instancia
    if _instancia is None:
        _instancia = PuentePuertoBravo()
    return _instancia


def leer_audio_pcm16(frames):
    return android_host.leer_audio_pcm16(frames)
