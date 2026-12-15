/* app/static/blocks-panel.js — the block list's pure operations
 * (LLM-COP-107, the front end of LLM-COP-101).
 *
 * The view is driven in a real browser (tests/browser/test_browser_panel.py);
 * these cover the list operations it is built on, which touch nothing but
 * the arrays and payloads they are handed. The sandbox has no `document`, so
 * an operation that reached for the DOM would turn red here.
 */
"use strict";

const test = require("node:test");
const assert = require("node:assert");

const { loadModule } = require("./harness.js");

// The bootstrap's own shapes (app/blocks.py), the parts these tests read.
const DEFAULT_ORDER = {
  tietoa: ["section_label", "nostolause", "leipäteksti", "facts"]
};
const ELEMENTS = {
  tietoa: ["section_label", "nostolause", "leipäteksti", "facts"]
};

function panel() {
  return loadModule("blocks-panel.js").createBlocksPanel;
}

function fields(names) {
  return names.map((name) => ({ type: "field", name }));
}

// JSON round trip: the sandbox's arrays come from another realm, and
// deepStrictEqual compares prototypes.
function plain(value) {
  return JSON.parse(JSON.stringify(value));
}

test("materialize gives DEFAULT_ORDER for an untouched section (LLM-COP-107)", () => {
  const { materialize } = panel();
  // An element switched off is still in the list: `hidden` decides whether
  // it is drawn, the list decides where.
  const payload = {
    nostolause: "Lause",
    hidden: ["nostolause"],
    blocks: null
  };
  const blocks = materialize("tietoa", payload, DEFAULT_ORDER);
  assert.deepStrictEqual(plain(blocks), fields(DEFAULT_ORDER.tietoa));
  assert.deepStrictEqual(plain(payload), {
    nostolause: "Lause",
    hidden: ["nostolause"],
    blocks: fields(DEFAULT_ORDER.tietoa)
  }, "nothing else in the payload changes");
});

test("materialize keeps a list the owner already has, even an empty one", () => {
  const { materialize } = panel();
  const mine = [{ type: "heading", text: "Oma" }];
  const payload = { blocks: mine };
  assert.strictEqual(materialize("tietoa", payload, DEFAULT_ORDER), mine);
  const empty = { blocks: [] };
  assert.deepStrictEqual(plain(materialize("tietoa", empty, DEFAULT_ORDER)), []);
});

test("insertAt keeps every other block, at first, middle and last", () => {
  const { insertAt } = panel();
  const block = { type: "phone", text: "040" };
  for (const [index, expected] of [
    [0, ["new", "a", "b", "c"]],
    [2, ["a", "b", "new", "c"]],
    [3, ["a", "b", "c", "new"]]
  ]) {
    const blocks = fields(["a", "b", "c"]);
    insertAt(blocks, index, block);
    assert.deepStrictEqual(
      blocks.map((b) => (b === block ? "new" : b.name)),
      expected,
      `insert at ${index}`
    );
  }
});

test("move keeps every other block, at first, middle and last", () => {
  const { move } = panel();
  for (const [from, to, expected] of [
    [0, 1, ["b", "a", "c", "d"]],
    [2, 1, ["a", "c", "b", "d"]],
    [3, 2, ["a", "b", "d", "c"]],
    [2, 3, ["a", "b", "d", "c"]]
  ]) {
    const blocks = fields(["a", "b", "c", "d"]);
    move(blocks, from, to);
    assert.deepStrictEqual(
      blocks.map((b) => b.name),
      expected,
      `move ${from} -> ${to}`
    );
  }
});

test("remove keeps every other block, at first, middle and last", () => {
  const { remove } = panel();
  for (const [index, expected] of [
    [0, ["b", "c"]],
    [1, ["a", "c"]],
    [2, ["a", "b"]]
  ]) {
    const blocks = fields(["a", "b", "c"]);
    const gone = remove(blocks, index);
    assert.strictEqual(gone.name, ["a", "b", "c"][index]);
    assert.deepStrictEqual(blocks.map((b) => b.name), expected);
  }
});

test("addable lists exactly the deleted elements", () => {
  const { addable, remove, insertAt } = panel();
  const blocks = fields(ELEMENTS.tietoa);
  assert.deepStrictEqual(plain(addable("tietoa", blocks, ELEMENTS)), []);
  const gone = remove(blocks, 2);
  assert.deepStrictEqual(plain(addable("tietoa", blocks, ELEMENTS)), ["leipäteksti"]);
  insertAt(blocks, 1, gone);
  assert.deepStrictEqual(plain(addable("tietoa", blocks, ELEMENTS)), []);
  // A new block of another type never stands for an element.
  blocks.push({ type: "text", text: "nostolause" });
  assert.deepStrictEqual(plain(addable("tietoa", blocks, ELEMENTS)), []);
});

test("newBlock gives each type its keys in order, every address unset", () => {
  const { newBlock } = panel();
  const types = {
    button: {
      text: { type: "plain", cap: 60 },
      target: { type: "target", choices: ["contact", "section"] },
      href: { type: "by_target" }
    },
    list: { items: { type: "list", cap: 50 } },
    link: { text: { type: "plain" }, href: { type: "href" } }
  };
  assert.deepStrictEqual(plain(newBlock("button", types)), {
    type: "button", text: "", target: "contact", href: ""
  });
  assert.deepStrictEqual(plain(newBlock("list", types)), { type: "list", items: [] });
  assert.deepStrictEqual(plain(newBlock("link", types)), {
    type: "link", text: "", href: ""
  });
});

test("otherFields is every labelled field no element row edits, then the switch-only names", () => {
  const { otherFields } = panel();
  const kindFields = {
    yhteydenotto: {
      name_label: {}, send_label: {}, phone: {}, notice_text: {},
      notice_on: {}, hidden: {}
    },
    hero: { kicker: {}, brand: {}, portrait: {} }
  };
  const labels = {
    yhteydenotto: {
      name_label: "Nimikentän otsikko", send_label: "Painike",
      phone: "Puhelinnumero", notice_text: "Ilmoitusteksti"
    },
    hero: { kicker: "Yläotsikko", brand: "Sivuston nimi" }
  };
  const elements = {
    yhteydenotto: ["send_label", "phone", "notice"],
    hero: ["kicker"]
  };
  // notice_text is the notice element's own field, so it is a block row.
  assert.deepStrictEqual(
    plain(otherFields("yhteydenotto", kindFields, labels, elements, ["phone", "send_label"])),
    ["name_label"]
  );
  assert.deepStrictEqual(
    plain(otherFields("hero", kindFields, labels, elements, ["kicker", "header_contact"])),
    ["brand", "header_contact"]
  );
});

test("addressUnset is a link or an address target with an empty href, nothing else", () => {
  const { addressUnset } = panel();
  assert.strictEqual(addressUnset({ type: "link", text: "x", href: "" }), true);
  assert.strictEqual(addressUnset({ type: "link", text: "x", href: "https://a.fi" }), false);
  for (const target of ["section", "email", "url"]) {
    assert.strictEqual(addressUnset({ type: "button", target, href: "" }), true, target);
  }
  assert.strictEqual(addressUnset({ type: "button", target: "contact", href: "" }), false);
  assert.strictEqual(addressUnset({ type: "button", target: "phone", href: "" }), false);
  assert.strictEqual(addressUnset({ type: "heading", text: "" }), false);
});

/* ---- LLM-COP-120: the drag's move and the move between sections ---- */

const LABELLED = {
  tietoa: ["section_label", "nostolause", "leipäteksti", "facts"],
  palvelut: ["section_label", "services"]
};

test("moveTo keeps every block once, for every from/to pair (LLM-COP-120)", () => {
  const { moveTo } = panel();
  const names = ["a", "b", "c", "d", "e"];
  for (let from = 0; from < names.length; from++) {
    for (let to = 0; to <= names.length; to++) {
      const blocks = fields(names);
      moveTo(blocks, from, to);
      const got = blocks.map((b) => b.name);
      assert.deepStrictEqual([...got].sort(), names, `${from} -> ${to} is a permutation`);
      // `to` is the gap before the block now at `to`, counted before the
      // block is taken out: it lands just before that block, or last.
      const expected = names.slice();
      const [moved] = expected.splice(from, 1);
      const before = to < names.length ? names[to] : null;
      const at = before === null || before === moved
        ? (before === null ? expected.length : from)
        : expected.indexOf(before);
      expected.splice(at, 0, moved);
      assert.deepStrictEqual(got, expected, `${from} -> ${to}`);
    }
  }
});

test("moveTo never moves or passes the pinned label", () => {
  const { moveTo } = panel();
  const order = LABELLED.tietoa;
  // The label itself does not move.
  let blocks = fields(order);
  moveTo(blocks, 0, 3);
  assert.deepStrictEqual(blocks.map((b) => b.name), order);
  // Nothing lands above it: a drop at 0 lands right under it.
  blocks = fields(order);
  moveTo(blocks, 2, 0);
  assert.deepStrictEqual(blocks.map((b) => b.name), [
    "section_label", "leipäteksti", "nostolause", "facts"
  ]);
  blocks = fields(order);
  moveTo(blocks, 3, 1);
  assert.deepStrictEqual(blocks.map((b) => b.name), [
    "section_label", "facts", "nostolause", "leipäteksti"
  ]);
});

test("takeOut refuses a field block, and an untouched section stays null", () => {
  const { takeOut } = panel();
  const stored = { blocks: fields(LABELLED.tietoa) };
  assert.strictEqual(takeOut("tietoa", stored, 1, LABELLED), null);
  assert.deepStrictEqual(plain(stored.blocks), fields(LABELLED.tietoa), "no change");
  const untouched = { nostolause: "Lause", blocks: null };
  assert.strictEqual(takeOut("tietoa", untouched, 1, LABELLED), null);
  assert.strictEqual(untouched.blocks, null, "a refused move materializes nothing");
});

test("takeOut takes an added block and keeps every other one", () => {
  const { takeOut } = panel();
  const phone = { type: "phone", text: "040" };
  const payload = { blocks: [...fields(["section_label", "nostolause"]), phone] };
  assert.strictEqual(takeOut("tietoa", payload, 2, LABELLED), phone);
  assert.deepStrictEqual(plain(payload.blocks), fields(["section_label", "nostolause"]));
});

test("a move into an untouched section materializes it from DEFAULT_ORDER plus the block", () => {
  const { putIn } = panel();
  const link = { type: "link", text: "Ajanvaraus", href: "" };
  const untouched = { services: [], blocks: null };
  putIn("palvelut", untouched, link, LABELLED);
  assert.deepStrictEqual(plain(untouched), {
    services: [],
    blocks: [...fields(LABELLED.palvelut), { type: "link", text: "Ajanvaraus", href: "" }]
  }, "the block lands last, after the kind's defaults, and nothing else changes");
  // A list the section already has keeps every block; the new one is last.
  const owned = { blocks: [{ type: "heading", text: "Oma" }] };
  putIn("palvelut", owned, link, LABELLED);
  assert.deepStrictEqual(plain(owned.blocks).map((b) => b.type), ["heading", "link"]);
  // A field block never lands in another kind's list.
  const other = { blocks: null };
  assert.strictEqual(putIn("palvelut", other, { type: "field", name: "facts" }, LABELLED), null);
  assert.strictEqual(other.blocks, null);
});

test("the type words are handed to the page's drag, one per block type (LLM-COP-127)", () => {
  // direct-edit.js names the block a refused move left in place by this
  // word ("Siirto epäonnistui: Puhelin jäi paikalleen"), from the panel's
  // own map rather than a second copy of it.
  const { typeWords } = panel();
  assert.deepStrictEqual(plain(typeWords), {
    heading: "Otsikko",
    text: "Teksti",
    button: "Painike",
    link: "Linkki",
    picture: "Kuva",
    list: "Lista",
    phone: "Puhelin",
    email: "Sähköposti"
  });
});

test("a picture row is named Kuva · Muotokuva or Kuva · Kuva, never its key (LLM-COP-154)", () => {
  // The pictures have no FIELD_LABELS entry, so without the panel's own
  // label a migrated list would show the raw key.
  const { typeWords, elementTypes, elementLabels } = panel();
  for (const [name, label] of [["portrait", "Muotokuva"], ["image", "Kuva"]]) {
    assert.strictEqual(typeWords[elementTypes[name]], "Kuva", name);
    assert.strictEqual(elementLabels[name], label, name);
  }
});

test("only a band's picture row stays in place; the portrait moves (LLM-COP-154)", () => {
  // No look draws a band's picture at its index until LLM-COP-147, so its
  // row gets no grip, no Ylös/Alas and no Siirrä; the Perus portrait is
  // drawn where its block sits, so its row moves like any other.
  const { stays } = panel();
  assert.strictEqual(stays({ type: "field", name: "image" }), true);
  assert.strictEqual(stays({ type: "field", name: "portrait" }), false);
  assert.strictEqual(stays({ type: "field", name: "section_label" }), false);
  assert.strictEqual(stays({ type: "picture", image: "", alt: "" }), false);
});
