"""Makes photos with the Gemini API, keeps count of the cost and stops at a limit.

Request fields follow https://generativelanguage.googleapis.com/$discovery/rest?version=v1beta
and prices https://ai.google.dev/gemini-api/docs/pricing, both read on 2026-12-24.
"""
import base64
import binascii
import http.client
import json
import queue
import re
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid

from odoo_client import ssl_context

API_URL = "https://generativelanguage.googleapis.com/v1beta"
PHOTO_SIZE = "2K"
RATIOS = {"portrait": "3:4", "square": "1:1", "landscape": "3:2"}
AT_ONCE = 3
TIMEOUT = 300  # seconds
RETRY_WAITS = (5, 15)  # seconds, for when Google is busy
DEFAULT_LIMIT = 5.0

# "photo" is Google's price for one 2K photo. "extra" allows for the product photos,
# the prompt and the model's thinking. The other prices are per million tokens.
MODELS = {
    "gemini-nano-banana-3": {
        "label": "Nano Banana 3", "photo": 0.0504, "extra": 0.01, "input": 1.5, "text": 7.5, "image": 30.0,
    },
    "gemini-3-pro-image": {
        "label": "Nano Banana Pro", "photo": 0.134, "extra": 0.02, "input": 2.0, "text": 12.0, "image": 120.0,
    },
}
DEFAULT_MODEL = "gemini-nano-banana-3"

NO_PHOTO = {
    "SAFETY": "Google's safety filter stopped this photo. Change the prompt, or try again.",
    "RECITATION": "Gemini stopped because the photo was too close to an existing one. Try again.",
    "PROHIBITED": "Google doesn't allow this photo. Change the prompt, or use another product photo.",
}


class GeminiError(Exception):
    """`cost` is what the failed try may have cost. `stop` means the next photos would fail too."""

    def __init__(self, message, cost=0.0, stop=False):
        super().__init__(message)
        self.cost = cost
        self.stop = stop


def estimate(model):
    return MODELS[model]["photo"] + MODELS[model]["extra"]


def _cost(model, usage):
    prices = MODELS[model]
    images = sum(d.get("tokenCount", 0) for d in usage.get("candidatesTokensDetails") or [] if d.get("modality") == "IMAGE")
    text = max(0, usage.get("candidatesTokenCount", 0) - images) + usage.get("thoughtsTokenCount", 0)
    return (usage.get("promptTokenCount", 0) * prices["input"] + text * prices["text"] + images * prices["image"]) / 1e6


def _refusal(status, body):
    """A GeminiError in plain words for an error answer from Google."""
    try:
        answer = json.loads(body)
        error = (answer[0] if isinstance(answer, list) else answer)["error"]
        message = str(error.get("message", ""))
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        message = ""
    if "API key" in message or "API_KEY" in body or status in (401, 403):
        return GeminiError("Google didn't accept the Gemini key. Copy it again from Google AI Studio.", stop=True)
    if status == 402:
        return GeminiError("Your Gemini credit is used up. Add credit in Google AI Studio, then try again.", stop=True)
    if status == 429 and "free_tier" in body:
        return GeminiError("This Gemini key has no billing yet. Turn billing on in Google AI Studio.", stop=True)
    if status == 429:
        return GeminiError("Google's limit on photos was reached. Wait a while, then try again.", stop=True)
    if status >= 500:
        return GeminiError("Gemini is busy right now. Try again in a few minutes.")
    return GeminiError("Gemini refused this photo: %s" % (message[:300] or "error %s" % status))


class GeminiClient:
    def __init__(self, key, url=API_URL):
        self.key = key
        self.url = url
        self._context = ssl_context()

    def _send(self, path, payload=None, timeout=TIMEOUT):
        request = urllib.request.Request(
            self.url + path,
            data=None if payload is None else json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "x-goog-api-key": self.key, "User-Agent": "PhotoStudio/1.0"},
        )
        with urllib.request.urlopen(request, timeout=timeout, context=self._context) as response:
            return json.load(response)

    def check(self):
        """Ask for the model's details, which is free, to see that the key works."""
        try:
            self._send("/models/%s" % DEFAULT_MODEL, timeout=30)
        except urllib.error.HTTPError as error:
            raise _refusal(error.code, error.read().decode("utf-8", "replace"))
        except (OSError, ValueError, http.client.HTTPException):
            raise GeminiError("Couldn't reach Google. Check your internet and try again.")

    def make_photo(self, model, prompt, photos, shape):
        """One new photo, as (bytes, cost). `photos` are (bytes, MIME type) in the order the prompt names them."""
        parts = [
            {"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode()}} for data, mime in photos
        ]
        payload = {
            "contents": [{"role": "user", "parts": parts + [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["TEXT", "IMAGE"],
                "imageConfig": {"aspectRatio": RATIOS[shape], "imageSize": PHOTO_SIZE},
            },
        }
        for wait in RETRY_WAITS + (None,):
            try:
                answer = self._send("/models/%s:generateContent" % model, payload)
                break
            except urllib.error.HTTPError as error:
                # Google doesn't charge for these, so trying again is safe.
                refusal = _refusal(error.code, error.read().decode("utf-8", "replace"))
                if wait is None or error.code not in (429, 500, 503) or "billing" in str(refusal):
                    raise refusal
                time.sleep(wait)
            except (OSError, ValueError, http.client.HTTPException) as error:
                reason = getattr(error, "reason", error)
                if isinstance(reason, (socket.gaierror, ConnectionRefusedError)):
                    raise GeminiError("Couldn't reach Google. Check your internet and try again.")
                # The photo may have been made and charged, so this isn't tried again on its own.
                raise GeminiError(
                    "The connection to Gemini dropped, so this photo was lost. It may still have been charged.",
                    cost=estimate(model),
                )
        return self._photo_in(model, answer)

    @staticmethod
    def _photo_in(model, answer):
        usage = answer.get("usageMetadata")
        candidate = (answer.get("candidates") or [{}])[0]
        parts = (candidate.get("content") or {}).get("parts") or []
        images = [p["inlineData"]["data"] for p in parts if p.get("inlineData") and not p.get("thought")]
        if images:
            try:
                return base64.b64decode(images[-1]), _cost(model, usage) if usage else estimate(model)
            except (binascii.Error, ValueError):
                raise GeminiError("Gemini sent a photo that can't be opened. Try again.", estimate(model))
        reason = str((answer.get("promptFeedback") or {}).get("blockReason") or candidate.get("finishReason") or "")
        said = " ".join(p["text"] for p in parts if p.get("text") and not p.get("thought")).strip()
        message = next((text for word, text in NO_PHOTO.items() if word in reason), None)
        if not message:
            message = "Gemini answered without a photo. " + ('It said: "%s"' % said[:200] if said else "Try again.")
        raise GeminiError(message, _cost(model, usage or {}))


class Spending:
    """What was spent each month and the most that may be spent, kept in a small file."""

    def __init__(self, file, write):
        self.file, self._write = file, write
        self.lock = threading.RLock()
        try:
            data = json.loads(file.read_text("utf-8"))
        except (OSError, ValueError):
            data = {}
        self.limit = float(data.get("limit", DEFAULT_LIMIT))
        self.model = data.get("model") if data.get("model") in MODELS else DEFAULT_MODEL
        self.months = dict(data.get("months") or {})

    def save(self):
        self._write(self.file, {"limit": self.limit, "model": self.model, "months": self.months})

    @property
    def spent(self):
        return self.months.get(time.strftime("%Y-%m"), 0.0)

    def add(self, amount):
        with self.lock:
            self.months[time.strftime("%Y-%m")] = round(max(0.0, self.spent + amount), 6)
            self.save()

    def set(self, limit=None, model=None):
        with self.lock:
            if limit is not None:
                limit = float(limit)
                if not 0 <= limit <= 1000:
                    raise GeminiError("Choose a monthly limit between $0 and $1,000.")
                self.limit = limit
            if model is not None:
                if model not in MODELS:
                    raise GeminiError("Unknown Gemini model.")
                self.model = model
            self.save()


class PhotoMaker:
    """Makes photos in the background, a few at a time, and hands each one to `deliver`."""

    def __init__(self, spending, deliver):
        self.spending = spending
        self.deliver = deliver  # called with (task, photo bytes)
        self.client = None
        self.tasks = []
        self.lock = threading.RLock()
        self._queue = queue.Queue()
        self._workers = 0

    def state(self):
        with self.lock:
            return {
                "ready": bool(self.client),
                "model": self.spending.model,
                "models": {k: {"label": m["label"], "price": round(estimate(k), 4)} for k, m in MODELS.items()},
                "limit": self.spending.limit,
                "spent": round(self.spending.spent, 4),
                "waiting_cost": round(self._waiting_cost(), 4),
                "tasks": [{k: t[k] for k in ("id", "job", "shot", "shot_name", "status", "error")} for t in self.tasks],
            }

    def _waiting_cost(self):
        return sum(estimate(t["model"]) for t in self.tasks if t["status"] == "waiting")

    def add(self, requests):
        """Queue photos. Each request has job, shot, shot_name, model, prompt, photos and shape."""
        with self.lock:
            if not self.client:
                raise GeminiError("Connect Gemini first.")
            cost = sum(estimate(r["model"]) for r in requests)
            left = self.spending.limit - self.spending.spent - self._waiting_cost()
            if cost > left + 1e-9:
                raise GeminiError(
                    "This could cost about $%.2f, and $%.2f of your $%.2f limit for this month is left. "
                    "You can change the limit in Gemini settings." % (cost, max(0, left), self.spending.limit)
                )
            for request in requests:
                # A new try replaces the note about the earlier one that failed.
                self.tasks = [
                    t for t in self.tasks
                    if not (t["status"] == "failed" and (t["job"], t["shot"]) == (request["job"], request["shot"]))
                ]
                task = dict(request, id=uuid.uuid4().hex[:12], status="waiting", error=None)
                self.tasks.append(task)
                self._queue.put(task)
            while self._workers < AT_ONCE:
                self._workers += 1
                threading.Thread(target=self._work, daemon=True).start()

    def forget(self, job_id=None, task_id=None):
        """Drop photos that haven't started, and notes about failed ones."""
        with self.lock:
            for task in self.tasks:
                if job_id and task["job"] == job_id:
                    task["dropped"] = True  # one that is being made has nowhere to go any more
            self.tasks = [
                t for t in self.tasks
                if t["status"] == "making" or (job_id and t["job"] != job_id) or (task_id and t["id"] != task_id)
            ]

    def _work(self):
        while True:
            task = self._queue.get()
            with self.lock:
                if task not in self.tasks or task["status"] != "waiting":
                    continue
                task["status"] = "making"
                client, expected = self.client, estimate(task["model"])
                # Counted before it starts, so closing the app halfway can't hide a cost.
                self.spending.add(expected)
            try:
                if not client:
                    raise GeminiError("Connect Gemini first.", stop=True)
                photo, cost = client.make_photo(task["model"], task["prompt"], task["photos"], task["shape"])
                self.spending.add(cost - expected)
                if not task.get("dropped"):
                    self.deliver(task, photo)
                with self.lock:
                    self.tasks.remove(task)
            except GeminiError as error:
                self.spending.add(error.cost - expected)
                self._failed(task, str(error), error.stop)
            except Exception as error:  # keep the worker going, whatever went wrong with one photo
                self._failed(task, "This photo couldn't be saved: %s" % error, False)

    def _failed(self, task, message, stop):
        with self.lock:
            if task.get("dropped"):
                self.tasks.remove(task)
            for other in self.tasks:
                if other is task or (stop and other["status"] == "waiting"):
                    other.update(status="failed", error=message)


def clean_key(text):
    """The key as typed, without spaces around it."""
    key = (text or "").strip()
    if not re.fullmatch(r"[\x21-\x7e]{20,200}", key):
        raise GeminiError("That doesn't look like a Gemini key. Copy it again from Google AI Studio.")
    return key
