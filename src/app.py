import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from engine import process
from ledger import DB, ROOT, connect


class Handler(BaseHTTPRequestHandler):
    def start(self, kind="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def send(self, data):
        self.wfile.write((json.dumps(data) + "\n").encode())
        self.wfile.flush()

    def do_GET(self):
        if self.path == "/":
            self.start("text/html; charset=utf-8")
            self.wfile.write((ROOT / "index.html").read_bytes())
        elif self.path == "/history":
            db = connect(DB)
            self.start()
            self.send(
                [
                    dict(json.loads(r), id=i, at=t)
                    for i, t, r in db.execute(
                        "select id,at,result from runs where result is not null order by id desc limit 100"
                    )
                ]
            )
            db.close()
        elif self.path == "/samples":
            self.start()
            self.send(sorted(f.name for f in ROOT.glob("samples/*.pdf")))
        elif self.path in {"/" + str(f.relative_to(ROOT)) for f in ROOT.glob("samples/*.pdf")}:
            self.start("application/pdf")
            self.wfile.write((ROOT / self.path[1:]).read_bytes())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/run" or self.headers.get("X-ClearPO") != "demo":
            return self.send_error(403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.send_error(400)
        if not 0 < length <= 4000000:
            return self.send_error(413)
        data = self.rfile.read(length)
        self.start("application/x-ndjson")
        for event in process(data, DB):
            self.send(event)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("ClearPO   http://127.0.0.1:8765", flush=True)
    if "--quiet" not in sys.argv:
        webbrowser.open("http://127.0.0.1:8765")
    server.serve_forever()
