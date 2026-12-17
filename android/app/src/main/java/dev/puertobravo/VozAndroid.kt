package dev.puertobravo

import android.content.Context
import android.media.AudioAttributes
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import java.util.Locale
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

/**
 * Síntesis de voz accesible en Android con cambio automático de idioma (es, en, pl, pt, ru, vi, zh),
 * seguimiento de estado hablando() para diálogos continuos y respaldo para lector de pantalla.
 */
class VozAndroid(
    context: Context,
    private val enAvisoAccesible: (String) -> Unit
) {
    private val appCtx = context.applicationContext
    private val principal = Handler(Looper.getMainLooper())
    private val preferencias = appCtx.getSharedPreferences("voz", Context.MODE_PRIVATE)
    @Volatile private var opciones = emptyList<android.speech.tts.Voice>()
    @Volatile private var elegida = ""
    private var tts: TextToSpeech? = null
    private val lista = AtomicBoolean(false)
    private val error = AtomicBoolean(false)
    private val hablandoAhora = AtomicBoolean(false)
    private val mensajes = java.util.concurrent.ConcurrentHashMap<String, String>()
    private val seq = AtomicInteger(0)
    @Volatile private var idiomaActual = "es"
    private var velocidad = 1.0f
    private var tono = 1.0f
    private var volumen = 1.0f
    private val pendientes = mutableListOf<Pair<String, Boolean>>()
    @Volatile var activa = true

    init {
        try {
            tts = TextToSpeech(appCtx) { resultado ->
                principal.post {
                    val motor = tts ?: return@post
                    if (resultado == TextToSpeech.SUCCESS) {
                        aplicarIdiomaInterno(motor, idiomaActual)
                        motor.setAudioAttributes(
                            AudioAttributes.Builder()
                                .setUsage(AudioAttributes.USAGE_GAME)
                                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                                .build()
                        )
                        motor.setSpeechRate(velocidad)
                        motor.setPitch(tono)
                        motor.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                            override fun onStart(id: String?) { hablandoAhora.set(true) }
                            override fun onDone(id: String?) { finalizar(id) }
                            override fun onStop(id: String?, interrupted: Boolean) { finalizar(id) }
                            @Deprecated("Compatibilidad con versiones anteriores de Android")
                            override fun onError(id: String?) {
                                val aviso = id?.let { mensajes.remove(it) }
                                finalizar(id)
                                if (activa && aviso != null) enAvisoAccesible(aviso)
                            }
                            private fun finalizar(id: String?) {
                                if (id != null) mensajes.remove(id)
                                if (id == "pb_${seq.get()}") hablandoAhora.set(false)
                            }
                        })
                        lista.set(true)
                        error.set(false)
                        val cola = synchronized(pendientes) {
                            val copia = pendientes.toList()
                            pendientes.clear()
                            copia
                        }
                        for ((txt, intr) in cola) {
                            hablar(txt, intr)
                        }
                    } else {
                        error.set(true)
                        lista.set(false)
                        val aviso = synchronized(pendientes) {
                            pendientes.lastOrNull()?.first.also { pendientes.clear() }
                        }
                        if (activa && aviso != null) enAvisoAccesible(aviso)
                        Log.w("PB_Voz", "TextToSpeech no se pudo inicializar: $resultado")
                    }
                }
            }
        } catch (e: Exception) {
            error.set(true)
            Log.e("PB_Voz", "Excepción al crear TextToSpeech", e)
        }
    }

    private fun localeDe(cod: String): Locale = when (cod.lowercase()) {
        "en" -> Locale.ENGLISH
        "pt" -> Locale("pt", "BR")
        "pl" -> Locale("pl", "PL")
        "ru" -> Locale("ru", "RU")
        "vi" -> Locale("vi", "VN")
        "zh" -> Locale.SIMPLIFIED_CHINESE
        else -> Locale("es", "ES")
    }

    private fun aplicarIdiomaInterno(motor: TextToSpeech, cod: String) {
        val loc = localeDe(cod)
        val r = motor.setLanguage(loc)
        if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) {
            motor.setLanguage(Locale(cod))
        }
        opciones = motor.voices.orEmpty().filter {
            it.locale.language == loc.language && !it.isNetworkConnectionRequired &&
                TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED !in it.features.orEmpty()
        }.sortedBy { it.name }
        val guardada = preferencias.getString(cod, "")
        val voz = opciones.find { it.name == guardada }
        elegida = if (voz != null && motor.setVoice(voz) == TextToSpeech.SUCCESS) voz.name else ""
    }

    fun vozActual(): String = elegida

    fun cambiarVoz(delta: Int): Boolean {
        val disponibles = opciones
        if (!lista.get() || disponibles.isEmpty()) return false
        val idioma = idiomaActual
        val indice = disponibles.indexOfFirst { it.name == elegida } + 1
        val nueva = disponibles.getOrNull(Math.floorMod(indice + delta, disponibles.size + 1) - 1)
        val motor = tts ?: return false
        val resultado = if (nueva == null) motor.setLanguage(localeDe(idioma)) else motor.setVoice(nueva)
        if (resultado < 0) return false
        elegida = nueva?.name.orEmpty()
        preferencias.edit().putString(idioma, elegida).apply()
        return true
    }

    fun cambiarIdioma(cod: String) {
        if (cod.isBlank() || cod == idiomaActual) return
        idiomaActual = cod
        principal.post {
            val motor = tts ?: return@post
            if (lista.get()) aplicarIdiomaInterno(motor, cod)
        }
    }

    /** Mapea los rangos SAPI de Puerto Bravo (velocidad -10..10, tono -10..10, volumen 0..100). */
    fun ajustar(velSapi: Int, tonoSapi: Int, volSapi: Int) {
        velocidad = (1.0f + velSapi * 0.09f).coerceIn(0.45f, 2.5f)
        tono = (1.0f + tonoSapi * 0.04f).coerceIn(0.55f, 1.6f)
        volumen = (volSapi / 100f).coerceIn(0.05f, 1.0f)
        principal.post {
            val motor = tts ?: return@post
            if (lista.get()) {
                motor.setSpeechRate(velocidad)
                motor.setPitch(tono)
            }
        }
    }

    fun hablar(texto: String, interrumpir: Boolean) {
        if (texto.isBlank() || !activa) return
        principal.post {
            if (!activa) return@post
            if (!lista.get()) {
                if (error.get()) {
                    enAvisoAccesible(texto)
                } else {
                    synchronized(pendientes) {
                        if (interrumpir) pendientes.clear()
                        pendientes.add(texto to interrumpir)
                        if (pendientes.size > 12) pendientes.removeAt(0)
                    }
                }
                return@post
            }
            val motor = tts ?: return@post
            val modo = if (interrumpir) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD
            val params = Bundle().apply {
                putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, volumen)
            }
            val id = "pb_${seq.incrementAndGet()}"
            if (interrumpir) mensajes.clear()
            mensajes[id] = texto
            hablandoAhora.set(true)
            val res = motor.speak(texto, modo, params, id)
            if (res == TextToSpeech.ERROR) {
                mensajes.remove(id)
                hablandoAhora.set(false)
                enAvisoAccesible(texto)
            }
        }
    }

    fun callar() {
        principal.post {
            hablandoAhora.set(false)
            synchronized(pendientes) { pendientes.clear() }
            mensajes.clear()
            try { tts?.stop() } catch (_: Exception) {}
        }
    }

    fun estaHablando(): Boolean = hablandoAhora.get()

    fun hayError(): Boolean = error.get()

    fun cerrar() {
        activa = false
        callar()
        val motor = tts
        tts = null
        try { motor?.shutdown() } catch (_: Exception) {}
    }
}
