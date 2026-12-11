"""Synthetic loopback service for exercising a reservation API contract."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Lock, Thread


@contextmanager
def service(drift="none"):
    stock = {"LAMP": 3, "CHAIR": 5}
    initial = 1
    lock = Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, status, body):
            payload = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            if not self.path.startswith("/inventory/"):
                return self.reply(404, {"error": "route_not_found"})
            sku = self.path.removeprefix("/inventory/")
            with lock:
                remaining = stock.get(sku)
            if remaining is None:
                return self.reply(404, {"error": "unknown_sku"})
            return self.reply(200, {"sku": sku, "available": remaining})

        def do_POST(self):
            nonlocal initial
            if self.path != "/reservations":
                return self.reply(404, {"error": "route_not_found"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError("unexpected request size")
                data = json.loads(self.rfile.read(length))
            except (ValueError, UnicodeError):
                return self.reply(400, {"error": "invalid_json"})
            if (
                not isinstance(data, dict)
                or not isinstance(data.get("sku"), str)
                or type(data.get("quantity")) is not int
                or data["quantity"] < 1
            ):
                return self.reply(422, {"error": "invalid_request"})
            sku, quantity = data["sku"], data["quantity"]
            with lock:
                if sku not in stock:
                    status, body = 404, {"error": "unknown_sku"}
                elif quantity > stock[sku]:
                    status, body = (200 if drift == "status" else 409), {"error": "insufficient_stock"}
                else:
                    stock[sku] -= quantity + (drift == "inventory")
                    status = 201
                    body = {"reservation_id": f"r-{initial}", "sku": sku, "quantity": quantity,
                            "available": stock[sku]}
                    if drift == "schema":
                        body["quantity"] = str(quantity)
                    initial += 1
            self.reply(status, body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
