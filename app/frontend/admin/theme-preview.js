// Live preview of the look of the site, in the Instance settings form (see setup/preview.py).
// A tab on the right edge opens a half-width panel (or full screen) with an iframe of the real site. Each time a look setting changes, the colours are asked from the
// server (same code as the site, nothing saved) and swapped into the iframe, without reloading it.
/* global gettext */
import { initFontUpload } from "./font-upload.js";
import { initQuietSave } from "./quiet-save.js";
import { initUnsavedGuard } from "./unsaved-guard.js";

// The fields of the form that change how the site looks (the server ignores anything else).
const LOOK_FIELDS = [
    "theme", "primary_color", "secondary_color", "header_color", "footer_color",
    "heading_font", "body_font", "texture", "corner_style", "card_style", "background_veil",
];
// Attributes of <html> the stylesheet reacts to: replaced as a whole by what the server answers.
const HTML_ATTRIBUTES = ["data-texture", "data-shape", "data-cards", "data-type-colors", "data-secondary", "data-bg-image", "data-bg-veil"];
// Settings that need no server: they are text or switches, applied to the page of the preview as typed.
const LOCAL_FIELDS = [
    "site_name", "tagline", "footer_text", "campaigns_enabled", "calendar_enabled", "maps_enabled", "multilingual_enabled", "banner_fit", "banner_position",
];
// Colour fields left empty stand for the colour of the theme (see showThemeColors).
const COLOR_FIELDS = ["primary_color", "secondary_color", "header_color", "footer_color"];
const DEBOUNCE_MS = 150;
const VIEW_KEY = "wf-preview-view";
const VIEWS = ["closed", "docked", "full"];

export function initThemePreview() {
    const panel = document.querySelector("[data-theme-preview]");
    if (!panel) return;
    const frame = panel.querySelector("[data-preview-frame]");
    const form = panel.closest("form");
    const tab = document.querySelector("[data-preview-open]");
    if (!frame || !form || !tab) return;
    // Both are position: fixed: out of the form's containers, which could trap them.
    document.body.append(tab, panel);

    const status = panel.querySelector("[data-preview-status]");
    const issues = panel.querySelector("[data-preview-issues]");
    const target = panel.querySelector("[data-preview-target]");
    const modeButtons = panel.querySelectorAll("[data-preview-mode]");
    const csrf = form.querySelector("input[name=csrfmiddlewaretoken]")?.value || "";

    const state = {
        hasBackground: panel.dataset.hasBackground === "1",
        hasBannerImage: panel.dataset.hasBannerImage === "1",
        mode: null,
        timer: null,
        controller: null,
        backgroundUrl: null,
        bannerUrl: null,
        logoUrl: null,
        logoCleared: false,
        colors: null,
        view: "closed",
        opened: false,
    };
    const fullButton = panel.querySelector("[data-preview-full]");

    const say = (text, kind = "") => {
        status.textContent = text;
        status.dataset.state = kind;
    };

    const siteDocument = () => {
        try {
            return frame.contentDocument?.documentElement ? frame.contentDocument : null;
        } catch {
            return null;
        }
    };

    function collect() {
        const body = new URLSearchParams();
        const value = (name) => {
            const field = form.elements[name];
            return field && "value" in field ? field.value : "";
        };
        for (const name of LOOK_FIELDS) body.set(name, value(name));
        for (const field of form.querySelectorAll("input[name^='type_color_']")) body.set(field.name, field.value);
        body.set("has_background", state.hasBackground ? "1" : "");
        return body;
    }

    // The images are inline styles (a url() in a custom property would be resolved against the
    // stylesheet, see templates/base.html). A file chosen but not saved shows from a blob: URL.
    function applyImages(doc) {
        const hero = doc.querySelector(".site-hero");
        if (hero) {
            hero.classList.toggle("site-hero--image", state.hasBannerImage);
            for (const [name, key] of [["banner_fit", "fit"], ["banner_position", "position"]]) {
                if (form.elements[name]?.value) hero.dataset[key] = form.elements[name].value;
            }
            if (state.bannerUrl) {
                hero.style.backgroundImage = `linear-gradient(rgb(0 0 0 / .15), rgb(0 0 0 / .55)), url("${state.bannerUrl}")`;
            } else if (!state.hasBannerImage) {
                hero.style.removeProperty("background-image");
            }
        }
        const body = doc.body;
        if (!body) return;
        if (state.backgroundUrl) {
            body.style.backgroundImage = `linear-gradient(var(--bg-veil-color), var(--bg-veil-color)), url("${state.backgroundUrl}")`;
        } else if (!state.hasBackground) {
            body.style.removeProperty("background-image");
        }
    }

    // The name, tagline, footer text, logo and modules of the site, from what the form holds now.
    function applyIdentity(doc) {
        const field = (name) => form.elements[name]; // missing when an environment variable forces it
        if (field("site_name")) {
            const name = field("site_name").value.trim() || panel.dataset.defaultSiteName;
            doc.querySelectorAll(".site-hero__title").forEach((title) => (title.textContent = name));
        }
        const inner = doc.querySelector(".site-hero__inner");
        if (field("tagline") && inner) {
            const text = field("tagline").value.trim();
            let line = inner.querySelector(".site-hero__tagline");
            if (!text) line?.remove();
            else {
                line ??= inner.appendChild(Object.assign(doc.createElement("p"), { className: "site-hero__tagline" }));
                line.textContent = text;
            }
        }
        const footer = doc.querySelector("footer .container");
        if (field("footer_text") && footer) {
            const text = field("footer_text").value.trim();
            let line = footer.querySelector("[data-footer-text]");
            if (!text) line?.remove();
            else {
                if (!line) {
                    line = doc.createElement("p");
                    line.dataset.footerText = "";
                    footer.prepend(line);
                }
                line.textContent = text;
            }
        }
        const logo = doc.querySelector("[data-site-logo]");
        if (logo && state.logoUrl) logo.src = state.logoUrl;
        else if (logo && state.logoCleared) logo.src = panel.dataset.defaultLogo;
        for (const [name, nav] of [["campaigns_enabled", "campaigns"], ["calendar_enabled", "calendar"], ["maps_enabled", "maps"], ["network_enabled", "graph"], ["multilingual_enabled", "language"]]) {
            if (!field(name)) continue;
            // In the header and in the drawer.
            for (const link of doc.querySelectorAll(`[data-nav="${nav}"]`)) {
                link.toggleAttribute("hidden", !field(name).checked);
            }
        }
    }

    // A colour field left empty follows the theme: its swatch shows the colour the site then uses
    // (the server says which), instead of the transparent checkerboard.
    function showThemeColors(attempt = 0) {
        if (!state.colors) return;
        let missing = false; // a field Coloris has not wrapped yet
        for (const name of COLOR_FIELDS) {
            const input = form.elements[name];
            const wrapper = input?.closest(".clr-field"); // Coloris wraps the input, and colours the wrapper
            if (!wrapper) {
                missing ||= Boolean(input);
                continue;
            }
            const inherited = !input.value.trim();
            wrapper.classList.toggle("wf-color--inherited", inherited);
            if (inherited) {
                wrapper.style.color = state.colors[name];
                input.placeholder = state.colors[name];
                wrapper.title = gettext("Colour of the theme");
            } else {
                wrapper.removeAttribute("title");
            }
        }
        if (missing && attempt < 10) setTimeout(() => showThemeColors(attempt + 1), 300);
    }

    // What is not a colour computed by the server: the banner and the images are plain DOM changes.
    function applyLocal(doc) {
        const hero = doc.querySelector(".site-hero");
        const banner = form.elements.show_banner;
        if (hero && banner) hero.toggleAttribute("hidden", !banner.checked);
        applyImages(doc);
        applyIdentity(doc);
        if (state.mode) {
            doc.documentElement.dataset.theme = state.mode;
            doc.documentElement.classList.toggle("dark", state.mode === "dark");
        }
        modeButtons.forEach((button) => {
            const mode = state.mode || (doc.documentElement.dataset.theme || "dark");
            button.setAttribute("aria-pressed", String(button.dataset.previewMode === mode));
        });
    }

    function apply(data) {
        state.colors = data.colors;
        showThemeColors();
        issues.replaceChildren(...data.issues.map((text) => Object.assign(document.createElement("li"), { textContent: text })));
        issues.hidden = data.issues.length === 0;
        const doc = state.opened ? siteDocument() : null;
        if (!doc) return;
        const style = doc.getElementById("site-theme");
        if (style) style.textContent = data.css;
        const root = doc.documentElement;
        HTML_ATTRIBUTES.forEach((name) => root.removeAttribute(name));
        for (const [name, value] of Object.entries(data.attrs)) root.setAttribute(name, value);
        applyLocal(doc);
    }

    async function refresh() {
        state.controller?.abort();
        const controller = new AbortController();
        state.controller = controller;
        say(gettext("Updating…"));
        try {
            const response = await fetch(panel.dataset.cssUrl, {
                method: "POST",
                headers: { "X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest" },
                body: collect(),
                signal: controller.signal,
            });
            if (!response.ok) throw new Error(String(response.status));
            apply(await response.json());
            say(gettext("Up to date"));
        } catch (error) {
            if (error.name === "AbortError") return; // a newer request has taken over
            say(gettext("The preview could not be updated."), "error");
        }
    }

    function schedule() {
        clearTimeout(state.timer);
        state.timer = setTimeout(refresh, DEBOUNCE_MS);
    }

    // Images: shown at once from the file chosen (not uploaded). "Clear" hides the saved one, and
    // un-ticking it shows it again. One listener on the form, by field name, so that the fields
    // stay followed when saving replaces them (quiet-save.js).
    const IMAGES = {
        background_image: { flag: "hasBackground", url: "backgroundUrl" },
        banner_image: { flag: "hasBannerImage", url: "bannerUrl" },
    };
    // Whether an image is saved: the panel's data-has-background / data-has-banner-image.
    const savedFlag = (name) => panel.dataset[IMAGES[name].flag] === "1";

    function setImage(name, file, cleared) {
        const image = IMAGES[name];
        if (state[image.url]) URL.revokeObjectURL(state[image.url]);
        state[image.url] = file ? URL.createObjectURL(file) : null;
        state[image.flag] = !cleared && (Boolean(file) || savedFlag(name));
        const doc = siteDocument();
        if (doc) applyImages(doc);
        schedule();
    }

    form.addEventListener("change", (event) => {
        const field = event.target;
        const clear = field.name?.endsWith("-clear");
        const name = clear ? field.name.slice(0, -"-clear".length) : field.name;
        if (!(name in IMAGES) && name !== "logo") return;
        const input = form.elements[name];
        const file = input?.files && input.files[0];
        const cleared = Boolean(form.elements[`${name}-clear`]?.checked);
        if (name === "logo") {
            if (state.logoUrl) URL.revokeObjectURL(state.logoUrl);
            state.logoUrl = file ? URL.createObjectURL(file) : null;
            state.logoCleared = cleared && !file;
            if (!file && !cleared) frame.contentWindow?.location.reload(); // shows the saved logo again
            const doc = siteDocument();
            if (doc && state.opened) applyIdentity(doc);
            return;
        }
        if (clear && !cleared && !file) {
            setImage(name, null, false);
            frame.contentWindow?.location.reload(); // shows the saved image again
            return;
        }
        setImage(name, file || null, cleared);
    });

    const watched = (field) =>
        field && field.name && (LOOK_FIELDS.includes(field.name) || field.name.startsWith("type_color_") || field.name === "show_banner");
    const onChange = (event) => {
        if (watched(event.target)) schedule();
    };
    form.addEventListener("input", onChange);
    form.addEventListener("change", onChange);
    const onLocal = (event) => {
        const doc = state.opened ? siteDocument() : null;
        if (doc && LOCAL_FIELDS.includes(event.target.name)) applyLocal(doc);
    };
    form.addEventListener("input", onLocal);
    form.addEventListener("change", onLocal);

    // The preview never leaves the page it shows.
    frame.addEventListener("load", () => {
        const doc = siteDocument();
        if (!doc) return;
        doc.addEventListener("click", (event) => {
            if (event.target.closest("a")) event.preventDefault();
        });
        refresh();
    });

    const loadPage = () => {
        frame.src = `${panel.dataset.pageUrl}?target=${encodeURIComponent(target.value)}`;
    };
    target.addEventListener("change", loadPage);
    modeButtons.forEach((button) =>
        button.addEventListener("click", () => {
            state.mode = button.dataset.previewMode;
            const doc = siteDocument();
            if (doc) applyLocal(doc);
        }),
    );

    // closed (a tab on the right edge) → docked (half the width, the form stays usable) → full screen.
    function setView(view, { focus = true } = {}) {
        const before = state.view;
        state.view = view;
        panel.dataset.state = view;
        tab.hidden = view !== "closed";
        tab.setAttribute("aria-expanded", String(view !== "closed"));
        document.documentElement.classList.toggle("wf-preview-docked", view === "docked");
        const full = view === "full";
        const label = full ? gettext("Exit full screen") : gettext("Full screen");
        fullButton.setAttribute("aria-label", label);
        fullButton.title = label;
        fullButton.querySelector(".material-symbols-outlined").textContent = full ? "close_fullscreen" : "open_in_full";
        try {
            sessionStorage.setItem(VIEW_KEY, view);
        } catch {
            /* private mode: the view just isn't remembered */
        }
        if (view !== "closed" && !state.opened) {
            state.opened = true;
            loadPage();
        }
        if (focus && view !== before) (view === "closed" ? tab : panel).focus({ preventScroll: true });
    }

    tab.addEventListener("click", () => setView("docked"));
    panel.querySelector("[data-preview-close]").addEventListener("click", () => setView("closed"));
    fullButton.addEventListener("click", () => setView(state.view === "full" ? "docked" : "full"));
    const onKey = (event) => {
        if (event.key !== "Escape" || state.view === "closed") return;
        setView(state.view === "full" ? "docked" : "closed");
    };
    document.addEventListener("keydown", onKey);
    frame.addEventListener("load", () => siteDocument()?.addEventListener("keydown", onKey));
    window.addEventListener("pagehide", () => {
        for (const url of [state.backgroundUrl, state.bannerUrl, state.logoUrl]) if (url) URL.revokeObjectURL(url);
    });
    // Coloris wraps the colour fields once the page has loaded.
    window.addEventListener("load", () => showThemeColors());

    // Saved in the background: what is stored is now what the form holds, so the preview reloads.
    let guard = null;
    const quiet = initQuietSave(form, {
        say,
        onSaved(fresh) {
            guard?.markClean();
            const saved = fresh.querySelector("[data-theme-preview]");
            panel.dataset.hasBackground = saved?.dataset.hasBackground ?? "";
            panel.dataset.hasBannerImage = saved?.dataset.hasBannerImage ?? "";
            for (const url of [state.backgroundUrl, state.bannerUrl, state.logoUrl]) if (url) URL.revokeObjectURL(url);
            state.backgroundUrl = state.bannerUrl = state.logoUrl = null;
            state.logoCleared = false;
            state.hasBackground = panel.dataset.hasBackground === "1";
            state.hasBannerImage = panel.dataset.hasBannerImage === "1";
            if (state.opened) loadPage();
        },
    });

    guard = initUnsavedGuard(form, { save: () => quiet.save() });
    initFontUpload(form, { panel, csrf, guard });

    let remembered = "closed";
    try {
        remembered = sessionStorage.getItem(VIEW_KEY) || "closed";
    } catch {
        /* see above */
    }
    setView(VIEWS.includes(remembered) ? remembered : "closed", { focus: false });
    refresh(); // the swatches of the colour fields show the theme's colours from the start
}
