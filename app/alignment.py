"""How a section's text is aligned: one choice per section, on every kind.

LLM-COP-128, the back end of LLM-COP-121. Every kind carries text_align
(app/fields.py), a `plain` value with a constrained vocabulary resolved here
and never trusted raw: the precedent app/layouts.py and app/shapes.py set.
The value reaches a class attribute on the public page, so an unrecognised
one must resolve rather than render.

"" IS TODAY'S LOOK, and there is no non-empty default stored anywhere, for
the reasons app/layouts.py gives for its two keys: _migration_20's default
stays a constant, app/seed.py's "" keeps app/sectionlist.py's blank_payload
comparison intact, and "" reproduces the page the install rendered a moment
before the upgrade.

One choice serves PC and phone alike (LLM-COP-121, answer 2). That Tasattu
shows as Vasen on a phone is the stylesheet's rule (LLM-COP-129), never a
stored value: the resolver returns the stored choice as it is. The hero's
text_align aligns the hero section only, though the hero payload also
carries the site-wide keys.

The key carries no FIELD_LABELS entry, so the schema-driven form never draws
a text box for it; the panel's own button row is its editor, and it renders
whatever TEXT_ALIGN_CHOICES names.
"""

# What the panel's alignment row offers, as (value, label) pairs in display
# order — LAYOUT_DESKTOP_CHOICES' shape (app/layouts.py). "" is Oletus,
# today's look (LLM-COP-121, answer 4).
TEXT_ALIGN_CHOICES = [
    ("", "Oletus"),
    ("left", "Vasen"),
    ("center", "Keskitetty"),
    ("right", "Oikea"),
    ("justify", "Tasattu"),
]

_VALUES = tuple(value for value, _label in TEXT_ALIGN_CHOICES)


def resolve_text_align(value):
    """The stored alignment, or "" (Oletus) when it names no known one."""
    # isinstance first, for the reasons resolve_shape (app/shapes.py) gives:
    # an operand whose __eq__ raises (Jinja's StrictUndefined, from a payload
    # short of the key) never reaches the membership test.
    return value if isinstance(value, str) and value in _VALUES else ""
