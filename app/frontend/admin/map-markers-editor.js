// Map editor of the Map admin: a Leaflet view of the map image, kept in sync with the x / y / title
// fields of the marker inlines (existing and dynamically added ones).
import L from "leaflet";

export function initMapEditor() {
    const container = document.getElementById("map-editor");
    if (!container || container.dataset.ready) return;

    const imageUrl = container.dataset.imageUrl;
    const width = Number.parseFloat(container.dataset.width);
    const height = Number.parseFloat(container.dataset.height);
    const minZoom = Number.parseInt(container.dataset.minZoom, 10);
    const maxZoom = Number.parseInt(container.dataset.maxZoom, 10);
    const defaultZoom = Number.parseInt(container.dataset.defaultZoom, 10);
    if (!imageUrl || !width || !height) return;
    container.dataset.ready = "1";

    // CRS.Simple = "pixel" coordinates
    const map = L.map(container, { crs: L.CRS.Simple, minZoom, maxZoom, zoomSnap: 0.5 });
    const bounds = [
        [0, 0],
        [height, width],
    ];
    L.imageOverlay(imageUrl, bounds).addTo(map);
    map.fitBounds(bounds);
    map.setZoom(defaultZoom);

    const markersByPrefix = {};
    const initialised = new WeakSet();
    let activePrefix = null;

    // "mapmarker_set-0-x" -> "mapmarker_set-0"
    const prefixOf = (inputName) => inputName.replace(/-(x|y|title|page|url|description|icon)$/, "");

    function createOrUpdateMarker(prefix, xInput, yInput, titleInput) {
        const x = Number.parseFloat(xInput.value);
        const y = Number.parseFloat(yInput.value);

        if (Number.isNaN(x) || Number.isNaN(y)) {
            if (markersByPrefix[prefix]) {
                map.removeLayer(markersByPrefix[prefix]);
                delete markersByPrefix[prefix];
            }
            return;
        }

        const latlng = L.latLng(y, x);
        let marker = markersByPrefix[prefix];
        if (marker) {
            marker.setLatLng(latlng);
        } else {
            marker = L.marker(latlng, { draggable: true }).addTo(map);
            marker.on("dragend", (e) => {
                const pos = e.target.getLatLng();
                xInput.value = pos.lng.toFixed(0);
                yInput.value = pos.lat.toFixed(0);
            });
            markersByPrefix[prefix] = marker;
        }

        const title = titleInput ? titleInput.value || "" : "";
        if (title) marker.bindTooltip(title, { permanent: false });
    }

    function initRow(xInput) {
        if (initialised.has(xInput)) return;
        // The inputs of a marker share the formset prefix ("markers-0-x", "markers-0-y", ...): no
        // dependency on the markup of the inline (tabular, stacked, Unfold's...).
        const prefix = prefixOf(xInput.name);
        const yInput = document.querySelector(`input[name='${prefix}-y']`);
        const titleInput = document.querySelector(`input[name='${prefix}-title']`);
        if (!yInput) return;
        initialised.add(xInput);

        for (const el of [xInput, yInput, titleInput]) {
            if (!el) continue;
            el.addEventListener("focus", () => {
                activePrefix = prefix;
            });
            el.addEventListener("input", () => createOrUpdateMarker(prefix, xInput, yInput, titleInput));
        }
        createOrUpdateMarker(prefix, xInput, yInput, titleInput);
    }

    function scanRows() {
        document.querySelectorAll("input[name$='-x']").forEach((xInput) => {
            // Skip the inline template (__prefix__): it is cloned when a row is added.
            if (!xInput.name.includes("__prefix__") && !xInput.closest(".empty-form")) initRow(xInput);
        });
    }

    scanRows();
    // Fired by Django / Unfold when an inline row is added.
    document.addEventListener("formset:added", scanRows);

    // A click on the map moves the marker of the row being edited.
    map.on("click", (e) => {
        if (!activePrefix) return;
        const xInput = document.querySelector(`input[name='${activePrefix}-x']`);
        const yInput = document.querySelector(`input[name='${activePrefix}-y']`);
        const titleInput = document.querySelector(`input[name='${activePrefix}-title']`);
        if (!xInput || !yInput) return;

        xInput.value = e.latlng.lng.toFixed(0);
        yInput.value = e.latlng.lat.toFixed(0);
        createOrUpdateMarker(activePrefix, xInput, yInput, titleInput);
    });
}
