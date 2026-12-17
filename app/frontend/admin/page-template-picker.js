// The "Start from a template" list of the add-page form: picking one reloads the form with
// ?template=<id>, so the server fills in the text, type, icon and tags. What was already typed in
// the title, the address and the parent is carried over in the address.
/* global gettext */

const CARRIED = ["title", "slug", "parent"];

// The text is lost by the reload: the editor keeps its textarea in step (see markdown-editor.js),
// so a value that differs from what the page loaded with is something typed.
function textWasTyped() {
    return [...document.querySelectorAll("textarea[data-markdown-editor]")].some(
        (area) => area.value !== area.defaultValue,
    );
}

export function initTemplatePicker() {
    const select = document.querySelector("[data-template-select]");
    if (!select) return;
    let current = select.value;

    select.addEventListener("change", () => {
        if (
            textWasTyped() &&
            !window.confirm(gettext("Changing the template replaces the text you have written. Continue?"))
        ) {
            select.value = current;
            return;
        }
        current = select.value;
        const url = new URL(window.location.href);
        const params = url.searchParams;
        if (select.value) params.set("template", select.value);
        else params.delete("template");
        for (const name of CARRIED) {
            const value = document.getElementById(`id_${name}`)?.value.trim();
            if (value) params.set(name, value);
            else params.delete(name);
        }
        window.location.assign(url);
    });
}
