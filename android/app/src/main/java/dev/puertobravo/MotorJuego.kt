package dev.puertobravo

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.os.Handler
import android.os.Looper
import android.util.Log
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONObject
import java.util.Locale
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Callbacks expuestos al código Python (android_host.py) vía Chaquopy.
 */
class HostAndroid(
    private val appCtx: Context,
    private val voz: VozAndroid,
    private val audio: MotorAudio,
    private val enVibrar: (Double, Double, Int) -> Unit,
    private val enAbrirExterno: (String) -> Boolean,
    private val enPedirTexto: (String, String, Int, Boolean) -> Unit,
    private val enBraille: (String) -> Unit,
    private val enSolicitarImportar: () -> Unit,
    private val enSolicitarExportar: (String, String) -> Unit,
    private val enAplicarAjustes: (Int, Int) -> Unit
) {
    fun hablar(texto: String, interrumpir: Boolean) = voz.hablar(texto, interrumpir)
    fun callar() = voz.callar()
    fun braille(texto: String) = enBraille(texto)
    fun estaHablando(): Boolean = voz.estaHablando()
    fun vozActual() = voz.vozActual()
    fun cambiarVoz(delta: Int) = voz.cambiarVoz(delta)
    fun ajustarVoz(vel: Int, tono: Int, vol: Int) = voz.ajustar(vel, tono, vol)
    fun vibrar(grave: Double, agudo: Double, ms: Int) = enVibrar(grave, agudo, ms)

    fun copiarPortapapeles(texto: String): Boolean = try {
        val cm = appCtx.getSystemService(ClipboardManager::class.java)
        cm?.setPrimaryClip(ClipData.newPlainText("Puerto Bravo", texto))
        true
    } catch (_: Exception) {
        false
    }

    fun leerPortapapeles(): String = try {
        val cm = appCtx.getSystemService(ClipboardManager::class.java)
        cm?.primaryClip?.getItemAt(0)?.coerceToText(appCtx)?.toString() ?: ""
    } catch (_: Exception) {
        ""
    }

    fun abrirExterno(destino: String): Boolean = enAbrirExterno(destino)

    fun pedirTextoNativo(titulo: String, inicial: String, maximo: Int, secreto: Boolean) {
        enPedirTexto(titulo, inicial, maximo, secreto)
    }

    fun solicitarImportar() = enSolicitarImportar()

    fun solicitarExportar(ruta: String, nombre: String) = enSolicitarExportar(ruta, nombre)

    fun aplicarAjustesAndroid(sensibilidad: Int, orientacion: Int) =
        enAplicarAjustes(sensibilidad, orientacion)

    fun iniciarAudio(sr: Int, canales: Int, bloque: Int) = audio.iniciar(sr, canales, bloque)
    fun detenerAudio() = audio.detener()

    fun decodificarAudio(ruta: String, desdeSeg: Double, maximoSeg: Double): AudioDecodificado? =
        DecodificadorAudio.decodificar(ruta, desdeSeg, maximoSeg)

    fun infoAudio(ruta: String): InfoAudio? = DecodificadorAudio.info(ruta)
}

/**
 * Ejecuta el motor real de Puerto Bravo (puente_android.py) en un hilo dedicado vía Chaquopy,
 * serializando gestos, teclas, mandos y pasos de reloj sin bloquear jamás el hilo de interfaz.
 */
class MotorJuego(
    context: Context,
    private val voz: VozAndroid,
    private val enEstado: (JSONObject) -> Unit,
    private val enError: (String) -> Unit,
    private val enVibrar: (Double, Double, Int) -> Unit,
    private val enAbrirExterno: (String) -> Boolean,
    private val enPedirTexto: (String, String, Int, Boolean) -> Unit,
    private val enBraille: (String) -> Unit,
    private val enSolicitarImportar: () -> Unit = {},
    private val enSolicitarExportar: (String, String) -> Unit = { _, _ -> },
    private val enAplicarAjustes: (Int, Int) -> Unit = { _, _ -> }
) {
    private val appCtx = context.applicationContext
    private val principal = Handler(Looper.getMainLooper())
    private val hilo = Executors.newSingleThreadExecutor { r ->
        Thread(r, "PB-Python").apply { isDaemon = true }
    }
    private val pasoPendiente = AtomicBoolean(false)
    private val cerrado = AtomicBoolean(false)
    private var modulo: PyObject? = null
    private var puente: PyObject? = null
    @Volatile private var listo = false

    val audio = MotorAudio { frames ->
        val mod = modulo ?: return@MotorAudio null
        try {
            mod.callAttr("leer_audio_pcm16", frames).toJava(ByteArray::class.java)
        } catch (e: Exception) {
            Log.w("PB_Motor", "Error leyendo PCM16", e)
            null
        }
    }

    private val host = HostAndroid(
        appCtx, voz, audio, enVibrar, enAbrirExterno, enPedirTexto, enBraille,
        enSolicitarImportar, enSolicitarExportar, enAplicarAjustes
    )

    fun iniciar() {
        hilo.execute {
            if (cerrado.get()) return@execute
            try {
                val carpetaData = GestorDatos.preparar(appCtx) { aviso ->
                    voz.hablar(aviso, true)
                }
                synchronized(Python::class.java) {
                    if (!Python.isStarted()) {
                        Python.start(AndroidPlatform(appCtx))
                    }
                }
                val py = Python.getInstance()
                val mod = py.getModule("puente_android")
                val ses = mod.callAttr("sesion")
                val idioma = Locale.getDefault().language.ifBlank { "es" }
                val res = ses.callAttr("iniciar", carpetaData.absolutePath, idioma, host, false).toString()
                modulo = mod
                puente = ses
                listo = true
                entregarEstado(res)
            } catch (t: Throwable) {
                Log.e("PB_Motor", "Error al iniciar Puerto Bravo", t)
                val msg = "No se pudo iniciar Puerto Bravo: ${t.javaClass.simpleName}: ${t.message ?: ""}"
                principal.post { if (!cerrado.get()) enError(msg) }
            }
        }
    }

    fun estaListo(): Boolean = listo && !cerrado.get()

    fun paso(dt: Double) {
        if (!estaListo() || !pasoPendiente.compareAndSet(false, true)) return
        hilo.execute {
            try {
                val p = puente
                if (p != null && !cerrado.get()) {
                    entregarEstado(p.callAttr("paso", dt).toString())
                }
            } catch (e: Exception) {
                Log.e("PB_Motor", "Error en paso()", e)
            } finally {
                pasoPendiente.set(false)
            }
        }
    }

    fun gesto(orden: Orden, dx: Float = 0f) = ejecutar("gesto", orden.name, dx.toDouble())
    fun tecla(codigo: Int, mod: Int = 0, unicode: String = "", abajo: Boolean = true) =
        ejecutar("tecla", codigo, mod, unicode, abajo)
    fun texto(cadena: String) = ejecutar("texto", cadena)
    fun aceptarTexto(cadena: String) = ejecutar("aceptar_entrada_texto", cadena)
    fun cancelarTexto() = ejecutar("cancelar_entrada_texto")
    fun elegirOpcionMenu(indice: Int) = ejecutar("elegir_opcion_menu", indice)
    fun foco(tieneFoco: Boolean) = ejecutar("foco", tieneFoco)
    fun configurarTactil(marchaAuto: Boolean?, correr: Boolean?) =
        ejecutar("configurar_tactil", marchaAuto, correr)

    fun mandoConectar(indice: Int, nombre: String) = ejecutar("mando_conectar", indice, nombre)
    fun mandoDesconectar(indice: Int) = ejecutar("mando_desconectar", indice)
    fun mandoBoton(boton: Int, abajo: Boolean) = ejecutar("mando_boton", boton, abajo)
    fun mandoEje(eje: Int, valor: Float) = ejecutar("mando_eje", eje, valor.toDouble())

    fun consultarAccionesRapidas(callback: (String) -> Unit) {
        if (!estaListo()) return
        hilo.execute {
            val res = try {
                puente?.callAttr("acciones_rapidas_json")?.toString() ?: "[]"
            } catch (_: Exception) {
                "[]"
            }
            principal.post { if (!cerrado.get()) callback(res) }
        }
    }

    fun consultarPartidas(callback: (String) -> Unit) {
        if (!estaListo()) return
        hilo.execute {
            val res = try {
                puente?.callAttr("listar_partidas_json")?.toString() ?: "[]"
            } catch (_: Exception) {
                "[]"
            }
            principal.post { if (!cerrado.get()) callback(res) }
        }
    }

    fun consultarManual(callback: (String) -> Unit) {
        if (!estaListo()) return
        hilo.execute {
            val res = try {
                puente?.callAttr("ruta_manual")?.toString() ?: ""
            } catch (_: Exception) {
                ""
            }
            principal.post { if (!cerrado.get()) callback(res) }
        }
    }

    fun importarArchivo(ruta: String, nombre: String, callback: (String) -> Unit) {
        val temporal = java.io.File(ruta)
        if (!estaListo()) {
            temporal.delete()
            callback("No se pudo importar. El juego no está listo.")
            return
        }
        hilo.execute {
            val res = try {
                puente?.callAttr("importar_archivo", ruta, nombre)?.toString() ?: "No se pudo importar."
            } catch (e: Exception) {
                "Error al importar: ${e.message}"
            } finally {
                temporal.delete()
            }
            principal.post { if (!cerrado.get()) callback(res) }
        }
    }

    private fun ejecutar(metodo: String, vararg args: Any?) {
        if (!estaListo()) return
        hilo.execute {
            try {
                val p = puente ?: return@execute
                if (cerrado.get()) return@execute
                entregarEstado(p.callAttr(metodo, *args).toString())
            } catch (e: Exception) {
                Log.e("PB_Motor", "Error en $metodo", e)
            }
        }
    }

    private fun entregarEstado(jsonStr: String) {
        val obj = try { JSONObject(jsonStr) } catch (_: Exception) { return }
        val idioma = obj.optString("idioma", "")
        if (idioma.isNotEmpty()) voz.cambiarIdioma(idioma)
        principal.post {
            if (!cerrado.get()) enEstado(obj)
        }
    }

    fun cerrar() {
        if (!cerrado.compareAndSet(false, true)) return
        listo = false
        audio.detener()
        hilo.execute {
            try { puente?.callAttr("cerrar") } catch (_: Exception) {}
            puente = null
            modulo = null
        }
        hilo.shutdown()
    }
}
