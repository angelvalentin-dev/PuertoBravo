# Puerto Bravo: Ley del Asfalto para Android

Aplicación completa de **Puerto Bravo: Ley del Asfalto** para Android (API 26 en adelante, Android 8.0–16), ejecutando el motor completo de la versión de Windows (`juego/`, más de 290 módulos) junto con todos sus datos, mapas, misiones, oficios, vehículos, combate, radio, música de ambiente, mods, idiomas (español, inglés, polaco, portugués, ruso, vietnamita y chino simplificado), baja visión, multijugador y descargador de componentes.

[Guía del jugador para Android](Guia.txt)

## Qué replica respecto a la versión de Windows

- **Motor y reglas 100 % idénticos**: corre el código real de `juego/` dentro de Android mediante Chaquopy (Python 3.10 + NumPy), leyendo el mismo `data/datos`, los mismos mods de `data/mods` y las mismas traducciones de `data/idiomas`.
- **Audio 3D real**: el mezclador espacial de `juego/audio.py` (ITD, atenuación por distancia, filtro posterior, oclusión, Doppler, radio, música ambiental, voces grabadas y packs de sonidos) sale en tiempo real por `AudioTrack` a 44 100 Hz estéreo. Los archivos FLAC, OGG, MP3 y WAV se decodifican nativamente con `MediaExtractor` y `MediaCodec`.
- **Voz multilingüe y lector de pantalla**: `VozAndroid` conecta `juego/voz.py` con Android `TextToSpeech` (ajustando velocidad, tono, volumen e idioma automáticamente) e informa del estado `hablando()` para que los diálogos continuos avancen solos. Incluye respaldo para TalkBack/Jieshuo y avisos de accesibilidad.
- **Todos los controles**:
  - **Gestos táctiles accesibles** adaptados al contexto (menús, escenas, cuadros de texto, a pie, al volante y pantallas especiales), más **barra inferior accesible** (Acciones, Ayuda F1, Repetir, Atrás).
  - **Panel de acciones rápidas** (toque con tres dedos o botón *Acciones*) con todas las categorías y atajos de Windows + **Teclado virtual completo** (A–Z, 0–9, F1–F12, flechas, Intro, Espacio, Tab, Escape, Re/Av Pág, Inicio, Fin).
  - **Teclado físico Bluetooth/USB** con mapeo 1:1 de todas las teclas de Windows.
  - **Mando Bluetooth/USB** (Xbox, PlayStation y compatibles) conectado a `juego/mando.py`, con vibración en el mando y en el propio teléfono.
- **Cuadro de texto nativo, manuales sin conexión y archivos**:
  - Cada `EntradaTexto` abre el cuadro de edición nativo de Android (compatible con teclado en pantalla, dictado por voz, TalkBack/Jieshuo y propuestas rápidas).
  - Los manuales HTML se abren sin conexión en `VisorDocActivity`.
  - Importación y exportación de partidas (`.json`/`.pbs`), mods (`.json`/`.pbm`), música propia (`Mi música`) y packs de sonidos (`.zip`) mediante el selector de archivos de Android (SAF).
- **Pantalla para baja visión**: aplica en vivo los temas de colores y tamaños de letra elegidos en *Opciones → Pantalla para baja visión*.

## Arquitectura y empaquetado

El proyecto usa Gradle, Android Gradle Plugin 8.6.1, Kotlin 2.0.21 y Chaquopy 17.2.0 con `useLegacyPackaging = true`, soporte multi-ABI (`arm64-v8a` y `armeabi-v7a`, ampliable a `x86_64`), Python 3.10 + NumPy 1.26.2, permisos de red para servidores y componentes, y el motor íntegro de Puerto Bravo sincronizado automáticamente desde `../juego` y `../data`.

## Compilación y pruebas

Requisitos: Java 17+, Gradle 8.8+, Android SDK (API 34) y Python 3.

```bash
cd android
./probar.sh                              # Pruebas de integración Python + pruebas Kotlin/Robolectric
./compilar.sh                            # Compila y verifica build/PuertoBravo-<version>-android.apk
./compilar.sh -Pabis=arm64-v8a           # APK más ligera solo para ARM64
./compilar.sh -Pabis=arm64-v8a,x86_64    # Incluye soporte para emuladores x86_64
./compilar.sh -PcontenidoCompleto=true   # Incluye también radio, música, packs extra y voces en el APK
```

La APK base incluye el motor completo, todos los datos, los 11 mods de serie, los 7 idiomas, todos los manuales y los 851 sonidos por defecto (carga en ~2 segundos con decodificación progresiva en segundo plano). Los packs extra de sonidos, voces grabadas, radio y música pueden descargarse directamente desde *Opciones → Actualizaciones → Componentes* o empaquetarse sin conexión con `-PcontenidoCompleto=true`.
