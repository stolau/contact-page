"""How a split section is laid out: one choice for PC, one for a phone.

LLM-COP-89, the back end of LLM-COP-84. The four split kinds — tietoa,
palvelut, vastaanottoajat, sijainti — carry layout_desktop and layout_phone
(app/fields.py), two `plain` values with a constrained vocabulary resolved
here and never trusted raw: the precedent app/shapes.py, app/styles.py and
app/notice.py already set. The value reaches a class attribute on the public
page, so an unrecognised one must resolve rather than render.

"" IS TODAY'S LOOK on both, and there is no non-empty default stored
anywhere, for the reasons app/shapes.py gives for image_shape: _migration_18's
default stays a constant, app/seed.py's "" keeps app/sectionlist.py's
blank_payload comparison intact, and "" reproduces the page the install
rendered a moment before the upgrade — the positional alternation on PC and
the stacked halves on a phone.

Neither key carries a FIELD_LABELS entry, so the schema-driven form never
draws a text box for them; the panel's own button rows are their editor, and
they render whatever the two CHOICES lists below name.

A phone has two choices only: the order of the halves is fixed (LLM-COP-84,
answer 4), so a picture-left or picture-right choice would mean nothing on a
screen that shows one half at a time.
"""

# What the panel's PC row offers, as (value, label) pairs in display order —
# SHAPE_CHOICES' shape (app/shapes.py). "" is the automatic alternation.
LAYOUT_DESKTOP_CHOICES = [
    ("", "Automaattinen"),
    ("full", "Leveä"),
    ("left", "Vasen"),
    ("right", "Oikea"),
]

# What the panel's phone row offers. "" is the halves stacked, text first;
# "tabs" puts the picture one tap away.
LAYOUT_PHONE_CHOICES = [
    ("", "Allekkain"),
    ("tabs", "Välilehdet"),
]

_DESKTOP_VALUES = tuple(value for value, _label in LAYOUT_DESKTOP_CHOICES)
_PHONE_VALUES = tuple(value for value, _label in LAYOUT_PHONE_CHOICES)


def _resolve(value, values):
    # isinstance first, for the reasons resolve_shape (app/shapes.py) gives:
    # it survives the day the vocabulary becomes a set or a dict, and an
    # operand whose __eq__ raises (Jinja's StrictUndefined, from a payload
    # short of the key) never reaches the membership test.
    return value if isinstance(value, str) and value in values else ""


def resolve_layout_desktop(value):
    """The stored PC layout, or "" (automatic) when it names no known one."""
    return _resolve(value, _DESKTOP_VALUES)


def resolve_layout_phone(value):
    """The stored phone layout, or "" (stacked) when it names no known one."""
    return _resolve(value, _PHONE_VALUES)
