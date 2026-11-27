"""HTTP target for the two TLS listeners. EC2 runs one process per target group."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys


class Receipts(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/healthz":
            status, body = 200, b"ready\n"
        elif self.server.server_port == 8081 and self.path == "/pies":
            status, body = 200, b"KITCHEN | mince pies on the cooling rack\n"
        elif self.server.server_port == 8082 and self.path == "/string":
            status, body = 200, b"SHOPCOUNTER | one spool of red string\n"
        elif self.server.server_port == 8081 and self.path == "/string":
            status, body = 404, b"No string in the kitchen.\n"
        else:
            status, body = 404, b"No such receipt.\n"
        self.send_response(status)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(sys.argv[1])), Receipts).serve_forever()
