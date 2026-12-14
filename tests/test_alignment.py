"""A section's text alignment (LLM-COP-128) — app/alignment.py alone, as
pure functions, on the tests/test_layouts.py model, and the key's place in
app/fields.py.

The resolver's answer goes into a class attribute on the public page, so a
value it passes through unchecked is markup the owner never chose, and one it
raises on is a 500 for every visitor. "" is today's look, and every value the
store can hold that is not a choice resolves to it.

Nothing about the PAGE is asserted here; this file owns the decision, not
the rendering of it.
"""

import pytest
from jinja2 import StrictUndefined

from app.alignment import TEXT_ALIGN_CHOICES, resolve_text_align
from app.fields import FIELD_LABELS, FIELDS


def test_the_vocabulary_is_the_answered_choices():
    """The values and the Finnish labels LLM-COP-121's answer 4 names, in
    display order, "" (Oletus, today's look) first."""
    assert TEXT_ALIGN_CHOICES == [
        ("", "Oletus"),
        ("left", "Vasen"),
        ("center", "Keskitetty"),
        ("right", "Oikea"),
        ("justify", "Tasattu"),
    ]


JUNK = [
    "diagonal",
    None,
    {},
    [],
    ["left"],
    {"left": 1},
    "LEFT",
    " center",
    "start",
    0,
    1.5,
    "",
]


@pytest.mark.parametrize("value", JUNK, ids=repr)
def test_alignment_resolver_refuses_unknown(value):
    """Junk text, None, an empty or full dict and list, a near-miss in case
    or space, a CSS value that is not a choice, a number and "" all resolve
    to "". Planted defect this catches: resolve_text_align returning its
    input unchecked."""
    assert resolve_text_align(value) == ""


def test_each_choice_resolves_to_itself():
    """Every offered value resolves to itself, so a click is never undone on
    reload — justify included: Tasattu-on-phone is the stylesheet's rule,
    never the resolver's."""
    for value, _label in TEXT_ALIGN_CHOICES:
        assert resolve_text_align(value) == value


def test_a_strict_undefined_resolves_rather_than_raises():
    """A payload short of the key hands the filter an Undefined; under
    StrictUndefined every comparison raises, and the isinstance guard is
    what keeps that off the public page."""
    assert resolve_text_align(StrictUndefined(name="text_align")) == ""


@pytest.mark.parametrize("kind", list(FIELDS))
def test_text_align_is_last_key_of_every_kind(kind):
    """The key is appended LAST on each of the six kinds, plain, with no
    FIELD_LABELS entry. Planted defect this catches: the key declared above
    `blocks`, which makes validate_payload rewrite every stored payload of
    that kind on its first save and flip its badge to Luonnos — and a
    labelled key, which the generated form would draw as a text box."""
    assert len(FIELDS) == 6
    assert list(FIELDS[kind])[-2:] == ["blocks", "text_align"], kind
    assert FIELDS[kind]["text_align"] == {"type": "plain"}, kind
    assert "text_align" not in FIELD_LABELS.get(kind, {}), kind
