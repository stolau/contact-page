"""The phone's Teksti | Kuva switch on a split band, in a real Chrome
(LLM-COP-84) — app/static/halves.js over the public V2 page.

The server's half is proved in tests/test_page_v2.py: a band whose owner
chose Välilehdet is served with its two halves as role="tabpanel" and a
role="tablist" carrying `hidden`. Everything after that is the script's and
the stylesheet's, and only a browser runs either: which half is drawn at
390, what a tap and an arrow key do, that nothing of it survives at 1440 or
after the window widens, and that a page whose script never ran still shows
both halves.

EVERY "IS IT DRAWN" QUESTION READS getComputedStyle(...).display, the rule
tests/browser/test_browser_hidden.py states: an author `display:` beats the
UA sheet's [hidden] rule, so the attribute alone says nothing about the
screen.

The band is tietoa, planted through the store in both columns (the
public page reads `published`), with the V2 skin, because its picture half
is never empty — the placeholder fills it — so the switch is drawn on a
seeded install with nothing uploaded. No login: this is the visitor's page.
"""

import pytest

from tests.browser.conftest import V2_STYLESHEET
from tests.conftest import edit_published_payload

PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1440, "height": 900}

TABLIST = "#tietoa .v2-band-tabs"
TEXT_TAB = "#tietoa-teksti-tab"
PICTURE_TAB = "#tietoa-kuva-tab"
TEXT_PANEL = "#tietoa-teksti"
PICTURE_PANEL = "#tietoa-kuva"


def display(page, selector):
    return page.locator(selector).evaluate("el => getComputedStyle(el).display")


def drawn(page, selector):
    """Laid out with a box, as the browser computed it."""
    return page.locator(selector).evaluate(
        "el => getComputedStyle(el).display !== 'none'"
        " && el.getBoundingClientRect().height > 0"
    )


@pytest.fixture
def tabs_page(browser, live_app):
    """A fresh, signed-out context on the public page, with tietoa set to
    Välilehdet and the page on V2 — asserted, because an unknown style falls
    back to V1 silently and V1 has no switch."""
    edit_published_payload(live_app, "hero", lambda p: p.update(style="v2"))
    edit_published_payload(
        live_app, "tietoa", lambda p: p.update(layout_phone="tabs")
    )
    contexts = []

    def open_page(viewport, script=True):
        context = browser.new_context(viewport=viewport)
        contexts.append(context)
        page = context.new_page()
        if not script:
            # The file itself refused, so the page is what a visitor whose
            # script failed to load would get.
            page.route("**/static/halves.js", lambda route: route.abort())
        page.goto(f"{live_app.base_url}/")
        assert page.locator(V2_STYLESHEET).count() == 1, "not the V2 skin"
        assert page.locator(TABLIST).count() == 1, "no switch was served"
        return page

    yield open_page
    for context in contexts:
        context.close()


def test_phone_switch(tabs_page, expect):
    """At 390 the switch is drawn with Teksti selected and the copy shown;
    a tap on Kuva shows the picture and hides the copy; ArrowLeft from Kuva
    moves back to Teksti and takes focus with it. Home and End are the
    pattern's other two keys and are asked too.

    Planted defect this catches: the keydown handler missing (ArrowLeft
    leaves Kuva selected)."""
    page = tabs_page(PHONE)

    expect(page.locator(TABLIST)).not_to_have_attribute("hidden", "")
    assert drawn(page, TABLIST)
    expect(page.locator(TEXT_TAB)).to_have_attribute("aria-selected", "true")
    expect(page.locator(PICTURE_TAB)).to_have_attribute("aria-selected", "false")
    assert drawn(page, TEXT_PANEL)
    assert display(page, PICTURE_PANEL) == "none"

    # The label leads the band while the switch is shown, above the switch.
    label_top = page.locator("#tietoa .v2-section-label").bounding_box()["y"]
    tabs_top = page.locator(TABLIST).bounding_box()["y"]
    assert label_top < tabs_top

    page.click(PICTURE_TAB)
    expect(page.locator(PICTURE_TAB)).to_have_attribute("aria-selected", "true")
    expect(page.locator(TEXT_TAB)).to_have_attribute("aria-selected", "false")
    assert drawn(page, PICTURE_PANEL)
    assert display(page, TEXT_PANEL) == "none"
    # The selected tab is the one Tab reaches; the other is out of the order.
    expect(page.locator(PICTURE_TAB)).to_have_attribute("tabindex", "0")
    expect(page.locator(TEXT_TAB)).to_have_attribute("tabindex", "-1")

    page.focus(PICTURE_TAB)
    page.keyboard.press("ArrowLeft")
    expect(page.locator(TEXT_TAB)).to_have_attribute("aria-selected", "true")
    expect(page.locator(TEXT_TAB)).to_be_focused()
    assert drawn(page, TEXT_PANEL)
    assert display(page, PICTURE_PANEL) == "none"

    page.keyboard.press("End")
    expect(page.locator(PICTURE_TAB)).to_have_attribute("aria-selected", "true")
    page.keyboard.press("Home")
    expect(page.locator(TEXT_TAB)).to_have_attribute("aria-selected", "true")


def test_switch_absent_on_desktop_and_after_resize(tabs_page, expect):
    """At 1440 no tab is drawn and both halves are; and a phone that picked
    Kuva and then widened to 1440 gets both halves back, with the switch
    gone, rather than a PC grid with one empty column.

    Planted defect this catches: the script leaving `hidden` on the copy
    panel when the media query stops matching."""
    page = tabs_page(DESKTOP)
    assert display(page, TABLIST) == "none"
    assert drawn(page, TEXT_PANEL)
    assert drawn(page, PICTURE_PANEL)

    page.set_viewport_size(PHONE)
    expect(page.locator(TABLIST)).not_to_have_attribute("hidden", "")
    page.click(PICTURE_TAB)
    expect(page.locator(TEXT_PANEL)).to_have_attribute("hidden", "")

    page.set_viewport_size(DESKTOP)
    expect(page.locator(TEXT_PANEL)).not_to_have_attribute("hidden", "")
    expect(page.locator(TABLIST)).to_have_attribute("hidden", "")
    assert display(page, TABLIST) == "none"
    assert drawn(page, TEXT_PANEL)
    assert drawn(page, PICTURE_PANEL)


def test_without_script_halves_stack(tabs_page):
    """halves.js refused: at 390 both halves are drawn, stacked, and the
    switch — served `hidden` — is not, which is also the proof that its
    `display: flex` has a [hidden] companion.

    Planted defect this catches: the copy panel rendered `hidden` by the
    server, which would leave a visitor without the script no text."""
    page = tabs_page(PHONE, script=False)
    assert display(page, TABLIST) == "none"
    assert drawn(page, TEXT_PANEL)
    assert drawn(page, PICTURE_PANEL)
    picture = page.locator(PICTURE_PANEL).bounding_box()
    text = page.locator(TEXT_PANEL).bounding_box()
    assert picture["y"] + picture["height"] <= text["y"], "not stacked"
