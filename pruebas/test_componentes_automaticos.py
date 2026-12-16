"""Componentes firmados: reparar archivos ausentes y aplicar en una pausa segura."""
import base64
import hashlib
import io
import json
from types import SimpleNamespace
import zipfile

import pytest

from juego import actualizador as A, componentes as C, ed25519, menus_componentes as MC, rutas
from juego.menus import Menu, Opcion


SEMILLA = bytes(range(32))
PUBLICA = ed25519.publica(SEMILLA).hex()
URL = 'https://ejemplo.invalid/reparacion.zip'


def paquete():
    flujo = io.BytesIO()
    with zipfile.ZipFile(flujo, 'w') as z:
        z.writestr('data/mods/reparacion.json', '{"nombre":"Prueba"}')
        z.writestr('data/idiomas/en/reparacion.json', '{"hello":"hello"}')
    contenido = flujo.getvalue()
    entrada = dict(id='mod-reparacion', tipo='mod', nombre='Reparación', version=3,
                   file='reparacion.zip', size=len(contenido), sha256=hashlib.sha256(contenido).hexdigest(),
                   url=URL, requiere_juego='1.0')
    manifiesto = {'componentes': [entrada]}
    manifiesto[A.CAMPO_FIRMA] = base64.b64encode(ed25519.firmar(SEMILLA, A.serializar_canonico(manifiesto))).decode()
    return manifiesto, contenido


def red(manifiesto, contenido):
    def abrir(url, tiempo=0):
        return io.BytesIO(contenido if url.endswith('.zip') else json.dumps(manifiesto).encode())
    return abrir


def aislar(monkeypatch, tmp_path):
    (tmp_path / 'data').mkdir()
    monkeypatch.setattr(rutas, 'base', lambda: str(tmp_path))
    monkeypatch.setattr(rutas, 'DATA', str(tmp_path / 'data'))
    monkeypatch.setattr(A, 'carpeta_trabajo', lambda: str(tmp_path / 'trabajo'))


def test_componente_firmado_repara_misma_version_con_archivo_ausente(monkeypatch, tmp_path):
    aislar(monkeypatch, tmp_path)
    monkeypatch.setattr(rutas, 'base', lambda: str(tmp_path / 'codigo'))
    m, contenido = paquete()
    abrir = red(m, contenido)
    publicados = C.consultar('github', abrir=abrir, claves=(PUBLICA,))
    c = publicados['mod-reparacion']
    C.instalar(c, abrir=abrir)
    assert C.instalados()[c.id] == 3 and not C.novedades(publicados)
    recibo = json.loads((tmp_path / 'data/componentes.json').read_text(encoding='utf-8'))
    assert recibo['archivos'][c.id] == ['data/mods/reparacion.json', 'data/idiomas/en/reparacion.json']
    perdido = tmp_path / 'data/idiomas/en/reparacion.json'
    editado = tmp_path / 'data/mods/reparacion.json'
    edicion = '{"nombre":"Mi versión del mod"}'
    editado.write_text(edicion, encoding='utf-8')
    perdido.unlink()
    assert C.novedades(publicados) == [(c, 0)]
    C.instalar(c, abrir=abrir)
    assert perdido.is_file() and not C.novedades(publicados)
    assert editado.read_text(encoding='utf-8') == edicion
    # Un mod editado por el jugador sigue instalado: no lo pisamos por su hash.
    perdido.write_text('{"hello":"my translation"}')
    assert not C.novedades(publicados)


def test_version_nueva_actualiza_normalmente_y_reparar_no_borra_ediciones(monkeypatch, tmp_path):
    aislar(monkeypatch, tmp_path)
    m, contenido = paquete()
    c = C.consultar('github', abrir=red(m, contenido), claves=(PUBLICA,))['mod-reparacion']
    C.instalar(c, abrir=red(m, contenido))
    editado = tmp_path / 'data/mods/reparacion.json'
    editado.write_text('edición local', encoding='utf-8')
    antiguo = tmp_path / 'data/mods/antiguo.json'
    antiguo.write_text('archivo local conservado', encoding='utf-8')
    # El campo de retirada también está firmado; una reparación no lo reaplica.
    m['componentes'][0]['borra'] = ['data/mods/antiguo.json']
    m.pop(A.CAMPO_FIRMA)
    m[A.CAMPO_FIRMA] = base64.b64encode(ed25519.firmar(SEMILLA, A.serializar_canonico(m))).decode()
    c = C.consultar('github', abrir=red(m, contenido), claves=(PUBLICA,))['mod-reparacion']
    (tmp_path / 'data/idiomas/en/reparacion.json').unlink()
    C.instalar(c, abrir=red(m, contenido))
    assert editado.read_text(encoding='utf-8') == 'edición local' and antiguo.is_file()
    m['componentes'][0]['version'] = 4
    m.pop(A.CAMPO_FIRMA)
    m[A.CAMPO_FIRMA] = base64.b64encode(ed25519.firmar(SEMILLA, A.serializar_canonico(m))).decode()
    c = C.consultar('github', abrir=red(m, contenido), claves=(PUBLICA,))['mod-reparacion']
    C.instalar(c, abrir=red(m, contenido))
    assert editado.read_text(encoding='utf-8') == '{"nombre":"Prueba"}'
    assert not antiguo.exists() and C.instalados()[c.id] == 4


def test_apuntar_otro_componente_conserva_version_de_reparacion_pendiente(monkeypatch, tmp_path):
    aislar(monkeypatch, tmp_path)
    m, contenido = paquete()
    abrir = red(m, contenido)
    c = C.consultar('github', abrir=abrir, claves=(PUBLICA,))['mod-reparacion']
    C.instalar(c, abrir=abrir)
    editado = tmp_path / 'data/mods/reparacion.json'
    editado.write_text('no sobrescribir', encoding='utf-8')
    (tmp_path / 'data/idiomas/en/reparacion.json').unlink()
    C._apuntar('otro-componente', 12)
    assert c.id not in C.instalados() and C.instalados(comprobar=False)[c.id] == 3
    C.instalar(c, abrir=abrir)
    assert editado.read_text(encoding='utf-8') == 'no sobrescribir'
    assert C.instalados() == {c.id: 3, 'otro-componente': 12}


def test_inventario_de_serie_y_recibos_antiguos_no_se_confunden(monkeypatch, tmp_path):
    aislar(monkeypatch, tmp_path)
    (tmp_path / 'data/componentes_de_serie.json').write_text(json.dumps({
        'de_serie': {'mod-reparacion': 3, 'idioma-antiguo': 7},
        'archivos': {'mod-reparacion': ['data/mods/reparacion.json']}}))
    assert C.instalados() == {'idioma-antiguo': 7}
    (tmp_path / 'data/mods').mkdir()
    (tmp_path / 'data/mods/reparacion.json').write_text('{}')
    assert C.instalados() == {'mod-reparacion': 3, 'idioma-antiguo': 7}
    C._apuntar('otro', 2)
    C._apuntar('otro', None)
    assert C.instalados() == {'mod-reparacion': 3, 'idioma-antiguo': 7}
    assert not C._archivos_presentes(['../fuera'])


def test_componente_sin_firma_valida_no_llega_a_instalar(monkeypatch, tmp_path):
    aislar(monkeypatch, tmp_path)
    m, contenido = paquete()
    m['componentes'][0]['version'] = 99
    with pytest.raises(A.ErrorFirma):
        C.consultar('github', abrir=red(m, contenido), claves=(PUBLICA,))
    assert not (tmp_path / 'data/componentes.json').exists()


def test_consulta_automatica_usa_la_misma_red_y_firma_que_la_manual(robot, monkeypatch):
    app = robot.app
    m, contenido = paquete()
    monkeypatch.setattr(app, 'act_abrir', red(m, contenido), raising=False)
    monkeypatch.setattr(app, 'act_claves', (PUBLICA,), raising=False)
    monkeypatch.setattr(C, 'instalados', lambda: {})
    app.cfg['act_fuente'], app.cfg['comp_sin_interes'] = 'github', []
    MC.mirar_al_arrancar(app)
    assert app.comp_aviso == 1 and list(app.comp_publicados) == ['mod-reparacion']


def test_instalacion_tardia_espera_al_menu_principal(robot, monkeypatch):
    """Con una partida cargada no se instala nada, ni en un menú que pausa el mundo: espera al menú principal."""
    p = robot.nueva_partida()
    app = robot.app
    m, _ = paquete()
    c = C.Componente(m['componentes'][0], C.URL_GITHUB, 'github')
    app.comp_publicados, app.comp_aviso, app.act_aviso = {c.id: c}, 1, None
    app.cfg['comp_instalar_solo'], app.cfg['comp_sin_interes'] = True, []
    monkeypatch.setattr(C, 'instalados', lambda: {})
    hechos = []
    monkeypatch.setattr(MC, 'instalar', lambda app, cuales: hechos.extend(x.id for x in cuales))
    MC.paso(app)
    app.abrir(Menu(app, 'Pausa', [Opcion('Continuar', ayuda='Volver a jugar.')]))
    MC.paso(app)
    assert app.comp_aviso == 1 and not hechos
    app.pila = app.pila[:1]
    app.partida = None
    app.act_comprobando = True                       # mientras se comprueba al arrancar, tampoco
    MC.paso(app)
    assert app.comp_aviso == 1 and not hechos
    app.act_comprobando = False
    app.enlace = object()
    MC.paso(app)
    assert app.comp_aviso == 1 and not hechos
    app.enlace = None
    MC.paso(app)
    assert hechos == [c.id] and app.comp_aviso == 0


def test_un_mod_desactivado_no_se_reinstala_ni_se_activa(monkeypatch, tmp_path):
    aislar(monkeypatch, tmp_path)
    monkeypatch.setattr(rutas, 'base', lambda: str(tmp_path / 'codigo'))
    m, contenido = paquete()
    abrir = red(m, contenido)
    publicados = C.consultar('github', abrir=abrir, claves=(PUBLICA,))
    c = publicados['mod-reparacion']
    C.instalar(c, abrir=abrir)
    mod = tmp_path / 'data/mods/reparacion.json'
    mod.rename(str(mod) + '.desactivado')                # como lo deja el gestor de mods
    assert C.instalados()[c.id] == 3 and not C.novedades(publicados)
    # una versión nueva lo pone al día, pero sigue desactivado
    m['componentes'][0]['version'] = 4
    m.pop(A.CAMPO_FIRMA)
    m[A.CAMPO_FIRMA] = base64.b64encode(ed25519.firmar(SEMILLA, A.serializar_canonico(m))).decode()
    c = C.consultar('github', abrir=red(m, contenido), claves=(PUBLICA,))['mod-reparacion']
    C.instalar(c, abrir=red(m, contenido))
    assert not mod.exists() and (tmp_path / 'data/mods/reparacion.json.desactivado').is_file()
    assert C.instalados()[c.id] == 4


def test_solo_aviso_no_instala_durante_una_partida(robot, monkeypatch):
    robot.nueva_partida()
    app = robot.app
    app.cfg['comp_instalar_solo'] = False
    app.comp_aviso, app.act_aviso = 1, None
    app.abrir(Menu(app, 'Pausa', [Opcion('Continuar', ayuda='Volver a jugar.')]))
    MC.paso(app)
    assert app.comp_aviso == 1


def test_compilacion_apunta_destino_final_del_puente_de_voces(monkeypatch, tmp_path):
    from herramientas import publicar_componentes as PC
    aislar(monkeypatch, tmp_path)
    origen = tmp_path / 'data/datos/voces_puente/historia_es/frase.wav'
    origen.parent.mkdir(parents=True)
    origen.write_bytes(b'voz de prueba')
    monkeypatch.setattr(PC, 'DIST', str(tmp_path))
    monkeypatch.setattr(PC, 'ESTADO', str(tmp_path / 'no_hay_estado.json'))
    monkeypatch.setattr(PC, 'EXTRAS', set())
    monkeypatch.setattr(PC, 'definir', lambda: [('voces-es', 'voces', 'Voces', ['data/datos/voces_puente/historia_es/frase.wav'])])
    monkeypatch.setattr(PC, 'definir_extra', lambda: [])
    assert PC.main(['de-serie']) == 0
    recibido = json.loads((tmp_path / 'data/componentes_de_serie.json').read_text(encoding='utf-8'))
    assert recibido['archivos']['voces-es'] == ['data/voces/historia_es/frase.wav']
    destino = tmp_path / 'data/voces/historia_es/frase.wav'
    destino.parent.mkdir(parents=True)
    origen.rename(destino)
    assert C.instalados()['voces-es'] == 1


def test_arranque_comprueba_juego_antes_de_componentes_y_comunidad_no_bloquea(robot, monkeypatch):
    from juego import comunidad, menus_actualizar as MA
    app, orden = robot.app, []
    app.cfg['act_auto'] = app.cfg['comp_auto'] = True
    def juego(*a, **kw):
        orden.append('juego')
        raise A.ErrorActualizacion('Sin versión disponible')
    def comunidad_caida(*a, **kw):
        orden.append('comunidad')
        raise OSError('Servicio no disponible')
    monkeypatch.setattr(A, 'comprobar', juego)
    monkeypatch.setattr(MC, 'mirar_al_arrancar', lambda app: orden.append('componentes'))
    monkeypatch.setattr(comunidad, 'poner_al_dia', comunidad_caida)
    MA.comprobar_arranque(app)
    assert orden == ['juego', 'componentes', 'comunidad']
    assert app.act_aviso is None and app.act_sin_red == 'Sin versión disponible'


def _preparar_bucle_componentes(robot, monkeypatch, tmp_path, *, principal='actual',
                               consultar=True, instalar=True, fuera=(), desactivado=False):
    from juego import VERSION, config
    from pruebas.test_actualizador import _manifiesto
    aislar(monkeypatch, tmp_path)
    app = robot.app
    app.cfg.archivo = str(tmp_path / 'opciones.pbc')
    opciones = dict(act_auto=principal != 'apagada', act_instalar_solo=False,
                    comp_auto=consultar, comp_instalar_solo=instalar,
                    comp_sin_interes=list(fuera), act_fuente='github')
    for k, v in opciones.items():
        app.cfg[k] = v
    config.Config.guardar(app.cfg)
    app.cfg = config.Config(app.cfg.archivo)
    assert all(app.cfg[k] == v for k, v in opciones.items())
    app.act_claves = (PUBLICA,)
    archivo = tmp_path / 'data/mods/reparacion.json'
    m, contenido = paquete()
    if desactivado:
        abrir = red(m, contenido)
        c = C.consultar('github', abrir=abrir, claves=(PUBLICA,))['mod-reparacion']
        C.instalar(c, abrir=abrir)
        archivo.rename(str(archivo) + '.desactivado')
    flujo = io.BytesIO()
    with zipfile.ZipFile(flujo, 'w') as z:
        z.writestr('data/mods/reparacion.json', '{"nombre":"Actualizado"}')
        z.writestr('data/idiomas/en/reparacion.json', '{"hello":"updated"}')
    contenido = flujo.getvalue()
    m['componentes'][0].update(version=4, size=len(contenido), sha256=hashlib.sha256(contenido).hexdigest())
    m.pop(A.CAMPO_FIRMA)
    m[A.CAMPO_FIRMA] = base64.b64encode(ed25519.firmar(SEMILLA, A.serializar_canonico(m))).decode()
    version = _manifiesto('99.0.0' if principal == 'nueva' else VERSION)
    pedidos = []
    def abrir(url, *args, **kwargs):
        pedidos.append(url)
        if url.endswith('version.json'):
            if principal == 'fallo':
                raise OSError('Fallo aislado de la lista de versiones')
            return io.BytesIO(json.dumps(version).encode())
        return io.BytesIO(contenido if url.endswith('.zip') else json.dumps(m).encode())
    app.act_abrir = abrir
    return archivo, pedidos


@pytest.mark.parametrize('principal', ['actual', 'fallo', 'apagada', 'nueva'])
def test_bucle_real_instala_componentes_sin_actualizacion_principal(robot, monkeypatch, tmp_path, principal):
    from juego import menus_actualizar as MA
    archivo, pedidos = _preparar_bucle_componentes(robot, monkeypatch, tmp_path, principal=principal)
    app = robot.app
    base = app.pila[-1]
    assert isinstance(base, Menu) and len(app.pila) == 1
    MA.comprobar_arranque(app)
    assert app.comp_aviso == 1 and not archivo.exists()
    assert (getattr(app, 'act_aviso', None) is not None) == (principal == 'nueva')
    robot.frames(4)
    assert json.loads(archivo.read_text(encoding='utf-8')) == {'nombre': 'Actualizado'}
    assert C.instalados()['mod-reparacion'] == 4
    assert app.comp_aviso == 0 and app.activo and app.pila == [base]
    assert sum(u.endswith('.zip') for u in pedidos) == 1
    if principal == 'apagada':
        assert not any(u.endswith('version.json') for u in pedidos)
    antes = list(pedidos)
    robot.frames(5)
    assert pedidos == antes


@pytest.mark.parametrize('motivo', ['consulta_apagada', 'instalacion_apagada', 'categoria_excluida'])
def test_bucle_real_respeta_opciones_guardadas_de_componentes(robot, monkeypatch, tmp_path, motivo):
    from juego import menus_actualizar as MA
    archivo, pedidos = _preparar_bucle_componentes(robot, monkeypatch, tmp_path,
        consultar=motivo != 'consulta_apagada', instalar=motivo != 'instalacion_apagada',
        fuera=['mod'] if motivo == 'categoria_excluida' else [])
    app = robot.app
    base = app.pila[-1]
    MA.comprobar_arranque(app)
    robot.frames(4)
    assert app.activo and app.pila == [base] and not archivo.exists()
    assert 'mod-reparacion' not in C.instalados()
    assert not any(u.endswith('.zip') for u in pedidos)
    if motivo == 'consulta_apagada':
        assert not any(u.endswith('componentes.json') for u in pedidos)
    elif motivo == 'instalacion_apagada':
        assert 'Hay componentes nuevos' in robot.dicho()


@pytest.mark.parametrize('partida', [False, True])
def test_bucle_componentes_espera_menu_principal_sin_perder_cola(robot, monkeypatch, tmp_path, partida):
    import pygame
    from juego import menus_actualizar as MA
    p = robot.nueva_partida() if partida else None
    archivo, pedidos = _preparar_bucle_componentes(robot, monkeypatch, tmp_path)
    app = robot.app
    modal = Menu(app, 'Comprobación de espera', [Opcion('Volver', lambda: app.cerrar())])
    app.abrir(modal)
    MA.comprobar_arranque(app)
    robot.frames(2)
    assert app.pila[-1] is modal and app.comp_aviso == 1
    assert not archivo.exists() and not any(u.endswith('.zip') for u in pedidos)
    robot.tecla(pygame.K_ESCAPE)
    if p is not None:
        assert app.pila[-1] is p
        robot.frames(2)
        assert not archivo.exists() and app.comp_aviso == 1
        app.volver_al_menu()
    robot.frames(3)
    assert app.partida is None and len(app.pila) == 1
    assert json.loads(archivo.read_text(encoding='utf-8')) == {'nombre': 'Actualizado'}
    assert sum(u.endswith('.zip') for u in pedidos) == 1


def test_bucle_auto_actualiza_mod_desactivado_sin_activarlo(robot, monkeypatch, tmp_path):
    from juego import menus_actualizar as MA
    archivo, pedidos = _preparar_bucle_componentes(robot, monkeypatch, tmp_path, desactivado=True)
    MA.comprobar_arranque(robot.app)
    robot.frames(3)
    assert not archivo.exists()
    with open(str(archivo) + '.desactivado', encoding='utf-8') as f:
        assert json.load(f) == {'nombre': 'Actualizado'}
    assert C.instalados()['mod-reparacion'] == 4
    assert sum(u.endswith('.zip') for u in pedidos) == 1
