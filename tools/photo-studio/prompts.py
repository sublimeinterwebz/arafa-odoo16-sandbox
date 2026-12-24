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

# Every product gets these three photos. The first is plain, so the shop's grid stays tidy.
SHOTS = ["Main photo", "Room view", "Close-up"]
OLD_SHOTS = {"Hero": "Main photo", "Lifestyle view": "Room view"}

ROOM_LABELS = {
    "living": "Living room", "dining": "Dining room", "bedroom": "Bedroom", "bathroom": "Bathroom", "kitchen": "Kitchen",
}

# The rooms each product type fits, the most usual one first.
KIND_ROOMS = {
    "carpet": ["living", "bedroom", "dining"],
    "fabric": ["living", "bedroom", "dining"],
    "curtain": ["living", "bedroom", "dining"],
    "bedding": ["bedroom"],
    "throw": ["living", "bedroom"],
    "tablecloth": ["dining", "kitchen"],
    "dine": ["dining", "kitchen"],
    "drink": ["dining", "kitchen", "living"],
    "cook": ["kitchen"],
    "bath": ["bathroom"],
    "other": ["living", "dining", "bedroom", "bathroom", "kitchen"],
}

# In a photo of several products, several fabrics can't all cover the same piece.
FABRIC_PLACES = {
    "living": [
        "covering the sofa completely, as its upholstery", "covering an armchair completely, as its upholstery",
        "as the covers of two or three cushions", "covering a footstool completely, as its upholstery",
    ],
    "bedroom": [
        "covering the headboard of the bed completely, as its upholstery",
        "covering an armchair completely, as its upholstery",
        "covering a bench at the foot of the bed completely, as its upholstery", "as the covers of two or three cushions",
    ],
    "dining": [
        "covering the seats and backs of the dining chairs completely, as their upholstery",
        "covering a window bench completely, as its upholstery", "as the covers of two or three cushions on a bench",
        "covering an armchair in the corner completely, as its upholstery",
    ],
}

# Each option below is one line: a short name, a colon, then what the prompt says.
# Settings never mention carpets, curtains or sofas, because those are often the product.
DEFAULT_TEMPLATES = {
    "rules": (
        "- Photorealistic, with natural light, realistic scale and believable shadows.\n"
        "- No people, no text, no logos, no watermarks, no other brands."
    ),
    "look": (
        "Warm, calm editorial photography for one home brand: natural materials, uncluttered styling, soft directional "
        "daylight, full-bleed framing and crisp focus on the product. Avoid artificial studio flash, heavy colour "
        "grading, borders and mockups."
    ),
    "plain": (
        "A plain, quiet corner: a smooth warm-white wall, a pale oak floor and soft, even daylight from the left. "
        "Nothing else in the frame competes with the product."
    ),
    "lights": [
        "Morning: soft, clear morning light coming in from one side",
        "Midday: bright, even daylight filling the whole room",
        "Late afternoon: low, gentle sun with long, soft window shadows",
        "Overcast: calm, diffused daylight with very soft shadows",
        "Early evening: the last daylight outside and one or two small lamps on in the background, while the product itself is still lit by neutral daylight",
    ],
    "rooms": {
        "living": [
            "Sunlit plaster: warm textured plaster walls, a matte concrete floor, and a few simple pieces in oak, travertine and matte ceramic",
            "Classic Cairo apartment: a high ceiling with plaster mouldings, tall French windows with wooden shutters, herringbone parquet, an antique wooden console and a small brass lamp",
            "Modern flat: smooth white walls, wide pale oak boards, a floor-to-ceiling window with the city softly out of focus, and low walnut furniture",
            "Reading corner: built-in bookshelves, a muted olive wall, a warm oak floor, a slim floor lamp and a small stack of books",
            "Garden villa: wide glass doors open to a green garden with palms, a honed limestone floor, pale ceiling beams, and rattan and light wood furniture",
            "Walnut and stone: walnut wall panelling, a simple travertine fireplace, a pale terrazzo floor and one large ceramic vase",
        ],
        "dining": [
            "Round table by the window: a round oak table beside a tall window, light walls, a pale wood floor and simple curved wooden chairs",
            "Long family table: a long solid wood table for eight in a wide bright room, white walls, a stone floor and a low sideboard",
            "Breakfast nook: a small table with a built-in bench in a sunny corner, soft clay-coloured walls and a small shelf with ceramics",
            "Pendant table: a dark oak table under a low woven pendant lamp, deep clay walls and a dark wood floor",
            "Courtyard view: a stone-topped table beside open arched doors onto a planted courtyard, whitewashed walls and a terracotta tile floor",
            "Classic dining room: panelled cream walls, a tall mirror, herringbone parquet, an oval walnut table and slim brass wall lights",
        ],
        "bedroom": [
            "Light and minimal: white walls, pale oak boards, a low oak bed and one ceramic lamp",
            "Panelled classic: soft greige wall panelling, herringbone parquet, symmetrical bedside tables and small brass wall lights",
            "Warm wood: a slatted walnut wall behind the bed, a warm oak floor and rounded wooden bedside tables",
            "Balcony morning: tall doors open to a sunny balcony with plants, off-white walls and a light stone floor",
            "Arched niche: a bed set in a shallow plaster arch, sand-coloured walls, a microcement floor and small built-in shelves",
            "Boutique hotel: a deep muted green wall, a dark oak floor, floating bedside tables and a small armchair in the corner",
        ],
        "bathroom": [
            "Travertine and brass: honed travertine walls, a stone basin and brushed brass taps",
            "White tile and oak: glossy white square tiles, an oak vanity and a round mirror",
            "Green zellige: handmade soft green zellige tiles, a white basin and a small wooden stool",
            "Hotel marble: pale veined marble walls, a wide vanity with a backlit mirror and polished nickel taps",
            "Sand plaster: seamless sand-coloured plaster walls, a carved stone basin and a niche with one plant",
            "Terrazzo and sun: pale terrazzo floor and counter, white walls and a small high window casting a patch of sun",
        ],
        "kitchen": [
            "Stone and oak: a light stone worktop, flat oak cabinets and open space around the product",
            "White classic: white framed cabinets, a marble worktop, brass handles and a deep sink under a window",
            "Sage green: muted sage cabinets, a pale wood worktop and white wall tiles",
            "Dark wood: dark walnut cabinets, a honed black stone worktop and one slim shelf with ceramics",
            "Terracotta farmhouse: a terracotta tile floor, a thick wooden island, white walls and hanging copper pans in the background",
            "Open shelves: a bright white wall with oak shelves, stacked plain bowls and a pale concrete worktop",
        ],
    },
    "scene": {
        "angles": [
            "Eye level: an eye-level view across the whole setting",
            "Raised corner: a slightly raised three-quarter view from the corner of the room",
            "Straight-on: a balanced, symmetrical view facing the main wall",
            "From the entrance: a wide view from the entrance of the room, with nothing blocking the products",
        ],
    },
    "kinds": {
        "carpet": {
            "show": "Show the carpet flat, with straight edges, its full pattern in the right proportions and its real pile height.",
            "main": "the whole carpet lying flat, all four edges in the frame, seen from a raised 45-degree angle",
            "places": {
                "living": ["In the seating area: the carpet lies in the middle of the seating area, with only the front legs of the furniture on it"],
                "bedroom": [
                    "Beside the bed: the carpet lies in the open floor beside the bed, fully visible",
                    "Under the bed: the carpet reaches well out from under the foot and sides of the bed",
                ],
                "dining": ["Under the table: the carpet lies under the dining table and shows well past the chairs"],
            },
            "angles": [
                "High three-quarter: a high three-quarter view of the whole carpet with the furniture around it",
                "Top-down: a view from directly above, with the carpet filling most of the frame",
                "Through a doorway: seen through an open doorway, with the carpet leading into the room",
                "Straight-on: a straight, symmetrical view along the length of the carpet",
                "Low and wide: a low, wide view across the carpet towards the window",
            ],
            "details": [
                "Turned corner: a low-angle detail of one corner, gently folded back to show the pile, the edge and the backing",
                "Edge and floor: a close view along the finished edge where the carpet meets the floor",
                "Pile up close: a close view across the pile with the pattern running out of focus behind",
                "Under a chair leg: a close view of the pattern with one wooden furniture leg resting on it",
            ],
        },
        "fabric": {
            "show": "Show the fabric as finished upholstery with neat seams, and keep the weave at its real, small scale.",
            "main": "a simple three-seat sofa with slim arms, fully upholstered in the fabric, seen from a 45-degree angle",
            "places": {
                "living": [
                    "Slim sofa: a three-seat sofa with slim arms and wooden legs, fully upholstered in the fabric",
                    "Curved sofa: a softly curved two-seat sofa, fully upholstered in the fabric",
                    "Deep sofa: a deep, low sofa with loose cushions, fully upholstered in the fabric",
                    "Pair of armchairs: two matching armchairs with a small table between them, both fully upholstered in the fabric",
                    "Classic sofa: a classic sofa with rolled arms and turned legs, fully upholstered in the fabric",
                    "Corner sofa: an L-shaped corner sofa, fully upholstered in the fabric",
                ],
                "bedroom": [
                    "Headboard: a tall, padded headboard on a bed with plain white bedding, fully upholstered in the fabric",
                    "Bench: a long bench at the foot of the bed, fully upholstered in the fabric",
                    "Bedroom armchair: a rounded armchair by the window, fully upholstered in the fabric",
                ],
                "dining": [
                    "Dining chairs: the dining chairs, with seats and backs fully upholstered in the fabric",
                    "Window bench: a built-in bench along the table, with seat and back fully upholstered in the fabric",
                ],
            },
            "angles": [
                "45 degrees: a 45-degree view that shows the whole piece",
                "Straight-on: a straight, symmetrical view of the piece facing the camera",
                "High three-quarter: a high three-quarter view of the piece in the room",
                "Through a doorway: seen through an open doorway, with the whole piece in view",
                "Eye level from the side: an eye-level view from the side, looking along the piece towards the window",
            ],
            "details": [
                "Seat and arm: a low-angle detail where the seat meets the arm, showing the weave and the seams",
                "Cushion corner: a close view of one cushion corner and its piping",
                "Along the seat: a close view along the front edge of the seat, with the weave in sharp focus",
                "Fold of fabric: a loose fold of the same fabric laid over the piece, showing its weight and weave",
            ],
        },
        "curtain": {
            "show": "Show the fabric as finished floor-length curtains with natural folds, and show how much daylight passes through it.",
            "main": "one pair of floor-length curtains at a tall window, fully in the frame, seen straight on",
            "places": {
                room: [
                    "Half open: floor-length curtains at a tall window, drawn halfway",
                    "Closed: floor-length curtains drawn closed across a wide window, with light behind them",
                    "Tied back: floor-length curtains tied back on both sides of a tall window or door",
                ] for room in ("living", "bedroom", "dining")
            },
            "angles": [
                "Straight-on: a straight, symmetrical view of the window wall",
                "45 degrees: a 45-degree view along the window, with the curtains falling to the floor",
                "Across the room: an eye-level view from across the room, with the curtains as the clear focus",
                "Through a doorway: seen through an open doorway, with the curtains at the far end",
            ],
            "details": [
                "Hem: a low-angle detail of the hem just touching the floor",
                "Folds: a close view of the folds with light coming through the fabric",
                "Heading: a close view of the top, where the curtains hang from a simple rail",
            ],
        },
        "bedding": {
            "show": "Show the bedding on a bed of the right size, neatly made but with soft, natural folds and its full design visible.",
            "main": "the whole made bed, seen from a 45-degree angle at the foot",
            "places": {
                "bedroom": [
                    "Neatly made: the bed is fully made, with the pillows upright",
                    "Turned back: the bed is made, with one corner of the cover turned back",
                    "Relaxed: the bed is loosely made, as if on a slow morning",
                ],
            },
            "angles": [
                "45 degrees: a 45-degree view from the foot of the bed",
                "Straight-on: a straight, symmetrical view from the foot of the bed",
                "High three-quarter: a high three-quarter view of the bed in the room",
                "Top-down: a view from directly above, with the bed filling most of the frame",
                "Through a doorway: seen through an open doorway, with the whole bed in view",
            ],
            "details": [
                "Turned corner: a low-angle detail of a turned-back corner, showing both sides",
                "Pillows: a close view of the pillows and their edges",
                "Fabric fold: a close view of one soft fold, showing the print and the stitching",
            ],
        },
        "throw": {
            "show": "Style the textile casually, so its texture looks soft enough to touch. Everything under and around it is plain.",
            "main": "the product on a plain off-white sofa, seen from a 45-degree angle",
            "places": {
                "living": [
                    "On the sofa: the product on a plain linen sofa",
                    "On an armchair: the product on a plain armchair with wooden legs",
                    "In a basket: the product in a wide woven basket beside a plain chair, with most of it visible",
                ],
                "bedroom": [
                    "On the bed: the product at the foot of a bed with plain white bedding",
                    "On a bench: the product on a plain wooden bench beside the bed",
                ],
            },
            "angles": [
                "45 degrees: a 45-degree view with the product large in the frame",
                "Straight-on: a straight, symmetrical view facing the camera",
                "Room view: a wider three-quarter view of the room, with the product as the clear focus",
                "From above: a high view looking down on the product",
            ],
            "details": [
                "Edge: a close view of the edge, fringe or piping",
                "Texture: a close view across the surface, showing the knit or weave",
                "Drape: a low-angle detail of how it folds and falls",
            ],
        },
        "tablecloth": {
            "show": "Leave most of the pattern visible, with only a few plain plates and glasses on it, and let the cloth fall naturally.",
            "main": "the cloth on a simple table, seen from a 45-degree angle, draping over the corner",
            "places": {
                room: [
                    "Set for lunch: the cloth is on the table, lightly set for lunch",
                    "Almost empty: the cloth is on the table, with only one bowl of fruit",
                    "Tea time: the cloth is on the table, with a teapot and two glasses at one end",
                ] for room in ("dining", "kitchen")
            },
            "angles": [
                "High three-quarter: a high three-quarter view of the whole table",
                "Top-down: a view from directly above, with the pattern filling most of the frame",
                "Straight-on: a straight view of the long side of the table, showing the drop of the cloth",
                "Through a doorway: seen through an open doorway, with the whole table in view",
            ],
            "details": [
                "Corner fold: a low-angle detail of a corner and its folds",
                "Edge: a close view of the hem, print and weave",
                "Under a plate: a close view of the print beside one plain plate",
            ],
        },
        "dine": {
            "show": "Show the tableware at its real size, large enough in the frame to see its shape and finish.",
            "main": "the product alone on a pale oak table, seen from a 45-degree angle, large in the frame",
            "places": {
                "dining": [
                    "Set table: the product in a simple place setting for two",
                    "Family meal: the product on a table set for a relaxed family meal",
                    "Just the product: the product alone on the table with one folded napkin",
                ],
                "kitchen": [
                    "On the worktop: the product on the worktop, ready to be used",
                    "Being filled: the product on the worktop with fresh food in or beside it",
                ],
            },
            "angles": [
                "45 degrees: a 45-degree view with the product large in the frame",
                "Top-down: a view from directly above",
                "Eye level: a low eye-level view across the table, with the background softly out of focus",
                "High three-quarter: a high three-quarter view of the table, with the product as the clear focus",
            ],
            "details": [
                "Rim: a low-angle detail of the rim and how it catches the light",
                "Surface: a close view of the glaze, glass or metal",
                "Stacked: a close view of the edges of the pieces, stacked or side by side",
            ],
        },
        "drink": {
            "show": "Show the drinkware at its real size, with realistic reflections and transparency.",
            "main": "the product alone on a pale oak table, seen from a 45-degree angle, large in the frame",
            "places": {
                "dining": [
                    "Breakfast: the product on a breakfast table beside fresh bread",
                    "On a tray: the product on a wooden tray, filled with a drink that suits it",
                ],
                "kitchen": [
                    "On the worktop: the product on the worktop beside a kettle",
                    "By the window: the product on the counter beside the window",
                ],
                "living": ["Side table: the product on a small side table beside a chair, with an open book"],
            },
            "angles": [
                "45 degrees: a 45-degree view with the product large in the frame",
                "Eye level: a low eye-level view with the background softly out of focus",
                "Top-down: a view from directly above",
                "Three-quarter: a slightly raised three-quarter view of the setting, with the product as the clear focus",
            ],
            "details": [
                "Rim: a close view of the rim and how it catches the light",
                "Handle: a close view of the handle or side",
                "Surface: a close view of the material and finish",
            ],
        },
        "cook": {
            "show": "Show the product at its real size, clean and ready to use.",
            "main": "the product alone on a pale stone worktop, seen from a 45-degree angle, large in the frame",
            "places": {
                "kitchen": [
                    "On the worktop: the product on the worktop with one or two fresh ingredients",
                    "In use: the product being used for a simple dish, with nobody in the frame",
                    "On a shelf: the product on an open shelf at eye level, with space around it",
                ],
            },
            "angles": [
                "45 degrees: a 45-degree view with the product large in the frame",
                "Eye level: a low eye-level view across the worktop",
                "High three-quarter: a high three-quarter view of the worktop, with the product as the clear focus",
                "Straight-on: a straight view facing the wall behind the worktop",
            ],
            "details": [
                "Lid or handle: a close view of the lid or handle",
                "Material: a close view of the material and finish",
                "Edge: a low-angle detail of the edge and how it catches the light",
            ],
        },
        "bath": {
            "show": "Show the product at its real size, clean and dry.",
            "main": "the product alone on a pale stone ledge, seen from a 45-degree angle, large in the frame",
            "places": {
                "bathroom": [
                    "By the basin: the product beside the basin, with a plain folded towel nearby",
                    "By the bath: the product where it would be used beside the bath or shower",
                    "On a shelf: the product on a shelf or stool, with space around it",
                ],
            },
            "angles": [
                "45 degrees: a 45-degree view with the product large in the frame",
                "Straight-on: a straight view facing the wall",
                "High three-quarter: a high three-quarter view, with the product as the clear focus",
                "Eye level: a low eye-level view with the background softly out of focus",
            ],
            "details": [
                "Material: a close view of the material and finish",
                "Edge: a low-angle detail of the edge or seam",
                "Working part: a close view of the part you touch or use",
            ],
        },
        "other": {
            "show": "Show the product at its real size, the way it would be used at home.",
            "main": "the product alone, seen from a 45-degree angle, large in the frame",
            "places": {room: ["In use: the product where it would naturally be used"] for room in ROOM_LABELS},
            "angles": [
                "45 degrees: a 45-degree view with the product large in the frame",
                "Straight-on: a straight view facing the camera",
                "High three-quarter: a high three-quarter view, with the product as the clear focus",
                "Eye level: a low eye-level view with the background softly out of focus",
            ],
            "details": [
                "Material: a close view of the material and finish",
                "Edge: a low-angle detail of how it is made",
            ],
        },
    },
}

# Where a photo of products that share no room is set: the words for it, and whose settings it uses.
SHARED_ROOMS = {
    "bed_bath": ("a bedroom that opens onto its bathroom through an archway", "bedroom"),
    "living_dining": ("an open living and dining room", "living"),
    "home": ("an open-plan home where the areas connect naturally", "living"),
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


# -- mixing rooms, settings and angles ----------------------------------------

def option_name(line):
    return line.split(":", 1)[0].strip()


def _option_text(line):
    return line.split(":", 1)[-1].strip().rstrip(".")


def rooms_for(kinds):
    """The rooms that suit all these product types, the most usual one first."""
    kinds = list(kinds)
    shared = [room for room in KIND_ROOMS[kinds[0]] if all(room in KIND_ROOMS[k] for k in kinds)]
    if shared:
        return shared
    kind = room_type(kinds)
    return [SHARED_ROOMS[kind][1] if kind in SHARED_ROOMS else kind]


def options_for(templates, kind, room):
    """What can be mixed for one product in one room, as {part: [line, ...]}. `kind` "scene" is a combined photo."""
    source = templates["scene"] if kind == "scene" else templates["kinds"][kind]
    options = {"setting": templates["rooms"][room], "light": templates["lights"]}
    if kind != "scene":
        options["place"] = source["places"][room]
    options["angle"] = source["angles"]
    if kind != "scene":
        options["detail"] = source["details"]
    return {part: [line.strip() for line in lines if line.strip()] for part, lines in options.items()}


def _chosen(templates, kind, mix):
    """The text of each chosen option. One that was edited away falls back to the first."""
    texts = {}
    for part, lines in options_for(templates, kind, mix["room"]).items():
        texts[part] = _option_text(next((line for line in lines if option_name(line) == mix.get(part)), lines[0]))
    return texts


def _product_line(name, look, facts):
    noun = KIND_ROLES[facts["kind"]][0]
    label = "%s, %s" % (name, look) if look and re.search(r"[^\W\d]{3}", look) else name
    material = facts["material"]
    if material and material not in noun and material not in label.lower():
        noun = "%s %s" % (material, noun)
    return "%s (%s). %s" % (label, noun, _facts_sentence(facts))


def _rules(templates, shape):
    return "Rules\n%s\n- Shape: %s, high resolution." % (templates["rules"].strip(), SHAPES[shape])


def _colour_rule(facts=None):
    tone = "In its photo, the fabric measures about %s on average. " % facts["tone"] if facts and facts.get("tone") else ""
    return (
        "Colour matters most, because shoppers choose by it. %sUse a neutral white balance. Every colour in the product "
        "keeps exactly the same hue in light and in shade: only its brightness changes. Warm walls, wood, lamps and "
        "sunlight must not tint it, and it must not drift between cooler and warmer tones across the photo." % tone
    )


def _setting(room, chosen):
    return (
        "%s: %s. Light: %s. Any other furniture and textiles suit this setting but stay plain and quiet, so nothing "
        "competes with the product." % (room[0].upper() + room[1:], chosen["setting"], chosen["light"])
    )


def build_prompt(templates, name, look, facts, mix, shot=None, shape="portrait"):
    """A prompt for all three photos of a product, or for the one at index `shot`."""
    template, chosen = templates["kinds"][facts["kind"]], _chosen(templates, facts["kind"], mix)
    shots = [
        "%s: %s. %s" % (SHOTS[0], template["main"].strip().rstrip("."), templates["plain"].strip()),
        "%s: %s. Camera: %s." % (SHOTS[1], chosen["place"], chosen["angle"]),
        "%s: %s." % (SHOTS[2], chosen["detail"]),
    ]
    if shot is None:
        start = (
            "Create 3 separate photorealistic images of the same product for an online shop. Each one is a full "
            "image of its own: never a collage, grid or split screen."
        )
        lines = ["Image %d. %s" % (n, text) for n, text in enumerate(shots, 1)]
        lines.append("Images 2 and 3 are taken in the same room, with the same light and furniture.")
    else:
        start = "Create one photorealistic image of this product for an online shop."
        lines = ["The shot. %s" % shots[shot]]
        if shot == 2:
            lines.append("The product in this photo: %s." % chosen["place"])
    product = (
        "My product is in the attached product photo: %s The product must look exactly like that photo, with the "
        "same colour, pattern, texture, proportions and details. Don't redesign, recolour or simplify it. If the "
        "photo also shows a swatch card, a logo or an arrow, leave those out. %s"
        % (_product_line(name, look, facts), template["show"].strip())
    )
    parts = [start, product, _colour_rule(facts), "\n".join(lines)]
    if shot != 0:
        setting = _setting("a " + ROOM_LABELS[mix["room"]].lower(), chosen)
        parts.append("%s\n%s" % ("Setting for images 2 and 3" if shot is None else "Setting", setting))
    return "\n\n".join(parts + ["Style\n%s" % templates["look"].strip(), _rules(templates, shape)])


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


def build_scene_prompt(templates, items, mix, shape="square"):
    """A prompt that shows several products together. `items` are in the order of the photos."""
    kinds = [item["facts"]["kind"] for item in items]
    together = all(mix["room"] in KIND_ROOMS[kind] for kind in kinds)
    room = SHARED_ROOMS.get(room_type(kinds), (None,))[0] if not together else None
    room = room or "a " + ROOM_LABELS[mix["room"]].lower()
    chosen, fabrics, lines = _chosen(templates, "scene", mix), 0, []
    for number, item in enumerate(items, 1):
        place = KIND_ROLES[item["facts"]["kind"]][1]
        if item["facts"]["kind"] == "fabric":
            places = FABRIC_PLACES.get(mix["room"], FABRIC_PLACES["living"])
            place = places[fabrics % len(places)]
            fabrics += 1
        tone = item["facts"].get("tone")
        lines.append("Photo %d: %s%s Place it %s." % (
            number, _product_line(item["name"], item["look"], item["facts"]),
            " It measures about %s on average." % tone if tone else "", place,
        ))
    return "\n\n".join([
        "Create one photorealistic interior photo that shows these %d real products together in %s. I attached one "
        "photo of each, in this order." % (len(items), room),
        "\n".join(lines),
        "Each product must look exactly like its own photo, with the same colour, pattern, texture and details. "
        "Don't mix their colours or patterns, don't leave any out, and show each one once unless its place above "
        "says otherwise. From each photo take only the product, not its background, swatch card, logo or arrow.",
        _colour_rule(),
        "Arrange them as a stylist would, so the room makes sense and the products belong together at their real "
        "sizes. Shoppers will tap each product in the photo, so keep every one easy to recognise, in the middle of "
        "the frame, and not hidden behind another. Camera: %s." % chosen["angle"],
        "Setting\n%s" % _setting(room, chosen),
        "Style\n%s" % templates["look"].strip(),
        _rules(templates, shape),
    ])


def valid_templates(data):
    def text(value):
        return isinstance(value, str) and bool(value.strip())

    def lines(value):
        return isinstance(value, list) and all(isinstance(v, str) for v in value) and any(v.strip() for v in value)

    try:
        return (
            isinstance(data["rules"], str) and text(data["look"]) and text(data["plain"]) and lines(data["lights"])
            and set(data["rooms"]) == set(ROOM_LABELS) and all(map(lines, data["rooms"].values()))
            and lines(data["scene"]["angles"]) and set(data["kinds"]) == set(KIND_LABELS)
            and all(
                text(k["show"]) and text(k["main"]) and lines(k["angles"]) and lines(k["details"])
                and set(k["places"]) == set(KIND_ROOMS[kind]) and all(map(lines, k["places"].values()))
                for kind, k in data["kinds"].items()
            )
        )
    except (KeyError, TypeError, AttributeError):
        return False
