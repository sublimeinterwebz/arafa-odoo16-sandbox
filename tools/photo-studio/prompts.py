"""Turns what the store knows about products into Gemini prompts."""
import re

# First match wins. Checked against the website category, then the store's
# internal category, then the product name.
KIND_RULES = [
    ("carpet", r"carpet|\brugs?\b|سجاد"),
    ("curtain", r"curtain|drape|\bsheer|blackout|ستائر"),
    ("tablecloth", r"table ?cloth|table ?runner|placemat|مفرش"),
    ("fabric", r"upholstery|fabric|chenille|leather|أقمشة|اقمشة|تنجيد"),
    ("bedding", r"\bbed\b|bedding|duvet|quilt|pillow|bed ?sheet|coverlet"),
    ("throw", r"\bthrow\b|blanket|cushion"),
    ("bath", r"\bbath|towel|soap|toilet|pedal bin"),
    ("drink", r"\bdrink|\bmug|\bcups?\b|tumbler|thermos|carafe|teapot|tea pot"),
    ("cook", r"/ cook\b|\bcook$|cookware|storage jar|food container|\bpan\b|\bpot\b"),
    ("dine", r"\bdine|dinner|plate|bowl|serving|cutlery|glass|jug"),
]

KIND_LABELS = {
    "carpet": "Carpets and rugs",
    "fabric": "Home fabrics",
    "curtain": "Curtains",
    "bedding": "Bedding",
    "throw": "Throws and cushions",
    "tablecloth": "Table linens",
    "dine": "Tableware",
    "drink": "Drinkware",
    "cook": "Kitchen",
    "bath": "Bath",
    "other": "Everything else",
}

# Earlier versions had three carpet types.
OLD_KINDS = {"carpet_handmade": "carpet", "carpet_printed": "carpet"}

# What the product is called in a prompt, and where it goes in a photo of several products.
KIND_ROLES = {
    "carpet": ("carpet", "laid flat on the floor under the furniture, with most of its design visible"),
    "fabric": ("upholstery fabric", ""),
    "curtain": ("curtain fabric", "hanging as floor-length curtains at the window"),
    "bedding": ("bedding", "on a neatly made bed"),
    "throw": ("throw or cushion", "draped or placed casually on the main seat or bed"),
    "tablecloth": ("table linen", "on the table, draping naturally over the edge"),
    "dine": ("tableware", "on the table, as part of a simple place setting"),
    "drink": ("drinkware", "on a table or tray, within easy reach"),
    "cook": ("kitchen product", "on the worktop, in use"),
    "bath": ("bathroom product", "beside the basin"),
    "other": ("product", "where it would naturally be used"),
}
# Several fabrics can't all cover the same sofa.
FABRIC_PLACES = [
    "covering the sofa completely, as its upholstery",
    "covering an armchair completely, as its upholstery",
    "as the covers of two or three cushions",
    "covering a footstool or bench completely, as its upholstery",
]
BEDROOM_FABRIC_PLACES = [
    "covering the headboard of the bed completely, as its upholstery",
    "covering an armchair completely, as its upholstery",
    "covering a bench at the foot of the bed completely, as its upholstery",
    "as the covers of two or three cushions",
]

SHAPES = {
    "portrait": "portrait, 3:4",
    "square": "square, 1:1",
    "landscape": "landscape, 3:2",
}

MAX_SCENE_PRODUCTS = 6

MATERIALS = [
    "stainless steel", "borosilicate glass", "faux leather", "velvet", "chenille", "leather", "linen",
    "cotton", "wool", "silk", "satin", "jacquard", "polyester", "microfiber", "viscose", "jute",
    "bamboo", "porcelain", "ceramic", "stoneware", "glass", "marble", "acacia", "wood", "acrylic",
    "plastic", "silicone", "brass", "knit",
]

COLOURS = (
    "white|ivory|cream|beige|sand|taupe|brown|chocolate|camel|tan|rust|terracotta|orange|copper|gold|"
    "yellow|mustard|olive|green|sage|mint|teal|turquoise|blue|navy|indigo|purple|lilac|mauve|pink|rose|"
    "red|burgundy|maroon|grey|gray|charcoal|black|silver|bronze|off[- ]white"
)
COLOUR_RE = re.compile(
    r"\b(?:(?:light|dark|cool|warm|matte|matt|deep|soft|pale)\s+)*(?:%s)\b" % COLOURS, re.I
)

LOOK = (
    "Studio photography set in sunlit spaces with matte concrete floors, warm textured plaster walls, "
    "and soft directional daylight casting clean shadows. %s\n\n"
    "Do\n"
    "* %s\n"
    "* Light scenes with soft directional natural daylight that casts gentle architectural window shadows across surfaces\n"
    "* %s\n"
    "* Keep framing full-bleed with crisp editorial focus and true-to-life product color and scale\n\n"
    "Don't\n"
    "* Do not copy the exact products shown in the reference images\n"
    "* Avoid cluttered backgrounds, artificial studio flash, heavy color grading, borders, or device mockups"
)
SHARP = "In sharp focus with natural, understated styling."
STAGE = (
    "Stage products against warm textured plaster walls with sparse, realistic-scale minimalist furniture in "
    "natural materials (linen, oak, travertine, matte ceramic)"
)


def _style(angles, stage=STAGE):
    return LOOK % (SHARP, angles, stage)


DEFAULT_TEMPLATES = {
    "rules": (
        "- Photorealistic, with natural light, realistic scale and believable shadows.\n"
        "- No people, no text, no logos, no watermarks, no other brands."
    ),
    "scene": _style(
        "Use an eye-level or slightly raised view that shows the whole room setting",
        "Keep the furniture sparse, realistic in scale and in natural materials (linen, oak, travertine, matte "
        "ceramic), in quiet colors that let the products stand out",
    ).replace("* Do not copy the exact products shown in the reference images\n", ""),
    "kinds": {
        "carpet": {
            # Hussain's own prompt for carpets.
            "style": (
                "Studio photography set in sunlit spaces with matte concrete floors, warm textured plaster walls, "
                "and soft directional daylight casting clean shadows. Designed around three repeatable commercial "
                "shot formats—a 45-degree hero composition, an elevated three-quarter lifestyle view, and a "
                "low-angle material detail close-up—in sharp focus with natural, understated styling.\n\n"
                "Do\n"
                "* Use three complementary camera angles: a 45-degree editorial hero shot, a high three-quarter "
                "lifestyle view, and a low-angle close-up focusing on material texture, drape, or construction\n"
                "* Light scenes with soft directional natural daylight that casts gentle architectural window "
                "shadows across surfaces\n"
                "* Stage products on matte concrete floors against warm textured plaster walls with sparse, "
                "realistic-scale minimalist furniture in natural materials (linen, oak, travertine, matte ceramic)\n"
                "* Keep framing full-bleed with crisp editorial focus and true-to-life product color and scale\n\n"
                "Don't\n"
                "* Do not copy the carpet, specific patterns, or exact products shown in the reference images\n"
                "* Avoid cluttered backgrounds, artificial studio flash, heavy color grading, borders, or device mockups"
            ),
            "shots": [
                "Hero: a 45-degree editorial view of the carpet on the floor, with most of its design visible and one or two pieces of furniture at its edge",
                "Lifestyle view: a high three-quarter view of the whole carpet in the room, with the furniture around it",
                "Close-up: a low-angle detail of one corner, gently folded or curled to show the pile, the edge and the backing",
            ],
        },
        "fabric": {
            "style": _style(
                "Show the fabric as finished upholstery on simple modern furniture, with neat seams and the weave at a realistic scale"
            ),
            "shots": [
                "Hero: a three-seat sofa fully upholstered in the fabric, seen from a 45-degree angle",
                "Lifestyle view: a high three-quarter view of the same sofa in the room, with a matching armchair",
                "Close-up: a low-angle detail of a seat cushion and arm, showing the weave, the seams and how the fabric catches the light",
            ],
        },
        "curtain": {
            "style": _style(
                "Show the fabric as finished floor-length curtains with natural folds, and show how much daylight passes through it"
            ),
            "shots": [
                "Hero: the curtains at a tall window, seen from a 45-degree angle, falling to the floor",
                "Lifestyle view: a wider view of the room with the curtains partly open and a simple chair beside them",
                "Close-up: a low-angle detail of the folds and the hem, with light coming through the fabric",
            ],
        },
        "bedding": {
            "style": _style(
                "Show the bedding on a simple oak or linen bed, neatly made but with soft, natural folds"
            ),
            "shots": [
                "Hero: the made bed seen from a 45-degree angle at the foot, with the design clearly visible",
                "Lifestyle view: a high three-quarter view of the bed in the room, with a bedside table and lamp",
                "Close-up: a low-angle detail of a turned-back corner and a pillow, showing the fabric and stitching",
            ],
        },
        "throw": {
            "style": _style("Style the textile casually on a plain sofa, chair or bed, so its texture looks soft enough to touch"),
            "shots": [
                "Hero: the product on a plain linen sofa, seen from a 45-degree angle",
                "Lifestyle view: a wider three-quarter view of the sofa and room, with the product as the clear focus",
                "Close-up: a low-angle detail of the texture, the edge and how it drapes",
            ],
        },
        "tablecloth": {
            "style": _style(
                "Show the linen on a simple dining table with a few plain plates and glasses, and leave most of its pattern visible"
            ),
            "shots": [
                "Hero: the table seen from a 45-degree angle, with the cloth draping over the corner",
                "Lifestyle view: a high three-quarter view of the whole table lightly set for lunch",
                "Close-up: a low-angle detail of the edge and fold, showing the print and the weave",
            ],
        },
        "dine": {
            "style": _style("Show the tableware at its real size in a simple, inviting table setting on oak, linen or travertine"),
            "shots": [
                "Hero: the product seen from a 45-degree angle on the table, large in the frame",
                "Lifestyle view: a high three-quarter view of the table set for a meal, with the product as the clear focus",
                "Close-up: a low-angle detail of the rim, glaze or glass and how it catches the light",
            ],
        },
        "drink": {
            "style": _style("Show the drinkware at its real size on oak, linen or travertine, with realistic reflections and transparency"),
            "shots": [
                "Hero: the product seen from a 45-degree angle, large in the frame",
                "Lifestyle view: a high three-quarter view of it in use on a breakfast table or tray",
                "Close-up: a low-angle detail of the rim, handle or surface and how it catches the light",
            ],
        },
        "cook": {
            "style": _style("Show the product at its real size on a light stone or oak worktop, with one or two fresh ingredients"),
            "shots": [
                "Hero: the product seen from a 45-degree angle on the worktop, large in the frame",
                "Lifestyle view: a high three-quarter view of it in use in a calm, tidy kitchen",
                "Close-up: a low-angle detail of the material, lid or handle",
            ],
        },
        "bath": {
            "style": _style("Show the product at its real size on a stone vanity or shelf, with a plain folded towel nearby"),
            "shots": [
                "Hero: the product seen from a 45-degree angle beside the basin, large in the frame",
                "Lifestyle view: a high three-quarter view of it in use in a calm bathroom",
                "Close-up: a low-angle detail of the material and finish",
            ],
        },
        "other": {
            "style": _style("Show the product at its real size, being used the way it would be at home"),
            "shots": [
                "Hero: the product seen from a 45-degree angle, large in the frame",
                "Lifestyle view: a high three-quarter view of it in use in the room",
                "Close-up: a low-angle detail of its material and construction",
            ],
        },
    },
}

# Rooms for a photo of several products, chosen by what is in it.
ROOMS = {
    "bedroom": ["a calm bedroom", "a bedroom with a seating corner by the window", "a hotel-style bedroom suite"],
    "bathroom": ["a calm bathroom with a stone vanity", "a spa-like bathroom with oak shelves"],
    "bed_bath": ["a bedroom that opens onto its bathroom through an archway"],
    "dining": ["a dining room set for a relaxed lunch", "a dining corner beside a tall window"],
    "kitchen": ["a kitchen with a light stone worktop and an oak island", "an open kitchen with a breakfast table"],
    "living": ["a living room", "a living room with a reading corner by a tall window", "a wide living room seen from its entrance"],
    "living_dining": ["an open living and dining room", "a living room with a small dining table beside the sofa"],
    "home": ["an open-plan home where the areas connect naturally"],
}


def find_kind(product):
    sources = product["categories"] + [product["internal_category"], product["name"]]
    for source in sources:
        for kind, pattern in KIND_RULES:
            if re.search(pattern, source, re.I):
                return kind
    return "other"


def find_material(product):
    # The name is the most specific source, so it is searched first.
    for source in [product["name"], product["description"], *product["categories"], product["internal_category"]]:
        for material in MATERIALS:
            if re.search(r"\b%s\b" % material, source, re.I):
                return material
    return ""


def find_colour(product, look):
    """A colour in words, or "" when the store only has a shade number such as "7"."""
    for source in [value for _, value in look["attributes"]] + [product["name"]]:
        match = COLOUR_RE.search(source)
        if match:
            return match.group(0).lower()
    return ""


def find_design(look):
    for _, value in look["attributes"]:
        if not re.search(r"\d", value) and not COLOUR_RE.search(value) and len(value) > 2:
            return value
    return ""


def facts_for(product, look):
    return {
        "kind": find_kind(product),
        "material": find_material(product),
        "colour": find_colour(product, look),
        "design": find_design(look),
        "size": look["sizes"][0] if look["sizes"] else "",
    }


def _facts_sentence(facts):
    parts = []
    if facts["colour"]:
        parts.append("The colour is %s, exactly as in its photo." % facts["colour"])
    else:
        parts.append("Match the colour to its photo exactly.")
    if facts["design"]:
        parts.append("The design is called %s." % facts["design"])
    if facts["size"]:
        metres = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)", facts["size"])
        if metres and max(float(metres.group(1)), float(metres.group(2))) < 20:
            parts.append("Its real size is about %s by %s metres." % metres.groups())
        else:
            parts.append("Its size is %s." % facts["size"])
    return " ".join(parts)


def shot_name(shot):
    return shot.split(":", 1)[0].strip()


def shots_for(templates, kind):
    return [s.strip() for s in templates["kinds"][kind]["shots"] if s.strip()]


def _product_line(name, look, facts):
    noun = KIND_ROLES[facts["kind"]][0]
    label = "%s, %s" % (name, look) if look and re.search(r"[^\W\d]{3}", look) else name
    material = facts["material"]
    if material and material not in noun and material not in label.lower():
        noun = "%s %s" % (material, noun)
    return "%s (%s). %s" % (label, noun, _facts_sentence(facts))


def _rules(templates, shape):
    return "Rules\n%s\n- Shape: %s, high resolution." % (templates["rules"].strip(), SHAPES[shape])


def build_prompt(templates, name, look, facts, shot=None, shape="portrait"):
    """A prompt for every shot of the product's category, or for the one at index `shot`."""
    template = templates["kinds"][facts["kind"]]
    shots = shots_for(templates, facts["kind"])
    if shot is not None and shot < len(shots):
        chosen = [shots[shot]]
    else:
        chosen = shots
    if len(chosen) > 1:
        start = (
            "Create %d separate photorealistic images of the same product for an online shop. Each one is a full "
            "image of its own: never a collage, grid or split screen." % len(chosen)
        )
        lines = ["Image %d. %s" % (n, text) for n, text in enumerate(chosen, 1)]
        lines.append("Keep the same room, light and furniture in all %d images." % len(chosen))
    else:
        start = "Create one photorealistic image of this product for an online shop."
        lines = ["The shot. %s" % chosen[0]]
        if len(shots) > 1:
            lines.append("Make only this shot, even if the style below describes several.")
    product = (
        "My product is in the attached product photo: %s The product must look exactly like that photo, with the "
        "same colour, pattern, texture, proportions and details. Don't redesign, recolour or simplify it. If the "
        "photo also shows a swatch card, a logo or an arrow, leave those out." % _product_line(name, look, facts)
    )
    style = (
        "Style\n%s\n\nWhere the style mentions reference images, it means any other photos I attach. Take only "
        "the light and mood from those. The product photo is not a style reference: copy that product exactly."
        % template["style"].strip()
    )
    return "\n\n".join([start, product, "\n".join(lines), style, _rules(templates, shape)])


def room_type(kinds):
    kinds = set(kinds)
    table = kinds & {"tablecloth", "dine", "drink"}
    seats = kinds & {"fabric", "throw"}
    if kinds & {"bedding", "bath"} and kinds & {"tablecloth", "dine", "drink", "cook"}:
        return "home"
    if "bedding" in kinds:
        return "bed_bath" if "bath" in kinds else "bedroom"
    if "bath" in kinds:
        return "home" if seats else "bathroom"
    if "cook" in kinds:
        return "home" if seats else "kitchen"
    if table:
        return "living_dining" if seats else "dining"
    return "living"


def build_scene_prompt(templates, items, room_index=0, shape="square"):
    """A prompt that shows several products together. `items` are in the order of the photos."""
    room = room_type(item["facts"]["kind"] for item in items)
    rooms, bedroom = ROOMS[room], room in ("bedroom", "bed_bath")
    fabrics, lines = 0, []
    for number, item in enumerate(items, 1):
        place = KIND_ROLES[item["facts"]["kind"]][1]
        if item["facts"]["kind"] == "fabric":
            places = BEDROOM_FABRIC_PLACES if bedroom else FABRIC_PLACES
            place = places[fabrics % len(places)]
            fabrics += 1
        lines.append("Photo %d: %s Place it %s." % (number, _product_line(item["name"], item["look"], item["facts"]), place))
    return "\n\n".join([
        "Create one photorealistic interior photo that shows these %d real products together in %s. I attached one "
        "photo of each, in this order." % (len(items), rooms[room_index % len(rooms)]),
        "\n".join(lines),
        "Each product must look exactly like its own photo, with the same colour, pattern, texture and details. "
        "Don't mix their colours or patterns, don't leave any out, and show each one once unless its place above "
        "says otherwise. From each photo take only the product, not its background, swatch card, logo or arrow.",
        "Arrange them as a stylist would, so the room makes sense and the products belong together at their real "
        "sizes. Shoppers will tap each product in the photo, so keep every one easy to recognise, in the middle of "
        "the frame, and not hidden behind another.",
        "Style\n%s" % templates["scene"].strip(),
        _rules(templates, shape),
    ])


def valid_templates(data):
    try:
        return (
            all(isinstance(data[key], str) for key in ("rules", "scene"))
            and set(data["kinds"]) == set(KIND_LABELS)
            and all(
                isinstance(k["style"], str) and k["style"].strip()
                and isinstance(k["shots"], list) and all(isinstance(s, str) for s in k["shots"])
                and any(s.strip() for s in k["shots"])
                for k in data["kinds"].values()
            )
        )
    except (KeyError, TypeError, AttributeError):
        return False
