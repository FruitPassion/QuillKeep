// Tabs for the versions of a passage (`:::pov Narrator`, see core.utils.markdown).
//
// The server sends the versions one below the other, each headed by its narrator: that is what a
// reader without script gets. Here each group of versions that follow each other becomes a set of
// tabs, and choosing a narrator in one group chooses the same narrator in the others of the page.
// Nothing is remembered.

let counter = 0;
const groups = [];

const normalised = (text) => text.trim().toLowerCase();

function select(group, entry, { focus = false } = {}) {
    for (const other of group.entries) {
        const on = other === entry;
        other.button.setAttribute("aria-selected", String(on));
        other.button.tabIndex = on ? 0 : -1;
        other.panel.hidden = !on;
    }
    if (focus) entry.button.focus();
}

/** The user chose a tab: the same narrator is chosen in the other groups of the page. */
function choose(group, entry, options) {
    select(group, entry, options);
    for (const other of groups) {
        if (other === group) continue;
        const same = other.entries.find((candidate) => candidate.key === entry.key);
        if (same) select(other, same);
    }
}

function badge(className, content, title) {
    const node = document.createElement("span");
    node.className = `pov-tab__badge ${className}`;
    node.title = title;
    node.append(content);
    return node;
}

function build(node) {
    const panels = [...node.children].filter((child) => child.classList.contains("pov"));
    if (panels.length < 2) return; // one version: its title is enough

    const id = `pov-${counter++}`;
    const list = document.createElement("div");
    list.className = "pov-tabs";
    list.setAttribute("role", "tablist");

    const group = { entries: [] };
    panels.forEach((panel, index) => {
        const title = panel.firstElementChild;
        const label = title.textContent.trim();
        const button = document.createElement("button");
        button.type = "button";
        button.className = "pov-tab";
        button.id = `${id}-tab-${index}`;
        button.setAttribute("role", "tab");
        button.setAttribute("aria-controls", `${id}-panel-${index}`);

        const name = document.createElement("span");
        name.textContent = label;
        button.append(name);
        const spoken = [label];
        if (title.dataset.povCertainty) {
            button.append(badge("pov-tab__certainty", title.dataset.povCertainty, title.dataset.povCertainty));
            spoken.push(title.dataset.povCertainty);
        }
        if (title.dataset.gmLabel) {
            const eye = document.createElement("i");
            eye.className = "fa-solid fa-eye-slash";
            eye.setAttribute("aria-hidden", "true");
            button.append(badge("pov-tab__gm", eye, title.dataset.gmLabel));
            spoken.push(title.dataset.gmLabel);
        }
        if (spoken.length > 1) button.setAttribute("aria-label", spoken.join(", "));

        panel.id = `${id}-panel-${index}`;
        panel.setAttribute("role", "tabpanel");
        panel.setAttribute("aria-labelledby", button.id);
        // The narrator is the tab; its title stays only where it holds a link to the narrator's page.
        if (title.querySelector("a")) title.classList.add("pov-narrator");
        else title.hidden = true;

        const entry = { button, panel, key: normalised(label) };
        button.addEventListener("click", () => choose(group, entry));
        group.entries.push(entry);
        list.append(button);
    });

    list.addEventListener("keydown", (event) => {
        const at = group.entries.findIndex((entry) => entry.button === document.activeElement);
        if (at < 0) return;
        const last = group.entries.length - 1;
        const next = {
            ArrowRight: at === last ? 0 : at + 1,
            ArrowLeft: at === 0 ? last : at - 1,
            Home: 0,
            End: last,
        }[event.key];
        if (next === undefined) return;
        event.preventDefault();
        choose(group, group.entries[next], { focus: true });
    });

    node.classList.add("pov-group--tabs");
    node.prepend(list);
    groups.push(group);
    select(group, group.entries[0]);
}

export function mount() {
    for (const node of document.querySelectorAll(".pov-group")) build(node);
}
