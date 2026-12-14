/* The side panel's block list (LLM-COP-107, the front end of LLM-COP-101).
 *
 * Each section's blocks (app/blocks.py, LLM-COP-105) are drawn as rows, in
 * stored order: a head with the type word, the element's label, the
 * show/hide switch on a built-in row, then Ylös / Alas / Poista; under it the
 * row's own controls. A "+ Lisää" pill between every two rows and after the
 * last opens a menu of the eight block types and the section's deleted
 * built-in elements (Poistetut).
 *
 * A built-in row ({type: "field", name}) draws that element's existing
 * control through the shared builder (section-form.js) with `only`, so its
 * text stays in its own key and the switch keeps working. A new block's
 * controls are drawn here and write the block object itself.
 *
 * Untouched (`blocks: null`): the rows are the kind's DEFAULT_ORDER and the
 * list is not written until it is first changed — an insert, a move, a
 * delete or a re-add materializes it. Opening a section never dirties it,
 * and a text or switch edit leaves `blocks` null, so switching an element
 * off and on again leaves the section as published (LLM-COP-80).
 *
 * The list operations below are pure: no DOM, nothing but the arrays they
 * are handed (tests/js/blocks-panel.test.js). createBlocksPanel is the view;
 * every change it makes goes to the draft in place and then to the host's
 * onChange, so the host's autosave carries it in the same whole-payload PUT.
 */
(function () {
  "use strict";

  // Q1's order, and the word each type is shown by.
  var TYPE_WORDS = {
    heading: "Otsikko",
    text: "Teksti",
    button: "Painike",
    link: "Linkki",
    picture: "Kuva",
    list: "Lista",
    phone: "Puhelin",
    email: "Sähköposti"
  };

  // The type word a built-in element is shown by: what it is on the page.
  var ELEMENT_TYPES = {
    kicker: "text",
    title: "heading",
    subtitle: "text",
    ingress: "text",
    ingress_mobile: "text",
    facts: "list",
    contact_label: "button",
    services_label: "button",
    credentials: "text",
    section_label: "heading",
    nostolause: "text",
    "leipäteksti": "text",
    services: "list",
    more_label: "link",
    days: "list",
    booking_note: "text",
    body: "text",
    notice: "text",
    phone: "phone",
    email: "email",
    caveat: "text",
    send_label: "button",
    address: "text"
  };

  // The field an element's row edits, where it is not the element's own
  // name: the availability notice is drawn from notice_text (its on/off flag
  // stays the Näytä ilmoitus row).
  var ELEMENT_FIELDS = { notice: "notice_text" };
  var ELEMENT_LABELS = { notice: "Ilmoitus" };

  // The element whose place the page fixes (LLM-COP-106): drawn first, never
  // moved, nothing inserted above it.
  var PINNED = "section_label";

  // Where a button leads (app/blocks.py BUTTON_TARGETS), as the Kohde row
  // names it, and the targets whose href is an address that may be unset.
  var TARGET_WORDS = {
    contact: "Yhteydenottolomake",
    section: "Osio",
    phone: "Puhelin",
    email: "Sähköposti",
    url: "Verkko-osoite"
  };
  var ADDRESS_TARGETS = ["section", "email", "url"];

  /* ---- the pure list operations ---- */

  function elementField(name) {
    return ELEMENT_FIELDS[name] || name;
  }

  // An untouched (null) section becomes its kind's default list; a section
  // that already has a list keeps it. Nothing else in the payload changes.
  function materialize(kind, payload, defaultOrder) {
    if (!Array.isArray(payload.blocks)) {
      payload.blocks = (defaultOrder[kind] || []).map(function (name) {
        return { type: "field", name: name };
      });
    }
    return payload.blocks;
  }

  function insertAt(blocks, index, block) {
    blocks.splice(index, 0, block);
    return blocks;
  }

  // Take the block at `from` out and put it back at `to`.
  function move(blocks, from, to) {
    var block = blocks.splice(from, 1)[0];
    blocks.splice(to, 0, block);
    return blocks;
  }

  // Only the block goes: a built-in element's text stays in its own key, so
  // it comes back with its text from Poistetut (Q2).
  function remove(blocks, index) {
    return blocks.splice(index, 1)[0];
  }

  // The kind's elements no block names: what Poistetut offers.
  function addable(kind, blocks, elements) {
    return (elements[kind] || []).filter(function (name) {
      return !blocks.some(function (block) {
        return block.type === "field" && block.name === name;
      });
    });
  }

  // A new block of `type`, its keys in BLOCK_TYPES' order: a list starts
  // empty, a button opens the contact form, every other value is "" — an
  // address not set yet, which the server keeps and the page does not draw.
  function newBlock(type, blockTypes) {
    var block = { type: type };
    Object.keys(blockTypes[type]).forEach(function (key) {
      var descriptor = blockTypes[type][key];
      if (descriptor.type === "list") {
        block[key] = [];
      } else if (descriptor.type === "target") {
        block[key] = "contact";
      } else {
        block[key] = "";
      }
    });
    return block;
  }

  // The labelled fields of the kind that no element row edits, in
  // declaration order, then the switch-only names (the header button): what
  // Muut asetukset draws through the shared builder.
  function otherFields(kind, fields, labels, elements, switches) {
    var taken = (elements[kind] || []).map(elementField);
    var names = Object.keys(fields[kind] || {}).filter(function (name) {
      return taken.indexOf(name) === -1 && (labels[kind] || {})[name];
    });
    (switches || []).forEach(function (name) {
      if (!Object.prototype.hasOwnProperty.call(fields[kind] || {}, name)) {
        names.push(name);
      }
    });
    return names;
  }

  // Is this block's address still unset? Only a link, and a button whose
  // target takes an address, can be.
  function addressUnset(block) {
    if (block.type === "link") return block.href === "";
    if (block.type === "button") {
      return ADDRESS_TARGETS.indexOf(block.target) !== -1 && block.href === "";
    }
    return false;
  }

  /* ---- the view ---- */

  // The file names picked in this page, by stored reference: the server
  // keeps only the digest, so a name is shown for a picture picked here.
  var pickedNames = {};

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function actionButton(className, text, onClick) {
    var button = el("button", "block-action " + className, text);
    button.type = "button";
    button.addEventListener("click", onClick);
    return button;
  }

  function createBlocksPanel(mount, options) {
    var kind = options.kind;
    var draft = options.draft;
    var blockTypes = options.blockTypes;
    var elements = options.elements;
    var defaultOrder = options.defaultOrder;
    var onChange = options.onChange;
    var labels = options.labels;
    var openMenu = null;

    // The list the rows stand for: the stored one, or, untouched, the
    // default one — drawn, never written until the list is first changed.
    var shadow = null;
    function list() {
      if (Array.isArray(draft.blocks)) return draft.blocks;
      if (!shadow) shadow = materialize(kind, { blocks: null }, defaultOrder);
      return shadow;
    }

    // A row's own edit: text, a switch, a new block's controls. It needs
    // no list — the page draws `blocks: null` as today — so it writes none.
    function edited() {
      onChange();
    }

    // A list operation: materialize, change the list, redraw, save.
    function change(operation) {
      materialize(kind, draft, defaultOrder);
      operation(draft.blocks);
      draw();
      onChange();
    }

    function elementLabel(name) {
      if (ELEMENT_TYPES[name] === "button") {
        var text = (draft[name] || "").trim();
        if (text) return text;
      }
      return ELEMENT_LABELS[name] || (labels[kind] || {})[name] || name;
    }

    /* -- the add menu -- */

    function closeMenu() {
      if (!openMenu) return;
      openMenu.menu.remove();
      openMenu.pill.classList.remove("open");
      openMenu.pill.setAttribute("aria-expanded", "false");
      openMenu = null;
    }

    function menuFor(index) {
      var menu = el("div", "block-menu");
      var grid = el("div", "block-menu-types");
      Object.keys(blockTypes).forEach(function (type) {
        if (!TYPE_WORDS[type]) return;
        grid.appendChild(
          actionButton("block-menu-type", TYPE_WORDS[type], function () {
            change(function (blocks) {
              insertAt(blocks, index, newBlock(type, blockTypes));
            });
          })
        );
      });
      menu.appendChild(grid);
      var gone = addable(kind, list(), elements);
      if (gone.length) {
        menu.appendChild(el("div", "block-menu-heading", "Poistetut"));
        gone.forEach(function (name) {
          var item = actionButton("block-menu-restore", "", function () {
            change(function (blocks) {
              // The section label's place is the page's, so it goes back
              // first whatever pill was pressed.
              insertAt(blocks, name === PINNED ? 0 : index, {
                type: "field",
                name: name
              });
            });
          });
          item.dataset.name = name;
          item.appendChild(
            el(
              "span",
              "block-menu-restore-name",
              TYPE_WORDS[ELEMENT_TYPES[name]] + " · " + elementLabel(name)
            )
          );
          item.appendChild(el("span", "block-menu-note", "palautuu tekstineen"));
          menu.appendChild(item);
        });
      }
      return menu;
    }

    // `index` is where a block chosen from this pill's menu goes.
    function pill(index) {
      var wrap = el("div", "block-add-line");
      var button = el("button", "block-add", "+ Lisää");
      button.type = "button";
      button.setAttribute("aria-expanded", "false");
      button.addEventListener("click", function () {
        var wasOpen = openMenu && openMenu.pill === button;
        closeMenu();
        if (wasOpen) return;
        var menu = menuFor(index);
        wrap.after(menu);
        button.classList.add("open");
        button.setAttribute("aria-expanded", "true");
        openMenu = { pill: button, menu: menu };
      });
      wrap.appendChild(button);
      return wrap;
    }

    /* -- a row's head -- */

    function decorateHead(head, type, labelText, index, neighbours) {
      head.classList.add("block-head");
      var word = el("span", "block-type", TYPE_WORDS[type]);
      var label = head.querySelector(".field-label");
      if (label) {
        label.textContent = labelText;
        head.insertBefore(word, label);
      } else {
        head.insertBefore(word, head.firstChild);
      }
      var actions = el("span", "block-actions");
      if (neighbours) {
        var up = actionButton("block-up", "Ylös", function () {
          change(function (blocks) {
            move(blocks, index, neighbours.up);
          });
        });
        up.disabled = neighbours.up === null;
        var down = actionButton("block-down", "Alas", function () {
          change(function (blocks) {
            move(blocks, index, neighbours.down);
          });
        });
        down.disabled = neighbours.down === null;
        actions.appendChild(up);
        actions.appendChild(down);
      }
      actions.appendChild(
        actionButton("block-delete", "Poista", function () {
          change(function (blocks) {
            remove(blocks, index);
          });
        })
      );
      head.appendChild(actions);
    }

    /* -- a built-in row -- */

    function fieldRow(row, block, index, neighbours) {
      var name = block.name;
      var field = elementField(name);
      var isButton = ELEMENT_TYPES[name] === "button";
      window.createSectionForm(row, {
        kind: kind,
        draft: draft,
        fields: options.fields,
        labels: labels,
        only: [field],
        switches: options.switches,
        onChange: function () {
          if (isButton) row.querySelector(".field-label").textContent = elementLabel(name);
          edited();
        }
      });
      var head = row.querySelector(".field-head");
      if (!head) {
        // A name the kind cannot draw (no label): the row still moves and
        // deletes, so a stored list is never stuck.
        head = el("div", "field-head");
        head.appendChild(el("span", "field-label", name));
        row.appendChild(head);
      }
      decorateHead(head, ELEMENT_TYPES[name] || "text", elementLabel(name), index, neighbours);
    }

    /* -- a new block's controls -- */

    function caption(text) {
      return el("div", "block-caption", text);
    }

    function textInput(block, key, cap, placeholder, after) {
      var input = el("input");
      input.type = "text";
      input.value = block[key];
      if (cap) input.maxLength = cap;
      if (placeholder) input.placeholder = placeholder;
      input.addEventListener("input", function () {
        block[key] = input.value;
        if (after) after();
        edited();
      });
      return input;
    }

    function capOf(type, key) {
      return (blockTypes[type][key] || {}).cap;
    }

    // The quiet hint under an address that is not set yet; the row is not
    // marked and the save is not held (the owner's decision, 2026-12-13).
    function addressHint(body, block) {
      var hint = body.querySelector(".block-hint");
      if (addressUnset(block)) {
        if (!hint) body.appendChild(el("div", "block-hint", "lisää osoite"));
      } else if (hint) {
        hint.remove();
      }
    }

    function listControl(body, block) {
      var rows = el("div", "block-list-items");
      function drawItems() {
        rows.textContent = "";
        block.items.forEach(function (item, at) {
          var line = el("div", "list-row");
          var input = el("input");
          input.type = "text";
          input.value = item;
          input.addEventListener("input", function () {
            block.items[at] = input.value;
            edited();
          });
          var drop = el("button", "list-remove", "×");
          drop.type = "button";
          drop.title = "Poista";
          drop.addEventListener("click", function () {
            block.items.splice(at, 1);
            drawItems();
            edited();
          });
          line.appendChild(input);
          line.appendChild(drop);
          rows.appendChild(line);
        });
      }
      var add = el("button", "list-add", "+ Lisää kohta");
      add.type = "button";
      add.addEventListener("click", function () {
        block.items.push("");
        drawItems();
        edited();
      });
      drawItems();
      body.appendChild(rows);
      body.appendChild(add);
    }

    function pictureControl(body, block) {
      var picked = el("div", "block-picture");
      var thumb = el("span", "block-picture-thumb");
      var name = el("span", "block-picture-name");
      var vaihda = el("button", "button secondary block-picture-vaihda", "Vaihda");
      vaihda.type = "button";
      var input = el("input");
      input.type = "file";
      input.accept = "image/png,image/jpeg";
      // Never shown: Vaihda opens it. Hidden by its class in edit.css.
      input.className = "block-picture-input";
      var error = el("div", "block-picture-error");
      error.setAttribute("role", "alert");
      function refresh() {
        thumb.textContent = "";
        if (block.image) {
          var img = el("img");
          img.src = "/kuvat/" + block.image;
          img.alt = "";
          thumb.appendChild(img);
        }
        name.textContent = block.image
          ? pickedNames[block.image] || "Tallennettu kuva"
          : "Ei kuvaa";
      }
      vaihda.addEventListener("click", function () {
        input.click();
      });
      input.addEventListener("change", function () {
        var file = input.files && input.files[0];
        input.value = "";
        if (!file) return;
        error.textContent = "";
        options.uploadImage(file).then(function (result) {
          if (!result) return;
          if (result.error) {
            error.textContent = result.error;
            return;
          }
          pickedNames[result.ref] = file.name;
          block.image = result.ref;
          refresh();
          edited();
        });
      });
      refresh();
      picked.appendChild(thumb);
      picked.appendChild(name);
      picked.appendChild(vaihda);
      picked.appendChild(input);
      body.appendChild(picked);
      body.appendChild(error);
      body.appendChild(caption("Vaihtoehtoinen teksti"));
      body.appendChild(textInput(block, "alt"));
    }

    function buttonControl(body, block) {
      body.appendChild(caption("Teksti"));
      body.appendChild(textInput(block, "text", capOf("button", "text")));
      body.appendChild(caption("Kohde"));
      var targets = el("div", "block-targets");
      var choices = blockTypes.button.target.choices || Object.keys(TARGET_WORDS);
      choices.forEach(function (target) {
        var choice = actionButton("block-target", TARGET_WORDS[target] || target, function () {
          if (block.target === target) return;
          block.target = target;
          // A new target starts with its address unset: never a guess.
          block.href = "";
          drawBody(body, block);
          edited();
        });
        choice.dataset.target = target;
        choice.setAttribute("aria-pressed", block.target === target ? "true" : "false");
        targets.appendChild(choice);
      });
      body.appendChild(targets);
      var after = function () {
        addressHint(body, block);
      };
      if (block.target === "phone") {
        body.appendChild(caption("Numero"));
        body.appendChild(textInput(block, "href", null, null, after));
      } else if (block.target === "email") {
        body.appendChild(caption("Osoite"));
        body.appendChild(textInput(block, "href", null, "nimi@esimerkki.fi", after));
      } else if (block.target === "url") {
        body.appendChild(caption("Osoite"));
        body.appendChild(textInput(block, "href", null, "https://", after));
      } else if (block.target === "section") {
        body.appendChild(caption("Osio"));
        var select = el("select", "block-section-select");
        var none = el("option", "", "Valitse osio");
        none.value = "";
        select.appendChild(none);
        Object.keys(options.sectionNames).forEach(function (key) {
          var option = el("option", "", options.sectionNames[key]);
          option.value = key;
          select.appendChild(option);
        });
        select.value = block.href;
        select.addEventListener("change", function () {
          block.href = select.value;
          after();
          edited();
        });
        body.appendChild(select);
      }
      addressHint(body, block);
    }

    function drawBody(body, block) {
      body.textContent = "";
      if (block.type === "heading") {
        body.appendChild(textInput(block, "text", capOf("heading", "text")));
      } else if (block.type === "text") {
        var editor = window.createRichEditor(body, {
          onInput: function () {
            block.text = editor.getHTML();
            edited();
          }
        });
        editor.setHTML(block.text);
      } else if (block.type === "list") {
        listControl(body, block);
      } else if (block.type === "picture") {
        pictureControl(body, block);
      } else if (block.type === "button") {
        buttonControl(body, block);
      } else if (block.type === "link") {
        body.appendChild(textInput(block, "text", capOf("link", "text")));
        body.appendChild(caption("Osoite"));
        body.appendChild(
          textInput(block, "href", null, "https://", function () {
            addressHint(body, block);
          })
        );
        addressHint(body, block);
      } else if (block.type === "phone" || block.type === "email") {
        body.appendChild(textInput(block, "text"));
      }
    }

    function newRow(row, block, index, neighbours) {
      var field = el("div", "field block-new");
      var head = el("div", "field-head");
      field.appendChild(head);
      decorateHead(head, block.type, "", index, neighbours);
      var body = el("div", "block-body");
      drawBody(body, block);
      field.appendChild(body);
      row.appendChild(field);
    }

    /* -- the whole list -- */

    function draw() {
      closeMenu();
      mount.textContent = "";
      var blocks = list();
      if (!Array.isArray(draft.blocks)) {
        mount.appendChild(
          el(
            "p",
            "blocks-untouched-note",
            "Muokkaamaton osio: rivit ovat nykyiset kentät nykyisessä järjestyksessä."
          )
        );
      }
      // Display order: the pinned section label first, then the rest as
      // stored. Each row keeps its index in the stored list.
      var order = [];
      blocks.forEach(function (block, index) {
        if (block.type === "field" && block.name === PINNED) order.unshift(index);
        else order.push(index);
      });
      var pinned = order.length && blocks[order[0]].type === "field" &&
        blocks[order[0]].name === PINNED;
      var movable = pinned ? order.slice(1) : order;
      if (!order.length) {
        mount.appendChild(pill(0));
        mount.appendChild(
          el("p", "blocks-empty", "Osio on tyhjä. Lisää lohko tai palauta poistettu.")
        );
        return;
      }
      order.forEach(function (index, position) {
        var block = blocks[index];
        var row = el("div", "block-row");
        row.dataset.index = String(index);
        var neighbours = null;
        if (!(pinned && position === 0)) {
          var at = movable.indexOf(index);
          neighbours = {
            up: at > 0 ? movable[at - 1] : null,
            down: at < movable.length - 1 ? movable[at + 1] : null
          };
        }
        if (block.type === "field") {
          row.dataset.block = block.name;
          fieldRow(row, block, index, neighbours);
        } else {
          row.dataset.block = block.type;
          newRow(row, block, index, neighbours);
        }
        mount.appendChild(row);
        // A pill between this row and the next inserts before the next; the
        // last one inserts after this row.
        var next = order[position + 1];
        mount.appendChild(pill(next === undefined ? index + 1 : next));
      });
    }

    // Mark the row the server refused (`index` counted from 0) with its
    // reason; the rest of the list is untouched.
    function markError(index, reason) {
      clearError();
      var row = mount.querySelector('.block-row[data-index="' + index + '"]');
      if (!row) return false;
      row.classList.add("block-row-error");
      row.appendChild(
        el("div", "block-error-text", "Palvelin hylkäsi lohkon: " + reason + ".")
      );
      return true;
    }

    function clearError() {
      mount.querySelectorAll(".block-row-error").forEach(function (row) {
        row.classList.remove("block-row-error");
      });
      mount.querySelectorAll(".block-error-text").forEach(function (note) {
        note.remove();
      });
    }

    draw();
    return { markError: markError, clearError: clearError };
  }

  window.createBlocksPanel = createBlocksPanel;
  createBlocksPanel.materialize = materialize;
  createBlocksPanel.insertAt = insertAt;
  createBlocksPanel.move = move;
  createBlocksPanel.remove = remove;
  createBlocksPanel.addable = addable;
  createBlocksPanel.newBlock = newBlock;
  createBlocksPanel.otherFields = otherFields;
  createBlocksPanel.addressUnset = addressUnset;
})();
