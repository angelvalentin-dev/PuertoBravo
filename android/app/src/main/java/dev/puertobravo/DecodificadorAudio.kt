package dev.puertobravo

import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.util.Log
import java.io.ByteArrayOutputStream

class InfoAudio(
    @JvmField val frecuencia: Int,
    @JvmField val canales: Int,
    @JvmField val duracion: Double
) {
    fun getFrecuencia(): Int = frecuencia
    fun getCanales(): Int = canales
    fun getDuracion(): Double = duracion
}

class AudioDecodificado(
    @JvmField val datos: ByteArray,
    @JvmField val frecuencia: Int,
    @JvmField val canales: Int
) {
    fun getDatos(): ByteArray = datos
    fun getFrecuencia(): Int = frecuencia
    fun getCanales(): Int = canales
}

/**
 * Decodificador nativo de audio (FLAC, OGG/Vorbis, MP3, M4A, OPUS, WAV) usando MediaExtractor
 * y MediaCodec del sistema Android. Permite reproducir todos los sonidos, packs, radio, música
 * de ambiente y voces grabadas de Puerto Bravo sin depender de bibliotecas nativas externas.
 */
object DecodificadorAudio {
    private const val TAG = "PB_Decodificador"

    fun info(ruta: String): InfoAudio? {
        val extractor = MediaExtractor()
        return try {
            extractor.setDataSource(ruta)
            val idx = pistaAudio(extractor)
            if (idx < 0) return null
            val fmt = extractor.getTrackFormat(idx)
            val sr = if (fmt.containsKey(MediaFormat.KEY_SAMPLE_RATE)) fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE) else 44100
            val ch = if (fmt.containsKey(MediaFormat.KEY_CHANNEL_COUNT)) fmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT) else 1
            val durUs = if (fmt.containsKey(MediaFormat.KEY_DURATION)) fmt.getLong(MediaFormat.KEY_DURATION) else 0L
            InfoAudio(sr, ch, durUs / 1_000_000.0)
        } catch (e: Exception) {
            Log.w(TAG, "No se pudo leer información de $ruta", e)
            null
        } finally {
            try { extractor.release() } catch (_: Exception) {}
        }
    }

    fun decodificar(ruta: String, desdeSeg: Double = 0.0, maximoSeg: Double = -1.0): AudioDecodificado? {
        val extractor = MediaExtractor()
        var codec: MediaCodec? = null
        return try {
            extractor.setDataSource(ruta)
            val idx = pistaAudio(extractor)
            if (idx < 0) return null
            extractor.selectTrack(idx)
            val fmt = extractor.getTrackFormat(idx)
            val mime = fmt.getString(MediaFormat.KEY_MIME) ?: return null
            var sr = if (fmt.containsKey(MediaFormat.KEY_SAMPLE_RATE)) fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE) else 44100
            var ch = if (fmt.containsKey(MediaFormat.KEY_CHANNEL_COUNT)) fmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT) else 1
            if (desdeSeg > 0.0) {
                extractor.seekTo((desdeSeg * 1_000_000.0).toLong(), MediaExtractor.SEEK_TO_CLOSEST_SYNC)
            }
            val dec = MediaCodec.createDecoderByType(mime)
            codec = dec
            dec.configure(fmt, null, null, 0)
            dec.start()

            val salida = ByteArrayOutputStream(32768)
            val info = MediaCodec.BufferInfo()
            var finEntrada = false
            var finSalida = false
            val maxBytes = if (maximoSeg > 0.0) (maximoSeg * sr * ch * 2.0).toLong() else Long.MAX_VALUE

            while (!finSalida) {
                if (!finEntrada) {
                    val inIdx = dec.dequeueInputBuffer(10_000)
                    if (inIdx >= 0) {
                        val buf = dec.getInputBuffer(inIdx)
                        if (buf != null) {
                            val leidos = extractor.readSampleData(buf, 0)
                            if (leidos < 0) {
                                dec.queueInputBuffer(inIdx, 0, 0, 0L, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                                finEntrada = true
                            } else {
                                val pts = extractor.sampleTime
                                dec.queueInputBuffer(inIdx, 0, leidos, pts, 0)
                                extractor.advance()
                            }
                        }
                    }
                }
                val outIdx = dec.dequeueOutputBuffer(info, 10_000)
                when {
                    outIdx >= 0 -> {
                        val buf = dec.getOutputBuffer(outIdx)
                        if (buf != null && info.size > 0) {
                            buf.position(info.offset)
                            buf.limit(info.offset + info.size)
                            val restante = (maxBytes - salida.size()).coerceAtLeast(0L)
                            val copiar = minOf(info.size.toLong(), restante).toInt()
                            if (copiar > 0) {
                                val trozo = ByteArray(copiar)
                                buf.get(trozo)
                                salida.write(trozo)
                            }
                        }
                        dec.releaseOutputBuffer(outIdx, false)
                        if ((info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0 || salida.size() >= maxBytes) {
                            finSalida = true
                        }
                    }
                    outIdx == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> {
                        val nuevo = dec.outputFormat
                        if (nuevo.containsKey(MediaFormat.KEY_SAMPLE_RATE)) sr = nuevo.getInteger(MediaFormat.KEY_SAMPLE_RATE)
                        if (nuevo.containsKey(MediaFormat.KEY_CHANNEL_COUNT)) ch = nuevo.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
                    }
                }
            }
            AudioDecodificado(salida.toByteArray(), sr, ch)
        } catch (e: Exception) {
            Log.w(TAG, "Error al decodificar $ruta", e)
            null
        } finally {
            try { codec?.stop() } catch (_: Exception) {}
            try { codec?.release() } catch (_: Exception) {}
            try { extractor.release() } catch (_: Exception) {}
        }
    }

    private fun pistaAudio(extractor: MediaExtractor): Int {
        for (i in 0 until extractor.trackCount) {
            val mime = extractor.getTrackFormat(i).getString(MediaFormat.KEY_MIME) ?: ""
            if (mime.startsWith("audio/")) return i
        }
        return -1
    }
}
