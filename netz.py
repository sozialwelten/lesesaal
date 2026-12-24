"""Ist das Internet erreichbar? Für Tagesbetrieb, Aufarbeitung und den Dirigenten.

Fragt mehrere voneinander unabhängige Server gleichzeitig über TCP, Port 443. Antwortet einer, ist das
Netz da. Nach höchstens FRIST Sekunden steht das Ergebnis fest, auch wenn die Namensauflösung hängt.

Aufruf: python netz.py. Exit-Code 0: erreichbar, 4: nicht erreichbar (wie VORUEBERGEHEND in mastodon_api.py).
"""

import queue
import socket
import sys
import threading
import time

ZIELE = (("api.media.ccc.de", 443), ("de.wikipedia.org", 443), ("github.com", 443))
FRIST = 10
KEIN_NETZ = 4


def netz_da(ziele=ZIELE, frist=FRIST):
    antworten = queue.Queue()

    def frage(ziel):
        try:
            socket.create_connection(ziel, timeout=frist / 2).close()
            antworten.put(True)
        except OSError:
            antworten.put(False)

    for ziel in ziele:
        threading.Thread(target=frage, args=(ziel,), daemon=True).start()
    ende = time.monotonic() + frist
    for _ in ziele:
        try:
            if antworten.get(timeout=max(0.01, ende - time.monotonic())):
                return True
        except queue.Empty:
            return False
    return False


if __name__ == "__main__":
    da = netz_da()
    print("Netz erreichbar" if da else "Netz nicht erreichbar")
    sys.exit(0 if da else KEIN_NETZ)
