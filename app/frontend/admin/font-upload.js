// Fonts of one's own, added from the font pickers of the Instance settings form (the "+" card) and
// removed with the "×" of their card. The file goes to the server at once (setup/font_views.py):
// a font is not a setting, the form only chooses it. Nothing here is submitted with the form.
/* global gettext */

export function initFontUpload(form, { panel, csrf, guard }) {
    const input = Object.assign(document.createElement("input"), {
        type: "file",
        accept: ".woff2,.woff,.ttf,.otf,font/woff2,font/woff,font/ttf,font/otf",
        hidden: true,
    });
    document.body.append(input); // outside the form: it has no name and is never sent
    let picker = null; // the picker whose "+" was clicked

    const pickers = () => form.querySelectorAll("[data-font-picker]");
    const fail = (message) => {
        let line = picker.nextElementSibling;
        if (!line?.matches(".wf-fonts__error")) {
            line = Object.assign(document.createElement("p"), { className: "wf-fonts__error" });
            line.setAttribute("role", "alert");
            picker.after(line);
        }
        line.textContent = message;
    };
    const clearError = () => {
        const line = picker.nextElementSibling;
        if (line?.matches(".wf-fonts__error")) line.remove();
    };
    const select = (radio) => {
        radio.checked = true;
        radio.dispatchEvent(new Event("change", { bubbles: true })); // the preview follows
    };

    async function upload(file) {
        clearError();
        const body = new FormData();
        body.set("file", file);
        let data;
        try {
            const response = await fetch(panel.dataset.fontUploadUrl, {
                method: "POST",
                headers: { "X-CSRFToken": csrf },
                body,
            });
            data = await response.json();
            if (!response.ok) return fail(data.error || gettext("The font could not be added."));
        } catch {
            return fail(gettext("The font could not be added."));
        }
        document.head.append(Object.assign(document.createElement("style"), { textContent: data.css }));
        let chosen = null;
        for (const each of pickers()) {
            const template = document.createElement("template");
            template.innerHTML = data.cards[each.dataset.fontPicker].trim();
            const card = template.content.firstElementChild;
            each.querySelector("[data-font-add]").before(card);
            if (each === picker) chosen = card.querySelector("input");
        }
        if (chosen) select(chosen);
    }

    async function remove(button) {
        const card = button.closest("[data-font-key]");
        const key = card.dataset.fontKey;
        if (!window.confirm(gettext("Delete this font? Where it is used, the theme's font takes over."))) return;
        picker = card.closest("[data-font-picker]");
        clearError();
        try {
            const url = panel.dataset.fontDeleteUrl.replace(/\/0\/delete\/$/, `/${button.dataset.fontDelete}/delete/`);
            const response = await fetch(url, { method: "POST", headers: { "X-CSRFToken": csrf } });
            if (!response.ok) throw new Error(String(response.status));
        } catch {
            return fail(gettext("The font could not be deleted."));
        }
        for (const each of pickers()) {
            const own = each.querySelector(`[data-font-key="${key}"]`);
            if (!own) continue;
            if (own.querySelector("input").checked) {
                // The server has already put the saved setting back on the theme's font.
                guard.replaceBaseline(each.dataset.fontPicker, key, "");
                select(each.querySelector('input[value=""]'));
            }
            own.remove();
        }
    }

    input.addEventListener("change", () => {
        const file = input.files[0];
        input.value = "";
        if (file) upload(file);
    });
    form.addEventListener("click", (event) => {
        const add = event.target.closest("[data-font-add]");
        if (add) {
            picker = add.closest("[data-font-picker]");
            input.click();
            return;
        }
        const del = event.target.closest("[data-font-delete]");
        if (del) {
            event.preventDefault(); // the button sits in the label of the card: do not select it
            event.stopPropagation();
            remove(del);
        }
    });
}
