// "Unlinked mentions" under the editor of a page or of a session: the titles of pages written as
// plain text, with a button that makes each one a [[link]] (see apps/health/mentions.py).
/* global gettext, interpolate */

const ENDPOINT = "/admin/health/unlinked-mentions/";
const ANCHOR = "unlinked-mentions";
// "Orphan pages" leads here: the other way round, searched at once.
const CITING_ANCHOR = "citing-mentions";
const DELAY = 1000; // after the last key typed

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

function button(label, onClick, title) {
    const node = el("button", "wf-mentions__button", label);
    node.type = "button"; // not a submit of the form around it
    if (title) node.title = title;
    node.addEventListener("click", onClick);
    return node;
}

async function json(response) {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
}

/** The panel under `editor`, for a text of the given kind: "page" or "session". */
export function initUnlinkedMentions(editor, textarea, { kind, csrfToken }) {
    const cm = editor.codemirror;
    const match = window.location.pathname.match(/\/(?:pages\/page|campaigns\/session)\/(\d+)\/change\//);
    const objectId = match ? match[1] : "";

    const panel = el("details", "wf-mentions");
    panel.id = ANCHOR;
    const summary = el("summary", "", gettext("Unlinked mentions"));
    const list = el("div", "wf-mentions__list");
    panel.append(summary, list);
    cm.getWrapperElement().closest(".EasyMDEContainer").after(panel);

    const post = (url, body, signal) =>
        fetch(url, {
            method: "POST",
            signal,
            headers: { "X-CSRFToken": csrfToken(), "X-Requested-With": "XMLHttpRequest" },
            body: new URLSearchParams(body),
        }).then(json);

    let timer = null;
    let request = null;

    async function refresh() {
        clearTimeout(timer);
        request?.abort();
        request = new AbortController();
        const text = cm.getValue();
        try {
            const data = await post(ENDPOINT, { kind, id: objectId, text }, request.signal);
            if (cm.getValue() === text) show(data.pages); // else another request is on its way
        } catch (err) {
            if (err.name === "AbortError") return;
            console.error(err);
            summary.textContent = gettext("Unlinked mentions");
            list.replaceChildren(el("p", "wf-mentions__empty", gettext("Could not look for mentions.")));
        }
    }

    /** Writes the links, from the last one so that the places of the others stay right. */
    function link(mentions) {
        const places = [...mentions]
            .sort((a, b) => b.line - a.line || b.ch - a.ch)
            .map((mention) => ({
                mention,
                from: { line: mention.line, ch: mention.ch },
                to: { line: mention.line, ch: mention.ch + mention.length },
            }));
        // The text may have changed since the list was made.
        if (places.every(({ mention, from, to }) => cm.getRange(from, to) === mention.written)) {
            cm.operation(() => {
                for (const { mention, from, to } of places) cm.replaceRange(mention.replacement, from, to);
            });
        }
        refresh();
    }

    async function ignore(page) {
        try {
            await post(`${ENDPOINT}ignore/`, { page: page.id });
        } catch (err) {
            console.error(err);
            alert(gettext("This title could not be ignored."));
            return;
        }
        refresh();
    }

    function row(mention) {
        const item = el("li");
        const context = el("span", "wf-mentions__context");
        context.append(mention.before, el("mark", "", mention.written), mention.after);
        const place = button(interpolate(gettext("Line %s"), [mention.line + 1]), () => {
            cm.setSelection(
                { line: mention.line, ch: mention.ch },
                { line: mention.line, ch: mention.ch + mention.length },
            );
            cm.focus();
        });
        place.className = "wf-mentions__line";
        item.append(place, context, button(gettext("Link"), () => link([mention])));
        return item;
    }

    function show(pages) {
        summary.textContent = interpolate(gettext("Unlinked mentions (%s)"), [pages.length]);
        if (!pages.length) {
            list.replaceChildren(el("p", "wf-mentions__empty", gettext("No page is named without a link.")));
            return;
        }
        const nodes = [button(gettext("Link all"), () => link(pages.map((page) => page.mentions[0])))];
        for (const page of pages) {
            const section = el("section", "wf-mentions__page");
            const header = el("header");
            header.append(
                el("strong", "", page.title),
                el("small", "", page.path),
                button(gettext("Ignore this title"), () => ignore(page), gettext("Never report it again, in any text.")),
            );
            const rows = el("ul");
            rows.append(...page.mentions.map(row));
            section.append(header, rows);
            nodes.push(section);
        }
        list.replaceChildren(...nodes);
    }

    cm.on("change", () => {
        clearTimeout(timer);
        timer = setTimeout(refresh, DELAY);
    });
    refresh();

    const citing = kind === "page" && objectId ? citingPanel(objectId) : null;
    if (citing) panel.after(citing.panel);
    if (window.location.hash === `#${ANCHOR}`) reveal(textarea, panel);
    if (citing && window.location.hash === `#${CITING_ANCHOR}`) {
        reveal(textarea, citing.panel);
        citing.search.click();
    }
}

/** The other way round, asked for on demand: the texts that name this page without a link. */
function citingPanel(pageId) {
    const panel = el("details", "wf-mentions");
    panel.id = CITING_ANCHOR;
    const list = el("div", "wf-mentions__list");
    const search = button(gettext("Search the wiki"), async () => {
        search.disabled = true;
        list.replaceChildren(el("p", "wf-mentions__empty", gettext("Searching…")));
        try {
            const { results } = await fetch(`${ENDPOINT}citing/${pageId}/`, {
                headers: { "X-Requested-With": "XMLHttpRequest" },
            }).then(json);
            const rows = el("ul");
            for (const result of results) {
                const item = el("li");
                const anchor = el("a", "", result.name);
                anchor.href = result.url;
                item.append(anchor, el("small", "", result.kind));
                rows.append(item);
            }
            list.replaceChildren(
                results.length ? rows : el("p", "wf-mentions__empty", gettext("No text names it without a link.")),
            );
        } catch (err) {
            console.error(err);
            list.replaceChildren(el("p", "wf-mentions__empty", gettext("Could not look for mentions.")));
        }
        search.disabled = false;
    });
    panel.append(el("summary", "", gettext("Pages that name it without a link")), search, list);
    return { panel, search };
}

/** Opens the tab of the text and shows the panel (the address asked for it). */
function reveal(textarea, panel) {
    panel.open = true;
    // Once Alpine has wired the tabs.
    setTimeout(() => {
        const tab = textarea.closest(".tab-wrapper");
        if (tab) {
            const tabs = [...tab.parentElement.querySelectorAll(":scope > .tab-wrapper")];
            tab.parentElement.querySelectorAll(":scope > div > nav > a")[tabs.indexOf(tab)]?.click();
        }
        setTimeout(() => panel.scrollIntoView({ block: "center" }), 50);
    }, 100);
}
