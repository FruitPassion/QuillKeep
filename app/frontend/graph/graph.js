// The connection graph, around a page (data-graph="local") or for the whole wiki ("global").
// The server sends only what the visitor may read; the filters work on that, without asking again.
import Graph from 'graphology';
import forceAtlas2 from 'graphology-layout-forceatlas2';
import Sigma from 'sigma';
import {extremityArrow, layerFill, layerPlain} from 'sigma/rendering';
import {layerBorder} from '@sigma/node-border';

// The family of each relation type (the server offers one checkbox per family).
const FAMILIES = {
    link: 'link',
    parent: 'family',
    child: 'family',
    member: 'hierarchy',
    belongs: 'hierarchy',
    ally: 'alliance',
    enemy: 'rivalry',
    related: 'other',
};
// When two pages are connected in several ways, the line takes the colour of the first of these.
const PRIORITY = ['rivalry', 'alliance', 'family', 'hierarchy', 'other', 'link'];
const FAMILY_COLOURS = {
    rivalry: '#dc2626',
    alliance: '#16a34a',
    family: '#d97706',
    hierarchy: '#7c3aed',
    other: '#0891b2',
};
const TYPE_COLOURS = {
    person: '#2563eb',
    place: '#16a34a',
    item: '#d97706',
    org: '#7c3aed',
    event: '#db2777',
    creature: '#b45309',
    faction: '#9333ea',
    power: '#0891b2',
    tech: '#64748b',
    generic: '#6b7280',
};
const GHOST_COLOUR = '#dc2626';
// Relations that read one way, from the page that declares them: drawn with an arrow.
const DIRECTED = new Set(['parent', 'child', 'member', 'belongs']);

// WebGL takes plain colours, the themes may be written any way CSS allows: let a canvas say.
function cssColour(variable, fallback) {
    const probe = document.createElement('span');
    probe.style.color = `var(${variable}, ${fallback})`;
    document.body.append(probe);
    const computed = getComputedStyle(probe).color;
    probe.remove();
    const context = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
    context.fillStyle = computed;
    context.fillRect(0, 0, 1, 1);
    const [r, g, b] = context.getImageData(0, 0, 1, 1).data;
    return '#' + [r, g, b].map((value) => value.toString(16).padStart(2, '0')).join('');
}

function themeColours() {
    return {
        background: cssColour('--bg', '#ffffff'),
        text: cssColour('--text', '#111827'),
        line: cssColour('--neutral-300', '#d1d5db'),
    };
}

// The drawing is computed at once, from the same starting points in the same order: a wiki that
// did not change looks the same at every visit, and nothing moves under the reader's eyes.
function place(graph) {
    const golden = Math.PI * (3 - Math.sqrt(5));
    graph.nodes().forEach((node, index) => {
        const radius = 10 * Math.sqrt(index + 1);
        graph.setNodeAttribute(node, 'x', radius * Math.cos(index * golden));
        graph.setNodeAttribute(node, 'y', radius * Math.sin(index * golden));
    });
    if (graph.order < 3) return;
    forceAtlas2.assign(graph, {
        iterations: graph.order <= 100 ? 500 : graph.order <= 500 ? 300 : graph.order <= 1500 ? 120 : 60,
        settings: {...forceAtlas2.inferSettings(graph), barnesHutOptimize: graph.order > 300},
    });
}

// The nodes and lines left by the filters.
function select(data, filters) {
    let edges = data.edges.filter((edge) => filters.families.has(FAMILIES[edge.kind]));
    let nodes = data.nodes.filter((node) => {
        if (node.ghost) return filters.ghosts;
        return (!filters.type || node.type === filters.type)
            && (!filters.folder || node.folder === filters.folder)
            && (!filters.tag || node.tags.includes(filters.tag));
    });
    let ids = new Set(nodes.map((node) => node.id));
    edges = edges.filter((edge) => ids.has(edge.source) && ids.has(edge.target));

    if (filters.from !== null || filters.to !== null) {
        const from = filters.from ?? -Infinity;
        const to = filters.to ?? Infinity;
        const dated = new Set(
            nodes.filter((node) => (node.years ?? []).some(([start, end]) => start <= to && end >= from))
                .map((node) => node.id),
        );
        edges = edges.filter((edge) => dated.has(edge.source) || dated.has(edge.target));
        const kept = new Set(dated);
        for (const edge of edges) kept.add(edge.source).add(edge.target);
        nodes = nodes.filter((node) => kept.has(node.id));
        ids = kept;
    }

    // A missing page nobody shown names is noise; and when some kinds of connection are hidden,
    // so is a page left with none.
    const connected = new Set(edges.flatMap((edge) => [edge.source, edge.target]));
    const everyFamily = filters.families.size === new Set(Object.values(FAMILIES)).size;
    nodes = nodes.filter((node) => connected.has(node.id) || (!node.ghost && everyFamily));
    return {nodes, edges};
}

function labelOf(node) {
    return node.context ? `${node.title} (${node.context})` : node.title;
}

function build(data, filters, colours) {
    const {nodes, edges} = select(data, filters);
    const graph = new Graph({type: 'undirected'});
    for (const node of nodes) {
        const centre = node.id === data.center;
        graph.addNode(node.id, {
            label: labelOf(node),
            ghost: Boolean(node.ghost),
            colour: node.ghost ? colours.background : TYPE_COLOURS[node.type] ?? TYPE_COLOURS.generic,
            borderColor: centre ? colours.text : GHOST_COLOUR,
            borderSize: node.ghost ? 0.35 : centre ? 0.25 : 0,
            centre,
        });
    }
    const order = (edge) => `${edge.source} ${edge.target} ${edge.kind}`;
    for (const edge of [...edges].sort((a, b) => order(a).localeCompare(order(b)))) {
        const family = FAMILIES[edge.kind];
        const relation = edge.kind === 'link' ? null : data.relations[edge.kind];
        let key = graph.edge(edge.source, edge.target);
        const known = key ? graph.getEdgeAttributes(key) : {names: []};
        const names = relation && !known.names.includes(relation) ? [...known.names, relation] : known.names;
        // The strongest family gives the line its colour, and its direction.
        if (known.family && PRIORITY.indexOf(known.family) <= PRIORITY.indexOf(family)) {
            graph.mergeEdgeAttributes(key, {names, label: names.join(' · ')});
            continue;
        }
        if (key) graph.dropEdge(key);
        key = graph.addEdge(edge.source, edge.target, {
            family,
            names,
            label: names.join(' · '),
            directed: DIRECTED.has(edge.kind),
            colour: FAMILY_COLOURS[family] ?? colours.line,
            width: family === 'link' ? 1 : 2,
        });
    }
    graph.forEachNode((node) => {
        const size = 5 + Math.min(9, Math.sqrt(graph.degree(node)) * 1.8);
        graph.setNodeAttribute(node, 'size', node === data.center ? size + 4 : size);
    });
    place(graph);
    return graph;
}

function sigmaOptions(colours, hints) {
    return {
        primitives: {
            nodes: {
                // What the ring reads on each node: sigma passes on only what is declared.
                variables: {
                    borderColor: {type: 'color', default: GHOST_COLOUR},
                    borderSize: {type: 'number', default: 0},
                },
                // A disc, and over it the ring of the unwritten pages (a ring of size zero draws
                // nothing at all, which is why the disc is a layer of its own).
                layers: [
                    layerFill(),
                    layerBorder({
                        borders: [
                            {size: {attribute: 'borderSize', default: 0}, color: {attribute: 'borderColor'}},
                            {color: 'transparent', fill: true},
                        ],
                    }),
                ],
            },
            edges: {
                extremities: [extremityArrow()],
                layers: [layerPlain()],
            },
        },
        styles: styles(colours),
        settings: {
            labelRenderedSizeThreshold: 4,
            // Fewer names at once than by default: close ones no longer overlap.
            labelDensity: 0.8,
            labelGridCellSize: 130,
            renderEdgeLabels: true,
            // Room for the tools above the drawing.
            stagePadding: 60,
            enableNodeDrag: true,
            allowInvalidContainer: true,
            // Sizes are in pixels: a graph of three pages does not get lines as thick as a finger.
            itemSizesReference: 'screen',
            ...hints,
        },
    };
}

// Everything fades but the page under the pointer (or chosen), its neighbours and their lines.
const faded = (attributes, state, graphState) => graphState.hasHighlighted && !state.isHighlighted;

function styles(colours) {
    return {
        nodes: {
            x: {attribute: 'x'},
            y: {attribute: 'y'},
            size: {attribute: 'size', defaultValue: 6},
            color: {attribute: 'colour', defaultValue: '#6b7280'},
            opacity: (attributes, state, graphState) => (faded(attributes, state, graphState) ? 0.15 : 1),
            label: {attribute: 'label'},
            labelColor: colours.text,
            // The name of the page one is on is always shown: above its point, so that it does not
            // run over the points beside it.
            labelPosition: (attributes) => (attributes.centre ? 'above' : 'right'),
            labelVisibility: (attributes, state, graphState) => {
                if (state.isHovered || state.isHighlighted) return 'visible';
                if (faded(attributes, state, graphState)) return 'hidden';
                return attributes.centre ? 'visible' : 'auto';
            },
            backdropVisibility: {whenState: 'isHovered', then: 'visible', else: 'hidden'},
            backdropColor: colours.background,
            backdropPadding: 4,
        },
        edges: {
            color: {attribute: 'colour', defaultValue: colours.line},
            size: {attribute: 'width', defaultValue: 1},
            opacity: (attributes, state, graphState) => (faded(attributes, state, graphState) ? 0.1 : 1),
            head: (attributes, state) => (state.isHighlighted && attributes.directed ? 'arrow' : 'none'),
            label: {attribute: 'label'},
            labelColor: colours.text,
            labelSize: 12,
            labelBackgroundColor: colours.background,
            labelVisibility: (attributes, state) => (state.isHighlighted ? 'visible' : 'hidden'),
        },
    };
}

// The same connections in words: what a screen reader or a keyboard can go through.
function renderList(list, data, selected) {
    const nodes = new Map(selected.nodes.map((node) => [node.id, node]));
    const connections = new Map(selected.nodes.map((node) => [node.id, new Map()]));
    for (const {source, target, kind} of selected.edges) {
        const family = FAMILIES[kind];
        for (const [from, to] of [[source, target], [target, source]]) {
            const families = connections.get(from);
            if (!families.has(family)) families.set(family, new Set());
            families.get(family).add(labelOf(nodes.get(to)));
        }
    }
    const items = document.createElement('ul');
    const byName = (a, b) => labelOf(a).localeCompare(labelOf(b));
    for (const node of [...selected.nodes].sort(byName)) {
        const item = document.createElement('li');
        const name = document.createElement(node.ghost ? 'strong' : 'a');
        name.textContent = labelOf(node);
        if (!node.ghost) name.href = node.url;
        item.append(name);
        if (node.ghost) item.append(` (${list.dataset.unwritten})`);
        for (const family of PRIORITY) {
            const names = connections.get(node.id).get(family);
            if (!names) continue;
            const line = document.createElement('p');
            const sorted = [...names].sort((a, b) => a.localeCompare(b)).join(', ');
            // The punctuation is the language's: French puts a space before the colon.
            line.textContent = list.dataset.line.replace('{family}', data.families[family]).replace('{names}', sorted);
            item.append(line);
        }
        items.append(item);
    }
    list.replaceChildren(items);
}

// What the colours of the points stand for, for what is drawn.
function renderLegend(legend, data, nodes) {
    const entry = (label, dot, ring) => {
        const item = document.createElement('li');
        item.textContent = label;
        if (dot) item.style.setProperty('--dot', dot);
        if (ring) item.style.setProperty('--ring-colour', ring);
        return item;
    };
    const types = [...new Set(nodes.filter((node) => !node.ghost).map((node) => node.type))];
    const entries = types.filter((type) => data.types[type])
        .map((type) => entry(data.types[type], TYPE_COLOURS[type] ?? TYPE_COLOURS.generic))
        .sort((a, b) => a.textContent.localeCompare(b.textContent));
    // Pages of no particular type, drawn in grey.
    if (nodes.some((node) => !node.ghost && !data.types[node.type])) {
        entries.push(entry(legend.dataset.other, TYPE_COLOURS.generic));
    }
    if (nodes.some((node) => node.ghost)) entries.push(entry(legend.dataset.unwritten, null, GHOST_COLOUR));
    if (nodes.some((node) => node.id === data.center)) {
        entries.push(entry(legend.dataset.centre, 'var(--neutral-300)', 'var(--text)'));
    }
    legend.replaceChildren(...entries);
}

// The button over the drawing: the whole screen for the graph, and back. Where the browser cannot
// do that for an element, the graph covers the page instead.
function fullScreen(section, resized) {
    const frame = section.querySelector('[data-graph-frame]');
    const button = frame.querySelector('[data-graph-fullscreen]');
    const native = Boolean(document.fullscreenEnabled && frame.requestFullscreen);
    const isFull = () => document.fullscreenElement === frame || frame.classList.contains('graph-frame--expanded');

    const show = () => {
        const full = isFull();
        const label = full ? button.dataset.leave : button.dataset.enter;
        button.title = label;
        button.setAttribute('aria-label', label);
        button.querySelector('i').className = `fa-solid ${full ? 'fa-compress' : 'fa-expand'}`;
        // Once the browser has given the frame its new size.
        requestAnimationFrame(resized);
    };
    const expand = (full) => {
        frame.classList.toggle('graph-frame--expanded', full);
        document.body.style.overflow = full ? 'hidden' : '';
        show();
    };

    button.addEventListener('click', () => {
        if (!native) expand(!isFull());
        else if (isFull()) document.exitFullscreen();
        else frame.requestFullscreen().catch(() => expand(true));
    });
    document.addEventListener('fullscreenchange', show);
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && frame.classList.contains('graph-frame--expanded')) expand(false);
    });
}

export async function mount(section) {
    const frame = section.querySelector('[data-graph-frame]');
    const canvas = section.querySelector('[data-graph-canvas]');
    const list = section.querySelector('[data-graph-list]');
    const status = section.querySelector('[data-graph-status]');
    const panel = section.querySelector('[data-graph-panel]');
    const legend = section.querySelector('[data-graph-legend]');
    const truncated = section.querySelector('[data-graph-truncated]');
    const search = section.querySelector('[data-graph-search]');
    const titles = section.querySelector('[data-graph-titles]');
    const listButton = section.querySelector('[data-graph-action="list"]');
    const form = section.querySelector('[data-graph-filters]');
    // Only the page of the whole wiki keeps its filters in the address.
    const shared = section.dataset.graph === 'global';

    let data = null;
    let graph = null;
    let renderer = null;
    let shown = null; // the node whose panel is open
    let pinned = null; // the node chosen by a click or a search: it stays highlighted
    let asList = false;

    const say = (text) => {
        status.textContent = text;
        status.hidden = !text;
    };
    const failed = status.dataset.error;
    const isFull = () => document.fullscreenElement === frame || frame.classList.contains('graph-frame--expanded');
    // In the page, the wheel and one finger scroll it; in full screen they move the graph.
    const gestures = () => (isFull() ? 'graph' : 'shared');

    function filters() {
        const value = (name) => form?.elements[name]?.value ?? '';
        const year = (name) => (value(name) === '' ? null : Number(value(name)));
        return {
            families: new Set(
                form
                    ? [...form.querySelectorAll('input[name="kind"]:checked')].map((box) => box.value)
                    : Object.values(FAMILIES),
            ),
            ghosts: form ? form.elements.ghosts.checked : true,
            type: value('type'),
            folder: value('folder'),
            tag: value('tag'),
            from: year('from'),
            to: year('to'),
        };
    }

    function highlight(node) {
        if (!renderer) return;
        const nodes = new Set(node === null ? [] : [node, ...graph.neighbors(node)]);
        const edges = new Set(node === null ? [] : graph.edges(node));
        renderer.setNodesState(graph.filterNodes((key) => !nodes.has(key)), {isHighlighted: false});
        renderer.setEdgesState(graph.filterEdges((key) => !edges.has(key)), {isHighlighted: false});
        renderer.setNodesState([...nodes], {isHighlighted: true});
        renderer.setEdgesState([...edges], {isHighlighted: true});
    }

    function release() {
        panel.hidden = true;
        search.value = '';
        pinned = null;
        highlight(null);
    }

    function choose(node) {
        pinned = node;
        highlight(node);
        open(node);
    }

    function draw() {
        panel.hidden = true;
        pinned = null;
        renderer?.kill();
        renderer = null;
        canvas.replaceChildren();
        list.replaceChildren();
        canvas.hidden = asList;
        list.hidden = !asList;
        search.hidden = asList;
        section.querySelectorAll('[data-graph-action^="zoom"], [data-graph-action="recentre"]').forEach((button) => {
            button.hidden = asList;
        });

        const selected = select(data, filters());
        say(selected.nodes.length ? '' : status.dataset.empty);
        renderLegend(legend, data, selected.nodes);
        legend.hidden = asList;
        titles.replaceChildren(...selected.nodes.map((node) => new Option(labelOf(node))));
        canvas.setAttribute('aria-label', canvas.dataset.summary
            .replace('{pages}', selected.nodes.length)
            .replace('{connections}', new Set(selected.edges.map((e) => [e.source, e.target].sort().join())).size));
        if (asList) {
            renderList(list, data, selected);
            return;
        }
        if (!selected.nodes.length) return;

        const colours = themeColours();
        graph = build(data, filters(), colours);
        renderer = new Sigma(graph, canvas, sigmaOptions(colours, {
            gestureTarget: gestures(),
            sharedGestureWheelMessage: frame.dataset.hintWheel,
            sharedGestureAppleWheelMessage: frame.dataset.hintApple,
            sharedGestureTouchMessage: frame.dataset.hintTouch,
        }));
        renderer.on('clickNode', ({node}) => choose(node));
        renderer.on('enterNode', ({node}) => highlight(node));
        renderer.on('leaveNode', () => highlight(pinned));
        renderer.on('clickStage', release);
    }

    async function open(id) {
        const node = data.nodes.find((candidate) => candidate.id === id);
        const find = (name) => panel.querySelector(`[data-panel-${name}]`);
        shown = id;
        panel.hidden = false;
        find('title').textContent = labelOf(node);
        find('thumb').hidden = true;
        find('text').innerHTML = '';
        find('ghost').hidden = !node.ghost;
        find('open').hidden = Boolean(node.ghost);
        find('create').hidden = !(node.ghost && node.url);
        if (node.url) find(node.ghost ? 'create' : 'open').href = node.url;
        if (node.ghost) return;
        // The same preview as on a link: rendered by the server, GM notes left out for players.
        const response = await fetch(`/api/page/preview/${id}/?lang=${section.dataset.lang}`);
        if (!response.ok || shown !== id) return;
        const preview = await response.json();
        find('text').innerHTML = preview.content_html;
        if (preview.thumb_url) {
            find('thumb').src = preview.thumb_url;
            find('thumb').hidden = false;
        }
    }

    // The page typed or picked in the search field: bring it to the middle and open it.
    function found() {
        const wanted = search.value.trim().toLocaleLowerCase();
        const node = wanted && graph?.findNode((key, attributes) => attributes.label.toLocaleLowerCase() === wanted);
        if (!node || !renderer) return;
        const {x, y} = renderer.getNodeDisplayData(node);
        renderer.getCamera().animate({x, y, ratio: 0.5}, {duration: 400});
        search.blur();
        choose(node);
    }

    // The choices of the lists are those of what was received: nothing that filters to nothing.
    function fill() {
        for (const [name, choices] of [['type', data.types], ['folder', data.folders], ['tag', data.tags]]) {
            const select = form.elements[name];
            const sorted = Object.entries(choices).sort((a, b) => a[1].localeCompare(b[1]));
            for (const [value, label] of sorted) select.add(new Option(label, value));
            form.querySelector(`[data-filter="${name}"]`).hidden = !sorted.length;
        }
    }

    function readAddress() {
        const params = new URLSearchParams(location.search);
        if (params.has('kind')) {
            const kinds = params.get('kind').split(',');
            form.querySelectorAll('input[name="kind"]').forEach((box) => {
                box.checked = kinds.includes(box.value);
            });
        }
        form.elements.ghosts.checked = params.get('ghosts') !== '0';
        for (const name of ['type', 'folder', 'tag']) {
            const select = form.elements[name];
            const value = params.get(name);
            if ([...select.options].some((option) => option.value === value)) select.value = value;
        }
        // A number field takes nothing but a number; without the calendar there is no field.
        for (const name of ['from', 'to']) {
            if (form.elements[name]) form.elements[name].value = params.get(name) ?? '';
        }
        asList = params.get('view') === 'list';
    }

    function writeAddress() {
        const params = new URLSearchParams();
        const boxes = [...form.querySelectorAll('input[name="kind"]')];
        const kinds = boxes.filter((box) => box.checked).map((box) => box.value);
        if (kinds.length < boxes.length) params.set('kind', kinds.join(','));
        if (!form.elements.ghosts.checked) params.set('ghosts', '0');
        for (const name of ['type', 'folder', 'tag', 'from', 'to']) {
            const value = form.elements[name]?.value;
            if (value) params.set(name, value);
        }
        if (asList) params.set('view', 'list');
        const query = params.toString();
        history.replaceState(history.state, '', query ? `?${query}` : location.pathname);
    }

    function changed() {
        if (form) writeAddress();
        if (data) draw();
    }

    function showList(wanted) {
        asList = wanted;
        listButton.setAttribute('aria-pressed', String(asList));
    }

    async function load(url) {
        try {
            const response = await fetch(url);
            if (!response.ok) throw new Error(String(response.status));
            data = await response.json();
            if (truncated) truncated.hidden = !data.truncated;
            if (form && !form.dataset.filled) {
                fill();
                if (shared) readAddress();
                showList(asList);
                form.dataset.filled = 'true';
            }
            draw();
        } catch (error) {
            console.error(error);
            say(failed);
        }
    }

    fullScreen(section, () => {
        renderer?.setSetting('gestureTarget', gestures());
        renderer?.resize();
        renderer?.refresh();
        renderer?.getCamera().reset();
    });
    const actions = {
        'zoom-in': () => renderer?.getCamera().zoomIn(),
        'zoom-out': () => renderer?.getCamera().zoomOut(),
        recentre: () => {
            release();
            renderer?.getCamera().reset();
        },
        list: () => {
            showList(!asList);
            changed();
        },
    };
    section.querySelectorAll('[data-graph-action]').forEach((button) => {
        button.addEventListener('click', () => actions[button.dataset.graphAction]());
    });
    search.addEventListener('change', found);
    search.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') found();
    });
    panel.querySelector('[data-panel-close]').addEventListener('click', release);
    form?.addEventListener('submit', (event) => event.preventDefault());
    form?.addEventListener('change', (event) => {
        if (event.target.name === 'era') {
            const option = event.target.selectedOptions[0];
            form.elements.from.value = option.dataset.from ?? '';
            form.elements.to.value = option.dataset.to ?? '';
        }
        changed();
    });
    // The fields are emptied after the event, not before.
    form?.addEventListener('reset', () => setTimeout(changed));
    section.querySelectorAll('input[name="graph-depth"]').forEach((radio) => {
        radio.addEventListener('change', () => load(`${section.dataset.url}&depth=${radio.value}`));
    });
    // Light or dark: the colours are read from the page, so read them again.
    new MutationObserver(() => {
        if (!renderer) return;
        const colours = themeColours();
        graph.forEachNode((node, attributes) => {
            if (attributes.ghost) graph.setNodeAttribute(node, 'colour', colours.background);
            if (attributes.centre) graph.setNodeAttribute(node, 'borderColor', colours.text);
        });
        graph.forEachEdge((edge, attributes) => {
            if (attributes.family === 'link') graph.setEdgeAttribute(edge, 'colour', colours.line);
        });
        renderer.setStyles(styles(colours));
    }).observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});

    await load(section.dataset.url);
}
