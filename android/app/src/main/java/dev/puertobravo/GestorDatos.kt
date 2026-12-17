package dev.puertobravo

import android.content.Context
import android.util.Log
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.util.zip.ZipInputStream

/**
 * Sincroniza los datos empaquetados en assets/puertobravo_data.zip hacia el almacenamiento interno
 * escribible de la aplicación (filesDir/data), sin sobrescribir nunca partidas guardadas,
 * configuración, música personal ni mods del jugador.
 */
object GestorDatos {
    private const val TAG = "PB_Datos"
    private const val ARCHIVO_ZIP = "puertobravo_data.zip"
    private const val ARCHIVO_VERSION = "puertobravo_data.ver"
    private const val MARCA_LOCAL = ".version_datos_android"

    fun carpetaData(ctx: Context): File = File(ctx.filesDir, "data")

    fun preparar(ctx: Context, enProgreso: (String) -> Unit): File {
        val destino = carpetaData(ctx)
        destino.mkdirs()
        val versionEmpaquetada = leerVersionAssets(ctx)
        val marca = File(destino, MARCA_LOCAL)
        val versionActual = if (marca.isFile) marca.readText().trim() else ""

        if (versionEmpaquetada.isNotEmpty() && versionActual == versionEmpaquetada &&
            File(destino, "datos").listFiles()?.isNotEmpty() == true &&
            File(destino, "sonidos/por_defecto/_niveles.json").isFile &&
            File(destino, "docs/manual_es.html").isFile
        ) {
            return destino
        }

        val instalados = archivosInstalados(destino)
        enProgreso("Preparando los datos de Puerto Bravo por primera vez. Espera unos segundos.")
        try {
            ctx.assets.open(ARCHIVO_ZIP).use { crudo ->
                ZipInputStream(crudo.buffered(65536)).use { zis ->
                    val buf = ByteArray(32768)
                    var extraidos = 0
                    while (true) {
                        val entrada = zis.nextEntry ?: break
                        val nombre = entrada.name.replace('\\', '/')
                        if (nombre.isEmpty() || nombre.startsWith("/") || nombre.contains("..")) {
                            zis.closeEntry()
                            continue
                        }
                        val salida = File(destino, nombre)
                        if (entrada.isDirectory) {
                            salida.mkdirs()
                        } else {
                            // Proteger siempre archivos personales del usuario
                            val esPersonal = nombre in instalados || nombre.startsWith("partidas/") ||
                                nombre.startsWith("config/") ||
                                nombre.startsWith("radio/mi_musica/") ||
                                nombre.startsWith("voces/propias/")
                            if (!(esPersonal && salida.exists())) {
                                salida.parentFile?.mkdirs()
                                FileOutputStream(salida).use { fos ->
                                    while (true) {
                                        val n = zis.read(buf)
                                        if (n <= 0) break
                                        fos.write(buf, 0, n)
                                    }
                                }
                            }
                            extraidos++
                        }
                        zis.closeEntry()
                    }
                    Log.i(TAG, "Extraídos $extraidos archivos de datos en ${destino.absolutePath}")
                }
            }
            if (versionEmpaquetada.isNotEmpty()) {
                marca.writeText(versionEmpaquetada)
            }
        } catch (e: Exception) {
            Log.e(TAG, "Error al extraer $ARCHIVO_ZIP", e)
            throw e
        }
        return destino
    }

    // Los recibos del instalador usan rutas relativas a la raíz del juego.
    private fun archivosInstalados(destino: File): Set<String> {
        val recibo = File(destino, "componentes.json")
        if (!recibo.isFile) return emptySet()
        val archivos = try {
            JSONObject(recibo.readText()).optJSONObject("archivos") ?: return emptySet()
        } catch (e: org.json.JSONException) {
            Log.w(TAG, "Recibo de componentes ilegible", e)
            return emptySet()
        }
        return buildSet {
            for (id in archivos.keys()) {
                val lista = archivos.optJSONArray(id) ?: continue
                for (i in 0 until lista.length()) {
                    add(lista.optString(i).removePrefix("data/"))
                }
            }
        }
    }

    private fun leerVersionAssets(ctx: Context): String = try {
        ctx.assets.open(ARCHIVO_VERSION).bufferedReader().use { it.readText().trim() }
    } catch (_: Exception) {
        ""
    }
}
