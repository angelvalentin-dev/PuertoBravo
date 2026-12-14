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

APK_ORIGEN="app/build/outputs/apk/debug/app-debug.apk"
VERSION=$(python3 -c 'import re; print(re.search(r"VERSION\s*=\s*\"([^\"]+)\"", open("../juego/__init__.py", encoding="utf-8").read()).group(1))')
mkdir -p build
APK_DEST="build/PuertoBravo-${VERSION}-android.apk"
cp -f "$APK_ORIGEN" "$APK_DEST"

echo "APK generada: $PWD/$APK_DEST ($(du -h "$APK_DEST" | cut -f1))"
python3 pruebas/verificar_apk.py "$APK_DEST"
