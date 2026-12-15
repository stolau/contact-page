"""A section's blocks: the one declaration of what a section may hold, and
in what order (LLM-COP-105, the back end of LLM-COP-101).

Every kind carries `blocks` (app/fields.py), appended last. It is either
null or a list:

  null   the section's built-in layout — today's macros, unchanged. The
         seed and _migration_19 write null, so no published byte moves until
         the owner edits that section and publishes. null, never [], because
         an owner who deletes every block must get an empty section and not
         the built-in one back.
  list   the owner's blocks, drawn in that order.

A block is an object with a `type`, then that type's keys in BLOCK_TYPES'
order. `{"type": "field", "name": <element>}` stands for one of today's
elements: it is referenced by name and never copied, so its text stays in
its own key and the existing editors, the direct-edit binding and the
show/hide switch (`hidden`, which nothing here reads or writes) keep working
on it. Deleting a built-in element removes only its field block; re-inserting
`{"type": "field", "name": ...}` brings it back with its text unchanged.

The pictures are field blocks too (LLM-COP-154, the back end of LLM-COP-145):
the hero's `portrait` and each band's `image`, named by their key, so the
reference stays in that key and app/images.py counts it as before. V1 draws
the portrait where its block sits in the hero; V2 draws a band's picture in
its own half while the list holds its block. _migration_21 gave every stored
list its picture's block where the page drew it.

The other eight types (LLM-COP-101, Q1) carry their own content. They have
no show/hide switch: a new block is deleted instead (Q2).

This module is the vocabulary, the way app/layouts.py holds the layouts:
validate_blocks reads it on the draft write, the /muokkaa bootstrap ships it
to the panel, and the templates draw what it allows.
"""

from .fields import ANCHORS, HIDEABLE
from .sanitize import _safe_href, sanitize_rich

# Where a button leads (LLM-COP-101, Q3), and what its href then holds. A
# section, email or url button whose href is "" is kept as "not set yet" (the
# owner's answer on LLM-COP-105): the section saves, and the page does not
# draw the button until it is filled. A non-empty href must pass its rule.
#   contact  ""            opens the contact dialog; no href
#   section  an ANCHORS key  the page builds "#<anchor>" at render
#   phone    the number as typed; app/telephone.py's tel_href decides at
#            render, as it does for the contact card's number
#   email    an address; "mailto:" + it must pass _safe_href and hold "@"
#   url      a web address; _safe_href, and http or https only
BUTTON_TARGETS = ("contact", "section", "phone", "email", "url")

# Each type's keys after `type`, in the order a clean block is rebuilt in —
# the serialization convention, so a no-op save stays byte-identical. A
# descriptor's "type" is how the value is checked:
#   plain    a str, at most "cap" characters where a cap is given
#   rich     a str, reduced by sanitize_rich
#   element  a name from ELEMENTS[kind], at most once per list
#   target   one of "choices", which is BUTTON_TARGETS
#   href     a link's href: "" (not set yet) or anything _safe_href accepts,
#            stored normalized
#   by_target  a button's href, whose rule is its target's (see _button_href)
#   list     a list of str, at most "cap" items
BLOCK_TYPES = {
    "field": {"name": {"type": "element"}},
    "heading": {"text": {"type": "plain", "cap": 120}},
    "text": {"text": {"type": "rich"}},
    "button": {
        "text": {"type": "plain", "cap": 60},
        "target": {"type": "target", "choices": BUTTON_TARGETS},
        "href": {"type": "by_target"},
    },
    "link": {
        "text": {"type": "plain", "cap": 60},
        "href": {"type": "href"},
    },
    "picture": {"image": {"type": "plain"}, "alt": {"type": "plain"}},
    "list": {"items": {"type": "list", "cap": 50}},
    "phone": {"text": {"type": "plain"}},
    "email": {"text": {"type": "plain"}},
}

MAX_BLOCKS = 40

# The element names a field block may name, per kind: HIDEABLE's, without
# hero's header_contact (the page header's button, which stays a switch and
# is not in any section's flow), plus yhteydenotto's availability notice,
# which is an element on the page but has its own Ilmoitus toggle rather
# than a `hidden` entry. The hero's portrait and each band's image are
# elements (LLM-COP-154); the hero's background, alt texts, crops, layouts,
# the site-wide hero keys, notice_on, form_off and the dialog's labels are
# not.
ELEMENTS = {
    kind: tuple(name for name in names if name != "header_contact")
    + (("notice",) if kind == "yhteydenotto" else ())
    for kind, names in HIDEABLE.items()
}

# Today's order of each kind's elements, as app/templates/page.html's
# built-in macro draws them — the list the panel writes on the first edit of
# an untouched section, so on V1 that edit changes only what the owner
# changed (LLM-COP-101, decision 4); V2 draws yhteydenotto's caveat and send
# button before phone and email, and its edited contact card is redrawn in
# one column in this order (Q4). Every element, each once
# (tests/test_blocks.py holds it to the template). The hero's portrait is
# first, where V1 draws it; a band's image follows its label, though no look
# draws it at its index yet (V2 draws it in the picture half).
DEFAULT_ORDER = {
    "hero": (
        "portrait",
        "kicker",
        "title",
        "subtitle",
        "ingress",
        "ingress_mobile",
        "facts",
        "contact_label",
        "services_label",
        "credentials",
    ),
    "tietoa": ("section_label", "image", "nostolause", "leipäteksti", "facts"),
    "palvelut": ("section_label", "image", "services", "more_label"),
    "vastaanottoajat": ("section_label", "image", "days", "booking_note"),
    "yhteydenotto": (
        "section_label",
        "body",
        "notice",
        "phone",
        "email",
        "caveat",
        "send_label",
    ),
    "sijainti": ("section_label", "image", "address"),
}

# Validation messages are data, as in app/sanitize.py. A message about one
# block starts "lohko <n>: ", n counted from 1 — the block's position in the
# list, so the panel can mark that row.
_ERROR_LIST = "arvon on oltava lista tai null"
_ERROR_BLOCK = "lohkon on oltava olio"
_ERROR_TYPE = "tuntematon lohkotyyppi"
_ERROR_KEYS = "lohkon kentät eivät vastaa sen tyyppiä"
_ERROR_TEXT = "arvon on oltava tekstiä"
_ERROR_ELEMENT = "osiossa ei ole tätä elementtiä"
_ERROR_DUPLICATE = "elementti on jo listassa"
_ERROR_TARGET = "tuntematon painikkeen kohde"
_ERROR_HREF = "osoite ei kelpaa"
_ERROR_ITEMS = "listan alkioiden on oltava tekstiä"


def _over_cap(cap):
    return f"enintään {cap} merkkiä"


def _block_error(index, message):
    return f"lohko {index + 1}: {message}"


def _button_href(target, href):
    """The clean href for a button with this target, or None to refuse."""
    if target == "contact":
        return href if href == "" else None
    if href == "":
        # Not set yet: kept, and not drawn (see BUTTON_TARGETS). Phone takes
        # any text anyway.
        return href
    if target == "section":
        return href if href in ANCHORS else None
    if target == "phone":
        return href
    if target == "email":
        safe = _safe_href("mailto:" + href)
        if safe is None or "@" not in safe:
            return None
        # The checked string is the stored one, _safe_href's own rule.
        return safe[len("mailto:"):]
    # url
    safe = _safe_href(href)
    if safe is None:
        return None
    scheme, colon, _ = safe.partition(":")
    if not colon or scheme.lower() not in ("http", "https"):
        return None
    return safe


def _validate_value(descriptor, value):
    """One non-href key of a block: (clean value, error message or None)."""
    kind = descriptor["type"]
    if kind == "list":
        if not isinstance(value, list):
            return None, _ERROR_LIST
        if not all(isinstance(item, str) for item in value):
            return None, _ERROR_ITEMS
        if len(value) > descriptor["cap"]:
            return None, f"enintään {descriptor['cap']} kohtaa"
        return list(value), None
    if not isinstance(value, str):
        return None, _ERROR_TEXT
    if kind == "rich":
        return sanitize_rich(value), None
    if kind == "href":
        if value == "":
            # Not set yet, as for a button (see BUTTON_TARGETS).
            return value, None
        safe = _safe_href(value)
        return (safe, None) if safe is not None else (None, _ERROR_HREF)
    if "cap" in descriptor and len(value) > descriptor["cap"]:
        return None, _over_cap(descriptor["cap"])
    return value, None


def _validate_block(kind, block, seen):
    """One block: (clean block, error message or None). `seen` collects the
    element names field blocks have named so far."""
    if not isinstance(block, dict):
        return None, _ERROR_BLOCK
    # isinstance first: an unhashable type value ([] or {}) must refuse,
    # never raise out of the dict lookup.
    block_type = block.get("type")
    shape = BLOCK_TYPES.get(block_type) if isinstance(block_type, str) else None
    if shape is None:
        return None, _ERROR_TYPE
    if set(block) != {"type", *shape}:
        return None, _ERROR_KEYS
    clean = {"type": block["type"]}
    for key, descriptor in shape.items():
        value = block[key]
        if descriptor["type"] == "element":
            if not isinstance(value, str) or value not in ELEMENTS[kind]:
                return None, _ERROR_ELEMENT
            if value in seen:
                return None, _ERROR_DUPLICATE
            seen.add(value)
            clean[key] = value
        elif descriptor["type"] == "target":
            if not isinstance(value, str) or value not in descriptor["choices"]:
                return None, _ERROR_TARGET
            clean[key] = value
        elif descriptor["type"] == "by_target":
            # `target` is declared before `href`, so it is already clean.
            if not isinstance(value, str):
                return None, _ERROR_TEXT
            href = _button_href(clean["target"], value)
            if href is None:
                return None, _ERROR_HREF
            clean[key] = href
        else:
            clean[key], error = _validate_value(descriptor, value)
            if error:
                return None, error
    return clean, None


def validate_blocks(kind, value):
    """Validate one section's `blocks` value.

    Returns (clean, error): error is one message naming the first refused
    block's position ("lohko 3: ..."), or a message about the value as a
    whole, and clean is None whenever error is set. null is accepted and
    kept as None; a list is rebuilt block by block in BLOCK_TYPES' key order
    with rich text sanitized. Nothing is mutated.
    """
    if value is None:
        return None, None
    if not isinstance(value, list):
        return None, _ERROR_LIST
    if len(value) > MAX_BLOCKS:
        return None, _block_error(MAX_BLOCKS, f"enintään {MAX_BLOCKS} lohkoa")
    clean = []
    seen = set()
    for index, block in enumerate(value):
        item, error = _validate_block(kind, block, seen)
        if error:
            return None, _block_error(index, error)
        clean.append(item)
    return clean, None
