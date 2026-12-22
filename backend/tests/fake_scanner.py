"""A small stand-in for a network scanner. Its answers follow docs/scanner.md."""

import io
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.etree import ElementTree

from PIL import Image, ImageDraw

NAMESPACES = (
    'xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03"'
    ' xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm"'
)
CAPABILITIES = f"""<?xml version="1.0" encoding="UTF-8"?>
<scan:ScannerCapabilities {NAMESPACES}><pwg:Version>2.63</pwg:Version>
<scan:Platen><scan:PlatenInputCaps>
<scan:MaxWidth>2550</scan:MaxWidth><scan:MaxHeight>3508</scan:MaxHeight>
<scan:SettingProfiles><scan:SettingProfile>
<scan:ColorModes><scan:ColorMode>RGB24</scan:ColorMode></scan:ColorModes>
<scan:DocumentFormats><pwg:DocumentFormat>image/jpeg</pwg:DocumentFormat></scan:DocumentFormats>
<scan:SupportedResolutions><scan:DiscreteResolutions>
<scan:DiscreteResolution><scan:XResolution>200</scan:XResolution></scan:DiscreteResolution>
<scan:DiscreteResolution><scan:XResolution>300</scan:XResolution></scan:DiscreteResolution>
</scan:DiscreteResolutions></scan:SupportedResolutions>
</scan:SettingProfile></scan:SettingProfiles>
</scan:PlatenInputCaps></scan:Platen></scan:ScannerCapabilities>"""


def page(size=(2480, 3508), dpi=300) -> bytes:
    """A circle with a radius of 300 px."""
    image = Image.new("RGB", size, "white")
    x, y = size[0] // 2, size[1] // 2
    ImageDraw.Draw(image).ellipse([x - 300, y - 300, x + 300, y + 300], outline="black", width=6)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", **({"dpi": (dpi, dpi)} if dpi else {}))
    return buffer.getvalue()


class FakeScanner:
    def __init__(self, tls=None):
        self.capabilities = CAPABILITIES
        self.state = "Idle"
        self.image = page()
        self.not_ready = 2  # how often the page isn't ready yet
        self.start_status = 201
        self.page_status = None  # instead of the page
        self.location = "https://other-name.invalid/eSCL/ScanJobs/7"
        self.settings = None  # of the last job, by name
        self.fetched = 0
        self.cancelled = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def handle_request(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                status, answer = fake.answer(self.command, self.path, body)
                self.send_response(status)
                if self.command == "POST" and status == 201 and fake.location:
                    self.send_header("Location", fake.location)
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

            do_GET = do_POST = do_DELETE = handle_request

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        if tls:
            self.server.socket = tls.wrap_socket(self.server.socket, server_side=True)
        scheme = "https" if tls else "http"
        self.url = f"{scheme}://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def answer(self, method, path, body):
        match method, path:
            case "GET", "/eSCL/ScannerCapabilities":
                return 200, self.capabilities.encode()
            case "GET", "/eSCL/ScannerStatus":
                text = f"<scan:ScannerStatus {NAMESPACES}><pwg:State>{self.state}</pwg:State>"
                return 200, f"{text}</scan:ScannerStatus>".encode()
            case "POST", "/eSCL/ScanJobs":
                root = ElementTree.fromstring(body)
                self.settings = {e.tag.partition("}")[2]: e.text for e in root.iter()}
                return self.start_status, b""
            case "GET", "/eSCL/ScanJobs/7/NextDocument":
                if self.page_status:
                    return self.page_status, b""
                if self.not_ready or self.fetched:
                    self.not_ready -= 1
                    return 503, b""
                self.fetched += 1
                return 200, self.image
            case "DELETE", "/eSCL/ScanJobs/7":
                self.cancelled.append(path)
                return 200, b""
        return 404, b"not found"
