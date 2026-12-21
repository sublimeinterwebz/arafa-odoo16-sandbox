"""Turns what the store knows about a product into a Gemini prompt."""
import re

# First match wins. Checked against the website category, then the store's
# internal category, then the product name.
KIND_RULES = [
    ("carpet_handmade", r"hand[- ]?made carpet|hand[- ]?(knotted|woven|tufted)"),
    ("carpet_printed", r"printed carpet"),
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
    "carpet_handmade": "Handmade carpets",
    "carpet_printed": "Printed carpets",
    "carpet": "Carpets and rugs",
    "curtain": "Curtains",
    "tablecloth": "Table linens",
    "fabric": "Upholstery fabrics",
    "bedding": "Bedding",
    "throw": "Throws and cushions",
    "bath": "Bath",
    "drink": "Drinkware",
    "cook": "Kitchen",
    "dine": "Tableware",
    "other": "Everything else",
}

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

DEFAULT_TEMPLATES = {
    "rules": (
        "Rules:\n"
        "- The product must look exactly like the reference photo: same colour, pattern, texture, "
        "proportions and details. Do not redesign, recolour or simplify it.\n"
        "- If the reference photo also shows a swatch card, a logo, an arrow or a second colour, ignore "
        "those and do not include them.\n"
        "- Photorealistic, like a professional interiors magazine photo: natural light, true-to-life "
        "colours, realistic scale and shadows.\n"
        "- No people, no text, no logos, no watermarks, no other brands.\n"
        "- Square image (1:1), high resolution. The product is the clear focus and is not cropped off."
    ),
    "kinds": {
        "carpet_handmade": {
            "body": "Create a realistic lifestyle photo of this handmade {material} carpet, {name}, laid flat on the floor of {scene}. {facts} Show the whole design with the furniture placed around it, and let the light bring out the hand-knotted pile and the fringe if it has one.",
            "scenes": [
                "an elegant Cairo apartment living room with high ceilings, a cream sofa and warm afternoon sun",
                "a classic study with a wooden desk, bookshelves and a leather armchair",
                "a calm, minimal living room with plaster walls and a low oak coffee table",
            ],
        },
        "carpet_printed": {
            "body": "Create a realistic lifestyle photo of this printed carpet, {name}, laid flat on the floor of {scene}. {facts} Keep the printed design sharp, complete and exactly as in the reference.",
            "scenes": [
                "a bright, modern family living room with a light grey sofa",
                "a relaxed bedroom, partly beside the bed, in soft morning light",
                "a cosy reading corner with an armchair, a floor lamp and a plant",
            ],
        },
        "carpet": {
            "body": "Create a realistic lifestyle photo of this {material} carpet, {name}, laid flat on the floor of {scene}. {facts} Show most of the design, with furniture placed around it at a realistic scale.",
            "scenes": [
                "a sunlit contemporary Cairo living room with a neutral sofa and a wooden coffee table",
                "a warm dining room, under a wooden table with upholstered chairs",
                "a peaceful bedroom, at the foot of the bed, in morning light",
            ],
        },
        "curtain": {
            "body": "Create a realistic lifestyle photo of floor-length curtains made from this {material} fabric, {name}, hanging in {scene}. {facts} Show natural folds, the weight of the fabric and how the daylight passes through or around it.",
            "scenes": [
                "a tall living room window overlooking a leafy Cairo street",
                "a serene bedroom with soft morning light",
                "an elegant dining room with a high ceiling",
            ],
        },
        "tablecloth": {
            "body": "Create a realistic lifestyle photo of this {material} table linen, {name}, on a dining table in {scene}. {facts} Set the table lightly with plain white plates, glasses and fresh food, and leave most of the pattern visible, including how the cloth drapes over the edge.",
            "scenes": [
                "a bright family dining room set for a weekend lunch",
                "a warm evening dining room with candles and family-style dishes",
                "a shaded terrace with greenery in soft daylight",
            ],
        },
        "fabric": {
            "body": "The reference photo is a close-up of an upholstery fabric, {name}. Create a realistic lifestyle photo of {scene}, fully upholstered in this exact {material} fabric. {facts} Keep the weave, texture and pattern at a realistic scale, with neat seams, and keep everything else in the room neutral so the fabric stands out.",
            "scenes": [
                "a contemporary three-seat sofa in a sunlit Cairo living room",
                "a pair of elegant armchairs beside a tall window",
                "six dining chairs around a wooden table in a bright dining room",
                "an upholstered headboard and bench in a calm bedroom",
            ],
        },
        "bedding": {
            "body": "Create a realistic lifestyle photo of this {material} bedding, {name}, on a neatly made bed in {scene}. {facts} Show the softness and natural folds of the fabric, with plain neutral pillows and furniture around it.",
            "scenes": [
                "a calm, light-filled bedroom with a wooden headboard",
                "a hotel-style bedroom with warm bedside lamps in the evening",
                "a minimal bedroom with plaster walls and morning sun",
            ],
        },
        "throw": {
            "body": "Create a realistic lifestyle photo of this {material} textile, {name}, styled casually in {scene}. {facts} Make the texture look soft enough to touch.",
            "scenes": [
                "a living room, draped over the arm of a neutral sofa",
                "a bedroom, across the foot of a neatly made bed",
                "a reading corner, over an armchair next to a window",
            ],
        },
        "bath": {
            "body": "Create a realistic lifestyle photo of this {material} bathroom product, {name}, in use in {scene}. {facts} Show it at its real size next to everyday items, with clean reflections and soft shadows.",
            "scenes": [
                "a modern bathroom, on a stone vanity beside the basin, with a folded white towel",
                "a spa-like bathroom with warm wood, plants and soft daylight",
                "a bright, tiled family bathroom",
            ],
        },
        "drink": {
            "body": "Create a realistic lifestyle photo of this {material} drinkware, {name}, on {scene}. {facts} Show it at its real size, with realistic reflections and transparency.",
            "scenes": [
                "a breakfast table in soft morning light",
                "a wooden tray with tea and small sweets in a living room",
                "a kitchen counter next to fresh mint and lemons",
            ],
        },
        "cook": {
            "body": "Create a realistic lifestyle photo of this {material} kitchen product, {name}, in use on {scene}. {facts} Show it at its real size with a few fresh ingredients around it.",
            "scenes": [
                "a bright kitchen counter with a light stone worktop",
                "a wooden kitchen island in warm afternoon light",
                "a tidy open kitchen shelf styled with simple jars and bowls",
            ],
        },
        "dine": {
            "body": "Create a realistic lifestyle photo of this {material} tableware, {name}, on {scene}. {facts} Show it at its real size as part of a simple, inviting table setting.",
            "scenes": [
                "a family dining table set for lunch in natural light",
                "an elegant dinner table with linen napkins and candles",
                "a relaxed breakfast table by a window",
            ],
        },
        "other": {
            "body": "Create a realistic lifestyle photo of this {material} product, {name}, being used in {scene}. {facts} Show it at its real size in a natural setting.",
            "scenes": [
                "a bright, tastefully furnished Cairo home",
                "a calm, modern living room in soft daylight",
            ],
        },
    },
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
        parts.append("The colour is %s, exactly as in the reference photo." % facts["colour"])
    else:
        parts.append("Match the colour to the reference photo exactly.")
    if facts["design"]:
        parts.append("The design is called %s." % facts["design"])
    if facts["size"]:
        metres = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)", facts["size"])
        if metres and max(float(metres.group(1)), float(metres.group(2))) < 20:
            parts.append("Its real size is about %s by %s metres." % metres.groups())
        else:
            parts.append("Its size is %s." % facts["size"])
    return " ".join(parts)


def build_prompt(templates, name, facts, scene_index):
    template = templates["kinds"].get(facts["kind"]) or templates["kinds"]["other"]
    scenes = [s for s in template["scenes"] if s.strip()] or ["a bright, tastefully furnished home"]
    values = {
        "name": name,
        "material": facts["material"],
        "colour": facts["colour"],
        "size": facts["size"],
        "facts": _facts_sentence(facts),
        "scene": scenes[scene_index % len(scenes)],
    }
    text = re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), template["body"])
    text = re.sub(r"[ \t]+", " ", text)
    return "%s\n\n%s" % (text.strip(), templates["rules"].strip())


def valid_templates(data):
    try:
        return isinstance(data["rules"], str) and set(data["kinds"]) == set(KIND_LABELS) and all(
            isinstance(k["body"], str) and k["body"].strip()
            and isinstance(k["scenes"], list) and all(isinstance(s, str) for s in k["scenes"])
            for k in data["kinds"].values()
        )
    except (KeyError, TypeError, AttributeError):
        return False
