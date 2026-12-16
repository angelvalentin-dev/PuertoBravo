"""Menús hablados integrados, ajustes táctiles, personalización de gestos y guía táctil de Android.

Todo se ejecuta como pantallas reales ``juego.menus.Menu`` dentro del motor de Puerto Bravo,
sin abrir diálogos nativos de Android ni obligar a encender TalkBack o Jieshuo.
"""
import copy
import json
import os

import android_host
import pygame

SENSIBILIDADES = ("Normal", "Alta", "Baja")
ORIENTACIONES = ("Automática", "Vertical", "Horizontal")
MODOS_CONDUCCION = ("niveles", "pedal")
MODOS_CONDUCCION_TXT = {
    "niveles": "Niveles con crucero táctil",
    "pedal": "Mantener pulsado (pedal)",
}
PASOS_GIRO_LIBRE = (15, 30, 45)

GESTOS_CONFIGURABLES = (
    ("TOQUE3", "Toque con tres dedos"),
    ("ARRIBA3", "Tres dedos hacia arriba"),
    ("ABAJO3", "Tres dedos hacia abajo"),
    ("IZQUIERDA3", "Tres dedos a la izquierda"),
    ("DERECHA3", "Tres dedos a la derecha"),
    ("TOQUE2", "Toque con dos dedos"),
    ("ABAJO2", "Dos dedos hacia abajo"),
    ("ARRIBA2", "Dos dedos hacia arriba"),
    ("IZQUIERDA2", "Dos dedos a la izquierda"),
    ("DERECHA2", "Dos dedos a la derecha"),
)

GESTOS_DEFECTO = {
    "TOQUE3": "acciones",
    "ARRIBA3": "ayudas",
    "ABAJO3": "pausa",
    "IZQUIERDA3": "extra_izq",
    "DERECHA3": "extra_der",
    "TOQUE2": "repetir",
    "ABAJO2": "volver",
    "ARRIBA2": "gps_vel",
    "IZQUIERDA2": "radar_ant",
    "DERECHA2": "radar_sig",
}

ACCIONES_GESTO = (
    ("acciones", "Menú de acciones rápidas", "Abre el menú integrado con todas las acciones del juego."),
    ("ayudas", "Menú de ayudas y guía táctil", "Abre el menú de ayudas, asistencias y guía táctil de esta pantalla."),
    ("ayuda_f1", "Ayuda rápida de controles", "Escucha al instante los gestos táctiles de la pantalla actual."),
    ("pausa", "Pausa o volver", "Abre el menú de pausa jugando o vuelve atrás en un menú."),
    ("volver", "Volver o pausa", "Cierra el menú actual o abre la pausa jugando."),
    ("repetir", "Repetir último mensaje", "Vuelve a decir el último aviso o la opción seleccionada."),
    ("gps_vel", "GPS a pie / Velocidad en vehículo", "Repite el GPS a pie, dice velocidad o altura en vehículo y ayuda en menús."),
    ("radar_sig", "Radar siguiente / Subir valor", "Avanza en el radar jugando o sube el valor en un ajuste de menú."),
    ("radar_ant", "Radar anterior / Bajar valor", "Retrocede en el radar jugando o baja el valor en un ajuste de menú."),
    ("extra_izq", "Acción lateral izquierda", "Abre el móvil a pie, cambia de carril en coche o baja altura volando."),
    ("extra_der", "Acción lateral derecha", "Ataca o dispara a pie, arrima a la acera en coche o sube altura volando."),
    ("donde_estoy", "Dónde estoy", "Dice calle, barrio, rumbo y destino actual."),
    ("estado", "Estado del personaje", "Dice salud, dinero, arma y estado general."),
    ("movil", "Abrir móvil", "Abre el teléfono móvil del personaje."),
    ("atacar", "Atacar o disparar", "Usa el arma equipada o golpea sin riesgo de toque accidental."),
    ("fijar_enemigo", "Fijar enemigo cercano", "Apunta al enemigo más próximo."),
    ("piloto", "Piloto automático GPS", "Activa o desactiva el piloto automático del vehículo."),
    ("escaner_delante", "Escáner delante", "Informa de lo que hay justo delante de ti."),
    ("guardar_rapido", "Guardado rápido", "Guarda la partida al instante."),
    ("vehiculo", "Subir o bajar del vehículo", "Sube al vehículo más cercano o baja del actual."),
)
_NOMBRES_ACCION = {cid: nombre for cid, nombre, _ in ACCIONES_GESTO}
_AYUDAS_ACCION = {cid: ayuda for cid, _, ayuda in ACCIONES_GESTO}

AJUSTES_DEFECTO = {
    "marcha_auto": False,
    "correr": False,
    "modo_conduccion_tactil": "niveles",
    "paso_giro_libre": 30,
    "sensibilidad": 0,
    "orientacion": 0,
    "audio_android_inicializado": False,
    "gestos": dict(GESTOS_DEFECTO),
}


def cargar_ajustes(carpeta_data):
    """Carga los ajustes táctiles persistidos de Android o devuelve los valores de serie."""
    base = copy.deepcopy(AJUSTES_DEFECTO)
    ruta = os.path.join(carpeta_data, "config", "android_tactil.json")
    if not os.path.isfile(ruta):
        return base
    try:
        with open(ruta, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            return base
        base["marcha_auto"] = bool(d.get("marcha_auto", base["marcha_auto"]))
        base["correr"] = bool(d.get("correr", base["correr"]))
        modo = str(d.get("modo_conduccion_tactil", base["modo_conduccion_tactil"]))
        if modo in MODOS_CONDUCCION:
            base["modo_conduccion_tactil"] = modo
        paso = int(d.get("paso_giro_libre", base["paso_giro_libre"]))
        if paso in PASOS_GIRO_LIBRE:
            base["paso_giro_libre"] = paso
        base["sensibilidad"] = max(0, min(2, int(d.get("sensibilidad", 0))))
        base["orientacion"] = max(0, min(2, int(d.get("orientacion", 0))))
        base["audio_android_inicializado"] = bool(d.get("audio_android_inicializado", False))
        gestos_raw = d.get("gestos")
        if isinstance(gestos_raw, dict):
            for clave in GESTOS_DEFECTO:
                val = gestos_raw.get(clave)
                if val in _NOMBRES_ACCION:
                    base["gestos"][clave] = val
        asegurar_gestos_esenciales(base["gestos"])
    except Exception:
        return copy.deepcopy(AJUSTES_DEFECTO)
    return base


def guardar_ajustes(carpeta_data, ajustes):
    """Guarda los ajustes táctiles de Android en data/config/android_tactil.json."""
    asegurar_gestos_esenciales(ajustes["gestos"])
    carpeta = os.path.join(carpeta_data, "config")
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, "android_tactil.json")
    try:
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(ajustes, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def asegurar_gestos_esenciales(gestos):
    """Garantiza que siempre exista acceso al menú de acciones y a volver/pausa."""
    if "acciones" not in gestos.values():
        gestos["TOQUE3"] = "acciones"
    if not any(v in ("volver", "pausa") for v in gestos.values()):
        gestos["ABAJO2"] = "volver"


def nombre_gesto_para(ajustes, accion_id, respaldo=""):
    """Devuelve el nombre legible del primer gesto asignado a una acción."""
    gestos = ajustes.get("gestos", GESTOS_DEFECTO)
    for clave, nombre in GESTOS_CONFIGURABLES:
        if gestos.get(clave) == accion_id:
            return nombre.lower()
    return respaldo


def _marcar_overlay(menu):
    menu._es_overlay_android = True
    return menu


def cerrar_overlays(app, anunciar=False):
    """Cierra cualquier menú superpuesto propio de Android antes de ejecutar una acción del juego."""
    cerrados = 0
    while app.pila and getattr(app.pila[-1], "_es_overlay_android", False):
        app.pila.pop()
        cerrados += 1
    if cerrados:
        app.teclas.clear()
        if anunciar and app.pila and hasattr(app.pila[-1], "leer"):
            app.pila[-1].leer()
    return cerrados


def pantalla_subyacente(app):
    """Devuelve la pantalla real del juego debajo de cualquier menú superpuesto de Android."""
    for p in reversed(app.pila):
        if not getattr(p, "_es_overlay_android", False):
            return p
    return None


def ayuda_contextual_android(puente, ctx=None):
    """Genera una explicación clara en voz alta de los gestos táctiles según la situación actual."""
    app = puente.app
    if app is None:
        return "Puerto Bravo está cargando."
    if ctx is None:
        ctx = puente._contexto(ignorar_overlay=True)
    aj = puente._ajustes
    g_acc = nombre_gesto_para(aj, "acciones", "toque con tres dedos")
    g_ayu = nombre_gesto_para(aj, "ayudas", "tres dedos arriba")
    g_vol = nombre_gesto_para(aj, "volver", "dos dedos abajo")
    g_rep = nombre_gesto_para(aj, "repetir", "toque con dos dedos")
    g_rad_s = nombre_gesto_para(aj, "radar_sig", "dos dedos a la derecha")
    g_rad_a = nombre_gesto_para(aj, "radar_ant", "dos dedos a la izquierda")
    g_gps = nombre_gesto_para(aj, "gps_vel", "dos dedos arriba")

    if ctx == "menu":
        return (
            f"Estás en un menú. Desliza a derecha o abajo para la siguiente opción, izquierda o arriba para la anterior. "
            f"Doble toque elige o cambia. {g_rad_s.capitalize()} y {g_rad_a} suben o bajan valores en los ajustes. "
            f"{g_gps.capitalize()} lee la ayuda de la opción actual. {g_rep.capitalize()} repite. "
            f"{g_vol.capitalize()} vuelve atrás. {g_acc.capitalize()} abre acciones rápidas y {g_ayu} abre ayudas táctiles."
        )
    if ctx == "dialogo":
        return (
            f"Estás en una escena o diálogo. Doble toque o desliza a la derecha para avanzar. "
            f"Desliza a la izquierda para la frase anterior. Desliza arriba o {g_rep} para repetir. "
            f"Un toque pausa o reanuda los diálogos seguidos. {g_vol.capitalize()} salta la escena."
        )
    if ctx == "texto":
        return (
            f"Cuadro de texto. Doble toque abre el teclado de Android para escribir. "
            f"Desliza a izquierda o derecha para pasar por propuestas escritas, o desliza abajo para abrir la lista hablada de propuestas. "
            f"Desliza arriba para aceptar lo escrito. {g_rep.capitalize()} lee lo que llevas escrito. "
            f"{g_vol.capitalize()} cancela. {g_acc.capitalize()} abre más opciones de texto."
        )
    if ctx == "mapa":
        return (
            f"Explorador de mapa. Desliza en las cuatro direcciones para mover el cursor de cruce en cruce. "
            f"{g_rad_s.capitalize()} y {g_rad_a} recorren los lugares cercanos al cursor. "
            f"{g_gps.capitalize()} dice la distancia desde donde estás. {g_rep.capitalize()} lee la descripción del punto. "
            f"Doble toque marca el destino en el GPS. {g_acc.capitalize()} abre más opciones del mapa y {g_vol} sale."
        )
    if ctx == "vuelo":
        return (
            f"Travesía aérea. Desliza arriba o abajo para subir o bajar cien metros. "
            f"Desliza a izquierda o derecha para virar diez grados. Doble toque dice tu estado, rumbo, altitud y combustible. "
            f"{g_rad_s.capitalize()} activa o quita el piloto automático. {g_rad_a.capitalize()} acelera la travesía. "
            f"{g_gps.capitalize()} repite el último mensaje de la torre. {g_vol.capitalize()} abre el menú de vuelo."
        )
    if ctx == "coche":
        p = app.partida
        v = p.j.veh if p else None
        es_vuelo = bool(v and v.modelo.get("vuela"))
        es_barco = bool(v and (v.modelo.get("barco") or p.mundo.tipo == "mar"))
        asistida = bool(p and p.modo_asistido() and not es_vuelo and not es_barco)
        modo_vel = aj["modo_conduccion_tactil"]
        if modo_vel == "niveles":
            vel_txt = (
                "Desliza arriba para subir de nivel de velocidad y mantenerla. "
                "Desliza abajo para reducir velocidad o meter marcha atrás si estás parado. "
                "Un toque acciona el freno de mano en seco."
            )
        else:
            vel_txt = (
                "Mantén un dedo pulsado para acelerar y suelta para dejar rodar. "
                "Desliza abajo para frenar o dar marcha atrás. Un toque acciona el freno de mano en seco."
            )
        if es_vuelo:
            giro_txt = (
                f"Estás pilotando una aeronave. Desliza a izquierda o derecha para girar {aj['paso_giro_libre']} grados, "
                "o mantén y arrastra a los lados para girar de forma continua. "
                "Tres dedos a la derecha sube altura y tres dedos a la izquierda baja altura."
            )
        elif es_barco:
            giro_txt = (
                f"Estás navegando. Desliza a izquierda o derecha para girar {aj['paso_giro_libre']} grados, "
                "o mantén y arrastra a los lados para girar de forma continua."
            )
        elif asistida:
            giro_txt = (
                "Vas en conducción asistida. Desliza a izquierda o derecha para poner o quitar el intermitente del próximo cruce. "
                "Tres dedos a la izquierda cambia de carril y tres dedos a la derecha te arrima a la acera."
            )
        else:
            giro_txt = (
                f"Vas en conducción libre. Desliza a izquierda o derecha para girar {aj['paso_giro_libre']} grados, "
                "o mantén y arrastra a los lados para llevar el volante de forma continua."
            )
        return (
            f"Al volante. {vel_txt} {giro_txt} "
            f"Doble toque baja del vehículo o aterriza. {g_gps.capitalize()} dice tu velocidad o altura. "
            f"{g_acc.capitalize()} abre piloto GPS, radio, claxon y todas las acciones del vehículo. "
            f"{g_ayu.capitalize()} abre ayudas y permite cambiar entre conducción asistida, libre o modo de aceleración."
        )
    if ctx == "pie":
        p = app.partida
        mov = str(app.cfg["movimiento"]) if p else "giro"
        auto = aj["marcha_auto"]
        if mov == "brujula":
            andar_txt = (
                "Vas a pie en modo brújula. "
                + ("Desliza hacia norte, sur, este u oeste para caminar seguido en esa dirección."
                   if auto else
                   "Desliza en las cuatro direcciones para dar pasos hacia norte, sur, este u oeste, o mantén un dedo pulsado para caminar seguido.")
            )
        else:
            andar_txt = (
                "Vas a pie en modo con giros. "
                + ("Desliza arriba para caminar seguido o detenerte. "
                   if auto else
                   "Mantén un dedo pulsado para caminar hacia delante y arrastra a los lados para girar. ")
                + "Desliza a izquierda o derecha para girar cuarenta y cinco grados. Desliza abajo para saber dónde estás."
            )
        g_ataq = nombre_gesto_para(aj, "atacar", "") or nombre_gesto_para(aj, "extra_der", "tres dedos a la derecha")
        g_mov = nombre_gesto_para(aj, "movil", "") or nombre_gesto_para(aj, "extra_izq", "tres dedos a la izquierda")
        return (
            f"{andar_txt} Un toque detiene la marcha o calla la voz, sin atacar por accidente. "
            f"Doble toque entra en lugares, habla o recoge objetos. "
            f"{g_rad_s.capitalize()} y {g_rad_a} recorren el radar. {g_gps.capitalize()} repite el GPS. "
            f"{g_mov.capitalize()} abre el móvil. {g_ataq.capitalize()} ataca o dispara. "
            f"{g_acc.capitalize()} abre el menú completo de acciones y {g_ayu} abre el menú de ayudas."
        )
    # Minijuego o pantalla especial
    cima = pantalla_subyacente(app)
    nombre_cls = type(cima).__name__ if cima is not None else ""
    if nombre_cls == "PantallaAjedrez":
        return (
            f"Tablero de ajedrez. Desliza en las cuatro direcciones para moverte por las casillas. "
            f"Doble toque elige o mueve pieza. Un toque lee la casilla actual. "
            f"{g_acc.capitalize()} abre más opciones y {g_vol} vuelve."
        )
    if nombre_cls == "PantallaDuelo":
        return (
            f"Duelo. Escucha la señal y da un toque rápido para disparar en el momento justo. "
            f"Desliza a los lados para esquivar. {g_vol.capitalize()} sale si está permitido."
        )
    if nombre_cls in ("PantallaOido", "PantallaLaboratorio", "PantallaKaraoke"):
        return (
            f"Minijuego sonoro. Desliza arriba o abajo y a izquierda o derecha según pida la prueba, "
            f"mantén un dedo pulsado si necesitas sostener una nota o nivel, y usa un toque o doble toque para confirmar. "
            f"{g_acc.capitalize()} abre las teclas y {g_vol} vuelve."
        )
    return (
        f"Pantalla especial del juego. Desliza en las cuatro direcciones para moverte, doble toque acepta, "
        f"un toque acciona Espacio. {g_acc.capitalize()} abre el menú de acciones y teclado virtual, "
        f"{g_ayu} abre ayudas y {g_vol} vuelve."
    )


def resumen_subir_vehiculo(puente, v):
    """Recordatorio breve al subir a un vehículo explicando los controles táctiles activos."""
    aj = puente._ajustes
    p = puente.app.partida
    es_vuelo = bool(v.modelo.get("vuela"))
    es_barco = bool(v.modelo.get("barco") or (p and p.mundo.tipo == "mar"))
    asistida = bool(p and p.modo_asistido() and not es_vuelo and not es_barco)
    if aj["modo_conduccion_tactil"] == "niveles":
        vel = "Desliza arriba para acelerar por niveles, abajo para frenar o dar marcha atrás y un toque para freno de mano."
    else:
        vel = "Mantén pulsado para acelerar, desliza abajo para frenar y un toque para freno de mano."
    if es_vuelo:
        giro = "Izquierda y derecha giran, tres dedos a los lados cambian la altura."
    elif es_barco or not asistida:
        giro = "Desliza o arrastra a izquierda y derecha para girar."
    else:
        giro = "Desliza a izquierda o derecha para el intermitente del próximo cruce."
    g_ayu = nombre_gesto_para(aj, "ayudas", "tres dedos arriba")
    return f"Controles táctiles: {vel} {giro} Doble toque baja. {g_ayu.capitalize()} abre ayudas."


# ------------------------------------------------------------------ Menús integrados
def _ejecutar_tecla_tras_cerrar(puente, key, mod=0, pulso=0.0):
    app = puente.app
    cerrar_overlays(app)
    puente._pulsar_tecla(key, mod, "", pulso_seg=pulso)


def abrir_menu_acciones(puente):
    """Abre el menú integrado de acciones rápidas como un Menu hablado de Puerto Bravo."""
    from juego.menus import Menu, Opcion

    app = puente.app
    if app is None:
        return
    if app.pila and getattr(app.pila[-1], "_es_overlay_android", False):
        cerrar_overlays(app)
        app.son("menu_atras")
        if app.pila and hasattr(app.pila[-1], "leer"):
            app.pila[-1].leer()
        return

    ctx = puente._contexto(ignorar_overlay=True)
    cats = puente._categorias_acciones(ctx, solo_contexto=True)

    def _abrir_categoria(cat):
        ops = []
        for item in cat["acciones"]:
            k = item["key"]
            m = item.get("mod", 0)
            pul = item.get("pulso", 0.0)
            cb = item.get("callback")
            if cb is not None:
                accion = (lambda fn=cb: (cerrar_overlays(app), fn()))
            else:
                accion = (lambda key=k, mod=m, pulso=pul: _ejecutar_tecla_tras_cerrar(puente, key, mod, pulso))
            ops.append(Opcion(item["nombre"], accion, ayuda=item["pista"]))
        sub = _marcar_overlay(Menu(app, cat["titulo"], ops))
        app.abrir(sub)

    opciones = [
        Opcion(
            "Ayudas y guía táctil",
            lambda: abrir_menu_ayudas(puente),
            ayuda="Escucha los gestos de esta pantalla y activa o cambia ayudas al instante.",
        )
    ]
    for cat in cats:
        opciones.append(
            Opcion(
                cat["titulo"],
                lambda c=cat: _abrir_categoria(c),
                ayuda=f"{len(cat['acciones'])} acciones disponibles en {cat['titulo']}.",
            )
        )
    opciones.append(
        Opcion(
            "Teclado virtual completo",
            lambda: abrir_teclado_virtual(puente),
            ayuda="Envía cualquier tecla de Windows organizada por grupos sin salir del juego.",
        )
    )
    opciones.append(
        Opcion(
            "Herramientas y ajustes táctiles de Android",
            lambda: abrir_herramientas_android(puente),
            ayuda="Modo de caminar, velocidad al volante, gestos personalizables, manual, importar y exportar.",
        )
    )
    m = _marcar_overlay(
        Menu(
            app,
            "Acciones de Puerto Bravo",
            opciones,
            intro="Elige una categoría con doble toque. Dos dedos abajo cierra.",
        )
    )
    app.abrir(m)


def abrir_menu_ayudas(puente):
    """Abre el menú integrado de ayudas contextuales y asistencias activables."""
    from juego.menus import Menu, Opcion

    app = puente.app
    if app is None:
        return
    ctx = puente._contexto(ignorar_overlay=True)
    cfg = app.cfg
    aj = puente._ajustes

    def decir_guia():
        txt = ayuda_contextual_android(puente, ctx)
        cerrar_overlays(app)
        app.decir(txt, True)

    def aj_velocidad_coche(d):
        idx = (MODOS_CONDUCCION.index(aj["modo_conduccion_tactil"]) + d) % len(MODOS_CONDUCCION)
        aj["modo_conduccion_tactil"] = MODOS_CONDUCCION[idx]
        puente._nivel_coche = 0
        puente._guardar_ajustes()

    def aj_conduccion(d):
        actual = cfg["conduccion"]
        cfg["conduccion"] = "libre" if actual == "asistida" else "asistida"
        cfg.guardar()

    def aj_frenada(d):
        cfg["frenada_auto"] = not bool(cfg["frenada_auto"])
        cfg.guardar()

    def aj_piloto(d):
        p = app.partida
        if p and p.j.veh:
            cerrar_overlays(app)
            puente._pulsar_tecla(pygame.K_y)
            return
        cfg["piloto_gps"] = not bool(cfg["piloto_gps"])
        cfg.guardar()

    def aj_baliza(d):
        modos = ("paso", "siempre", "no")
        actual = cfg["baliza"] if cfg["baliza"] in modos else "paso"
        cfg["baliza"] = modos[(modos.index(actual) + d) % len(modos)]
        cfg.guardar()

    def aj_movimiento(d):
        cfg["movimiento"] = "brujula" if cfg["movimiento"] == "giro" else "giro"
        cfg.guardar()

    def aj_marcha_auto(d):
        aj["marcha_auto"] = not aj["marcha_auto"]
        puente._guardar_ajustes()

    def aj_correr(d):
        aj["correr"] = not aj["correr"]
        if not aj["correr"]:
            puente._soltar_tecla(pygame.K_LSHIFT)
        puente._guardar_ajustes()

    def aj_giro_libre(d):
        idx = (PASOS_GIRO_LIBRE.index(aj["paso_giro_libre"]) + d) % len(PASOS_GIRO_LIBRE)
        aj["paso_giro_libre"] = PASOS_GIRO_LIBRE[idx]
        puente._guardar_ajustes()

    baliza_txt = {"paso": "al acercarte o girar", "siempre": "siempre", "no": "apagada"}

    ops = [
        Opcion(
            "Escuchar guía táctil de esta pantalla",
            decir_guia,
            ayuda="Explica paso a paso los gestos táctiles para la situación actual.",
        ),
        Opcion(
            lambda: f"Velocidad al volante: {MODOS_CONDUCCION_TXT[aj['modo_conduccion_tactil']]}",
            ajuste=aj_velocidad_coche,
            ayuda="Niveles con crucero mantiene la velocidad al deslizar arriba o abajo. Pedal acelera mientras mantienes pulsado.",
        ),
        Opcion(
            lambda: f"Conducción: {'Asistida (sigue el carril)' if cfg['conduccion'] == 'asistida' else 'Libre (tú llevas el volante)'}",
            ajuste=aj_conduccion,
            ayuda="En asistida solo indicas intermitente en los cruces. En libre giras tú el volante.",
        ),
        Opcion(
            lambda: f"Piloto automático GPS: {'Sí' if cfg['piloto_gps'] else 'No'}",
            accion=lambda: aj_piloto(1),
            ajuste=aj_piloto,
            ayuda="Activa o desactiva el piloto automático del GPS en conducción asistida.",
        ),
        Opcion(
            lambda: f"Frenada automática: {'Sí' if cfg['frenada_auto'] else 'No'}",
            ajuste=aj_frenada,
            ayuda="Frena automáticamente detrás de otros vehículos y ante semáforos.",
        ),
        Opcion(
            lambda: f"Paso de giro en conducción libre y barcos: {aj['paso_giro_libre']} grados",
            ajuste=aj_giro_libre,
            ayuda="Cuántos grados gira el vehículo al deslizar a izquierda o derecha en modo libre, barco o vuelo.",
        ),
        Opcion(
            lambda: f"Baliza sonora del GPS: {baliza_txt.get(cfg['baliza'], str(cfg['baliza']))}",
            ajuste=aj_baliza,
            ayuda="Cambia cuándo suena la baliza direccional hacia tu destino.",
        ),
        Opcion(
            lambda: f"Movimiento a pie: {'Brújula (norte, sur, este, oeste)' if cfg['movimiento'] == 'brujula' else 'Con giros (relativo)'}",
            ajuste=aj_movimiento,
            ayuda="Alterna entre moverte por puntos cardinales o girar hacia donde miras.",
        ),
        Opcion(
            lambda: f"Caminar táctil: {'Automático (deslizar y sigue)' if aj['marcha_auto'] else 'Mantener pulsado'}",
            ajuste=aj_marcha_auto,
            ayuda="Elige si prefieres mantener un dedo para andar o deslizar una vez y tocar para parar.",
        ),
        Opcion(
            lambda: f"Correr al andar táctil: {'Sí' if aj['correr'] else 'No'}",
            ajuste=aj_correr,
            ayuda="Cuando está en sí, caminas corriendo al avanzar con gestos.",
        ),
        Opcion(
            "Personalizar gestos de dos y tres dedos",
            lambda: abrir_personalizar_gestos(puente),
            ayuda="Elige qué ayuda o acción abre cada gesto con dos o tres dedos.",
        ),
        Opcion(
            "Más herramientas y ajustes de Android",
            lambda: abrir_herramientas_android(puente),
            ayuda="Sensibilidad, orientación, manual sin conexión, importar y exportar partidas.",
        ),
    ]
    m = _marcar_overlay(
        Menu(
            app,
            "Ayudas y asistencias",
            ops,
            intro="Doble toque o dos dedos a los lados cambian cada ayuda. Dos dedos abajo vuelve.",
        )
    )
    app.abrir(m)


def abrir_herramientas_android(puente):
    """Menú integrado de ajustes táctiles y gestión de archivos de Android."""
    from juego.i18n import tr
    from juego.menus import Menu, Opcion

    app = puente.app
    if app is None:
        return
    aj = puente._ajustes

    def aj_marcha(d):
        aj["marcha_auto"] = not aj["marcha_auto"]
        puente._guardar_ajustes()

    def aj_correr(d):
        aj["correr"] = not aj["correr"]
        if not aj["correr"]:
            puente._soltar_tecla(pygame.K_LSHIFT)
        puente._guardar_ajustes()

    def aj_vel(d):
        idx = (MODOS_CONDUCCION.index(aj["modo_conduccion_tactil"]) + d) % len(MODOS_CONDUCCION)
        aj["modo_conduccion_tactil"] = MODOS_CONDUCCION[idx]
        puente._nivel_coche = 0
        puente._guardar_ajustes()

    def aj_giro(d):
        idx = (PASOS_GIRO_LIBRE.index(aj["paso_giro_libre"]) + d) % len(PASOS_GIRO_LIBRE)
        aj["paso_giro_libre"] = PASOS_GIRO_LIBRE[idx]
        puente._guardar_ajustes()

    def aj_sens(d):
        aj["sensibilidad"] = (aj["sensibilidad"] + d) % len(SENSIBILIDADES)
        puente._guardar_ajustes()

    def aj_ori(d):
        aj["orientacion"] = (aj["orientacion"] + d) % len(ORIENTACIONES)
        puente._guardar_ajustes()

    def abrir_manual():
        ruta = puente.ruta_manual()
        if ruta:
            android_host.abrir_externo(ruta)
        else:
            app.decir("No se encontró el manual local.", True)

    def importar():
        if not android_host.solicitar_importar():
            app.decir("Selector de archivos no disponible en este entorno.", True)

    ops = [
        Opcion(
            lambda: f"Modo caminar táctil: {'Automático' if aj['marcha_auto'] else 'Mantener pulsado'}",
            ajuste=aj_marcha,
            ayuda="Mantener pulsado anda mientras sostienes un dedo. Automático sigue andando hasta que toques para parar.",
        ),
        Opcion(
            lambda: f"Correr al andar táctil: {'Sí' if aj['correr'] else 'No'}",
            ajuste=aj_correr,
            ayuda="Activa o desactiva correr cuando te mueves por gestos.",
        ),
        Opcion(
            lambda: f"Velocidad al volante: {MODOS_CONDUCCION_TXT[aj['modo_conduccion_tactil']]}",
            ajuste=aj_vel,
            ayuda="Niveles con crucero mantiene la velocidad con deslizar arriba o abajo. Pedal acelera manteniendo un dedo.",
        ),
        Opcion(
            lambda: f"Paso de giro libre: {aj['paso_giro_libre']} grados",
            ajuste=aj_giro,
            ayuda="Ángulo de cada deslizamiento lateral en conducción libre, barcos y aeronaves.",
        ),
        Opcion(
            lambda: f"Sensibilidad de gestos: {SENSIBILIDADES[aj['sensibilidad']]}",
            ajuste=aj_sens,
            ayuda="Alta detecta deslizamientos más cortos; Baja requiere deslizamientos más largos.",
        ),
        Opcion(
            lambda: f"Orientación de pantalla: {ORIENTACIONES[aj['orientacion']]}",
            ajuste=aj_ori,
            ayuda="Elige entre rotación automática, pantalla vertical fija u horizontal fija.",
        ),
        Opcion(
            "Personalizar gestos de dos y tres dedos",
            lambda: abrir_personalizar_gestos(puente),
            ayuda="Asigna a cada gesto de dos o tres dedos la ayuda o acción que prefieras.",
        ),
        Opcion(
            tr("Sonidos, voces y descargas"),
            lambda: abrir_audio(puente),
            ayuda=tr("Elige un paquete instalado, activa voces grabadas o cambia la voz de Android."),
        ),
        Opcion(
            "Abrir manual de Puerto Bravo sin conexión",
            abrir_manual,
            ayuda="Abre el manual completo de Puerto Bravo en tu idioma.",
        ),
        Opcion(
            "Importar partida, mod, pack de sonidos o música",
            importar,
            ayuda="Abre el selector de archivos de Android para importar contenido al juego.",
        ),
        Opcion(
            "Exportar una partida guardada",
            lambda: abrir_exportar_partidas(puente),
            ayuda="Elige una de tus partidas guardadas desde un menú hablado del juego para exportarla.",
        ),
    ]
    m = _marcar_overlay(Menu(app, "Controles táctiles y herramientas de Android", ops))
    app.abrir(m)


def abrir_audio(puente):
    from juego import i18n, menus_componentes, packs, voces
    from juego.i18n import tr
    from juego.menus import Menu, Opcion

    app = puente.app
    cfg = app.cfg
    host = android_host.obtener()

    def sintetizador():
        return getattr(host, "vozActual", lambda: "")() or tr("predeterminada")

    def cambiar_voz(delta):
        if not getattr(host, "cambiarVoz", lambda d: False)(delta):
            app.decir(tr("No hay otra voz local disponible. Revisa los idiomas de síntesis de voz de Android."), True)

    def usar_pack(clave):
        anterior = cfg["pack_sonidos"]
        cfg["pack_sonidos"] = clave
        try:
            info = app.recargar_sonidos()
            if clave and not info.get("del_pack"):
                raise ValueError(clave)
            cfg.guardar()
        except (OSError, ValueError, RuntimeError, TypeError):
            cfg["pack_sonidos"] = anterior
            app.recargar_sonidos()
            app.decir(tr("No se pudo cargar el paquete. Se conserva la selección anterior."), True)
            return
        app.son("puerta_coche")
        app.decir(tr("Paquete activo. Se ha guardado la elección."), True)

    def elegir_pack():
        opciones = [("", tr("Por defecto"))] + [(p["id"], p["nombre"]) for p in packs.listar()]
        ops = [Opcion(lambda k=k, n=n: n + (tr(", activo") if cfg["pack_sonidos"] == k else ""),
                      lambda k=k: usar_pack(k),
                      ayuda=tr("Doble toque para aplicar y guardar. Por defecto recupera los sonidos de serie."))
               for k, n in opciones]
        app.abrir(_marcar_overlay(Menu(app, tr("Paquetes instalados"), ops)))

    def idioma():
        cod = cfg["voces_idioma"]
        return i18n.nombre_en(cod) if cod in voces.idiomas_grabados() else tr("automático")

    def cambiar_idioma(delta):
        idiomas = [voces.AUTO] + voces.idiomas_grabados()
        if len(idiomas) == 1:
            app.decir(tr("Descarga primero las voces en Componentes."), True)
            return
        actual = cfg["voces_idioma"]
        i = idiomas.index(actual) if actual in idiomas else 0
        cfg["voces_idioma"] = idiomas[(i + delta) % len(idiomas)]
        cfg["voces_grabadas"] = True
        voces.refrescar()
        cfg.guardar()

    def activar(delta):
        cfg["voces_grabadas"] = not cfg["voces_grabadas"]
        cfg.guardar()

    ops = [
        Opcion(tr("Paquetes instalados"), elegir_pack, ayuda=tr("Explora sin cambiar el sonido. Doble toque aplica la selección.")),
        Opcion(lambda: tr("Voz de Android: {voz}").format(voz=sintetizador()), ajuste=cambiar_voz,
               ayuda=tr("Dos dedos a los lados para elegir una voz local para el idioma del juego.")),
        Opcion(lambda: tr("Voces en las escenas") + ": " + (tr("sí") if cfg["voces_grabadas"] else tr("no")),
               ajuste=activar, ayuda=tr("Doble toque activa o desactiva las grabaciones.")),
        Opcion(lambda: tr("Idioma de las voces grabadas") + ": " + idioma(), ajuste=cambiar_idioma,
               ayuda=tr("Dos dedos a los lados para elegir un idioma instalado y activar las grabaciones.")),
        Opcion(tr("Componentes"), lambda: menus_componentes.buscar(app),
               ayuda=tr("Busca descargas y actualizaciones. Al terminar vuelve aquí para elegir el audio.")),
    ]
    app.abrir(_marcar_overlay(Menu(app, tr("Sonidos, voces y descargas"), ops)))


def abrir_personalizar_gestos(puente):
    """Menú hablado integrado para reasignar cada gesto de 2 y 3 dedos."""
    from juego.menus import Menu, Opcion

    app = puente.app
    if app is None:
        return
    aj = puente._ajustes

    def _elegir_para(clave, nombre_gesto):
        def _asignar(accion_id):
            gestos = aj["gestos"]
            anterior = gestos.get(clave)
            if anterior == accion_id:
                app.cerrar(sub)
                return
            copia = dict(gestos)
            copia[clave] = accion_id
            if "acciones" not in copia.values():
                app.son("error")
                app.decir("Debe quedar al menos un gesto asignado al menú de acciones. Asigna primero otro gesto a Acciones.", True)
                return
            if not any(v in ("volver", "pausa") for v in copia.values()):
                app.son("error")
                app.decir("Debe quedar al menos un gesto asignado a Volver o Pausa. Asigna primero otro gesto.", True)
                return
            gestos[clave] = accion_id
            puente._guardar_ajustes()
            app.cerrar(sub)
            app.decir(f"{nombre_gesto}: {_NOMBRES_ACCION[accion_id]}.", True)

        ops_a = [
            Opcion(
                f"{nombre}{' (actual)' if aj['gestos'].get(clave) == cid else ''}",
                lambda c=cid: _asignar(c),
                ayuda=ayuda,
            )
            for cid, nombre, ayuda in ACCIONES_GESTO
        ]
        sub = _marcar_overlay(Menu(app, f"Acción para {nombre_gesto}", ops_a))
        app.abrir(sub)

    def _restablecer():
        aj["gestos"] = dict(GESTOS_DEFECTO)
        puente._guardar_ajustes()
        app.son("guardado")
        m.refrescar(False)
        app.decir("Gestos de dos y tres dedos restablecidos como vienen de serie.", True)

    ops = [
        Opcion(
            lambda c=clave, n=nombre: f"{n}: {_NOMBRES_ACCION.get(aj['gestos'].get(c, ''), 'Sin asignar')}",
            lambda c=clave, n=nombre: _elegir_para(c, n),
            ayuda=lambda c=clave: _AYUDAS_ACCION.get(aj["gestos"].get(c, ""), "Elige qué acción hará este gesto."),
        )
        for clave, nombre in GESTOS_CONFIGURABLES
    ]
    ops.append(
        Opcion(
            "Restablecer gestos de serie",
            _restablecer,
            ayuda="Devuelve todos los gestos de dos y tres dedos a su configuración original.",
        )
    )
    m = _marcar_overlay(Menu(app, "Personalizar gestos", ops))
    app.abrir(m)


def abrir_exportar_partidas(puente):
    """Lista hablada integrada de partidas guardadas para exportar sin AlertDialog."""
    from juego.menus import Menu, Opcion

    app = puente.app
    if app is None:
        return
    partidas = json.loads(puente.listar_partidas_json())
    if not partidas:
        app.son("error")
        app.decir("Todavía no hay partidas guardadas para exportar.", True)
        return

    def _exportar(ruta, nombre):
        if not android_host.solicitar_exportar(ruta, nombre):
            app.decir("Selector de archivos no disponible en este entorno.", True)

    ops = [
        Opcion(
            p["nombre"],
            lambda r=p["ruta"], n=p["nombre"]: _exportar(r, n),
            ayuda=f"Exporta el archivo {p['nombre']}.",
        )
        for p in partidas
    ]
    m = _marcar_overlay(Menu(app, "Exportar partida", ops))
    app.abrir(m)


def abrir_teclado_virtual(puente):
    """Teclas y combinaciones para pantallas que tienen atajos propios."""
    from juego.i18n import tr
    from juego.menus import Menu, Opcion

    app = puente.app
    if app is None:
        return

    grupos = [
        (
            "Teclas principales",
            [
                ("Intro (Aceptar / Entrar)", pygame.K_RETURN),
                ("Espacio (Atacar / Freno mano)", pygame.K_SPACE),
                ("Escape (Pausa / Volver)", pygame.K_ESCAPE),
                ("Tabulador (Radar)", pygame.K_TAB),
                ("Retroceso (Borrar)", pygame.K_BACKSPACE),
                ("Punto (Repetir)", pygame.K_PERIOD),
                ("Coma (Cambiar arma)", pygame.K_COMMA),
                (tr("Insertar"), pygame.K_INSERT),
                (tr("Suprimir"), pygame.K_DELETE),
                (tr("Más"), pygame.K_PLUS),
                (tr("Menos"), pygame.K_MINUS),
            ],
        ),
        (
            "Flechas y navegación",
            [
                ("Flecha Arriba", pygame.K_UP),
                ("Flecha Abajo", pygame.K_DOWN),
                ("Flecha Izquierda", pygame.K_LEFT),
                ("Flecha Derecha", pygame.K_RIGHT),
                ("Inicio (Home)", pygame.K_HOME),
                ("Fin (End)", pygame.K_END),
                ("Retroceder página (Re Pág)", pygame.K_PAGEUP),
                ("Avanzar página (Av Pág)", pygame.K_PAGEDOWN),
            ],
        ),
        (
            "Teclas de función F1 a F12",
            [(f"F{i}", pygame.K_F1 + i - 1) for i in range(1, 13)],
        ),
        (
            "Letras A a Z",
            [(f"Letra {chr(c)}", pygame.K_a + (c - ord("A"))) for c in range(ord("A"), ord("Z") + 1)],
        ),
        (
            "Números 0 a 9",
            [(f"Número {d}", pygame.K_0 + d) for d in range(10)],
        ),
    ]

    modificadores = [
        (0, tr("sin modificadores")),
        (pygame.KMOD_LCTRL, tr("Control")),
        (pygame.KMOD_LSHIFT, tr("Mayúsculas")),
        (pygame.KMOD_LALT, tr("Alt")),
        (pygame.KMOD_LCTRL | pygame.KMOD_LSHIFT, tr("Control y Mayúsculas")),
        (pygame.KMOD_LCTRL | pygame.KMOD_LALT, tr("Control y Alt")),
        (pygame.KMOD_LALT | pygame.KMOD_LSHIFT, tr("Alt y Mayúsculas")),
    ]
    indice = 0

    def cambiar_modificador(delta):
        nonlocal indice
        indice = (indice + delta) % len(modificadores)

    def _abrir_grupo(titulo, teclas):
        ops = [
            Opcion(
                nombre,
                lambda k=cod: _ejecutar_tecla_tras_cerrar(puente, k, modificadores[indice][0]),
                ayuda=f"Pulsa {nombre} en la pantalla del juego.",
            )
            for nombre, cod in teclas
        ]
        app.abrir(_marcar_overlay(Menu(app, titulo, ops)))

    ops_root = [
        Opcion(
            titulo,
            lambda t=titulo, tk=teclas: _abrir_grupo(t, tk),
            ayuda=f"{len(teclas)} teclas en {titulo}.",
        )
        for titulo, teclas in grupos
    ]
    ops_root.append(Opcion(
        lambda: tr("Combinar la próxima tecla con {teclas}").format(teclas=modificadores[indice][1]),
        ajuste=cambiar_modificador,
        ayuda=tr("Elige con dos dedos a los lados y luego abre un grupo y elige la tecla."),
    ))
    app.abrir(_marcar_overlay(Menu(app, "Teclado virtual", ops_root)))


def abrir_propuestas_texto(puente, entrada_obj):
    """Lista hablada integrada para elegir una propuesta de EntradaTexto sin AlertDialog."""
    from juego.menus import Menu, Opcion

    app = puente.app
    if app is None:
        return
    lista = list(entrada_obj.propuestas())
    if not lista:
        app.son("menu_borde")
        app.decir("Aquí no hay propuestas escritas. Doble toque abre el teclado de Android para escribir.", True)
        return

    def _elegir(valor):
        cerrar_overlays(app)
        limpio = "".join(c for c in str(valor or "") if c.isprintable())[:entrada_obj.maximo]
        entrada_obj.texto = limpio
        entrada_obj.aceptado = True
        app.son("menu_ok")
        app.cerrar(entrada_obj)

    ops = [
        Opcion(txt, lambda v=txt: _elegir(v), ayuda="Doble toque elige esta propuesta y confirma.")
        for txt in lista
    ]
    m = _marcar_overlay(Menu(app, f"Propuestas para {entrada_obj.titulo}", ops))
    app.abrir(m)
