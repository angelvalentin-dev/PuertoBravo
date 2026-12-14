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
import android.view.Gravity
import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.ViewGroup
import android.view.accessibility.AccessibilityEvent
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import kotlin.math.abs

/**
 * Actividad principal de Puerto Bravo: Ley del Asfalto para Android.
 * Ejecuta el motor completo de la versión de Windows con gestos táctiles accesibles,
 * teclado físico 1:1, mandos Bluetooth/USB, audio 3D real, voz nativa multilingüe,
 * cuadro de texto nativo, manuales sin conexión e importación/exportación de archivos.
 */
class PrincipalActivity : Activity(), InputManager.InputDeviceListener {
    companion object {
        private const val TAG = "PB_Principal"
        private const val REQ_IMPORTAR = 701
        private const val REQ_EXPORTAR = 702
    }

    private val prefs by lazy { getSharedPreferences("puertobravo_android", MODE_PRIVATE) }
    private val bucle = Handler(Looper.getMainLooper())
    private val toques = Toques(::alGesto)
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
                    alPerderFocoAudio()
                } else if (estado == AudioManager.AUDIOFOCUS_GAIN && vivo && hasWindowFocus()) {
                    conFocoAudio = true
                    motor.audio.reanudar()
                }
            }
            .build()
    }

    private val receptorAuriculares = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.action == AudioManager.ACTION_AUDIO_BECOMING_NOISY) {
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
    private var ultimaEntradaId = -1
    private var dialogoAbierto: AlertDialog? = null
    private var rutaExportarPendiente = ""
    private var receptorRegistrado = false
    private val ejesPrevios = HashMap<Int, Float>()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = Color.rgb(7, 25, 39)
        window.navigationBarColor = window.statusBarColor
        volumeControlStream = AudioManager.STREAM_MUSIC

        pantalla = PantallaJuego(this, ::alGesto)
        setContentView(construirVista())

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
            }
        )

        aplicarPreferenciasTactiles()
        registrarReceptorAuriculares()
        gestorEntrada?.registerInputDeviceListener(this, bucle)
        pantalla.setOnTouchListener { _, e -> procesarToque(e) }

        motor.iniciar()
        bucle.postDelayed({ detectarMandosConectados() }, 1200)
    }

    private fun construirVista(): ViewGroup {
        val raiz = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.rgb(7, 25, 39))
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        }
        raiz.addView(
            pantalla,
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f)
        )

        val barra = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.rgb(12, 32, 48))
            setPadding(8, 6, 8, 6)
        }

        fun boton(etiqueta: String, descripcion: String, accion: () -> Unit): Button {
            return Button(this).apply {
                text = etiqueta
                contentDescription = descripcion
                setTextColor(Color.rgb(255, 224, 102))
                setBackgroundColor(Color.rgb(20, 50, 74))
                textSize = 13f
                isAllCaps = false
                setOnClickListener { accion() }
                layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
                    setMargins(4, 2, 4, 2)
                }
            }
        }

        barra.addView(boton("Acciones", "Abrir panel de todas las acciones y teclas") { mostrarPanelAcciones() })
        barra.addView(boton("Ayuda F1", "Escuchar ayuda de la pantalla actual") { pulsarTeclaBreve(TecladoAndroid.K_F1) })
        barra.addView(boton("Repetir", "Repetir el último mensaje") { pulsarTeclaBreve(TecladoAndroid.K_PERIOD) })
        barra.addView(boton("Atrás", "Volver o abrir menú de pausa") { pulsarTeclaBreve(TecladoAndroid.K_ESCAPE) })

        raiz.addView(barra, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        return raiz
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

    private fun aplicarPreferenciasTactiles() {
        val sens = listOf(1f, 1.45f, 0.7f)[prefs.getInt("sensibilidad", 0).coerceIn(0, 2)]
        toques.umbral = 36f / sens
        val ori = listOf(
            ActivityInfo.SCREEN_ORIENTATION_USER,
            ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT,
            ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        )[prefs.getInt("orientacion", 0).coerceIn(0, 2)]
        if (requestedOrientation != ori) requestedOrientation = ori
        if (motor.estaListo()) {
            motor.configurarTactil(prefs.getBoolean("marcha_auto", false), prefs.getBoolean("correr", false))
        }
    }

    override fun onResume() {
        super.onResume()
        vivo = true
        voz.activa = true
        tiempo = SystemClock.uptimeMillis()
        bucle.post(reloj)
        if (hasWindowFocus()) recuperarFocoAudio()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (!vivo) return
        if (hasFocus) {
            recuperarFocoAudio()
            if (motor.estaListo()) motor.foco(true)
        } else if (dialogoAbierto == null || dialogoAbierto?.isShowing != true) {
            alPerderFocoAudio()
        }
    }

    private fun recuperarFocoAudio() {
        if (!conFocoAudio) {
            conFocoAudio = gestorAudio?.requestAudioFocus(focoAudio) == AudioManager.AUDIOFOCUS_REQUEST_GRANTED
        }
        motor.audio.reanudar()
    }

    private fun alPerderFocoAudio() {
        toques.cancelar()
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
        dialogoAbierto?.dismiss()
        dialogoAbierto = null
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
        pantalla.invalidate()
    }

    @Deprecated("Compatibilidad con Android 8+")
    override fun onBackPressed() {
        if (dialogoAbierto?.isShowing == true) {
            dialogoAbierto?.dismiss()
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
        ultimoEstado = estado
        if (!estado.optBoolean("activo", true) && estado.optString("contexto") != "cargando") {
            finish()
            return
        }
        pantalla.actualizarDesdeEstado(estado)
        pantalla.sendAccessibilityEvent(AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED)

        // Si se ha abierto una pantalla EntradaTexto, abrir automáticamente el cuadro de texto nativo
        val entrada = estado.optJSONObject("entrada_texto")
        if (entrada != null) {
            val id = entrada.optInt("id", -1)
            if (id != ultimaEntradaId) {
                ultimaEntradaId = id
                mostrarDialogoTexto(
                    titulo = entrada.optString("titulo", "Escribir"),
                    inicial = entrada.optString("texto", ""),
                    maximo = entrada.optInt("maximo", 120),
                    secreto = entrada.optBoolean("secreto", false),
                    propuestas = entrada.optJSONArray("propuestas")
                )
            }
        }
    }

    private fun alRecibirError(mensaje: String) {
        pantalla.titulo = "ERROR"
        pantalla.principal = "No se pudo iniciar el juego"
        pantalla.detalle = mensaje
        pantalla.gesto = "Pulsa Atrás para cerrar o toca Acciones para reintentar."
        pantalla.invalidate()
        voz.hablar(mensaje, true)
    }

    // ------------------------------------------------------------------ gestos táctiles
    private fun procesarToque(e: MotionEvent): Boolean {
        val d = resources.displayMetrics.density
        val i = e.findPointerIndex(puntero)
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                puntero = e.getPointerId(0)
                toques.empezar(e.eventTime, e.x / d, e.y / d)
            }
            MotionEvent.ACTION_POINTER_DOWN -> toques.sumar(e.pointerCount)
            MotionEvent.ACTION_MOVE, MotionEvent.ACTION_POINTER_UP, MotionEvent.ACTION_UP -> {
                if (i >= 0) toques.mover(e.getX(i) / d, e.getY(i) / d)
                if (e.actionMasked == MotionEvent.ACTION_UP) toques.terminar(e.eventTime)
            }
            MotionEvent.ACTION_CANCEL -> toques.cancelar()
        }
        return true
    }

    private fun alGesto(orden: Orden, dx: Float) {
        if (!vivo) return
        if (orden == Orden.MENU) {
            mostrarPanelAcciones()
            return
        }
        if (!motor.estaListo()) return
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
            val b = TecladoAndroid.botonMandoSdl(keyCode)
            if (b != null && event.repeatCount == 0) {
                asegurarMandoRegistrado(event.device)
                motor.mandoBoton(b, true)
                return true
            }
        }
        if (event.repeatCount > 0) return super.onKeyDown(keyCode, event)
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            @Suppress("DEPRECATION")
            onBackPressed()
            return true
        }
        val k = TecladoAndroid.aPygame(keyCode)
        val uni = event.unicodeChar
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
            val b = TecladoAndroid.botonMandoSdl(keyCode)
            if (b != null) {
                motor.mandoBoton(b, false)
                return true
            }
        }
        val k = TecladoAndroid.aPygame(keyCode)
        if (k != null) {
            motor.tecla(k, TecladoAndroid.modificadores(event.metaState), "", false)
            return true
        }
        return super.onKeyUp(keyCode, event)
    }

    override fun onGenericMotionEvent(event: MotionEvent): Boolean {
        if ((event.source and InputDevice.SOURCE_JOYSTICK) != 0 && event.action == MotionEvent.ACTION_MOVE) {
            asegurarMandoRegistrado(event.device)
            enviarEje(0, event.getAxisValue(MotionEvent.AXIS_X))
            enviarEje(1, event.getAxisValue(MotionEvent.AXIS_Y))
            enviarEje(2, event.getAxisValue(MotionEvent.AXIS_Z))
            enviarEje(3, event.getAxisValue(MotionEvent.AXIS_RZ))
            val lt = maxOf(event.getAxisValue(MotionEvent.AXIS_LTRIGGER), event.getAxisValue(MotionEvent.AXIS_BRAKE))
            val rt = maxOf(event.getAxisValue(MotionEvent.AXIS_RTRIGGER), event.getAxisValue(MotionEvent.AXIS_GAS))
            enviarEje(4, lt)
            enviarEje(5, rt)
            // Cruceta analógica (HAT)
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

    private val hatsPrevios = HashMap<Int, Boolean>()
    private fun enviarHat(boton: Int, abajo: Boolean) {
        if (hatsPrevios[boton] != abajo) {
            hatsPrevios[boton] = abajo
            motor.mandoBoton(boton, abajo)
        }
    }

    private fun esEventoMando(e: KeyEvent): Boolean {
        val s = e.source
        return (s and InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD ||
            (s and InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK
    }

    private val mandosVistos = HashSet<Int>()
    private fun asegurarMandoRegistrado(dev: InputDevice?) {
        if (dev == null || !motor.estaListo()) return
        if (mandosVistos.add(dev.id)) {
            motor.mandoConectar(dev.id, dev.name ?: "Mando Bluetooth")
        }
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
        if (mandosVistos.remove(deviceId) && motor.estaListo()) {
            motor.mandoDesconectar(deviceId)
        }
    }

    override fun onInputDeviceChanged(deviceId: Int) {}

    // ------------------------------------------------------------------ panel de acciones rápidas y teclado virtual
    private fun mostrarPanelAcciones() {
        if (!motor.estaListo()) {
            voz.hablar("Puerto Bravo todavía está cargando. Espera unos segundos.", true)
            return
        }
        motor.consultarAccionesRapidas { jsonStr ->
            val cats = try { JSONArray(jsonStr) } catch (_: Exception) { JSONArray() }
            val titulos = mutableListOf<String>()
            for (i in 0 until cats.length()) {
                titulos.add(cats.getJSONObject(i).optString("titulo", "Acciones"))
            }
            titulos.add("Teclado virtual completo")
            titulos.add("Herramientas de Android (importar, exportar, manual y gestos)")

            mostrarDialogoLista("Panel de acciones de Puerto Bravo", titulos) { idx ->
                when {
                    idx < cats.length() -> {
                        val cat = cats.getJSONObject(idx)
                        val arr = cat.optJSONArray("acciones") ?: JSONArray()
                        val nombres = mutableListOf<String>()
                        for (j in 0 until arr.length()) {
                            val o = arr.getJSONObject(j)
                            nombres.add("${o.optString("nombre")} — ${o.optString("pista")}")
                        }
                        mostrarDialogoLista(cat.optString("titulo", "Acciones"), nombres) { j ->
                            val o = arr.getJSONObject(j)
                            val key = o.optInt("key")
                            val mod = o.optInt("mod", 0)
                            val pulsoMs = (o.optDouble("pulso", 0.06) * 1000.0).toLong().coerceAtLeast(50L)
                            motor.tecla(key, mod, "", true)
                            bucle.postDelayed({ if (motor.estaListo()) motor.tecla(key, mod, "", false) }, pulsoMs)
                        }
                    }
                    idx == cats.length() -> mostrarTecladoVirtual()
                    else -> mostrarHerramientasAndroid()
                }
            }
        }
    }

    private fun mostrarTecladoVirtual() {
        val opciones = mutableListOf<Pair<String, Int>>()
        opciones.add("Intro (Entrar / Aceptar)" to TecladoAndroid.K_RETURN)
        opciones.add("Espacio (Atacar / Freno mano)" to TecladoAndroid.K_SPACE)
        opciones.add("Escape (Pausa / Volver)" to TecladoAndroid.K_ESCAPE)
        opciones.add("Tabulador (Radar)" to TecladoAndroid.K_TAB)
        opciones.add("Flecha Arriba" to TecladoAndroid.K_UP)
        opciones.add("Flecha Abajo" to TecladoAndroid.K_DOWN)
        opciones.add("Flecha Izquierda" to TecladoAndroid.K_LEFT)
        opciones.add("Flecha Derecha" to TecladoAndroid.K_RIGHT)
        for (i in 1..12) opciones.add("F$i" to (TecladoAndroid.K_F1 + i - 1))
        for (c in 'A'..'Z') opciones.add("Letra $c" to (TecladoAndroid.K_a + (c - 'A')))
        for (d in '0'..'9') opciones.add("Número $d" to (TecladoAndroid.K_0 + (d - '0')))
        opciones.add("Coma (,)" to TecladoAndroid.K_COMMA)
        opciones.add("Punto (.)" to TecladoAndroid.K_PERIOD)
        opciones.add("Inicio (Home)" to TecladoAndroid.K_HOME)
        opciones.add("Fin (End)" to TecladoAndroid.K_END)
        opciones.add("Retroceder página (Re Pág)" to TecladoAndroid.K_PAGEUP)
        opciones.add("Avanzar página (Av Pág)" to TecladoAndroid.K_PAGEDOWN)
        opciones.add("Retroceso (Backspace)" to TecladoAndroid.K_BACKSPACE)

        mostrarDialogoLista("Teclado virtual", opciones.map { it.first }) { idx ->
            pulsarTeclaBreve(opciones[idx].second)
        }
    }

    private fun mostrarHerramientasAndroid() {
        val marchaAuto = prefs.getBoolean("marcha_auto", false)
        val correr = prefs.getBoolean("correr", false)
        val sensNombres = listOf("Normal", "Alta", "Baja")
        val sensIdx = prefs.getInt("sensibilidad", 0).coerceIn(0, 2)
        val oriNombres = listOf("Automática", "Vertical", "Horizontal")
        val oriIdx = prefs.getInt("orientacion", 0).coerceIn(0, 2)

        val opciones = listOf(
            "Modo caminar: ${if (marchaAuto) "Automático (deslizar arriba)" else "Mantener pulsado"}",
            "Correr al andar táctil: ${if (correr) "Sí" else "No"}",
            "Sensibilidad de gestos: ${sensNombres[sensIdx]}",
            "Orientación de pantalla: ${oriNombres[oriIdx]}",
            "Abrir manual de Puerto Bravo sin conexión",
            "Importar partida, mod, pack de sonidos o música",
            "Exportar una partida guardada"
        )
        mostrarDialogoLista("Herramientas de Android", opciones) { idx ->
            when (idx) {
                0 -> {
                    val nuevo = !marchaAuto
                    prefs.edit().putBoolean("marcha_auto", nuevo).apply()
                    aplicarPreferenciasTactiles()
                    voz.hablar(if (nuevo) "Caminar automático activado." else "Caminar manteniendo pulsado activado.", true)
                }
                1 -> {
                    val nuevo = !correr
                    prefs.edit().putBoolean("correr", nuevo).apply()
                    aplicarPreferenciasTactiles()
                    voz.hablar(if (nuevo) "Correr activado." else "Correr desactivado.", true)
                }
                2 -> {
                    val nuevo = (sensIdx + 1) % 3
                    prefs.edit().putInt("sensibilidad", nuevo).apply()
                    aplicarPreferenciasTactiles()
                    voz.hablar("Sensibilidad de gestos: ${sensNombres[nuevo]}.", true)
                }
                3 -> {
                    val nuevo = (oriIdx + 1) % 3
                    prefs.edit().putInt("orientacion", nuevo).apply()
                    aplicarPreferenciasTactiles()
                    voz.hablar("Orientación: ${oriNombres[nuevo]}.", true)
                }
                4 -> motor.consultarManual { ruta ->
                    if (ruta.isNotBlank()) abrirExterno(ruta)
                    else voz.hablar("No se encontró el manual local.", true)
                }
                5 -> lanzarSelectorImportar()
                6 -> elegirPartidaParaExportar()
            }
        }
    }

    private fun mostrarDialogoLista(titulo: String, items: List<String>, alElegir: (Int) -> Unit) {
        dialogoAbierto?.dismiss()
        val d = AlertDialog.Builder(this)
            .setTitle(titulo)
            .setItems(items.toTypedArray()) { _, which -> alElegir(which) }
            .setNegativeButton("Cerrar", null)
            .create()
        dialogoAbierto = d
        d.show()
    }

    // ------------------------------------------------------------------ cuadro de texto nativo
    private fun abrirDialogoTextoDesdePython(titulo: String, inicial: String, maximo: Int, secreto: Boolean) {
        bucle.post {
            if (!isDestroyed) mostrarDialogoTexto(titulo, inicial, maximo, secreto, null)
        }
    }

    private fun mostrarDialogoTexto(
        titulo: String, inicial: String, maximo: Int, secreto: Boolean, propuestas: JSONArray?
    ) {
        dialogoAbierto?.dismiss()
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
        val builder = AlertDialog.Builder(this)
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
        if (propuestas != null && propuestas.length() > 0) {
            builder.setNeutralButton("Propuestas") { _, _ ->
                val lista = (0 until propuestas.length()).map { propuestas.optString(it) }
                mostrarDialogoLista("Elige una propuesta", lista) { idx ->
                    motor.aceptarTexto(lista[idx])
                }
            }
        }
        val d = builder.create()
        dialogoAbierto = d
        d.show()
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
                        voz.hablar("Carpeta de Puerto Bravo: ${f.name}. Usa Herramientas de Android para importar o exportar.", true)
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

    private fun elegirPartidaParaExportar() {
        motor.consultarPartidas { jsonStr ->
            val arr = try { JSONArray(jsonStr) } catch (_: Exception) { JSONArray() }
            if (arr.length() == 0) {
                voz.hablar("Todavía no hay partidas guardadas para exportar.", true)
                return@consultarPartidas
            }
            val nombres = (0 until arr.length()).map { arr.getJSONObject(it).optString("nombre") }
            mostrarDialogoLista("Elige la partida a exportar", nombres) { idx ->
                val obj = arr.getJSONObject(idx)
                rutaExportarPendiente = obj.optString("ruta")
                val nombre = obj.optString("nombre", "partida.json")
                val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "application/octet-stream"
                    putExtra(Intent.EXTRA_TITLE, nombre)
                }
                try {
                    @Suppress("DEPRECATION")
                    startActivityForResult(intent, REQ_EXPORTAR)
                } catch (_: ActivityNotFoundException) {
                    voz.hablar("Selector de archivos no disponible.", true)
                }
            }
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
                    val temp = File(cacheDir, "import_${System.currentTimeMillis()}_$nombre")
                    contentResolver.openInputStream(uri)?.use { inp ->
                        FileOutputStream(temp).use { out -> inp.copyTo(out) }
                    }
                    motor.importarArchivo(temp.absolutePath, nombre) { resultado ->
                        temp.delete()
                        voz.hablar(resultado, true)
                    }
                } catch (e: Exception) {
                    bucle.post { voz.hablar("Error al leer el archivo: ${e.message}", true) }
                }
            }.start()
        } else if (requestCode == REQ_EXPORTAR && rutaExportarPendiente.isNotEmpty()) {
            val origen = File(rutaExportarPendiente)
            Thread {
                val ok = try {
                    contentResolver.openOutputStream(uri, "wt")?.use { out ->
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

    // ------------------------------------------------------------------ bucle de 30 fps
    private val reloj = object : Runnable {
        override fun run() {
            if (!vivo) return
            val ahora = SystemClock.uptimeMillis()
            val dt = (ahora - tiempo).coerceIn(0L, 100L) / 1000.0
            tiempo = ahora
            if (hasWindowFocus() && motor.estaListo()) {
                val ctx = ultimoEstado.optString("contexto", "")
                val permitirMantener = ctx == "pie" || ctx == "coche" || ctx == "pantalla"
                toques.reloj(ahora, permitirMantener)
                motor.paso(dt)
            }
            bucle.postDelayed(this, 32L)
        }
    }
}
