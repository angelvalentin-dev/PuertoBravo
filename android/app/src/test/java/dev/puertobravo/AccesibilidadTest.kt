package dev.puertobravo

import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class AccesibilidadTest {
    private val recibidas = mutableListOf<Orden>()
    private val vista = PantallaJuego(RuntimeEnvironment.getApplication()) { o, _ -> recibidas.add(o) }

    @Test fun accionClickDeLector() {
        assertTrue(vista.performAccessibilityAction(AccessibilityNodeInfo.ACTION_CLICK, null))
        assertEquals(listOf(Orden.DOBLE), recibidas)
    }

    @Test fun activacionEstandar() {
        vista.performClick()
        assertEquals(listOf(Orden.DOBLE), recibidas)
    }

    @Test fun cambioDePistaNotificable() {
        val estado = JSONObject().put("principal","Menú").put("gesto","Volver")
        vista.actualizarDesdeEstado(estado)
        val cambio = vista.actualizarDesdeEstado(estado.put("gesto","Elegir"))
        assertTrue(vista.createAccessibilityNodeInfo().contentDescription.contains("Elegir"))
        assertTrue("El cambio de pista debe generar un aviso de contenido", cambio)
    }

    @Test fun accionesSegunIdiomaYContexto() {
        val estado = JSONObject().put("idioma", "en").put("contexto", "menu")
        vista.actualizarDesdeEstado(estado)
        fun etiquetas() = vista.createAccessibilityNodeInfo().actionList.mapNotNull { it.label?.toString() }
        assertTrue("Help" in etiquetas())
        assertFalse("Hold" in etiquetas())
        vista.actualizarDesdeEstado(estado.put("contexto", "pie"))
        assertTrue("Hold" in etiquetas())
    }
}
