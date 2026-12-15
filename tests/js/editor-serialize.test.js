/* app/static/editor.js — serialize(), the client twin of app/sanitize.py
 * (LLM-COP-14 covering LLM-COP-4 and LLM-COP-6).
 *
 * serialize() is not exported, so it is reached the way the product reaches
 * it: createRichEditor({}, {editable: root, toolbar: false}).getHTML().
 * Adopt mode with no toolbar never dereferences `mount` and never touches
 * `document` — editor.js:196 short-circuits the createElement, :197/:290
 * are gated on `adopted` and :221/:289 on `toolbar` — so a plain object
 * tree is enough and no DOM library is needed.
 *
 * The caret pair richCaretOffset / richCaretPoint is exported, and is
 * tested here beside serialize because the two must count the same units
 * (LLM-COP-135).
 *
 * WHAT THIS DOES NOT PROVE. The node trees below are hand-built literals.
 * They say what serialize() does with a given shape; they say NOTHING about
 * the shape Chrome's contenteditable actually hands it. That shape (an
 * empty line is <div><br></div>) is settled in a real browser by
 * tests/browser/test_browser_panel.py
 * test_an_empty_line_is_stored_as_one_break. Nor is any of the event
 * wiring, execCommand or paste handling covered; those need a DOM.
 */
"use strict";

const test = require("node:test");
const assert = require("node:assert");

const { loadModule, el, text } = require("./harness.js");

/* One editable's worth of nodes through the real getHTML() path. */
function serialized(createRichEditor, children) {
  const root = el("div", {}, children);
  return createRichEditor({}, { editable: root, toolbar: false }).getHTML();
}

/* The contract the contrast case breaks: an href whose scheme is outside
 * the allowlist loses its <a> and keeps only its text, exactly as
 * app/sanitize.py's _safe_href does server-side. */
function unsafeSchemeContract(createRichEditor) {
  assert.strictEqual(
    serialized(createRichEditor, [
      el("a", { href: "javascript:alert(1)" }, [text("click me")])
    ]),
    "click me",
    "an unsafe scheme drops the link and keeps its text"
  );
}

test("b and i normalise to strong and em", () => {
  const { createRichEditor } = loadModule("editor.js");
  assert.strictEqual(
    serialized(createRichEditor, [
      el("b", {}, [text("bold")]),
      el("i", {}, [text("italic")]),
      el("strong", {}, [text("already")]),
      el("em", {}, [text("also")])
    ]),
    "<strong>bold</strong><em>italic</em><strong>already</strong><em>also</em>"
  );
});

test("text is escaped: & and < and > never come out raw", () => {
  const { createRichEditor } = loadModule("editor.js");
  assert.strictEqual(
    serialized(createRichEditor, [text("a < b & c > d")]),
    "a &lt; b &amp; c &gt; d"
  );
});

test("br survives and block wrappers become br", () => {
  const { createRichEditor } = loadModule("editor.js");
  assert.strictEqual(
    serialized(createRichEditor, [text("one"), el("br"), text("two")]),
    "one<br>two",
    "an explicit br is kept"
  );
  assert.strictEqual(
    serialized(createRichEditor, [
      el("div", {}, [text("first")]),
      el("p", {}, [text("second")])
    ]),
    "first<br>second",
    "the first wrapper adds no leading br; each one after it becomes a break"
  );
});

test("script and style are dropped with their content", () => {
  const { createRichEditor } = loadModule("editor.js");
  // Keeping the text would hand the server script source as ordinary page
  // copy, which it can no longer tell apart — see editor.js:33-35.
  assert.strictEqual(
    serialized(createRichEditor, [
      text("before"),
      el("script", {}, [text("alert(1)")]),
      el("style", {}, [text("body{display:none}")]),
      text("after")
    ]),
    "beforeafter"
  );
});

test("an unsafe scheme drops the link and keeps its text", () => {
  const { createRichEditor } = loadModule("editor.js");
  unsafeSchemeContract(createRichEditor);
});

test("a mailto: href survives, with its apostrophe escaped to &#x27;", () => {
  const { createRichEditor } = loadModule("editor.js");
  // &#x27; matches Python's html.escape(quote=True) byte for byte, so the
  // value does not change shape on its first save.
  assert.strictEqual(
    serialized(createRichEditor, [
      el("a", { href: "mailto:o'brien@example.com" }, [text("Sähköposti")])
    ]),
    '<a href="mailto:o&#x27;brien@example.com">Sähköposti</a>'
  );
});

test("an unknown tag unwraps, keeping its text and its allowed children", () => {
  const { createRichEditor } = loadModule("editor.js");
  assert.strictEqual(
    serialized(createRichEditor, [
      el("span", { style: "color:red" }, [
        text("plain "),
        el("b", {}, [text("bold")])
      ])
    ]),
    "plain <strong>bold</strong>"
  );
});

test("CONTRAST: dropping the scheme allowlist check lets javascript: through", () => {
  // loadModule OUTSIDE the assert.throws: a stale anchor must fail this
  // test loudly with AnchorNotFound, not satisfy it.
  const { createRichEditor } = loadModule("editor.js", {
    from: "SAFE_SCHEMES.indexOf(scheme.toLowerCase()) === -1",
    to: "false"
  });
  assert.throws(
    () => unsafeSchemeContract(createRichEditor),
    assert.AssertionError,
    "an allowlist that accepts every scheme must fail the contract"
  );
});

/* -- a line's placeholder br (LLM-COP-135) --
 *
 * A browser holds an empty line open with a <br> inside its div; that br is
 * not a break of its own. Typing "ab", Enter, Enter, "X" must store
 * ab<br><br>X (X on line 3), not ab<br><br><br>X. */

const LINE_CASES = {
  between: () => [
    text("ab"),
    el("div", {}, [el("br")]),
    el("div", {}, [text("X")])
  ],
  trailing: () => [text("ab"), el("div", {}, [el("br")])],
  leading: () => [el("div", {}, [el("br")]), el("div", {}, [text("X")])],
  firefox: () => [
    el("div", {}, [text("ab"), el("br")]),
    el("div", {}, [text("cd")])
  ],
  // Chrome with bold on: the placeholder sits inside the line's <b>.
  bold: () => [
    el("b", {}, [text("ab")]),
    el("div", {}, [el("b", {}, [el("br")])]),
    el("div", {}, [el("b", {}, [text("X")])])
  ],
  boldTrailing: () => [
    el("b", {}, [text("ab")]),
    el("div", {}, [el("b", {}, [el("br")])])
  ],
  // "ab", Enter, "cd", Shift+Enter: the line keeps one <br> and holds
  // the empty last line open with its placeholder.
  shiftEnter: () => [
    text("ab"),
    el("div", {}, [text("cd"), el("br"), el("br")])
  ],
  shiftEnterMid: () => [
    text("x"),
    el("div", {}, [text("ab"), el("br"), el("br")]),
    el("div", {}, [text("cd")])
  ],
  // Pasted HTML that nests line divs, its last inner line empty.
  nestedEnd: () => [
    text("x"),
    el("div", { dir: "ltr" }, [
      el("div", {}, [text("a")]),
      el("div", {}, [el("br")])
    ])
  ],
  nestedMid: () => [
    text("x"),
    el("div", { dir: "ltr" }, [
      el("div", {}, [text("a")]),
      el("div", {}, [el("br")])
    ]),
    el("div", {}, [text("Z")])
  ]
};

function emptyLineBetweenContract(createRichEditor) {
  assert.strictEqual(
    serialized(createRichEditor, LINE_CASES.between()),
    "ab<br><br>X",
    "an empty line between two lines is one break"
  );
}

function trailingEmptyLineContract(createRichEditor) {
  // A trailing <br> makes no line of its own, so the empty last line
  // needs the second break to show.
  assert.strictEqual(
    serialized(createRichEditor, LINE_CASES.trailing()),
    "ab<br><br>",
    "a trailing empty line keeps the break that shows it"
  );
}

function leadingEmptyLineContract(createRichEditor) {
  assert.strictEqual(
    serialized(createRichEditor, LINE_CASES.leading()),
    "<br>X",
    "a leading empty line is kept"
  );
}

function placeholderAfterTextContract(createRichEditor) {
  assert.strictEqual(
    serialized(createRichEditor, LINE_CASES.firefox()),
    "ab<br>cd",
    "a placeholder br after text in a line is dropped"
  );
}

function storedTextContract(createRichEditor) {
  // The owner chose to leave text already saved as it is: flat text and
  // <br>s, as stored, must serialize back to themselves.
  assert.strictEqual(
    serialized(createRichEditor, [text("ab"), el("br"), el("br"), text("X")]),
    "ab<br><br>X"
  );
  assert.strictEqual(
    serialized(createRichEditor, [text("ab"), el("br"), el("br")]),
    "ab<br><br>"
  );
  assert.strictEqual(
    serialized(createRichEditor, [
      text("ab"), el("br"), el("br"), el("br"), text("X")
    ]),
    "ab<br><br><br>X",
    "text saved before the fix is not rewritten"
  );
}

function boldEmptyLineContract(createRichEditor) {
  assert.strictEqual(
    serialized(createRichEditor, LINE_CASES.bold()),
    "<strong>ab</strong><br><br><strong>X</strong>",
    "an empty line typed in bold is one break"
  );
  assert.strictEqual(
    serialized(createRichEditor, LINE_CASES.boldTrailing()),
    "<strong>ab</strong><br><br>",
    "a trailing empty line typed in bold keeps the break that shows it"
  );
}

function shiftEnterContract(createRichEditor) {
  assert.strictEqual(
    serialized(createRichEditor, LINE_CASES.shiftEnter()),
    "ab<br>cd<br><br>",
    "a last line ending in Shift+Enter keeps its empty line"
  );
  assert.strictEqual(
    serialized(createRichEditor, LINE_CASES.shiftEnterMid()),
    "x<br>ab<br><br>cd",
    "a Shift+Enter line in the middle adds nothing"
  );
}

function nestedLinesContract(createRichEditor) {
  assert.strictEqual(
    serialized(createRichEditor, LINE_CASES.nestedEnd()),
    "x<br>a<br><br>",
    "nested lines ending in an empty line add one trailing break, once"
  );
  assert.strictEqual(
    serialized(createRichEditor, LINE_CASES.nestedMid()),
    "x<br>a<br><br>Z",
    "nested lines ending in an empty line, mid-field, keep one empty line"
  );
}

test("an empty line between two lines is one break", () => {
  emptyLineBetweenContract(loadModule("editor.js").createRichEditor);
});

test("a trailing empty line keeps the break that shows it", () => {
  trailingEmptyLineContract(loadModule("editor.js").createRichEditor);
});

test("a leading empty line is kept", () => {
  leadingEmptyLineContract(loadModule("editor.js").createRichEditor);
});

test("a placeholder br after text in a line is dropped", () => {
  placeholderAfterTextContract(loadModule("editor.js").createRichEditor);
});

test("an empty line typed in bold is one break", () => {
  boldEmptyLineContract(loadModule("editor.js").createRichEditor);
});

test("a last line ending in Shift+Enter keeps its empty line", () => {
  shiftEnterContract(loadModule("editor.js").createRichEditor);
});

test("nested lines ending in an empty line keep exactly that line", () => {
  nestedLinesContract(loadModule("editor.js").createRichEditor);
});

test("stored text is a fixed point", () => {
  storedTextContract(loadModule("editor.js").createRichEditor);
});

const SERIALIZE_PLANTS = [
  {
    name: "the old line join, separator and placeholder both kept",
    contract: emptyLineBetweenContract,
    from:
      "          var content = serialize(child, true);\n" +
      "          var opensWithBreak = Boolean(out || lineBefore);\n" +
      '          out += (opensWithBreak ? "<br>" : "") + content;\n' +
      "          emptyLine = (opensWithBreak && !content) ||\n" +
      "            ENDS_IN_BREAK.test(content);\n" +
      "          lineBefore = true;",
    to: '          out += (out ? "<br>" : "") + serialize(child);'
  },
  {
    name: "no extra break for an empty last line",
    contract: trailingEmptyLineContract,
    from: '    if (endsInEmptyLine) out += "<br>";',
    to: ""
  },
  {
    name: "the separator keyed on non-empty output",
    contract: leadingEmptyLineContract,
    from: "Boolean(out || lineBefore)",
    to: "Boolean(out)"
  },
  {
    name: "the placeholder dropped only when it is the line's only child",
    contract: placeholderAfterTextContract,
    from: "if (!(line && i === children.length - 1)) out += \"<br>\";",
    to: "if (!(line && children.length === 1)) out += \"<br>\";"
  },
  {
    name: "a top-level br before another br collapsed",
    contract: storedTextContract,
    from: "if (!(line && i === children.length - 1)) out += \"<br>\";",
    to:
      "if (!(line && i === children.length - 1) && " +
      "!(!line && children[i + 1] && children[i + 1].tagName === \"BR\")) " +
      "out += \"<br>\";"
  },
  {
    name: "a line's end not passed into its bold",
    contract: boldEmptyLineContract,
    from: 'wrap("strong", serialize(child, ends))',
    to: 'wrap("strong", serialize(child))'
  },
  {
    name: "an emptied bold kept as <strong></strong>",
    contract: boldEmptyLineContract,
    from: 'return inner ? "<" + tag + ">" + inner + "</" + tag + ">" : "";',
    to: 'return "<" + tag + ">" + inner + "</" + tag + ">";'
  },
  {
    name: "a nested line adding its own trailing break",
    contract: nestedLinesContract,
    from: "    if (line) endsInEmptyLine = false;\n",
    to: ""
  },
  {
    name: "a line ending in a kept br not counted as an empty last line",
    contract: shiftEnterContract,
    from: "emptyLine = (opensWithBreak && !content) ||\n            ENDS_IN_BREAK.test(content);",
    to: "emptyLine = opensWithBreak && !content;"
  }
];

for (const plant of SERIALIZE_PLANTS) {
  test(`CONTRAST: ${plant.name} fails its contract`, () => {
    const { createRichEditor } = loadModule("editor.js", plant);
    assert.throws(
      () => plant.contract(createRichEditor),
      assert.AssertionError
    );
  });
}

/* -- the caret agrees with serialize --
 *
 * A redraw sets the field from its saved text and puts the caret back by
 * count: richCaretOffset on the typed tree, richCaretPoint on the saved
 * one. For each tree above, the start and end of every line must come
 * back on the same line and column. */

// The field a redraw draws from the saved string: text, <br> and the
// strong/em it may hold (these cases use no entity and no link).
function flatTree(html) {
  const root = el("div", {}, []);
  const open = [root];
  for (const token of html.split(/(<[^>]+>)/)) {
    const top = open[open.length - 1];
    if (!token) continue;
    if (token === "<br>") top.childNodes.push(el("br"));
    else if (token.startsWith("</")) open.pop();
    else if (token.startsWith("<")) {
      const inline = el(token.slice(1, -1), {}, []);
      top.childNodes.push(inline);
      open.push(inline);
    } else top.childNodes.push(text(token));
  }
  return root;
}

// Line and column of a point in a redrawn tree, in document order.
function lineColumn(flat, point) {
  let line = 0;
  let column = 0;
  function walk(parent) {
    for (let i = 0; i < parent.childNodes.length; i++) {
      if (point.node === parent && i === point.offset) return true;
      const child = parent.childNodes[i];
      if (child === point.node) {
        column += point.offset;
        return true;
      }
      if (child.nodeType === 3) column += child.nodeValue.length;
      else if (child.tagName === "BR") {
        line += 1;
        column = 0;
      } else if (walk(child)) return true;
    }
    return point.node === parent;
  }
  walk(flat);
  return [line, column];
}

// Each case's carets: [node, offset] in the typed tree, and the line and
// column the owner sees it at. Functions, so only the named case's
// nodes are read.
function caretsOf(name, root) {
  const k = root.childNodes;
  return {
    between: () => [
      [k[0], 0, 0, 0], [k[0], 2, 0, 2],
      [k[1], 0, 1, 0],
      [k[2].childNodes[0], 0, 2, 0], [k[2].childNodes[0], 1, 2, 1]
    ],
    trailing: () => [
      [k[0], 0, 0, 0], [k[0], 2, 0, 2],
      [k[1], 0, 1, 0]
    ],
    leading: () => [
      [k[0], 0, 0, 0],
      [k[1].childNodes[0], 0, 1, 0], [k[1].childNodes[0], 1, 1, 1]
    ],
    firefox: () => [
      [k[0].childNodes[0], 0, 0, 0], [k[0].childNodes[0], 2, 0, 2],
      [k[1].childNodes[0], 0, 1, 0], [k[1].childNodes[0], 2, 1, 2]
    ],
    bold: () => [
      [k[0].childNodes[0], 0, 0, 0], [k[0].childNodes[0], 2, 0, 2],
      [k[1].childNodes[0], 0, 1, 0],
      [k[2].childNodes[0].childNodes[0], 0, 2, 0],
      [k[2].childNodes[0].childNodes[0], 1, 2, 1]
    ],
    boldTrailing: () => [
      [k[0].childNodes[0], 0, 0, 0], [k[0].childNodes[0], 2, 0, 2],
      [k[1].childNodes[0], 0, 1, 0]
    ],
    shiftEnter: () => [
      [k[0], 0, 0, 0], [k[0], 2, 0, 2],
      [k[1].childNodes[0], 0, 1, 0], [k[1].childNodes[0], 2, 1, 2],
      [k[1], 2, 2, 0]
    ],
    shiftEnterMid: () => [
      [k[0], 0, 0, 0], [k[0], 1, 0, 1],
      [k[1].childNodes[0], 0, 1, 0], [k[1].childNodes[0], 2, 1, 2],
      [k[1], 2, 2, 0],
      [k[2].childNodes[0], 0, 3, 0], [k[2].childNodes[0], 2, 3, 2]
    ],
    nestedEnd: () => [
      [k[0], 0, 0, 0], [k[0], 1, 0, 1],
      [k[1].childNodes[0].childNodes[0], 0, 1, 0],
      [k[1].childNodes[0].childNodes[0], 1, 1, 1],
      [k[1].childNodes[1], 0, 2, 0]
    ],
    nestedMid: () => [
      [k[0], 0, 0, 0], [k[0], 1, 0, 1],
      [k[1].childNodes[0].childNodes[0], 0, 1, 0],
      [k[1].childNodes[0].childNodes[0], 1, 1, 1],
      [k[1].childNodes[1], 0, 2, 0],
      [k[2].childNodes[0], 0, 3, 0], [k[2].childNodes[0], 1, 3, 1]
    ]
  }[name]();
}

function caretContract(module) {
  const { createRichEditor, richCaretOffset, richCaretPoint } = module;
  for (const name of Object.keys(LINE_CASES)) {
    const root = el("div", {}, LINE_CASES[name]());
    const saved = createRichEditor({}, { editable: root, toolbar: false })
      .getHTML();
    const flat = flatTree(saved);
    for (const [node, offset, line, column] of caretsOf(name, root)) {
      const units = richCaretOffset(root, node, offset);
      assert.deepStrictEqual(
        lineColumn(flat, richCaretPoint(flat, units)),
        [line, column],
        `${name}: the caret at line ${line}, column ${column} comes back there`
      );
    }
  }
}

test("a caret at each line's start and end survives a redraw", () => {
  caretContract(loadModule("editor.js"));
});

test("CONTRAST: counting the placeholder br puts the caret one unit late", () => {
  const module = loadModule("editor.js", {
    from: "if (!(line && i === kids.length - 1)) count += 1;",
    to: "count += 1;"
  });
  assert.throws(() => caretContract(module), assert.AssertionError);
});

test("CONTRAST: a line's end not passed into its bold counts the bold placeholder", () => {
  const module = loadModule("editor.js", {
    from: "} else if (walk(child, line && i === kids.length - 1)) {",
    to: "} else if (walk(child, false)) {"
  });
  assert.throws(() => caretContract(module), assert.AssertionError);
});

test("CONTRAST: a line break counted only after output loses a leading empty line", () => {
  const module = loadModule("editor.js", {
    from: "            anyBefore = true;\n            if (walk(child, true))",
    to: "            if (walk(child, true))"
  });
  assert.throws(() => caretContract(module), assert.AssertionError);
});
