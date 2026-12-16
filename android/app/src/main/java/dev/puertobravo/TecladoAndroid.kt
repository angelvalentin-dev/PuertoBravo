package dev.puertobravo

import android.view.KeyEvent

/**
 * Traducción 1:1 de teclas físicas de Android (teclados Bluetooth/USB) y botones de mando
 * a los códigos SDL2/pygame que usa Puerto Bravo en Windows.
 */
object TecladoAndroid {
    // Códigos SDL2/pygame exactos (coinciden con pygame/__init__.py)
    const val K_BACKSPACE = 8
    const val K_TAB = 9
    const val K_RETURN = 13
    const val K_ESCAPE = 27
    const val K_SPACE = 32
    const val K_QUOTE = 39
    const val K_COMMA = 44
    const val K_MINUS = 45
    const val K_PERIOD = 46
    const val K_SLASH = 47
    const val K_0 = 48
    const val K_SEMICOLON = 59
    const val K_LESS = 60
    const val K_EQUALS = 61
    const val K_LEFTBRACKET = 91
    const val K_BACKSLASH = 92
    const val K_RIGHTBRACKET = 93
    const val K_a = 97
    const val K_DELETE = 127

    const val K_CAPSLOCK = 1073741881
    const val K_F1 = 1073741882
    const val K_INSERT = 1073741897
    const val K_HOME = 1073741898
    const val K_PAGEUP = 1073741899
    const val K_END = 1073741901
    const val K_PAGEDOWN = 1073741902
    const val K_RIGHT = 1073741903
    const val K_LEFT = 1073741904
    const val K_DOWN = 1073741905
    const val K_UP = 1073741906
    const val K_KP_ENTER = 1073741912
    const val K_KP1 = 1073741913
    const val K_KP0 = 1073741922
    const val K_LCTRL = 1073742048
    const val K_LSHIFT = 1073742049
    const val K_LALT = 1073742050
    const val K_RCTRL = 1073742052
    const val K_RSHIFT = 1073742053
    const val K_RALT = 1073742054

    const val KMOD_LSHIFT = 1
    const val KMOD_RSHIFT = 2
    const val KMOD_LCTRL = 64
    const val KMOD_RCTRL = 128
    const val KMOD_LALT = 256
    const val KMOD_RALT = 512

    fun aPygame(keyCode: Int): Int? {
        if (keyCode in KeyEvent.KEYCODE_A..KeyEvent.KEYCODE_Z) {
            return K_a + (keyCode - KeyEvent.KEYCODE_A)
        }
        if (keyCode in KeyEvent.KEYCODE_0..KeyEvent.KEYCODE_9) {
            return K_0 + (keyCode - KeyEvent.KEYCODE_0)
        }
        if (keyCode in KeyEvent.KEYCODE_F1..KeyEvent.KEYCODE_F12) {
            return K_F1 + (keyCode - KeyEvent.KEYCODE_F1)
        }
        if (keyCode in KeyEvent.KEYCODE_NUMPAD_1..KeyEvent.KEYCODE_NUMPAD_9) {
            return K_KP1 + (keyCode - KeyEvent.KEYCODE_NUMPAD_1)
        }
        return when (keyCode) {
            KeyEvent.KEYCODE_NUMPAD_0 -> K_KP0
            KeyEvent.KEYCODE_NUMPAD_ENTER -> K_KP_ENTER
            KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_DPAD_CENTER -> K_RETURN
            KeyEvent.KEYCODE_ESCAPE -> K_ESCAPE
            KeyEvent.KEYCODE_DEL -> K_BACKSPACE
            KeyEvent.KEYCODE_FORWARD_DEL -> K_DELETE
            KeyEvent.KEYCODE_TAB -> K_TAB
            KeyEvent.KEYCODE_SPACE -> K_SPACE
            KeyEvent.KEYCODE_DPAD_UP -> K_UP
            KeyEvent.KEYCODE_DPAD_DOWN -> K_DOWN
            KeyEvent.KEYCODE_DPAD_LEFT -> K_LEFT
            KeyEvent.KEYCODE_DPAD_RIGHT -> K_RIGHT
            KeyEvent.KEYCODE_MOVE_HOME -> K_HOME
            KeyEvent.KEYCODE_MOVE_END -> K_END
            KeyEvent.KEYCODE_PAGE_UP -> K_PAGEUP
            KeyEvent.KEYCODE_PAGE_DOWN -> K_PAGEDOWN
            KeyEvent.KEYCODE_INSERT -> K_INSERT
            KeyEvent.KEYCODE_COMMA -> K_COMMA
            KeyEvent.KEYCODE_PERIOD -> K_PERIOD
            KeyEvent.KEYCODE_MINUS -> K_MINUS
            KeyEvent.KEYCODE_EQUALS -> K_EQUALS
            KeyEvent.KEYCODE_SLASH -> K_SLASH
            KeyEvent.KEYCODE_BACKSLASH -> K_BACKSLASH
            KeyEvent.KEYCODE_SEMICOLON -> K_SEMICOLON
            KeyEvent.KEYCODE_APOSTROPHE -> K_QUOTE
            KeyEvent.KEYCODE_LEFT_BRACKET -> K_LEFTBRACKET
            KeyEvent.KEYCODE_RIGHT_BRACKET -> K_RIGHTBRACKET
            KeyEvent.KEYCODE_SHIFT_LEFT -> K_LSHIFT
            KeyEvent.KEYCODE_SHIFT_RIGHT -> K_RSHIFT
            KeyEvent.KEYCODE_CTRL_LEFT -> K_LCTRL
            KeyEvent.KEYCODE_CTRL_RIGHT -> K_RCTRL
            KeyEvent.KEYCODE_ALT_LEFT -> K_LALT
            KeyEvent.KEYCODE_ALT_RIGHT -> K_RALT
            KeyEvent.KEYCODE_CAPS_LOCK -> K_CAPSLOCK
            else -> null
        }
    }

    fun modificadores(metaState: Int): Int {
        var mod = 0
        if ((metaState and KeyEvent.META_SHIFT_LEFT_ON) != 0) mod = mod or KMOD_LSHIFT
        if ((metaState and KeyEvent.META_SHIFT_RIGHT_ON) != 0) mod = mod or KMOD_RSHIFT
        if ((metaState and KeyEvent.META_SHIFT_ON) != 0 && (mod and (KMOD_LSHIFT or KMOD_RSHIFT)) == 0) {
            mod = mod or KMOD_LSHIFT
        }
        if ((metaState and KeyEvent.META_CTRL_LEFT_ON) != 0) mod = mod or KMOD_LCTRL
        if ((metaState and KeyEvent.META_CTRL_RIGHT_ON) != 0) mod = mod or KMOD_RCTRL
        if ((metaState and KeyEvent.META_CTRL_ON) != 0 && (mod and (KMOD_LCTRL or KMOD_RCTRL)) == 0) {
            mod = mod or KMOD_LCTRL
        }
        if ((metaState and KeyEvent.META_ALT_LEFT_ON) != 0) mod = mod or KMOD_LALT
        if ((metaState and KeyEvent.META_ALT_RIGHT_ON) != 0) mod = mod or KMOD_RALT
        return mod
    }

    fun gatillo(keyCode: Int): Int? = when (keyCode) {
        KeyEvent.KEYCODE_BUTTON_L2 -> 4
        KeyEvent.KEYCODE_BUTTON_R2 -> 5
        else -> null
    }

    /** Mapea botones de mando Android al índice BOTONES_SDL de juego/mando.py. */
    fun botonMandoSdl(keyCode: Int): Int? = when (keyCode) {
        KeyEvent.KEYCODE_BUTTON_A -> 0
        KeyEvent.KEYCODE_BUTTON_B -> 1
        KeyEvent.KEYCODE_BUTTON_X -> 2
        KeyEvent.KEYCODE_BUTTON_Y -> 3
        KeyEvent.KEYCODE_BUTTON_SELECT -> 4
        KeyEvent.KEYCODE_BUTTON_MODE -> 5
        KeyEvent.KEYCODE_BUTTON_START -> 6
        KeyEvent.KEYCODE_BUTTON_THUMBL -> 7
        KeyEvent.KEYCODE_BUTTON_THUMBR -> 8
        KeyEvent.KEYCODE_BUTTON_L1 -> 9
        KeyEvent.KEYCODE_BUTTON_R1 -> 10
        KeyEvent.KEYCODE_DPAD_UP -> 11
        KeyEvent.KEYCODE_DPAD_DOWN -> 12
        KeyEvent.KEYCODE_DPAD_LEFT -> 13
        KeyEvent.KEYCODE_DPAD_RIGHT -> 14
        else -> null
    }
}
