/* The one rich-text editor (LLM-COP-4, shared with direct edit LLM-COP-6).
 *
 * createRichEditor(mount, options) attaches a toolbar (bold/italic, also
 * Ctrl+B / Ctrl+I) and a contenteditable area to the mount element and
 * returns { getHTML, setHTML, focus, exec, undo, editable }. getHTML
 * serializes the DOM back to the sanitizer's allowlist — only strong,
 * em, br and a[href] ever come out (b normalizes to strong, i to em;
 * block breaks become br; an unsafe href drops the link and keeps its
 * text, mirroring app/sanitize.py). An empty line is one br, as typed
 * (LLM-COP-135).
 *
 * Two optional keys let direct edit reuse this instead of forking it,
 * and neither changes the path taken when it is not passed:
 *   options.editable      adopt this existing element as the editable —
 *                         do not create one, do not append it
 *   options.toolbar=false build no toolbar; the caller drives commands
 *                         through exec()
 *
 * createUndoStack(read, write) is the one snapshot undo implementation,
 * exported so plain fields (which have no editor) share it.
 *
 * richCaretOffset(root, node, offset) and richCaretPoint(root, units) turn
 * a caret into a count of serialize's output units and back, so a field
 * redrawn from its saved text gets its caret back on the same line.
 *
 * This module knows nothing about panels, sections, drafts or fetch —
 * options.onInput is its only way to speak.
 */
(function () {
  "use strict";

  var UNDO_LIMIT = 50;
  var UNDO_COALESCE = 600; // ms of quiet that ends one typing burst

  var SAFE_SCHEMES = ["http", "https", "mailto", "tel"];

  // Mirrors _DROP_WITH_CONTENT in app/sanitize.py: these go with their
  // subtree, not with their text kept. Keeping the text would hand the
  // server script or style source as ordinary characters, which it can
  // no longer tell apart — so it would store the junk as page copy.
  var DROP_WITH_CONTENT = ["script", "style"];

  function escapeText(text) {
    return text
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function escapeAttribute(value) {
    // &#x27; for the apostrophe, matching Python's html.escape(quote=True)
    // in app/sanitize.py exactly — the attribute is double-quoted either
    // way, so this is not a safety fix; it keeps the twin's bytes equal
    // to the server's so a value does not change shape on first save.
    return escapeText(value)
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#x27;");
  }

  /* The client twin of app/sanitize.py's _safe_href: same rules, same
   * normalization. The server stays authoritative — it sanitizes every
   * draft write and again on render — this only keeps what the owner
   * sees identical to what gets stored. */
  function safeHref(value) {
    if (typeof value !== "string") return null;
    var text = value.replace(/[\u0000-\u001f\u007f]/g, "").trim();
    if (!text) return null;
    if (text.charAt(0) === "#") return text;
    var colon = text.indexOf(":");
    if (colon === -1) return null;
    var scheme = text.slice(0, colon);
    // ASCII scheme grammar, so no Unicode case fold smuggles a name in.
    if (!/^[A-Za-z][A-Za-z0-9+.-]*$/.test(scheme)) return null;
    if (SAFE_SCHEMES.indexOf(scheme.toLowerCase()) === -1) return null;
    return text;
  }

  /* `line` is true for a node that ends a line: a div or p the browser
   * wraps a line in, and an inline element that is the last child of
   * one. A <br> that is the last child there is the placeholder that
   * holds the line open (Chrome's empty line is <div><br></div>, or
   * <div><b><br></b></div> with bold on; Firefox ends a line in one too),
   * not a break of its own, so it is left out: the break between lines
   * is the one each line after the first opens with. A strong or em left
   * with nothing in it is dropped with it. A field that ends in an empty
   * line, or in a line ending in a <br> it keeps (Shift+Enter), gets one
   * more <br>, because a trailing <br> makes no line of its own. Stored
   * text is flat (text and <br>), so it serializes back to itself.
   * richCaretOffset counts the same units. */
  // A line's serialized content that ends in a <br>, inside any inline
  // tags it closes.
  var ENDS_IN_BREAK = /<br>(<\/(strong|em|a)>)*$/;

  function wrap(tag, inner) {
    return inner ? "<" + tag + ">" + inner + "</" + tag + ">" : "";
  }

  function serialize(node, line) {
    var out = "";
    var lineBefore = false;
    var endsInEmptyLine = false;
    var children = node.childNodes;
    for (var i = 0; i < children.length; i++) {
      var child = children[i];
      var length = out.length;
      var emptyLine = false;
      var ends = line && i === children.length - 1;
      if (child.nodeType === Node.TEXT_NODE) {
        out += escapeText(child.nodeValue);
      } else if (child.nodeType === Node.ELEMENT_NODE) {
        var tag = child.tagName.toLowerCase();
        if (DROP_WITH_CONTENT.indexOf(tag) !== -1) {
          // Dropped with its subtree — no recursion, no text.
        } else if (tag === "br") {
          if (!(line && i === children.length - 1)) out += "<br>";
        } else if (tag === "b" || tag === "strong") {
          out += wrap("strong", serialize(child, ends));
        } else if (tag === "i" || tag === "em") {
          out += wrap("em", serialize(child, ends));
        } else if (tag === "a") {
          // getAttribute, not .href: the raw value is what the server
          // will judge, and .href would resolve it against the page.
          var href = safeHref(child.getAttribute("href"));
          if (href === null) {
            out += serialize(child, ends);
          } else {
            out +=
              '<a href="' +
              escapeAttribute(href) +
              '">' +
              serialize(child, ends) +
              "</a>";
          }
        } else if (tag === "div" || tag === "p") {
          // Browsers wrap lines in divs/ps inside contenteditable.
          var content = serialize(child, true);
          var opensWithBreak = Boolean(out || lineBefore);
          out += (opensWithBreak ? "<br>" : "") + content;
          emptyLine = (opensWithBreak && !content) ||
            ENDS_IN_BREAK.test(content);
          lineBefore = true;
        } else {
          out += serialize(child, ends);
        }
      }
      if (emptyLine) endsInEmptyLine = true;
      else if (out.length > length) endsInEmptyLine = false;
    }
    // A line inside a line leaves the trailing break to the field.
    if (line) endsInEmptyLine = false;
    if (endsInEmptyLine) out += "<br>";
    return out;
  }

  /* A caret (node, offset) inside root as a count of the units serialize
   * makes of what comes before it: each character, each <br> it keeps,
   * and the break each line after the first opens with. A placeholder
   * <br> counts nothing, as serialize leaves it out (LLM-COP-135). */
  function richCaretOffset(root, node, offset) {
    var count = 0;
    function walk(parent, line) {
      var kids = parent.childNodes;
      var anyBefore = false;
      for (var i = 0; i <= kids.length; i++) {
        if (parent === node && i === offset) return true;
        if (i === kids.length) break;
        var child = kids[i];
        var before = count;
        if (child.nodeType === 3) {
          if (child === node) {
            count += offset;
            return true;
          }
          count += child.nodeValue.length;
        } else if (child.nodeType === 1) {
          var tag = child.tagName;
          if (tag === "BR") {
            if (!(line && i === kids.length - 1)) count += 1;
          } else if (tag === "DIV" || tag === "P") {
            if (anyBefore) count += 1;
            anyBefore = true;
            if (walk(child, true)) return true;
          } else if (walk(child, line && i === kids.length - 1)) {
            return true;
          }
        }
        anyBefore = anyBefore || count > before;
      }
      return false;
    }
    walk(root, false);
    return count;
  }

  /* The point `units` into a field drawn from saved text: the inverse of
   * richCaretOffset over text and <br>, which is all the saved text
   * holds. A count that ends on a <br> is the point just after it, the
   * start of the next line. */
  function richCaretPoint(root, units) {
    var last = { node: root, offset: 0 };
    var found = null;
    function walk(parent) {
      for (var i = 0; i < parent.childNodes.length; i++) {
        var child = parent.childNodes[i];
        if (child.nodeType === 3) {
          if (units <= child.nodeValue.length) {
            found = { node: child, offset: units };
            return true;
          }
          units -= child.nodeValue.length;
          last = { node: child, offset: child.nodeValue.length };
        } else if (child.nodeType === 1) {
          if (child.tagName === "BR") {
            if (units === 0) {
              found = { node: parent, offset: i };
              return true;
            }
            units -= 1;
            last = { node: parent, offset: i + 1 };
          } else if (walk(child)) {
            return true;
          }
        }
      }
      return false;
    }
    walk(root);
    return found || last;
  }

  function placeCaretAtEnd(element) {
    var range = document.createRange();
    range.selectNodeContents(element);
    range.collapse(false);
    var selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
  }

  /* One snapshot stack over any read/write pair — the rich editor's
   * value, or a plain field's text. A burst of typing coalesces into a
   * single entry (the value as it stood before the burst began), so
   * Kumoa undoes a word rather than a keystroke. */
  function createUndoStack(read, write) {
    var stack = [];
    var previous = read();
    var coalescing = null;

    function settle() {
      coalescing = null;
      previous = read();
    }

    return {
      record: function () {
        if (coalescing) {
          clearTimeout(coalescing);
        } else {
          stack.push(previous);
          if (stack.length > UNDO_LIMIT) stack.shift();
        }
        coalescing = setTimeout(settle, UNDO_COALESCE);
      },
      undo: function () {
        if (coalescing) {
          clearTimeout(coalescing);
          coalescing = null;
        }
        if (!stack.length) return false;
        previous = stack.pop();
        write(previous);
        return true;
      },
      mark: function () {
        // A discrete entry at the current value, for a change that is
        // not typing. Unlike record() it never coalesces, so an undo
        // stops here instead of folding this into the burst before it;
        // unlike reset() the history under it survives.
        if (coalescing) {
          clearTimeout(coalescing);
          coalescing = null;
        }
        stack.push(read());
        if (stack.length > UNDO_LIMIT) stack.shift();
      },
      sync: function () {
        // The value changed by some means other than typing; make it
        // the baseline without pushing anything.
        if (coalescing) {
          clearTimeout(coalescing);
          coalescing = null;
        }
        previous = read();
      },
      reset: function () {
        stack.length = 0;
        if (coalescing) {
          clearTimeout(coalescing);
          coalescing = null;
        }
        previous = read();
      }
    };
  }

  function createRichEditor(mount, options) {
    options = options || {};

    // Adopt mode: the element already exists in the page (direct edit
    // binds one of page.html's own elements) — take it as it is.
    var adopted = !!options.editable;
    var editable = options.editable || document.createElement("div");
    if (!adopted) editable.className = "rich-editor";
    editable.contentEditable = "true";

    var toolbar = null;

    function command(name, value) {
      editable.focus();
      document.execCommand(name, false, value === undefined ? null : value);
      notify();
    }

    function addButton(label, title, name) {
      var button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.title = title;
      // mousedown, so the text selection in the editable survives.
      button.addEventListener("mousedown", function (event) {
        event.preventDefault();
        command(name);
      });
      toolbar.appendChild(button);
    }

    if (options.toolbar !== false) {
      toolbar = document.createElement("div");
      toolbar.className = "rich-toolbar";
      addButton("B", "Lihavoi (Ctrl+B)", "bold");
      addButton("I", "Kursivoi (Ctrl+I)", "italic");
    }

    editable.addEventListener("keydown", function (event) {
      if (!(event.ctrlKey || event.metaKey)) return;
      var key = event.key.toLowerCase();
      if (key === "b") {
        event.preventDefault();
        command("bold");
      } else if (key === "i") {
        event.preventDefault();
        command("italic");
      }
    });

    function notify() {
      if (options.onInput) options.onInput();
    }

    var undoStack = createUndoStack(
      function () {
        return serialize(editable);
      },
      function (html) {
        editable.innerHTML = html;
        placeCaretAtEnd(editable);
      }
    );

    // Set while a compound operation (link()) is running its own undo
    // bookkeeping, so execCommand's input event cannot add a second
    // entry for what is one action to the person pressing Kumoa.
    var ownUndo = false;

    editable.addEventListener("input", function () {
      if (!ownUndo) undoStack.record();
      notify();
    });

    /* Paste is where foreign HTML arrives. Parse it inert (DOMParser
     * never runs scripts or fetches resources, unlike innerHTML on a
     * detached node), run it through the same serialize() that governs
     * getHTML(), and insert only that — so what the owner sees is
     * already what the server would keep. */
    editable.addEventListener("paste", function (event) {
      var data = event.clipboardData;
      if (!data) return;
      event.preventDefault();
      var pastedHTML = data.getData("text/html");
      var fragment;
      if (pastedHTML) {
        var parsed = new DOMParser().parseFromString(pastedHTML, "text/html");
        fragment = serialize(parsed.body);
      } else {
        fragment = escapeText(data.getData("text/plain")).replace(
          /\r\n|\r|\n/g,
          "<br>"
        );
      }
      document.execCommand("insertHTML", false, fragment);
      undoStack.record();
      notify();
    });

    if (toolbar) mount.appendChild(toolbar);
    if (!adopted) mount.appendChild(editable);

    return {
      getHTML: function () {
        return serialize(editable);
      },
      setHTML: function (html) {
        // Values arrive server-sanitized (strong/em/br/a[href] only).
        // This is a field LOAD, so the stack is cleared deliberately:
        // the previous field's history must not be undoable into this
        // one. A change to the value being edited goes through link()
        // or ordinary typing, neither of which clears anything.
        editable.innerHTML = html;
        undoStack.reset();
      },
      focus: function () {
        editable.focus();
      },
      exec: function (name, value) {
        command(name, value);
      },
      link: function (url) {
        // The whole insert is ONE undo step: mark the value as it
        // stands, run the command with the input-driven recorder muted,
        // then normalize in place through serialize() so an href the
        // sanitizer would reject disappears here rather than silently
        // on save. Normalizing must not go through setHTML — that
        // clears the stack, which left Kumoa dead and threw away the
        // field's typing history with it.
        undoStack.mark();
        ownUndo = true;
        try {
          editable.focus();
          document.execCommand("createLink", false, url);
          editable.innerHTML = serialize(editable);
          placeCaretAtEnd(editable);
        } finally {
          ownUndo = false;
        }
        undoStack.sync();
        notify();
      },
      undo: function () {
        if (undoStack.undo()) notify();
      },
      editable: editable
    };
  }

  window.createRichEditor = createRichEditor;
  window.createUndoStack = createUndoStack;
  window.richCaretOffset = richCaretOffset;
  window.richCaretPoint = richCaretPoint;
})();
