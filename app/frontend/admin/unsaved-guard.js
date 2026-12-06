// Asks before leaving the Instance settings form with changes that are not saved.
// - A link of the page: a window with three choices (save and leave, leave, stay).
// - Anything else that leaves the page (closing the tab, reloading): the browser's own question,
//   the only one a page is allowed to trigger there.
// Unfold's own `warn_unsaved_form` is not used: it disarms itself at the first submit, and this form
// saves without a submit that leaves the page (quiet-save.js).
/* global gettext */

const IGNORED = new Set(["csrfmiddlewaretoken"]);

// {field name: [values]}, files by name and size. Two states are equal when nothing was changed.
function snapshot(form) {
    const state = {};
    for (const [name, value] of new FormData(form)) {
        if (IGNORED.has(name)) continue;
        (state[name] ??= []).push(value instanceof File ? `${value.name}:${value.size}` : value);
    }
    return state;
}

function choose() {
    return new Promise((resolve) => {
        const dialog = document.createElement("dialog");
        dialog.className = "wf-dialog";
        dialog.setAttribute("aria-labelledby", "wf-dialog-title");
        const title = Object.assign(document.createElement("h2"), {
            id: "wf-dialog-title",
            textContent: gettext("Leave without saving?"),
        });
        const text = Object.assign(document.createElement("p"), {
            textContent: gettext("Some changes are not saved yet."),
        });
        const actions = document.createElement("div");
        actions.className = "wf-dialog__actions";
        const button = (label, value, className = "") => {
            const element = Object.assign(document.createElement("button"), {
                type: "button",
                className: `wf-btn ${className}`.trim(),
                textContent: label,
            });
            element.addEventListener("click", () => dialog.close(value));
            return element;
        };
        const stay = button(gettext("Stay"), "stay");
        actions.append(
            button(gettext("Save and leave"), "save", "wf-btn--primary"),
            button(gettext("Leave without saving"), "discard"),
            stay,
        );
        dialog.append(title, text, actions);
        dialog.addEventListener("close", () => {
            dialog.remove();
            resolve(dialog.returnValue || "stay"); // Escape closes with no value
        });
        document.body.append(dialog);
        dialog.showModal();
        stay.focus();
    });
}

export function initUnsavedGuard(form, { save }) {
    let baseline = snapshot(form);
    let armed = true;
    const isDirty = () => JSON.stringify(snapshot(form)) !== JSON.stringify(baseline);

    // Scripts of the page (the colour pickers) may adjust fields once it has loaded: that is not a
    // change. Until the user has touched something, the baseline follows the form.
    let touched = false;
    const touch = (event) => {
        if (event.isTrusted) touched = true;
    };
    form.addEventListener("input", touch);
    form.addEventListener("change", touch);
    window.addEventListener("load", () =>
        setTimeout(() => {
            if (!touched) baseline = snapshot(form);
        }, 400),
    );

    window.addEventListener("beforeunload", (event) => {
        if (armed && isDirty()) {
            event.preventDefault();
            event.returnValue = ""; // some browsers need it
        }
    });
    // The usual submit (the fallback of quiet-save.js) leaves the page on purpose.
    form.addEventListener("submit", () => {
        if (form.dataset.quietSave === "off") armed = false;
    });

    document.addEventListener(
        "click",
        async (event) => {
            if (!armed || event.defaultPrevented || event.button !== 0) return;
            if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
            const link = event.target.closest?.("a[href]");
            if (!link || (link.target && link.target !== "_self") || link.hasAttribute("download")) return;
            const href = link.getAttribute("href");
            if (href.startsWith("#") || href.startsWith("javascript:")) return;
            const url = new URL(link.href, location.href);
            if (url.pathname === location.pathname && url.search === location.search && url.hash) return;
            if (!isDirty()) return;

            event.preventDefault();
            event.stopImmediatePropagation();
            const choice = await choose();
            if (choice === "discard" || (choice === "save" && (await save()))) {
                armed = false;
                location.href = url.href;
            }
        },
        true,
    );

    return {
        /** What is on the form now is what is saved. */
        markClean() {
            baseline = snapshot(form);
        },
        /** A saved value changed under the form (a font was deleted): the baseline follows, nothing else. */
        replaceBaseline(name, from, to) {
            if (baseline[name]?.length === 1 && baseline[name][0] === from) baseline[name] = [to];
        },
    };
}
