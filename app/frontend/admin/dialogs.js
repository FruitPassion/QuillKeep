// Small dialogs for the admin editor, built on the native <dialog> element: Escape, focus trap and
// the top layer (so they sit above EasyMDE's fullscreen mode) come for free. Styles: admin.css (.wf-dialog).
/* global gettext, interpolate */

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

/**
 * Open a modal dialog. `body` is a Node, `footer` an optional array of Nodes (buttons).
 * Returns { dialog, close }.
 */
export function openDialog({ title, body, footer = [], wide = false }) {
    const dialog = el("dialog", "wf-dialog" + (wide ? " wf-dialog--wide" : ""));
    const panel = el("div", "wf-dialog__panel");

    const header = el("div", "wf-dialog__header");
    header.append(el("h2", "wf-dialog__title", title));
    const closeBtn = el("button", "wf-dialog__close", "×");
    closeBtn.type = "button";
    closeBtn.setAttribute("aria-label", gettext("Close"));
    header.append(closeBtn);

    const content = el("div", "wf-dialog__body");
    content.append(body);
    panel.append(header, content);

    if (footer.length) {
        const foot = el("div", "wf-dialog__footer");
        foot.append(...footer);
        panel.append(foot);
    }
    dialog.append(panel);

    const close = () => dialog.close();
    closeBtn.addEventListener("click", close);
    // A click on the backdrop targets the <dialog> itself (the panel fills the box).
    dialog.addEventListener("mousedown", (ev) => {
        if (ev.target === dialog) close();
    });
    dialog.addEventListener("close", () => dialog.remove());

    document.body.append(dialog);
    dialog.showModal();
    return { dialog, close };
}

export function button(label, { primary = false, onClick } = {}) {
    const btn = el("button", "wf-btn" + (primary ? " wf-btn--primary" : ""), label);
    btn.type = "button";
    if (onClick) btn.addEventListener("click", onClick);
    return btn;
}

/** A labelled form control: returns { row, input }. */
export function field(label, input) {
    const row = el("div", "wf-field");
    const lab = el("label", "wf-label", label);
    if (input.id) lab.htmlFor = input.id;
    row.append(lab, input);
    return { row, input };
}

export function input(attrs = {}) {
    const node = el("input", "wf-input");
    Object.assign(node, attrs);
    return node;
}

export function select(options, attrs = {}) {
    const node = el("select", "wf-input");
    for (const [value, label] of options) {
        const opt = el("option", "", label);
        opt.value = value;
        node.append(opt);
    }
    Object.assign(node, attrs);
    return node;
}

/** Searchable list of items; `onSelect(item)` is called then the dialog closes. */
export function openSelectionDialog({ title, searchPlaceholder, items, getLabel, getSubLabel, onSelect }) {
    if (!items || !items.length) return null;

    const wrap = el("div", "wf-select");
    const search = input({ type: "search", placeholder: searchPlaceholder || gettext("Search…") });
    const list = el("div", "wf-select__list");
    wrap.append(search, list);

    const { close } = openDialog({
        title: title || gettext("Select an item"),
        body: wrap,
        footer: [button(gettext("Cancel"), { onClick: () => close() })],
    });

    for (const item of items) {
        const row = el("button", "wf-select__item");
        row.type = "button";
        row.append(el("div", "wf-select__title", (getLabel && getLabel(item)) || ""));
        row.append(el("div", "wf-select__sub", (getSubLabel && getSubLabel(item)) || ""));
        row.addEventListener("click", () => {
            close();
            if (onSelect) onSelect(item);
        });
        list.append(row);
    }

    search.addEventListener("input", () => {
        const q = (search.value || "").toLowerCase();
        for (const row of list.children) {
            row.hidden = !(row.textContent || "").toLowerCase().includes(q);
        }
    });
    search.focus();
    return { close };
}
