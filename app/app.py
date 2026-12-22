#!/usr/bin/env python3
"""
app.py - Una piccola applicazione web, solo libreria standard.

Serve a dimostrare come impacchettare e distribuire un'app in modo sicuro
(container non-root, Kubernetes con securityContext), non a essere un'app vera.

Rotte:
  GET /         -> messaggio di benvenuto (JSON)
  GET /healthz  -> liveness: l'app e' viva
  GET /readyz   -> readiness: l'app e' pronta a ricevere traffico

Configurazione dall'ambiente (dodici fattori):
  PORT      porta di ascolto (default 8080)
  APP_NAME  nome mostrato in /
"""

import json
import os
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP_NAME = os.environ.get("APP_NAME", "k8s-secure-app")
VERSION = "0.1.0"


class Handler(BaseHTTPRequestHandler):
    # Stato di prontezza condiviso dal server (vedi make_server).
    ready = True

    def _send(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        # Un paio di header di sicurezza, anche per un'app minima.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self._send(200, {"app": APP_NAME, "version": VERSION, "message": "hello"})
        elif self.path == "/healthz":
            self._send(200, {"status": "alive"})
        elif self.path == "/readyz":
            if Handler.ready:
                self._send(200, {"status": "ready"})
            else:
                self._send(503, {"status": "not ready"})
        else:
            self._send(404, {"error": "not found"})

    def do_HEAD(self):
        self.do_GET()

    def log_message(self, fmt, *args):
        # Log su stdout in una riga, come si aspetta un orchestratore.
        sys.stdout.write("%s - %s\n" % (self.address_string(), fmt % args))


def make_server(port=None):
    port = port if port is not None else int(os.environ.get("PORT", "8080"))
    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


def main():
    server = make_server()

    def shutdown(signum, frame):
        # Spegnimento pulito: smette di dichiararsi pronto, poi chiude.
        # Il gestore del segnale gira nello stesso thread di serve_forever(): chiamare
        # server.shutdown() direttamente qui lo bloccherebbe per sempre (deadlock, lo dice
        # la documentazione di socketserver). Per questo lo chiamiamo da un altro thread.
        Handler.ready = False
        sys.stdout.write("shutting down\n")
        sys.stdout.flush()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    sys.stdout.write(f"{APP_NAME} {VERSION} listening on {server.server_address[1]}\n")
    sys.stdout.flush()
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
