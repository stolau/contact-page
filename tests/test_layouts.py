"""A split section's PC and phone layout (LLM-COP-89) — app/layouts.py
alone, as pure functions, on the tests/test_shapes.py model.

The resolvers' answers go into a class attribute on the public page, so a
value they pass through unchecked is markup the owner never chose, and one
they raise on is a 500 for every visitor. "" is today's look on both, and
every value the store can hold that is not a choice resolves to it.

Nothing about the PAGE is asserted here; this file owns the decision, not
the rendering of it.
"""

import pytest
from jinja2 import StrictUndefined

from app.layouts import (
    LAYOUT_DESKTOP_CHOICES,
    LAYOUT_PHONE_CHOICES,
    resolve_layout_desktop,
    resolve_layout_phone,
)


def test_the_vocabularies_are_the_drawn_buttons():
    """The values and the Finnish labels the accepted panel drawing names,
    in its order, "" first on both rows."""
    assert LAYOUT_DESKTOP_CHOICES == [
        ("", "Automaattinen"),
        ("full", "Leveä"),
        ("left", "Vasen"),
        ("right", "Oikea"),
    ]
    assert LAYOUT_PHONE_CHOICES == [("", "Allekkain"), ("tabs", "Välilehdet")]


JUNK = ["banana", None, ["left"], {"left": 1}, "LEFT", "TABS", " left", 0, 1.5, ""]


@pytest.mark.parametrize("value", JUNK, ids=repr)
def test_unknown_layout_resolves_to_automatic(value):
    """Junk text, None, a list, a dict, a near-miss in case or space, a
    number and "" all resolve to "" on both resolvers. Planted defect this
    catches: resolve_layout_desktop returning its input unchecked."""
    assert resolve_layout_desktop(value) == ""
    assert resolve_layout_phone(value) == ""


def test_each_choice_resolves_to_itself_and_only_on_its_own_row():
    """Every offered value resolves to itself, so a click is never undone on
    reload; "tabs" is not a PC value and "left" is not a phone value."""
    for value, _label in LAYOUT_DESKTOP_CHOICES:
        assert resolve_layout_desktop(value) == value
    for value, _label in LAYOUT_PHONE_CHOICES:
        assert resolve_layout_phone(value) == value
    assert resolve_layout_desktop("tabs") == ""
    for value in ("full", "left", "right"):
        assert resolve_layout_phone(value) == ""


def test_a_strict_undefined_resolves_rather_than_raises():
    """A payload short of the key hands the filter an Undefined; under
    StrictUndefined every comparison raises, and the isinstance guard is
    what keeps that off the public page."""
    assert resolve_layout_desktop(StrictUndefined(name="layout_desktop")) == ""
    assert resolve_layout_phone(StrictUndefined(name="layout_phone")) == ""
