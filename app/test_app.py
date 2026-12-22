"""Test dell'app: avvia il server vero su una porta libera e fa richieste HTTP."""

import json
import threading
import unittest
import urllib.request

from app import app


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = app.make_server(port=0)          # 0 = porta libera a caso
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}") as response:
            return response.status, json.loads(response.read()), dict(response.headers)

    def test_root(self):
        status, body, headers = self.get("/")
        self.assertEqual(status, 200)
        self.assertEqual(body["message"], "hello")
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

    def test_healthz(self):
        status, body, _ = self.get("/healthz")
        self.assertEqual((status, body["status"]), (200, "alive"))

    def test_readyz_ok(self):
        app.Handler.ready = True
        status, body, _ = self.get("/readyz")
        self.assertEqual((status, body["status"]), (200, "ready"))

    def test_readyz_not_ready(self):
        app.Handler.ready = False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/readyz"):
                self.fail("expected a 503")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 503)
        finally:
            app.Handler.ready = True

    def test_not_found(self):
        try:
            self.get("/nope")
            self.fail("expected a 404")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 404)

class ShutdownTests(unittest.TestCase):
    """Il vero main() come processo: SIGTERM (quello che mandano Docker e Kubernetes)
    deve chiuderlo in fretta, non lasciarlo appeso fino al kill forzato."""

    def test_sigterm_stops_the_process_quickly(self):
        import os
        import signal
        import socket
        import subprocess
        import sys
        import time
        with socket.create_server(("127.0.0.1", 0)) as sock:
            port = sock.getsockname()[1]
        env = dict(os.environ, PORT=str(port), PYTHONDONTWRITEBYTECODE="1")
        script = os.path.join(os.path.dirname(__file__), "app.py")
        proc = subprocess.Popen([sys.executable, script], env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        try:
            self.assertIn("listening on", proc.stdout.readline())
            start = time.monotonic()
            proc.send_signal(signal.SIGTERM)
            code = proc.wait(timeout=5)
            self.assertEqual(code, 0)
            self.assertLess(time.monotonic() - start, 5)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()



if __name__ == "__main__":
    unittest.main()
