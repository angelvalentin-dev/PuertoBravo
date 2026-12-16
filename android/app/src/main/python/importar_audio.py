"""Importa audio local sin dar al ZIP acceso al resto de los datos."""
import shutil
import tempfile
import zipfile
from pathlib import Path

from juego import componentes, rutas, sintesis, voces
from juego.i18n import tr


def importar(app, archivo, nombre):
    rechazo = tr("Archivo ZIP rechazado. Elige un paquete de sonidos o de voces válido.")
    raiz = Path(rutas.data()).resolve()
    with zipfile.ZipFile(archivo) as z, tempfile.TemporaryDirectory(dir=raiz) as temporal:
        archivos = [m for m in z.infolist() if not m.is_dir()]
        if not archivos or len(archivos) > componentes.MAX_MIEMBROS:
            return rechazo
        if sum(m.file_size for m in archivos) >= shutil.disk_usage(raiz).free:
            return tr("No hay espacio suficiente para importar el audio.")
        partes = [m.filename.replace("\\", "/").split("/") for m in archivos]
        if not nombre or nombre in (".", "..") or any(c in nombre for c in "\\/:"):
            return rechazo
        if any(p in ("", ".", "..") or ":" in p for ruta in partes for p in ruta):
            return rechazo
        if all(r[0] == "data" for r in partes):
            partes = [r[1:] for r in partes]
        elif not all(r[0] in ("sonidos", "voces") for r in partes):
            carpeta = len({r[0] for r in partes}) == 1 and all(len(r) > 1 for r in partes)
            partes = [["sonidos"] + ([] if carpeta else [nombre]) + r for r in partes]
        nuevos, destinos, sonidos, grabaciones = [], set(), set(), False
        for m, ruta in zip(archivos, partes):
            if len(ruta) < 3 or ruta[0] not in ("sonidos", "voces"):
                return rechazo
            tipo, grupo = ruta[:2]
            if grupo.lower() in (rutas.POR_DEFECTO, "propias"):
                return rechazo
            if tipo == "voces" and not voces.idioma_de_carpeta(grupo):
                return rechazo
            destino = raiz.joinpath(*ruta).resolve()
            if not destino.is_relative_to(raiz / tipo) or destino in destinos:
                return rechazo
            destinos.add(destino)
            audio = destino.suffix.lower() in sintesis.EXT_AUDIO
            if not audio and destino.name not in ("pack.json", "_niveles.json", "_version.txt"):
                return rechazo
            if audio and tipo == "sonidos" and len(ruta) == 3:
                sonidos.add(grupo)
            if audio and tipo == "voces":
                grabaciones = True
            tmp = Path(temporal) / str(len(nuevos))
            with z.open(m) as origen, tmp.open("wb") as salida:
                shutil.copyfileobj(origen, salida)
            nuevos.append((str(tmp), str(destino)))
        if not sonidos and not grabaciones:
            return rechazo
        for destino in destinos:
            destino.parent.mkdir(parents=True, exist_ok=True)
        componentes._poner_todo_o_nada(nuevos)
    if grabaciones:
        voces.refrescar()
    if app.cfg["pack_sonidos"] in sonidos:
        app.recargar_sonidos()
    return " ".join(filter(None, (
        tr("Sonidos importados. Elige el pack en Opciones, Sonido y música.") if sonidos else "",
        tr("Voces importadas. Elige el idioma en Opciones, Voz.") if grabaciones else "",
    )))
