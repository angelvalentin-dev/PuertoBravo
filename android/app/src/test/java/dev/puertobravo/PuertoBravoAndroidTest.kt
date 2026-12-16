package dev.puertobravo

import android.view.KeyEvent
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class PuertoBravoAndroidTest {

    @Test
    @Config(sdk = [26, 33, 34, 35])
    fun accionesAccesiblesYGatillosDigitales() {
        val recibidas = mutableListOf<Orden>()
        val pantalla = PantallaJuego(RuntimeEnvironment.getApplication()) { orden, _ -> recibidas.add(orden) }
        val nodo = pantalla.createAccessibilityNodeInfo()
        for (accion in nodo.actionList.filter { it.label != null }) {
            assertTrue(pantalla.performAccessibilityAction(accion.id, null))
        }
        assertTrue(recibidas.containsAll(listOf(Orden.TOQUE3, Orden.ARRIBA2, Orden.ABAJO2, Orden.DERECHA2)))
        assertEquals(4, TecladoAndroid.gatillo(KeyEvent.KEYCODE_BUTTON_L2))
        assertEquals(5, TecladoAndroid.gatillo(KeyEvent.KEYCODE_BUTTON_R2))
        assertNull(TecladoAndroid.gatillo(KeyEvent.KEYCODE_BUTTON_A))
    }

    @Test
    fun gestosMantenerArrastrarYSoltar() {
        val recibidas = mutableListOf<Orden>()
        val g = Toques { o, _ -> recibidas.add(o) }
        g.empezar(0, 0f, 0f)
        g.reloj(299, true)
        assertTrue(recibidas.isEmpty())
        g.reloj(305, true)
        g.mover(48f, 0f)
        g.terminar(700)
        assertEquals(listOf(Orden.MANTENER, Orden.ARRASTRE, Orden.SOLTAR), recibidas)
    }

    @Test
    fun gestosDobleToqueYMultidedo() {
        val recibidas = mutableListOf<Orden>()
        val g = Toques { o, _ -> recibidas.add(o) }
        // Doble toque
        g.empezar(100, 10f, 10f); g.terminar(140)
        g.empezar(240, 10f, 10f); g.terminar(280)
        // Dos dedos abajo (pausa/volver)
        g.empezar(1000, 10f, 10f); g.sumar(2); g.mover(10f, 80f); g.terminar(1150)
        // Dos dedos arriba (F1 / GPS)
        g.empezar(2000, 10f, 10f); g.sumar(2); g.mover(10f, -80f); g.terminar(2150)
        // Tres dedos toque (menú acciones)
        g.empezar(3000, 10f, 10f); g.sumar(3); g.terminar(3120)
        // Dos dedos toque (repetir)
        g.empezar(4000, 10f, 10f); g.sumar(2); g.terminar(4100)

        assertEquals(
            listOf(Orden.TOCAR, Orden.DOBLE, Orden.ABAJO2, Orden.ARRIBA2, Orden.TOQUE3, Orden.TOQUE2),
            recibidas
        )
    }

    @Test
    fun gestosDeslizamientoConTresDedos() {
        val recibidas = mutableListOf<Orden>()
        val g = Toques { o, _ -> recibidas.add(o) }
        g.empezar(100, 10f, 10f); g.sumar(3); g.mover(10f, -80f); g.terminar(250)
        g.empezar(500, 10f, 10f); g.sumar(3); g.mover(10f, 80f); g.terminar(650)
        g.empezar(900, 10f, 10f); g.sumar(3); g.mover(-80f, 10f); g.terminar(1050)
        g.empezar(1300, 10f, 10f); g.sumar(3); g.mover(80f, 10f); g.terminar(1450)
        assertEquals(
            listOf(Orden.ARRIBA3, Orden.ABAJO3, Orden.IZQUIERDA3, Orden.DERECHA3),
            recibidas
        )
    }

    @Test
    fun cancelarMientrasMantieneEmiteSoltar() {
        val recibidas = mutableListOf<Orden>()
        val g = Toques { o, _ -> recibidas.add(o) }
        g.empezar(0, 0f, 0f)
        g.reloj(350, true)
        g.cancelar()
        assertEquals(listOf(Orden.MANTENER, Orden.SOLTAR), recibidas)
    }

    @Test
    fun mapeoTecladoFisicoUnoAUnoConWindows() {
        assertEquals(TecladoAndroid.K_RETURN, TecladoAndroid.aPygame(KeyEvent.KEYCODE_ENTER))
        assertEquals(TecladoAndroid.K_ESCAPE, TecladoAndroid.aPygame(KeyEvent.KEYCODE_ESCAPE))
        assertEquals(TecladoAndroid.K_SPACE, TecladoAndroid.aPygame(KeyEvent.KEYCODE_SPACE))
        assertEquals(TecladoAndroid.K_TAB, TecladoAndroid.aPygame(KeyEvent.KEYCODE_TAB))
        assertEquals(TecladoAndroid.K_F1, TecladoAndroid.aPygame(KeyEvent.KEYCODE_F1))
        assertEquals(TecladoAndroid.K_F1 + 4, TecladoAndroid.aPygame(KeyEvent.KEYCODE_F5))
        assertEquals(TecladoAndroid.K_F1 + 11, TecladoAndroid.aPygame(KeyEvent.KEYCODE_F12))
        assertEquals(TecladoAndroid.K_a, TecladoAndroid.aPygame(KeyEvent.KEYCODE_A))
        assertEquals(TecladoAndroid.K_a + 12, TecladoAndroid.aPygame(KeyEvent.KEYCODE_M))
        assertEquals(TecladoAndroid.K_0 + 5, TecladoAndroid.aPygame(KeyEvent.KEYCODE_5))
        assertEquals(TecladoAndroid.K_UP, TecladoAndroid.aPygame(KeyEvent.KEYCODE_DPAD_UP))
        assertEquals(TecladoAndroid.K_PAGEUP, TecladoAndroid.aPygame(KeyEvent.KEYCODE_PAGE_UP))

        val mod = TecladoAndroid.modificadores(KeyEvent.META_SHIFT_LEFT_ON or KeyEvent.META_CTRL_LEFT_ON)
        assertTrue((mod and TecladoAndroid.KMOD_LSHIFT) != 0)
        assertTrue((mod and TecladoAndroid.KMOD_LCTRL) != 0)

        assertEquals(0, TecladoAndroid.botonMandoSdl(KeyEvent.KEYCODE_BUTTON_A))
        assertEquals(1, TecladoAndroid.botonMandoSdl(KeyEvent.KEYCODE_BUTTON_B))
        assertEquals(6, TecladoAndroid.botonMandoSdl(KeyEvent.KEYCODE_BUTTON_START))
    }

    @Test
    fun pantallaActualizaEstadoYBajaVisionYAccionesAccesibles() {
        val ctx = RuntimeEnvironment.getApplication()
        val ordenes = mutableListOf<Orden>()
        val vista = PantallaJuego(ctx) { o, _ -> ordenes.add(o) }

        val estado = JSONObject().apply {
            put("contexto", "pie")
            put("titulo", "Puerto Bravo")
            put("principal", "Calle Mayor")
            put("posicion", "Salud 100 · 50 euros")
            put("detalle", "Estás en el Barrio Viejo.")
            put("gesto", "Tres dedos para acciones")
            put("baja_vision", JSONObject().apply {
                put("fondo", JSONArray(listOf(0, 0, 120)))
                put("texto", JSONArray(listOf(255, 255, 255)))
                put("titulo", JSONArray(listOf(255, 255, 160)))
                put("estado", JSONArray(listOf(255, 255, 255)))
                put("banda", JSONArray(listOf(0, 0, 70)))
                put("escala", 1.6)
            })
        }
        assertTrue(vista.actualizarDesdeEstado(estado))
        assertFalse(vista.actualizarDesdeEstado(estado))
        assertEquals("Calle Mayor", vista.principal)
        assertEquals("pie", vista.contexto)

        assertTrue(vista.performAccessibilityAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_CLICK, null))
        assertTrue(vista.performAccessibilityAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_SCROLL_FORWARD, null))
        assertTrue(vista.performAccessibilityAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD, null))
        assertEquals(listOf(Orden.DOBLE, Orden.DERECHA, Orden.IZQUIERDA), ordenes)
    }

    @Test
    fun gestoDosDedosConReanclajeYReboteNoSePierde() {
        val recibidas = mutableListOf<Orden>()
        val g = Toques { o, _ -> recibidas.add(o) }
        // Dos dedos: se suma segundo dedo, se reancla centroide, desliza derecha 70dp y rebota a 20dp al soltar
        g.empezar(100, 10f, 10f)
        g.sumar(2)
        g.reanclar(40f, 10f)
        g.mover(110f, 10f)
        g.mover(60f, 10f)
        g.terminar(260)
        assertEquals(listOf(Orden.DERECHA2), recibidas)
    }
}
