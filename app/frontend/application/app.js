// The stylesheet is NOT imported here: it is a separate entry (app.css) loaded by a blocking <link>.

// Leaflet (about 150 KB with its stylesheet) is only worth downloading for a page that has a map.
// `L` must be a global before maps-init.js runs, hence the order of the two imports.
if (document.querySelector('div.map-embed[data-map]')) {
    import('../shims/leaflet-global.js').then(() => import('../../static/js/common/maps-init.js'));
}
