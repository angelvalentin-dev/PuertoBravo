"""Sincroniza el código real de juego/ y empaqueta data/ para la compilación de Android.

- Copia todos los módulos de ../juego/*.py a --python-out/juego/ (sin duplicar código en git).
- Empaqueta ../data/{datos,mods,idiomas,docs,sonidos/por_defecto} en puertobravo_data.zip.
- Con --completo incluye además radio, música de ambiente, todos los packs de sonidos y voces.
- Genera puertobravo_data.ver con la huella SHA-256 para actualizar solo cuando cambian los datos.
"""
import argparse
import hashlib
import os
import shutil
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

EXT_YA_COMPRIMIDAS = frozenset((".flac", ".ogg", ".mp3", ".zip", ".png", ".jpg", ".webp"))
SECCIONES_BASE = (
    "datos", "mods", "idiomas", "docs",
    os.path.join("sonidos", "por_defecto"),
)
SECCIONES_COMPLETO = ("datos", "mods", "idiomas", "docs", "sonidos", "musica", "radio", "voces")


def copiar_juego(raiz_repo: Path, python_out: Path):
    origen = raiz_repo / "juego"
    destino = python_out / "juego"
    destino.mkdir(parents=True, exist_ok=True)
    esperados = set()
    copiados = 0
    for archivo in sorted(origen.rglob("*.py")):
        rel = archivo.relative_to(origen)
        if "__pycache__" in rel.parts:
            continue
        esperados.add(rel)
        dest = destino / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or dest.stat().st_mtime < archivo.stat().st_mtime or dest.stat().st_size != archivo.stat().st_size:
            shutil.copy2(archivo, dest)
            copiados += 1
    # Eliminar módulos que ya no existan en ../juego
    for viejo in list(destino.rglob("*.py")):
        rel = viejo.relative_to(destino)
        if rel not in esperados:
            viejo.unlink()
    print(f"juego/: {len(esperados)} módulos sincronizados ({copiados} actualizados).")


def listar_archivos_data(raiz_data: Path, completo: bool):
    secciones = SECCIONES_COMPLETO if completo else SECCIONES_BASE
    archivos = []
    for sec in secciones:
        carpeta = raiz_data / sec
        if not carpeta.is_dir():
            continue
        for p in sorted(carpeta.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(raiz_data).as_posix()
            # No empaquetar jamás datos personales o temporales
            if rel.startswith(("partidas/", "config/", "logs/", "actualizacion/", "informes_fallo/")):
                continue
            if "/propias/" in rel or rel.startswith("radio/mi_musica/"):
                continue
            archivos.append((p, rel))
    return archivos


def calcular_huella(archivos, completo: bool) -> str:
    h = hashlib.sha256()
    h.update(b"completo=1\n" if completo else b"completo=0\n")
    for p, rel in archivos:
        h.update(f"{rel}|{p.stat().st_size}\n".encode("utf-8"))
        with p.open("rb") as entrada:
            for bloque in iter(lambda: entrada.read(1024 * 1024), b""):
                h.update(bloque)
    return h.hexdigest()[:24]


def empaquetar_data(raiz_repo: Path, assets_out: Path, completo: bool):
    raiz_data = raiz_repo / "data"
    assets_out.mkdir(parents=True, exist_ok=True)
    zip_path = assets_out / "puertobravo_data.zip"
    ver_path = assets_out / "puertobravo_data.ver"

    archivos = listar_archivos_data(raiz_data, completo)
    huella = calcular_huella(archivos, completo)
    if zip_path.is_file() and ver_path.is_file() and ver_path.read_text(encoding="utf-8").strip() == huella:
        print(f"data/: paquete al día ({len(archivos)} archivos, {zip_path.stat().st_size / (1024 * 1024):.1f} MB).")
        return

    tmp_zip = zip_path.with_suffix(".zip.tmp")
    with ZipFile(tmp_zip, "w") as zf:
        for p, rel in archivos:
            comp = ZIP_STORED if p.suffix.lower() in EXT_YA_COMPRIMIDAS else ZIP_DEFLATED
            zf.write(p, rel, compress_type=comp)
    tmp_zip.replace(zip_path)
    ver_path.write_text(huella + "\n", encoding="utf-8")
    print(f"data/: empaquetados {len(archivos)} archivos en {zip_path.name} ({zip_path.stat().st_size / (1024 * 1024):.1f} MB).")


def main():
    parser = argparse.ArgumentParser(description="Prepara juego/ y data/ para Puerto Bravo Android")
    parser.add_argument("--python-out", required=True)
    parser.add_argument("--assets-out", required=True)
    parser.add_argument("--completo", action="store_true", help="Incluye radio, música, packs extra y voces en el APK")
    args = parser.parse_args()

    raiz_repo = Path(__file__).resolve().parent.parent
    copiar_juego(raiz_repo, Path(args.python_out))
    empaquetar_data(raiz_repo, Path(args.assets_out), args.completo)


if __name__ == "__main__":
    sys.exit(main())
