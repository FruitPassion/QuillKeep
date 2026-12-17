// Markdown editor (EasyMDE) for every <textarea data-markdown-editor> of the admin, with the custom
// toolbar buttons: image (size/position), map, page mention, help, server preview, fullscreen.
// Typing "[[" lists the pages to link to. The text is coloured as it is written (markdown-syntax.js),
// code blocks in the language they announce.
/* global gettext, interpolate */
import CodeMirror from "codemirror";
import EasyMDE from "easymde";
import "codemirror/addon/hint/show-hint.js";
// Languages of the code blocks, the ones a wiki is likely to hold (the XML mode comes with EasyMDE).
import "codemirror/mode/meta.js";
import "codemirror/mode/css/css.js";
import "codemirror/mode/htmlmixed/htmlmixed.js";
import "codemirror/mode/javascript/javascript.js";
import "codemirror/mode/python/python.js";
import "codemirror/mode/shell/shell.js";
import "codemirror/mode/yaml/yaml.js";
import { button, field, input, openDialog, openSelectionDialog, select } from "./dialogs.js";
import { defineWikiMode, MODE } from "./markdown-syntax.js";

defineWikiMode(CodeMirror);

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
                body: new URLSearchParams({ text: plainText, page: editedPageId() }).toString(),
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
                name: "pov",
                className: "fa-solid fa-people-arrows",
                title: gettext("Point of view (a passage told by a narrator)"),
                action: (editor) => openPovDialog(editor),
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

    // EasyMDE's own overlay option would drop its parsing options: the mode is set here, with them.
    editor.codemirror.setOption("mode", { ...editor.options.parsingConfig, name: MODE });

    completeWikilinks(editor.codemirror);

    // Set by the server on the text of pages and sessions, while the health module is on.
    const kind = textarea.dataset.unlinkedMentions;
    if (kind) {
        import("./unlinked-mentions.js").then(({ initUnlinkedMentions }) =>
            initUnlinkedMentions(editor, textarea, { kind, csrfToken: getCsrfToken }),
        );
    }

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
            getSubLabel: (item) => item.path,
            onSelect(item) {
                cm.replaceSelection(`[[${item.link}]]`);
                cm.focus();
            },
        });
    }
}

// ---------------------------------------------------------------- [[links]]

const SUGGESTIONS = 50;

/** The id of the page being edited, for the preview: a [[link]] goes to the closest page. */
function editedPageId() {
    const match = window.location.pathname.match(/\/pages\/page\/(\d+)\/change\//);
    return match ? match[1] : "";
}

/** What has been typed after "[[", if the cursor is in a link that is not closed yet. */
function openedLink(cm) {
    const cursor = cm.getCursor();
    const before = cm.getLine(cursor.line).slice(0, cursor.ch);
    const match = before.match(/(?<![!\\])\[\[([^[\]|#]*)$/);
    if (!match) return null;
    return { query: match[1], from: { line: cursor.line, ch: cursor.ch - match[1].length }, to: cursor };
}

/** Lowercase and without accents, to filter the list. */
const fold = (text) => text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

function insertLink(cm, data, completion) {
    const after = cm.getLine(data.to.line).slice(data.to.ch, data.to.ch + 2);
    const end = after === "]]" ? { line: data.to.line, ch: data.to.ch + 2 } : data.to;
    cm.replaceRange(completion.text, data.from, end, "complete");
}

function renderSuggestion(element, data, completion) {
    const title = document.createElement("span");
    title.textContent = completion.page.title;
    const path = document.createElement("small");
    path.textContent = completion.page.path;
    element.append(title, path);
}

async function linkHints(cm) {
    const { pages } = await loadTargets();
    const link = openedLink(cm); // read now: more may have been typed while the list loaded
    if (!link) return null;
    const query = fold(link.query);
    // Titles that start with what was typed come first (the sort keeps the alphabetical order).
    const rank = (page) => (fold(page.title).startsWith(query) ? 0 : 1);
    const list = pages
        .filter((page) => fold(`${page.title}\n${page.path}`).includes(query))
        .sort((a, b) => rank(a) - rank(b))
        .slice(0, SUGGESTIONS)
        .map((page) => ({ text: `${page.link}]]`, page, render: renderSuggestion, hint: insertLink }));
    return { list, from: link.from, to: link.to };
}

function completeWikilinks(cm) {
    cm.on("inputRead", () => {
        if (cm.state.completionActive || !openedLink(cm)) return;
        cm.showHint({
            hint: linkHints,
            completeSingle: false,
            // Titles hold spaces and punctuation: only these end the name being typed.
            closeCharacters: /[\]|#]/,
        });
    });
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

// ---------------------------------------------------------------- point of view

/** `:::pov Narrator | rumour, gm` ... `:::` block: a version of a passage (see core.utils.markdown). */
function openPovDialog(editor) {
    const narrator = input({
        type: "text",
        id: "wf-pov-narrator",
        placeholder: gettext("A narrator, or [[Page title]] to link a page"),
    });
    const certainty = select(
        [
            ["", gettext("Confirmed")],
            ["probable", gettext("Probable")],
            ["speculative", gettext("Speculative")],
            ["rumour", gettext("Rumour")],
        ],
        { id: "wf-pov-certainty" },
    );
    const gmOnly = document.createElement("input");
    gmOnly.type = "checkbox";
    gmOnly.id = "wf-pov-gm";
    const gmRow = document.createElement("div");
    gmRow.className = "wf-field wf-field--check";
    const gmLabel = document.createElement("label");
    gmLabel.htmlFor = gmOnly.id;
    gmLabel.textContent = gettext("Only game masters see this version");
    gmRow.append(gmOnly, gmLabel);

    const body = document.createElement("div");
    body.className = "wf-form";
    body.append(
        field(gettext("Narrator (empty: the neutral version)"), narrator).row,
        field(gettext("How certain is it?"), certainty).row,
        gmRow,
    );

    const cancel = button(gettext("Cancel"), { onClick: () => close() });
    const submit = button(gettext("Insert"), { primary: true });
    const { close, dialog } = openDialog({
        title: gettext("Point of view"),
        body,
        footer: [cancel, submit],
    });
    narrator.focus();

    submit.addEventListener("click", () => {
        const options = [certainty.value, gmOnly.checked ? "gm" : ""].filter(Boolean).join(", ");
        const heading = [":::pov", narrator.value.trim()].filter(Boolean).join(" ") + (options ? ` | ${options}` : "");
        const cm = editor.codemirror;
        const text = cm.getSelection() || gettext("What the narrator tells.");
        cm.replaceSelection(`\n\n${heading}\n${text}\n:::\n\n`);
        close();
        cm.focus();
    });
    dialog.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && event.target === narrator) {
            event.preventDefault();
            submit.click();
        }
    });
}

// ---------------------------------------------------------------- help

function openHelpDialog() {
    const body = document.createElement("div");
    body.className = "wf-help";
    // Static content (no user data).
    body.innerHTML = `
<h3>${gettext("Links to pages")}</h3>
<p><code>[[${gettext("Title")}]]</code> - ${gettext("typing [[ lists the pages")}</p>
<p><code>[[${gettext("Title")}|${gettext("shown text")}]]</code></p>
<p><code>[[${gettext("Title")}#${gettext("Heading")}]]</code> - ${gettext("a heading of the page")}</p>
<p><code>[[${gettext("Folder")}/${gettext("Title")}]]</code> - ${gettext("when two pages share a title")}</p>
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
<h3>${gettext("Points of view")}</h3>
<p><code>:::pov ${gettext("Narrator")} | rumour</code></p>
<p><code>${gettext("what this narrator tells")}</code></p>
<p><code>:::</code></p>
<p>${gettext("Versions that follow each other become tabs. After the | : probable, speculative, rumour, gm (only game masters see the version). Without a narrator: the neutral version.")}</p>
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
