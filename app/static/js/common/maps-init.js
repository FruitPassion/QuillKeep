// The pin of the site, in the colour of the page's type when the instance uses them. It is built
// from DOM nodes: the icon classes come from a free field and are never read as HTML.
const SVG_NS = "http://www.w3.org/2000/svg";

function sitePin(props) {
    let pin = document.createElement("div");
    pin.className = "map-pin" + (props.pageType ? " type-" + props.pageType : "");

    let svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 32 42");
    svg.setAttribute("aria-hidden", "true");
    let drop = document.createElementNS(SVG_NS, "path");
    drop.setAttribute("d", "M16 1.5C8.3 1.5 2 7.6 2 15.2c0 10.2 12.3 24.4 13.1 25.3a1.2 1.2 0 0 0 1.8 0C17.7 39.6 30 25.4 30 15.2 30 7.6 23.7 1.5 16 1.5z");
    svg.appendChild(drop);
    pin.appendChild(svg);

    let glyph = document.createElement("i");
    glyph.className = props.pageIcon ? props.pageIcon : "map-pin__dot";
    glyph.setAttribute("aria-hidden", "true");
    pin.appendChild(glyph);

    return L.divIcon({
        html: pin,
        className: "map-pin-wrap",
        iconSize: [32, 42],
        iconAnchor: [16, 41],
        popupAnchor: [0, -38]
    });
}

function initMap(container) {
    let slug = container.dataset.map;
    if (!slug) {
        return;
    }
    let zoomOverride = container.dataset.zoom ? parseInt(container.dataset.zoom, 10) : null;

    // The language is in the address and not in a cookie, so that the gateway can keep the answer.
    let lang = "?lang=" + encodeURIComponent(document.documentElement.lang || "");

    // fetch config + markers in parallel
    Promise.all([
        fetch("/maps/" + encodeURIComponent(slug) + "/config.json" + lang).then(r => r.json()),
        fetch("/maps/" + encodeURIComponent(slug) + "/markers.geojson" + lang).then(r => r.json())
    ]).then(function([cfg, geo]) {
        // Create an inner <div> that will receive the map
        let mapEl = document.createElement("div");
        mapEl.className = "leaflet-container-embedded";
        mapEl.style.width = container.style.width || "100%";
        // "map-embed--sized": the stylesheet gives the height (the page of a map, "On the map").
        let sized = container.classList.contains("map-embed--sized");
        mapEl.style.height = container.style.height || (sized ? "" : "480px");
        container.appendChild(mapEl);

        // Leaflet with CRS.Simple (pixel coordinates)
        let map = L.map(mapEl, {
            crs: L.CRS.Simple,
            minZoom: cfg.min_zoom,
            maxZoom: cfg.max_zoom,
            zoomControl: true,
            attributionControl: false
        });

        let bounds = L.latLngBounds([
            [0, 0],
            [cfg.height_px, cfg.width_px]
        ]);
        L.imageOverlay(cfg.image_url, bounds).addTo(map);
        let z = zoomOverride !== null ? zoomOverride : cfg.default_zoom;

        // Centred on a place when data-center-x/y are given, else on the whole image. In one
        // move: a zoom still being animated would undo a centring that follows it.
        let cx = container.dataset.centerX,
            cy = container.dataset.centerY;
        if (cx && cy) {
            map.setView([parseFloat(cy), parseFloat(cx)], z, {animate: false});
        } else {
            map.fitBounds(bounds);
            if (typeof z === "number") {
                map.setZoom(z);
            }
        }

        // Markers
        let iconsDict = {};
        for (let f of geo.features) {
            const iconData = f?.properties?.icon;
            if (iconData && iconData.name && iconData.image) {
                iconsDict[iconData.name] = L.icon({
                    iconUrl: iconData.image,
                    iconSize: [40, 40],
                });
            }
        }

        // The marker the address or the page points to ("data-marker").
        let highlighted = null;

        L.geoJSON(geo, {
            pointToLayer: function(feature, latlng) {
                let coords = feature.geometry.coordinates;
                let pt = L.latLng(coords[1], coords[0]);

                const props = feature?.properties || {};
                const iconName = props.icon?.name;
                const icon = iconName ? iconsDict[iconName] : null;

                // An image chosen for the marker is kept; otherwise the pin of the site.
                return L.marker(pt, {icon: icon || sitePin(props), title: props.title || ""});
            },

            onEachFeature: function(feature, layer) {
                let p = feature.properties || {};
                if (String(p.id) === container.dataset.marker) {
                    highlighted = layer;
                }
                if (p.popupHtml) {
                    layer.bindPopup(p.popupHtml, {
                        maxWidth: 420
                    });
                }
            },
        }).addTo(map);



        if (highlighted) {
            highlighted.getElement()?.classList.add("map-marker--highlighted");
            if (container.dataset.popup === "open") {
                highlighted.openPopup();
            }
        }
    }).catch(function(err) {
        console.error("Map init error:", err);
        // The message comes from the server, in the language of the page.
        container.textContent = container.dataset.error || "";
    });
}

function mapBoot() {
    let nodes = document.querySelectorAll('div.map-embed[data-map]');
    for (let node of nodes) {
        initMap(node);
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mapBoot);
} else {
    mapBoot();
}
// Also callable from the admin editor, after the server preview has rendered embedded maps.
globalThis.mapBoot = mapBoot;
