"""Clase base de salida de voz."""


class OutputError(Exception):
    pass


class Output:
    name = "Android"

    def is_active(self):
        return True

    def speak(self, text, interrupt=False):
        pass

    def braille(self, text):
        pass

    def silence(self):
        pass
