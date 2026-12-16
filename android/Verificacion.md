# Comprobaciones de Puerto Bravo en Android

La APK base admite ARM de 32 y 64 bits desde Android 8.0. En un teléfono ARM64 con páginas de 16 KiB usa la variante de 64 bits compilada con Python 3.13. Las dos utilizan el mismo identificador de aplicación. Para actualizar sin desinstalar, la firma debe coincidir con la de la aplicación instalada.

## Cobertura por versión

| Android | API | Qué comprobar |
|---|---|---|
| 8.0 y 8.1 | 26 y 27 | Arranque, foco de audio, vibración y selector de documentos. Se probaron acciones accesibles y gatillos digitales en API 26 con Robolectric. |
| 9 | 28 | Descarga HTTPS y vuelta al juego tras usar el selector de documentos. |
| 10 | 29 | Importación y exportación mediante el selector del sistema, sin rutas públicas fijas. |
| 11 | 30 | Detección del servicio de síntesis y modo inmersivo con los controles de ventana del sistema. |
| 12 y 12L | 31 y 32 | Vibración con VibratorManager y mando ya emparejado por el sistema. |
| 13 | 33 | Registro del receptor de auriculares y acciones accesibles. Prueba de acciones y gatillos en Robolectric. |
| 14 | 34 | Plataforma objetivo. Pruebas Kotlin de teclado, gestos, acciones accesibles y pantalla con Robolectric. |
| 15 | 35 | Acciones y gatillos en Robolectric. En equipos de 16 KiB comprobar la variante ARM64. |
| 16 y posteriores | 36 o superior | Pendientes las pruebas de ejecución, navegación del sistema, orientación y audio en equipos reales. |

Robolectric simula las API del sistema. La prueba del puente usa el motor real con audio y entradas simulados. Quedan pendientes las siguientes pruebas en hardware.

## Recorrido en un teléfono

1. Arrancar sin conexión y comprobar que se oye el menú de inicio. Activar el lector y comprobar sus acciones sobre la vista de juego.
2. En Opciones → Controles táctiles y herramientas de Android → Sonidos, voces y descargas, abrir Componentes. Instalar Realista y las voces de español. Volver, explorar los paquetes y aplicar Realista con doble toque. Comprobar el sonido de muestra y volver a Por defecto.
3. Cambiar la voz local, la velocidad y el tono. Elegir el idioma de las grabaciones y reproducir una escena con cada protagonista. Cerrar y volver a abrir. Comprobar que siguen las selecciones y que Componentes reconoce lo instalado.
4. Repetir una descarga interrumpiendo la red. Comprobar que se puede reintentar y que la partida, los sonidos anteriores y la configuración siguen disponibles.
5. Probar a pie, conducción, mapa, vuelo, diálogos, entrada de texto y minijuegos. Usar Acciones y el teclado virtual para los atajos con modificadores.
6. Repetir con un mando Bluetooth y después con uno USB. Conectar antes y después del arranque. Probar cruceta, ambos ejes, gatillos y botones. Desconectar con un control pulsado y volver desde segundo plano. Comprobar que se detiene el movimiento y que siguen funcionando los gestos.

## Referencias técnicas

La instalación usa el [almacenamiento privado](https://developer.android.com/training/data-storage/app-specific). La voz se elige con [TextToSpeech](https://developer.android.com/reference/android/speech/tts/TextToSpeech#setVoice(android.speech.tts.Voice)). Los [eventos de mando](https://developer.android.com/games/sdk/game-controller/controller-input) pueden llegar como botones o ejes. Para Android 14 se revisaron los [receptores registrados en ejecución](https://developer.android.com/about/versions/14/behavior-changes-14). La variante de 64 bits sigue las recomendaciones sobre [páginas de 16 KiB](https://developer.android.com/guide/practices/page-sizes) y [bibliotecas de Chaquopy](https://chaquo.com/chaquopy/doc/current/changelog.html).
