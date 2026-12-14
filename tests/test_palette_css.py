"""Source-text fences over the stylesheets' half of USR-COP-2, LLM-COP-40
and LLM-COP-44.

app/palette.py writes eleven `:root` declarations into a `<style>` block on
V1 and twelve on V2 — nine scalar tokens on either skin, plus one ring per
ground a primary button is painted on (LLM-COP-44), of which V1 has two and
V2 three. That block is worth nothing unless two things are true of the
stylesheets, and neither is visible from Python's side of the change:

* every token it writes is DECLARED, with a default that is exactly the
  literal or the `var()` that supplied the value before this change — which
  is the whole of the "a site that chose no colour renders what it rendered
  before" claim, and
* every rule that owns a visible colour REFERENCES the token rather than the
  old value — because a token nothing references is a declaration that
  reaches nothing, and no rendered page reports it.

tests/test_palette.py already asserts that each token appears in `:root` and
that ROLE_TOKENS' two frozen literals are still the stylesheets' own. This
file asserts the two things that one cannot see: what the new tokens DEFAULT
to, and which RULES read them. `--header-bg` declared `var(--card)` while
`.site-header` still said `background: var(--card)` would pass every
assertion in test_palette.py and ship a header the owner cannot colour.

SINCE LLM-COP-40 A THIRD STYLESHEET IS READ, AND SINCE LLM-COP-43 IT ALSO
DECLARES. direct-edit.css is loaded only by /muokkaa/sivu, after style.css,
in the same document. It READS --accent-edge at the editable affordance and
the focus ring, which is how the "every rule that owns a visible colour
references the token" half of the claim reaches it. It now also DECLARES
--accent-edge, --accent-ink and --accent-fg — all three of them rows of
NEW_TOKENS below — plus --accent, --card, --line, --ink and --muted.

THAT IS NOT A SECOND DEFAULT, AND THIS TABLE IS STILL HONEST WITHOUT A ROW
FOR IT. What NEW_TOKENS pins is the `:root` DEFAULT each token falls back to
when the owner has chosen nothing, and those live in style.css and
style-v2.css alone: direct-edit.css declares no `:root` rule at all. What it
declares is a SKIN-SCOPED REMAP — the same names pointed at V2's own tokens,
under `body.direct-edit.v2`, so that V2's edit chrome resolves the
vocabulary V1's already did. That is a different kind of declaration and it
is fenced by a different test, test_every_selector_stays_inside_direct_edit_mode
in tests/test_direct_edit_css.py, not by this one — the walkers here read
`:root`, and the direct-edit.css rows key on exact selector text that
neither new selector matches.

The walkers are imported from tests/test_direct_edit_css.py rather than
copied. `_rules` and `_declarations` take any source; only `_css()` there is
bound to direct-edit.css. That file's own docstring states the walker's
limits — no nested CSS, no selector carrying a comma inside parentheses —
and none of the three stylesheets read here uses either.

WHAT THIS FILE CANNOT DO, said once: pytest paints nothing. Every assertion
below is about the bytes that ship, never about a resolved pixel. The pixels
are tests/browser/test_browser_colors.py's job, and the two halves are
deliberately different kinds of evidence: this one fails on a revert of the
retarget, that one fails on a colour that does not reach the screen.
"""

import re

import pytest

from app.palette import V1_SURFACES, V2_SURFACES
from tests.test_direct_edit_css import STATIC, _declarations, _rules

# --- the twenty new tokens -------------------------------------------------
#
# (stylesheet, token, the declared default, the literal it resolves to).
#
# The third column is the SOURCE TEXT of the new declaration; the fourth is
# the colour that declaration produces once every var() in the chain is
# followed. Both are asserted, and they answer different questions: the third
# says the token was wired to the thing it replaced rather than to some other
# token of the same colour, the fourth says the value that reaches the page
# is byte-for-byte the pre-change one.
#
# The fourth column's literals are frozen from the pre-change file — the
# value each retargeted site rendered at 08062b3, read off `git show
# 08062b3:app/static/style.css`. They are not read back out of the same
# :root they are checking, which would assert nothing.
NEW_TOKENS = (
    # V1. --header-bg is the token this change ADDS rather than reuses:
    # the header's ground was var(--card), and var(--card) is eleven
    # surfaces on that page, so repainting --card would repaint all eleven.
    ("style.css", "--header-bg", "var(--card)", "#ffffff"),
    ("style.css", "--header-ink", "var(--ink)", "#22333b"),
    ("style.css", "--header-accent", "var(--accent)", "#1f6f5c"),
    # The two label inks replace a hardcoded `color: #fff`, so their default
    # is a literal and not a var() — there was no token to point at.
    ("style.css", "--accent-ink", "#ffffff", "#ffffff"),
    ("style.css", "--accent-dark-ink", "#ffffff", "#ffffff"),
    ("style.css", "--accent-fg", "var(--accent)", "#1f6f5c"),
    # V2 needs no --header-bg twin: --v2-header is referenced exactly once,
    # at .v2-header, so the main colour already had a token of its own.
    ("style-v2.css", "--v2-header-ink", "var(--v2-ink)", "#14293d"),
    ("style-v2.css", "--v2-header-accent", "var(--v2-rust)", "#a8431c"),
    ("style-v2.css", "--v2-rust-ink", "#ffffff", "#ffffff"),
    ("style-v2.css", "--v2-rust-dark-ink", "#ffffff", "#ffffff"),
    ("style-v2.css", "--v2-rust-fg", "var(--v2-rust)", "#a8431c"),
    # LLM-COP-40's two, and their fourth column has a DIFFERENT PROVENANCE
    # from the eleven above. Those eleven replaced a declaration that already
    # existed, so their frozen literal is the value that declaration carried.
    # There was no --accent-edge or --v2-rust-edge before this change at all;
    # what is frozen instead is the colour the RETARGETED SITES rendered at
    # 78d5d8e — `git show 78d5d8e:app/static/style.css` --accent #1f6f5c and
    # style-v2.css --v2-rust #a8431c, the raw values .button.secondary's
    # border, the two card rules, the ::after bar and the direct-edit
    # outlines all named directly before they were pointed at a token.
    ("style.css", "--accent-edge", "var(--accent)", "#1f6f5c"),
    ("style-v2.css", "--v2-rust-edge", "var(--v2-rust)", "#a8431c"),
    # LLM-COP-44's five rings, and their fourth column has a THIRD
    # provenance — or rather none. The eleven above replaced a declaration
    # that existed; the two edges froze the colour their retargeted sites
    # rendered at 78d5d8e. NOTHING rendered a ring before this change: there
    # was no box-shadow on any button in either stylesheet. So all five rows
    # below are :root PINS and not regression pins, and the third and fourth
    # columns are the same string by construction — the declared default IS
    # the literal, because there is no var() and no earlier value to resolve
    # back to. What they buy is still the thing this table exists for: the
    # declared default cannot drift without somebody being told, and
    # test_the_ring_defaults_are_what_the_derivation_would_write below is
    # what says those defaults are the RIGHT ones rather than merely stable.
    #
    # Four of the five are `transparent`, which is the derivation's identity
    # case reaching :root: both shipped accents already clear 3:1 on those
    # grounds, so a page that has chosen no colour paints no ring and renders
    # what it rendered before. --v2-rust-ring-navy is the ONE deliberate
    # exception in either stylesheet and the whole reason LLM-COP-44 exists:
    # the shipped rust is 2.1987:1 on the navy contact card at rest and
    # 1.6753:1 on hover, so #c05b34 is painted there by default.
    ("style.css", "--accent-ring", "transparent", "transparent"),
    ("style.css", "--accent-ring-header", "transparent", "transparent"),
    ("style-v2.css", "--v2-rust-ring", "transparent", "transparent"),
    ("style-v2.css", "--v2-rust-ring-navy", "#c05b34", "#c05b34"),
    ("style-v2.css", "--v2-rust-ring-header", "transparent", "transparent"),
    # LLM-COP-45's dark-ground pair, and their fourth column has the same
    # provenance as the rings' — none. NOTHING rendered a secondary button
    # on the navy card before this change: the card's phone row was a <p>
    # with a translucent white frame, so there is no earlier value for
    # either token to resolve back to and both rows are :root PINS. They
    # are written like --v2-rust-ring-navy's, which this table already
    # calls "the ONE deliberate" changed default, and for the same reason:
    # the light-surface pair is 2.1987:1 on that ground at the shipped
    # accent, on the border and on the label alike.
    #
    # NEITHER IS `transparent`, and neither can be. A ring has an identity
    # case — a fill that already clears 3:1 needs no ring — but a secondary
    # button has no fill, so its border is the only boundary there is, and
    # its label is text that has to be read.
    ("style-v2.css", "--v2-rust-edge-navy", "#c05b34", "#c05b34"),
    ("style-v2.css", "--v2-rust-fg-navy", "#e17c55", "#e17c55"),
)

# --- LLM-COP-45: the rule that paints the dark-ground pair -----------------
#
# (stylesheet, selector, property, the var() the rule must name).
#
# ONE SELECTOR, TWO PROPERTIES, and both are asserted because they fail
# differently and only one of them fails loudly. Drop the border-color and
# the existing edge sweep in tests/browser/test_browser_colors.py goes red
# with the ground printed. Drop the COLOR and nothing in this repository
# says a word: the 4.5:1 text fence measures `.button.secondary` with
# document.querySelector, which finds the hero card's button and never this
# one. A 2.1987:1 label would have shipped in silence.
#
# (0,3,0) AGAINST THE BASE'S (0,2,0), so the override wins whatever the
# source order — and test_each_dark_rule_names_its_token asserts the LAST
# value anyway, so a later re-declaration at equal specificity is caught too.
DARK_RULES = (
    (
        "style-v2.css",
        ".v2-contact-card .button.secondary",
        "border-color",
        "var(--v2-rust-edge-navy)",
    ),
    (
        "style-v2.css",
        ".v2-contact-card .button.secondary",
        "color",
        "var(--v2-rust-fg-navy)",
    ),
)

# --- LLM-COP-44: the five rules that paint the ring ------------------------
#
# (stylesheet, selector, the box-shadow the rule must declare).
#
# NOT part of RETARGETED, because no rule was retargeted: these five
# declarations are new, on selectors two of which are new as well. The shape
# asserted is the whole value — `0 0 0 1px var(<token>)` — because all three
# of its parts carry the claim. `0 0 0` is no offset and no blur, so the ring
# is a crisp line rather than a shadow; `1px` is a spread, which is what puts
# the ring OUTSIDE the border box where its ground is the container and not
# the button's own fill; and the var() is what makes the colour the derived
# one instead of a literal somebody chose by eye.
#
# THE TWO OVERRIDES ARE MORE SPECIFIC THAN THE BASE, which is what lets the
# base rule serve every primary button that walks to a light surface while
# the header's and the navy card's take their own ground. `.v2-header
# .button.primary` and `.site-header .button.primary` are (0,3,0) against
# `.button.primary`'s (0,2,0), so they win whatever the source order — and
# test_each_ring_rule_names_its_token asserts the LAST value anyway, so a
# later re-declaration at equal specificity would be caught too.
RING_RULES = (
    ("style.css", ".button.primary", "0 0 0 1px var(--accent-ring)"),
    (
        "style.css",
        ".site-header .button.primary",
        "0 0 0 1px var(--accent-ring-header)",
    ),
    ("style-v2.css", ".button.primary", "0 0 0 1px var(--v2-rust-ring)"),
    (
        "style-v2.css",
        ".v2-contact-card .button.primary",
        "0 0 0 1px var(--v2-rust-ring-navy)",
    ),
    (
        "style-v2.css",
        ".v2-header .button.primary",
        "0 0 0 1px var(--v2-rust-ring-header)",
    ),
)

# --- the retargeted rules --------------------------------------------------
#
# (stylesheet, selector, property, the var() the rule must now name).
#
# Every row is a rule that owned a colour before this change and now owns a
# token instead. The selector is matched EXACTLY against a rule's own
# selector list, so `.nav-links a` and `.nav-links a:hover` are two rows and
# not one substring.
RETARGETED = (
    # V1 — the header. .brand sets no colour of its own, so the header ink
    # lives on .site-header and .brand inherits it; the other three header
    # elements each set their own and are named individually.
    ("style.css", ".site-header", "background", "var(--header-bg)"),
    ("style.css", ".site-header", "color", "var(--header-ink)"),
    ("style.css", ".nav-links a", "color", "var(--header-ink)"),
    ("style.css", ".menu-toggle", "color", "var(--header-ink)"),
    ("style.css", ".nav-links a:hover", "color", "var(--header-accent)"),
    # V1 — the accent as a button ground, with a derived label at rest and
    # another on hover.
    ("style.css", ".button.primary", "color", "var(--accent-ink)"),
    ("style.css", ".button.primary:hover", "color", "var(--accent-dark-ink)"),
    ("style.css", ".brand-avatar", "color", "var(--accent-ink)"),
    # V1 — the accent as TEXT, at all five sites.
    ("style.css", "a", "color", "var(--accent-fg)"),
    ("style.css", ".button.secondary", "color", "var(--accent-fg)"),
    ("style.css", ".section-kicker", "color", "var(--accent-fg)"),
    ("style.css", ".portrait-browse", "color", "var(--accent-fg)"),
    ("style.css", ".password-show", "color", "var(--accent-fg)"),
    # V2 — the header. .brand sets its OWN colour here, which is exactly why
    # naming the ink once on .v2-header would not reach it.
    ("style-v2.css", ".brand", "color", "var(--v2-header-ink)"),
    ("style-v2.css", ".nav-links a", "color", "var(--v2-header-ink)"),
    ("style-v2.css", ".menu-toggle", "color", "var(--v2-header-ink)"),
    (
        "style-v2.css",
        ".nav-links a:hover",
        "color",
        "var(--v2-header-accent)",
    ),
    # V2 — the rust as a button ground.
    ("style-v2.css", ".button.primary", "color", "var(--v2-rust-ink)"),
    (
        "style-v2.css",
        ".button.primary:hover",
        "color",
        "var(--v2-rust-dark-ink)",
    ),
    # V2 — the rust as TEXT.
    ("style-v2.css", "a", "color", "var(--v2-rust-fg)"),
    ("style-v2.css", ".button.secondary", "color", "var(--v2-rust-fg)"),
    ("style-v2.css", ".v2-hero-kicker", "color", "var(--v2-rust-fg)"),
    ("style-v2.css", ".v2-band-link", "color", "var(--v2-rust-fg)"),
    ("style-v2.css", ".password-show", "color", "var(--v2-rust-fg)"),
    # LLM-COP-40 — the accent as an EDGE. Six rules, three stylesheets, and
    # the selector of each is the NARROW one: `.button.secondary`, never the
    # bare `.button` those two rules sit beside. NOT_RETARGETED below is the
    # other half of that boundary.
    ("style.css", ".button.secondary", "border-color", "var(--accent-edge)"),
    ("style.css", ".fact-card", "border-top", "3px solid var(--accent-edge)"),
    (
        "style.css",
        ".service-card",
        "border-top",
        "3px solid var(--accent-edge)",
    ),
    (
        "style-v2.css",
        ".button.secondary",
        "border-color",
        "var(--v2-rust-edge)",
    ),
    (
        "style-v2.css",
        ".v2-band-media-left .v2-section-label::after",
        "background",
        "var(--v2-rust-edge)",
    ),
    # direct-edit.css, which style.css loads before in the same document —
    # so it reads --accent-edge and declares nothing. The idle affordance
    # and the focus ring are separate rows because they are separate rules
    # and only one of them is the STATE indicator SC 1.4.11 is really about.
    (
        "direct-edit.css",
        "body.direct-edit [data-field]",
        "outline",
        "1px dashed var(--accent-edge)",
    ),
    (
        "direct-edit.css",
        "body.direct-edit [data-field]:focus",
        "outline",
        "2px solid var(--accent-edge)",
    ),
    # LLM-COP-42 — direct-edit.css's TEXT and EDGE sites, the five the
    # override reached and nothing constrained. Three text colours and two
    # edges, all of them measured at 1.2019:1 on V1 against --card before
    # this change.
    #
    # --accent-ink appears once and the exception is the point:
    # .direct-field-tag's GROUND is the accent itself (`background:
    # var(--accent)`, direct-edit.css:168), which is the .button.primary
    # case. --accent-fg is readable_on(accent, V1_SURFACES) and says
    # nothing about legibility ON the accent — for #ffe9a8 it is #856f2e,
    # which on #ffe9a8 measures 4.0536:1 and FAILS 4.5. The other four sit
    # on --card, which is a frozen literal no owner role can move, so the
    # existing V1 derivations are sound there with no new surface tuple.
    ("direct-edit.css", ".direct-esikatsele", "color", "var(--accent-fg)"),
    ("direct-edit.css", ".direct-field-tag", "color", "var(--accent-ink)"),
    ("direct-edit.css", ".direct-changes", "color", "var(--accent-fg)"),
    (
        "direct-edit.css",
        ".direct-changes",
        "border",
        "1px solid var(--accent-edge)",
    ),
    (
        "direct-edit.css",
        ".direct-toolbar button:hover:not(:disabled)",
        "border-color",
        "var(--accent-edge)",
    ),
)

# The border rules that KEEP the owner's raw colour, and must. Asserted as
# the WHOLE list of values the property takes, so a second declaration added
# later fails here rather than winning silently in the cascade.
#
# THIS IS A REGRESSION GUARD WITH A MEASURED PRICE ATTACHED. app/palette.py's
# own site list, the one under THE SITES beside V2_SURFACES, used to call
# these `.button.secondary`. They are the bare `.button` rule in each
# stylesheet — `border: 1px solid var(--accent)` on V1, `var(--v2-rust)` on
# V2 — which the primary variant inherits too. Retargeting them would have
# put the edge token on every primary button's border. The v2 primary
# button's grounds are --v2-navy #14324a on the contact card and
# --v2-header #d9e8f2 in the header, neither of which is in V2_SURFACES;
# v1's sits on --paper, which IS in V1_SURFACES,
# so the ground argument is v2's alone and the reason that covers both skins
# is that the border equals its own fill. Measured: the navy card falls from
# 11.0249:1 to 3.7287:1 for a pale pick and 4.8397:1 to 3.7691:1 for a mid
# one, and the header reaches only 2.8386:1 — still short of the 3:1 the
# retarget was for.
NOT_RETARGETED = (
    ("style.css", ".button", "border", ["1px solid var(--accent)"]),
    ("style-v2.css", ".button", "border", ["1px solid var(--v2-rust)"]),
    (
        "style-v2.css",
        ".button.primary:hover",
        "border-color",
        ["var(--v2-rust-dark)"],
    ),
)

# The selectors whose ground the OWNER'S accent actually becomes, and which
# therefore may not carry a hardcoded label colour.
#
# SCOPED, and the scope is the point. `.button.primary` in both files takes
# `background: var(--accent)` / `var(--v2-rust)`, and V1's `.brand-avatar`
# takes `background: var(--accent)` — those three grounds move with the
# owner's pick, so a `color: #fff` on them is a label that can become white
# on pale yellow.
#
# V2's `.brand-avatar` (style-v2.css:181) and `.v2-contact-kicker` (:550)
# still read `color: #fff` and are RIGHT to: their grounds are --v2-navy and
# the navy contact card, neither of which is an owner role, and neither
# moves when a colour is chosen. A fence that failed on them would be a
# fence that fails on correct code, which is worse than no fence at all.
OWNER_GROUNDED = (
    ("style.css", ".button.primary"),
    ("style.css", ".button.primary:hover"),
    ("style.css", ".brand-avatar"),
    ("style-v2.css", ".button.primary"),
    ("style-v2.css", ".button.primary:hover"),
    # LLM-COP-42 — the fence reaches direct-edit.css. A file-wide sweep of
    # that stylesheet for literal `color` values — which is what this fence
    # reads, and the qualifier is load-bearing: the file also carries two
    # literal rgba()s, at :48's active-field wash and :146's toolbar
    # box-shadow, and neither is a text colour — returns exactly two: this
    # one, which shipped `color: #fff` over `background: var(--accent)`, and
    # `.direct-errors { color: #a33 }` (:217), which is not white and whose
    # ground is the publish bar's --card, no owner role. So extending the
    # fence here reddens exactly the one rule this change fixes.
    ("direct-edit.css", ".direct-field-tag"),
)

_LITERAL_WHITE = re.compile(r"^(#fff|#ffffff|white)$", re.IGNORECASE)

_VAR = re.compile(r"^var\((--[a-z0-9-]+)\)$")


def _source(filename):
    return (STATIC / filename).read_text(encoding="utf-8")


def _root(filename):
    """The `:root` block of a stylesheet as {property: value}."""
    for at_rules, selectors, body in _rules(_source(filename)):
        if not at_rules and selectors == [":root"]:
            return dict(_declarations(body))
    raise AssertionError(f"no :root rule in {filename}")


def _resolve(root, value):
    """Follow a var() chain through `:root` down to the literal it yields."""
    seen = set()
    while True:
        match = _VAR.match(value)
        if match is None:
            return value
        token = match.group(1)
        assert token not in seen, f"var() cycle at {token}"
        seen.add(token)
        assert token in root, f"{token} is declared by no :root"
        value = root[token]


def _values_for(filename, selector, prop):
    """Every value `prop` takes in top-level rules whose selector list
    contains `selector` exactly, in source order."""
    found = []
    for at_rules, selectors, body in _rules(_source(filename)):
        if at_rules or selector not in selectors:
            continue
        found.extend(
            value for name, value in _declarations(body) if name == prop
        )
    return found


# --- the twenty new tokens -------------------------------------------------


@pytest.mark.parametrize(
    "filename,token,declared,literal",
    NEW_TOKENS,
    ids=[f"{f.split('.')[0]}{t}" for f, t, _, _ in NEW_TOKENS],
)
def test_each_new_token_defaults_to_what_it_replaced(
    filename, token, declared, literal
):
    """The "renders exactly as before" claim, made checkable.

    Both halves are asserted because they fail differently. The DECLARED
    text going wrong is a wiring mistake — `--header-ink: var(--muted)` is
    the right shape and the wrong token, and a reader skimming for `var(--`
    would not catch it. The RESOLVED literal going wrong is a recolour: the
    day somebody changes --accent from #1f6f5c, this row goes red and the
    person who changed it is told that a frozen literal in app/palette.py
    and a browser assertion both depend on the old value.

    The literals in the fourth column come from the pre-change file at
    08062b3, not from the :root being checked — reading them back out of the
    same block would make this test true by construction.
    """
    root = _root(filename)
    assert root.get(token) == declared, (
        f"{filename} :root declares {token} as {root.get(token)!r}, not "
        f"{declared!r} — the value this token replaced"
    )
    assert _resolve(root, declared) == literal


def test_the_twenty_tokens_are_all_of_them():
    """A count, so a twenty-first token added without a row here is noticed.

    Cheap and worth it: the failure this file exists to catch is a token
    nobody wired up, and a token nobody listed is the same mistake one step
    earlier. The two numbers are 9 and 11 — USR-COP-2's 6 and 5, where V1
    needed the --header-bg split and V2 did not, plus one edge token each
    from LLM-COP-40, plus LLM-COP-44's rings (TWO on V1 and THREE on V2, one
    per ground a primary button is painted on), plus LLM-COP-45's dark
    ground (TWO on V2, an edge and an ink for the navy card's secondary
    button, and NONE on V1, which has no dark card). V1 is 7 + 2 and V2 is
    6 + 3 + 2, which is arithmetic and not symmetry, so they are written as
    two assertions rather than one.

    THE NAME CARRIES THE COUNT ON PURPOSE. This file's way of making a token
    added without a row cost somebody a deliberate edit is that the name
    goes stale, and a name left at eighteen over twenty tokens is the exact
    drift it exists to catch — so the rename is the point rather than a
    chore.
    """
    per_file = {}
    for filename, token, _, _ in NEW_TOKENS:
        per_file.setdefault(filename, []).append(token)
    assert len(per_file["style.css"]) == 9
    assert len(per_file["style-v2.css"]) == 11
    for filename, tokens in per_file.items():
        declared = _root(filename)
        assert len(set(tokens)) == len(tokens)
        for token in tokens:
            assert token in declared


# --- the rules that read them ----------------------------------------------


@pytest.mark.parametrize(
    "filename,selector,prop,expected",
    RETARGETED,
    ids=[f"{f.split('.')[0]}-{s}-{p}" for f, s, p, _ in RETARGETED],
)
def test_each_retargeted_rule_names_its_token(
    filename, selector, prop, expected
):
    """The assertion that fails on a revert, and the one test_palette.py
    cannot make.

    The LAST value wins, not "some rule somewhere says this": CSS of equal
    specificity is decided by source order, so a later rule re-declaring the
    property with the old literal would leave the token unread while a
    membership test still passed.
    """
    values = _values_for(filename, selector, prop)
    assert values, f"{filename} has no top-level rule `{selector}`"
    assert values[-1] == expected, (
        f"{filename} `{selector}` resolves {prop} to {values[-1]!r}, so the "
        f"owner's colour never reaches it through {expected}"
    )


@pytest.mark.parametrize("skin", ("v1", "v2"))
def test_every_token_the_override_writes_is_read_by_some_rule(skin):
    """A token declared and referenced nowhere is a declaration that reaches
    nothing — the silent failure this design is shaped around, and one that
    neither a rendered page nor tests/test_palette.py would report (that
    file asserts each token is DECLARED, which a dead token also is).

    Read out of ROLE_TOKENS rather than restated, so the table app/palette.py
    actually writes from is the thing being checked.
    """
    from app.palette import ROLE_TOKENS

    filename = "style.css" if skin == "v1" else "style-v2.css"
    source = _source(filename)
    # Comments stripped first: both :root blocks carry prose that names
    # every one of these tokens, so a plain substring search over the raw
    # file would pass on a stylesheet where no RULE reads any of them.
    body = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    root_start = body.index(":root")
    rules_only = body[body.index("}", root_start) + 1:]
    for role in (
        "main_bg",
        "main_ink",
        "main_accent",
        "accent_bg",
        "accent_hover_bg",
        "accent_ink",
        "accent_hover_ink",
        "accent_fg",
        "accent_edge",
    ):
        token = ROLE_TOKENS[skin][role]
        assert f"var({token})" in rules_only, (skin, role, token)
    # The rings row has its own loop because it has its own shape: a list of
    # (token, grounds) pairs rather than a scalar name (LLM-COP-44). A ring
    # token nobody reads is the same dead declaration as any other, and it
    # would be a worse one — the ring is the only boundary a primary button
    # has on a ground its fill cannot clear.
    for token, _ in ROLE_TOKENS[skin]["rings"]:
        assert f"var({token})" in rules_only, (skin, token)
    # And the dark rows, which carry two token names apiece (LLM-COP-45).
    # An unread edge token leaves border-color falling back to currentColor
    # — a boundary the same colour as the label, derived against nothing.
    for edge, ink, _ in ROLE_TOKENS[skin]["darks"]:
        assert f"var({edge})" in rules_only, (skin, edge)
        assert f"var({ink})" in rules_only, (skin, ink)


# --- LLM-COP-44: the rules that paint the ring, and the value they paint ----


@pytest.mark.parametrize(
    "filename,selector,expected",
    RING_RULES,
    ids=[f"{f.split('.')[0]}-{s}" for f, s, _ in RING_RULES],
)
def test_each_ring_rule_names_its_token(filename, selector, expected):
    """The five declarations that turn a derived colour into a boundary.

    THE LAST VALUE WINS, exactly as in test_each_retargeted_rule_names_its_
    token: CSS of equal specificity is decided by source order, so a later
    `.button.primary` re-declaring box-shadow would leave the token unread
    while a membership test still passed.

    THE WHOLE VALUE IS ASSERTED, not just the var(). `0 0 0 1px` is the
    claim's geometry and each part of it is load-bearing — no offset and no
    blur, so the edge is crisp rather than a shadow, and a 1px SPREAD, which
    is what puts the ring outside the border box where its ground is the
    container. A rule that kept the token but wrote `0 0 4px var(--...)`
    would paint a soft halo whose colour is measured against a ground it is
    not actually sitting on, and every ratio test in the suite would still
    be green.

    THE PROPERTY IS NOT re-declared BY EITHER :hover RULE, which is why the
    ring survives into the state the fill is worst in. That is asserted below
    rather than here, because it is a claim about a rule that must NOT exist.
    """
    values = _values_for(filename, selector, "box-shadow")
    assert values, f"{filename} has no top-level rule `{selector}`"
    assert values[-1] == expected, (
        f"{filename} `{selector}` resolves box-shadow to {values[-1]!r}, so "
        f"the derived ring never reaches it through {expected}"
    )


def test_no_hover_rule_re_declares_the_ring():
    """THE RING SURVIVES :hover, and this is the assertion that says so from
    the source text.

    The hover fill is the WORSE of the two — the shipped rust is 2.1987:1 on
    the navy card and its hand-picked hover #8b3715 is 1.6753:1 — so a ring
    that vanished under the pointer would vanish exactly where the boundary
    is doing all the work. Both hover rules re-declare `background`, and V2's
    re-declares `border-color` as well, so a box-shadow among them is a
    plausible edit and not a fanciful one.

    Asserted as the EMPTY list, the same idiom
    test_the_button_borders_that_must_stay_the_owners_own_still_do uses: the
    claim is that no such declaration exists at all, and a declaration added
    later is the shape of the change this catches.
    """
    for filename in ("style.css", "style-v2.css"):
        assert _values_for(filename, ".button.primary:hover", "box-shadow") == [], (
            f"{filename} `.button.primary:hover` declares box-shadow, so the "
            "derived ring is replaced in the state the fill is worst in"
        )


# --- LLM-COP-45: the rule that reads the dark-ground pair ------------------


@pytest.mark.parametrize(
    "filename,selector,prop,expected",
    DARK_RULES,
    ids=[f"{f.split('.')[0]}-{p}" for f, _, p, _ in DARK_RULES],
)
def test_each_dark_rule_names_its_token(filename, selector, prop, expected):
    """The two declarations that make the card's call button legible on the
    ground it is actually painted on.

    THE LAST VALUE WINS, exactly as in test_each_ring_rule_names_its_token:
    the override is (0,3,0) against the base .button.secondary's (0,2,0) and
    wins whatever the source order, but a later re-declaration at equal
    specificity would leave the token unread while a membership test still
    passed, so the resolved value is what is asserted.

    BOTH PROPERTIES, and the colour is the one to keep. Reverting the border
    is caught by the existing edge sweep in the browser suite, which prints
    the ground it found. Reverting the colour is caught NOWHERE else: the
    4.5:1 text fence reads `.button.secondary` through
    document.querySelector, which returns the hero card's button in document
    order and never reaches this one.
    """
    values = _values_for(filename, selector, prop)
    assert values, f"{filename} has no top-level rule `{selector}`"
    assert values[-1] == expected, (
        f"{filename} `{selector}` resolves {prop} to {values[-1]!r}, so the "
        f"colour derived against the navy card never reaches it through "
        f"{expected}"
    )


def test_the_dark_defaults_are_what_the_derivation_would_write():
    """THE TWO SIDES AGREE at the one rendering no derivation can influence,
    the twin of test_the_ring_defaults_are_what_the_derivation_would_write.

    A site that has chosen nothing serves NO <style> block at all, so these
    two `:root` literals ARE the whole of this button's colour on the
    shipped page. NEW_TOKENS pins them as strings and the browser suite
    reads them back, but neither asks whether they are the RIGHT values —
    only whether they are stable. This is the test that asks.

    NO HOVER FILL IN IT, and that is the difference from the ring twin: a
    secondary button's colours are derived from the accent alone
    (.button.secondary has no fill and its hover rule re-declares neither
    property), so there is no second state to be right about.

    WHAT IT WOULD CATCH: recolour --v2-rust, or --v2-navy, and #c05b34 and
    #e17c55 stop being the 3:1 and 4.5:1 answers to anything. Neither would
    move a ratio assertion anywhere else in the suite, because a page that
    has chosen no colour has no derived value to measure.
    """
    from app.palette import MAIN, ROLE_TOKENS, readable_on, visible_on

    root = _root("style-v2.css")
    tokens = ROLE_TOKENS["v2"]
    accent = tokens["default_accent"]
    assert tokens["darks"], "V2's dark table is empty; this test proves nothing"
    for edge, ink, grounds in tokens["darks"]:
        assert MAIN not in grounds, (edge, grounds)
        for token, expected in (
            (edge, visible_on(accent, grounds)),
            (ink, readable_on(accent, grounds)),
        ):
            declared = _resolve(root, root[token])
            assert declared == expected, (
                f"style-v2.css :root declares {token} as {declared!r}, but "
                f"the derivation against {grounds} writes {expected!r} — "
                "the shipped page and the derivation disagree, and the "
                "shipped page is the one a visitor who chose nothing sees"
            )


# The hand-picked hover literal each stylesheet ships, and the token it lives
# in. shade()'s own docstring in app/palette.py says in terms that it does
# NOT reproduce these — they are a designer's colours, chosen before the
# derivation existed — so a ring default that agreed with shade() and
# disagreed with these would be right about a page nobody serves.
HOVER_LITERALS = (
    ("v1", "style.css", "--accent-dark", "#17594a"),
    ("v2", "style-v2.css", "--v2-rust-dark", "#8b3715"),
)


@pytest.mark.parametrize(
    "skin,filename,hover_token,hover_literal",
    HOVER_LITERALS,
    ids=("v1", "v2"),
)
def test_the_ring_defaults_are_what_the_derivation_would_write(
    skin, filename, hover_token, hover_literal
):
    """THE TWO SIDES AGREE, at the one rendering no derivation can influence.

    A site that has chosen nothing serves NO <style> block at all — not an
    empty one, none — so each ring's `:root` default IS the whole of its
    rendering on the shipped page. That makes the defaults a second,
    hand-written copy of what ring_on would derive for the skin's own
    default accent, and a second copy of anything is a copy that goes stale.
    This is the test that fails when either side moves without the other.

    COMPUTED TWICE, WITH TWO DIFFERENT HOVER FILLS, and that is the point of
    the parametrisation rather than decoration. ring_on takes (accent,
    hover), and on a live request the hover fill is shade(accent). On the
    SHIPPED page it is neither — it is the literal the stylesheet's own
    :root carries, #17594a and #8b3715, which shade()'s own docstring
    records as deliberately not reproduced by it. They are different
    colours: shade("#1f6f5c") is #19594a, not #17594a. So the default has to
    be right for both, and it is: #8b3715 is 1.6753 on navy (still under 3,
    still painted, still #c05b34), 6.3181 on the v2 header and 6.7512 worst on
    V2_SURFACES (still transparent); #17594a is 7.6635 worst on V1_SURFACES
    and 8.1895 on the default header ground (still transparent).

    WHAT IT WOULD CATCH. Recolour --v2-rust-dark to something that clears
    the navy card and the shipped page would keep painting a ring for no
    reason — this goes red and names the token. Recolour --v2-navy, or
    --v2-rust itself, and #c05b34 stops being a 3:1 answer to anything; this
    goes red too. Neither would move a single ratio assertion anywhere else
    in the suite, because a page that has chosen no colour has no derived
    value to measure.
    """
    from app.palette import MAIN, ROLE_TOKENS, ring_on, shade

    root = _root(filename)
    tokens = ROLE_TOKENS[skin]
    accent, main = tokens["default_accent"], tokens["default_main"]
    assert _resolve(root, root[hover_token]) == hover_literal, (
        f"{filename} :root declares {hover_token} as "
        f"{root.get(hover_token)!r}; the ring defaults below were derived "
        f"against {hover_literal}"
    )
    assert shade(accent) != hover_literal, (
        "the two hover fills have become the same colour, so this test now "
        "computes the same thing twice and proves half of what it says"
    )
    for hover in (shade(accent), hover_literal):
        for token, grounds in tokens["rings"]:
            bound = tuple(main if g == MAIN else g for g in grounds)
            expected = ring_on((accent, hover), bound)
            declared = _resolve(root, root[token])
            assert declared == expected, (
                f"{filename} :root declares {token} as {declared!r}, but "
                f"ring_on(({accent}, {hover}), {bound}) is {expected!r} — "
                "the shipped page and the derivation disagree, and the "
                "shipped page is the one a visitor who chose nothing sees"
            )


# --- the fence -------------------------------------------------------------


@pytest.mark.parametrize(
    "filename,selector",
    OWNER_GROUNDED,
    ids=[f"{f.split('.')[0]}-{s}" for f, s in OWNER_GROUNDED],
)
def test_no_owner_grounded_rule_hardcodes_a_white_label(filename, selector):
    """Fails on a revert, and fails again the day somebody re-hardcodes it.

    Every selector here paints its ground from the owner's accent, so a
    literal label colour on one of them is white text on whatever the owner
    picked — which for a pale pick is the exact defect this change exists to
    remove (`.button.primary` shipped `color: #fff` before it).

    DELIBERATELY NOT FENCED: V2's `.brand-avatar` and `.v2-contact-kicker`
    keep `color: #fff` and are correct. Their grounds are --v2-navy and the
    navy contact card — colours no owner role touches — so their labels
    cannot go pale, and a fence that failed on them would fail on correct
    code. The boundary of this fence is the boundary of the claim.
    """
    for value in _values_for(filename, selector, "color"):
        assert not _LITERAL_WHITE.match(value), (
            f"{filename} `{selector}` still declares color: {value} over a "
            "ground the owner can repaint"
        )


def test_the_two_untouched_white_labels_are_still_there():
    """The other half of the fence above, and it is here so the exclusion is
    a recorded decision rather than an omission.

    If a later change moves either of these onto an owner-coloured ground,
    this test still passes — it is a note, not a guard, and says so. What it
    does buy is that the exclusion cannot be quietly deleted and then cited
    as "the fence covers everything": deleting the rules fails this, and
    re-scoping the fence to cover them fails that.
    """
    assert _values_for("style-v2.css", ".brand-avatar", "color") == ["#fff"]
    assert _values_for("style-v2.css", ".brand-avatar", "background") == [
        "var(--v2-navy)"
    ]
    assert _values_for("style-v2.css", ".v2-contact-kicker", "color") == [
        "#fff"
    ]


# --- LLM-COP-40's boundary: the edges that must NOT move -------------------


@pytest.mark.parametrize(
    "filename,selector,prop,expected",
    NOT_RETARGETED,
    ids=[f"{f.split('.')[0]}-{s}-{p}" for f, s, p, _ in NOT_RETARGETED],
)
def test_the_button_borders_that_must_stay_the_owners_own_still_do(
    filename, selector, prop, expected
):
    """THE REGRESSION GUARD FOR THE MISTAKE THIS CHANGE NEARLY MADE.

    app/palette.py's enumeration of the unconstrained non-text sites, the
    list under THE SITES beside V2_SURFACES, named these `.button.secondary`.
    They are the bare `.button` rule in each stylesheet — `border: 1px solid
    var(--accent)` on V1, `var(--v2-rust)` on V2 — which the primary variant
    inherits. A retarget aimed at the site list as written would therefore
    have repainted every primary button's border with the edge token — and
    the edge token is derived against --paper/--card and
    --v2-page/--v2-card/--v2-tint, of which neither of the v2 primary
    button's grounds is among them.

    THE GROUND ARGUMENT IS V2'S ALONE, said precisely because the loose form
    is false: V1's hero primary button sits on --paper #faf7f2, which IS in
    V1_SURFACES. What excludes all three rules in both skins is the other
    reason, and it holds everywhere — the border is byte-identical to the
    fill, so it is no boundary, and contrast(x, x) is 1.0 for every colour
    there is.

    The measured cost of getting that wrong, which is why this test carries
    numbers rather than an opinion: on --v2-navy #14324a the contact card's
    button border falls from 11.0249:1 to 3.7287:1 for #ffe9a8 and from
    4.8397:1 to 3.7691:1 for #66aa88 — a real degradation — and on
    --v2-header #d9e8f2 the widened token reaches only 2.8386:1, so the
    retarget would not even have bought the 3:1 it was for.

    Asserted as the FULL list rather than `values[-1]`, unlike the retarget
    rows above: here the claim is that no rule declares the property at all
    beyond the one that always did, and a second declaration appended later
    is exactly the shape of the change this is meant to catch.
    """
    assert _values_for(filename, selector, prop) == expected, (
        f"{filename} `{selector}` no longer declares {prop} as {expected} — "
        "if this was a deliberate widening of LLM-COP-40's retarget, these "
        "borders are byte-identical to their own fill in both skins, and on "
        "v2 they sit on grounds the surface tuple does not name"
    )


def test_the_hover_border_is_excluded_because_it_equals_its_own_fill():
    """A NOTE, NOT A GUARD, and it says so — the same idiom as
    test_the_two_untouched_white_labels_are_still_there above.

    `.button.primary:hover` sets `border-color` and `background` to the same
    token, so the border is not a boundary anyone perceives and
    contrast(x, x) is 1.0 for every colour there is. An assertion that could
    never pass is proof the site was misidentified, not proof of a defect —
    which is why this rule is outside SC 1.4.11's scope and outside the
    retarget.

    If a later change gives that rule a border colour different from its
    fill, this test still passes; it is not watching for that. What it does
    buy is that the exclusion cannot be quietly deleted and then cited as
    coverage: removing the rule fails this, and folding it into RETARGETED
    fails test_the_button_borders_that_must_stay_the_owners_own_still_do.
    """
    fill = _values_for("style-v2.css", ".button.primary:hover", "background")
    edge = _values_for("style-v2.css", ".button.primary:hover", "border-color")
    assert fill == edge == ["var(--v2-rust-dark)"]


# --- LLM-COP-42's boundary: the fills that stay raw ------------------------


def test_the_direct_edit_fills_that_stay_the_owners_raw_pick():
    """A NOTE, NOT A GUARD, in the idiom of the two above, and it carries
    the boundary LLM-COP-42 leaves behind.

    After that change every raw `var(--accent)` left in direct-edit.css is a
    FILL; every TEXT and every EDGE in the file reads a derived token. These
    are the two fills.

    `.direct-field-tag`'s fill is the GROUND --accent-ink is derived
    against, so it must stay raw: retargeting it would move the ground out
    from under the on_color theorem that makes the label's 4.5826:1 floor
    true, and the label would be derived against a colour it is no longer
    painted on.

    `.direct-dot` is out on the WCAG argument rather than on a measurement.
    It renders at the same 1.2019:1 as the five that moved, but it is
    `aria-hidden="true"` (direct_edit_chrome.html:19) and sits immediately
    before `<span class="direct-mode">Muokkaustila</span>` (:20), which
    carries the whole of the meaning in text. SC 1.4.11 covers graphical
    objects REQUIRED TO UNDERSTAND THE CONTENT; a decorative dot redundant
    with the words beside it is not one. (It is also a fill rather than a
    line or text, so measuring it would need a third measurement shape
    tests/browser/test_browser_colors.py does not have — true, but that is
    convenience and the WCAG reason is the one that decides it.)

    Not watching for a later change that moves either onto a ground the
    owner cannot repaint. What it buys is that neither exclusion can be
    quietly deleted and then cited as coverage: deleting either rule fails
    this, and folding `.direct-field-tag`'s background into RETARGETED
    fails test_each_retargeted_rule_names_its_token.
    """
    assert _values_for("direct-edit.css", ".direct-dot", "background") == [
        "var(--accent)"
    ]
    assert _values_for(
        "direct-edit.css", ".direct-field-tag", "background"
    ) == ["var(--accent)"]


# --- LLM-COP-47: the elimination that made the surface tuples -------------

# WHAT SURVIVES THE ELIMINATION app/palette.py runs beside V1_SURFACES and
# V2_SURFACES, as (selector, value) in source order. Frozen as a LIST rather
# than counted, so the day a new band arrives the failure names the rule that
# brought it rather than saying nine became ten.
UNACCOUNTED = {
    "v1": [
        (".dialog-backdrop", "rgba(34, 51, 59, 0.55)"),
        # The card an edited contact section draws its blocks on
        # (LLM-COP-106): --ink, not an owner role, and no accent text on it —
        # its inks and links are --paper/--line and a filled button takes a
        # --paper ring (style.css, .block-card).
        (".block-card", "var(--ink)"),
    ],
    "v2": [
        (".brand-avatar", "var(--v2-navy)"),
        (
            ".v2-hero-photo",
            "linear-gradient(170deg, #7d99ad 0%, #94a98c 45%, #6f8663 100%)",
        ),
        (
            ".v2-hero-fade",
            (
                "linear-gradient(to bottom, rgba(247, 250, 252, 0) 0%,"
                " rgba(247, 250, 252, 0.75) 72%, var(--v2-page) 100%)"
            ),
        ),
        (
            ".v2-hero-rule",
            (
                "linear-gradient( to right, rgba(20, 50, 74, 0) 0%,"
                " rgba(20, 50, 74, 0.38) 22%, rgba(20, 50, 74, 0.38) 78%,"
                " rgba(20, 50, 74, 0) 100% )"
            ),
        ),
        # The phone's selected tab (LLM-COP-84): white text on navy, no
        # accent text, the .brand-avatar case.
        ('.v2-band-tab[aria-selected="true"]', "var(--v2-navy)"),
        (".portrait", "#eceff1"),
        (".v2-contact-card", "var(--v2-navy)"),
        (
            ".v2-contact-form input, .v2-contact-form textarea",
            "rgba(255, 255, 255, 0.07)",
        ),
        (".v2-footer", "var(--v2-navy-deep)"),
        (".dialog-backdrop", "rgba(12, 31, 46, 0.58)"),
    ],
}


def _owner_role_tokens(skin):
    """Every token name ROLE_TOKENS[skin] owns: its `--…` scalar values plus
    the token name of each row in `rings`."""
    from app.palette import ROLE_TOKENS

    role = ROLE_TOKENS[skin]
    scalars = {
        value
        for value in role.values()
        if isinstance(value, str) and value.startswith("--")
    }
    return scalars | {token for token, _grounds in role["rings"]}


def _unaccounted_backgrounds(filename, surfaces, skin):
    """The `background` declarations the elimination does not account for."""
    owner = _owner_role_tokens(skin)
    root = _root(filename)
    survivors = []
    for _at_rules, selectors, body in _rules(_source(filename)):
        for prop, value in _declarations(body):
            if prop != "background":
                continue
            if value in ("none", "transparent"):
                continue
            match = _VAR.match(value)
            if match is not None and match.group(1) in owner:
                continue
            if _resolve(root, value).casefold() in surfaces:
                continue
            survivors.append((", ".join(selectors), value))
    return survivors


@pytest.mark.parametrize(
    "filename,surfaces,skin",
    (
        ("style.css", V1_SURFACES, "v1"),
        ("style-v2.css", V2_SURFACES, "v2"),
    ),
    ids=["v1", "v2"],
)
def test_the_surface_elimination_is_still_exhaustive(filename, surfaces, skin):
    """The SET is fenced here, which is what test_palette.py's value fence
    and app/palette.py's own comment both say is fenced since LLM-COP-47.

    THE FILTER, pinned, because a fence over an enumeration is only worth
    what its recipe is worth:

    Over every rule `_rules(source)` returns, INCLUDING RULES NESTED IN
    AT-RULES, take each declaration whose property is exactly `background`
    (the shorthand; no `background-*` longhand), then drop, in order:

    1. values `none` and `transparent` — they paint nothing;
    2. values of the exact form `var(--T)` where `--T` is an OWNER-ROLE
       token of that skin — every `--…` scalar value of `ROLE_TOKENS[skin]`
       plus each ring token name from its `rings` row — because those
       grounds are derived *from* the owner's pick and the accent is never
       drawn as text on itself;
    3. whatever `_resolve(_root(file), value)` yields, case-folded, that is
       a member of the skin's `SURFACES` tuple.

    What survives is the set the elimination-list comment enumerates.

    MEASURED, by running the filter over the shipped files:

    * style.css — 23 background declarations, of which 11 surface, 4
      owner-role, 1 transparent and 5 none are dropped, leaving the TWO the
      V1 comment names: the login dialog's scrim, which carries no text, and
      LLM-COP-106's .block-card, which carries no accent text.
    * style-v2.css — 30 declarations, of which 7 surface, 4 owner-role, 1
      transparent and 8 none are dropped, leaving the TEN the V2 comment
      lists (re-measured for LLM-COP-84, whose switch added a selected tab
      on navy, a tab list on --v2-card and an unselected tab of `none`).

    THE FOUR-WAY RECONCILIATION with the eleven entries that list used to
    carry, 11 − 3 + 1 == 9 (ten since LLM-COP-84's selected tab),
    recorded because a reader who counts will otherwise find three of them
    missing and one they never saw:

    * `.portrait.has-image` and the phone-breakpoint `.v2-contact-band` are
      `background: none` and go at step 1;
    * `.v2-band-media-left .v2-section-label::after` takes
      `var(--v2-rust-edge)`, which IS `ROLE_TOKENS["v2"]["accent_edge"]`, so
      it goes at step 2 — and it was equally an owner role, `var(--v2-rust)`,
      on the day the list was written;
    * `.brand-avatar` survives every step and was absent from the list: its
      rule predates the list rather than postdating it, so the enumeration
      was incomplete when written.

    WHAT THIS STILL CANNOT SAY is which of these grounds accent-coloured
    text is actually painted on — no stylesheet answers that, and
    app/palette.py records the gap and the rendered-DOM shape that would
    close it.
    """
    assert (
        _unaccounted_backgrounds(filename, surfaces, skin)
        == UNACCOUNTED[skin]
    )
