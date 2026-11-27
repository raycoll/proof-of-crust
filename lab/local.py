"""Loopback doors. TLS checks the issuer and CRL. Local URI filters run before routing."""
import http.server
import json
from pathlib import Path
import ssl
import sys
import threading
from urllib.parse import urlsplit


def uri_identity(value):
    # The lab uses SPIFFE URIs. NLB ignores case in scheme and host only.
    uri = urlsplit(value)
    return uri._replace(scheme=uri.scheme.lower(), netloc=uri.netloc.lower()).geturl()


def matches(cert, rule):
    if rule["Field"] == "subject-cn":
        names = [v.casefold() for rdn in cert["subject"] for k, v in rdn if k == "commonName"]
        return rule["Value"].casefold() in names
    names = [uri_identity(v) for k, v in cert.get("subjectAltName", []) if k == "URI"]
    value = uri_identity(rule["Value"])
    return any(v.startswith(value) for v in names) if rule["MatchType"] == "prefix" else value in names


def serve(root, bundle, door, rules, revoked):
    path = {"kitchen": "/pies", "hatch": "/deliveries", "shopcounter": "/string"}[door]

    class Counter(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            cert = self.connection.getpeercert()
            accepted = not rules or any(matches(cert, rule) for rule in rules)
            receipt = {"kitchen": "KITCHEN | mince pies on the cooling rack",
                       "shopcounter": "SHOPCOUNTER | one spool of red string",
                       "hatch": "HATCH | apples received for the next bake"}[door]
            if not accepted:
                status, content = 403, "local identity filter"
            elif urlsplit(self.path).path == path or self.path == "/ticket.txt":
                status, content = 200, receipt
            elif door == "kitchen" and self.path == "/string":
                status, content = 404, "No string in the kitchen."
            else:
                status, content = 404, "Unknown route."
            body = (content + "\n").encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = http.server.HTTPServer(("127.0.0.1", 0), Counter)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(root / f"{door}.pem", root / f"{door}.key")
    ctx.load_verify_locations(cafile=str(root / bundle))
    ctx.verify_mode = ssl.CERT_REQUIRED
    if revoked:
        ctx.load_verify_locations(cafile=str(root / "bakery.crl.pem"))
        ctx.verify_flags |= ssl.VERIFY_CRL_CHECK_LEAF
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port


def main():
    root = Path(sys.argv[1])
    scene = next(s for s in json.loads(Path("lab/scenes.json").read_text()) if s["id"] == sys.argv[2])
    rules = [scene["kitchen"]] if scene["kitchen"] else []
    doors = {"kitchen": serve(root, "bakery/ca.pem", "kitchen", rules, scene.get("revoked"))}
    if scene.get("hatch"):
        doors["hatch"] = serve(root, "orchard/ca.pem", "hatch", [scene["hatch"]], False)
    print(json.dumps(doors), flush=True)
    sys.stdin.read()  # Closing the runner's pipe ends this server.


if __name__ == "__main__":
    main()
