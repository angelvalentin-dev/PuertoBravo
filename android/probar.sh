#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo "=== 1/2 Pruebas de integración Python (motor real de Puerto Bravo con puente Android) ==="
python3 -m pytest pruebas/test_puente_android.py -v

echo "=== 2/2 Pruebas unitarias Kotlin/JVM y Robolectric ==="
GRADLE_CMD="gradle"
if [[ -x "./gradlew" ]]; then
    GRADLE_CMD="./gradlew"
fi
"$GRADLE_CMD" :app:testDebugUnitTest
