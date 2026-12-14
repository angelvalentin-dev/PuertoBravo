package dev.puertobravo

import kotlin.math.abs
import kotlin.math.max

enum class Orden {
    TOCAR, DOBLE, MANTENER, SOLTAR, ARRASTRE,
    IZQUIERDA, DERECHA, ARRIBA, ABAJO,
    IZQUIERDA2, DERECHA2, ARRIBA2, ABAJO2, TOQUE2, MENU
}

/**
 * Reconocedor multitáctil en dp con reloj en milisegundos.
 * Diseñado para uso cómodo con lectores de pantalla pausados y sin dependencias de vista.
 */
class Toques(val enviar: (Orden, Float) -> Unit) {
    var umbral = 36f
    private var inicio = 0L
    private var ultimo = -1000L
    private var x0 = 0f
    private var y0 = 0f
    private var dx = 0f
    private var dy = 0f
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

    fun reloj(t: Long, permitirMantener: Boolean) {
        if (permitirMantener && dedos == 1 && !sostenido && !desplazado && t - inicio >= 300) {
            sostenido = true
            enviar(Orden.MANTENER, 0f)
        }
    }

    fun mover(x: Float, y: Float) {
        dx = x - x0
        dy = y - y0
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
        val horizontal = abs(dx) > abs(dy)
        val orden = when {
            sostenido -> Orden.SOLTAR
            n >= 3 -> Orden.MENU
            max(abs(dx), abs(dy)) >= umbral -> when {
                n == 2 && horizontal -> if (dx < 0) Orden.IZQUIERDA2 else Orden.DERECHA2
                n == 2 -> if (dy < 0) Orden.ARRIBA2 else Orden.ABAJO2
                horizontal -> if (dx < 0) Orden.IZQUIERDA else Orden.DERECHA
                else -> if (dy < 0) Orden.ARRIBA else Orden.ABAJO
            }
            desplazado -> return
            n == 2 -> Orden.TOQUE2
            doble -> Orden.DOBLE
            else -> {
                ultimo = t
                Orden.TOCAR
            }
        }
        sostenido = false
        enviar(orden, dx)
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
