"""The only code that talks to Odoo.

Reads are limited to a fixed list of methods. Writes only touch photos: adding an
extra photo, changing one this app added, and replacing a main photo. The server
and database are fixed, so the live database can't be reached by a settings mistake.
"""
import base64
import http.client
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request

ODOO_URL = "https://staging.arafamall.com"
ODOO_DB = "staging"

READ_METHODS = {"search", "search_read", "search_count", "read", "fields_get"}
PAGE_SIZE = 20
PRODUCT_FIELDS = ["name", "public_categ_ids", "categ_id", "description_sale", "website_published"]
RETRY_WAITS = (2, 5, 10)  # seconds
MIN_SPEED = 10000  # bytes a second, measured over SPEED_WINDOW seconds
SPEED_WINDOW = 5
SLOW_TRIES = 12  # new connections to try before accepting a slow one


class OdooError(Exception):
    pass


class ConnectionDropped(OdooError):
    """The request didn't get through, so sending it again may work."""


class ConnectionSlow(ConnectionDropped):
    """The answer is only trickling in. A new connection is usually fast."""


def _read_answer(response, patient):
    """The whole answer. Gives up on a trickle, which a normal timeout never notices."""
    parts, received, since = [], 0, time.monotonic()
    while True:
        part = response.read1(65536)
        if not part:
            return b"".join(parts)
        parts.append(part)
        received += len(part)
        passed = time.monotonic() - since
        if passed >= SPEED_WINDOW:
            if not patient and received < MIN_SPEED * passed:
                raise ConnectionSlow("The connection to the store is very slow. Try again.")
            received, since = 0, time.monotonic()


def _ssl_context():
    # Python from python.org ships without certificates on macOS.
    context = ssl.create_default_context()
    if not context.cert_store_stats().get("x509_ca") and os.path.exists("/etc/ssl/cert.pem"):
        context.load_verify_locations("/etc/ssl/cert.pem")
    return context


def clean(text):
    """Drop the invisible direction marks that Odoo adds to size names."""
    text = re.sub("[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", text or "")
    return re.sub(r"\s+", " ", text).strip()


def is_size(attribute_name, value_name):
    return bool(
        re.search(r"\bsizes?\b|مقاس", attribute_name, re.I)
        or re.search(r"\d\s*[x×*]\s*\d|\bseater\b", value_name, re.I)
    )


class OdooClient:
    def __init__(self, login, key, url=ODOO_URL, db=ODOO_DB):
        self.url = url
        self.db = db
        self.login = login
        self.key = key
        self.uid = None
        self._context = _ssl_context()
        self._has_source_url = None

    # -- transport ---------------------------------------------------------

    def _rpc(self, service, method, args, timeout=60, patient=True):
        payload = {
            "jsonrpc": "2.0",
            "method": "call",
            "params": {"service": service, "method": method, "args": args},
            "id": 1,
        }
        request = urllib.request.Request(
            self.url + "/jsonrpc",
            data=json.dumps(payload).encode(),
            # Cloudflare rejects Python's default User-Agent.
            headers={"Content-Type": "application/json", "User-Agent": "PhotoStudio/1.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout, context=self._context) as response:
                answer = json.loads(_read_answer(response, patient))
        except urllib.error.HTTPError as error:
            raise ConnectionDropped("The store answered with error %s. Try again in a minute." % error.code)
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise ConnectionDropped("Couldn't reach the store: %s" % error)
        if "error" in answer:
            data = answer["error"].get("data") or {}
            # Odoo raises this when a large request is cut off on the way in.
            if data.get("name", "").endswith(("ClientDisconnected", "exceptions.BadRequest")):
                raise ConnectionDropped("The connection dropped while sending. Try again.")
            raise OdooError(data.get("message") or answer["error"].get("message") or "Unknown store error")
        return answer.get("result")

    def connect(self):
        self.uid = self._rpc("common", "authenticate", [self.db, self.login, self.key, {}])
        if not self.uid:
            raise OdooError("The store didn't accept this email and key.")
        return self.uid

    def _execute(self, model, method, args, kwargs=None, timeout=60, patient=True):
        kwargs = dict(kwargs or {})
        kwargs.setdefault("context", {"lang": "en_US"})
        return self._rpc(
            "object", "execute_kw", [self.db, self.uid, self.key, model, method, args, kwargs], timeout, patient
        )

    def _read(self, model, method, *args, **kwargs):
        if method not in READ_METHODS:
            raise OdooError("Blocked: %s is not a read" % method)
        waits, slow = list(RETRY_WAITS), 0
        while waits and slow < SLOW_TRIES:
            try:
                return self._execute(model, method, list(args), dict(kwargs), timeout=30, patient=False)
            except ConnectionSlow:
                slow += 1
            except ConnectionDropped:
                time.sleep(waits.pop(0))
        # The internet itself may be slow, so the last try takes as long as it needs.
        return self._execute(model, method, list(args), dict(kwargs))

    # -- reads -------------------------------------------------------------

    def filters(self):
        categories = self._read(
            "product.public.category", "search_read", [], fields=["display_name"], order="sequence, id"
        )
        tags = self._read("product.tag", "search_read", [], fields=["name"], order="name")
        return {
            "categories": [{"id": c["id"], "name": clean(c["display_name"])} for c in categories],
            "tags": [{"id": t["id"], "name": clean(t["name"])} for t in tags],
        }

    def products(self, search="", category=None, tag=None, missing=False, unpublished=False, page=0):
        domain = []
        if not unpublished:
            domain.append(("website_published", "=", True))
        if search:
            domain.append(("name", "ilike", search))
        if category:
            domain.append(("public_categ_ids", "child_of", int(category)))
        if tag:
            domain.append(("product_tag_ids", "in", [int(tag)]))
        if missing:
            domain += [
                ("product_template_image_ids", "=", False),
                "!",
                ("product_variant_ids.product_variant_image_ids", "!=", False),
            ]
        total = self._read("product.template", "search_count", domain)
        templates = self._read(
            "product.template",
            "search_read",
            domain,
            fields=PRODUCT_FIELDS,
            order="website_published desc, name, id",
            limit=PAGE_SIZE,
            offset=page * PAGE_SIZE,
        )
        return {"total": total, "page": page, "page_size": PAGE_SIZE, "products": self._with_looks(templates)}

    def _with_looks(self, templates):
        """Group each product's variants into looks: one per colour or design, whatever the size."""
        if not templates:
            return []
        template_ids = [t["id"] for t in templates]
        variants = self._read(
            "product.product",
            "search_read",
            [("product_tmpl_id", "in", template_ids), ("website_hidden", "=", False)],
            fields=["product_tmpl_id", "product_template_attribute_value_ids", "free_qty"],
            order="id",
        )
        variant_ids = [v["id"] for v in variants]
        with_photo = set(
            self._read(
                "product.product",
                "search",
                [("id", "in", variant_ids), ("image_variant_1920", "!=", False)],
            )
        )
        templates_with_photo = set(
            self._read(
                "product.template", "search", [("id", "in", template_ids), ("image_1920", "!=", False)]
            )
        )
        value_ids = sorted({i for v in variants for i in v["product_template_attribute_value_ids"]})
        values = {}
        if value_ids:
            for value in self._read(
                "product.template.attribute.value", "read", value_ids, fields=["name", "attribute_id"]
            ):
                values[value["id"]] = (clean(value["attribute_id"][1]), clean(value["name"]))
        category_ids = sorted({i for t in templates for i in t["public_categ_ids"]})
        categories = {}
        if category_ids:
            for category in self._read(
                "product.public.category", "read", category_ids, fields=["display_name"]
            ):
                categories[category["id"]] = clean(category["display_name"])
        extra_variant, extra_template = {}, {}
        for image in self._read(
            "product.image",
            "search_read",
            ["|", ("product_variant_id", "in", variant_ids), ("product_tmpl_id", "in", template_ids)],
            fields=["product_variant_id", "product_tmpl_id"],
        ):
            if image["product_variant_id"]:
                key = image["product_variant_id"][0]
                extra_variant[key] = extra_variant.get(key, 0) + 1
            elif image["product_tmpl_id"]:
                key = image["product_tmpl_id"][0]
                extra_template[key] = extra_template.get(key, 0) + 1

        result = []
        for template in templates:
            looks = {}
            for variant in variants:
                if variant["product_tmpl_id"][0] != template["id"]:
                    continue
                pairs = [values[i] for i in variant["product_template_attribute_value_ids"] if i in values]
                attributes = [p for p in pairs if not is_size(*p)]
                sizes = [p[1] for p in pairs if is_size(*p)]
                label = ", ".join(p[1] for p in attributes)
                look = looks.setdefault(
                    label, {"label": label, "attributes": attributes, "sizes": [], "variant_ids": [],
                            "photo": None, "extra_images": 0, "in_stock": False}
                )
                look["variant_ids"].append(variant["id"])
                look["in_stock"] = look["in_stock"] or variant["free_qty"] > 0
                look["sizes"] += [s for s in sizes if s not in look["sizes"]]
                look["extra_images"] = max(look["extra_images"], extra_variant.get(variant["id"], 0))
                if not look["photo"] and variant["id"] in with_photo:
                    look["photo"] = "variant-%d" % variant["id"]
            for look in looks.values():
                if not look["photo"] and template["id"] in templates_with_photo:
                    look["photo"] = "template-%d" % template["id"]
            result.append(
                {
                    "id": template["id"],
                    "name": clean(template["name"]),
                    "published": template["website_published"],
                    "categories": [categories[i] for i in template["public_categ_ids"] if i in categories],
                    "internal_category": clean(template["categ_id"][1]) if template["categ_id"] else "",
                    "description": clean(template["description_sale"] or ""),
                    "extra_images": extra_template.get(template["id"], 0),
                    "looks": list(looks.values()),
                }
            )
        return result

    def _read_photo(self, model, record_id, field):
        return self._read(model, "read", [record_id], fields=[field])

    def photo(self, ref, size):
        """Image bytes for a photo reference such as "variant-12" or "template-7"."""
        match = re.fullmatch(r"(variant|template)-(\d+)", ref)
        if not match or size not in (256, 1920):
            raise OdooError("Unknown photo")
        kind, record_id = match.group(1), int(match.group(2))
        model = "product.product" if kind == "variant" else "product.template"
        field = "image_%s%d" % ("variant_" if kind == "variant" else "", size)
        rows = self._read_photo(model, record_id, field)
        if not rows or not rows[0][field]:
            raise OdooError("This product has no photo")
        return base64.b64decode(rows[0][field])

    def uploaded_photos(self):
        """Every extra photo this app has added: {photo id: [{"id", "variant_id", "created"}]}."""
        rows = self._read(
            "product.image", "search_read",
            [("source_url", "=like", "photo-studio:%"), ("product_variant_id", "!=", False)],
            fields=["source_url", "product_variant_id", "create_date"], order="id",
        )
        photos = {}
        for row in rows:
            photos.setdefault(row["source_url"].split(":", 1)[1], []).append(
                {"id": row["id"], "variant_id": row["product_variant_id"][0], "created": row["create_date"]}
            )
        return photos

    def extra_photo(self, image_id):
        rows = self._read_photo("product.image", image_id, "image_1920")
        return base64.b64decode(rows[0]["image_1920"]) if rows and rows[0]["image_1920"] else None

    def product_of_variant(self, variant_id):
        """The product and the look that a variant belongs to, or None if it is hidden or gone."""
        rows = self._read(
            "product.product", "search_read", [("id", "=", variant_id)], fields=["product_tmpl_id"]
        )
        if not rows:
            return None
        templates = self._read(
            "product.template", "read", [rows[0]["product_tmpl_id"][0]], fields=PRODUCT_FIELDS
        )
        for product in self._with_looks(templates):
            for look in product["looks"]:
                if variant_id in look["variant_ids"]:
                    return product, look
        return None

    def visible_variants(self, template_id):
        return self._read(
            "product.product", "search",
            [("product_tmpl_id", "=", template_id), ("website_hidden", "=", False)], order="id",
        )

    def main_photo(self, target):
        """The target's own main photo, or None. Variants don't fall back to the product's photo."""
        model, record_id, field = self._main_photo_field(target)
        rows = self._read_photo(model, record_id, field)
        if not rows:
            raise OdooError("This product is no longer in the store.")
        return base64.b64decode(rows[0][field]) if rows[0][field] else None

    @staticmethod
    def _main_photo_field(target):
        kind, record_id = target.split("-")
        model, field = {
            "variant": ("product.product", "image_variant_1920"),
            "template": ("product.template", "image_1920"),
        }[kind]
        return model, int(record_id), field

    # -- the writes: extra photos and main photos, nothing else ------------

    @staticmethod
    def _with_retries(action):
        """For calls that are safe to repeat when the connection drops."""
        for wait in RETRY_WAITS:
            try:
                return action()
            except ConnectionDropped:
                time.sleep(wait)
        return action()

    def set_main_photo(self, target, image):
        """Replace the main photo, or clear it when `image` is None."""
        model, record_id, field = self._main_photo_field(target)
        values = {field: base64.b64encode(image).decode() if image else False}
        if model == "product.template":
            # The store fills in a missing company whenever a product is saved. Keep it as it is.
            row = self._read(model, "read", [record_id], fields=["company_id"])[0]
            values["company_id"] = row["company_id"][0] if row["company_id"] else False
        self._with_retries(lambda: self._execute(model, "write", [[record_id], values], timeout=180))

    def replace_extra_photo(self, image_id, image):
        """Change the picture in an extra photo that this app added."""
        ours = self._read("product.image", "search", [("id", "=", image_id), ("source_url", "=like", "photo-studio:%")])
        if not ours:
            raise OdooError("The extra photo was removed from the store, so nothing was changed.")
        values = {"image_1920": base64.b64encode(image).decode()}
        self._with_retries(lambda: self._execute("product.image", "write", [[image_id], values], timeout=180))

    def add_product_image(self, variant_id, name, image, source, sequence=10):
        """Add an extra photo to a variant and return its id. Lower sequences show first.

        `source` identifies the approved photo: if it is already on that variant
        (say, the connection dropped after the store saved it), the existing record
        is returned instead of a copy. That also makes it safe to try again.
        """
        def add():
            return self._add_product_image(variant_id, name, image, source, sequence)

        if self._has_source_url is None:
            self._has_source_url = "source_url" in self._read(
                "product.image", "fields_get", ["source_url"], attributes=["type"]
            )
        return self._with_retries(add) if self._has_source_url else add()

    def _add_product_image(self, variant_id, name, image, source, sequence):
        values = {
            "name": name, "image_1920": base64.b64encode(image).decode(),
            "product_variant_id": variant_id, "sequence": sequence,
        }
        if self._has_source_url:
            existing = self._read(
                "product.image", "search", [("source_url", "=", source), ("product_variant_id", "=", variant_id)]
            )
            if existing:
                return existing[0]
            values["source_url"] = source
        created = self._execute("product.image", "create", [values], timeout=180)
        return created[0] if isinstance(created, list) else created
