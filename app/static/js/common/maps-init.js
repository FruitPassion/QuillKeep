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
        mapEl.style.height = container.style.height || "480px";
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
        map.fitBounds(bounds);

        let z = zoomOverride !== null ? zoomOverride : cfg.default_zoom;
        if (typeof z === "number") {
            map.setZoom(z);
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

        L.geoJSON(geo, {
            pointToLayer: function(feature, latlng) {
                let coords = feature.geometry.coordinates;
                let pt = L.latLng(coords[1], coords[0]);

                const iconData = feature?.properties?.icon;
                const iconName = iconData?.name;
                const icon = iconName ? iconsDict[iconName] : null;

                const markerOptions = {};
                if (icon) {
                    markerOptions.icon = icon;
                }

                return L.marker(pt, markerOptions);
            },

            onEachFeature: function(feature, layer) {
                let p = feature.properties || {};
                if (p.popupHtml) {
                    layer.bindPopup(p.popupHtml, {
                        maxWidth: 420
                    });
                }
            },
        }).addTo(map);



        // Optional: recentre when data-center-x/y are given
        let cx = container.dataset.centerX,
            cy = container.dataset.centerY;
        if (cx && cy) {
            map.setView([parseFloat(cy), parseFloat(cx)], map.getZoom());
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
