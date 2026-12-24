import base64
import json
import stat
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gemini
import prompts
from app import App, key_from_docx, make_handler
from gemini import GeminiClient, GeminiError, PhotoMaker, Spending
import odoo_client
from odoo_client import ConnectionDropped, OdooClient, OdooError
from store import DownloadsWatcher, Store, StoreError, write_json

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)
NEW, OLD, OTHER = PNG + b"new", PNG + b"old", PNG + b"other"


class FakeRpc(OdooClient):
    """The real client with Odoo's answers replaced."""

    def __init__(self, login="a", key="b", rows=None):
        super().__init__(login, key)
        self.uid = 1
        self.rows = rows or {}
        self.created = []
        self.fail_after = None
        self.main = {}
        self.main_fails = 0

    def visible_variants(self, template_id):
        return [7, 8, 9]

    def main_photo(self, target):
        return self.main.get(target)

    def set_main_photo(self, target, image):
        if self.main_fails:
            self.main_fails -= 1
            raise OdooError("connection lost")
        self.main[target] = image

    def replace_extra_photo(self, image_id, image):
        self.created[image_id - 101][1]["image_1920"] = base64.b64encode(image).decode()

    def _rpc(self, service, method, args, timeout=60, patient=True):
        if service == "common":
            return 1 if args[2] == "k" * 40 else False
        model, name, params = args[3], args[4], args[5]
        if name == "create":
            if self.fail_after is not None and len(self.created) >= self.fail_after:
                raise OdooError("connection lost")
            self.created.append((model, params[0]))
            return 100 + len(self.created)
        if name == "fields_get":
            return {"source_url": {}}
        if model == "product.image" and name == "search":
            wanted = {leaf[0]: leaf[2] for leaf in params[0]}
            return [101 + i for i, (_, v) in enumerate(self.created) if all(v.get(k) == x for k, x in wanted.items())]
        return self.rows.get((model, name), [])


def product(name="Palace Chenille", categories=("Home Fabrics / Upholstery",), looks=1, description=""):
    return {
        "id": 5, "name": name, "categories": list(categories), "internal_category": "All",
        "description": description, "looks": [None] * looks,
    }


def look(label="", attributes=(), sizes=(), variants=(7,)):
    return {"label": label, "attributes": list(attributes), "sizes": list(sizes), "variant_ids": list(variants)}


class PromptTests(unittest.TestCase):
    def facts(self, item, item_look):
        return prompts.facts_for(item, item_look)

    def test_shade_numbers_are_not_described_as_colours(self):
        facts = self.facts(product(), look("7", [("Palace Colors", "7")]))
        self.assertEqual((facts["kind"], facts["material"], facts["colour"]), ("fabric", "chenille", ""))
        text = prompts.build_prompt(prompts.DEFAULT_TEMPLATES, "Palace Chenille", "7", facts, {"room": "living"})
        self.assertIn("Match the colour to its photo exactly", text)
        self.assertNotIn("Chenille, 7", text)
        self.assertNotIn("{", text)

    def test_facts_from_real_products(self):
        cases = [
            ("Matte Ceramic Soap/Lotion Dispenser 19.5cm Cool Grey", "Linens & Decor / Bath", "bath", "ceramic", "cool grey"),
            ("HF Printed Linen Table Cloth", "Linens & Decor / Table Cloths", "tablecloth", "linen", ""),
            ("Double Bed Warm Duvet Insert", "Linens & Decor / Bed", "bedding", "", ""),
            ("Glass Fridge Food Container", "Cook & Dine / Cook", "cook", "glass", ""),
            ("Layal City Glass Jug", "Cook & Dine / Dine", "dine", "glass", ""),
            ("Double Wall Glass Vacuum Thermos Jug Navy", "Cook & Dine / Drink", "drink", "glass", "navy"),
            ("Solare", "Carpets & Rugs / Machine-Made", "carpet", "", ""),
            ("Tabriz", "Carpets & Rugs / Handmade Carpets", "carpet", "", ""),
        ]
        for name, category, *expected in cases:
            facts = self.facts(product(name, [category]), look())
            self.assertEqual([facts["kind"], facts["material"], facts["colour"]], expected, name)

    def test_size_in_metres(self):
        facts = self.facts(product("Solare", ["Carpets & Rugs"]), look(sizes=["1.6 x 2.2"]))
        self.assertIn("1.6 by 2.2 metres", prompts.build_prompt(prompts.DEFAULT_TEMPLATES, "Solare", "", facts, {"room": "living"}))

    def test_every_default_template_builds_every_shot(self):
        self.assertTrue(prompts.valid_templates(prompts.DEFAULT_TEMPLATES))
        for kind in prompts.KIND_LABELS:
            facts = {"kind": kind, "material": "", "colour": "", "design": "", "size": ""}
            text = prompts.build_prompt(prompts.DEFAULT_TEMPLATES, "X", "", facts, {"room": prompts.KIND_ROOMS[kind][0]})
            self.assertIn("Create 3 separate", text)
            for number, name in enumerate(prompts.SHOTS):
                self.assertIn("Image %d. %s:" % (number + 1, name), text)
                one = prompts.build_prompt(prompts.DEFAULT_TEMPLATES, "X", "", facts, {"room": prompts.KIND_ROOMS[kind][-1]}, number, "square")
                self.assertIn("The shot. %s:" % name, one)
                self.assertIn("square, 1:1", one)
                self.assertIn("neutral white balance", one)
                self.assertEqual("Setting\n" in one, number > 0)  # the main photo is always plain

    def test_every_option_has_its_own_short_name(self):
        for kind in ["scene", *prompts.KIND_LABELS]:
            for room in prompts.KIND_ROOMS.get(kind, prompts.ROOM_LABELS):
                for part, lines in prompts.options_for(prompts.DEFAULT_TEMPLATES, kind, room).items():
                    names = [prompts.option_name(line) for line in lines]
                    self.assertEqual(len(set(names)), len(names), (kind, room, part))
                    self.assertTrue(all(len(n) < 32 and ": " in line for n, line in zip(names, lines)), names)
        for lines in prompts.DEFAULT_TEMPLATES["rooms"].values():
            self.assertEqual(len(lines), 6)
            # These are often the product, so a setting must not bring its own.
            self.assertNotRegex(" ".join(lines).lower(), r"\b(carpet|rug|curtain|sofa)s?\b")

    def test_a_measured_colour_is_named_and_the_choices_are_used(self):
        facts = {"kind": "fabric", "material": "linen", "colour": "", "design": "", "size": "", "tone": "#acacaa"}
        mix = {"room": "dining", "setting": "Courtyard view", "light": "Overcast", "place": "Window bench",
               "angle": "Straight-on", "detail": "Fold of fabric"}
        text = prompts.build_prompt(prompts.DEFAULT_TEMPLATES, "Arora Linen", "14", facts, mix)
        for words in ("#acacaa", "planted courtyard", "diffused daylight", "built-in bench", "symmetrical view", "loose fold"):
            self.assertIn(words, text)

    def test_several_products_get_a_place_each_and_a_room_that_fits(self):
        def item(kind):
            return {"name": kind, "look": "", "facts": {"kind": kind, "material": "", "colour": "", "design": "", "size": ""}}

        text = prompts.build_scene_prompt(prompts.DEFAULT_TEMPLATES, [item("carpet"), item("fabric"), item("fabric")], {"room": "living"})
        self.assertIn("in a living room", text)
        self.assertIn("Photo 2: fabric (upholstery fabric).", text)
        self.assertIn("covering the sofa", text)
        self.assertIn("covering an armchair", text)
        text = prompts.build_scene_prompt(prompts.DEFAULT_TEMPLATES, [item("bedding"), item("fabric")], {"room": "bedroom"})
        self.assertIn("covering the headboard", text)
        self.assertNotIn("sofa completely", text)
        for kinds, room in [
            (["bedding", "carpet"], "bedroom"), (["bath", "bedding"], "bed_bath"), (["dine", "tablecloth"], "dining"),
            (["cook", "drink"], "kitchen"), (["fabric", "dine"], "living_dining"), (["bedding", "cook"], "home"),
        ]:
            self.assertEqual(prompts.room_type(kinds), room)
        for kinds, rooms in [
            (["carpet", "fabric"], ["living", "bedroom", "dining"]), (["carpet", "bedding"], ["bedroom"]),
            (["fabric", "dine"], ["dining"]), (["bath", "bedding"], ["bedroom"]), (["bedding", "cook"], ["living"]),
        ]:
            self.assertEqual(prompts.rooms_for(kinds), rooms)
        text = prompts.build_scene_prompt(prompts.DEFAULT_TEMPLATES, [item("bath"), item("bedding")], {"room": "bedroom"})
        self.assertIn("opens onto its bathroom", text)


class OdooTests(unittest.TestCase):
    def test_only_reads_and_one_write(self):
        with self.assertRaises(OdooError):
            FakeRpc()._read("product.template", "write", [1], {})

    def test_reading_a_photo_survives_a_dropped_connection(self):
        waits, odoo_client.RETRY_WAITS = odoo_client.RETRY_WAITS, (0,)
        self.addCleanup(setattr, odoo_client, "RETRY_WAITS", waits)
        client = OdooClient("a", "b")
        answers = [ConnectionDropped("dropped"), [{"image_variant_1920": base64.b64encode(PNG).decode()}]]

        def rpc(*args):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        client._rpc = rpc
        self.assertEqual(client.main_photo("variant-7"), PNG)

    def test_a_trickling_download_is_tried_again_on_a_new_connection(self):
        for name, value in (("SPEED_WINDOW", 0.2), ("SLOW_TRIES", 4)):
            self.addCleanup(setattr, odoo_client, name, getattr(odoo_client, name))
            setattr(odoo_client, name, value)
        answer = json.dumps({"result": [{"image_1920": base64.b64encode(PNG).decode()}], "pad": "x" * 500}).encode()
        asked = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                asked.append(1)
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                try:
                    if len(asked) in slow_requests:
                        for i in range(0, len(answer), 20):
                            self.wfile.write(answer[i:i + 20])
                            time.sleep(0.03)
                    else:
                        self.wfile.write(answer)
                except OSError:
                    pass  # the app gave up on this connection

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = OdooClient("a", "b", url="http://127.0.0.1:%d" % server.server_address[1])
        slow_requests = {1, 2, 3, 4}
        self.assertEqual(client.extra_photo(5), PNG)
        self.assertEqual(len(asked), 5)
        # When every connection is slow, the last try waits until it is done.
        asked.clear()
        slow_requests = {1, 2, 3, 4, 5}
        self.assertEqual(client.extra_photo(5), PNG)
        self.assertEqual(len(asked), 5)

    def test_looks_group_sizes_of_one_colour(self):
        rows = {
            ("product.product", "search_read"): [
                {"id": 1, "product_tmpl_id": [5, "x"], "product_template_attribute_value_ids": [10, 20], "free_qty": 0},
                {"id": 2, "product_tmpl_id": [5, "x"], "product_template_attribute_value_ids": [10, 21], "free_qty": 2},
                {"id": 3, "product_tmpl_id": [5, "x"], "product_template_attribute_value_ids": [11, 20], "free_qty": 0},
            ],
            ("product.product", "search"): [2],
            ("product.template.attribute.value", "read"): [
                {"id": 10, "name": "Paisley", "attribute_id": [1, "Design"]},
                {"id": 11, "name": "Floral", "attribute_id": [1, "Design"]},
                {"id": 20, "name": "\u202a1.6 x 2.2\u202c", "attribute_id": [2, "Carpet Sizes"]},
                {"id": 21, "name": "10 Seater", "attribute_id": [3, "TC Size"]},
            ],
            ("product.image", "search_read"): [{"product_variant_id": [1, "x"], "product_tmpl_id": False}],
        }
        template = {"id": 5, "name": "Cloth", "public_categ_ids": [], "categ_id": [1, "All"],
                    "description_sale": False, "website_published": True}
        looks = FakeRpc(rows=rows)._with_looks([template])[0]["looks"]
        self.assertEqual([(l["label"], l["variant_ids"], l["photo"]) for l in looks],
                         [("Paisley", [1, 2], "variant-2"), ("Floral", [3], None)])
        self.assertEqual(looks[0]["sizes"], ["1.6 x 2.2", "10 Seater"])
        self.assertEqual(looks[0]["extra_images"], 1)
        self.assertEqual([l["in_stock"] for l in looks], [True, False])


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = Store(self.folder.name)

    def result(self, looks=2, variants=(7, 8)):
        job = self.store.add_job(product(looks=looks), look("7", [("Colors", "7")], variants=variants), PNG)
        return job, self.store.add_result(job["id"], PNG, "test")

    def test_only_approved_photos_upload(self):
        _, result_id = self.result()
        client = FakeRpc()
        with self.assertRaises(StoreError):
            self.store.upload(client, result_id, PNG)
        self.assertEqual(client.created, [])

    def test_upload_goes_to_every_size_of_the_colour(self):
        _, result_id = self.result()
        self.store.update_result(result_id, {"status": "approved"})
        client = FakeRpc()
        self.store.upload(client, result_id, PNG)
        self.assertEqual([m for m, _ in client.created], ["product.image"] * 2)
        self.assertEqual([v["product_variant_id"] for _, v in client.created], [7, 8])
        self.assertNotIn("product_tmpl_id", client.created[0][1])
        self.store.upload(client, result_id, PNG)  # a second click changes nothing
        self.assertEqual(len(client.created), 2)

    def test_finished_products_leave_the_list_until_reopened(self):
        job, first = self.result()
        second = self.store.add_result(job["id"], PNG, "test")
        self.store.update_result(first, {"status": "approved"})
        self.store.upload(FakeRpc(), first, PNG)
        self.assertFalse(job["done"])  # the second photo still needs a review
        self.store.update_result(second, {"status": "rejected"})
        self.assertTrue(job["done"])
        self.store.add_job(product(looks=2), look("7"), PNG)
        self.assertFalse(job["done"])

    def test_dropped_connections_are_retried_without_copies(self):
        waits, odoo_client.RETRY_WAITS = odoo_client.RETRY_WAITS, (0, 0)
        self.addCleanup(setattr, odoo_client, "RETRY_WAITS", waits)
        client = FakeRpc()
        real, drops = client._rpc, []

        def flaky(service, method, args, timeout=60, patient=True):
            if args[4:5] == ["create"] and len(drops) < 2:
                drops.append(1)
                if len(drops) == 2:
                    real(service, method, args)  # saved, but the answer was lost
                raise ConnectionDropped("dropped")
            return real(service, method, args)

        client._rpc = flaky
        self.assertEqual(client.add_product_image(7, "x", PNG, "photo-studio:1"), 101)
        self.assertEqual(len(client.created), 1)

    def test_retry_after_a_failure_makes_no_copies(self):
        _, result_id = self.result()
        self.store.update_result(result_id, {"status": "approved"})
        client = FakeRpc()
        client.fail_after = 1
        with self.assertRaises(OdooError):
            self.store.upload(client, result_id, PNG)
        client.fail_after = None
        self.store.result(result_id)[1]["uploaded"].clear()  # the answer never reached us
        self.store.upload(client, result_id, PNG)
        self.assertEqual([v["product_variant_id"] for _, v in client.created], [7, 8])

    def test_every_colour_means_every_variant(self):
        # Photos on the product itself don't show on this store's product page.
        _, result_id = self.result(looks=1, variants=(7,))
        self.store.update_result(result_id, {"status": "approved"})
        client = FakeRpc()
        self.store.upload(client, result_id, PNG)
        self.assertEqual([v["product_variant_id"] for _, v in client.created], [7, 8, 9])

    def test_photos_put_on_the_product_by_an_earlier_version_are_sent_again(self):
        job, result_id = self.result()
        self.store.result(result_id)[1].update(status="uploaded", uploaded={"template-5": 90})
        job["done"] = True
        self.store.save()
        again = Store(self.folder.name).jobs[0]
        self.assertEqual((again["results"][0]["status"], again["results"][0]["uploaded"], again["done"]), ("approved", {}, False))

    def uploaded(self, client, **options):
        job, result_id = self.result(**options)
        self.store.update_result(result_id, {"status": "approved"})
        self.store.upload(client, result_id, NEW)
        return job, result_id

    def extras(self, client):
        return [base64.b64decode(v["image_1920"]) for _, v in client.created]

    def test_main_photo_swaps_with_the_extra_and_back(self):
        client = FakeRpc()
        client.main = {"variant-7": OLD, "variant-8": OLD, "variant-9": OTHER}
        _, result_id = self.uploaded(client)
        self.store.set_main(client, result_id, NEW)
        self.assertEqual(client.main, {"variant-7": NEW, "variant-8": NEW, "variant-9": OTHER})
        self.assertEqual(self.extras(client), [OLD, OLD])
        self.assertTrue(self.store.unset_main(client, result_id))
        self.assertEqual(client.main, {"variant-7": OLD, "variant-8": OLD, "variant-9": OTHER})
        self.assertEqual(self.extras(client), [NEW, NEW])

    def test_main_photo_interrupted_halfway_never_loses_the_old_one(self):
        client = FakeRpc()
        client.main = {"variant-7": OLD, "variant-8": OLD}
        _, result_id = self.uploaded(client)
        client.main_fails = 1
        with self.assertRaises(OdooError):
            self.store.set_main(client, result_id, NEW)
        client.main["variant-7"] = NEW  # the store saved it, but the answer was lost
        self.store.set_main(client, result_id, NEW)
        self.assertEqual(self.extras(client), [OLD, OLD])
        self.store.unset_main(client, result_id)
        self.assertEqual(client.main, {"variant-7": OLD, "variant-8": OLD})

    def test_a_second_main_photo_keeps_the_original(self):
        client = FakeRpc()
        client.main = {"variant-7": OLD, "variant-8": OLD}
        job, first = self.uploaded(client)
        self.store.set_main(client, first, NEW)
        second = self.store.add_result(job["id"], PNG, "test")
        self.store.update_result(second, {"status": "approved"})
        self.store.upload(client, second, OTHER)
        self.store.set_main(client, second, OTHER)
        self.assertEqual(client.main, {"variant-7": OTHER, "variant-8": OTHER})
        self.assertEqual(self.extras(client), [NEW, NEW, OLD, OLD])
        self.assertFalse(self.store.result(first)[1]["is_main"])

    def test_a_main_photo_changed_in_odoo_is_left_alone(self):
        client = FakeRpc()
        client.main = {"variant-7": OLD, "variant-8": OLD}
        _, result_id = self.uploaded(client)
        self.store.set_main(client, result_id, NEW)
        client.main["variant-7"] = OTHER
        self.assertFalse(self.store.unset_main(client, result_id))
        self.assertEqual(client.main, {"variant-7": OTHER, "variant-8": OLD})

    def test_new_photos_are_named_after_the_shots_in_order(self):
        job, first = self.result()
        ids = [first] + [self.store.add_result(job["id"], PNG, "test") for _ in range(3)]
        self.assertEqual(
            [self.store.result(i)[1]["shot"] for i in ids], ["Main photo", "Room view", "Close-up", None]
        )
        self.store.update_job(job["id"], {"shot": 2})
        self.assertEqual(self.store.result(self.store.add_result(job["id"], PNG, "test"))[1]["shot"], "Close-up")

    def test_shuffle_stays_in_the_room_and_keeps_what_is_locked(self):
        job, _ = self.result()
        store, room = self.store, job["mix"]["room"]
        store.update_job(job["id"], {"mix": {"angle": "Straight-on"}})
        self.assertEqual(job["locks"], ["angle"])
        seen = [job["mix"]["setting"]]
        for _ in range(12):
            store.update_job(job["id"], {"shuffle": True})
            self.assertEqual((job["mix"]["room"], job["mix"]["angle"]), (room, "Straight-on"))
            self.assertNotIn(job["mix"]["setting"], seen[-3:])
            seen.append(job["mix"]["setting"])
        self.assertEqual(len(set(seen)), 6)
        store.update_job(job["id"], {"locks": []})
        self.assertEqual(job["locks"], [])

    def test_a_new_room_brings_its_own_settings(self):
        job, _ = self.result()
        self.store.update_job(job["id"], {"mix": {"setting": "Garden villa"}})
        self.store.update_job(job["id"], {"mix": {"light": "Midday"}})
        self.store.update_job(job["id"], {"mix": {"room": "dining"}})
        names = [prompts.option_name(line) for line in prompts.DEFAULT_TEMPLATES["rooms"]["dining"]]
        self.assertIn(job["mix"]["setting"], names)
        self.assertEqual((job["mix"]["light"], job["locks"]), ("Midday", ["light"]))
        self.assertIn("A dining room:", job["prompt"])
        for bad in ({"room": "bathroom"}, {"setting": "Garden villa"}):
            with self.assertRaises(StoreError):
                self.store.update_job(job["id"], {"mix": bad})

    def test_products_added_together_get_different_settings(self):
        jobs = [self.store.add_job(product(), look(str(i)), PNG) for i in range(5)]
        self.assertEqual(len({j["mix"]["setting"] for j in jobs}), 5)

    def test_measured_colour_follows_the_crop(self):
        job, _ = self.result()
        self.store.update_job(job["id"], {"item": 0, "tone": "#acacaa"})
        self.assertIn("#acacaa", job["prompt"])
        self.store.update_job(job["id"], {"crop_left": False})
        self.assertNotIn("tone", job["facts"])
        with self.assertRaises(StoreError):
            self.store.update_job(job["id"], {"item": 0, "tone": "red"})

    def test_a_setting_removed_from_the_templates_is_replaced(self):
        job, _ = self.result()
        self.store.update_job(job["id"], {"mix": {"setting": "Garden villa"}})
        data = json.loads(json.dumps(prompts.DEFAULT_TEMPLATES))
        data["rooms"]["living"] = ["My flat: my own words"]
        self.store.set_templates(data)
        self.assertEqual(job["mix"]["setting"], "My flat")
        self.assertIn("my own words", job["prompt"])
        data["rooms"]["living"] = []
        with self.assertRaises(StoreError):
            self.store.set_templates(data)

    def test_shots_keep_their_order_in_the_store_and_only_one_is_main(self):
        job, first = self.result(variants=(7,))
        second = self.store.add_result(job["id"], PNG, "test")
        client = FakeRpc()
        for result_id in (second, first):
            self.store.update_result(result_id, {"status": "approved", "main_wanted": True})
            self.store.upload(client, result_id, PNG)
        self.assertEqual([v["sequence"] for _, v in client.created], [12, 11])
        self.assertEqual([r["main_wanted"] for r in job["results"]], [True, False])

    def scene(self):
        entries = [
            (product("Vintage", ["Carpets"], 2), look("9133", variants=(7, 8)), PNG),
            (product("Arora Linen", looks=2), look("7", variants=(9,)), PNG),
        ]
        job = self.store.add_scene(entries)
        return job, self.store.add_result(job["id"], PNG, "test")

    def test_combined_photo_goes_only_on_the_chosen_products(self):
        job, result_id = self.scene()
        client = FakeRpc()
        with self.assertRaises(StoreError):
            self.store.upload_scene(client, result_id, PNG, [0])
        self.store.update_result(result_id, {"status": "approved"})
        self.assertTrue(job["done"])
        self.store.upload_scene(client, result_id, PNG, [0])
        self.assertEqual([v["product_variant_id"] for _, v in client.created], [7, 8])
        self.store.upload_scene(client, result_id, PNG, [0, 1])
        self.assertEqual([v["product_variant_id"] for _, v in client.created], [7, 8, 9])
        self.assertEqual(client.created[2][1]["name"], "Arora Linen - 7")
        with self.assertRaises(StoreError):
            self.store.set_main(client, result_id, PNG)

    def test_combined_photo_markers_and_limits(self):
        job, result_id = self.scene()
        self.store.update_result(result_id, {"spots": {"0": [10.4, 80], "1": [50, 50]}})
        self.assertEqual(self.store.result(result_id)[1]["spots"], {"0": [10, 80], "1": [50, 50]})
        for bad in ({"2": [1, 1]}, {"0": [101, 5]}):
            with self.assertRaises(StoreError):
                self.store.update_result(result_id, {"spots": bad})
        with self.assertRaises(StoreError):
            self.store.add_scene([(product(), look("7"), PNG)])
        self.store.remove_job(job["id"])
        self.assertEqual(list(self.store.photos.iterdir()), [])

    def test_work_from_the_previous_version_opens(self):
        job, _ = self.result()
        for key in ("shape", "shot", "mix", "locks"):
            del job[key]
        job["results"][0]["shot"] = "Hero"
        job["facts"]["kind"] = "carpet_printed"
        self.store.save()
        (self.store.folder / "prompt-templates.json").write_text('{"rules": "mine", "kinds": {}}')
        again = Store(self.folder.name)
        self.assertEqual((again.jobs[0]["facts"]["kind"], again.jobs[0]["shape"]), ("carpet", "portrait"))
        self.assertIn("Create 3 separate", again.jobs[0]["prompt"])
        self.assertEqual(again.jobs[0]["results"][0]["shot"], "Main photo")
        self.assertIn("mine", (again.folder / "prompt-templates-old.json").read_text())
        (self.store.folder / "prompt-templates.json").write_text('{"rules": "newer", "kinds": {}}')
        Store(self.folder.name)
        self.assertIn("mine", (again.folder / "prompt-templates-old.json").read_text())
        self.assertIn("newer", (again.folder / "prompt-templates-old-2.json").read_text())

    def test_copies_to_drag_stay_in_their_folder(self):
        job, _ = self.result()
        path = self.store.save_copy(job["id"], "products", "../../Carpet · A/B", PNG)
        self.assertEqual(path.parent.parent, self.store.folder / "to-drag")
        with self.assertRaises(StoreError):
            self.store.save_copy(job["id"], "../x", "a", PNG)

    def test_removing_a_product_keeps_its_uploaded_photos_listed(self):
        job, first = self.uploaded(FakeRpc())
        second = self.store.add_result(job["id"], PNG, "test")
        unused = self.store.photos / self.store.result(second)[1]["file"]
        self.store.remove_job(job["id"])
        self.assertEqual([r["id"] for r in self.store.jobs[0]["results"]], [first])
        self.assertTrue(self.store.jobs[0]["done"])
        self.assertFalse(unused.exists())

    def test_removing_an_unused_product_deletes_it(self):
        job, _ = self.result()
        self.store.remove_job(job["id"])
        self.assertEqual((self.store.jobs, list(self.store.photos.iterdir())), ([], []))

    def test_photos_missing_from_the_list_come_back_once(self):
        args = (product(looks=2), look("7", variants=(7, 8)), PNG, "abc", PNG, {"variant-7": 1, "variant-8": 2}, 5.0)
        self.assertTrue(self.store.restore_result(*args))
        self.assertFalse(self.store.restore_result(*args))
        job = self.store.jobs[0]
        self.assertTrue(job["done"])
        self.assertEqual([(r["id"], r["status"], r["target"]) for r in job["results"]], [("abc", "uploaded", "look")])

    def test_main_photo_needs_an_upload_first(self):
        _, result_id = self.result()
        with self.assertRaises(StoreError):
            self.store.set_main(FakeRpc(), result_id, NEW)

    def test_work_survives_a_restart_and_edits_survive_templates(self):
        job, _ = self.result()
        self.store.update_job(job["id"], {"prompt": "mine"})
        self.store.set_templates(json.loads(json.dumps(prompts.DEFAULT_TEMPLATES)))
        again = Store(self.folder.name)
        self.assertEqual(again.jobs[0]["prompt"], "mine")
        self.assertEqual(len(again.jobs[0]["results"]), 1)

    def test_rejects_files_that_are_not_photos(self):
        job, _ = self.result()
        with self.assertRaises(StoreError):
            self.store.add_result(job["id"], b"<html>", "x")

    def test_watcher_takes_only_new_finished_gemini_files(self):
        with tempfile.TemporaryDirectory() as downloads:
            folder = Path(downloads)
            (folder / "Gemini_Generated_Image_old.png").write_bytes(PNG)
            watcher = DownloadsWatcher(folder)
            (folder / "Gemini_Generated_Image_new.png").write_bytes(PNG)
            (folder / "holiday.png").write_bytes(PNG)
            self.assertEqual(list(watcher.new_photos()), [])  # still checking its size
            self.assertEqual([n for n, _ in watcher.new_photos()], ["Gemini_Generated_Image_new.png"])
            self.assertEqual(list(watcher.new_photos()), [])


def photo_answer(*parts, reason="STOP", image_tokens=1680):
    return {
        "candidates": [{"content": {"parts": list(parts)}, "finishReason": reason}],
        "usageMetadata": {
            "promptTokenCount": 1000, "candidatesTokenCount": image_tokens, "thoughtsTokenCount": 400,
            "candidatesTokensDetails": [{"modality": "IMAGE", "tokenCount": image_tokens}],
        },
    }


def image_part(data=PNG, **more):
    return dict({"inlineData": {"mimeType": "image/png", "data": base64.b64encode(data).decode()}}, **more)


class GeminiTests(unittest.TestCase):
    MODEL = gemini.DEFAULT_MODEL

    def setUp(self):
        waits, gemini.RETRY_WAITS = gemini.RETRY_WAITS, (0, 0)
        self.addCleanup(setattr, gemini, "RETRY_WAITS", waits)
        self.answers, self.requests = [], []
        test = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                test.requests.append((self.path, self.headers["x-goog-api-key"], body))
                status, answer = test.answers.pop(0)
                if status is None:
                    return self.connection.close()
                data = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.handle_error = lambda *args: None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.client = GeminiClient("secret-key", "http://127.0.0.1:%d" % server.server_address[1])

    def make(self, model=None):
        return self.client.make_photo(model or self.MODEL, "a sofa", [(PNG, "image/png"), (NEW, "image/png")], "portrait")

    def test_a_photo_is_asked_for_and_its_cost_worked_out(self):
        self.answers = [(200, photo_answer(image_part(OLD, thought=True), {"text": "Here it is"}, image_part(NEW)))]
        photo, cost = self.make()
        self.assertEqual(photo, NEW)
        self.assertAlmostEqual(cost, (1000 * 1.5 + 400 * 7.5 + 1680 * 30) / 1e6)
        self.assertLess(cost, gemini.estimate(self.MODEL))
        path, key, body = self.requests[0]
        self.assertEqual((path, key), ("/models/gemini-nano-banana-3:generateContent", "secret-key"))
        self.assertEqual(body["generationConfig"]["imageConfig"], {"aspectRatio": "3:4", "imageSize": "2K"})
        parts = body["contents"][0]["parts"]
        self.assertEqual([base64.b64decode(p["inlineData"]["data"]) for p in parts[:2]], [PNG, NEW])
        self.assertEqual(parts[2], {"text": "a sofa"})

    def test_a_busy_answer_is_tried_again_but_a_dropped_one_is_not(self):
        self.answers = [(503, {}), (200, photo_answer(image_part()))]
        self.assertEqual(self.make()[0], PNG)
        self.answers = [(None, None), (200, photo_answer(image_part()))]
        with self.assertRaises(GeminiError) as caught:
            self.make()
        self.assertEqual(caught.exception.cost, gemini.estimate(self.MODEL))
        self.assertEqual(len(self.answers), 1)

    def test_problems_are_explained(self):
        bad_key = {"error": {"message": "API key not valid. Please pass a valid API key.", "details": [{"reason": "API_KEY_INVALID"}]}}
        for status, answer, words, stop in [
            (400, bad_key, "didn't accept the Gemini key", True),
            (402, {"error": {"message": "Payment required"}}, "credit is used up", True),
            (429, {"error": {"message": "Quota exceeded: free_tier_requests, limit: 0"}}, "no billing", True),
            (400, {"error": {"message": "User location is not supported"}}, "User location is not supported", False),
            (200, photo_answer(reason="IMAGE_SAFETY", image_tokens=0), "safety filter", False),
            (200, {"promptFeedback": {"blockReason": "PROHIBITED_CONTENT"}}, "doesn't allow", False),
            (200, {"candidates": None}, "without a photo", False),
            (200, photo_answer({"text": "I can't make that."}, image_tokens=0), "I can't make that.", False),
        ]:
            self.answers = [(status, answer)]
            with self.assertRaises(GeminiError) as caught:
                self.make()
            self.assertIn(words, str(caught.exception))
            self.assertEqual(caught.exception.stop, stop)
            self.assertLess(caught.exception.cost, 0.01)
            self.assertNotIn("secret-key", str(caught.exception))


class FakeGemini:
    """Makes a photo, or raises, for each request in turn."""
    made, problems, wait = [], [], None

    def __init__(self, key):
        self.key = key

    def check(self):
        if self.key.startswith("wrong"):
            raise GeminiError("Google didn't accept the Gemini key.", stop=True)

    def make_photo(self, model, prompt, photos, shape):
        if FakeGemini.wait:
            FakeGemini.wait.wait(5)
        FakeGemini.made.append((model, prompt, photos, shape))
        if FakeGemini.problems:
            raise FakeGemini.problems.pop(0)
        return NEW, 0.05


class MakerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        FakeGemini.made, FakeGemini.problems, FakeGemini.wait = [], [], None
        self.app = self.open_app()
        self.app.set_gemini({"key": "k" * 39})
        self.job = self.app.store.add_job(product("Vintage", ["Carpets"]), look("9133"), PNG)
        self.photo = base64.b64encode(PNG).decode()

    def open_app(self):
        return App(self.root / "data", self.root / "dl", self.root / "s" / "settings.json", "/nope", FakeRpc, FakeGemini)

    def generate(self, shots, **more):
        return self.app.generate(dict({"job": self.job["id"], "shots": shots, "photos": [self.photo]}, **more))

    def settle(self, left=0):
        for _ in range(200):
            tasks = self.app.maker.state()["tasks"]
            if len(tasks) == left and all(t["status"] == "failed" for t in tasks):
                return tasks
            time.sleep(0.01)
        self.fail("still busy: %s" % tasks)

    def test_a_set_arrives_for_review_under_the_right_shots(self):
        self.generate([0, 1, 2])
        self.settle()
        self.assertEqual(sorted(r["shot"] for r in self.job["results"]), ["Close-up", "Main photo", "Room view"])
        self.assertEqual({(r["status"], r["origin"]) for r in self.job["results"]}, {("new", "Nano Banana 3")})
        self.assertAlmostEqual(self.app.maker.spending.spent, 0.15)
        self.assertTrue(all("Create one photorealistic image" in m[1] for m in FakeGemini.made))

    def test_a_change_sends_the_earlier_photo_too(self):
        self.generate([1])
        self.settle()
        first = self.job["results"][0]["id"]
        self.generate([1], change=first, note="softer light")
        self.settle()
        _, prompt, photos, _ = FakeGemini.made[1]
        self.assertIn("softer light", prompt)
        self.assertEqual([p[0] for p in photos], [PNG, NEW])
        self.generate([1], change=first, note=" ")
        self.settle()
        self.assertEqual(len(FakeGemini.made[2][2]), 1)

    def test_my_own_wording_is_used(self):
        self.app.store.update_job(self.job["id"], {"prompt": "MY WORDS"})
        self.assertEqual(self.app.store.prompt_for(self.job, 1),
                         ("MY WORDS\n\nFor this request, make only image 2 (Room view), as one full image.", "Room view"))
        self.app.store.update_job(self.job["id"], {"shot": 1})
        self.app.store.update_job(self.job["id"], {"prompt": "MY WORDS"})
        self.assertEqual(self.app.store.prompt_for(self.job, 1)[0], "MY WORDS")
        self.assertNotIn("MY WORDS", self.app.store.prompt_for(self.job, 0)[0])

    def test_the_limit_counts_what_is_waiting(self):
        self.app.set_gemini({"limit": 0.2})
        FakeGemini.wait = threading.Event()
        self.generate([0, 1, 2])
        with self.assertRaises(GeminiError):
            self.generate([0])
        FakeGemini.wait.set()
        self.settle()
        with self.assertRaises(GeminiError):
            self.generate([0])
        self.assertEqual(len(FakeGemini.made), 3)
        with self.assertRaises(GeminiError):
            self.app.set_gemini({"limit": float("nan")})

    def test_a_problem_with_the_key_stops_the_rest(self):
        gemini_at_once, gemini.AT_ONCE = gemini.AT_ONCE, 1
        self.addCleanup(setattr, gemini, "AT_ONCE", gemini_at_once)
        FakeGemini.problems = [GeminiError("credit is used up", stop=True)]
        self.generate([0, 1, 2])
        self.assertEqual({t["error"] for t in self.settle(3)}, {"credit is used up"})
        self.assertEqual((len(FakeGemini.made), self.app.maker.spending.spent), (1, 0))
        self.generate([0])
        self.settle(2)
        self.assertEqual(len(self.job["results"]), 1)

    def test_a_removed_product_drops_its_photos(self):
        FakeGemini.wait = threading.Event()
        self.generate([0, 1, 2])
        time.sleep(0.05)
        self.app.post("/api/job/remove", {}, json.dumps({"id": self.job["id"]}).encode())
        FakeGemini.wait.set()
        self.settle()
        self.assertEqual(self.app.store.jobs, [])

    def test_the_key_stays_private_and_is_remembered(self):
        key, file = "k" * 39, self.root / "s" / "settings.json"
        self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
        self.app.sign_in("a@example.com", "k" * 40)
        self.assertEqual(self.open_app().maker.client.key, key)
        self.assertNotIn(key, json.dumps([self.app.state(), self.app.maker.spending.file.exists()]))
        self.generate([0])
        self.settle()
        for path in (self.root / "data").rglob("*.json"):
            self.assertNotIn(key, path.read_text())
        with self.assertRaises(GeminiError):
            self.app.set_gemini({"key": "wrong" + "k" * 30})
        self.assertEqual(self.app.maker.client.key, key)
        self.app.set_gemini({"disconnect": True})
        self.assertNotIn("gemini_key", file.read_text())
        self.assertIn("a@example.com", file.read_text())
        with self.assertRaises(GeminiError):
            self.generate([0])

    def test_spending_is_kept_after_closing(self):
        self.generate([0])
        self.settle()
        again = self.open_app().maker.spending
        self.assertAlmostEqual(again.spent, 0.05)
        again.months = {"2020-01": 99.0}
        self.assertEqual(again.spent, 0)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        (root / "downloads").mkdir()
        with zipfile.ZipFile(str(root / "key.docx"), "w") as archive:
            archive.writestr("word/document.xml", "<w:p><w:t>%s</w:t></w:p>" % ("ab" * 20))
        self.key_file = root / "key.docx"
        self.app = App(root / "data", root / "downloads", root / "s" / "settings.json", self.key_file, FakeRpc)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        self.port = self.server.server_address[1]
        self.server.RequestHandlerClass = make_handler(self.app, self.port)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, path, data=None, **headers):
        request = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data, headers=headers)
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request) as response:
                return response.status
        except urllib.error.HTTPError as error:
            return error.code

    def test_one_stuck_photo_does_not_hold_back_the_others(self):
        self.app.sign_in("a@example.com", "k" * 40)
        client, others = self.app.client, threading.Event()
        client.uploaded_photos = lambda: {
            "r%d" % i: [{"id": i, "variant_id": 7, "created": "2026-12-22 10:0%d:00" % i}] for i in range(4)
        }
        client.product_of_variant = lambda variant: (product(), dict(look("7"), photo=None))

        def extra_photo(image_id):
            if image_id == 0:
                self.assertTrue(others.wait(5))
                raise ConnectionDropped("gone")
            if image_id == 3:
                self.assertEqual(self.app.state()["restoring"]["total"], 4)
            return PNG

        client.extra_photo = extra_photo
        real = self.app.store.restore_result

        def restore_result(*args):
            added = real(*args)
            if len(self.app.store.jobs[0]["results"]) == 3:
                others.set()
            return added

        self.app.store.restore_result = restore_result
        self.assertEqual(self.app.restore(), {"restored": 3, "failed": 1})
        self.assertIsNone(self.app.state()["restoring"])
        client.extra_photo = lambda image_id: PNG
        self.assertEqual(self.app.restore(), {"restored": 1, "failed": 0})
        self.assertEqual([r["id"] for r in self.app.store.jobs[0]["results"]], ["r0", "r1", "r2", "r3"])

    def test_other_websites_are_refused(self):
        self.assertEqual(self.call("/api/state"), 200)
        self.assertEqual(self.call("/api/state", Host="evil.example"), 403)
        self.assertEqual(self.call("/api/active", b"{}"), 403)
        self.assertEqual(self.call("/api/active", b"{}", **{"X-Photo-Studio": "1", "Origin": "https://evil.example"}), 403)

    def test_photo_paths_stay_in_the_folder(self):
        self.assertEqual(self.call("/photos/..%2Fjobs.json"), 404)

    def test_key_is_read_from_the_word_file_and_not_saved(self):
        self.assertEqual(key_from_docx(self.key_file), "ab" * 20)
        with self.assertRaises(OdooError):
            self.app.sign_in("a@example.com", "")
        self.app.sign_in("a@example.com", "k" * 40)
        self.assertEqual(self.app.settings_file.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
