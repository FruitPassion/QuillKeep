// The stylesheet is NOT imported here: it is a separate entry (app.css) loaded by a blocking <link>.

// Leaflet (about 150 KB with its stylesheet) is only worth downloading for a page that has a map.
// `L` must be a global before maps-init.js runs, hence the order of the two imports.
if (document.querySelector('div.map-embed[data-map]')) {
    import('../shims/leaflet-global.js').then(() => import('../../static/js/common/maps-init.js'));
}

// The graph library is only downloaded by the pages that draw a graph, and the one below the text
// of a page only once the reader unfolds it: it then has a size to be drawn in.
for (const section of document.querySelectorAll('[data-graph]')) {
    const load = () => import('../graph/graph.js').then(({mount}) => mount(section));
    // ``open``: the browser may have unfolded it again on the way back to the page.
    if (section.dataset.graph === 'global' || section.open) {
        load();
        continue;
    }
    section.addEventListener('toggle', load, {once: true});
}

// The timeline of the calendar, only for its own page.
const timeline = document.querySelector('[data-timeline]');
if (timeline) import('../timeline/timeline.js').then(({mount}) => mount(timeline));

// The versions of a passage (:::pov) become tabs, only for the pages that have some.
if (document.querySelector('.pov-group')) import('../pages/pov-tabs.js').then(({mount}) => mount());
