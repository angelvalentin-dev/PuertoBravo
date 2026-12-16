#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# Compila Puerto Bravo para Android con Gradle + Chaquopy (multi-ABI, .so alineados y firmados).
# Uso:
#   ./compilar.sh                          -> APK debug arm64-v8a + armeabi-v7a (datos base + sonidos por defecto)
#   ./compilar.sh -Pabis=arm64-v8a         -> APK solo ARM64 (más ligero)
#   ./compilar.sh -PcontenidoCompleto=true -> APK con radio, música, packs extra y voces incluidas

GRADLE_CMD="gradle"
if [[ -x "./gradlew" ]]; then
    GRADLE_CMD="./gradlew"
fi

"$GRADLE_CMD" :app:assembleDebug "$@"

directorio=app/build
sufijo=""
for opcion in "$@"; do
    if [[ "$opcion" == "-Ppaginas16k=true" ]]; then
        directorio=app/build/modernos
        sufijo="-16k"
    fi
done
APK_ORIGEN="$directorio/outputs/apk/debug/app-debug.apk"
VERSION=$(python3 -c 'import re; print(re.search(r"VERSION\s*=\s*\"([^\"]+)\"", open("../juego/__init__.py", encoding="utf-8").read()).group(1))')
mkdir -p build
APK_DEST="build/PuertoBravo-${VERSION}-android${sufijo}.apk"
cp -f "$APK_ORIGEN" "$APK_DEST"

echo "APK generada: $PWD/$APK_DEST ($(du -h "$APK_DEST" | cut -f1))"
verificacion=()
if [[ "$sufijo" == "-16k" ]]; then verificacion+=(--16k); fi
for opcion in "$@"; do
    if [[ "$opcion" == "-PcontenidoCompleto=true" ]]; then verificacion+=(--completo); fi
done
python3 pruebas/verificar_apk.py "$APK_DEST" "${verificacion[@]}"
