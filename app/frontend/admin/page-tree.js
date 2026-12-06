// Page tree of the admin (/admin/pages/page/tree/): collapsible tree with drag and drop to move
// a page between levels. The server does the move (django-mptt), see PageAdmin.tree_move_view.
/* global gettext, interpolate */
import Sortable from "sortablejs";

const STORAGE_KEY = "wf-tree-collapsed";

function readCollapsed() {
    try {
        return new Set(JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]"));
    } catch {
        return new Set();
    }
}

function writeCollapsed(ids) {
    try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify([...ids]));
    } catch {
        // storage unavailable: the state is simply not remembered
    }
}

export function initPageTree() {
    const root = document.querySelector("[data-page-tree]");
    if (!root || root.dataset.ready) return;
    root.dataset.ready = "1";

    const moveUrl = root.dataset.moveUrl;
    const csrfToken = root.dataset.csrf;
    const status = root.querySelector("[data-tree-status]");
    const collapsed = readCollapsed();

    function say(message, isError = false) {
        if (!status) return;
        status.textContent = message;
        status.classList.toggle("wf-tree__status--error", isError);
    }

    // ------------------------------------------------------------ collapse
    function applyCollapsed(li) {
        const isCollapsed = collapsed.has(li.dataset.id);
        li.classList.toggle("wf-tree__node--collapsed", isCollapsed);
        const toggle = li.querySelector(":scope > .wf-tree__row .wf-tree__toggle");
        if (toggle) {
            toggle.setAttribute("aria-expanded", String(!isCollapsed));
            // Leaves have nothing to fold (until a page is dropped on them).
            const hasChildren = li.querySelector(":scope > .wf-tree__list > .wf-tree__node") !== null;
            toggle.classList.toggle("wf-tree__toggle--empty", !hasChildren);
        }
    }

    root.querySelectorAll(".wf-tree__node").forEach(applyCollapsed);

    root.addEventListener("click", (ev) => {
        const toggle = ev.target.closest(".wf-tree__toggle");
        if (!toggle) return;
        const li = toggle.closest(".wf-tree__node");
        if (collapsed.has(li.dataset.id)) collapsed.delete(li.dataset.id);
        else collapsed.add(li.dataset.id);
        applyCollapsed(li);
        writeCollapsed(collapsed);
    });

    root.querySelector("[data-tree-expand]")?.addEventListener("click", () => {
        collapsed.clear();
        root.querySelectorAll(".wf-tree__node").forEach(applyCollapsed);
        writeCollapsed(collapsed);
    });

    root.querySelector("[data-tree-collapse]")?.addEventListener("click", () => {
        root.querySelectorAll(".wf-tree__node").forEach((li) => {
            if (li.querySelector(":scope > .wf-tree__list > .wf-tree__node")) collapsed.add(li.dataset.id);
            applyCollapsed(li);
        });
        writeCollapsed(collapsed);
    });

    // ------------------------------------------------------------ filter
    root.querySelector("[data-tree-filter]")?.addEventListener("input", (ev) => {
        const q = ev.target.value.trim().toLowerCase();
        const nodes = [...root.querySelectorAll(".wf-tree__node")];
        nodes.forEach((li) => {
            li.hidden = false;
            li.classList.remove("wf-tree__node--match", "wf-tree__node--force-open");
        });
        if (!q) return;
        // Deepest first, so a node knows whether a descendant matched.
        for (const li of nodes.reverse()) {
            const own = (li.dataset.title || "").toLowerCase().includes(q);
            const child = li.querySelector(".wf-tree__node--match, .wf-tree__node--has-match");
            if (own) li.classList.add("wf-tree__node--match");
            if (child) li.classList.add("wf-tree__node--has-match", "wf-tree__node--force-open");
            li.hidden = !(own || child);
        }
    });

    // ------------------------------------------------------------ drag and drop
    async function postMove(li) {
        const parentList = li.parentElement;
        const previous = li.previousElementSibling;
        const res = await fetch(moveUrl, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": csrfToken,
                "X-Requested-With": "XMLHttpRequest",
            },
            body: JSON.stringify({
                node: Number(li.dataset.id),
                parent: parentList.dataset.parent ? Number(parentList.dataset.parent) : null,
                previous: previous ? Number(previous.dataset.id) : null,
            }),
        });
        const data = await res.json().catch(() => null);
        if (!res.ok || !data || !data.ok) {
            throw new Error((data && data.error) || interpolate(gettext("Move refused (%s)"), [res.status]));
        }
        return data;
    }

    function makeSortable(list) {
        Sortable.create(list, {
            group: "pages",
            handle: ".wf-tree__handle",
            draggable: ".wf-tree__node",
            animation: 150,
            fallbackOnBody: true,
            swapThreshold: 0.65,
            invertSwap: true,
            emptyInsertThreshold: 20,
            onStart: () => root.classList.add("wf-tree--dragging"),
            async onEnd(evt) {
                root.classList.remove("wf-tree--dragging");
                const li = evt.item;
                if (evt.from === evt.to && evt.oldIndex === evt.newIndex) return;

                li.classList.add("wf-tree__node--saving");
                try {
                    const data = await postMove(li);
                    for (const [id, path] of Object.entries(data.paths || {})) {
                        const el = root.querySelector(`.wf-tree__node[data-id="${id}"] > .wf-tree__row .wf-tree__path`);
                        if (el) el.textContent = path;
                    }
                    // The new parent must not stay collapsed over the moved page.
                    const parentLi = li.parentElement.closest(".wf-tree__node");
                    if (parentLi) collapsed.delete(parentLi.dataset.id);
                    for (const owner of [parentLi, evt.from.closest(".wf-tree__node")]) {
                        if (owner) applyCollapsed(owner);
                    }
                    writeCollapsed(collapsed);
                    say(interpolate(gettext("“%s” moved."), [li.dataset.title]));
                } catch (err) {
                    // Put the node back where it was.
                    const sibling = evt.from.querySelectorAll(":scope > .wf-tree__node")[evt.oldIndex] || null;
                    evt.from.insertBefore(li, sibling);
                    say(err.message, true);
                } finally {
                    li.classList.remove("wf-tree__node--saving");
                }
            },
        });
    }

    root.querySelectorAll(".wf-tree__list").forEach(makeSortable);
}
