"""Photo Studio: a small local web app. Run it with `python3 app.py`."""
import base64
import binascii
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import prompts
from gemini import MODELS, GeminiClient, GeminiError, PhotoMaker, Spending, clean_key
from odoo_client import ODOO_DB, ODOO_URL, OdooClient, OdooError
from store import MAX_PHOTO_BYTES, DownloadsWatcher, Store, StoreError, image_type, is_scene, write_json

HERE = Path(__file__).resolve().parent
PORT = 8765
TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


def code_version():
    """Changes when an update is installed."""
    return [(HERE / name).stat().st_mtime_ns for name in ("app.py", "gemini.py", "odoo_client.py", "prompts.py", "store.py")]


LOADED_VERSION = code_version()


def key_from_docx(path):
    """The key is the only 40-character word in the document."""
    try:
        with zipfile.ZipFile(str(path)) as archive:
            xml = archive.read("word/document.xml").decode("utf-8")
    except (OSError, KeyError, zipfile.BadZipFile):
        return None
    text = re.sub(r"<[^>]+>", "", re.sub(r"</w:p>", " ", xml))
    keys = re.findall(r"\b[0-9a-fA-F]{40}\b", text)
    return keys[0] if len(set(keys)) == 1 else None


class App:
    def __init__(self, data_folder, downloads, settings_file, key_file, client_class=OdooClient, gemini_class=GeminiClient):
        self.store = Store(data_folder)
        self.watcher = DownloadsWatcher(downloads)
        self.settings_file = Path(settings_file)
        self.key_file = Path(key_file)
        self.client_class = client_class
        self.client = None
        self.active = None  # the job whose prompt was copied last
        self.notice = None
        self.thumbnails = {}
        self.scan_lock = threading.Lock()
        self.connect_lock = threading.Lock()
        self.restore_lock = threading.Lock()
        self.progress_lock = threading.Lock()
        self.restoring = None  # {"done", "total"} while photos are brought back from the store
        self.connect_error = None
        self.settings_lock = threading.Lock()
        self.gemini_class = gemini_class
        self.maker = PhotoMaker(
            Spending(self.store.folder / "gemini-spending.json", write_json),
            lambda task, photo: self.store.add_result(
                task["job"], photo, MODELS[task["model"]]["label"], shot=task["shot_name"],
                setting=task["setting"],
            ),
        )
        if self.settings().get("gemini_key"):
            self.maker.client = gemini_class(self.settings()["gemini_key"])

    # -- sign-in -----------------------------------------------------------

    def settings(self):
        try:
            return json.loads(self.settings_file.read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def sign_in(self, email, key):
        settings = self.settings()
        email = (email or "").strip() or settings.get("email")
        typed_key = (key or "").strip()
        key = typed_key or settings.get("key") or key_from_docx(self.key_file)
        if not email or not key:
            raise OdooError("Enter your store email and key.")
        client = self.client_class(email, key)
        client.connect()
        self.client = client
        saved = {"email": email}
        # The key stays in the Word file unless it was typed in.
        if typed_key or settings.get("key"):
            saved["key"] = key
        self.save_settings(saved)

    def save_settings(self, changes):
        """Keys are kept in the home folder, readable only by its owner. None removes a setting."""
        with self.settings_lock:
            saved = {k: v for k, v in dict(self.settings(), **changes).items() if v is not None}
            self.settings_file.parent.mkdir(parents=True, exist_ok=True)
            handle = os.open(str(self.settings_file), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                json.dump(saved, file)

    def require_client(self):
        if not self.client:
            raise OdooError("Sign in to the store first.")
        return self.client

    def session(self):
        with self.connect_lock:
            if not self.client and self.settings().get("email"):
                try:
                    self.sign_in(None, None)
                    self.connect_error = None
                except OdooError as error:
                    self.connect_error = str(error)
        return {
            "connected": bool(self.client),
            "error": self.connect_error,
            "key_found": bool(self.settings().get("key") or key_from_docx(self.key_file)),
            "store": "%s (%s)" % (ODOO_URL.split("//")[1], ODOO_DB),
        }

    # -- state -------------------------------------------------------------

    def scan_downloads(self):
        with self.scan_lock:
            for name, data in self.watcher.new_photos():
                try:
                    if not self.active:
                        raise StoreError("copy a prompt first, or drop the photo on its product")
                    self.store.add_result(self.active, data, name)
                    job = self.store.job(self.active)
                    text = "New photo added to %s" % " ".join(filter(None, [job["name"][:80], job["look"]]))
                except StoreError as error:
                    text = "%s wasn't added: %s" % (name, error)
                self.notice = {"id": (self.notice or {"id": 0})["id"] + 1, "text": text}

    def state(self):
        self.scan_downloads()
        return {
            "jobs": self.store.jobs,
            "active": self.active,
            "notice": self.notice,
            "restoring": self.restoring,
            "gemini": self.maker.state(),
            "downloads_blocked": self.watcher.blocked,
            "kinds": prompts.KIND_LABELS,
            "shapes": prompts.SHAPES,
            "shots": prompts.SHOTS,
            "rooms": prompts.ROOM_LABELS,
            "options": self.mix_options(),
            "outdated": code_version() != LOADED_VERSION,
            "max_scene": prompts.MAX_SCENE_PRODUCTS,
        }

    def mix_options(self):
        """The names to choose from, as {product type: {room: {part: [name, ...]}}}."""
        return {
            kind: {
                room: {
                    part: [prompts.option_name(line) for line in lines]
                    for part, lines in prompts.options_for(self.store.templates, kind, room).items()
                }
                for room in prompts.KIND_ROOMS.get(kind, prompts.ROOM_LABELS)
            }
            for kind in ["scene", *prompts.KIND_LABELS]
        }

    # -- photos made with the Gemini API -------------------------------------

    def set_gemini(self, data):
        self.maker.spending.set(data.get("limit"), data.get("model"))
        if data.get("disconnect"):
            self.maker.client = None
            self.maker.forget()
            self.save_settings({"gemini_key": None})
        elif data.get("key"):
            key = clean_key(data["key"])
            client = self.gemini_class(key)
            client.check()
            self.save_settings({"gemini_key": key})
            self.maker.client = client

    def generate(self, data):
        """Queue photos of one job. `photos` are the prepared product photos, in order, as base64."""
        job, model = self.store.job(data["job"]), self.maker.spending.model
        photos = [base64.b64decode(photo, validate=True) for photo in data["photos"]]
        if len(photos) != (len(job["items"]) if is_scene(job) else 1) or not all(map(image_type, photos)):
            raise StoreError("The product photos couldn't be prepared. Try again.")
        note, change = str(data.get("note") or "").strip()[:1000], data.get("change")
        if change:
            owner, result = self.store.result(change)
            if owner is not job:
                raise StoreError("That photo belongs to another product.")
            if note:
                photos.append((self.store.photos / result["file"]).read_bytes())
        photos = [(photo, TYPES[image_type(photo)]) for photo in photos]
        requests = []
        for shot in data["shots"]:
            prompt, name = self.store.prompt_for(job, shot)
            if change and note:
                prompt += (
                    "\n\nThe last attached image is an earlier try at this photo. Keep it as it is, apart from this "
                    "change: %s\nThe product must still match its own photo exactly." % note
                )
            requests.append(
                {"job": job["id"], "shot": shot, "shot_name": name, "model": model, "prompt": prompt,
                 "photos": photos, "shape": job["shape"],
                 "setting": None if name == prompts.SHOTS[0] else job["mix"]["setting"]}
            )
        self.maker.add(requests)
        return {"queued": len(requests)}

    def add_scene(self, items):
        client = self.require_client()
        entries = [(item["product"], item["look"], client.photo(item["look"]["photo"], 1920)) for item in items]
        return {"id": self.store.add_scene(entries)["id"]}

    def add_jobs(self, items):
        failed = []
        for item in items:
            try:
                photo = self.require_client().photo(item["look"]["photo"], 1920)
                self.store.add_job(item["product"], item["look"], photo)
            except (OdooError, StoreError) as error:
                failed.append("%s: %s" % (item["product"]["name"], error))
        return {"failed": failed}

    def restore(self):
        """Bring back uploaded photos that are in the store but missing from the list."""
        client = self.require_client()
        with self.restore_lock:
            missing = [item for item in client.uploaded_photos().items() if not self.store.knows(item[0])]
            if not missing:
                return {"restored": 0, "failed": 0}
            self.restoring = {"done": 0, "total": len(missing)}
            try:
                # A few at a time, so one slow photo doesn't hold back the others.
                with ThreadPoolExecutor(4) as pool:
                    answers = list(pool.map(lambda item: self._restore_one(client, *item), missing))
            finally:
                self.restoring = None
        return {"restored": answers.count(True), "failed": answers.count(None)}

    def _restore_one(self, client, result_id, images):
        """True if the photo was added back, False if it can't be, None if the store couldn't be reached."""
        try:
            found = client.product_of_variant(images[0]["variant_id"])
            photo = found and client.extra_photo(images[0]["id"])
            if not photo:
                return False
            product, look = found
            source = client.photo(look["photo"], 1920) if look["photo"] else photo
        except OdooError:
            return None
        created = datetime.strptime(images[0]["created"], "%Y-%m-%d %H:%M:%S")
        added = self.store.restore_result(
            product, look, source, result_id, photo,
            {"variant-%d" % image["variant_id"]: image["id"] for image in images},
            created.replace(tzinfo=timezone.utc).timestamp(),
        )
        with self.progress_lock:
            self.restoring["done"] += 1
        return added

    # -- routes ------------------------------------------------------------

    def get(self, path, query):
        if path == "/api/session":
            return self.session()
        if path == "/api/state":
            return self.state()
        if path == "/api/filters":
            return self.require_client().filters()
        if path == "/api/templates":
            return {"templates": self.store.templates, "kinds": prompts.KIND_LABELS, "rooms": prompts.ROOM_LABELS}
        if path == "/api/products":
            return self.require_client().products(
                search=query.get("search", "").strip(),
                category=query.get("category"),
                tag=query.get("tag"),
                missing=query.get("missing") == "1",
                unpublished=query.get("unpublished") == "1",
                page=max(0, int(query.get("page", 0))),
            )
        return None

    def post(self, path, query, body):
        if path == "/api/results":
            return {"id": self.store.add_result(query["job"], body, "added by hand")}
        if path == "/api/upload":
            self.store.upload(self.require_client(), query["result"], body)
            return {}
        if path == "/api/main":
            self.store.set_main(self.require_client(), query["result"], body)
            self.thumbnails.clear()
            return {}
        if path == "/api/scene/upload":
            indexes = [int(i) for i in query["items"].split(",")]
            self.store.upload_scene(self.require_client(), query["result"], body, indexes)
            return {}
        if path == "/api/copy":
            return {"name": self.store.save_copy(query["job"], query["purpose"], query["name"], body).name}
        data = json.loads(body or b"{}")
        if path == "/api/sign-in":
            self.sign_in(data.get("email"), data.get("key"))
        elif path == "/api/restore":
            return self.restore()
        elif path == "/api/gemini":
            self.set_gemini(data)
        elif path == "/api/generate":
            return self.generate(data)
        elif path == "/api/generate/forget":
            self.maker.forget(data.get("job"), data.get("task"))
        elif path == "/api/scenes":
            return self.add_scene(data["items"])
        elif path == "/api/copy/show":
            return {"folder": self.store.show_folder(data["job"], data["purpose"])}
        elif path == "/api/jobs":
            return self.add_jobs(data["items"])
        elif path == "/api/job":
            self.store.update_job(data["id"], data)
        elif path == "/api/job/remove":
            self.store.remove_job(data["id"])
            self.maker.forget(job_id=data["id"])
            if self.active == data["id"]:
                self.active = None
        elif path == "/api/job/reopen":
            self.store.reopen_job(data["id"])
        elif path == "/api/active":
            self.store.job(data["id"])
            self.active = data["id"]
        elif path == "/api/result":
            self.store.update_result(data["id"], data)
        elif path == "/api/main/undo":
            restored = self.store.unset_main(self.require_client(), data["id"])
            self.thumbnails.clear()
            return {"restored": restored}
        elif path == "/api/templates":
            self.store.set_templates(data["templates"])
        else:
            return None
        return {}


def make_handler(app, port):
    hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, content, content_type="application/json", cache="no-store"):
            if not isinstance(content, bytes):
                content = json.dumps(content, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(content)

        def handle_request(self, action):
            # Only pages served by this app may use it, not other websites open in the browser.
            origin = self.headers.get("Origin")
            if self.headers.get("Host") not in hosts or (
                origin and origin.split("//")[-1] not in hosts
            ):
                return self.send(403, {"error": "Not allowed"})
            url = urlparse(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                answer = action(url.path, query)
                if answer is None:
                    self.send(404, {"error": "Not found"})
                elif isinstance(answer, tuple):
                    self.send(200, *answer)
                else:
                    self.send(200, answer)
            except (GeminiError, OdooError, StoreError) as error:
                self.send(400, {"error": str(error)})
            except (BrokenPipeError, ConnectionResetError):
                pass
            except (KeyError, ValueError, IndexError, TypeError, binascii.Error) as error:
                self.send(400, {"error": "Bad request: %s" % error})

        def do_GET(self):
            self.handle_request(self.answer_get)

        def answer_get(self, path, query):
            if path in ("/", "/index.html"):
                return (HERE / "static" / "index.html").read_bytes(), "text/html; charset=utf-8"
            if path == "/api/thumbnail":
                ref = query["ref"]
                if ref not in app.thumbnails:
                    app.thumbnails[ref] = app.require_client().photo(ref, 256)
                return app.thumbnails[ref], "image/jpeg"
            match = re.fullmatch(r"/photos/([0-9a-z-]+\.(png|jpg|webp))", path)
            if match:
                file = app.store.photos / match.group(1)
                if not file.exists():
                    return None
                return file.read_bytes(), TYPES[match.group(2)], "private, max-age=3600"
            return app.get(path, query)

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            # A custom header makes browsers refuse this call from other websites.
            if self.headers.get("X-Photo-Studio") != "1" or length > MAX_PHOTO_BYTES + 1024:
                self.close_connection = True
                return self.send(403, {"error": "Not allowed, or the photo is over 40 MB"})
            body = self.rfile.read(length)
            self.handle_request(lambda path, query: app.post(path, query, body))

    return Handler


def stop_older_copy():
    """Stop a Photo Studio from this folder that is still running, so an update takes effect."""
    def output(*command):
        return subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False).stdout.decode()

    try:
        for pid in output("lsof", "-nP", "-t", "-iTCP:%d" % PORT, "-sTCP:LISTEN").split():
            command = output("ps", "-o", "command=", "-p", pid).strip()
            folder = output("lsof", "-a", "-p", pid, "-d", "cwd", "-Fn")
            if re.search(r"app\.py( --no-browser)?$", command) and "n%s" % HERE in folder.splitlines():
                os.kill(int(pid), signal.SIGTERM)
                return True
    except OSError:
        pass
    return False


def open_server(app):
    for attempt in range(20):
        try:
            return ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(app, PORT))
        except OSError:
            if attempt == 0 and not stop_older_copy():
                return None
            time.sleep(0.25)
    return None


def main():
    downloads = Path.home() / "Downloads"
    app = App(
        data_folder=HERE / "data",
        downloads=downloads,
        settings_file=Path.home() / ".arafa-photo-studio" / "settings.json",
        key_file=downloads / "arafa-odoo-key.docx",
    )
    address = "http://localhost:%d" % PORT
    server = open_server(app)
    if not server:
        print("Another program is using %s. Restart your Mac, then open Photo Studio again." % address)
        return
    print("Photo Studio is running at %s\nKeep this window open. Close it to stop." % address)
    if "--no-browser" not in sys.argv:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
