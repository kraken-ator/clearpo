"""Single-instance, short-lived synthetic reviewer sessions for the case study."""

import llm_matcher, azure_invoice
import os, time, secrets, threading
from pathlib import Path
from http.cookies import SimpleCookie, CookieError
from http.server import ThreadingHTTPServer
from review import Review, directory, scenarios, ROOT, app

sessions = {}
guard = threading.Lock()
slots = threading.BoundedSemaphore(2)
base = Path(directory.name)
ttl = 3600


def allow_azure():
    return os.getenv("CLEARPO_PUBLIC_AZURE")=="1" and azure_invoice.configured()


class Demo(Review):
    public_demo = True
    cookie_name = "clearpo_visit"
    timeout = 25

    def path_db(self):
        return self.visit["trial"] or self.visit["main"]

    def end_headers(self):
        if getattr(self, "new_cookie", None):
            secure = "; Secure" if os.getenv("RENDER") else ""
            self.send_header(
                "Set-Cookie",
                self.cookie_name + "="
                + self.new_cookie
                + "; Path=/; HttpOnly; SameSite=Lax"
                + secure,
            )
        if getattr(self,"visit",None):
            self.send_header("X-Workspace",self.visit["workspace"])
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def visit_start(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(self.cookie_name)
        except CookieError:
            cookie = None
        with guard:
            now = time.monotonic()
            for sid, item in list(sessions.items()):
                if not item["busy"] and now - item["last"] > ttl:
                    for file in (item["main"], item["trial"]):
                        if file:
                            file.unlink(missing_ok=True)
                    del sessions[sid]
            self.visit = sessions.get(cookie.value) if cookie else None
            if self.visit is None:
                if self.path != "/":
                    self.send_response(409)
                    self.send_header("X-ClearPO-Expired", "1")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return False
                if len(sessions) >= 150:
                    self.send_error(503)
                    return False
                token = secrets.token_urlsafe(32)
                self.new_cookie = token
                self.visit = sessions[token] = dict(
                    main=base / (token + ".db"),
                    trial=None,workspace=secrets.token_hex(16),
                    last=now,
                    busy=0,
                    lock=threading.Lock(),
                )
            self.visit["busy"] += 1
            self.visit["last"] = now
            return True

    def practice(self, index):
        if not 0 <= index <= len(scenarios):
            return self.send_error(400)
        old = self.visit["trial"]
        path = None
        if index:
            path = base / (secrets.token_hex(24) + ".db")
            prior = scenarios[index - 1]["prior"]
            if (
                prior
                and list(app.process((ROOT / "practice" / prior).read_bytes(), path))[
                    -1
                ]["status"]
                != "Approved"
            ):
                path.unlink(missing_ok=True)
                return self.send_error(409)
        self.visit["workspace"]=secrets.token_hex(16)
        self.visit["trial"] = path
        if old:
            old.unlink(missing_ok=True)
        self.start()
        self.send(dict(case=index))

    def dispatch(self, post):
        if not post and self.path == "/health":
            self.start()
            return self.send(dict(status="ok"))
        if not self.visit_start():
            return
        try:
            with self.visit["lock"]:
                sent=self.headers.get("X-Workspace")
                if self.path.startswith("/source/") and "?workspace=" in self.path:
                    self.path,sent=self.path.split("?workspace=",1)
                if sent is not None and sent!=self.visit["workspace"]:
                    self.send_response(409)
                    self.send_header("X-Workspace-Changed","1")
                    self.end_headers()
                    return
                if post and self.headers.get("X-Use-Groq")=="yes" and sent!=self.visit["workspace"]:
                    return self.send_error(403)
                if not post and self.path == "/info":
                    self.start()
                    from operations import FIELDS

                    return self.send(
                        dict(
                            fields=FIELDS,
                            azure=allow_azure(),
                            remote=llm_matcher.REMOTE and llm_matcher.enabled(),
                            practice=bool(self.visit["trial"]),
                            cases=scenarios,
                            hosted=True,
                            automatic_grn=True,
                            llm=llm_matcher.MODEL if llm_matcher.enabled() else None,
                        )
                    )
                if not post:
                    return super().do_GET()
                if self.path == "/azure" and (not allow_azure() or sent != self.visit["workspace"]):
                    return self.send_error(403)
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    return self.send_error(400)
                if not 0 <= length <= 4000000:
                    return self.send_error(413)
                if not slots.acquire(timeout=4):
                    return self.send_error(503)
                try:
                    if (
                        self.path in ("/run","/azure","/replace","/correct","/receipt","/action")
                        and self.path_db().exists()
                        and self.path_db().stat().st_size > 24000000
                    ):
                        return self.send_error(413)
                    return super().do_POST()
                finally:
                    slots.release()
        finally:
            with guard:
                self.visit["busy"] -= 1

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)


if __name__ == "__main__":
    for key in list(os.environ):
        if key.startswith("CLEARPO_AZURE_") and not allow_azure():
            os.environ.pop(key)
    port = int(os.getenv("PORT", "8774"))
    address = "0.0.0.0" if os.getenv("RENDER") else "127.0.0.1"
    ThreadingHTTPServer((address, port), Demo).serve_forever()
