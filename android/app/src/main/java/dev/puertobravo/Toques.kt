package dev.puertobravo

import kotlin.math.abs
import kotlin.math.max

enum class Orden {
    TOCAR, DOBLE, MANTENER, SOLTAR, ARRASTRE,
    IZQUIERDA, DERECHA, ARRIBA, ABAJO,
    IZQUIERDA2, DERECHA2, ARRIBA2, ABAJO2, TOQUE2,
    IZQUIERDA3, DERECHA3, ARRIBA3, ABAJO3, TOQUE3
}

/**
 * Reconocedor multitáctil en dp con reloj en milisegundos.
 * Distingue gestos de 1, 2 y 3 dedos (toque y deslizamiento en 4 direcciones) sin dependencias de vista.
 */
class Toques(val enviar: (Orden, Float) -> Unit) {
    var umbral = 36f
    private var inicio = 0L
    private var ultimo = -1000L
    private var x0 = 0f
    private var y0 = 0f
    private var dx = 0f
    private var dy = 0f
    private var picoDx = 0f
    private var picoDy = 0f
    private var dedos = 0
    private var sostenido = false
    private var desplazado = false
    private var doble = false
    private var anterior = 0f

    fun empezar(t: Long, x: Float, y: Float) {
        inicio = t
        x0 = x
        y0 = y
        dx = 0f
        dy = 0f
        picoDx = 0f
        picoDy = 0f
        dedos = 1
        anterior = 0f
        desplazado = false
        sostenido = false
        doble = t - ultimo in 0..340
        ultimo = -1000
    }

    fun sumar(n: Int) {
        if (dedos == 0) return
        dedos = max(n, dedos)
        if (sostenido) {
            sostenido = false
            enviar(Orden.SOLTAR, 0f)
        }
    }

    /** Reancla el origen al centroide actual conservando el desplazamiento ya acumulado. */
    fun reanclar(x: Float, y: Float) {
        if (dedos == 0) return
        x0 = x - dx
        y0 = y - dy
    }

    fun reloj(t: Long, permitirMantener: Boolean) {
        if (permitirMantener && dedos == 1 && !sostenido && !desplazado && t - inicio >= 300) {
            sostenido = true
            enviar(Orden.MANTENER, 0f)
        }
    }

    fun mover(x: Float, y: Float) {
        dx = x - x0
        dy = y - y0
        if (abs(dx) > abs(picoDx)) picoDx = dx
        if (abs(dy) > abs(picoDy)) picoDy = dy
        if (max(abs(dx), abs(dy)) >= umbral) desplazado = true
        if (sostenido && abs(dx - anterior) > 2f) {
            val delta = dx - anterior
            anterior = dx
            enviar(Orden.ARRASTRE, delta)
        }
    }

    fun terminar(t: Long) {
        if (dedos == 0) return
        val n = dedos
        dedos = 0
        val useDx = if (max(abs(dx), abs(dy)) >= umbral) dx else picoDx
        val useDy = if (max(abs(dx), abs(dy)) >= umbral) dy else picoDy
        val horizontal = abs(useDx) > abs(useDy)
        val orden = when {
            sostenido -> Orden.SOLTAR
            max(abs(useDx), abs(useDy)) >= umbral -> when {
                n >= 3 && horizontal -> if (useDx < 0) Orden.IZQUIERDA3 else Orden.DERECHA3
                n >= 3 -> if (useDy < 0) Orden.ARRIBA3 else Orden.ABAJO3
                n == 2 && horizontal -> if (useDx < 0) Orden.IZQUIERDA2 else Orden.DERECHA2
                n == 2 -> if (useDy < 0) Orden.ARRIBA2 else Orden.ABAJO2
                horizontal -> if (useDx < 0) Orden.IZQUIERDA else Orden.DERECHA
                else -> if (useDy < 0) Orden.ARRIBA else Orden.ABAJO
            }
            desplazado -> return
            n >= 3 -> Orden.TOQUE3
            n == 2 -> Orden.TOQUE2
            doble -> Orden.DOBLE
            else -> {
                ultimo = t
                Orden.TOCAR
            }
        }
        sostenido = false
        enviar(orden, useDx)
    }

    fun cancelar() {
        if (sostenido) {
            sostenido = false
            enviar(Orden.SOLTAR, 0f)
        }
        dedos = 0
        ultimo = -1000
    }
}
