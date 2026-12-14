package dev.puertobravo

import android.app.Activity
import android.os.Bundle
import android.webkit.WebView
import java.io.File

/**
 * Visor sin conexión de los manuales y guías HTML de Puerto Bravo, totalmente navegable con
 * TalkBack, Jieshuo y teclado físico.
 */
class VisorDocActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val ruta = intent.getStringExtra("ruta") ?: ""
        val web = WebView(this).apply {
            settings.allowFileAccess = true
            settings.builtInZoomControls = true
            settings.displayZoomControls = false
        }
        setContentView(web)
        val archivo = File(ruta)
        if (archivo.isFile) {
            val html = try { archivo.readText(Charsets.UTF_8) } catch (_: Exception) { "<h1>No se pudo leer el documento.</h1>" }
            web.loadDataWithBaseURL("file://${archivo.parentFile?.absolutePath}/", html, "text/html", "UTF-8", null)
        } else {
            web.loadData("<html><body><h1>Manual no encontrado</h1></body></html>", "text/html", "UTF-8")
        }
    }
}
