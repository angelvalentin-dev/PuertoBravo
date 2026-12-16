# Puerto Bravo: Ley del Asfalto para Android

Aplicación completa de **Puerto Bravo: Ley del Asfalto** para Android (API 26 en adelante, Android 8.0–16), ejecutando el motor completo de la versión de Windows (`juego/`, más de 290 módulos) junto con todos sus datos, mapas, misiones, oficios, vehículos, combate, radio, música de ambiente, mods, idiomas (español, inglés, polaco, portugués, ruso, vietnamita y chino simplificado), baja visión, multijugador y descargador de componentes.

[Guía del jugador para Android](Guia.txt)

## APK de distribución firmadas

En GitHub, abre **Actions → Compilar APK firmadas → Run workflow** y elige la rama de confianza que quieras compilar. El flujo es manual. Genera las variantes base y ARM64 de 16 KiB sin publicar una versión. En los artefactos de la ejecución descarga los que terminan en `-firmado`. Cada uno contiene la APK y su suma SHA-256.

La compilación y la firma se ejecutan en máquinas separadas. El paso de firma usa los secretos de Actions `ANDROID_KEYSTORE_BASE64` (almacén PKCS12 en Base64) y `ANDROID_KEYSTORE_PASSWORD` (contraseña común del almacén y de la clave con alias `puertobravo`). El flujo comprueba la huella pública del certificado antes de entregar la APK. Conserva una copia de seguridad del almacén y guarda la contraseña por separado. Para actualizar una instalación se necesita la misma clave de firma.

[Comprobaciones por versión de Android](Verificacion.md)

## Qué replica respecto a la versión de Windows

- **Motor y reglas 100 % idénticos**: corre el código real de `juego/` dentro de Android mediante Chaquopy (Python 3.10 + NumPy), leyendo el mismo `data/datos`, los mismos mods de `data/mods` y las mismas traducciones de `data/idiomas`.
- **Audio 3D real**: el mezclador espacial de `juego/audio.py` (ITD, atenuación por distancia, filtro posterior, oclusión, Doppler, radio, música ambiental, voces grabadas y packs de sonidos) sale en tiempo real por `AudioTrack` a 44 100 Hz estéreo. Los archivos FLAC, OGG, MP3 y WAV se decodifican nativamente con `MediaExtractor` y `MediaCodec`.
- **Voz multilingüe y lector de pantalla**: `VozAndroid` conecta `juego/voz.py` con Android `TextToSpeech` (ajustando velocidad, tono, volumen e idioma automáticamente) e informa del estado `hablando()` para que los diálogos continuos avancen solos. Incluye respaldo para TalkBack/Jieshuo y avisos de accesibilidad.
- **Todos los controles**:
  - **Pantalla inmersiva sin botones superpuestos**: toda la pantalla es superficie de gestos (manteniendo la franja inferior solo como texto informativo para baja visión) y ocultando la barra del sistema Android mientras juegas.
  - **Gestos táctiles accesibles de 1, 2 y 3 dedos** adaptados al contexto (menús, escenas, cuadros de texto, a pie en modo brújula o con giros, conducción asistida/libre por niveles o pedal, barcos, vuelo, explorador de mapa y minijuegos), con reasignación completa de gestos de 2 y 3 dedos.
  - **Menús hablados integrados dentro del juego** (sin `AlertDialog` ni tener que encender el lector de pantalla): **Menú de acciones rápidas** (toque con tres dedos), **Menú de ayudas y guía táctil** (tres dedos hacia arriba), **Teclado virtual completo**, **Controles táctiles y herramientas de Android** (también dentro de *Opciones*), **Exportar partida** y **Propuestas de texto**.
  - **Teclado físico Bluetooth/USB** con mapeo 1:1 de todas las teclas de Windows.
  - **Mando Bluetooth/USB** (Xbox, PlayStation y compatibles) conectado a `juego/mando.py`, con vibración en el mando y en el propio teléfono.
- **Texto libre, manuales sin conexión y archivos**:
  - En `EntradaTexto` las propuestas se eligen directamente en un menú hablado del juego; el teclado nativo de Android solo se abre con doble toque cuando quieres escribir texto libre.
  - Los manuales HTML se abren sin conexión en `VisorDocActivity`.
  - Importación y exportación de partidas (`.json`/`.pbs`), mods (`.json`/`.pbm`), música propia (`Mi música`) y packs de sonidos (`.zip`) mediante el selector de archivos de Android (SAF).
- **Pantalla para baja visión**: aplica en vivo los temas de colores y tamaños de letra elegidos en *Opciones → Pantalla para baja visión*.

## Arquitectura y empaquetado

El proyecto usa Gradle, Android Gradle Plugin 8.6.1, Kotlin 2.0.21 y Chaquopy 17.2.0 con `useLegacyPackaging = true`, soporte multi-ABI (`arm64-v8a` y `armeabi-v7a`, ampliable a `x86_64`), Python 3.10 + NumPy 1.26.2, permisos de red para servidores y componentes, y el motor íntegro de Puerto Bravo sincronizado automáticamente desde `../juego` y `../data`.

## Compilación y pruebas

Usa JDK 21, Gradle 8.14.3 y el SDK de Android con API 34. Indica en PUERTOBRAVO_BUILD_PYTHON la ruta absoluta de Python 3.10 para la APK base o de Python 3.13 para la variante de 16 KiB. Esta última se genera en app/build/modernos y solo admite arquitecturas de 64 bits.

```bash
cd android
./probar.sh                              # Pruebas de integración Python + pruebas Kotlin/Robolectric
./compilar.sh                            # Compila y verifica build/PuertoBravo-<version>-android.apk
./compilar.sh -Ppaginas16k=true          # ARM64 con Python 3.13 y NumPy para páginas de 16 KiB
./compilar.sh -Pabis=arm64-v8a           # APK más ligera solo para ARM64
./compilar.sh -Pabis=arm64-v8a,x86_64    # Incluye soporte para emuladores x86_64
./compilar.sh -PcontenidoCompleto=true   # Incluye también radio, música, packs extra y voces en el APK
```

La APK base incluye el motor, los datos, los mods de serie, los idiomas, los manuales y solo el audio predeterminado. Realista se descarga como los demás paquetes. En Opciones → Controles táctiles y herramientas de Android → Sonidos, voces y descargas se accede al catálogo y se selecciona el audio. La instalación conserva los componentes descargados con recibo. La opción de compilación completa es para uso sin conexión.
