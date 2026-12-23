"""Jobs, prompt templates and photos, kept as plain files in the data folder.

A job is one product look waiting for lifestyle photos. Every new photo enters
through `add_result`, wherever it came from, so photos generated with the Gemini
API can be added there without changing review or upload.
"""
import hashlib
import json
import os
import re
import tempfile
import threading
import time
import uuid
from pathlib import Path

import prompts

MAX_PHOTO_BYTES = 40 * 1024 * 1024


class StoreError(Exception):
    pass


def image_type(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def write_json(path, data):
    handle, temporary = tempfile.mkstemp(dir=str(path.parent))
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=1)
    os.replace(temporary, str(path))


class Store:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.photos = self.folder / "photos"
        self.photos.mkdir(parents=True, exist_ok=True)
        self.jobs_file = self.folder / "jobs.json"
        self.templates_file = self.folder / "prompt-templates.json"
        self.lock = threading.RLock()
        self.jobs = json.loads(self.jobs_file.read_text("utf-8")) if self.jobs_file.exists() else []
        self.templates = prompts.DEFAULT_TEMPLATES
        if self.templates_file.exists():
            saved = json.loads(self.templates_file.read_text("utf-8"))
            if prompts.valid_templates(saved):
                self.templates = saved
        for job in self.jobs:
            for result in job["results"]:
                # The product page only shows photos attached to variants, so photos an
                # earlier version put on the product itself have to be uploaded again.
                if result["status"] == "uploaded" and any(t.startswith("template-") for t in result["uploaded"]):
                    result["uploaded"] = {}
                    result["status"] = "approved"
                    self._update_done(job)
            if "done" not in job:
                self._update_done(job)

    def save(self):
        write_json(self.jobs_file, self.jobs)

    def set_templates(self, data):
        with self.lock:
            if data is None:
                self.templates = prompts.DEFAULT_TEMPLATES
                if self.templates_file.exists():
                    self.templates_file.unlink()
            elif prompts.valid_templates(data):
                self.templates = data
                write_json(self.templates_file, data)
            else:
                raise StoreError("Every template needs a prompt text.")
            for job in self.jobs:
                if not job["prompt_edited"]:
                    self._rebuild(job)
            self.save()

    def job(self, job_id):
        for job in self.jobs:
            if job["id"] == job_id:
                return job
        raise StoreError("That product is no longer in your list.")

    @staticmethod
    def _update_done(job):
        """A job is done once a photo is in the store and none is waiting."""
        statuses = {r["status"] for r in job["results"]}
        job["done"] = "uploaded" in statuses and not statuses & {"new", "approved"}

    def reopen_job(self, job_id):
        with self.lock:
            self.job(job_id)["done"] = False
            self.save()

    def _rebuild(self, job):
        job["prompt"] = prompts.build_prompt(self.templates, job["name"], job["facts"], job["scene"])
        job["prompt_edited"] = False

    def add_job(self, product, look, photo):
        kind = image_type(photo)
        if not kind:
            raise StoreError("The photo of %s is in a format this app can't use." % product["name"])
        with self.lock:
            for job in self.jobs:
                if job["template_id"] == product["id"] and job["look"] == look["label"]:
                    self.reopen_job(job["id"])
                    return job
            job_id = uuid.uuid4().hex[:12]
            source = "%s-original.%s" % (job_id, kind)
            (self.photos / source).write_bytes(photo)
            facts = prompts.facts_for(product, look)
            job = {
                "id": job_id,
                "template_id": product["id"],
                "name": product["name"],
                "look": look["label"],
                "variant_ids": look["variant_ids"],
                "only_look": len(product["looks"]) == 1,
                "facts": facts,
                "scene": 0,
                "source": source,
                # Fabric photos put the chosen colour on the left and a swatch card on the right.
                "crop_left": facts["kind"] == "fabric",
                "results": [],
                "done": False,
            }
            self._rebuild(job)
            self.jobs.append(job)
            self.save()
            return job

    def update_job(self, job_id, changes):
        with self.lock:
            job = self.job(job_id)
            if "prompt" in changes:
                job["prompt"] = str(changes["prompt"])
                job["prompt_edited"] = True
            if "crop_left" in changes:
                job["crop_left"] = bool(changes["crop_left"])
            if "kind" in changes:
                if changes["kind"] not in prompts.KIND_LABELS:
                    raise StoreError("Unknown product type")
                job["facts"]["kind"] = changes["kind"]
                job["scene"] = 0
                self._rebuild(job)
            if changes.get("next_scene"):
                job["scene"] += 1
                self._rebuild(job)
            if changes.get("reset_prompt"):
                self._rebuild(job)
            self.save()

    def remove_job(self, job_id):
        """Take a product off the list. Its uploaded photos stay listed as in the store."""
        with self.lock:
            job = self.job(job_id)
            in_store = [r for r in job["results"] if r["uploaded"]]
            unused = [r["file"] for r in job["results"] if not r["uploaded"]]
            if in_store:
                job["results"] = in_store
                job["done"] = True
            else:
                unused.append(job["source"])
                self.jobs.remove(job)
            for name in unused:
                path = self.photos / name
                if path.exists():
                    path.unlink()
            self.save()

    def knows(self, result_id):
        return any(r["id"] == result_id for job in self.jobs for r in job["results"])

    def restore_result(self, product, look, source, result_id, photo, uploaded, added):
        """List a photo that this app uploaded earlier but no longer has a record of."""
        kind = image_type(photo)
        if not kind:
            return False
        with self.lock:
            if self.knows(result_id):
                return False
            job = next(
                (j for j in self.jobs if j["template_id"] == product["id"] and j["look"] == look["label"]), None
            )
            if not job:
                job = self.add_job(product, look, source)
                job["done"] = True
            file = "%s-%s.%s" % (job["id"], result_id, kind)
            (self.photos / file).write_bytes(photo)
            own = {"variant-%d" % i for i in job["variant_ids"]}
            job["results"].append(
                {
                    "id": result_id, "file": file, "origin": "found in the store", "status": "uploaded",
                    "target": "look" if set(uploaded) <= own and not job["only_look"] else "all",
                    "uploaded": uploaded, "added": added,
                }
            )
            job["results"].sort(key=lambda r: r["added"])
            self.save()
            return True

    def add_result(self, job_id, data, origin):
        if len(data) > MAX_PHOTO_BYTES:
            raise StoreError("That photo is too large (over 40 MB).")
        kind = image_type(data)
        if not kind:
            raise StoreError("That file isn't a PNG, JPG or WebP photo.")
        with self.lock:
            job = self.job(job_id)
            result_id = uuid.uuid4().hex[:12]
            file = "%s-%s.%s" % (job_id, result_id, kind)
            (self.photos / file).write_bytes(data)
            job["results"].append(
                {
                    "id": result_id, "file": file, "origin": origin, "status": "new",
                    "target": "all" if job["only_look"] else "look",
                    "uploaded": {}, "added": time.time(),
                }
            )
            job["done"] = False
            self.save()
            return result_id

    def result(self, result_id):
        for job in self.jobs:
            for result in job["results"]:
                if result["id"] == result_id:
                    return job, result
        raise StoreError("That photo is no longer here.")

    def update_result(self, result_id, changes):
        with self.lock:
            job, result = self.result(result_id)
            if result["status"] == "uploaded" or result["uploaded"]:
                raise StoreError("This photo is already in the store.")
            if "status" in changes:
                if changes["status"] not in ("new", "approved", "rejected"):
                    raise StoreError("Unknown status")
                result["status"] = changes["status"]
                self._update_done(job)
            if "main_wanted" in changes:
                result["main_wanted"] = bool(changes["main_wanted"])
            if "target" in changes:
                if changes["target"] not in ("look", "all"):
                    raise StoreError("Unknown choice")
                result["target"] = changes["target"]
            if "job_id" in changes and changes["job_id"] != job["id"]:
                other = self.job(changes["job_id"])
                job["results"].remove(result)
                result["status"] = "new"
                result["target"] = "all" if other["only_look"] else "look"
                other["results"].append(result)
                other["done"] = False
                self._update_done(job)
            self.save()

    def upload(self, client, result_id, image):
        """Send one approved photo to the store. Safe to repeat after a failure."""
        with self.lock:
            job, result = self.result(result_id)
            if result["status"] == "uploaded":
                return
            if result["status"] != "approved":
                raise StoreError("Only approved photos can be uploaded.")
            if not image_type(image):
                raise StoreError("The photo couldn't be prepared for upload.")
            # Always on variants: the product page doesn't show photos of the product itself.
            variants = client.visible_variants(job["template_id"]) if result["target"] == "all" else job["variant_ids"]
            name = job["name"] + (" - " + job["look"] if job["look"] and result["target"] == "look" else "")
            for variant_id in variants:
                target = "variant-%d" % variant_id
                if target not in result["uploaded"]:
                    result["uploaded"][target] = client.add_product_image(
                        variant_id, name, image, "photo-studio:" + result["id"]
                    )
                    self.save()
            result["status"] = "uploaded"
            self._update_done(job)
            self.save()

    # -- main photo --------------------------------------------------------
    #
    # result["main"] maps each target to {"backup": file or None, "hash": text or None}.
    # The backup is saved before anything changes, and "hash" is set once the store
    # has the new main photo, so an interrupted change can be finished or undone.

    def set_main(self, client, result_id, image):
        """Make an uploaded photo the main photo, moving the old one to its place in the extras."""
        with self.lock:
            job, result = self.result(result_id)
            if result["status"] != "uploaded":
                raise StoreError("Upload this photo first.")
            if not image_type(image):
                raise StoreError("The photo couldn't be prepared for upload.")
            # Only this colour's sizes, even when the photo shows as an extra on every colour.
            targets = [t for t in ("variant-%d" % i for i in job["variant_ids"]) if t in result["uploaded"]]
            if not targets:
                raise StoreError("This photo isn't on any size of this colour.")
            # Some shop lists show the product's own photo instead, if it has one.
            template = "template-%d" % job["template_id"]
            if job["only_look"] and (template in result.get("main", {}) or client.main_photo(template)):
                targets.append(template)
            for other in job["results"]:
                if other is not result and other.get("main"):
                    self._restore_main(client, other)
            entries = result.setdefault("main", {})
            (self.photos / self._main_copy(result)).write_bytes(image)
            for target in targets:
                if target not in entries:
                    old = client.main_photo(target)
                    entries[target] = {"backup": self._save_backup(result, target, old), "hash": None}
                    self.save()
                entry = entries[target]
                if entry["hash"]:
                    continue
                if target in result["uploaded"]:
                    old = (self.photos / (entry["backup"] or job["source"])).read_bytes()
                    client.replace_extra_photo(result["uploaded"][target], old)
                client.set_main_photo(target, image)
                entry["hash"] = self._hash(client.main_photo(target))
                self.save()
            result["is_main"] = True
            self.save()

    def unset_main(self, client, result_id):
        """Put the old main photo back. Returns False if someone changed it in Odoo since."""
        with self.lock:
            _, result = self.result(result_id)
            return self._restore_main(client, result)

    def _restore_main(self, client, result):
        untouched = True
        photo = (self.photos / self._main_copy(result)).read_bytes() if result.get("main") else None
        for target, entry in list(result.get("main", {}).items()):
            backup = (self.photos / entry["backup"]).read_bytes() if entry["backup"] else None
            current = self._hash(client.main_photo(target))
            # No hash means the change was interrupted, so the old photo is always put back.
            if entry["hash"] and current not in (entry["hash"], self._hash(backup)):
                untouched = False  # a newer choice made in Odoo stays
            else:
                # The extra gets this photo back first, so it is never missing from the store.
                if target in result["uploaded"]:
                    client.replace_extra_photo(result["uploaded"][target], photo)
                client.set_main_photo(target, backup)
            del result["main"][target]
            self.save()
        result.pop("main", None)
        result["is_main"] = False
        self.save()
        return untouched

    @staticmethod
    def _main_copy(result):
        return "%s-main.jpg" % result["id"]

    def _save_backup(self, result, target, photo):
        if photo is None:
            return None
        name = "%s-main-before-%s.%s" % (result["id"], target, image_type(photo) or "img")
        (self.photos / name).write_bytes(photo)
        return name

    @staticmethod
    def _hash(photo):
        return hashlib.sha256(photo or b"").hexdigest()


class DownloadsWatcher:
    """Finds new Gemini photos in the Downloads folder.

    Compares file names with those seen before, because browsers don't agree on
    the date a downloaded file gets.
    """

    PATTERN = re.compile(r"gemini.*\.(png|jpe?g|webp)$", re.I)

    def __init__(self, folder):
        self.folder = Path(folder)
        self.blocked = False
        self.sizes = {}
        self.seen = set(self._names())

    def _names(self):
        try:
            names = [n for n in os.listdir(str(self.folder)) if self.PATTERN.search(n)]
            self.blocked = False
            return names
        except OSError:
            self.blocked = True
            return []

    def new_photos(self):
        """Yield (name, bytes) for files that have finished downloading."""
        for name in sorted(self._names()):
            if name in self.seen:
                continue
            path = self.folder / name
            try:
                size = path.stat().st_size
                if not size or self.sizes.get(name) != size:
                    self.sizes[name] = size
                    continue
                data = path.read_bytes()
            except OSError:
                continue
            self.seen.add(name)
            self.sizes.pop(name, None)
            yield name, data
