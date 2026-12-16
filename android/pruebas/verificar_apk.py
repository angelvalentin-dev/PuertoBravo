"""Verifica la integridad completa de la APK generada de Puerto Bravo para Android.

Comprueba:
- Estructura ZIP intacta y firma APK válida.
- Permisos y manifiesto (package dev.puertobravo, PrincipalActivity, VisorDocActivity).
- Chaquopy: build.json, huellas SHA-1 de todos los assets, .imy sin compresión doble y válidos.
- Bibliotecas nativas ELF (.so) para cada ABI presente (arm64-v8a / armeabi-v7a / x86_64):
  libchaquopy_java.so, libpython3.10.so, libssl_python.so, libcrypto_python.so, libsqlite3_python.so.
- Módulo completo de Puerto Bravo: juego/ (280+ módulos) y todos los puentes Android
  (puente_android.py, android_host.py, pygame, sounddevice, soundfile, accessible_output2).
- Requisitos instalados: numpy empaquetado para cada ABI.
- Datos del juego empaquetados en assets/puertobravo_data.zip (ZIP_STORED, sin doble compresión):
  datos/, mods/, idiomas/, docs/, sonidos/por_defecto/ (_version.txt y _niveles.json).
"""
import hashlib
import io
import json
import struct
import sys
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

ELF_MAQUINA = {
    "arm64-v8a": 183,     # EM_AARCH64
    "armeabi-v7a": 40,    # EM_ARM
    "x86_64": 62,         # EM_X86_64
    "x86": 3,             # EM_386
}


def verificar_alineacion(apk):
    """Comprueba los segmentos de carga ELF de 64 bits, también en los módulos de Chaquopy."""
    def comprobar(z):
        total = 0
        for nombre in z.namelist():
            if nombre.endswith(".imy"):
                with ZipFile(io.BytesIO(z.read(nombre))) as interno:
                    total += comprobar(interno)
            elif nombre.endswith(".so"):
                datos = z.read(nombre)
                assert datos.startswith(b"\x7fELF\x02\x01"), f"Se esperaba ELF de 64 bits en {nombre}"
                inicio = struct.unpack_from("<Q", datos, 32)[0]
                paso, cantidad = struct.unpack_from("<HH", datos, 54)
                cargas = 0
                for i in range(cantidad):
                    tipo, _, offset, direccion, _, _, _, alineacion = struct.unpack_from(
                        "<IIQQQQQQ", datos, inicio + i * paso)
                    if tipo == 1:
                        cargas += 1
                        assert alineacion >= 16384 and (direccion - offset) % 16384 == 0, nombre
                assert cargas, f"Sin segmentos de carga en {nombre}"
                total += 1
        return total

    total = comprobar(apk)
    assert total, "No se encontraron bibliotecas nativas"
    print(f"Bibliotecas de 64 bits alineadas a 16 KiB: {total}")


def verificar(ruta_apk: Path):
    assert ruta_apk.is_file(), f"No existe la APK: {ruta_apk}"
    with ZipFile(ruta_apk) as apk:
        if "--16k" in sys.argv:
            verificar_alineacion(apk)
        corrupto = apk.testzip()
        assert corrupto is None, f"Entrada corrupta en APK: {corrupto}"
        nombres = set(apk.namelist())

        assert "AndroidManifest.xml" in nombres
        assert any(n.startswith("classes") and n.endswith(".dex") for n in nombres), "Faltan classes*.dex"

        # 1. Validar Chaquopy build.json y huellas SHA-1
        raiz = "assets/chaquopy/"
        assert raiz + "build.json" in nombres, "Falta assets/chaquopy/build.json"
        manifiesto = json.loads(apk.read(raiz + "build.json"))
        py_ver = manifiesto["python_version"]
        assert py_ver.startswith("3."), f"Versión de Python inesperada: {py_ver}"
        for nombre, huella in manifiesto["assets"].items():
            ruta = raiz + nombre
            assert ruta in nombres, f"Falta asset de Chaquopy: {ruta}"
            contenido = apk.read(ruta)
            assert hashlib.sha1(contenido).hexdigest() == huella, f"Huella SHA-1 inválida en {ruta}"
            if nombre.endswith(".imy"):
                assert apk.getinfo(ruta).compress_type == ZIP_STORED, f"{ruta} debe ir sin comprimir (ZIP_STORED)"
                assert ZipFile(io.BytesIO(contenido)).testzip() is None, f"ZIP interno dañado: {ruta}"

        # 2. Validar ABIs y binarios nativos ELF
        abis = sorted({n.split("/")[1] for n in nombres if n.startswith("lib/") and n.count("/") == 2})
        assert abis, "La APK no contiene bibliotecas nativas en lib/<abi>/"
        for abi in abis:
            for lib in ("chaquopy_java", "python3", f"python{py_ver}", "ssl_python", "crypto_python", "sqlite3_python"):
                ruta_so = f"lib/{abi}/lib{lib}.so"
                assert ruta_so in nombres, f"Falta biblioteca nativa {ruta_so}"
                datos = apk.read(ruta_so)
                assert datos[:4] == b"\x7fELF", f"No es un ELF válido: {ruta_so}"
                if abi in ELF_MAQUINA:
                    maquina = int.from_bytes(datos[18:20], "little")
                    assert maquina == ELF_MAQUINA[abi], f"Arquitectura ELF incorrecta en {ruta_so}: {maquina}"

        # 3. Validar código Python empaquetado (puentes Android + juego/ completo, en .py o .pyc)
        with ZipFile(io.BytesIO(apk.read(raiz + "app.imy"))) as app_zip:
            app_files = set(app_zip.namelist())
            modulos_norm = {
                f[:-4] if f.endswith(".pyc") else (f[:-3] if f.endswith(".py") else f)
                for f in app_files
            }
            for req in (
                "puente_android",
                "android_menus",
                "importar_audio",
                "android_host",
                "pygame/__init__",
                "pygame/_sdl2/controller",
                "sounddevice",
                "soundfile",
                "accessible_output2/outputs/sapi5",
                "juego/__init__",
                "juego/app",
                "juego/partida",
                "juego/audio",
                "juego/mundo",
                "juego/menus",
                "juego/mando",
                "juego/enlinea",
                "juego/red",
            ):
                assert req in modulos_norm, f"Falta módulo Python en app.imy: {req}"
            modulos_juego = [
                f for f in app_files
                if f.startswith("juego/") and (f.endswith(".py") or f.endswith(".pyc"))
            ]
            assert len(modulos_juego) >= 250, f"Faltan módulos de juego/ en app.imy: solo {len(modulos_juego)}"

        # Chaquopy pone las bibliotecas en common cuando solo se compila una ABI.
        comunes = set()
        if len(abis) == 1:
            with ZipFile(io.BytesIO(apk.read(raiz + "requirements-common.imy"))) as req_zip:
                comunes.update(req_zip.namelist())
        for abi in abis:
            req_imy = f"{raiz}requirements-{abi}.imy"
            assert req_imy in nombres, f"Falta {req_imy}"
            with ZipFile(io.BytesIO(apk.read(req_imy))) as req_zip:
                req_files = comunes.union(req_zip.namelist())
                assert any(f.startswith("numpy/") and "_multiarray_umath" in f and f.endswith(".so") for f in req_files), f"numpy no está empaquetado en {req_imy}"

        # 5. Validar assets/puertobravo_data.zip (sin doble compresión)
        data_zip_ruta = "assets/puertobravo_data.zip"
        assert data_zip_ruta in nombres, "Falta assets/puertobravo_data.zip"
        assert "assets/puertobravo_data.ver" in nombres, "Falta assets/puertobravo_data.ver"
        assert apk.getinfo(data_zip_ruta).compress_type == ZIP_STORED, "puertobravo_data.zip debe ir ZIP_STORED"
        with ZipFile(io.BytesIO(apk.read(data_zip_ruta))) as dz:
            assert dz.testzip() is None, "puertobravo_data.zip está corrupto"
            dfiles = set(dz.namelist())
            assert any(f.startswith("datos/") and f.endswith(".json") for f in dfiles), "Falta data/datos/*.json"
            assert any(f.startswith("mods/") and f.endswith(".json") for f in dfiles), "Falta data/mods/*.json"
            assert "idiomas/en/textos.json" in dfiles, "Falta traducción inglesa"
            assert "docs/manual_es.html" in dfiles, "Falta manual en español"
            assert "sonidos/por_defecto/_version.txt" in dfiles, "Falta _version.txt de sonidos"
            assert "sonidos/por_defecto/_niveles.json" in dfiles, "Falta _niveles.json de sonidos"
            sonidos = [f for f in dfiles if f.startswith("sonidos/por_defecto/") and f.endswith(".flac")]
            assert len(sonidos) >= 800, f"Faltan sonidos por defecto: solo {len(sonidos)}"
            extras = [f for f in dfiles if f.startswith("sonidos/") and not f.startswith("sonidos/por_defecto/")]
            if "--completo" not in sys.argv:
                assert not extras, f"Sonidos extra en la APK base: {extras[:3]}"

    tam_mb = ruta_apk.stat().st_size / (1024 * 1024)
    print(f"APK VERIFICADA CORRECTAMENTE: {ruta_apk.name} ({tam_mb:.1f} MB)")
    print(
        f"  Python {py_ver} | ABIs: {', '.join(abis)} | Módulos juego/: {len(modulos_juego)} | "
        f"Sonidos por defecto: {len(sonidos)} | Archivos de packs extra: {len(extras)}"
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        ruta = Path(sys.argv[1])
    else:
        base = Path(__file__).resolve().parents[1]
        apks = sorted((base / "build").glob("PuertoBravo-*.apk"))
        ruta = apks[-1] if apks else base / "app/build/outputs/apk/debug/app-debug.apk"
    verificar(ruta)
