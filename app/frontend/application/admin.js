// Admin (django-unfold) entry, loaded by templates/admin/base_site.html on every admin page.
// Each feature is only downloaded when the page contains its elements.

// `L` must be a global before maps-init.js runs (ES modules evaluate in import order).
import '../shims/leaflet-global.js';
import '../../static/js/common/maps-init.js';

// Django's JavaScript catalogue (templates/admin/base_site.html) defines these; keep the source
// strings readable if it is missing.
globalThis.gettext ??= (text) => text;
globalThis.interpolate ??= (format, values) => values.reduce((out, v) => out.replace("%s", v), format);

const hasEditor = () => document.querySelector('textarea[data-markdown-editor]');

async function boot() {
    if (hasEditor()) {
        const { initMarkdownEditors } = await import('../admin/markdown-editor.js');
        initMarkdownEditors();
        // Inline rows added later (Django / Unfold dispatch `formset:added` on the new row).
        document.addEventListener('formset:added', (e) => initMarkdownEditors(e.target));
    } else {
        document.addEventListener('formset:added', async (e) => {
            if (!e.target.querySelector('textarea[data-markdown-editor]')) return;
            const { initMarkdownEditors } = await import('../admin/markdown-editor.js');
            initMarkdownEditors(e.target);
        });
    }

    if (document.querySelector('[data-theme-preview]')) {
        (await import('../admin/theme-preview.js')).initThemePreview();
    }

    if (document.getElementById('map-editor')) {
        (await import('../admin/map-markers-editor.js')).initMapEditor();
    }

    if (document.querySelector('[data-template-select]')) {
        (await import('../admin/page-template-picker.js')).initTemplatePicker();
    }

    if (document.querySelector('[data-page-tree]')) {
        (await import('../admin/page-tree.js')).initPageTree();
    }
}

boot();
