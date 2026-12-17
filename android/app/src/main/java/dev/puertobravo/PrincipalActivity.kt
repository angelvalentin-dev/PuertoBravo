package dev.puertobravo

import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ActivityInfo
import android.content.res.Configuration
import android.graphics.Color
import android.hardware.input.InputManager
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.provider.OpenableColumns
import android.text.InputFilter
import android.text.InputType
import android.util.Log
import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import android.widget.EditText
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import kotlin.math.abs

/**
 * Actividad principal de Puerto Bravo: Ley del Asfalto para Android.
 * Pantalla completa inmersiva sin botones superpuestos: todos los menús, ayudas, acciones y
 * herramientas se integran directamente dentro del motor hablado del juego mediante gestos
 * multitáctiles, teclado físico 1:1 o mando Bluetooth/USB.
 */
class PrincipalActivity : Activity(), InputManager.InputDeviceListener {
    companion object {
        private const val TAG = "PB_Principal"
        private const val REQ_IMPORTAR = 701
        private const val REQ_EXPORTAR = 702
    }

    private val bucle = Handler(Looper.getMainLooper())
    private val toques = Toques { orden, dx ->
        if (orden == Orden.DOBLE) pantalla.performClick() else alGesto(orden, dx)
    }
    private var acento = 0
    private var pausaPorAuriculares = false
    private val gestorAudio by lazy { getSystemService(AudioManager::class.java) }
    private val gestorEntrada by lazy { getSystemService(InputManager::class.java) }

    private val focoAudio by lazy {
        AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_GAME)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build()
            )
            .setOnAudioFocusChangeListener { estado ->
                if (estado < 0 && vivo) {
                    conFocoAudio = false
                    alPerderFocoAudio()
                } else if (estado == AudioManager.AUDIOFOCUS_GAIN && vivo && hasWindowFocus()) {
                    conFocoAudio = true
                    if (!pausaPorAuriculares) reanudarConFoco()
                }
            }
            .build()
    }

    private val receptorAuriculares = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.action == AudioManager.ACTION_AUDIO_BECOMING_NOISY) {
                pausaPorAuriculares = true
                alPerderFocoAudio()
            }
        }
    }

    private lateinit var pantalla: PantallaJuego
    private lateinit var voz: VozAndroid
    private lateinit var motor: MotorJuego

    private var vivo = false
    private var conFocoAudio = false
    private var tiempo = 0L
    private var puntero = -1
    private var ultimoEstado = JSONObject()
    private var dialogoTexto: AlertDialog? = null
    private var rutaExportarPendiente = ""
    private var receptorRegistrado = false
    private val ejesPrevios = HashMap<Int, Float>()
    private val hatsPrevios = HashMap<Int, Boolean>()
    private var mandoActivo: Int? = null
    private var entradaLista = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = Color.rgb(7, 25, 39)
        window.navigationBarColor = window.statusBarColor
        volumeControlStream = AudioManager.STREAM_MUSIC

        pantalla = PantallaJuego(this, ::alGesto)
        setContentView(pantalla)
        activarModoInmersivo()

        voz = VozAndroid(this) { texto ->
            bucle.post {
                if (!isDestroyed) pantalla.announceForAccessibility(texto)
            }
        }

        motor = MotorJuego(
            context = this,
            voz = voz,
            enEstado = ::alRecibirEstado,
            enError = ::alRecibirError,
            enVibrar = ::vibrarJuego,
            enAbrirExterno = ::abrirExterno,
            enPedirTexto = ::abrirDialogoTextoDesdePython,
            enBraille = { txt ->
                bucle.post {
                    if (!isDestroyed) {
                        pantalla.detalle = txt
                        pantalla.sendAccessibilityEvent(AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED)
                    }
                }
            },
            enSolicitarImportar = {
                bucle.post { if (!isDestroyed) lanzarSelectorImportar() }
            },
            enSolicitarExportar = { ruta, nombre ->
                bucle.post { if (!isDestroyed) lanzarSelectorExportar(ruta, nombre) }
            },
            enAplicarAjustes = { sens, ori ->
                bucle.post { if (!isDestroyed) aplicarAjustesDesdePython(sens, ori) }
            }
        )

        registrarReceptorAuriculares()
        gestorEntrada?.registerInputDeviceListener(this, bucle)
        pantalla.recibirToque = ::procesarToque

        motor.iniciar()
    }

    private fun activarModoInmersivo() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.setDecorFitsSystemWindows(false)
            window.insetsController?.let { ctrl ->
                ctrl.hide(WindowInsets.Type.statusBars() or WindowInsets.Type.navigationBars())
                ctrl.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            }
        } else {
            @Suppress("DEPRECATION")
            window.decorView.systemUiVisibility = (
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    or View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    or View.SYSTEM_UI_FLAG_FULLSCREEN
                )
        }
    }

    private fun aplicarAjustesDesdePython(sensibilidad: Int, orientacion: Int) {
        val factor = listOf(1f, 1.45f, 0.7f)[sensibilidad.coerceIn(0, 2)]
        toques.umbral = 36f / factor
        val ori = listOf(
            ActivityInfo.SCREEN_ORIENTATION_USER,
            ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT,
            ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        )[orientacion.coerceIn(0, 2)]
        if (requestedOrientation != ori) requestedOrientation = ori
    }

    private fun registrarReceptorAuriculares() {
        try {
            val filtro = IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY)
            if (Build.VERSION.SDK_INT >= 33) {
                registerReceiver(receptorAuriculares, filtro, Context.RECEIVER_NOT_EXPORTED)
            } else {
                @Suppress("DEPRECATION")
                registerReceiver(receptorAuriculares, filtro)
            }
            receptorRegistrado = true
        } catch (e: Exception) {
            Log.w(TAG, "No se pudo registrar receptor de auriculares", e)
        }
    }

    override fun onResume() {
        super.onResume()
        vivo = true
        voz.activa = true
        tiempo = SystemClock.uptimeMillis()
        activarModoInmersivo()
        bucle.post(reloj)
        if (hasWindowFocus()) recuperarFocoAudio()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (!vivo) return
        if (hasFocus) {
            activarModoInmersivo()
            recuperarFocoAudio()
        } else if (dialogoTexto?.isShowing != true) {
            alPerderFocoAudio()
        }
    }

    private fun recuperarFocoAudio() {
        if (!conFocoAudio) {
            conFocoAudio = gestorAudio?.requestAudioFocus(focoAudio) == AudioManager.AUDIOFOCUS_REQUEST_GRANTED
        }
        if (conFocoAudio) reanudarConFoco()
    }

    private fun reanudarConFoco() {
        pausaPorAuriculares = false
        motor.audio.reanudar()
        if (motor.estaListo()) motor.foco(true)
    }

    override fun onUserInteraction() {
        super.onUserInteraction()
        if (vivo && hasWindowFocus() && (pausaPorAuriculares || !conFocoAudio)) recuperarFocoAudio()
    }

    private fun alPerderFocoAudio() {
        acento = 0
        toques.cancelar()
        ejesPrevios.clear()
        hatsPrevios.clear()
        motor.audio.pausar()
        voz.callar()
        if (motor.estaListo()) motor.foco(false)
    }

    override fun onPause() {
        vivo = false
        bucle.removeCallbacks(reloj)
        alPerderFocoAudio()
        gestorAudio?.abandonAudioFocusRequest(focoAudio)
        conFocoAudio = false
        super.onPause()
    }

    override fun onDestroy() {
        dialogoTexto?.dismiss()
        dialogoTexto = null
        if (receptorRegistrado) {
            try { unregisterReceiver(receptorAuriculares) } catch (_: Exception) {}
            receptorRegistrado = false
        }
        try { gestorEntrada?.unregisterInputDeviceListener(this) } catch (_: Exception) {}
        bucle.removeCallbacksAndMessages(null)
        motor.cerrar()
        voz.cerrar()
        super.onDestroy()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        toques.cancelar()
        activarModoInmersivo()
        pantalla.invalidate()
    }

    @Deprecated("Compatibilidad con Android 8+")
    override fun onBackPressed() {
        if (dialogoTexto?.isShowing == true) {
            dialogoTexto?.dismiss()
            activarModoInmersivo()
            return
        }
        if (motor.estaListo()) {
            pulsarTeclaBreve(TecladoAndroid.K_ESCAPE)
        } else {
            finish()
        }
    }

    // ------------------------------------------------------------------ estado desde Python
    private fun alRecibirEstado(estado: JSONObject) {
        if (!entradaLista && motor.estaListo()) {
            entradaLista = true
            detectarMandosConectados()
        }
        ultimoEstado = estado
        if (!estado.optBoolean("activo", true) && estado.optString("contexto") != "cargando") {
            finish()
            return
        }
        if (estado.has("sensibilidad_tactil") && estado.has("orientacion_pantalla")) {
            aplicarAjustesDesdePython(
                estado.optInt("sensibilidad_tactil", 0),
                estado.optInt("orientacion_pantalla", 0)
            )
        }
        if (pantalla.actualizarDesdeEstado(estado)) {
            pantalla.sendAccessibilityEvent(AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED)
        }
    }

    private fun alRecibirError(mensaje: String) {
        pantalla.titulo = "ERROR"
        pantalla.principal = "No se pudo iniciar el juego"
        pantalla.detalle = mensaje
        pantalla.gesto = "Pulsa Atrás para cerrar."
        pantalla.invalidate()
        voz.hablar(mensaje, true)
    }

    // ------------------------------------------------------------------ gestos táctiles
    private fun centroide(e: MotionEvent, excluirIndice: Int = -1): Pair<Float, Float>? {
        val d = resources.displayMetrics.density
        var sx = 0f
        var sy = 0f
        var cuenta = 0
        for (idx in 0 until e.pointerCount) {
            if (idx == excluirIndice) continue
            sx += e.getX(idx)
            sy += e.getY(idx)
            cuenta++
        }
        if (cuenta == 0) return null
        return (sx / cuenta / d) to (sy / cuenta / d)
    }

    private fun procesarToque(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                puntero = e.getPointerId(0)
                val d = resources.displayMetrics.density
                toques.empezar(e.eventTime, e.x / d, e.y / d)
            }
            MotionEvent.ACTION_POINTER_DOWN -> {
                toques.sumar(e.pointerCount)
                centroide(e)?.let { (cx, cy) -> toques.reanclar(cx, cy) }
            }
            MotionEvent.ACTION_MOVE -> {
                centroide(e)?.let { (cx, cy) -> toques.mover(cx, cy) }
            }
            MotionEvent.ACTION_POINTER_UP -> {
                centroide(e)?.let { (cx, cy) -> toques.mover(cx, cy) }
                centroide(e, e.actionIndex)?.let { (cx, cy) -> toques.reanclar(cx, cy) }
            }
            MotionEvent.ACTION_UP -> {
                centroide(e)?.let { (cx, cy) -> toques.mover(cx, cy) }
                toques.terminar(e.eventTime)
            }
            MotionEvent.ACTION_CANCEL -> toques.cancelar()
        }
        return true
    }

    private fun alGesto(orden: Orden, dx: Float) {
        if (!vivo) return
        if (!motor.estaListo()) {
            if (orden == Orden.TOQUE3 || orden == Orden.ARRIBA3) {
                voz.hablar("Puerto Bravo todavía está cargando. Espera unos segundos.", true)
            }
            return
        }
        if (pausaPorAuriculares || !conFocoAudio) recuperarFocoAudio()
        if (orden == Orden.DOBLE) vibrarCorto(18)
        motor.gesto(orden, dx)
    }

    private fun pulsarTeclaBreve(codigo: Int, mod: Int = 0) {
        if (!motor.estaListo()) return
        motor.tecla(codigo, mod, "", true)
        bucle.postDelayed({ if (motor.estaListo()) motor.tecla(codigo, mod, "", false) }, 60)
    }

    // ------------------------------------------------------------------ teclado físico y mandos
    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        if (esEventoMando(event)) {
            if (procesarBoton(event, true)) return true
        }
        if (event.repeatCount > 0) return super.onKeyDown(keyCode, event)
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            @Suppress("DEPRECATION")
            onBackPressed()
            return true
        }
        val k = TecladoAndroid.aPygame(keyCode)
        var uni = event.unicodeChar
        if ((uni and android.view.KeyCharacterMap.COMBINING_ACCENT) != 0) {
            acento = uni and android.view.KeyCharacterMap.COMBINING_ACCENT_MASK
            return true
        }
        if (acento != 0 && uni > 0) {
            val compuesto = android.view.KeyCharacterMap.getDeadChar(acento, uni)
            if (compuesto != 0) uni = compuesto else motor.texto(String(Character.toChars(acento)))
            acento = 0
        }
        val texto = if (uni > 0) String(Character.toChars(uni)) else ""
        if (k != null) {
            motor.tecla(k, TecladoAndroid.modificadores(event.metaState), texto, true)
            return true
        }
        if (texto.isNotEmpty()) {
            motor.texto(texto)
            return true
        }
        return super.onKeyDown(keyCode, event)
    }

    override fun onKeyUp(keyCode: Int, event: KeyEvent): Boolean {
        if (esEventoMando(event)) {
            if (procesarBoton(event, false)) return true
        }
        val k = TecladoAndroid.aPygame(keyCode)
        if (k != null) {
            motor.tecla(k, TecladoAndroid.modificadores(event.metaState), "", false)
            return true
        }
        return super.onKeyUp(keyCode, event)
    }

    private fun procesarBoton(event: KeyEvent, abajo: Boolean): Boolean {
        val eje = TecladoAndroid.gatillo(event.keyCode)
        val boton = TecladoAndroid.botonMandoSdl(event.keyCode)
        if (eje == null && boton == null) return false
        if (event.repeatCount > 0 || !asegurarMandoRegistrado(event.device)) return true
        if (eje != null) enviarEje(eje, if (abajo) 1f else 0f)
        if (boton != null) enviarHat(boton, abajo)
        return true
    }

    override fun onGenericMotionEvent(event: MotionEvent): Boolean {
        if (event.isFromSource(InputDevice.SOURCE_JOYSTICK) && event.action == MotionEvent.ACTION_MOVE) {
            if (!asegurarMandoRegistrado(event.device)) return true
            val dispositivo = event.device ?: return true
            fun admite(eje: Int) = dispositivo.getMotionRange(eje, event.source) != null
            enviarEje(0, event.getAxisValue(MotionEvent.AXIS_X))
            enviarEje(1, event.getAxisValue(MotionEvent.AXIS_Y))
            enviarEje(2, event.getAxisValue(MotionEvent.AXIS_Z))
            enviarEje(3, event.getAxisValue(MotionEvent.AXIS_RZ))
            val lt = maxOf(event.getAxisValue(MotionEvent.AXIS_LTRIGGER), event.getAxisValue(MotionEvent.AXIS_BRAKE))
            val rt = maxOf(event.getAxisValue(MotionEvent.AXIS_RTRIGGER), event.getAxisValue(MotionEvent.AXIS_GAS))
            if (admite(MotionEvent.AXIS_LTRIGGER) || admite(MotionEvent.AXIS_BRAKE)) enviarEje(4, lt)
            if (admite(MotionEvent.AXIS_RTRIGGER) || admite(MotionEvent.AXIS_GAS)) enviarEje(5, rt)
            if (!admite(MotionEvent.AXIS_HAT_X) && !admite(MotionEvent.AXIS_HAT_Y)) return true
            val hx = event.getAxisValue(MotionEvent.AXIS_HAT_X)
            val hy = event.getAxisValue(MotionEvent.AXIS_HAT_Y)
            enviarHat(13, hx < -0.5f)
            enviarHat(14, hx > 0.5f)
            enviarHat(11, hy < -0.5f)
            enviarHat(12, hy > 0.5f)
            return true
        }
        return super.onGenericMotionEvent(event)
    }

    private fun enviarEje(eje: Int, valor: Float) {
        val filtrado = if (abs(valor) < 0.08f) 0f else valor
        val ant = ejesPrevios[eje] ?: 0f
        if (abs(filtrado - ant) >= 0.03f) {
            ejesPrevios[eje] = filtrado
            motor.mandoEje(eje, filtrado)
        }
    }

    private fun enviarHat(boton: Int, abajo: Boolean) {
        if ((hatsPrevios[boton] ?: false) != abajo) {
            hatsPrevios[boton] = abajo
            motor.mandoBoton(boton, abajo)
        }
    }

    private fun esEventoMando(e: KeyEvent): Boolean {
        val s = e.source
        return e.device?.supportsSource(InputDevice.SOURCE_GAMEPAD) == true ||
            (s and InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD ||
            (s and InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK
    }

    private fun asegurarMandoRegistrado(dev: InputDevice?): Boolean {
        if (dev == null || !motor.estaListo()) return false
        if (mandoActivo == null) {
            mandoActivo = dev.id
            motor.mandoConectar(dev.id, dev.name ?: "Mando Android")
        }
        return mandoActivo == dev.id
    }

    private fun detectarMandosConectados() {
        if (!motor.estaListo()) return
        for (id in InputDevice.getDeviceIds()) {
            val dev = InputDevice.getDevice(id) ?: continue
            val s = dev.sources
            if ((s and InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD ||
                (s and InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK
            ) {
                asegurarMandoRegistrado(dev)
            }
        }
    }

    override fun onInputDeviceAdded(deviceId: Int) {
        val dev = InputDevice.getDevice(deviceId) ?: return
        val s = dev.sources
        if ((s and InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD ||
            (s and InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK
        ) {
            asegurarMandoRegistrado(dev)
        }
    }

    override fun onInputDeviceRemoved(deviceId: Int) {
        if (mandoActivo == deviceId) {
            mandoActivo = null
            ejesPrevios.clear()
            hatsPrevios.clear()
            motor.mandoDesconectar(deviceId)
            detectarMandosConectados()
        }
    }

    override fun onInputDeviceChanged(deviceId: Int) = onInputDeviceAdded(deviceId)

    // ------------------------------------------------------------------ teclado nativo solo para texto libre
    private fun abrirDialogoTextoDesdePython(titulo: String, inicial: String, maximo: Int, secreto: Boolean) {
        bucle.post {
            if (!isDestroyed) mostrarDialogoTexto(titulo, inicial, maximo, secreto)
        }
    }

    private fun mostrarDialogoTexto(titulo: String, inicial: String, maximo: Int, secreto: Boolean) {
        dialogoTexto?.dismiss()
        val edit = EditText(this).apply {
            setText(inicial)
            setSelection(inicial.length)
            filters = arrayOf(InputFilter.LengthFilter(maximo.coerceAtLeast(1)))
            inputType = if (secreto) {
                InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            } else {
                InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_AUTO_CORRECT
            }
            contentDescription = titulo
        }
        val d = AlertDialog.Builder(this)
            .setTitle(titulo)
            .setView(edit)
            .setPositiveButton("Aceptar") { _, _ ->
                motor.aceptarTexto(edit.text?.toString() ?: "")
            }
            .setNegativeButton("Cancelar") { _, _ ->
                motor.cancelarTexto()
            }
            .setOnCancelListener {
                motor.cancelarTexto()
            }
            .create()
        d.setOnDismissListener {
            dialogoTexto = null
            activarModoInmersivo()
        }
        d.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE)
        dialogoTexto = d
        d.show()
        edit.requestFocus()
    }

    // ------------------------------------------------------------------ archivos SAF y manuales
    private fun abrirExterno(destino: String): Boolean {
        bucle.post {
            if (isDestroyed) return@post
            try {
                if (destino.startsWith("http://") || destino.startsWith("https://")) {
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(destino)))
                } else {
                    val f = File(destino)
                    if (f.isFile && (destino.endsWith(".html", true) || destino.endsWith(".htm", true))) {
                        startActivity(Intent(this, VisorDocActivity::class.java).putExtra("ruta", f.absolutePath))
                    } else {
                        voz.hablar("Carpeta de Puerto Bravo: ${f.name}. Usa Herramientas de Android dentro del menú del juego para importar o exportar.", true)
                    }
                }
            } catch (e: Exception) {
                Log.w(TAG, "No se pudo abrir $destino", e)
                voz.hablar("No se pudo abrir el recurso en Android.", true)
            }
        }
        return true
    }

    private fun lanzarSelectorImportar() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
        }
        try {
            @Suppress("DEPRECATION")
            startActivityForResult(intent, REQ_IMPORTAR)
        } catch (_: ActivityNotFoundException) {
            voz.hablar("Selector de archivos no disponible en este dispositivo.", true)
        }
    }

    private fun lanzarSelectorExportar(ruta: String, nombre: String) {
        rutaExportarPendiente = ruta
        val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "application/octet-stream"
            putExtra(Intent.EXTRA_TITLE, nombre.ifBlank { "partida.json" })
        }
        try {
            @Suppress("DEPRECATION")
            startActivityForResult(intent, REQ_EXPORTAR)
        } catch (_: ActivityNotFoundException) {
            voz.hablar("Selector de archivos no disponible.", true)
        }
    }

    @Deprecated("Selector SAF compatible con API 26+")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode != RESULT_OK) return
        val uri = data?.data ?: return
        if (requestCode == REQ_IMPORTAR) {
            Thread {
                try {
                    val nombre = nombreDesdeUri(uri) ?: "archivo_importado"
                    val entrada = requireNotNull(contentResolver.openInputStream(uri))
                    val temp = entrada.use { inp ->
                        val archivo = File.createTempFile("import_", ".tmp", cacheDir)
                        try {
                            FileOutputStream(archivo).use { out -> require(inp.copyTo(out) > 0) }
                            archivo
                        } catch (e: Exception) {
                            archivo.delete()
                            throw e
                        }
                    }
                    motor.importarArchivo(temp.absolutePath, nombre) { resultado ->
                        voz.hablar(resultado, true)
                    }
                } catch (e: Exception) {
                    bucle.post { voz.hablar("Error al leer el archivo: ${e.message}", true) }
                }
            }.start()
        } else if (requestCode == REQ_EXPORTAR && rutaExportarPendiente.isNotEmpty()) {
            val origen = File(rutaExportarPendiente)
            rutaExportarPendiente = ""
            Thread {
                val ok = try {
                    requireNotNull(contentResolver.openOutputStream(uri, "wt")).use { out ->
                        origen.inputStream().use { inp -> inp.copyTo(out) }
                    }
                    true
                } catch (_: Exception) {
                    false
                }
                bucle.post {
                    voz.hablar(if (ok) "Partida exportada correctamente." else "No se pudo exportar la partida.", true)
                }
            }.start()
        }
    }

    private fun nombreDesdeUri(uri: Uri): String? {
        return try {
            contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                if (c.moveToFirst()) c.getString(0) else null
            }
        } catch (_: Exception) {
            uri.lastPathSegment
        }
    }

    // ------------------------------------------------------------------ vibración
    private fun vibrarJuego(grave: Double, agudo: Double, ms: Int) {
        val fuerza = ((maxOf(grave, agudo) * 255.0).toInt()).coerceIn(40, 255)
        vibrarCorto(ms.toLong().coerceIn(15L, 900L), fuerza)
    }

    private fun vibrarCorto(ms: Long, amplitud: Int = VibrationEffect.DEFAULT_AMPLITUDE) {
        try {
            val vib: Vibrator? = if (Build.VERSION.SDK_INT >= 31) {
                getSystemService(VibratorManager::class.java)?.defaultVibrator
            } else {
                @Suppress("DEPRECATION")
                getSystemService(Vibrator::class.java)
            }
            if (vib?.hasVibrator() == true) {
                vib.vibrate(VibrationEffect.createOneShot(ms, amplitud))
            }
        } catch (_: Exception) {}
    }

    // ------------------------------------------------------------------ bucle principal
    private val reloj = object : Runnable {
        override fun run() {
            if (!vivo) return
            val ahora = SystemClock.uptimeMillis()
            val dt = (ahora - tiempo).coerceIn(0L, 100L) / 1000.0
            tiempo = ahora
            val ctx = ultimoEstado.optString("contexto", "")
            if (hasWindowFocus() && motor.estaListo()) {
                val permitirMantener = ctx == "pie" || ctx == "coche" || ctx == "pantalla"
                toques.reloj(ahora, permitirMantener)
                motor.paso(dt)
            }
            val espera = if (ctx == "menu" || ctx == "texto") 55L else 40L
            bucle.postDelayed(this, espera)
        }
    }
}
