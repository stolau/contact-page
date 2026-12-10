"""The admin strip in real Chrome (LLM-COP-55).

Kind: e2e. The real app on a loopback port, signed in through its own login
form, driven by pressing the strip. tests/test_admin_nav.py proves the
served markup on every admin screen; this file proves what only a browser
can: that Kirjaudu ulos signs out, that leaving an autosaving editor through
the strip keeps the last keystrokes, that the strip raises no CSP violation,
and that it stays on screen at 390 and 768 wide.

Spec addresses: cp-admin-inbox-topbar sign-out.AC3 (and its twin in the
admin-nav region LLM-COP-55 adds to cp-main-edit, cp-main-edit-sections and
cp-main-direct-edit). The specs state no testid; the strip is reached by its
own classes.
"""

import pytest

from tests.browser.conftest import VIEWPORT, hero_draft
from tests.conftest import ADMIN_PASSWORD, ADMIN_USERNAME

SCREENS = ["/muokkaa", "/muokkaa/osiot", "/muokkaa/sivu", "/yllapito/viestit"]

# Armed at CONTEXT level before the first navigation, as
# tests/browser/test_browser_csp.py arms it, so every page this context
# opens records each violation from its first byte.
CAPTURE = """
window.__csp = [];
document.addEventListener("securitypolicyviolation", function (event) {
  window.__csp.push({
    directive: event.violatedDirective,
    blocked: event.blockedURI,
    source: event.sourceFile,
    line: event.lineNumber
  });
});
"""


def sign_in(context, live_app):
    page = context.new_page()
    page.goto(f"{live_app.base_url}/yllapito")
    page.fill("input[name=kayttajatunnus]", ADMIN_USERNAME)
    page.fill("input[name=salasana]", ADMIN_PASSWORD)
    page.click(".login-submit")
    page.wait_for_url(f"{live_app.base_url}/yllapito/alustus")
    return page


def strip_link(page, label):
    return page.locator(".admin-nav a.admin-nav-item", has_text=label)


def field_input(page, label, scope=None):
    """The control under one labelled field of a section form — the panel's
    on /muokkaa, or, given `scope`, an open row's on /muokkaa/osiot."""
    return (
        (scope or page).locator(".section-form .field")
        .filter(has=page.locator(".field-label", has_text=label))
        .locator("input, textarea")
        .first
    )


# --- sign-out.AC3 -------------------------------------------------------------


def test_signing_out_from_the_strip(page, expect, live_app):
    """Kirjaudu ulos posts to /yllapito/kirjaudu-ulos and lands on `/`; the
    session is gone, so the editor sends the owner back to the sign-in
    dialog."""
    page.goto(f"{live_app.base_url}/muokkaa")
    page.click(".admin-nav-signout button")
    page.wait_for_url(f"{live_app.base_url}/")

    page.goto(f"{live_app.base_url}/muokkaa")
    page.wait_for_url(f"{live_app.base_url}/yllapito")
    expect(page.locator(".login-dialog")).to_be_visible()


# --- the pending autosave lands before the strip leaves ---------------------


def test_leaving_the_panel_keeps_the_last_keystrokes(page, expect, live_app):
    """Typed and pressed at once: inside the 2 s debounce
    (autosave.js createAutosave.DELAY), so without edit.js's wait the
    navigation would drop the PUT that never fired."""
    page.goto(f"{live_app.base_url}/muokkaa")
    field_input(page, "Yläotsikko").fill("VIIMEISET NÄPÄYTYKSET")
    strip_link(page, "Viestit").click()
    page.wait_for_url(f"{live_app.base_url}/yllapito/viestit")

    assert hero_draft(live_app)["kicker"] == "VIIMEISET NÄPÄYTYKSET"
    page.goto(f"{live_app.base_url}/muokkaa")
    expect(field_input(page, "Yläotsikko")).to_have_value(
        "VIIMEISET NÄPÄYTYKSET"
    )


def test_leaving_the_section_list_keeps_the_last_keystrokes(
    page, expect, live_app
):
    """The same press on /muokkaa/osiot, with a row's inline editor open:
    sectionlist.js waits for every open row's pending autosave."""
    page.goto(f"{live_app.base_url}/muokkaa/osiot")
    row = page.locator(".section-row[data-kind='hero']")
    row.locator(".row-edit-button").click()
    editor = row.locator(".expanded-editor")
    expect(editor).to_be_visible()
    field_input(page, "Yläotsikko", editor).fill("RIVIN NÄPÄYTYKSET")
    strip_link(page, "Viestit").click()
    page.wait_for_url(f"{live_app.base_url}/yllapito/viestit")

    assert hero_draft(live_app)["kicker"] == "RIVIN NÄPÄYTYKSET"


def test_a_failed_save_keeps_the_owner_on_the_panel(page, expect, live_app):
    """The other half: a save the server refuses leaves draft and lastSaved
    apart, and then a press in the strip does not leave — the owner stays
    with the panel's own error note rather than losing the text."""
    page.goto(f"{live_app.base_url}/muokkaa")
    # Past the field's cap. The input's maxlength would stop a person
    # typing it, so it is lifted first: the refusal under test is the
    # draft route's own (400), not the browser's.
    title = field_input(page, "Pääotsikko")
    title.evaluate("e => e.removeAttribute('maxlength')")
    title.fill("x" * 500)
    with page.expect_response("**/api/sections/*/draft") as answer:
        strip_link(page, "Viestit").click()
    assert answer.value.status == 400
    expect(page.locator(".section-form .form-errors").first).to_be_visible()
    assert page.url == f"{live_app.base_url}/muokkaa"


# --- the strip raises no CSP violation --------------------------------------


@pytest.fixture
def watched(browser, live_app):
    context = browser.new_context(viewport=VIEWPORT)
    context.add_init_script(CAPTURE)
    page = sign_in(context, live_app)
    yield page
    context.close()


def test_the_violation_capture_actually_captures(watched, live_app):
    """The positive control: a style attribute set on the strip is refused
    (style-src-attr 'none') and lands in window.__csp. Without it, an empty
    list below could mean the listener never ran."""
    watched.goto(f"{live_app.base_url}/yllapito/viestit")
    watched.evaluate(
        "document.querySelector('.admin-nav').setAttribute('style', 'margin:0')"
    )
    watched.wait_for_function("window.__csp.length > 0")
    directives = [v["directive"] for v in watched.evaluate("window.__csp")]
    assert any(d.startswith("style-src") for d in directives), directives


@pytest.mark.parametrize("path", SCREENS)
def test_the_strip_raises_no_csp_violation(watched, expect, live_app, path):
    watched.goto(f"{live_app.base_url}{path}")
    # The strip really rendered under its own stylesheet: the current item's
    # pill is drawn, which admin-nav.css alone does.
    current = watched.locator('.admin-nav [aria-current="page"]')
    expect(current).to_be_visible()
    assert current.evaluate("e => getComputedStyle(e).fontWeight") == "700"
    assert watched.evaluate("window.__csp") == [], path


# --- it fits at 390 and 768 ---------------------------------------------------


@pytest.mark.parametrize("width", [390, 768])
@pytest.mark.parametrize("path", SCREENS)
def test_the_strip_fits_narrow_widths(page, expect, live_app, path, width):
    """Every strip item and Kirjaudu ulos has a box inside the viewport, and
    the strip adds no horizontal overflow.

    Measured against the same page with the strip removed, not against the
    viewport alone: /muokkaa and /muokkaa/osiot are already wider than 390
    on the base (their .edit-topbar does not wrap; 528 and 476 px measured
    before this change), which no strip can fix and this test must not hide.
    """
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{live_app.base_url}{path}")
    expect(page.locator(".admin-nav")).to_be_visible()

    boxes = page.evaluate("""() => Array.from(document.querySelectorAll(
        '.admin-nav .admin-nav-item, .admin-nav-signout button'
    )).map(e => { const r = e.getBoundingClientRect();
                  return [e.textContent.trim(), r.left, r.right, r.width, r.height]; })""")
    assert [b[0] for b in boxes] == [
        "Paneeli", "Sivu", "Osiot", "Viestit", "Kirjaudu ulos"
    ]
    for text, left, right, w, h in boxes:
        assert w > 0 and h > 0, (path, width, text)
        assert left >= 0 and right <= width, (path, width, text, left, right)

    with_strip = page.evaluate("document.documentElement.scrollWidth")
    without = page.evaluate("""() => {
        document.querySelector('.admin-nav').remove();
        return document.documentElement.scrollWidth; }""")
    assert with_strip <= max(width, without), (path, width, with_strip, without)
