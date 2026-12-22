"""A small stand-in for OctoPrint. Its answers follow those of OctoPrint 2.0.3."""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = "test-key"


class FakeOctoPrint:
    def __init__(self):
        self.connected = True
        self.current = None  # path of the selected file
        self.state = "idle"  # or printing, paused, cancelling
        self.percent = 0.0
        self.records = {}  # path -> last print
        self.uploads = {}
        self.refuse_print = False
        # With PSU Control: how many state checks after the upload the printer connects, 0 at once
        self.connects_after = None
        self.connecting = None  # the checks left
        self.starts = 0
        self.break_start = False  # after the print has started
        self.break_upload = None  # "before" or "after" the print starts
        self.cancels = 0
        self.fail_with = None  # an HTTP status for every request
        self.down = False
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def handle_request(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if fake.down:
                    self.connection.close()
                    return
                if self.headers.get("X-Api-Key") != KEY:
                    status, answer = 403, {"error": "You don't have the permission"}
                elif fake.fail_with:
                    status, answer = fake.fail_with, "<html>proxy error</html>"
                else:
                    status, answer = fake.answer(self.command, self.path, body)
                if status is None:
                    self.connection.close()
                    return
                data = b"" if status == 204 else json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = handle_request

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def answer(self, method, path, body):
        if path.startswith("/api/printer"):
            if self.connecting is not None:
                self.connecting -= 1
                if self.connecting <= 0:
                    self.connected, self.connecting = True, None
            if not self.connected:
                return 409, {"error": "Printer is not operational"}
            busy = self.state != "idle"
            flags = {
                "operational": True,
                "printing": busy and self.state != "paused",
                "paused": self.state == "paused",
                "cancelling": self.state == "cancelling",
                "ready": not busy,
            }
            return 200, {"state": {"text": self.state, "flags": flags}}
        if path == "/api/job" and method == "GET":
            progress = {"completion": self.percent, "printTime": 60, "printTimeLeft": 120}
            state = self.state if self.connected else "Offline after error"
            return 200, {
                "job": {"file": {"path": self.current}},
                "progress": progress if self.current else {"completion": None},
                "state": state,
            }
        if path == "/api/job":
            assert json.loads(body) == {"command": "cancel"}
            if self.state == "idle":
                return 409, {"error": "Printer is neither printing nor paused"}
            self.cancels += 1
            self.end(success=False)
            return 204, None
        if path == "/api/files/local":
            return self.upload(body.decode())
        if path.startswith("/api/files/local/"):
            name = path.removeprefix("/api/files/local/")
            if method == "POST":
                assert json.loads(body) == {"command": "select", "print": True}
                assert name in self.uploads
                if not self.connected or self.state != "idle":
                    return 409, {"error": "Printer is not operational"}
                self.begin(name)
                return (None, None) if self.break_start else (204, None)
            if name not in self.uploads:
                return 404, {"error": "not found"}
            record = self.records.get(name)
            return 200, {"path": name} | ({"prints": {"last": record}} if record else {})
        return 404, {}

    def upload(self, text):
        if self.break_upload == "before":
            return None, None
        folder = re.search(r'name="path"\s+(\S+)', text)[1]
        name = re.search(r'filename="([^"]+)"', text)[1]
        assert re.search(r'name="print"\s+true', text)
        path = f"{folder}/{name}"
        self.uploads[path] = text
        if not self.connected and self.connects_after is not None:
            if self.connects_after == 0:
                self.connected = True
            else:
                self.connecting = self.connects_after
        starts = self.connected and self.state == "idle" and not self.refuse_print
        if starts:
            self.begin(path)
        if self.break_upload == "after":
            return None, None
        return 201, {"done": True, "effectivePrint": starts}

    def begin(self, path):
        self.starts += 1
        self.current, self.state, self.percent = path, "printing", 25.0

    def end(self, success, record=True):
        if record:
            self.records[self.current] = {"success": success}
            if success:
                self.records[self.current]["printTime"] = 1234.5
        self.state = "idle"
