"""The admin strip in real Chrome (LLM-COP-55).

Kind: e2e. The real app on a loopback port, signed in through its own login
form, driven by pressing the strip. tests/test_admin_nav.py proves the
served markup on every admin screen; this file proves what only a browser
can: that Kirjaudu ulos signs out, that leaving an autosaving editor through
the strip keeps the last keystrokes, that the strip raises no CSP violation,
that it stays on screen at 390 and 768 wide, and that the direct-edit bar,
grown by it, covers nothing.

Spec addresses: cp-admin-inbox-topbar sign-out.AC3 (and its twin in the
admin-nav region LLM-COP-55 adds to cp-main-edit, cp-main-edit-sections and
cp-main-direct-edit). The specs state no testid; the strip is reached by its
own classes.
"""

import pytest

from tests.browser.conftest import (
    V2_STYLESHEET,
    VIEWPORT,
    hero_draft,
    set_hero_draft_style,
)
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


def test_the_section_list_waits_for_the_row_save_to_land(
    page, expect, live_app
):
    """The wait itself, not only the flush: the row's PUT is held at the
    network, and while it is held the strip press must not leave. Without
    this, a handler that sends the save and leaves at once would pass the
    keystroke test above whenever the request happened to reach the server
    before the page unloaded."""
    held = []
    page.route("**/api/sections/*/draft", lambda route: held.append(route))

    page.goto(f"{live_app.base_url}/muokkaa/osiot")
    row = page.locator(".section-row[data-kind='hero']")
    row.locator(".row-edit-button").click()
    editor = row.locator(".expanded-editor")
    expect(editor).to_be_visible()
    field_input(page, "Yläotsikko", editor).fill("PIDÄTETTY")
    with page.expect_request("**/api/sections/*/draft"):
        strip_link(page, "Viestit").click()
    assert len(held) == 1
    # An absence can only be shown over time: a handler that does not wait
    # navigates on the same tick as the click, long before this elapses.
    page.wait_for_timeout(1000)
    assert page.url == f"{live_app.base_url}/muokkaa/osiot"

    held[0].continue_()
    page.wait_for_url(f"{live_app.base_url}/yllapito/viestit")
    assert hero_draft(live_app)["kicker"] == "PIDÄTETTY"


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

# Whether `e` is drawn where it is and nothing covers it: a non-zero box
# wholly inside the viewport, and the browser's own hit test at its centre
# lands on it or inside it. What the owner's finger asks, without scrolling.
REACHABLE = """e => {
    const r = e.getBoundingClientRect();
    const hit = document.elementFromPoint(
        r.left + r.width / 2, r.top + r.height / 2);
    return {
        text: e.textContent.trim(),
        cls: String(e.className),
        box: [r.left, r.top, r.right, r.bottom],
        inside: r.width > 0 && r.height > 0 && r.left >= 0 && r.top >= 0
            && r.right <= innerWidth && r.bottom <= innerHeight,
        hit: !!hit && (hit === e || e.contains(hit)),
        on: hit ? hit.tagName + '.' + hit.className : null
    };
}"""


@pytest.mark.parametrize("width", [390, 768])
@pytest.mark.parametrize("path", SCREENS)
def test_the_strip_fits_narrow_widths(page, expect, live_app, path, width):
    """On a fresh load, with nothing scrolled, every strip item and Kirjaudu
    ulos is on screen and is what a press at its centre reaches.

    Nothing is scrolled into view first: the page and every list are
    asserted at scroll 0, so an item pushed out sideways, clipped by an
    overflow box or covered by another element is a failure, never a thing
    a scroll could rescue.

    Overflow is measured against the same page with the strip removed, not
    against the viewport alone: /muokkaa and /muokkaa/osiot are already wider
    than 390 on the base (their .edit-topbar does not wrap; 528 and 476 px
    measured before this change), which no strip can fix and this test must
    not hide.
    """
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{live_app.base_url}{path}")
    expect(page.locator(".admin-nav-signout button")).to_be_visible()

    assert page.evaluate("window.scrollX") == 0
    assert page.evaluate("""() => Array.from(
        document.querySelectorAll('.admin-nav-items'), e => e.scrollLeft)
    """) == [0]

    found = page.locator(
        ".admin-nav .admin-nav-item, .admin-nav-signout button"
    ).evaluate_all(f"els => els.map({REACHABLE})")
    assert [f["text"] for f in found] == [
        "Paneeli", "Sivu", "Osiot", "Viestit", "Kirjaudu ulos"
    ]
    for f in found:
        assert f["inside"] and f["hit"], (path, width, f)

    with_strip = page.evaluate("document.documentElement.scrollWidth")
    without = page.evaluate("""() => {
        document.querySelector('.admin-nav').remove();
        return document.documentElement.scrollWidth; }""")
    assert with_strip <= max(width, without), (path, width, with_strip, without)


# --- the direct-edit bar grows, and the page starts below it ----------------


def covered(page):
    """What the fixed .direct-topbar may cover, read at the current scroll:
    the bar against the public header, the body's top padding against the
    bar, and every visible link and button in .site-header."""
    return page.evaluate(f"""() => {{
        const bar = document.querySelector('.direct-topbar')
            .getBoundingClientRect();
        const header = document.querySelector('.site-header');
        return {{
            scrolled: window.scrollY,
            bar: bar.bottom,
            barHeight: bar.height,
            header: header.getBoundingClientRect().top,
            padding: parseFloat(getComputedStyle(document.body).paddingTop),
            controls: Array.from(header.querySelectorAll('a, button'))
                .filter(e => e.getClientRects().length
                    && getComputedStyle(e).visibility === 'visible')
                .map({REACHABLE}),
        }};
    }}""")


def assert_covers_nothing(page, label):
    top = covered(page)
    assert top["scrolled"] == 0, (label, top)
    assert top["bar"] <= top["header"] + 0.5, (label, top)
    assert top["padding"] >= top["barHeight"] - 0.5, (label, top)
    assert top["controls"], (label, "no control in .site-header")
    for control in top["controls"]:
        assert control["hit"], (label, control)

    page.evaluate("window.scrollTo(0, 600)")
    scrolled = covered(page)
    # Unscrolled, the header is not yet under the bar: a page too short to
    # scroll would pass for the wrong reason.
    assert scrolled["scrolled"] > 0, (label, scrolled)
    assert scrolled["bar"] <= scrolled["header"] + 0.5, (label, scrolled)
    # .header-contact among them wherever it is shown (not at 390).
    assert scrolled["controls"], (label, "no control in .site-header")
    for control in scrolled["controls"]:
        assert control["hit"], (label, control)
    page.evaluate("window.scrollTo(0, 0)")


@pytest.mark.parametrize("skin", ["v1", "v2"])
@pytest.mark.parametrize("width", [768, 390])
def test_the_direct_edit_bar_covers_nothing(
    page, expect, live_app, skin, width
):
    """The bar wraps at 768 and 390 and grows (the author's 2026-12-11
    decision on LLM-COP-55); direct-edit.js measures it, and direct-edit.css
    moves the body's top padding and the sticky header's `top` by that
    height. So nothing at the top of the page sits under the bar at scroll 0,
    and once scrolled the header still ends below it, every control in it
    answering its own press — .header-contact among them where it is shown
    (the misclick LLM-COP-11 measured: it resolved to Poistu and threw the
    owner out of edit mode).

    Then the same page is resized 1440 -> `width` in place, with no reload:
    a height written once at boot would still hold the one-row bar."""
    set_hero_draft_style(live_app, skin)
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{live_app.base_url}/muokkaa/sivu")
    expect(page.locator(V2_STYLESHEET)).to_have_count(1 if skin == "v2" else 0)
    expect(page.locator(".admin-nav-signout button")).to_be_visible()
    assert_covers_nothing(page, (skin, width, "load"))

    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(f"{live_app.base_url}/muokkaa/sivu")
    expect(page.locator(".admin-nav-signout button")).to_be_visible()
    one_row = covered(page)["barHeight"]
    page.set_viewport_size({"width": width, "height": 900})
    # A ResizeObserver reports in the frame after layout; two frames is
    # past it.
    page.evaluate("""() => new Promise(done => requestAnimationFrame(
        () => requestAnimationFrame(done)))""")
    grown = covered(page)["barHeight"]
    assert grown > one_row, (skin, width, one_row, grown)
    assert_covers_nothing(page, (skin, width, "resized"))


# --- Kirjaudu ulos sits last, as drawn ---------------------------------------


@pytest.mark.parametrize("path,before", [
    ("/muokkaa/sivu", ".direct-poistu"),
    ("/yllapito/viestit", ".site-header > a.button"),
])
def test_kirjaudu_ulos_is_last_in_the_bar(page, expect, live_app, path, before):
    """At 1440, as the accepted designs draw it: after Esikatsele and Poistu
    on /muokkaa/sivu (design 0632d26a…), after Etusivulle in the inbox
    (design eebc8611…), and with the four items still beside the title."""
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(f"{live_app.base_url}{path}")
    sign_out = page.locator(".admin-nav-signout button")
    expect(sign_out).to_be_visible()
    out = sign_out.bounding_box()
    other = page.locator(before).bounding_box()
    items = page.locator(".admin-nav-items").bounding_box()
    assert out["x"] >= other["x"] + other["width"], (out, other)
    assert items["x"] < 400, items
