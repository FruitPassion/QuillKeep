// Saves the Instance settings form in the background, so that the page (and the open preview) stays
// where it is. The server answers a save with a redirect to the form again, fresh: from that page we
// take what saving changes (the file fields, the messages) and leave the rest as the user left it.
// Anything unexpected (a form with errors, the network) falls back to the usual submit and reload.
/* global gettext */

// Fields whose row shows what is stored (thumbnail, "currently", "clear"), and so changes on save.
const FILE_FIELDS = ["logo", "favicon", "background_image", "banner_image"];
const TOAST_MS = 4000;

// The translation fields (tr_<language>_<name>) come and go with the module and the site language:
// when a save changes which ones the form has, only a fresh page shows the right form.
function translationFields(root) {
    return Array.from(root.querySelectorAll("[name^='tr_']"), (field) => field.name)
        .sort()
        .join(",");
}

// The state of the module boxes: turning a module on or off changes the menu of the admin (and
// the pages it adds), which only a fresh page shows.
function moduleBoxes(root) {
    return Array.from(root.querySelectorAll("input[type='checkbox'][name$='_enabled']"), (box) => `${box.name}=${box.checked}`)
        .sort()
        .join(",");
}

// Unfold puts the messages in a block right before the content of the page (admin/base.html).
function messagesBlock(doc) {
    const previous = doc.querySelector("#main > .grow")?.previousElementSibling;
    return previous && previous.matches("div.px-4") && previous.querySelector("ul > li") ? previous : null;
}

function toast(text) {
    document.querySelector(".wf-toast")?.remove();
    const element = Object.assign(document.createElement("div"), {
        className: "wf-toast",
        textContent: text,
    });
    element.setAttribute("role", "status");
    document.body.append(element);
    setTimeout(() => element.remove(), TOAST_MS);
}

/**
 * Returns `{ save(submitter?) }`: saves the form in the background, resolving to whether it worked.
 * `false` also means that the usual submit has taken over (the page is about to reload).
 */
export function initQuietSave(form, { say, onSaved }) {
    let saving = false;
    let savedModules = moduleBoxes(form);
    const buttons = () => Array.from(form.elements).filter((field) => field.type === "submit");

    async function save(submitter = null) {
        if (saving) return false;
        saving = true;
        buttons().forEach((button) => (button.disabled = true));
        say(gettext("Saving…"));

        let fresh = null;
        try {
            const body = new FormData(form, submitter);
            if (!submitter) body.set("_continue", "1"); // asked to save without pressing a button
            const response = await fetch(form.action, { method: "POST", body });
            // A save ends in a redirect to the form. A form with errors answers 200 with itself.
            if (response.ok && response.redirected) {
                fresh = new DOMParser().parseFromString(await response.text(), "text/html");
            }
        } catch {
            /* network error: the plain submit below shows what happened */
        }

        saving = false;
        buttons().forEach((button) => (button.disabled = false));
        if (!fresh) {
            say("");
            form.dataset.quietSave = "off";
            form.requestSubmit(submitter ?? undefined);
            return false;
        }

        if (translationFields(form) !== translationFields(fresh) || moduleBoxes(form) !== savedModules) {
            location.reload();
            return true;
        }

        for (const name of FILE_FIELDS) {
            const current = form.querySelector(`.field-${name}`);
            const next = fresh.querySelector(`.field-${name}`);
            if (current && next) current.replaceWith(document.importNode(next, true));
        }

        const incoming = messagesBlock(fresh);
        const shown = messagesBlock(document);
        if (incoming && shown) shown.replaceWith(document.importNode(incoming, true));
        else if (incoming) document.querySelector("#main > .grow")?.before(document.importNode(incoming, true));
        else shown?.remove();

        toast(incoming?.querySelector("li")?.textContent.trim() || gettext("Settings saved."));
        say("");
        onSaved(fresh);
        return true;
    }

    form.addEventListener("submit", (event) => {
        if (form.dataset.quietSave === "off") return; // the fallback above: a plain submit
        event.preventDefault();
        save(event.submitter);
    });

    return { save };
}
