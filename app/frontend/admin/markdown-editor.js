// Markdown editor (EasyMDE) for every <textarea data-markdown-editor> of the admin, with the custom
// toolbar buttons: image (size/position), map, page mention, help, server preview, fullscreen.
/* global gettext, interpolate */
import EasyMDE from "easymde";
import { button, field, input, openDialog, openSelectionDialog, select } from "./dialogs.js";

const IMAGE_UPLOAD_ENDPOINT = "/admin/easymde/upload-image/";
const PREVIEW_ENDPOINT = "/admin/easymde/preview/";
const TARGETS_ENDPOINT = "/admin/easymde/targets/";

let targetsPromise = null;

/** Maps and pages that can be inserted: fetched once, on first use. */
function loadTargets() {
    if (!targetsPromise) {
        targetsPromise = fetch(TARGETS_ENDPOINT, { headers: { "X-Requested-With": "XMLHttpRequest" } })
            .then((res) => {
                if (!res.ok) throw new Error(`HTTP ${res.status}`);
                return res.json();
            })
            .catch((err) => {
                targetsPromise = null; // retry next time
                throw err;
            });
    }
    return targetsPromise;
}

function getCsrfToken() {
    const field = document.querySelector("input[name='csrfmiddlewaretoken']");
    if (field) return field.value;
    const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
}

/** Initialise the editors found under `root` (skips the inline "empty form" templates). */
export function initMarkdownEditors(root = document) {
    root.querySelectorAll("textarea[data-markdown-editor]").forEach(initEditor);
}

function initEditor(textarea) {
    if (textarea.dataset.mdReady) return;
    // Inline templates are cloned by Django (__prefix__ is replaced): the editor goes on the clones.
    if (textarea.name.includes("__prefix__") || textarea.closest(".empty-form")) return;
    textarea.dataset.mdReady = "1";

    const editor = new EasyMDE({
        element: textarea,
        spellChecker: false,
        forceSync: true,
        autoDownloadFontAwesome: false,
        status: false,

        // Preview rendered by the server (same pipeline as the public site).
        previewRender(plainText, preview) {
            preview.innerHTML = `<p><em>${gettext("Generating preview…")}</em></p>`;

            fetch(PREVIEW_ENDPOINT, {
                method: "POST",
                headers: {
                    "Content-Type": "application/x-www-form-urlencoded",
                    "X-CSRFToken": getCsrfToken(),
                    "X-Requested-With": "XMLHttpRequest",
                },
                body: "text=" + encodeURIComponent(plainText),
            })
                .then((res) => res.json())
                .then((data) => {
                    preview.innerHTML = data.html || `<p><em>${gettext("No content.")}</em></p>`;
                    if (typeof globalThis.mapBoot === "function") globalThis.mapBoot();
                })
                .catch((err) => {
                    console.error("EasyMDE preview error:", err);
                    preview.innerHTML = `<p class='wf-error'><strong>${gettext("Preview failed.")}</strong></p>`;
                });

            return "";
        },

        toolbar: [
            "bold",
            "italic",
            "heading",
            "|",
            "quote",
            "unordered-list",
            "ordered-list",
            "|",
            "link",
            {
                name: "upload-image-advanced",
                className: "fa-solid fa-image",
                title: gettext("Insert an image (size/position)"),
                action: (editor) => openImageDialog(editor),
            },
            "table",
            {
                name: "map",
                className: "fa-solid fa-map",
                title: gettext("Insert a map"),
                action: (editor) => pickTarget(editor, "maps"),
            },
            {
                name: "gmNote",
                className: "fa-solid fa-eye-slash",
                title: gettext("GM note (only game masters see it)"),
                action: (editor) => insertGmNote(editor),
            },
            {
                name: "pageMention",
                className: "fa-solid fa-hashtag",
                title: gettext("Mention a page"),
                action: (editor) => pickTarget(editor, "pages"),
            },
            "|",
            {
                name: "mdHelp",
                className: "fa-solid fa-circle-info",
                title: gettext("Help (syntax & attributes)"),
                action: () => openHelpDialog(),
            },
            {
                name: "serverPreview",
                className: "fa-solid fa-eye",
                title: gettext("Full preview (server)"),
                action: (editor) => editor.togglePreview(),
            },
            {
                name: "expand",
                className: "fa-solid fa-arrows-alt",
                title: gettext("Full screen"),
                action: (editor) => editor.toggleFullScreen(),
            },
        ],
    });

    // The editor is often created inside a hidden tab / folded inline row (display: none): CodeMirror
    // cannot measure it and draws nothing until the first click. Redraw when it becomes visible.
    const container = editor.codemirror.getWrapperElement();
    new ResizeObserver(() => {
        if (container.offsetParent !== null) editor.codemirror.refresh();
    }).observe(container);
}

// ---------------------------------------------------------------- maps and pages

async function pickTarget(editor, kind) {
    let targets;
    try {
        targets = await loadTargets();
    } catch (err) {
        console.error(err);
        alert(gettext("Could not load the list."));
        return;
    }
    const items = targets[kind] || [];
    if (!items.length) {
        alert(kind === "maps" ? gettext("No map available.") : gettext("No page available."));
        return;
    }
    const cm = editor.codemirror;
    if (kind === "maps") {
        openSelectionDialog({
            title: gettext("Insert a map"),
            searchPlaceholder: gettext("Filter maps…"),
            items,
            getLabel: (item) => item.title,
            getSubLabel: (item) => item.slug,
            onSelect(item) {
                cm.replaceSelection("\n\n!map:" + item.slug + "\n\n");
                cm.focus();
            },
        });
    } else {
        openSelectionDialog({
            title: gettext("Mention a page"),
            searchPlaceholder: gettext("Filter pages…"),
            items,
            getLabel: (item) => item.title,
            getSubLabel: (item) => item.url,
            onSelect(item) {
                cm.replaceSelection("!page:" + (item.title || "") + ":" + (item.url || ""));
                cm.focus();
            },
        });
    }
}

// ---------------------------------------------------------------- GM note

/** `:::gm` ... `:::` block: a note that only game masters receive (see core.utils.markdown). */
function insertGmNote(editor) {
    const cm = editor.codemirror;
    const selected = cm.getSelection();
    const title = gettext("GM note");
    const text = selected || gettext("Text for the game master.");
    const start = cm.getCursor("from");
    cm.replaceSelection(`\n\n:::gm ${title}\n${text}\n:::\n\n`);
    // Select the title, to replace it in one go.
    const line = start.line + 2;
    const from = ":::gm ".length;
    cm.setSelection({ line, ch: from }, { line, ch: from + title.length });
    cm.focus();
}

// ---------------------------------------------------------------- help

function openHelpDialog() {
    const body = document.createElement("div");
    body.className = "wf-help";
    // Static content (no user data).
    body.innerHTML = `
<h3>${gettext("Images (attr_list)")}</h3>
<p><code>![alt](url){: ... }</code></p>
<h4>${gettext("Alignment (text wrapping)")}</h4>
<p><code>{: .img-left }</code> - ${gettext("image on the left, text on the right")}</p>
<p><code>{: .img-right }</code> - ${gettext("image on the right, text on the left")}</p>
<h4>${gettext("Centering (no wrapping)")}</h4>
<p><code>{: .img-center }</code></p>
<h4>${gettext("Width")}</h4>
<p><code>{: width="320" }</code> - px</p>
<p><code>{: .w-50 }</code>, <code>.w-75</code>, ${gettext("etc. - % through classes")}</p>
<h3>${gettext("GM note")}</h3>
<p><code>:::gm ${gettext("Optional title")}</code></p>
<p><code>${gettext("text, only visible to game masters")}</code></p>
<p><code>:::</code></p>
<p>${gettext("The note ends at the line that only holds :::. Without it, the note runs to the end of the page.")}</p>
<h4>${gettext("Examples")}</h4>
<p><code>![Logo](/img/logo.webp){: .img-left width="240" }</code></p>
<p><code>![Photo](/img/p.webp){: .img-center .w-75 }</code></p>`;
    const { close } = openDialog({
        title: gettext("Help: syntax & attributes"),
        body,
        wide: true,
        footer: [button(gettext("Close"), { onClick: () => close() })],
    });
}

// ---------------------------------------------------------------- image

function openImageDialog(editor) {
    const file = input({ type: "file", id: "wf-img-file", accept: "image/png,image/jpeg,image/gif,image/webp" });
    const alt = input({ type: "text", id: "wf-img-alt", placeholder: gettext("Image description") });
    const widthPx = input({ type: "number", id: "wf-img-px", min: "1", step: "1", placeholder: gettext("e.g. 320") });
    const widthPercent = select(
        [["", "—"], ["25", "25%"], ["33", "33%"], ["50", "50%"], ["66", "66%"], ["75", "75%"], ["100", "100%"]],
        { id: "wf-img-percent" },
    );
    const align = select(
        [
            ["left", gettext("Left (text on the right)")],
            ["right", gettext("Right (text on the left)")],
            ["center", gettext("Centered (no wrapping)")],
        ],
        { id: "wf-img-align" },
    );

    const body = document.createElement("div");
    body.className = "wf-form";
    const sizes = document.createElement("div");
    sizes.className = "wf-form__row";
    sizes.append(field(gettext("Width (px)"), widthPx).row, field(gettext("…or width (%)"), widthPercent).row);
    body.append(
        field(gettext("File"), file).row,
        field(gettext("Alternative text (alt)"), alt).row,
        sizes,
        field(gettext("Position"), align).row,
    );

    const cancel = button(gettext("Cancel"), { onClick: () => close() });
    const submit = button(gettext("Upload & insert"), { primary: true });
    const { close } = openDialog({ title: gettext("Insert an image"), body, wide: true, footer: [cancel, submit] });

    submit.addEventListener("click", async () => {
        const chosen = file.files[0];
        if (!chosen) {
            alert(gettext("Choose an image file."));
            return;
        }
        const label = submit.textContent;
        submit.disabled = true;
        submit.textContent = gettext("Uploading…");
        try {
            const imageUrl = await uploadImage(chosen);
            const md = buildImageMarkdown({
                alt: alt.value.trim(),
                imageUrl,
                align: align.value,
                widthPx: widthPx.value,
                widthPercent: widthPercent.value,
            });
            const cm = editor.codemirror;
            cm.replaceSelection(md + "\n");
            cm.focus();
            close();
        } catch (err) {
            console.error(err);
            alert(err && err.message ? err.message : gettext("Image upload failed."));
            submit.disabled = false;
            submit.textContent = label;
        }
    });
}

async function uploadImage(file) {
    const csrfToken = getCsrfToken();
    const fd = new FormData();
    fd.append("image", file);
    if (csrfToken) fd.append("csrfmiddlewaretoken", csrfToken);

    const res = await fetch(IMAGE_UPLOAD_ENDPOINT, {
        method: "POST",
        headers: {
            "X-Requested-With": "XMLHttpRequest",
            ...(csrfToken ? { "X-CSRFToken": csrfToken } : {}),
        },
        body: fd,
    });

    const data = await res.json().catch(() => null);
    if (!res.ok) {
        throw new Error(data && data.error ? data.error : interpolate(gettext("Upload failed (%s)"), [res.status]));
    }

    const filePath = (data && data.data && data.data.filePath) || (data && data.filePath) || (data && data.url);
    if (!filePath) throw new Error(gettext("Unexpected upload response (filePath/url missing)."));

    if (/^https?:\/\//i.test(filePath)) return filePath;
    return window.location.origin + "/" + filePath;
}

function buildImageMarkdown({ alt, imageUrl, align, widthPx, widthPercent }) {
    const classes = [];
    if (align === "left") classes.push("img-left");
    if (align === "right") classes.push("img-right");
    if (align === "center") classes.push("img-center");

    let widthAttr = "";
    if (widthPx) {
        const n = Number.parseInt(widthPx, 10);
        if (!Number.isNaN(n) && n > 0) widthAttr = ` width="${n}"`;
    } else if (widthPercent) {
        classes.push(`w-${widthPercent}`);
    }

    const classPart = classes.length ? " " + classes.map((c) => `.${c}`).join(" ") : "";
    const attrList = classPart || widthAttr ? `{:${classPart}${widthAttr} }` : "";

    const safeAlt = (alt || "").replaceAll("]", "\\]");
    return `![${safeAlt}](${imageUrl})${attrList}`;
}
