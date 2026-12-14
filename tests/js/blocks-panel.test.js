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
