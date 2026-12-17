package dev.puertobravo

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Typeface
import android.os.Bundle
import android.text.StaticLayout
import android.text.TextPaint
import android.text.TextUtils
import android.view.MotionEvent
import android.view.View
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.roundToInt

/**
 * Superficie accesible y de alta visibilidad para Puerto Bravo en Android.
 * Respeta en vivo los temas de colores y tamaños de letra de "Opciones -> Pantalla para baja visión",
 * muestra brújula/GPS al explorar, subtítulos y soporte de acciones de lector de pantalla.
 */
class PantallaJuego(ctx: Context, val ordenar: (Orden, Float) -> Unit) : View(ctx) {
    var titulo = "Puerto Bravo"
    var principal = "Cargando..."
    var posicion = ""
    var detalle = "Iniciando motor completo de Puerto Bravo."
    var gesto = "Espera un momento."
    var contexto = "cargando"
    var brujula: JSONObject? = null

    private var colorFondo = Color.rgb(7, 25, 39)
    private var colorTexto = Color.rgb(220, 236, 245)
    private var colorTitulo = Color.rgb(255, 212, 71)
    private var colorEstado = Color.rgb(105, 241, 213)
    private var colorBanda = Color.rgb(16, 42, 61)
    private var escalaLetra = 1.0f

    private var idioma = "es"
    private val aguja = Path()
    private val tinta = Paint(Paint.ANTI_ALIAS_FLAG)

    init {
        setBackgroundColor(colorFondo)
        isFocusable = true
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_YES
        keepScreenOn = true
    }

    fun actualizarDesdeEstado(estado: JSONObject): Boolean {
        val nContexto = estado.optString("contexto", contexto)
        val nTitulo = estado.optString("titulo", titulo)
        val nPrincipal = estado.optString("principal", principal)
        val nPosicion = estado.optString("posicion", "")
        val nDetalle = estado.optString("detalle", "")
        val nGesto = estado.optString("gesto", "")
        val nBrujula = estado.optJSONObject("brujula")

        val nuevoIdioma = estado.optString("idioma", idioma)
        val textoCambio = nuevoIdioma != idioma || nContexto != contexto || nGesto != gesto || nTitulo != titulo || nPrincipal != principal || nPosicion != posicion || nDetalle != detalle
        var visualCambio = textoCambio || nContexto != contexto || nGesto != gesto ||
            (nBrujula?.toString() != brujula?.toString())

        idioma = nuevoIdioma
        contexto = nContexto
        titulo = nTitulo
        principal = nPrincipal
        posicion = nPosicion
        detalle = nDetalle
        gesto = nGesto
        brujula = nBrujula

        estado.optJSONObject("baja_vision")?.let { bv ->
            val nf = rgb(bv.optJSONArray("fondo"), Color.rgb(7, 25, 39))
            val nt = rgb(bv.optJSONArray("texto"), Color.WHITE)
            val nti = rgb(bv.optJSONArray("titulo"), Color.rgb(255, 220, 0))
            val ne = rgb(bv.optJSONArray("estado"), Color.rgb(170, 220, 255))
            val nb = rgb(bv.optJSONArray("banda"), Color.rgb(25, 25, 25))
            val nesc = bv.optDouble("escala", 1.0).toFloat().coerceIn(0.85f, 2.4f)
            if (nf != colorFondo || nt != colorTexto || nti != colorTitulo ||
                ne != colorEstado || nb != colorBanda || nesc != escalaLetra
            ) {
                colorFondo = nf
                colorTexto = nt
                colorTitulo = nti
                colorEstado = ne
                colorBanda = nb
                escalaLetra = nesc
                setBackgroundColor(colorFondo)
                visualCambio = true
            }
        }
        if (visualCambio) invalidate()
        return textoCambio
    }

    private fun rgb(arr: JSONArray?, defecto: Int): Int {
        if (arr == null || arr.length() < 3) return defecto
        return Color.rgb(
            arr.optInt(0, 0).coerceIn(0, 255),
            arr.optInt(1, 0).coerceIn(0, 255),
            arr.optInt(2, 0).coerceIn(0, 255)
        )
    }

    private val acciones = listOf(
        Orden.TOQUE3 to "Acciones del juego y teclado virtual",
        Orden.ARRIBA3 to "Ayudas",
        Orden.ABAJO2 to "Volver o pausar",
        Orden.ARRIBA2 to "Dos dedos arriba",
        Orden.IZQUIERDA2 to "Dos dedos a la izquierda",
        Orden.DERECHA2 to "Dos dedos a la derecha",
        Orden.TOQUE2 to "Toque con dos dedos",
        Orden.ARRIBA to "Deslizar arriba",
        Orden.ABAJO to "Deslizar abajo",
        Orden.TOCAR to "Un toque",
        Orden.IZQUIERDA3 to "Tres dedos a la izquierda",
        Orden.DERECHA3 to "Tres dedos a la derecha",
        Orden.ABAJO3 to "Tres dedos abajo",
        Orden.MANTENER to "Mantener pulsado",
        Orden.SOLTAR to "Soltar"
    )
    // Mantener el mismo orden que en acciones para conservar los identificadores de TalkBack.
    private val etiquetas = mapOf(
        "en" to "Game actions and keyboard|Help|Back or pause|Two fingers up|Two fingers left|Two fingers right|Two-finger tap|Swipe up|Swipe down|Tap|Three fingers left|Three fingers right|Three fingers down|Hold|Release",
        "pt" to "Ações e teclado|Ajuda|Voltar ou pausar|Dois dedos para cima|Dois dedos à esquerda|Dois dedos à direita|Toque com dois dedos|Deslizar para cima|Deslizar para baixo|Toque|Três dedos à esquerda|Três dedos à direita|Três dedos para baixo|Manter pressionado|Soltar",
        "pl" to "Akcje i klawiatura|Pomoc|Wróć lub wstrzymaj|Dwa palce w górę|Dwa palce w lewo|Dwa palce w prawo|Stuknij dwoma palcami|Przesuń w górę|Przesuń w dół|Stuknij|Trzy palce w lewo|Trzy palce w prawo|Trzy palce w dół|Przytrzymaj|Puść",
        "ru" to "Действия и клавиатура|Справка|Назад или пауза|Два пальца вверх|Два пальца влево|Два пальца вправо|Касание двумя пальцами|Вверх|Вниз|Касание|Три пальца влево|Три пальца вправо|Три пальца вниз|Удерживать|Отпустить",
        "vi" to "Tác vụ và bàn phím|Trợ giúp|Quay lại hoặc tạm dừng|Hai ngón lên|Hai ngón sang trái|Hai ngón sang phải|Chạm hai ngón|Vuốt lên|Vuốt xuống|Chạm|Ba ngón sang trái|Ba ngón sang phải|Ba ngón xuống|Nhấn giữ|Thả",
        "zh" to "操作和键盘|帮助|返回或暂停|双指上滑|双指左滑|双指右滑|双指轻触|上滑|下滑|轻触|三指左滑|三指右滑|三指下滑|按住|松开"
    ).mapValues { it.value.split('|') }

    private val primeraAccion = 0x7f0f0000

    override fun onInitializeAccessibilityNodeInfo(info: AccessibilityNodeInfo) {
        super.onInitializeAccessibilityNodeInfo(info)
        info.className = "android.widget.Button"
        info.contentDescription = listOf(titulo, principal, posicion, detalle, gesto)
            .filter { it.isNotBlank() }
            .joinToString(". ")
        info.isClickable = true
        info.isScrollable = true
        acciones.forEachIndexed { i, (orden, nombre) ->
            if (orden in listOf(Orden.MANTENER, Orden.SOLTAR) && contexto !in listOf("pie", "coche", "pantalla")) {
                return@forEachIndexed
            }
            if (orden == Orden.TOCAR && contexto in listOf("menu", "texto")) return@forEachIndexed
            val etiqueta = etiquetas[idioma]?.getOrNull(i) ?: nombre
            info.addAction(AccessibilityNodeInfo.AccessibilityAction(primeraAccion + i, etiqueta))
        }
        info.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_CLICK)
        info.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD)
        info.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD)
    }

    var recibirToque: ((MotionEvent) -> Boolean)? = null

    override fun onTouchEvent(event: MotionEvent): Boolean =
        recibirToque?.invoke(event) ?: super.onTouchEvent(event)

    override fun performClick(): Boolean {
        super.performClick()
        ordenar(Orden.DOBLE, 0f)
        return true
    }

    override fun performAccessibilityAction(action: Int, arguments: Bundle?): Boolean {
        acciones.getOrNull(action - primeraAccion)?.let { (orden, _) ->
            ordenar(orden, 0f)
            return true
        }
        when (action) {
            AccessibilityNodeInfo.ACTION_CLICK -> return performClick()
            AccessibilityNodeInfo.ACTION_SCROLL_FORWARD -> ordenar(Orden.DERECHA, 60f)
            AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD -> ordenar(Orden.IZQUIERDA, -60f)
            else -> return super.performAccessibilityAction(action, arguments)
        }
        return true
    }

    private fun linea(
        c: Canvas, s: String, tam: Float, y: Float, color: Int,
        ancho: Float, x: Float, negrita: Boolean = false, filas: Int = 2
    ): Float {
        if (s.isBlank()) return y
        val p = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
            this.color = color
            typeface = if (negrita) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
            textSize = tam
        }
        val texto = StaticLayout.Builder.obtain(s, 0, s.length, p, ancho.toInt().coerceAtLeast(1))
            .setIncludePad(false)
            .setMaxLines(filas)
            .setEllipsize(TextUtils.TruncateAt.END)
            .build()
        c.save()
        c.translate(x, y)
        texto.draw(c)
        c.restore()
        return y + texto.height
    }

    override fun onDraw(c: Canvas) {
        super.onDraw(c)
        val d = resources.displayMetrics.density
        c.scale(d, d)
        val w = width / d
        val h = height / d
        val apaisado = w > h
        val baseEscala = minOf(1f, h / (if (apaisado) 340f else 560f), w / 320f)
        val esc = baseEscala * maxOf(escalaLetra, resources.configuration.fontScale).coerceAtMost(2.4f)
        val margen = 18f * baseEscala
        val mostrarBrujula = brujula != null
        val ancho = (if (apaisado && mostrarBrujula) w * 0.64f else w) - margen * 2

        // Cabecera
        tinta.style = Paint.Style.FILL
        tinta.color = colorBanda
        c.drawRect(0f, 0f, w, 44f * baseEscala, tinta)
        linea(c, "PUERTO BRAVO  /  ${titulo.uppercase()}", 13f * esc, 13f * baseEscala, colorTitulo, w - margen * 2, margen, true, 1)

        // Brújula de juego cuando está explorando/conduciendo
        if (mostrarBrujula) {
            val br = brujula!!
            val radio = minOf(if (apaisado) w * 0.13f else h * 0.11f, (if (apaisado) h else w) * 0.25f)
            val cx = if (apaisado) w * 0.82f else w / 2f
            val cy = if (apaisado) h * 0.48f else 54f * baseEscala + radio
            c.save()
            c.translate(cx, cy)
            tinta.style = Paint.Style.STROKE
            tinta.strokeWidth = 1.6f
            tinta.color = colorEstado
            c.drawCircle(0f, 0f, radio, tinta)
            c.drawCircle(0f, 0f, radio * 0.55f, tinta)
            if (br.has("destino_angulo")) {
                val ang = br.optDouble("destino_angulo", 0.0).toFloat()
                val dist = br.optDouble("destino_dist", 0.0).toFloat()
                c.save()
                c.rotate(ang)
                tinta.style = Paint.Style.FILL
                tinta.color = colorTitulo
                c.drawCircle(0f, -radio * (dist / 120f).coerceIn(0.32f, 0.85f), 6.5f, tinta)
                c.restore()
            }
            val r = radio * 0.28f
            val flecha = aguja.apply {
                rewind()
                moveTo(0f, -r)
                lineTo(r * 0.62f, r * 0.85f)
                lineTo(0f, r * 0.45f)
                lineTo(-r * 0.62f, r * 0.85f)
                close()
            }
            tinta.style = Paint.Style.FILL
            tinta.color = colorEstado
            c.drawPath(flecha, tinta)
            c.restore()
        }

        val yInicio = when {
            mostrarBrujula && !apaisado -> 54f * baseEscala + minOf(h * 0.22f, w * 0.50f) + 14f * baseEscala
            else -> 58f * baseEscala
        }
        val pieY = h - 54f * esc

        val tamPrincipal = (if (principal.length > 34) 20f else 25f) * esc
        val y1 = linea(c, principal, tamPrincipal, yInicio, colorTexto, ancho, margen, true, 3)
        val posTxt = if (brujula != null && posicion.isNotBlank()) {
            val br = brujula!!
            "${br.optString("cardinal").uppercase()} ${br.optDouble("rumbo", 0.0).roundToInt()}°  ·  $posicion"
        } else posicion
        val y2 = linea(c, posTxt, 14.5f * esc, y1 + 8f * baseEscala, colorTitulo, ancho, margen, true, 2)
        val lineasDetalle = ((pieY - y2 - 12f) / (21f * esc)).toInt().coerceIn(0, 10)
        if (lineasDetalle > 0) linea(c, detalle, 16f * esc, y2 + 10f * baseEscala, colorTexto, ancho, margen, false, lineasDetalle)

        // Banda inferior con pista de gestos
        tinta.style = Paint.Style.FILL
        tinta.color = colorBanda
        c.drawRect(0f, pieY, w, h, tinta)
        linea(c, gesto, 13f * esc, pieY + 8f * baseEscala, colorEstado, w - margen * 2, margen, true, 2)
    }
}
