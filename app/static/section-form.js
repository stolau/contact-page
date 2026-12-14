/* The one schema-driven section form (extracted from edit.js by
 * LLM-COP-7), shared by the edit panel and the first-run wizard.
 *
 * createSectionForm(mount, options) empties the mount and draws one
 * control per field of options.kind, straight from the bootstrapped
 * field schema (app/fields.py) — no per-section form is hand-built by
 * either host, and neither host owns a second copy of these controls.
 *
 * It mutates options.draft in place and calls options.onChange after
 * every change; saving, in-flight state and error rendering are the
 * host's. It knows nothing of sections, routes or fetch.
 *
 *   kind            the section kind being drawn
 *   draft           the working payload, mutated in place
 *   fields          the whole FIELDS map (kind -> name -> descriptor)
 *   labels          the whole FIELD_LABELS map; dotted keys
 *                   ("days.label") name the parts of a list row
 *   helpers         per-field helper text, shown before the counter
 *   only            an explicit ordered field subset; the whole kind in
 *                   declaration order when null. A switch-only name
 *                   (below) is drawn only where `only` names it.
 *   onChange        called after every edit
 *   switches        optional, the panel's alone (LLM-COP-80): the ordered
 *                   names of this kind the owner may switch off
 *                   (bootstrap `hideable`, app/fields.py HIDEABLE). Each
 *                   drawn row named in it gets a show/hide switch in its
 *                   head; a name that is no field of the kind is drawn as
 *                   a switch-only row from switchLabels. The wizard passes
 *                   none and draws no switch.
 *   switchLabels    the labels of those switch-only rows, by name
 *
 * A field with no label is not drawn (hero.portrait is the standing
 * case); its value still rides along in the payload, which both hosts
 * write whole.
 *
 * A switch writes draft.hidden, rebuilt in the `switches` order every time
 * so the stored list never depends on click order. It never touches the
 * field's own text: switching an element off keeps what the owner wrote.
 */
(function () {
  "use strict";

  function counterText(length, cap) {
    return length + " / " + cap + " merkkiä";
  }

  function createSectionForm(mount, options) {
    var kind = options.kind;
    var draft = options.draft;
    var fields = options.fields;
    var labels = options.labels;
    var helpers = options.helpers || {};
    var only = options.only || null;
    var onChange = options.onChange;
    var switches = options.switches || [];
    var switchLabels = options.switchLabels || {};

    function labelFor(name) {
      return (labels[kind] || {})[name];
    }

    function fieldHead(label) {
      var head = document.createElement("div");
      head.className = "field-head";
      var span = document.createElement("span");
      span.className = "field-label";
      span.textContent = label;
      var tag = document.createElement("span");
      tag.className = "muokataan-tag";
      tag.textContent = "Muokataan";
      tag.hidden = true;
      head.appendChild(span);
      head.appendChild(tag);
      return head;
    }

    // Is NAME switched off in the working draft? Only an exact string item
    // counts, the rule app/notice.py's shown() reads the stored list by.
    function isHidden(name) {
      var hidden = draft.hidden;
      if (!Array.isArray(hidden)) return false;
      return hidden.some(function (item) {
        return item === name;
      });
    }

    function setHidden(name, off) {
      var next = switches.filter(function (other) {
        return other === name ? off : isHidden(other);
      });
      // Bracket notation on purpose: this is the payload's list, not an
      // element's `hidden`, and tests/test_hidden_registry.py reads every
      // dotted assignment to `hidden` in the product as a DOM write.
      draft["hidden"] = next;
    }

    // The switch at the right end of a row's label line: a button with
    // role="switch", aria-checked while the element is shown, worded Näkyy /
    // Piilossa as LLM-COP-82's accepted design draws it. A <button>, not an
    // <input>: each field's own control is the row's first input, and the
    // hosts and their tests find it that way. A switched-off row keeps its
    // controls editable and is only drawn muted (.field-off).
    function addSwitch(field, head, name) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "field-switch";
      button.setAttribute("role", "switch");
      button.setAttribute("aria-label", head.querySelector(".field-label").textContent);
      var track = document.createElement("span");
      track.className = "field-switch-track";
      track.setAttribute("aria-hidden", "true");
      var word = document.createElement("span");
      word.className = "field-switch-text";
      button.appendChild(track);
      button.appendChild(word);
      head.appendChild(button);
      function refresh() {
        var off = isHidden(name);
        button.setAttribute("aria-checked", off ? "false" : "true");
        word.textContent = off ? "Piilossa" : "Näkyy";
        field.classList.toggle("field-off", off);
      }
      button.addEventListener("click", function () {
        setHidden(name, !isHidden(name));
        refresh();
        onChange();
      });
      refresh();
    }

    // A row with a switch and nothing else, for a hideable element that
    // has no text of its own (hero's header_contact: the header button's
    // words are the template's).
    function switchRow(name) {
      var field = document.createElement("div");
      field.className = "field switch-row";
      var head = fieldHead(switchLabels[name]);
      field.appendChild(head);
      addSwitch(field, head, name);
      return field;
    }

    function wireMuokataan(field) {
      var tag = field.querySelector(".muokataan-tag");
      field.addEventListener("focusin", function () {
        tag.hidden = false;
      });
      field.addEventListener("focusout", function () {
        tag.hidden = true;
      });
    }

    function fitRows(area) {
      area.rows = area.value.split("\n").length;
    }

    function textControl(value, alwaysArea) {
      // An <input type="text"> drops "\n" on assignment, flattening a
      // value the page renders with white-space: pre-line (the hero fact
      // values). Such values get a textarea instead, auto-grown one row
      // per line — always for list-item parts, where they live, so a
      // line break survives the round trip byte-exact.
      var control;
      if (alwaysArea || value.indexOf("\n") !== -1) {
        control = document.createElement("textarea");
        control.addEventListener("input", function () {
          fitRows(control);
        });
      } else {
        control = document.createElement("input");
        control.type = "text";
      }
      control.value = value;
      if (control.tagName === "TEXTAREA") fitRows(control);
      return control;
    }

    function plainField(name, descriptor) {
      var field = document.createElement("div");
      field.className = "field";
      field.appendChild(fieldHead(labelFor(name)));
      var input = textControl(draft[name], false);
      var helper = helpers[name];
      var counter = null;
      if (descriptor.cap) input.maxLength = descriptor.cap;
      if (descriptor.cap || helper) {
        counter = document.createElement("div");
        counter.className = "field-counter";
      }
      function updateCounter() {
        if (!counter) return;
        // An uncapped field with a helper shows the helper alone —
        // counterText is never called without a cap to count against.
        var count = descriptor.cap
          ? counterText(input.value.length, descriptor.cap)
          : "";
        counter.textContent = helper && count
          ? helper + " · " + count
          : helper || count;
      }
      input.addEventListener("input", function () {
        draft[name] = input.value;
        updateCounter();
        onChange();
      });
      updateCounter();
      field.appendChild(input);
      if (counter) field.appendChild(counter);
      wireMuokataan(field);
      return field;
    }

    function richField(name) {
      var field = document.createElement("div");
      field.className = "field";
      field.appendChild(fieldHead(labelFor(name)));
      var editor = window.createRichEditor(field, {
        onInput: function () {
          draft[name] = editor.getHTML();
          onChange();
        }
      });
      editor.setHTML(draft[name]);
      wireMuokataan(field);
      return field;
    }

    function listRowInputs(name, itemShape, index) {
      var inputs = [];
      if (itemShape === "plain") {
        var input = textControl(draft[name][index], false);
        input.addEventListener("input", function () {
          draft[name][index] = input.value;
          onChange();
        });
        inputs.push(input);
      } else {
        Object.keys(itemShape).forEach(function (key) {
          var part = textControl(draft[name][index][key], true);
          part.placeholder = labelFor(name + "." + key) || key;
          part.addEventListener("input", function () {
            draft[name][index][key] = part.value;
            onChange();
          });
          inputs.push(part);
        });
      }
      return inputs;
    }

    function listField(name, descriptor) {
      var field = document.createElement("div");
      field.className = "field";
      field.appendChild(fieldHead(labelFor(name)));
      var rows = document.createElement("div");
      field.appendChild(rows);

      function buildRows() {
        rows.textContent = "";
        draft[name].forEach(function (item, index) {
          var row = document.createElement("div");
          row.className = "list-row";
          listRowInputs(name, descriptor.item, index).forEach(
            function (input) {
              row.appendChild(input);
            }
          );
          var remove = document.createElement("button");
          remove.type = "button";
          remove.className = "list-remove";
          remove.textContent = "×";
          remove.title = "Poista";
          remove.addEventListener("click", function () {
            draft[name].splice(index, 1);
            buildRows();
            onChange();
          });
          row.appendChild(remove);
          rows.appendChild(row);
        });
      }

      var add = document.createElement("button");
      add.type = "button";
      add.className = "list-add";
      add.textContent = "+ Lisää";
      add.addEventListener("click", function () {
        if (descriptor.item === "plain") {
          draft[name].push("");
        } else {
          var item = {};
          Object.keys(descriptor.item).forEach(function (key) {
            item[key] = "";
          });
          draft[name].push(item);
        }
        buildRows();
        onChange();
      });

      buildRows();
      field.appendChild(add);
      wireMuokataan(field);
      return field;
    }

    mount.textContent = "";
    (only || Object.keys(fields[kind])).forEach(function (name) {
      // A field with no label is not drawn (hero.portrait — the
      // Muotokuva row stands for it); its value rides in the payload.
      if (!labelFor(name)) return;
      var descriptor = fields[kind][name];
      var field;
      if (descriptor.type === "plain") {
        field = plainField(name, descriptor);
      } else if (descriptor.type === "rich") {
        field = richField(name);
      } else {
        field = listField(name, descriptor);
      }
      if (switches.indexOf(name) !== -1) {
        addSwitch(field, field.querySelector(".field-head"), name);
      }
      mount.appendChild(field);
    });
    // Switch-only rows last: the accepted design draws the header button's
    // row at the foot of Aloitusosio. With `only`, a switch-only row is
    // drawn where `only` names it, so the panel's block rows (LLM-COP-107),
    // each drawn with `only: [one field]`, do not each grow one.
    switches.forEach(function (name) {
      if (Object.prototype.hasOwnProperty.call(fields[kind], name)) return;
      if (!switchLabels[name]) return;
      if (only && only.indexOf(name) === -1) return;
      mount.appendChild(switchRow(name));
    });
  }

  window.createSectionForm = createSectionForm;
})();
