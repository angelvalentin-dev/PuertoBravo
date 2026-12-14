package dev.puertobravo

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.Process
import android.util.Log
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Reproductor AudioTrack en tiempo real conectado directamente al mezclador 3D de Puerto Bravo
 * (juego/audio.py). Usa bloques de 2048 muestras y un búfer holgado (~185 ms) para eliminar
 * cortes o tartamudeos por contención del GIL de Python o pausas del recolector de basura.
 */
class MotorAudio(private val leerPcm: (Int) -> ByteArray?) {
    private val activo = AtomicBoolean(false)
    private val pausado = AtomicBoolean(false)
    private var hilo: Thread? = null
    private var track: AudioTrack? = null
    private val cerrojo = Any()

    fun iniciar(frecuencia: Int = 44100, canales: Int = 2, bloque: Int = 2048) {
        synchronized(cerrojo) {
            detenerInterno()
            val mascara = if (canales == 1) AudioFormat.CHANNEL_OUT_MONO else AudioFormat.CHANNEL_OUT_STEREO
            val frames = bloque.coerceIn(2048, 4096)
            val bytesBloque = frames * canales * 2
            val minBuf = AudioTrack.getMinBufferSize(frecuencia, mascara, AudioFormat.ENCODING_PCM_16BIT)
                .coerceAtLeast(bytesBloque * 2)
            // Búfer de ~185-230 ms para absorber picos de simulación/GC sin cortes audibles
            val tamBuf = maxOf(minBuf * 4, bytesBloque * 4)
            try {
                val at = AudioTrack.Builder()
                    .setAudioAttributes(
                        AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_GAME)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                            .build()
                    )
                    .setAudioFormat(
                        AudioFormat.Builder()
                            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                            .setSampleRate(frecuencia)
                            .setChannelMask(mascara)
                            .build()
                    )
                    .setBufferSizeInBytes(tamBuf)
                    .setTransferMode(AudioTrack.MODE_STREAM)
                    .build()
                track = at
                activo.set(true)
                val silencio = ByteArray(bytesBloque)
                // Cebar el búfer con silencio breve antes de arrancar para evitar chasquidos iniciales
                if (!pausado.get()) {
                    at.write(silencio, 0, silencio.size, AudioTrack.WRITE_NON_BLOCKING)
                    at.play()
                }
                hilo = Thread({
                    try {
                        Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_AUDIO)
                    } catch (_: Exception) {
                        try { Process.setThreadPriority(Process.THREAD_PRIORITY_AUDIO) } catch (_: Exception) {}
                    }
                    while (activo.get()) {
                        if (pausado.get()) {
                            try { Thread.sleep(30) } catch (_: InterruptedException) { break }
                            continue
                        }
                        val pcm = try {
                            leerPcm(frames) ?: silencio
                        } catch (e: Exception) {
                            Log.w("PB_Audio", "Error al mezclar bloque de audio", e)
                            silencio
                        }
                        try {
                            if (at.playState != AudioTrack.PLAYSTATE_PLAYING && !pausado.get()) {
                                at.play()
                            }
                            at.write(pcm, 0, pcm.size, AudioTrack.WRITE_BLOCKING)
                        } catch (e: Exception) {
                            Log.w("PB_Audio", "Error al escribir en AudioTrack", e)
                            try { Thread.sleep(40) } catch (_: InterruptedException) { break }
                        }
                    }
                }, "PB-AudioTrack").apply {
                    isDaemon = true
                    start()
                }
            } catch (e: Exception) {
                Log.e("PB_Audio", "No se pudo abrir AudioTrack", e)
            }
        }
    }

    fun pausar() {
        pausado.set(true)
        synchronized(cerrojo) {
            try {
                track?.pause()
                track?.flush()
            } catch (_: Exception) {}
        }
    }

    fun reanudar() {
        pausado.set(false)
        synchronized(cerrojo) {
            try {
                if (activo.get()) track?.play()
            } catch (_: Exception) {}
        }
    }

    fun detener() {
        synchronized(cerrojo) {
            detenerInterno()
        }
    }

    private fun detenerInterno() {
        activo.set(false)
        val t = hilo
        hilo = null
        if (t != null && t !== Thread.currentThread()) {
            t.interrupt()
            try { t.join(500) } catch (_: InterruptedException) {}
        }
        val at = track
        track = null
        if (at != null) {
            try { at.pause() } catch (_: Exception) {}
            try { at.flush() } catch (_: Exception) {}
            try { at.stop() } catch (_: Exception) {}
            try { at.release() } catch (_: Exception) {}
        }
    }
}
