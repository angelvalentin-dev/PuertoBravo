"""Puente completo entre la aplicación Android (Kotlin) y el motor real de Puerto Bravo (juego/).

Arranca ``juego.app.App`` intacto con todos sus subsistemas, mapas, misiones, idiomas, mods,
radio, música de ambiente, multijugador, opciones y mezclador 3D, añadiendo:
- arranque rápido con carga progresiva de sonidos en segundo plano sin perder ninguno;
- menús hablados integrados dentro del juego (acciones, ayudas, teclado virtual, ajustes táctiles,
  gestos personalizables, exportación y propuestas de texto) sin AlertDialog ni encender el lector;
- gestos táctiles completos de 1, 2 y 3 dedos, conducción por niveles/crucero o pedal, giro seguro
  en conducción asistida/libre/barco/vuelo, caminar a pie sin ataques accidentales y soporte para
  explorador de mapa, travesías aéreas y minijuegos;
- teclado físico 1:1, mandos Bluetooth/USB, vibración, portapapeles, manuales e importar/exportar.
"""
import json
import math
import os
import shutil
import threading
import time
from pathlib import Path

import android_host
import android_menus
import pistas_android
import pygame

# Sonidos prioritarios que se cargan de inmediato al abrir para que el menú responda al instante.
_PRIORITARIOS = frozenset((
    "menu_mover", "menu_ok", "menu_atras", "menu_borde", "menu_ajuste", "dialogo",
    "notificacion", "error", "guardado", "baliza", "radar", "cruce", "llegada", "norte",
    "paso_acera0", "paso_acera1", "paso_tierra0", "paso_tierra1", "puerta_abrir", "puerta_coche",
    "motor_coche", "claxon", "disparo_pistola", "amb_ciudad", "semaforo_verde", "semaforo_rojo",
))

_RUMBOS = ("norte", "noreste", "este", "sureste", "sur", "suroeste", "oeste", "noroeste")
_GESTOS_MULTIDEDO = frozenset(android_menus.GESTOS_DEFECTO.keys())


class _BancoDiferido(dict):
    """Diccionario de sonidos que decodifica al vuelo si se pide un sonido aún pendiente."""

    def __init__(self, cargar_uno):
        super().__init__()
        self._cargar_uno = cargar_uno
        self._pendientes = {}
        self._lock = threading.Lock()

    def registrar_pendiente(self, nombre, ruta, mono, maximo, post=None):
        with self._lock:
            self._pendientes[nombre] = (ruta, mono, maximo, post)

    def _asegurar(self, key):
        if super().__contains__(key):
            return True
        with self._lock:
            info = self._pendientes.get(key)
        if info is None:
            return False
        ruta, mono, maximo, post = info
        d = self._cargar_uno(ruta, mono, maximo)
        if d is not None and len(d) > 8:
            if post is not None:
                try:
                    d = post(d)
                except Exception:
                    pass
        with self._lock:
            if self._pendientes.get(key) is info:
                if d is not None and len(d) > 8:
                    super().__setitem__(key, d)
                self._pendientes.pop(key, None)
            return super().__contains__(key)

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
        self._lock = threading.RLock()
        self._sonidos_total = 0
        self._sonidos_listos = 0
        self._banco_dif = None
        self._hilo_sonidos = None
        self._detener_carga = False
        self._ajustes = android_menus.cargar_ajustes("")
        self._caminando_tactil = False
        self._dir_brujula = pygame.K_UP
        self._arrastre_acum = 0.0
        self._nivel_coche = 0
        self._frenando_mano = False
        self._t_freno_mano = 0.0
        self._veh_previo = None
        self._pulsos_temporales = {}  # key -> tiempo_restante_seg
        self._entrada_id = 0
        self._ultima_entrada_obj = None
        self._idioma = "es"
        self._carpeta_data = ""

    @property
    def _marcha_auto(self):
        return bool(self._ajustes["marcha_auto"])

    @_marcha_auto.setter
    def _marcha_auto(self, valor):
        self._ajustes["marcha_auto"] = bool(valor)

    @property
    def _correr(self):
        return bool(self._ajustes["correr"])

    @_correr.setter
    def _correr(self, valor):
        self._ajustes["correr"] = bool(valor)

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
            os.startfile = android_host.abrir_externo
            self._preparar_carpetas()
            self._ajustes = android_menus.cargar_ajustes(self._carpeta_data)
            self._parchear_carga_sonidos()
            self._parchear_opciones_y_texto_android()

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
            android_host.aplicar_ajustes_android(
                self._ajustes["sensibilidad"], self._ajustes["orientacion"]
            )
            return self.estado_json()

    def _guardar_ajustes(self):
        if self._carpeta_data:
            android_menus.guardar_ajustes(self._carpeta_data, self._ajustes)
        android_host.aplicar_ajustes_android(
            self._ajustes["sensibilidad"], self._ajustes["orientacion"]
        )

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
        """Acelera el arranque y el cambio de packs en Android cargando los sonidos clave al momento y el resto en segundo plano."""
        import numpy as np
        from juego import packs, rutas, sintesis
        if getattr(sintesis, "_android_puente_ref", None) is not None:
            sintesis._android_puente_ref[0] = self
            return
        original_cargar = sintesis.cargar
        original_packs_cargar = packs.cargar
        puente_ref = [self]
        sintesis._android_puente_ref = puente_ref

        def _cargar_uno(ruta, mono, maximo):
            try:
                d = sintesis.leer_audio(ruta, mono=mono, maximo=maximo)
                if d is not None and len(d) > 8:
                    return np.ascontiguousarray(d, dtype=np.float32)
            except Exception:
                return None
            return None

        def _aplicar_post(d, ref, hacer_igualar, vol_pack, vol_jug):
            if hacer_igualar and ref is not None:
                d = packs.igualar(d, ref)
            try:
                vp = float(vol_pack)
                if vp != 1.0:
                    d = d * vp
            except (TypeError, ValueError):
                pass
            if isinstance(vol_jug, (int, float)):
                f = max(packs.AJUSTE_MIN, min(packs.AJUSTE_MAX, float(vol_jug)))
                if f != 1.0:
                    d = d * f
            return np.ascontiguousarray(d, dtype=np.float32)

        def cargar_android(mezclador, carpeta, saltar=()):
            puente = puente_ref[0]
            os.makedirs(carpeta, exist_ok=True)
            archivos = sintesis.archivos_de(carpeta)
            marca = os.path.join(carpeta, "_version.txt")
            try:
                al_dia = Path(marca).read_text(encoding="utf-8").strip() == str(sintesis.VERSION_CACHE)
            except OSError:
                al_dia = False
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

            def _fondo(mi_banco, mis_diferidos):
                for nombre, _ruta, _mono, _maximo in mis_diferidos:
                    if puente._detener_carga or puente._banco_dif is not mi_banco:
                        return
                    mi_banco._asegurar(nombre)
                    puente._sonidos_listos += 1
                    time.sleep(0.015)

            puente._detener_carga = False
            t = threading.Thread(target=_fondo, args=(banco, diferidos), name="pb-sonidos", daemon=True)
            puente._hilo_sonidos = t
            t.start()
            return cargados

        def cargar_pack_android(mez, cfg):
            puente = puente_ref[0]
            carpeta = packs.carpeta_defecto()
            pack = cfg["pack_sonidos"]
            ruta = os.path.join(packs.carpeta_packs(), pack) if pack else ""
            con_pack = bool(pack and pack != rutas.POR_DEFECTO and os.path.isdir(ruta))
            puente._banco_dif = None
            mez.diferidos.clear()
            mez._dif_estado.clear()
            mez._provisional.clear()
            if not con_pack:
                mez.sonidos = {}
                return original_packs_cargar(mez, cfg)
            de_serie = sintesis.archivos_de(carpeta)
            marca = os.path.join(carpeta, "_version.txt")
            try:
                al_dia = Path(marca).read_text(encoding="utf-8").strip() == str(sintesis.VERSION_CACHE)
            except OSError:
                al_dia = False
            if not al_dia or len(de_serie) < len(sintesis.NOMBRES_BASICOS):
                return original_packs_cargar(mez, cfg)

            sintesis.limpiar_formato_anterior(ruta)
            archivos_pack = packs._archivos(ruta)
            hacer = bool(cfg["igualar_volumen"])
            refs = packs.referencias(carpeta) if hacer else {}
            m = packs._meta(ruta)
            vol = m.get("volumenes") if isinstance(m.get("volumenes"), dict) else {}
            vol_sonidos = cfg["vol_sonidos"] or {}
            igualar_pack = bool(hacer and m.get("igualar", True))

            respaldos = {archivo: de_serie[n] for n, archivo in archivos_pack.items() if n in de_serie}

            def cargar_con_respaldo(archivo, mono, maximo):
                datos = _cargar_uno(archivo, mono, maximo)
                if datos is None and archivo in respaldos:
                    return _cargar_uno(respaldos[archivo], mono, maximo)
                return datos

            banco = _BancoDiferido(cargar_con_respaldo)
            mez.sonidos = banco
            mez._var.clear()
            puente._banco_dif = banco

            info = {
                "pack": pack,
                "del_pack": 0,
                "igualados": 0,
                "clase": {"tipo": "normal", "lejos": 0, "interior": 0, "pitidos": 0, "tomas": 0},
                "de_mods": 0,
                "bajo_demanda": 0,
            }
            extendido = {"lejos": set(), "interior": set(), "pitidos": []}
            mez.extendido = extendido
            diferidos_amb = {}
            inmediatos = []
            diferidos = []

            juego_nombres = set(de_serie)
            normales_pack = {}
            for nombre, archivo in archivos_pack.items():
                k = packs.extra(nombre, juego_nombres) if nombre not in juego_nombres else None
                if k:
                    base = nombre[:-len(k) - 1] if k != "pitido" else None
                    ref = refs.get(base) if (base and igualar_pack) else None
                    vp = vol.get(nombre, 1.0)
                    vj = vol_sonidos.get(nombre)
                    post = lambda d, _r=ref, _ig=bool(ref), _vp=vp, _vj=vj: _aplicar_post(d, _r, _ig, _vp, _vj)
                    diferidos.append((nombre, archivo, True, sintesis.MAX_EFECTO, post))
                    if k == "pitido":
                        extendido["pitidos"].append(nombre)
                    else:
                        extendido[k].add(base)
                else:
                    normales_pack[nombre] = archivo

            c = info["clase"]
            c["lejos"] = len(extendido["lejos"])
            c["interior"] = len(extendido["interior"])
            c["pitidos"] = len(extendido["pitidos"])
            c["tipo"] = "extendido" if c["lejos"] or c["interior"] or c["pitidos"] else "normal"
            carpeta_tomas_pack = os.path.join(ruta, "tomas")
            if os.path.isdir(carpeta_tomas_pack):
                c["tomas"] = sum(
                    1 for x in os.listdir(carpeta_tomas_pack)
                    if os.path.isdir(os.path.join(carpeta_tomas_pack, x))
                )
            packs._CLASES[pack] = c["tipo"] == "extendido"

            cubiertos = set()
            for nombre, archivo in normales_pack.items():
                fondo = sintesis.es_fondo(nombre)
                if packs._diferible(nombre, archivo) and nombre in de_serie:
                    diferidos_amb[nombre] = packs._lector(
                        archivo,
                        refs.get(nombre) if igualar_pack else None,
                        vol.get(nombre, 1.0),
                        vol_sonidos.get(nombre),
                    )
                    info["del_pack"] += 1
                    continue
                cubiertos.add(nombre)
                mono = not fondo
                maximo = sintesis.MAX_FONDO if fondo else sintesis.MAX_EFECTO
                ref = refs.get(nombre) if igualar_pack else None
                vp = vol.get(nombre, 1.0)
                vj = vol_sonidos.get(nombre)
                post = lambda d, _r=ref, _ig=bool(ref), _vp=vp, _vj=vj: _aplicar_post(d, _r, _ig, _vp, _vj)
                item = (nombre, archivo, mono, maximo, post)
                if nombre in _PRIORITARIOS or nombre in sintesis.NOMBRES_BASICOS:
                    inmediatos.append(item)
                else:
                    diferidos.append(item)
                info["del_pack"] += 1
                if ref is not None:
                    info["igualados"] += 1

            for nombre, archivo in de_serie.items():
                if nombre in cubiertos:
                    continue
                fondo = sintesis.es_fondo(nombre)
                mono = not fondo
                maximo = sintesis.MAX_FONDO if fondo else sintesis.MAX_EFECTO
                vj = vol_sonidos.get(nombre)
                post = (
                    (lambda d, _vj=vj: _aplicar_post(d, None, False, 1.0, _vj))
                    if isinstance(vj, (int, float))
                    else None
                )
                item = (nombre, archivo, mono, maximo, post)
                if nombre in _PRIORITARIOS or nombre in sintesis.NOMBRES_BASICOS or nombre in diferidos_amb:
                    inmediatos.append(item)
                else:
                    diferidos.append(item)

            if os.path.isdir(rutas.SONIDOS_MODS):
                conocidos = cubiertos | set(de_serie)
                for nombre, archivo in packs._archivos(rutas.SONIDOS_MODS).items():
                    if nombre in conocidos:
                        continue
                    vj = vol_sonidos.get(nombre)
                    post = (
                        (lambda d, _vj=vj: _aplicar_post(d, None, False, 1.0, _vj))
                        if isinstance(vj, (int, float))
                        else None
                    )
                    diferidos.append((nombre, archivo, True, sintesis.MAX_EFECTO, post))
                    info["de_mods"] += 1

            puente._sonidos_total = len(inmediatos) + len(diferidos)
            puente._sonidos_listos = 0

            for nombre, archivo, mono, maximo, post in inmediatos:
                d = cargar_con_respaldo(archivo, mono, maximo)
                if d is not None and len(d) > 8:
                    if post is not None:
                        d = post(d)
                    mez.registrar(nombre, d)
                puente._sonidos_listos += 1

            for nombre, archivo, mono, maximo, post in diferidos:
                banco.registrar_pendiente(nombre, archivo, mono, maximo, post)

            for key in [key for key in mez._var if key[0] in mez.datos_tomas]:
                mez._var.pop(key)
            mez.datos_tomas.clear()
            mez.tomas.clear()
            mez.ultima_toma.clear()
            for k, leer in diferidos_amb.items():
                mez.diferir(k, leer)
            info["bajo_demanda"] = len(diferidos_amb)

            nombres_para_tomas = sorted(cubiertos | set(de_serie))

            def _fondo_pack(mi_banco, mis_diferidos):
                for nombre, _archivo, _mono, _maximo, _post in mis_diferidos:
                    if puente._detener_carga or puente._banco_dif is not mi_banco:
                        return
                    mi_banco._asegurar(nombre)
                    puente._sonidos_listos += 1
                    time.sleep(0.015)
                try:
                    from juego.acustica import protegido
                except Exception:
                    return
                for nombre in nombres_para_tomas:
                    if puente._detener_carga or puente._banco_dif is not mi_banco:
                        return
                    if protegido(nombre):
                        continue
                    origen = ruta if nombre in normales_pack else carpeta
                    directorio = os.path.join(origen, "tomas", nombre)
                    if not os.path.isdir(directorio):
                        continue
                    base_d = mi_banco.get(nombre)
                    if base_d is None:
                        continue
                    opciones = [nombre]
                    nv_base = packs.nivel(base_d)
                    for toma, archivo in sorted(packs._archivos(directorio).items()):
                        if puente._detener_carga or puente._banco_dif is not mi_banco:
                            return
                        d = _cargar_uno(archivo, True, sintesis.MAX_EFECTO)
                        if d is not None and len(d) > 8:
                            clave = (nombre, toma)
                            with puente._lock:
                                if puente._banco_dif is not mi_banco:
                                    return
                                mez.registrar(clave, packs.igualar(d, [nv_base]))
                            opciones.append(clave)
                        time.sleep(0.015)
                    if len(opciones) > 1:
                        with puente._lock:
                            if puente._banco_dif is mi_banco:
                                mez.tomas[nombre] = opciones

            puente._detener_carga = False
            t = threading.Thread(target=_fondo_pack, args=(banco, diferidos), name="pb-sonidos", daemon=True)
            puente._hilo_sonidos = t
            t.start()
            return info

        sintesis.cargar = cargar_android
        packs.cargar = cargar_pack_android

    def _parchear_opciones_y_texto_android(self):
        """Integra controles táctiles en Opciones, adapta textos de flechas en menús y protege avisos de ajuste en Android."""
        from juego import menus, menus_juego, menus_opciones
        puente_ref = [self]
        if getattr(menus_opciones, "_android_puente_ref", None) is not None:
            menus_opciones._android_puente_ref[0] = self
            return
        menus_opciones._android_puente_ref = puente_ref

        orig_opciones = menus_opciones.opciones

        def opciones_android(app, abrir=True, construir=False):
            res = orig_opciones(app, abrir=False, construir=construir)
            if construir:
                return res
            p = puente_ref[0]
            op_tactil = menus.Opcion(
                "Controles táctiles y herramientas de Android",
                lambda: android_menus.abrir_herramientas_android(p),
                ayuda="Configura gestos de dos y tres dedos, conducción táctil, caminar, sensibilidad, orientación, manual e importar o exportar partidas.",
            )
            if isinstance(res._fuente, list) and not any("Android" in o.texto for o in res._fuente):
                pos = 1 if res._fuente and "Buscar" in res._fuente[0].texto else 0
                res._fuente.insert(pos, op_tactil)
                res.refrescar(False)
            elif res.opciones and not any("Android" in o.texto for o in res.opciones):
                pos = 1 if "Buscar" in res.opciones[0].texto else 0
                res.opciones.insert(pos, op_tactil)
            if abrir:
                app.abrir(res)
            return res

        menus_opciones.opciones = opciones_android
        menus_juego.opciones = opciones_android

        reemplazos_android = (
            ("voz de Windows", "voz de Android"),
            ("Cambia cada opción con las flechas izquierda y derecha.", "Cambia cada opción con doble toque o deslizando dos dedos a izquierda y derecha."),
            ("Cambia cada opción con las flechas izquierda y derecha", "Cambia cada opción con doble toque o deslizando dos dedos a izquierda y derecha"),
            ("Cámbialo con las flechas izquierda y derecha.", "Cámbialo con doble toque o deslizando dos dedos a izquierda y derecha."),
            ("Elige con las flechas izquierda y derecha", "Elige con doble toque o deslizando dos dedos a izquierda y derecha"),
            ("Las flechas izquierda y derecha lo cambian.", "Doble toque o dos dedos a izquierda y derecha lo cambian."),
            ("con las flechas izquierda y derecha", "con doble toque o deslizando dos dedos a izquierda y derecha"),
            ("Flechas arriba y abajo para moverte, Intro para elegir, izquierda y derecha para cambiar un valor, Escape para volver.",
             "Desliza para moverte, doble toque para elegir o cambiar, dos dedos a izquierda y derecha para subir o bajar un valor, dos dedos abajo para volver."),
            ("F1 explica la opción", "Dos dedos arriba explica la opción"),
            ("F1 la explica", "Dos dedos arriba la explica"),
            ("Pulsa Intro", "Haz doble toque"),
            ("También sirve Escape.", "También sirven dos dedos hacia abajo."),
            ("Copia la carpeta de un pack dentro de data, sonidos.",
             "Puedes descargar packs en Opciones, Actualizaciones, Componentes, o importar un archivo ZIP en Controles táctiles de Android."),
        )

        def adaptar_texto_android(texto):
            t = str(texto or "")
            for viejo, nuevo in reemplazos_android:
                if viejo in t:
                    t = t.replace(viejo, nuevo)
            return t

        orig_dice_menu = menus._dice_menu

        def dice_menu_android(app, texto):
            return orig_dice_menu(app, adaptar_texto_android(texto))

        menus._dice_menu = dice_menu_android

        orig_menu_tecla = menus.Menu.tecla

        def menu_tecla_android(menu_obj, ev):
            k = ev.key
            ops = menu_obj.opciones
            if ops and (
                (k in (pygame.K_LEFT, pygame.K_RIGHT) and ops[menu_obj.i].ajuste)
                or (k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
                    and not (k == pygame.K_SPACE and menu_obj._abierto < menu_obj.margen_espacio)
                    and not (getattr(ev, "mod", 0) & pygame.KMOD_SHIFT and getattr(ops[menu_obj.i], "varios", None) is not None)
                    and not ops[menu_obj.i].accion and ops[menu_obj.i].ajuste)
            ):
                o = ops[menu_obj.i]
                delta = -1 if k == pygame.K_LEFT else 1
                antes_txt = o.texto
                n_voz_antes = len(android_host._registro_voz)
                menu_obj.app.son("menu_ajuste")
                o.ajuste(delta)
                nuevos_voz = android_host._registro_voz[n_voz_antes:]
                despues_txt = o.texto
                if nuevos_voz and despues_txt == antes_txt:
                    # El ajuste dio un aviso explicativo (p. ej. sin packs instalados): no pisarlo con leer()
                    aviso = adaptar_texto_android(nuevos_voz[-1][0])
                    if aviso != nuevos_voz[-1][0]:
                        menu_obj.app.decir(aviso, True)
                elif nuevos_voz:
                    extra = " ".join(adaptar_texto_android(txt) for txt, _ in nuevos_voz if txt)
                    menu_obj.leer()
                    if extra and extra not in despues_txt:
                        menu_obj.app.decir(extra, False)
                else:
                    menu_obj.leer()
                return
            return orig_menu_tecla(menu_obj, ev)

        menus.Menu.tecla = menu_tecla_android

        orig_al_entrar = menus.EntradaTexto._al_entrar

        def entrada_al_entrar_android(et):
            if et._con_mando() is not None:
                return orig_al_entrar(et)
            hay = len(et.propuestas())
            prop_txt = (
                f" Desliza a los lados o abajo para elegir entre {hay} propuestas escritas."
                if hay else ""
            )
            como = (
                f"Doble toque abre el teclado de Android.{prop_txt} "
                "Desliza arriba para aceptar. Dos dedos abajo cancela."
            )
            menus._dice_menu(et.app, f"{et.titulo}. {como} {et._leer()}")

        menus.EntradaTexto._al_entrar = entrada_al_entrar_android

    def _configurar_app_android(self, pruebas):
        app = self.app
        app.mez.con_dispositivo = False
        if not self._ajustes.get("audio_android_inicializado"):
            cambio_cfg = False
            try:
                if not app.cfg["sonido_holgado"]:
                    app.cfg["sonido_holgado"] = True
                    cambio_cfg = True
                if app.cfg["sonidos_a_la_vez"] == "normal":
                    app.cfg["sonidos_a_la_vez"] = "reducido"
                    cambio_cfg = True
                if cambio_cfg:
                    app.cfg.guardar()
            except Exception:
                pass
            self._ajustes["audio_android_inicializado"] = True
            self._guardar_ajustes()
        try:
            app.mez.holgado = bool(app.cfg["sonido_holgado"])
            app.mez.poner_limite(app.cfg["sonidos_a_la_vez"])
        except Exception:
            app.mez.holgado = True
            app.mez.poner_limite("reducido")
        if not pruebas:
            if not app.voz.sapi or app.voz.salida is None:
                app.voz.cambiar(True)
            app.aplicar_volumenes()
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
        from juego import i18n
        self._idioma = i18n.actual()

    # ------------------------------------------------------------------ ciclo
    def paso(self, dt):
        with self._lock:
            if not self._iniciado or self.app is None:
                return self.estado_json()
            dt = max(0.0, min(0.1, float(dt)))
            app = self.app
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
                    self.foco(False)
                elif ev.type == pygame.WINDOWFOCUSGAINED:
                    app.con_foco = True
            self._paso_coche_tactil(dt)
            if app.activo:
                app.paso(dt)
            self._vigilar_cambio_vehiculo()
            return self.estado_json()

    def _vigilar_cambio_vehiculo(self):
        app = self.app
        p = getattr(app, "partida", None)
        veh = p.j.veh if (p is not None and getattr(p, "j", None) is not None) else None
        if veh is not self._veh_previo:
            self._nivel_coche = 0
            self._frenando_mano = False
            self._arrastre_acum = 0.0
            if veh is not None and app.pila and app.pila[-1] is p:
                app.decir(android_menus.resumen_subir_vehiculo(self, veh), False)
            elif veh is None:
                self._soltar_tactil()
            self._veh_previo = veh

    def _objetivo_velocidad_coche(self, p, v, nivel):
        if nivel < 0:
            return -4.5
        if nivel == 0:
            return 0.0
        try:
            vmax = max(8.0, float(p.velocidad_maxima(v)))
        except Exception:
            vmax = 24.0
        tabla = {
            1: min(6.0, vmax * 0.25),
            2: min(11.0, vmax * 0.45),
            3: min(16.5, vmax * 0.65),
            4: min(23.0, vmax * 0.85),
            5: vmax,
        }
        return tabla.get(nivel, vmax)

    def _paso_coche_tactil(self, dt):
        app = self.app
        if app is None or self._contexto() != "coche":
            if self._frenando_mano:
                self._frenando_mano = False
                app.teclas.discard(pygame.K_SPACE)
            return
        p = app.partida
        v = p.j.veh
        if v is None:
            return
        if self._frenando_mano:
            self._t_freno_mano -= dt
            if abs(v.vel) < 0.35 or self._t_freno_mano <= 0.0:
                self._frenando_mano = False
                app.teclas.discard(pygame.K_SPACE)
            else:
                app.teclas.add(pygame.K_SPACE)
                app.teclas.discard(pygame.K_UP)
                app.teclas.discard(pygame.K_DOWN)
            return
        if self._ajustes["modo_conduccion_tactil"] != "niveles" or self._nivel_coche == 0:
            return
        if p.piloto_completo() or p.chofer_conduce():
            self._nivel_coche = 0
            app.teclas.discard(pygame.K_UP)
            app.teclas.discard(pygame.K_DOWN)
            return
        if getattr(v, "motor_apagado", False) or getattr(v, "ardiendo", -1) >= 0:
            self._nivel_coche = 0
            app.teclas.discard(pygame.K_UP)
            app.teclas.discard(pygame.K_DOWN)
            return
        objetivo = self._objetivo_velocidad_coche(p, v, self._nivel_coche)
        if self._nivel_coche > 0:
            if v.vel < objetivo - 0.35:
                app.teclas.add(pygame.K_UP)
                app.teclas.discard(pygame.K_DOWN)
            elif v.vel > objetivo + 1.4:
                app.teclas.discard(pygame.K_UP)
                app.teclas.add(pygame.K_DOWN)
            else:
                app.teclas.discard(pygame.K_UP)
                app.teclas.discard(pygame.K_DOWN)
        else:
            if v.vel > objetivo + 0.25:
                app.teclas.add(pygame.K_DOWN)
                app.teclas.discard(pygame.K_UP)
            else:
                app.teclas.discard(pygame.K_DOWN)

    def foco(self, tiene_foco):
        with self._lock:
            if not self._iniciado or self.app is None:
                return self.estado_json()
            app = self.app
            app.con_foco = bool(tiene_foco)
            if not tiene_foco:
                self._soltar_tactil()
                self._pulsos_temporales.clear()
                app.mando._soltar_todo()
                app.mando._de_combo.clear()
                app.teclas.clear()
                app.voz.callar()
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
            android_menus.cerrar_overlays(self.app)
            cima = self.app.pila[-1] if self.app.pila else None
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
            android_menus.cerrar_overlays(self.app)
            cima = self.app.pila[-1] if self.app.pila else None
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
    def configurar_tactil(self, marcha_auto=None, correr=None, modo_conduccion_tactil=None, paso_giro_libre=None):
        with self._lock:
            if marcha_auto is not None:
                self._ajustes["marcha_auto"] = bool(marcha_auto)
            if correr is not None:
                self._ajustes["correr"] = bool(correr)
                if not self._ajustes["correr"]:
                    self._soltar_tecla(pygame.K_LSHIFT)
            if modo_conduccion_tactil in android_menus.MODOS_CONDUCCION:
                self._ajustes["modo_conduccion_tactil"] = modo_conduccion_tactil
                self._nivel_coche = 0
            if paso_giro_libre in android_menus.PASOS_GIRO_LIBRE:
                self._ajustes["paso_giro_libre"] = int(paso_giro_libre)
            self._guardar_ajustes()
            return self.estado_json()

    def _soltar_tactil(self):
        self._caminando_tactil = False
        self._arrastre_acum = 0.0
        self._nivel_coche = 0
        self._frenando_mano = False
        for k in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_LSHIFT, pygame.K_SPACE):
            self._soltar_tecla(k)

    def _contexto(self, ignorar_overlay=False):
        app = self.app
        if app is None or not app.pila:
            return "menu"
        from juego.menus import Dialogo, EntradaTexto, Menu
        from juego.partida import Partida
        cima = android_menus.pantalla_subyacente(app) if ignorar_overlay else app.pila[-1]
        if cima is None:
            return "menu"
        if isinstance(cima, Menu):
            return "menu"
        if isinstance(cima, Dialogo):
            return "dialogo"
        if isinstance(cima, EntradaTexto):
            return "texto"
        if isinstance(cima, Partida):
            return "coche" if cima.j.veh else "pie"
        nombre = type(cima).__name__
        if nombre == "ExploradorMapa":
            return "mapa"
        if nombre == "PantallaVuelo":
            return "vuelo"
        return "pantalla"

    def _es_conduccion_asistida(self, p, v):
        if p is None or v is None:
            return False
        if v.modelo.get("barco") or v.modelo.get("vuela") or p.mundo.tipo == "mar":
            return False
        return bool(p.modo_asistido())

    def gesto(self, orden, dx=0.0):
        """Traduce un gesto táctil de Kotlin a la acción exacta de Puerto Bravo según el contexto."""
        with self._lock:
            if not self._iniciado or self.app is None:
                return self.estado_json()
            orden = str(orden or "").upper()
            if orden == "MENU":
                orden = "TOQUE3"
            ctx = self._contexto()
            if orden in _GESTOS_MULTIDEDO:
                self._gesto_multidedo(orden, ctx)
            elif ctx == "menu":
                self._gesto_menu(orden)
            elif ctx == "dialogo":
                self._gesto_dialogo(orden)
            elif ctx == "texto":
                self._gesto_texto(orden)
            elif ctx == "mapa":
                self._gesto_mapa(orden)
            elif ctx == "vuelo":
                self._gesto_vuelo(orden)
            elif ctx == "pie":
                self._gesto_pie(orden, float(dx))
            elif ctx == "coche":
                self._gesto_coche(orden, float(dx))
            else:
                self._gesto_pantalla(orden)
            return self.estado_json()

    def _gesto_multidedo(self, orden, ctx):
        app = self.app
        cima = app.pila[-1] if app.pila else None
        en_overlay = bool(cima is not None and getattr(cima, "_es_overlay_android", False))

        # Dentro de un menú propio de Android, mantener navegación estable y salida segura
        if en_overlay:
            ajustable = bool(getattr(cima, "opciones", None) and cima.opciones[cima.i].ajuste)
            if orden in ("ABAJO2", "ABAJO3"):
                self._pulsar_tecla(pygame.K_ESCAPE)
            elif orden == "TOQUE3":
                android_menus.abrir_menu_acciones(self)
            elif orden == "ARRIBA3":
                app.decir(android_menus.ayuda_contextual_android(self, "menu"), True)
            elif orden == "DERECHA2":
                self._pulsar_tecla(pygame.K_RIGHT if ajustable else pygame.K_PAGEDOWN)
            elif orden == "IZQUIERDA2":
                self._pulsar_tecla(pygame.K_LEFT if ajustable else pygame.K_PAGEUP)
            elif orden == "ARRIBA2":
                self._pulsar_tecla(pygame.K_F1)
            elif orden == "TOQUE2":
                self._pulsar_tecla(pygame.K_PERIOD)
            elif orden == "IZQUIERDA3":
                self._pulsar_tecla(pygame.K_HOME)
            elif orden == "DERECHA3":
                self._pulsar_tecla(pygame.K_END)
            return

        accion = self._ajustes["gestos"].get(orden, android_menus.GESTOS_DEFECTO.get(orden, ""))
        self._ejecutar_accion_gesto(accion, ctx)

    def _ejecutar_accion_gesto(self, accion, ctx):
        app = self.app
        p = getattr(app, "partida", None)
        cima = app.pila[-1] if app.pila else None

        if accion == "acciones":
            self._soltar_tactil()
            android_menus.abrir_menu_acciones(self)
            return
        if accion == "ayudas":
            self._soltar_tactil()
            android_menus.abrir_menu_ayudas(self)
            return
        if accion == "ayuda_f1":
            if ctx == "menu" and cima and cima.opciones and cima.opciones[cima.i].ayuda:
                self._pulsar_tecla(pygame.K_F1)
            else:
                app.decir(android_menus.ayuda_contextual_android(self, ctx), True)
            return
        if accion in ("pausa", "volver"):
            self._soltar_tactil()
            self._pulsar_tecla(pygame.K_ESCAPE)
            return
        if accion == "repetir":
            if ctx == "dialogo" or ctx == "texto":
                self._pulsar_tecla(pygame.K_UP)
            elif ctx == "mapa":
                self._pulsar_tecla(pygame.K_n)
            elif ctx == "vuelo":
                self._pulsar_tecla(pygame.K_RETURN)
            else:
                self._pulsar_tecla(pygame.K_PERIOD)
            return
        if accion == "gps_vel":
            if ctx == "menu":
                if cima and cima.opciones and cima.opciones[cima.i].ayuda:
                    self._pulsar_tecla(pygame.K_F1)
                else:
                    app.decir(android_menus.ayuda_contextual_android(self, "menu"), True)
            elif ctx == "dialogo":
                app.decir(android_menus.ayuda_contextual_android(self, "dialogo"), True)
            elif ctx == "texto":
                app.decir(android_menus.ayuda_contextual_android(self, "texto"), True)
            elif ctx == "mapa":
                self._pulsar_tecla(pygame.K_d)
            elif ctx == "vuelo":
                self._pulsar_tecla(pygame.K_HOME)
            elif ctx == "coche":
                self._pulsar_tecla(pygame.K_w)
            elif ctx == "pie":
                self._pulsar_tecla(pygame.K_g if (p and p.gps) else pygame.K_c)
            else:
                app.decir(android_menus.ayuda_contextual_android(self, ctx), True)
            return
        if accion == "radar_sig":
            if ctx == "menu":
                ajustable = bool(cima and cima.opciones and cima.opciones[cima.i].ajuste)
                self._pulsar_tecla(pygame.K_RIGHT if ajustable else pygame.K_PAGEDOWN)
            elif ctx == "vuelo":
                self._pulsar_tecla(pygame.K_TAB)
            else:
                self._pulsar_tecla(pygame.K_TAB)
            return
        if accion == "radar_ant":
            if ctx == "menu":
                ajustable = bool(cima and cima.opciones and cima.opciones[cima.i].ajuste)
                self._pulsar_tecla(pygame.K_LEFT if ajustable else pygame.K_PAGEUP)
            elif ctx == "vuelo":
                self._pulsar_tecla(pygame.K_n)
            else:
                self._pulsar_tecla(pygame.K_TAB, pygame.KMOD_SHIFT)
            return
        if accion == "extra_izq":
            if ctx == "coche" and p and p.j.veh:
                if p.j.veh.modelo.get("vuela"):
                    self._pulsar_tecla(pygame.K_a)
                else:
                    self._pulsar_tecla(pygame.K_a, pulso_seg=0.45)
            elif ctx == "pie":
                self._soltar_tactil()
                self._pulsar_tecla(pygame.K_m)
            elif ctx == "mapa":
                self._pulsar_tecla(pygame.K_HOME)
            elif ctx == "menu":
                self._pulsar_tecla(pygame.K_HOME)
            elif ctx == "vuelo":
                self._pulsar_tecla(pygame.K_n)
            else:
                self._pulsar_tecla(pygame.K_LEFT)
            return
        if accion == "extra_der":
            if ctx == "coche" and p and p.j.veh:
                if p.j.veh.modelo.get("vuela"):
                    self._pulsar_tecla(pygame.K_d)
                else:
                    self._pulsar_tecla(pygame.K_d, pulso_seg=0.45)
            elif ctx == "pie":
                self._pulsar_tecla(pygame.K_SPACE)
            elif ctx == "mapa":
                self._pulsar_tecla(pygame.K_n)
            elif ctx == "menu":
                self._pulsar_tecla(pygame.K_END)
            elif ctx == "vuelo":
                self._pulsar_tecla(pygame.K_TAB)
            else:
                self._pulsar_tecla(pygame.K_RIGHT)
            return

        # Atajos directos personalizables
        mapa_directo = {
            "donde_estoy": pygame.K_c,
            "estado": pygame.K_v,
            "movil": pygame.K_m,
            "atacar": pygame.K_SPACE,
            "fijar_enemigo": pygame.K_q,
            "piloto": pygame.K_y,
            "escaner_delante": pygame.K_w,
            "guardar_rapido": pygame.K_F5,
            "vehiculo": pygame.K_f,
        }
        if accion in mapa_directo:
            if accion in ("movil", "vehiculo"):
                self._soltar_tactil()
            self._pulsar_tecla(mapa_directo[accion])

    def _gesto_menu(self, o):
        if o in ("DERECHA", "ABAJO"):
            self._pulsar_tecla(pygame.K_DOWN)
        elif o in ("IZQUIERDA", "ARRIBA"):
            self._pulsar_tecla(pygame.K_UP)
        elif o == "DOBLE":
            self._pulsar_tecla(pygame.K_RETURN)

    def _gesto_dialogo(self, o):
        if o in ("DOBLE", "DERECHA", "ABAJO"):
            self._pulsar_tecla(pygame.K_RETURN)
        elif o == "IZQUIERDA":
            self._pulsar_tecla(pygame.K_LEFT)
        elif o == "ARRIBA":
            self._pulsar_tecla(pygame.K_UP)
        elif o == "TOCAR":
            self._pulsar_tecla(pygame.K_SPACE)

    def _gesto_texto(self, o):
        cima = self.app.pila[-1]
        if o == "DOBLE":
            if not android_host.pedir_texto_nativo(cima.titulo, cima.texto, cima.maximo, cima.secreto):
                self._pulsar_tecla(pygame.K_RETURN)
        elif o == "DERECHA":
            self._pulsar_tecla(pygame.K_TAB)
        elif o == "IZQUIERDA":
            self._pulsar_tecla(pygame.K_TAB, pygame.KMOD_SHIFT)
        elif o == "ABAJO":
            android_menus.abrir_propuestas_texto(self, cima)
        elif o == "ARRIBA":
            if cima.texto or not cima.propuestas():
                self._pulsar_tecla(pygame.K_RETURN)
            else:
                self.app.decir("Está vacío. Doble toque abre el teclado de Android o desliza abajo para ver propuestas.", True)

    def _gesto_mapa(self, o):
        mapa = {
            "ARRIBA": pygame.K_UP,
            "ABAJO": pygame.K_DOWN,
            "IZQUIERDA": pygame.K_LEFT,
            "DERECHA": pygame.K_RIGHT,
            "DOBLE": pygame.K_RETURN,
            "TOCAR": pygame.K_d,
        }
        if o in mapa:
            self._pulsar_tecla(mapa[o])

    def _gesto_vuelo(self, o):
        mapa = {
            "ARRIBA": pygame.K_UP,
            "ABAJO": pygame.K_DOWN,
            "IZQUIERDA": pygame.K_LEFT,
            "DERECHA": pygame.K_RIGHT,
            "DOBLE": pygame.K_RETURN,
            "TOCAR": pygame.K_RETURN,
        }
        if o in mapa:
            self._pulsar_tecla(mapa[o])

    def _iniciar_marcha_pie(self, tecla_dir):
        self._soltar_tactil()
        self._caminando_tactil = True
        self._dir_brujula = tecla_dir
        if self._correr:
            self._pulsar_tecla(pygame.K_LSHIFT, mantener=True)
        self._pulsar_tecla(tecla_dir, mantener=True)

    def _gesto_pie(self, o, dx):
        p = self.app.partida
        brujula = bool(p and self.app.cfg["movimiento"] == "brujula")
        if o == "MANTENER":
            self._iniciar_marcha_pie(self._dir_brujula if brujula else pygame.K_UP)
        elif o == "SOLTAR":
            self._soltar_tactil()
        elif o == "ARRASTRE":
            if not brujula:
                self._arrastre_acum += dx
                if abs(self._arrastre_acum) >= 48.0:
                    k = pygame.K_RIGHT if self._arrastre_acum > 0 else pygame.K_LEFT
                    self._arrastre_acum = 0.0
                    self._pulsar_tecla(k)
        elif o == "ARRIBA":
            if self._marcha_auto:
                if self._caminando_tactil and self._dir_brujula == pygame.K_UP:
                    self._soltar_tactil()
                    self.app.son("menu_atras")
                else:
                    self._iniciar_marcha_pie(pygame.K_UP)
            else:
                self._dir_brujula = pygame.K_UP
                if self._correr:
                    self._pulsar_tecla(pygame.K_LSHIFT, pulso_seg=0.32)
                self._pulsar_tecla(pygame.K_UP, pulso_seg=0.32)
        elif o == "ABAJO":
            if self._caminando_tactil and not brujula:
                self._soltar_tactil()
                self.app.son("menu_atras")
            elif brujula:
                if self._marcha_auto:
                    if self._caminando_tactil and self._dir_brujula == pygame.K_DOWN:
                        self._soltar_tactil()
                        self.app.son("menu_atras")
                    else:
                        self._iniciar_marcha_pie(pygame.K_DOWN)
                else:
                    self._dir_brujula = pygame.K_DOWN
                    if self._correr:
                        self._pulsar_tecla(pygame.K_LSHIFT, pulso_seg=0.32)
                    self._pulsar_tecla(pygame.K_DOWN, pulso_seg=0.32)
            else:
                self._pulsar_tecla(pygame.K_c)
        elif o in ("IZQUIERDA", "DERECHA"):
            k = pygame.K_LEFT if o == "IZQUIERDA" else pygame.K_RIGHT
            if brujula:
                if self._marcha_auto:
                    if self._caminando_tactil and self._dir_brujula == k:
                        self._soltar_tactil()
                        self.app.son("menu_atras")
                    else:
                        self._iniciar_marcha_pie(k)
                else:
                    self._dir_brujula = k
                    if self._correr:
                        self._pulsar_tecla(pygame.K_LSHIFT, pulso_seg=0.32)
                    self._pulsar_tecla(k, pulso_seg=0.32)
            else:
                # Modo relativo/giro: pulsación limpia de 45° sin tecla retenida
                self._pulsar_tecla(k)
        elif o == "TOCAR":
            # Nunca dispara ni golpea por accidente: solo detiene la marcha o calla la voz
            if self._caminando_tactil:
                self._soltar_tactil()
                self.app.son("menu_atras")
            elif p and getattr(p, "paseo_auto", False):
                p.parar_paseo("Te detienes.")
                self.app.son("menu_atras")
            else:
                self.app.voz.callar()
        elif o == "DOBLE":
            self._soltar_tactil()
            self._pulsar_tecla(pygame.K_RETURN)

    def _girar_vehiculo_libre(self, p, v, delta_grados, anunciar_siempre=True):
        from juego import mundo as M
        antes = M.cardinal(v.rumbo)
        v.rumbo = (float(v.rumbo) + float(delta_grados)) % 360.0
        v.dir = M.dir_de_rumbo(v.rumbo)
        despues = M.cardinal(v.rumbo)
        if anunciar_siempre:
            self.app.decir(f"{despues.capitalize()}, {int(round(v.rumbo)) % 360} grados.", True)
        elif despues != antes:
            self.app.decir(despues.capitalize(), True)

    def _gesto_coche(self, o, dx):
        p = self.app.partida
        v = p.j.veh if p else None
        asistida = self._es_conduccion_asistida(p, v)
        modo_vel = self._ajustes["modo_conduccion_tactil"]

        if o == "MANTENER":
            self._frenando_mano = False
            self._arrastre_acum = 0.0
            if modo_vel == "pedal" or self._nivel_coche == 0:
                self._caminando_tactil = True
                self._pulsar_tecla(pygame.K_UP, mantener=True)
        elif o == "SOLTAR":
            self._arrastre_acum = 0.0
            if self._caminando_tactil:
                self._caminando_tactil = False
                self._soltar_tecla(pygame.K_UP)
        elif o == "ARRASTRE":
            # En conducción asistida se bloquea el arrastre para no disparar intermitentes por error
            if not asistida and v is not None:
                self._girar_vehiculo_libre(p, v, dx * 0.45, anunciar_siempre=False)
        elif o == "ARRIBA":
            self._frenando_mano = False
            self._soltar_tecla(pygame.K_SPACE)
            if v is not None and getattr(v, "motor_apagado", False):
                self._pulsar_tecla(pygame.K_UP, pulso_seg=0.15)
                return
            if modo_vel == "niveles" and p is not None and v is not None:
                if p.piloto_completo():
                    self._pulsar_tecla(pygame.K_y)
                if self._nivel_coche < 0:
                    self._nivel_coche = 0
                    self.app.teclas.discard(pygame.K_DOWN)
                    self.app.decir("Parado.", True)
                elif self._nivel_coche < 5:
                    self._nivel_coche += 1
                    kmh = int(round(self._objetivo_velocidad_coche(p, v, self._nivel_coche) * 3.6))
                    self.app.decir(f"Nivel {self._nivel_coche}, {kmh} kilómetros por hora.", True)
                else:
                    kmh = int(round(self._objetivo_velocidad_coche(p, v, 5) * 3.6))
                    self.app.decir(f"Velocidad máxima, {kmh} kilómetros por hora.", True)
            else:
                self._pulsar_tecla(pygame.K_UP, pulso_seg=0.65)
        elif o == "ABAJO":
            self._frenando_mano = False
            self._soltar_tecla(pygame.K_SPACE)
            self._caminando_tactil = False
            self._soltar_tecla(pygame.K_UP)
            if modo_vel == "niveles" and p is not None and v is not None:
                if p.piloto_completo():
                    self._pulsar_tecla(pygame.K_y)
                if self._nivel_coche > 1:
                    self._nivel_coche -= 1
                    kmh = int(round(self._objetivo_velocidad_coche(p, v, self._nivel_coche) * 3.6))
                    self._pulsar_tecla(pygame.K_DOWN, pulso_seg=0.25)
                    self.app.decir(f"Nivel {self._nivel_coche}, {kmh} kilómetros por hora.", True)
                elif self._nivel_coche == 1:
                    self._nivel_coche = 0
                    self._frenando_mano = True
                    self._t_freno_mano = 1.2
                    self.app.decir("Frenando.", True)
                elif self._nivel_coche == 0:
                    self._nivel_coche = -1
                    self.app.decir("Marcha atrás.", True)
                else:
                    self.app.decir("Ya vas marcha atrás. Toca la pantalla para frenar.", True)
            else:
                self._pulsar_tecla(pygame.K_DOWN, pulso_seg=0.75)
        elif o in ("IZQUIERDA", "DERECHA"):
            if asistida:
                self._pulsar_tecla(pygame.K_LEFT if o == "IZQUIERDA" else pygame.K_RIGHT)
            elif v is not None:
                paso = float(self._ajustes["paso_giro_libre"])
                self._girar_vehiculo_libre(p, v, -paso if o == "IZQUIERDA" else paso, anunciar_siempre=True)
        elif o == "TOCAR":
            en_movimiento = bool(v is not None and abs(v.vel) > 0.4) or self._nivel_coche != 0
            self._soltar_tactil()
            if p is not None and p.piloto_completo():
                self._pulsar_tecla(pygame.K_y)
            if en_movimiento:
                self._frenando_mano = True
                self._t_freno_mano = 1.8
                self._pulsar_tecla(pygame.K_SPACE, mantener=True)
                self.app.decir("Freno de mano.", True)
            else:
                self.app.voz.callar()
        elif o == "DOBLE":
            self._soltar_tactil()
            self._pulsar_tecla(pygame.K_f)

    def _gesto_pantalla(self, o):
        mapa = {
            "ARRIBA": pygame.K_UP,
            "ABAJO": pygame.K_DOWN,
            "IZQUIERDA": pygame.K_LEFT,
            "DERECHA": pygame.K_RIGHT,
            "DOBLE": pygame.K_RETURN,
            "TOCAR": pygame.K_SPACE,
        }
        if o == "MANTENER":
            self._pulsar_tecla(pygame.K_UP, mantener=True)
        elif o == "SOLTAR":
            self._soltar_tactil()
        elif o in mapa:
            self._pulsar_tecla(mapa[o])

    # ------------------------------------------------------------------ panel completo de acciones rápidas
    def _categorias_acciones(self, ctx=None, solo_contexto=False):
        """Construye las categorías de acciones rápidas adaptadas al contexto subyacente."""
        if ctx is None:
            ctx = self._contexto(ignorar_overlay=True)
        S = pygame.KMOD_SHIFT
        C = pygame.KMOD_CTRL

        def a(nombre, pista, key, mod=0, pulso=0.0, callback=None):
            item = {"nombre": nombre, "pista": pista, "key": int(key), "mod": int(mod), "pulso": float(pulso)}
            if callback is not None:
                item["callback"] = callback
            return item

        categorias = []
        if ctx == "texto":
            cima = android_menus.pantalla_subyacente(self.app)
            acciones_txt = [
                a("Escribir con teclado de Android", "Abre el teclado táctil del teléfono.", 0,
                  callback=lambda: android_host.pedir_texto_nativo(cima.titulo, cima.texto, cima.maximo, cima.secreto) if cima else None),
                a("Elegir propuesta de la lista", "Muestra las propuestas disponibles en un menú hablado.", 0,
                  callback=lambda: android_menus.abrir_propuestas_texto(self, cima) if cima else None),
                a("Aceptar texto actual", "Confirma lo escrito.", pygame.K_RETURN),
                a("Leer lo escrito", "Escucha el texto actual.", pygame.K_UP),
                a("Borrar último carácter", "Elimina la última letra.", pygame.K_BACKSPACE),
                a("Pegar del portapapeles", "Pega el texto copiado.", pygame.K_v, C),
                a("Cancelar", "Cierra sin guardar cambios.", pygame.K_ESCAPE),
            ]
            categorias.append({"titulo": "Acciones del cuadro de texto", "acciones": acciones_txt})
            return categorias

        if ctx == "mapa":
            categorias.append({
                "titulo": "Explorador de mapa",
                "acciones": [
                    a("Marcar este punto en el GPS", "Fija el destino del cursor en tu GPS.", pygame.K_RETURN),
                    a("Descripción del punto", "Describe el lugar o barrio bajo el cursor.", pygame.K_n),
                    a("Distancia desde tu posición", "Dice a cuántos metros está el cursor de ti.", pygame.K_d),
                    a("Volver el cursor a tu posición", "Centra el cursor donde estás ahora.", pygame.K_HOME),
                    a("Siguiente lugar cercano", "Recorre los lugares junto al cursor.", pygame.K_TAB),
                    a("Lugar cercano anterior", "Retrocede en los lugares junto al cursor.", pygame.K_TAB, S),
                    a("Salir del explorador", "Vuelve a la partida.", pygame.K_ESCAPE),
                ],
            })
            return categorias

        if ctx == "vuelo":
            categorias.append({
                "titulo": "Travesía aérea",
                "acciones": [
                    a("Estado del vuelo", "Dice rumbo, altitud, distancia, viento y combustible.", pygame.K_RETURN),
                    a("Piloto automático", "Activa o quita el piloto automático en vuelo.", pygame.K_TAB),
                    a("Acelerar o ritmo normal", "Cambia la velocidad de la travesía.", pygame.K_n),
                    a("Repetir torre de control", "Vuelve a oír el último mensaje de la torre.", pygame.K_HOME),
                    a("Subir 100 metros", "Aumenta la altitud.", pygame.K_UP),
                    a("Bajar 100 metros", "Reduce la altitud.", pygame.K_DOWN),
                    a("Menú de vuelo", "Cambiar destino, aproximación o aterrizaje guiado.", pygame.K_ESCAPE),
                ],
            })
            return categorias

        if ctx == "menu":
            cima = android_menus.pantalla_subyacente(self.app)
            es_aj = bool(cima and getattr(cima, "opciones", None) and cima.opciones[cima.i].ajuste)
            acciones_menu = []
            if es_aj:
                acciones_menu.extend([
                    a("Subir o siguiente valor", "Cambia al siguiente valor del ajuste seleccionado.", pygame.K_RIGHT),
                    a("Bajar o valor anterior", "Cambia al valor anterior del ajuste seleccionado.", pygame.K_LEFT),
                ])
            acciones_menu.extend([
                a("Ayuda de esta opción", "Escucha qué hace la opción elegida.", pygame.K_F1),
                a("Elegir cantidad", "Compra o usa varias unidades de una vez.", pygame.K_RETURN, S),
            ])
            if not es_aj:
                acciones_menu.extend([
                    a("Subir valor", "Aumenta o cambia el ajuste actual.", pygame.K_RIGHT),
                    a("Bajar valor", "Disminuye el ajuste actual.", pygame.K_LEFT),
                ])
            acciones_menu.extend([
                a("Ir al principio", "Salta a la primera opción.", pygame.K_HOME),
                a("Ir al final", "Salta a la última opción.", pygame.K_END),
                a("Repetir opción", "Vuelve a leer la opción actual.", pygame.K_PERIOD),
                a("Volver", "Cierra este menú.", pygame.K_ESCAPE),
            ])
            categorias.append({"titulo": "Acciones del menú", "acciones": acciones_menu})
            if solo_contexto:
                categorias.append({
                    "titulo": "Historial de voz y ayuda",
                    "acciones": [
                        a("Repetir último mensaje", "Vuelve a oír el último aviso.", pygame.K_PERIOD),
                        a("Mensaje anterior", "Retrocede en el historial de voz.", pygame.K_PAGEUP),
                        a("Mensaje siguiente", "Avanza en el historial de voz.", pygame.K_PAGEDOWN),
                        a("Guía táctil de esta pantalla", "Explica los gestos táctiles actuales.", 0,
                          callback=lambda: self.app.decir(android_menus.ayuda_contextual_android(self, ctx), True)),
                    ],
                })
                return categorias
        elif ctx == "coche":
            categorias.append({
                "titulo": "Al volante",
                "acciones": [
                    a("Subir o bajar del vehículo", "Baja o aterriza el vehículo actual.", pygame.K_f),
                    a("Interactuar / Entrar", "Entra en un lugar o acepta.", pygame.K_RETURN),
                    a("Piloto automático GPS", "Conduce automáticamente siguiendo el GPS.", pygame.K_y),
                    a("Estilo del piloto", "Normal, con prisa, mucha prisa o temerario.", pygame.K_y, S),
                    a("Conducción asistida / libre", "Alterna entre asistida y libre.", pygame.K_F2),
                    a("Velocidad fija / Crucero", "Fija o suelta la velocidad actual.", pygame.K_END),
                    a("Velocidad / Altura", "Dice tu velocidad actual o altura.", pygame.K_w),
                    a("Estado del vehículo", "Combustible, averías y mejoras.", pygame.K_w, S),
                    a("Arrancar o apagar motor", "Enciende o apaga el motor.", pygame.K_e, S),
                    a("Subir marcha manual", "Sube una marcha si llevas cambio manual.", pygame.K_UP, S),
                    a("Bajar marcha manual", "Baja una marcha si llevas cambio manual.", pygame.K_DOWN, S),
                    a("Radio siguiente", "Cambia de emisora o canción de Mi música.", pygame.K_r),
                    a("Apagar radio", "Silencia la radio.", pygame.K_r, S),
                    a("Claxon / Torre aérea", "Toca el claxon o habla con la torre.", pygame.K_h),
                    a("Sirena / Pescar", "Activa la sirena o pesca en el mar.", pygame.K_p),
                    a("Ventanillas", "Sube o baja las ventanillas.", pygame.K_p, S),
                    a("Nitro", "Activa el impulso de nitro.", pygame.K_s),
                    a("Paracaídas", "Salta en paracaídas en vuelo.", pygame.K_s, S),
                    a("Media vuelta", "Da media vuelta en la calle.", pygame.K_u),
                    a("Cambiar de carril / Bajar altura", "Cambia de carril en coche o baja altura volando.", pygame.K_a, 0, 0.45),
                    a("Arrimarte a la acera / Subir altura", "Te aparta al arcén o sube altura volando.", pygame.K_d, 0, 0.45),
                    a("Trabajo del vehículo", "Empieza o termina un trabajo.", pygame.K_j),
                    a("Disparar desde vehículo", "Dispara desde la ventanilla.", pygame.K_LCTRL),
                    a("Freno de mano", "Detiene el vehículo en seco.", pygame.K_SPACE, 0, 0.5),
                ],
            })
        elif ctx == "pantalla":
            categorias.append({
                "titulo": "Acciones de esta pantalla",
                "acciones": [
                    a("Aceptar / Confirmar", "Pulsa Intro en esta pantalla.", pygame.K_RETURN),
                    a("Acción principal (Espacio)", "Dispara, pulsa o acciona Espacio.", pygame.K_SPACE),
                    a("Siguiente elemento (Tab)", "Avanza al siguiente elemento.", pygame.K_TAB),
                    a("Elemento anterior", "Retrocede al elemento anterior.", pygame.K_TAB, S),
                    a("Ayuda de esta pantalla", "Escucha las instrucciones táctiles.", pygame.K_F1),
                    a("Volver / Salir", "Cierra esta pantalla.", pygame.K_ESCAPE),
                ],
            })
        else:
            categorias.append({
                "titulo": "Acciones principales",
                "acciones": [
                    a("Interactuar / Entrar", "Entra en un sitio, habla o recoge.", pygame.K_RETURN),
                    a("Abrir móvil", "Contactos, mensajes, banco, trabajos, decisiones.", pygame.K_m),
                    a("Abrir portátil", "Acceso al ordenador portátil.", pygame.K_m, S),
                    a("Subir o bajar vehículo", "Sube al vehículo más cercano.", pygame.K_f),
                    a("Lista de lugares", "Busca cualquier sitio de la ciudad.", pygame.K_l),
                    a("Marcar radar en GPS", "Marca como destino lo último del radar.", pygame.K_b),
                    a("Caminar solo al GPS", "Camina automáticamente hasta tu destino.", pygame.K_u),
                    a("Hablar con persona", "Habla con quien tengas al lado.", pygame.K_j),
                    a("Atacar / Disparar", "Usa tu arma o golpea de forma segura.", pygame.K_SPACE),
                    a("Guardar rápido", "Guarda tu partida al instante.", pygame.K_F5),
                    a("Agacharse / Levantarse", "Sigilo o postura normal.", pygame.K_x),
                    a("Modo de movimiento a pie", "Alterna entre brújula y con giros.", pygame.K_F3),
                    a("Menú de pausa", "Pausa, guardar, opciones y salir.", pygame.K_ESCAPE),
                ],
            })

        categorias.extend([
            {
                "titulo": "Orientarse y escáner",
                "acciones": [
                    a("Dónde estoy", "Calle, barrio, rumbo y destino.", pygame.K_c),
                    a("Estado: salud, dinero y arma", "Resumen completo de tu personaje.", pygame.K_v),
                    a("Necesidades", "Hambre, sed, sueño e higiene.", pygame.K_v, S),
                    a("Hacia dónde miro", "Rumbo exacto y tono del norte.", pygame.K_k),
                    a("Hora y clima", "Hora, día y tiempo meteorológico.", pygame.K_t),
                    a("Descripción del lugar", "Describe el entorno actual.", pygame.K_n),
                    a("Siguiente cruce", "Qué calle viene y a cuántos metros.", pygame.K_n, S),
                    a("Radar siguiente", "Siguiente lugar u objeto cercano.", pygame.K_TAB),
                    a("Radar anterior", "Elemento anterior del radar.", pygame.K_TAB, S),
                    a("Escáner delante", "Qué hay frente a ti.", pygame.K_w),
                    a("Escáner izquierda", "Qué hay a tu izquierda.", pygame.K_a),
                    a("Escáner detrás", "Qué hay detrás de ti.", pygame.K_s),
                    a("Escáner derecha", "Qué hay a tu derecha.", pygame.K_d),
                    a("Dónde está mi vehículo", "Ubica y marca tu vehículo en el GPS.", pygame.K_l, S),
                ],
            },
            {
                "titulo": "Destinos, GPS y mapa",
                "acciones": [
                    a("Lista de lugares", "Elige un destino en toda la ciudad.", pygame.K_l),
                    a("Repetir indicación GPS", "Distancia y dirección al destino.", pygame.K_g),
                    a("Cancelar GPS", "Quita la ruta actual del GPS.", pygame.K_g, S),
                    a("Marcar radar en GPS", "Fija lo último del radar como destino.", pygame.K_b),
                    a("Objetivo de misión", "Recuerda tu objetivo actual.", pygame.K_o),
                    a("Modo de baliza GPS", "Cambia el tipo de guía sonora.", pygame.K_F4),
                    a("Explorador de mapa", "Recorre la ciudad libremente por audio.", pygame.K_F9),
                    a("Caminar solo", "Camina siguiendo el GPS.", pygame.K_u),
                    a("Piloto GPS", "Conduce automáticamente al destino.", pygame.K_y),
                ],
            },
            {
                "titulo": "Armas y combate",
                "acciones": [
                    a("Atacar / Disparar", "Usa tu arma o golpea.", pygame.K_SPACE),
                    a("Fijar enemigo", "Apunta al enemigo más cercano.", pygame.K_q),
                    a("Estado del enemigo fijado", "Salud y distancia del objetivo.", pygame.K_HOME),
                    a("Recargar arma", "Recarga el cargador actual.", pygame.K_r),
                    a("Arma siguiente", "Cambia al siguiente arma.", pygame.K_COMMA),
                    a("Arma anterior", "Cambia al arma anterior.", pygame.K_COMMA, S),
                    a("Lista de armas", "Abre el inventario de armas.", pygame.K_i),
                    a("Guardar arma", "Funda el arma en la mano.", pygame.K_0),
                    a("Usar botiquín", "Cura tus heridas.", pygame.K_z),
                    a("Atracar / Desarmar", "Atraca a un peatón o desarma.", pygame.K_e),
                    a("Gritar", "Grita o intimida.", pygame.K_h),
                    a("Rendirse ante la policía", "Levanta las manos para entregarte.", pygame.K_h, S),
                ],
            },
            {
                "titulo": "Móvil, gente y radio",
                "acciones": [
                    a("Móvil", "Abre tu teléfono móvil.", pygame.K_m),
                    a("Portátil", "Abre el ordenador portátil.", pygame.K_m, S),
                    a("Hablar", "Habla con la persona de al lado.", pygame.K_j),
                    a("Compañero / Jugador", "Órdenes al acompañante o mirar jugador.", pygame.K_j, S),
                    a("Chat multijugador", "Escribe un mensaje a otros jugadores.", pygame.K_F10),
                    a("Reproductor / Radio", "Enciende auriculares o apaga radio.", pygame.K_r, S),
                    a("Pescar / Sirena", "Pesca en el mar o activa sirena.", pygame.K_p),
                ],
            },
            {
                "titulo": "Historial de voz y ayuda",
                "acciones": [
                    a("Repetir último mensaje", "Vuelve a oír el último aviso.", pygame.K_PERIOD),
                    a("Mensaje anterior", "Retrocede en el historial de voz.", pygame.K_PAGEUP),
                    a("Mensaje siguiente", "Avanza en el historial de voz.", pygame.K_PAGEDOWN),
                    a("Primer mensaje", "Va al inicio del historial.", pygame.K_PAGEUP, C),
                    a("Último mensaje", "Va al mensaje más reciente.", pygame.K_PAGEDOWN, C),
                    a("Chat anterior", "Mensaje anterior de jugadores/servidor.", pygame.K_PAGEUP, S),
                    a("Chat siguiente", "Mensaje siguiente de jugadores/servidor.", pygame.K_PAGEDOWN, S),
                    a("Guía táctil de esta pantalla", "Explica los gestos táctiles actuales.", 0,
                      callback=lambda: self.app.decir(android_menus.ayuda_contextual_android(self, ctx), True)),
                    a("Marca en el registro", "Añade una marca al log de diagnóstico.", pygame.K_F12),
                ],
            },
        ])
        return categorias

    def acciones_rapidas_json(self):
        """Devuelve en JSON las categorías y acciones rápidas (sin callbacks internos)."""
        with self._lock:
            cats = self._categorias_acciones()
            limpias = [
                {
                    "titulo": c["titulo"],
                    "acciones": [
                        {k: v for k, v in it.items() if k != "callback"}
                        for it in c["acciones"]
                    ],
                }
                for c in cats
            ]
            return json.dumps(limpias, ensure_ascii=False)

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
            if ext in (".pbs", ".json"):
                from juego import cifrado, menus_partidas
                datos = cifrado.leer_json(ruta_origen)
                es_partida = isinstance(datos, dict) and any(
                    clave in datos for clave in ("jugador", "j", "version_guardado", "dinero")
                )
                if ext == ".pbs" or es_partida:
                    if not isinstance(datos, dict) or not isinstance(datos.get("jugador"), dict) or not datos["jugador"]:
                        return "No se pudo importar. Partida no válida."
                    from juego.partida import migrar
                    datos = migrar(datos)
                    # El motor solo enumera nombres canónicos. Nunca reemplazar una ranura ocupada.
                    preferida = Path(nombre).stem.removeprefix("partida_")
                    orden = sorted(menus_partidas.NUMERADAS, key=lambda n: n != preferida)
                    libre = next((n for n in orden if menus_partidas.ranura_libre(n)), None)
                    if libre is None:
                        return "No hay ranuras libres. No se ha sustituido ninguna partida."
                    datos["ranura"] = libre
                    destino = menus_partidas._archivo(libre, ext)
                    cifrado.escribir_json(destino, datos, cifrado=ext == ".pbs")
                    return f"Partida importada en la ranura {libre}."
            if ext == ".pbm":
                dest = os.path.join(self._carpeta_data, "mods", nombre)
                shutil.copy2(ruta_origen, dest)
                return f"Mod importado: {nombre}. Reinicia para aplicarlo."
            if ext == ".json":
                dest = os.path.join(self._carpeta_data, "mods", nombre)
                shutil.copy2(ruta_origen, dest)
                return f"Mod importado: {nombre}. Reinicia para aplicarlo."
            if ext == ".zip":
                from importar_audio import importar
                return importar(self.app, ruta_origen, Path(nombre).stem)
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
            gesto = (
                "Desliza mueve · Doble toque elige · 2 dedos lados ajusta · 3 dedos arriba ayudas"
                if es_ajustable else
                "Desliza mueve · Doble toque elige · 2 dedos abajo volver · 3 dedos toque acciones"
            )
        elif isinstance(cima, Dialogo):
            titulo = "Escena"
            if 0 <= cima.i < len(cima.lineas):
                quien, _ = cima.lineas[cima.i]
                principal = str(quien)
                posicion = f"{cima.i + 1} / {len(cima.lineas)}"
            gesto = "Doble toque o derecha avanza · Izquierda anterior · 2 dedos abajo saltar"
        elif isinstance(cima, EntradaTexto):
            if cima is not self._ultima_entrada_obj:
                self._ultima_entrada_obj = cima
                self._entrada_id += 1
            titulo = str(cima.titulo)
            principal = ("*" * len(cima.texto)) if cima.secreto else (cima.texto or "(vacío)")
            posicion = f"{len(cima.texto)} / {cima.maximo}"
            gesto = "Doble toque teclado · Abajo propuestas · Arriba aceptar · 2 dedos abajo cancelar"
            entrada = {
                "id": self._entrada_id,
                "titulo": str(cima.titulo),
                "texto": str(cima.texto),
                "maximo": int(cima.maximo),
                "secreto": bool(cima.secreto),
                "propuestas": cima.propuestas()[:20],
            }
        elif ctx == "mapa":
            titulo = "Explorador de mapa"
            principal = str(app.texto_ventana() or titulo)
            gesto = "Desliza mueve cursor · 2 dedos lados lugares · Doble toque GPS · 2 dedos abajo salir"
        elif ctx == "vuelo":
            titulo = "Travesía aérea"
            principal = str(app.texto_ventana() or titulo)
            gesto = "Arriba/Abajo altitud · Lados virar · 2 dedos der piloto · 2 dedos abajo menú vuelo"
        elif isinstance(cima, Partida):
            j = cima.j
            titulo = "Al volante" if j.veh else "Puerto Bravo"
            try:
                principal = str(cima.mundo.describir(j.x, j.y))
            except Exception:
                principal = titulo
            posicion = baja_vision.estado_txt(app)
            if j.veh:
                vel_pista = (
                    "Arriba/Abajo niveles velocidad"
                    if self._ajustes["modo_conduccion_tactil"] == "niveles"
                    else "Mantén acelera · Abajo frena"
                )
                gesto = f"{vel_pista} · Toque freno mano · Doble toque bajar · 3 dedos arriba ayudas"
            else:
                gesto = "Mantén o desliza andar · Toque parar · Doble toque entrar · 3 dedos toque acciones · 3 dedos arriba ayudas"
        else:
            titulo = type(cima).__name__ if cima is not None else NOMBRE
            principal = app.texto_ventana()
            gesto = "3 dedos toque acciones · 3 dedos arriba ayudas · 2 dedos abajo volver"

        detalle = str(app.texto_ventana() or "")
        return json.dumps({
            "activo": bool(app.activo),
            "idioma": i18n.actual(),
            "contexto": ctx,
            "titulo": titulo,
            "principal": principal,
            "posicion": posicion,
            "detalle": detalle,
            "gesto": pistas_android.pista(i18n.actual(), ctx, es_ajustable, self._ajustes["modo_conduccion_tactil"], gesto),
            "menus": menus,
            "indice_menu": indice_menu,
            "es_ajustable": es_ajustable,
            "entrada_texto": entrada,
            "brujula": self._brujula(),
            "baja_vision": self._tema_baja_vision(),
            "carga_sonidos": {"listos": self._sonidos_listos, "total": self._sonidos_total},
            "marcha_auto": self._marcha_auto,
            "correr": self._correr,
            "modo_conduccion_tactil": self._ajustes["modo_conduccion_tactil"],
            "paso_giro_libre": self._ajustes["paso_giro_libre"],
            "nivel_coche": self._nivel_coche,
            "sensibilidad_tactil": self._ajustes["sensibilidad"],
            "orientacion_pantalla": self._ajustes["orientacion"],
            "gestos": dict(self._ajustes["gestos"]),
        }, ensure_ascii=False)


_instancia = None


def sesion():
    global _instancia
    if _instancia is None:
        _instancia = PuentePuertoBravo()
    return _instancia


def leer_audio_pcm16(frames):
    return android_host.leer_audio_pcm16(frames)
