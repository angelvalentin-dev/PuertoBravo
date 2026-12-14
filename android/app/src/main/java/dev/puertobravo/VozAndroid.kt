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
    private var tts: TextToSpeech? = null
    private val lista = AtomicBoolean(false)
    private val error = AtomicBoolean(false)
    private val hablandoAhora = AtomicBoolean(false)
    private val seq = AtomicInteger(0)
    private var idiomaActual = "es"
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
                            override fun onDone(id: String?) { hablandoAhora.set(false) }
                            override fun onStop(id: String?, interrupted: Boolean) { hablandoAhora.set(false) }
                            @Deprecated("Compatibilidad con versiones anteriores de Android")
                            override fun onError(id: String?) { hablandoAhora.set(false) }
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
            return
        }
        principal.post {
            val motor = tts ?: return@post
            val modo = if (interrumpir) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD
            val params = Bundle().apply {
                putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, volumen)
            }
            val id = "pb_${seq.incrementAndGet()}"
            hablandoAhora.set(true)
            val res = motor.speak(texto, modo, params, id)
            if (res == TextToSpeech.ERROR) {
                hablandoAhora.set(false)
                enAvisoAccesible(texto)
            }
        }
    }

    fun callar() {
        hablandoAhora.set(false)
        synchronized(pendientes) { pendientes.clear() }
        principal.post {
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
