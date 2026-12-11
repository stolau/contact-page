"""Source-text fences over app/static/direct-edit.css (LLM-COP-11).

Two occlusions were measured in real Chrome 142 and fixed by one declaration
each; two of the four assertions here fence those fixes, and the other two
fence decisions that are *already* correct and that a future reader is
actively invited to get wrong. Each test says in its own docstring which kind
it is, because "all four go red on revert" would be false and a fence nobody
trusts is worse than no fence:

* R1 and R2 are REGRESSION fences. Neither declaration exists in the file
  before this unit, so both fail on revert. R2 was rewritten by LLM-COP-55:
  the header's offset now reads the top bar's measured height.
* F1 and F2 are FORWARD fences. Their value is entirely in the edit they
  stop next. F2 passes on the pre-change file; F1 was rewritten by
  LLM-COP-55 to fence the measured top padding, which that unit introduced,
  see its docstring.
* F3 (LLM-COP-57) is a FORWARD fence too, and reads two more stylesheets:
  every custom property this file reads must be declared on both skins,
  style.css for V1 and style-v2.css for V2.

Source-text assertions are precedented at tests/test_wizard.py:632-659 and
carry that precedent's limitation: pytest drives a test client that executes
no CSS and paints nothing, so this file proves the declarations SHIP, never
that they RESOLVE. The geometry they were derived from — clipped pixels, hit
targets, the footer's 83px under the publish bar — was measured in a browser
during the run-for-real phase and is recorded in the CSS comments and the PR
body, which is the only place that evidence can live.

_rules() below is a structural brace walker, NOT a CSS parser. It knows about
comments, brace depth, at-rules and comma groups, and nothing else. It would
need extending for nested CSS, @supports, or a selector carrying a comma
inside parentheses (`:not(a, b)`) — none of which this file uses today.
"""

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"

MEDIA_PHONE = "@media (max-width: 720px)"


def _rules(source):
    """Every style rule in `source` as (at_rules, selectors, declarations_text).

    A structural walk, and the four rules it implements are each here because
    the naive version produces a FALSE FAILURE on this particular file:

    1. Comments are stripped first. The file opens with a nine-line contract
       comment and carries several more, and their prose contains both braces
       and the word `body.direct-edit`.
    2. A prelude is the text since the last `{`, `}` or `;` — so declarations
       inside a block are discarded rather than mistaken for selectors.
    3. A prelude starting with `@` is an at-rule: it is NOT a selector, but
       its body is descended into, because the rules nested inside it are.
       `@media (max-width: 720px)` holds three of them.
    4. Preludes are whitespace-collapsed and split on `,`. Comma groups in
       this file span lines, so a line-oriented reader would see half a
       selector.

    `at_rules` is the tuple of enclosing at-rule preludes, which is what lets
    R1 assert that a declaration sits INSIDE the phone breakpoint rather than
    merely somewhere in the file.
    """
    src = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    found = []
    stack = []
    buf = ""
    for index, char in enumerate(src):
        if char == "{":
            prelude = " ".join(buf.split())
            buf = ""
            kind = "at" if prelude.startswith("@") else "rule"
            stack.append((kind, prelude, index + 1))
        elif char == "}":
            buf = ""
            if stack:
                kind, prelude, start = stack.pop()
                if kind == "rule":
                    found.append(
                        (
                            tuple(p for k, p, _ in stack if k == "at"),
                            [s.strip() for s in prelude.split(",") if s.strip()],
                            src[start:index],
                        )
                    )
        elif char == ";":
            buf = ""
        else:
            buf += char
    return found


def _declarations(body):
    """(property, value) for a rule body, lowercased and space-collapsed."""
    pairs = []
    for chunk in body.split(";"):
        prop, sep, value = chunk.partition(":")
        if sep:
            pairs.append((prop.strip().lower(), " ".join(value.split())))
    return pairs


def _css():
    return _rules((STATIC / "direct-edit.css").read_text(encoding="utf-8"))


# --- R1, R2: regression fences — these fail on the pre-change file ----------


def test_the_phone_breakpoint_reserves_the_publish_bars_dirty_height():
    """REGRESSION fence: fails on revert, the declaration is absent today.

    The 4.4rem reserved on body.direct-edit was set against the publish bar's
    IDLE height, and the bar has two of them. direct_edit_chrome.html:53-55
    ships .direct-changes, .direct-autosave and .direct-errors hidden;
    direct-edit.js:110-115 unhides them on the first change, and below 720 the
    bar wraps and grows. Measured dirty in Chrome 142 at 375 wide, scrolled to
    the very end of the document: 83px of the site footer sits under the bar
    with no scroll position that frees it. That is content-LOSS with no user
    workaround, which is why it was worth a literal.

    Asserted inside the media block deliberately: above 720 the bar is
    structurally one row at 54px and the 4.4rem already over-reserves, so a
    padding-bottom that leaked out of the breakpoint would be a different
    (and wrong) change that a file-wide substring search would call green.

    Maintenance note, since the number is not a constant of nature: 175 is the
    worst case across 320-720 with this owner name and no error text, and the
    CSS comment says so. A re-measure that legitimately moves it should move
    this fence with it, as a deliberate edit rather than a surprise.
    """
    declared = [
        value
        for at_rules, selectors, body in _css()
        if MEDIA_PHONE in at_rules and "body.direct-edit" in selectors
        for prop, value in _declarations(body)
        if prop == "padding-bottom"
    ]
    assert declared == ["175px"], declared


def test_the_sticky_public_header_is_pinned_below_the_fixed_top_bar():
    """REGRESSION fence: fails on revert, the rule is absent before LLM-COP-11.

    .site-header is `position: sticky; top: 0` (style.css:43-52) and
    `grep -n z-index app/static/style.css` returns nothing, so it loses
    unconditionally to .direct-topbar's z-index: 30. Measured at 1280 wide:
    once scrolled, 65 of its 76px are clipped and the header stops hit-testing
    to itself — the centre of .header-contact resolves to BUTTON.direct-poistu.
    That header link is deliberately live in edit mode
    (direct-edit.js:340-341), so the misclick is destructive: an owner aiming
    at "Ota yhteyttä" is thrown out of edit mode instead.

    Only the header's own `top` can reach this. `top` is a viewport offset and
    body padding does not move a sticky one, which is the reason this fence
    and F1 are not the same fence wearing two hats.

    LLM-COP-11 shipped `top: 65px`, the one-row bar's height at 1280. Since
    LLM-COP-55 the bar wraps at every width and holds the admin strip, so at
    768 and 390 it is taller than any one literal; direct-edit.js measures it
    into --direct-topbar-h and the header reads that, with 65px as the
    fallback before the script boots. The fallback keeps LLM-COP-57's F3
    satisfied: a read with a fallback never fails silently. Whether the read
    RESOLVES is a browser question:
    tests/browser/test_browser_admin_nav.py::test_the_direct_edit_bar_covers_nothing.
    """
    declared = [
        value
        for _at_rules, selectors, body in _css()
        if "body.direct-edit .site-header" in selectors
        for prop, value in _declarations(body)
        if prop == "top"
    ]
    assert declared == ["var(--direct-topbar-h, 65px)"], declared


# --- F1, F2: forward fences — they fence the next edit -----------------------


def _first_value(value):
    """The first space-separated component of a shorthand value, with a
    `var(...)` kept whole: `var(--x, 3.4rem) 0 4.4rem` -> `var(--x, 3.4rem)`."""
    depth = 0
    for index, char in enumerate(value):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == " " and depth == 0:
            return value[:index]
    return value


def test_the_bodys_top_padding_is_the_top_bars_measured_height():
    """FORWARD fence, rewritten by LLM-COP-55. Every top padding
    body.direct-edit is given reads the bar's measured height, and none is a
    literal.

    It used to fence the opposite. LLM-COP-11 kept the top padding at 3.4rem
    on a measurement at 1280: raising it from 54.4 to 65 moves .cta-contact's
    centre from 844 to 854, onto viewport heights 900 and 905 where the fixed
    publish bar then covers the hero CTA. The two padding edges were not
    symmetric, and R1 moves only the bottom one.

    The author ruled the other way on 2026-12-11 (LLM-COP-55's record). The
    top bar now wraps at every width and carries the admin strip, so at 768
    and 390 it is two or three lines tall and a 3.4rem padding leaves the top
    of the page under it at scroll 0 — content no scroll can free. The CTA
    band at 1280 is freed by scrolling a few pixels. So the asymmetry no
    longer holds for the top edge: it follows the bar, measured by
    direct-edit.js into --direct-topbar-h, at every width, 1440 included.

    What this stops next is a per-breakpoint literal (`padding-top: 94px` in
    the 720 block, say). The bar renders `{{ owner_name }}`, so any literal
    is wrong for some owner, and it would quietly shadow the measurement.

    Scoped to rules whose selector is `body.direct-edit` itself: a descendant
    rule like `body.direct-edit .site-header` styles the header, not the body.
    The shorthand is checked as well as the longhand because `padding:` rewrites
    the top edge silently, and the presence assertion is not decoration — it
    stops this test passing vacuously if the declaration is deleted outright.
    """
    tops = []
    for _at_rules, selectors, body in _css():
        if "body.direct-edit" not in selectors:
            continue
        for prop, value in _declarations(body):
            if prop == "padding":
                tops.append(_first_value(value))
            elif prop == "padding-top":
                tops.append(value)
    assert tops, "no rule sets body.direct-edit's top padding at all"
    assert set(tops) == {"var(--direct-topbar-h, 3.4rem)"}, tops


def test_every_selector_stays_inside_direct_edit_mode():
    """FORWARD fence: passes on the pre-change file, and on every file before
    it — which is precisely what makes it worth writing now.

    This stylesheet opens (direct-edit.css:1-53) by promising it cannot reach
    the public page or the draft preview: everything hangs off body.direct-edit
    or a .direct- class, and nothing here applies without them. R2's rule is
    the first in the file's history to name a public-page selector at all
    (.site-header), and it keeps the promise only because it is still prefixed
    with body.direct-edit, which nothing outside /muokkaa/sivu carries.

    Having opened that door once, the fence keeps the next rule through it
    scoped the same way. A bare `.site-header { top: 65px; }` would look
    almost identical in a diff, pass both regression fences above, and restyle
    the live public page for every visitor.

    Deliberately asserts containment and NOT a selector count. The count moves
    with this PR and with every honest edit after it; a fence that goes red on
    a legitimately added rule teaches people to delete the fence.
    """
    offenders = [
        selector
        for _at_rules, selectors, _body in _css()
        for selector in selectors
        if not (
            selector == ":root"
            or selector.startswith(("body.direct-edit", ".direct-"))
        )
    ]
    assert offenders == [], offenders


# --- F3: forward fence — every token read resolves on both skins -----------

V2_SCOPE = "body.direct-edit.v2"

# A read without a fallback: `var(--x)`. `var(--x, y)` is skipped on purpose,
# because the fallback paints when the token is missing, so nothing fails.
_READ = re.compile(r"var\(\s*(--[\w-]+)\s*\)")


def _declared_tokens(rules):
    return {
        prop
        for _at_rules, _selectors, body in rules
        for prop, _value in _declarations(body)
        if prop.startswith("--")
    }


def _read_tokens(rules):
    return {token for _at_rules, _selectors, body in rules for token in _READ.findall(body)}


def _v2_scoped(selectors):
    return all(s.startswith(V2_SCOPE) for s in selectors)


def test_every_token_direct_edit_reads_is_declared_on_both_skins():
    """FORWARD fence: passes on the pre-change file (LLM-COP-57).

    This stylesheet is loaded by both skins (page.html:8, page_v2.html:44) and
    reads V1's custom-property names. V2 declares none of them; it gets them
    only through the `body.direct-edit.v2` remap block near the top of this
    file. A rule that reads a token its skin never declares is invalid at
    computed-value time and fails silently: no error, the property just falls
    back to its initial value. That is how V2 shipped with no focus ring and
    transparent bars for its whole life (LLM-COP-43). The browser tests
    measure the sites that exist; this fences the next rule.

    Per skin, every `var(--x)` with no fallback must be declared:

    * V1 (style.css): every read in a rule not scoped to body.direct-edit.v2,
      since those rules never match on V1.
    * V2 (style-v2.css plus this file's body.direct-edit.v2 rules): every read.

    "Declared" means declared somewhere in those sources, not on an ancestor of
    the element that reads it. That is enough to catch a token with no mapping
    at all, which is the defect this fences; it does not prove scope.

    Asserts completeness, NOT a token list or a count: a fence that goes red
    on an honest new token teaches people to delete the fence.
    """
    direct = _css()
    v1_declared = _declared_tokens(_rules((STATIC / "style.css").read_text(encoding="utf-8")))
    v2_declared = _declared_tokens(
        _rules((STATIC / "style-v2.css").read_text(encoding="utf-8"))
    ) | _declared_tokens([r for r in direct if _v2_scoped(r[1])])

    v1_reads = _read_tokens([r for r in direct if not _v2_scoped(r[1])])
    v2_reads = _read_tokens(direct)
    assert v1_reads and v2_reads, "no var() reads found; the parse is broken"

    missing = sorted(
        f"{token} is read but never declared on {skin}"
        for skin, reads, declared in (
            ("v1", v1_reads, v1_declared),
            ("v2", v2_reads, v2_declared),
        )
        for token in reads - declared
    )
    assert missing == [], missing
