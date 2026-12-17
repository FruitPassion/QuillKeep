// The timeline of the calendar (data-timeline): eras as bands, events, lives and sessions along
// the days of the calendar, zoomable from centuries to days and scrollable.
// The server sends only what the visitor may read; the filters work on that, without asking again.
//
// A date is a whole number of days (the ordinal of the calendar, day 0 being the first day of year
// 0), so no date library is needed: the months and the years are those of an invented calendar.
import {TYPE_COLOURS} from '../common/page-types.js';

const ERA_ROW = 22;
const TICK_ROW = 28;
const AXIS = ERA_ROW + TICK_ROW;
const ROW = 30;
const LANE_PAD = 10;
const MIN_PLOT_HEIGHT = 240;
const BAR = 20;
const DOT = 12;
// Points that would not leave room for each other's name are drawn as one numbered mark: the
// radius (in pixels) within which they merge grows until a lane fits in MAX_ROWS rows.
const CLUSTER_RADII = [14, 40, 90, 180, 400];
const MAX_ROWS = 8;
const CLUSTER_WIDTH = 26;
const SESSION_COLOUR = '#0d9488';
const NO_PAGE_COLOUR = '#6b7280';
// Years between two marks of the axis, when a year is narrower than a month label.
const YEAR_STEPS = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000];
const LANES = ['event', 'life', 'session'];

const text = (tag, className, content, style) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (content !== undefined) element.textContent = content;
    if (style) element.style.cssText = style;
    return element;
};

const yearName = (year) => (year < 0 ? `\u2212${-year}` : `${year}`);

export function mount(section) {
    const data = JSON.parse(document.getElementById('timeline-data').textContent);
    const plot = section.querySelector('[data-timeline-plot]');
    const gutter = section.querySelector('[data-timeline-gutter]');
    const status = section.querySelector('[data-timeline-status]');
    const form = section.querySelector('[data-timeline-filters]');
    const legend = section.querySelector('[data-timeline-legend]');
    const words = section.dataset;

    const months = data.calendar.months;
    const monthStarts = [];
    let yearLength = 0;
    for (const month of months) {
        monthStarts.push(yearLength);
        yearLength += month.length;
    }
    yearLength = Math.max(1, yearLength);

    // The part of the calendar that holds something: from the first date to the last, with a margin.
    let low = Infinity;
    let high = -Infinity;
    const widen = (from, to) => {
        low = Math.min(low, from);
        high = Math.max(high, to);
    };
    for (const entry of data.entries) widen(entry.start, (entry.end ?? entry.start) + 1);
    for (const era of data.eras) {
        if (era.start !== null) widen(era.start, era.start + 1);
        if (era.end !== null) widen(era.end, era.end + 1);
    }
    if (!Number.isFinite(low)) {
        low = 0;
        high = yearLength * 10;
    }
    if (high - low < yearLength) high = low + yearLength;
    const margin = (high - low) * 0.04;
    low -= margin;
    high += margin;

    const view = {origin: low, scale: 1};
    let width = 0;
    let fitted = true;
    let opening = true; // the first view is chosen once the width is known, unless the address has one
    // Long empty stretches (an age before the first lantern) must not shrink the part where
    // things happen: the first view starts where the first tenth of the entries is.
    const starts = data.entries.map((entry) => entry.start).sort((a, b) => a - b);
    const dense = starts.length >= 10 ? starts[Math.floor(starts.length / 10)] : low;
    const focus = high - dense < (high - low) * 0.5 ? dense - (high - dense) * 0.04 : null;
    let layout = null; // {key, lanes} of the entries as packed at the last scale

    const dateOf = (ordinal) => {
        const year = Math.floor(ordinal / yearLength);
        const dayOfYear = ordinal - year * yearLength;
        let month = months.length - 1;
        while (month > 0 && monthStarts[month] > dayOfYear) month -= 1;
        return {year, month, day: dayOfYear - (monthStarts[month] ?? 0) + 1};
    };

    const limits = () => ({
        // Everything in view at once, down to a month over the whole width.
        min: (width / (high - low)) * 0.6,
        max: Math.max(width / (yearLength / Math.max(1, months.length)), 0.5),
    });
    const fit = () => {
        view.scale = width / (high - low);
        view.origin = low;
        fitted = true;
    };
    const home = () => {
        if (focus === null) return fit();
        view.scale = width / (high - focus);
        view.origin = focus;
        fitted = false;
    };
    const clamp = () => {
        const {min, max} = limits();
        view.scale = Math.min(max, Math.max(min, view.scale));
        const visible = width / view.scale;
        view.origin = Math.min(high - visible * 0.5, Math.max(low - visible * 0.5, view.origin));
    };
    const zoomAt = (factor, x) => {
        const before = view.scale;
        view.scale *= factor;
        clamp();
        // The date under the pointer stays under it.
        view.origin += x / before - x / view.scale;
        clamp();
        fitted = false;
        draw();
    };
    // Shows a stretch of days over the middle of the plot.
    const zoomTo = (from, to) => {
        view.scale = (width * 0.4) / Math.max(to - from, 1);
        clamp();
        view.origin = (from + to) / 2 - width / view.scale / 2;
        clamp();
        fitted = false;
        draw();
    };
    const panBy = (pixels) => {
        view.origin += pixels / view.scale;
        clamp();
        fitted = false;
        draw();
    };

    // ---------------------------------------------------------------- filters
    const fillSelect = (select, values) => {
        if (!select) return;
        const entries = Object.entries(values);
        select.closest('[data-filter]').hidden = entries.length === 0;
        for (const [value, label] of entries.sort((a, b) => a[1].localeCompare(b[1]))) {
            select.append(new Option(label, value));
        }
    };
    if (form) {
        fillSelect(form.elements.type, data.filters.types);
        fillSelect(form.elements.tag, data.filters.tags);
        fillSelect(form.elements.campaign, data.filters.campaigns);
    }
    const chosen = () => ({
        type: form?.elements.type?.value ?? '',
        tag: Number(form?.elements.tag?.value || 0),
        campaign: Number(form?.elements.campaign?.value || 0),
    });
    const selected = () => {
        const {type, tag, campaign} = chosen();
        return data.entries.filter(
            (entry) =>
                (!type || entry.type === type) &&
                (!tag || entry.tags.includes(tag)) &&
                (!campaign || entry.campaign === campaign),
        );
    };

    // ---------------------------------------------------------------- the entries, packed in rows
    const colourOf = (entry) => {
        if (entry.lane === 'session') return SESSION_COLOUR;
        return entry.type ? TYPE_COLOURS[entry.type] ?? TYPE_COLOURS.generic : NO_PAGE_COLOUR;
    };

    // Rows are chosen in world coordinates (pixels from day 0): panning does not move an entry
    // from a row to another, only zooming does. Every entry shows its name, or is part of a numbered
    // mark: points close together merge (the more so as a row would otherwise be needed for each),
    // and zooming splits them again. Bars (stretches of time, lives) are never merged.
    const rowsOf = (items) => {
        items.sort((a, b) => a.left - b.left || b.reach - a.reach);
        const rows = [];
        for (const item of items) {
            let row = rows.findIndex((end) => end + 4 <= item.left);
            if (row === -1) row = rows.length;
            item.row = row;
            rows[row] = item.left + item.reach;
        }
        return rows.length;
    };

    const laneItems = (entries, radius, stuck) => {
        const items = [];
        const points = [];
        for (const entry of entries) {
            const left = entry.start * view.scale;
            const long = entry.end !== null && entry.end > entry.start;
            const labelWidth = Math.ceil(entry.title.length * 6.8) + 8;
            const barWidth = long ? Math.max(DOT, (entry.end + 1 - entry.start) * view.scale) : DOT;
            const inside = long && barWidth >= labelWidth + 12;
            const reach = inside ? barWidth : barWidth + 4 + labelWidth;
            const item = {entry, left, barWidth, long, inside, labelWidth, reach};
            (long ? items : points).push(item);
        }
        // Entries of the same day are never merged (nothing would separate them), nor at the
        // closest zoom.
        points.sort((a, b) => a.left - b.left);
        const groups = [];
        for (const point of points) {
            const group = groups.at(-1);
            if (group && point.left - group.at(-1).left <= radius) group.push(point);
            else groups.push([point]);
        }
        for (const group of groups) {
            const days = new Set(group.map((point) => point.entry.start));
            if (group.length === 1 || days.size === 1 || stuck) {
                items.push(...group);
            } else {
                const width = Math.max(CLUSTER_WIDTH, group.at(-1).left - group[0].left + DOT);
                items.push({members: group.map((point) => point.entry), left: group[0].left, barWidth: width, reach: width});
            }
        }
        return items;
    };

    const pack = (entries) => {
        const key = `${view.scale}|${JSON.stringify(chosen())}`;
        if (layout?.key === key) return layout.lanes;
        const stuck = view.scale >= limits().max * 0.999;
        const lanes = {};
        for (const lane of LANES) {
            const inLane = entries.filter((entry) => entry.lane === lane);
            if (!inLane.length) continue;
            let items;
            let rows;
            for (const radius of CLUSTER_RADII) {
                items = laneItems(inLane, radius, stuck);
                rows = rowsOf(items);
                if (rows <= MAX_ROWS || stuck) break;
            }
            lanes[lane] = {items, rows};
        }
        layout = {key, lanes};
        return lanes;
    };

    // ---------------------------------------------------------------- the axis
    const ticks = (first, last) => {
        const marks = [];
        const yearWidth = yearLength * view.scale;
        const firstYear = Math.floor(first / yearLength);
        const lastYear = Math.floor(last / yearLength);
        if (yearWidth >= 480) {
            const monthWidth = (yearLength / months.length) * view.scale;
            for (let year = firstYear; year <= lastYear; year += 1) {
                months.forEach((month, index) => {
                    const ordinal = year * yearLength + monthStarts[index];
                    if (ordinal < first - yearLength || ordinal > last) return;
                    const label = monthWidth >= 52 ? month.name : '';
                    marks.push({
                        ordinal,
                        major: index === 0,
                        label: index === 0 ? `${yearName(year)}${label ? ' \u00b7 ' + label : ''}` : label,
                    });
                });
            }
            const dayWidth = view.scale;
            if (dayWidth >= 30) {
                for (let ordinal = Math.floor(first); ordinal <= last; ordinal += 1) {
                    const date = dateOf(ordinal);
                    if (date.day === 1) continue;
                    marks.push({ordinal, major: false, minor: true, label: `${date.day}`});
                }
            }
            return marks;
        }
        const step = YEAR_STEPS.find((candidate) => candidate * yearWidth >= 90) ?? YEAR_STEPS.at(-1);
        for (let year = Math.floor(firstYear / step) * step; year <= lastYear; year += step) {
            marks.push({ordinal: year * yearLength, major: year % (step * 5) === 0, label: yearName(year)});
        }
        return marks;
    };

    // The server sends a plain hexadecimal colour or nothing; anything else is ignored here too.
const eraColour = (era) => (/^#[0-9a-f]{3,8}$/i.test(era.color) ? era.color : '#94a3b8');

    // ---------------------------------------------------------------- drawing
    let frame = 0;
    function draw() {
        if (!frame) frame = requestAnimationFrame(render);
    }

    function render() {
        frame = 0;
        width = plot.clientWidth;
        if (!width) return;
        if (opening) {
            opening = false;
            home();
        } else if (fitted) {
            fit();
        }
        clamp();
        const originPx = view.origin * view.scale;
        const first = view.origin;
        const last = view.origin + width / view.scale;
        const entries = selected();
        const lanes = pack(entries);

        const bands = document.createDocumentFragment();
        const axis = document.createDocumentFragment();
        const grid = document.createDocumentFragment();
        const body = document.createDocumentFragment();
        const titles = document.createDocumentFragment();

        // Eras: a tinted band behind everything, and its name on the axis.
        for (const era of data.eras) {
            const from = era.start === null ? 0 : era.start * view.scale - originPx;
            const to = era.end === null ? width : (era.end + 1) * view.scale - originPx;
            const left = Math.max(0, from);
            const right = Math.min(width, to);
            if (right <= left) continue;
            const colour = eraColour(era);
            const band = text('div', 'tl-band', undefined, `left:${left}px;width:${right - left}px`);
            band.style.setProperty('--era', colour);
            bands.append(band);
            const name = text('div', 'tl-era', era.name, `left:${left}px;width:${right - left}px`);
            name.style.setProperty('--era', colour);
            name.title = [era.name, era.abbrev].filter(Boolean).join(' \u00b7 ');
            axis.append(name);
        }

        // Marks of the axis, and a line through the lanes for the main ones.
        for (const mark of ticks(first, last)) {
            const x = mark.ordinal * view.scale - originPx;
            if (x < -80 || x > width + 80) continue;
            const className = `tl-tick${mark.major ? ' tl-tick--major' : ''}${mark.minor ? ' tl-tick--day' : ''}`;
            axis.append(text('div', className, mark.label, `left:${x}px`));
            if (!mark.minor) grid.append(text('div', `tl-grid${mark.major ? ' tl-grid--major' : ''}`, undefined, `left:${x}px`));
        }

        // Lanes: the title in the gutter, the entries in rows.
        let top = AXIS;
        for (const lane of LANES) {
            const packed = lanes[lane];
            if (!packed) continue;
            const height = LANE_PAD * 2 + packed.rows * ROW;
            titles.append(text('div', 'tl-lane-title', words[`lane${lane[0].toUpperCase()}${lane.slice(1)}`], `top:${top}px;height:${height}px`));
            body.append(text('div', 'tl-lane-rule', undefined, `top:${top}px`));
            for (const item of packed.items) {
                const x = item.left - originPx;
                if (x + item.reach + 8 < -40 || x > width + 40) continue;
                const y = top + LANE_PAD + item.row * ROW;
                body.append(item.members ? clusterElement(item, x, y) : itemElement(item, x, y));
            }
            top += height;
        }
        const total = Math.max(MIN_PLOT_HEIGHT, top);
        plot.style.height = gutter.style.height = `${total}px`;

        if (!entries.length) {
            body.append(text('p', 'tl-empty', data.entries.length ? words.emptyFiltered : words.empty));
        }
        plot.replaceChildren(bands, grid, text('div', 'tl-axis-rule', undefined, `top:${AXIS}px`), axis, body);
        gutter.replaceChildren(titles);
        if (clusterNote) clusterNote.hidden = !plot.querySelector('.tl-cluster');
        say(entries.length);
        remember();
    }

    function clusterElement(item, x, y) {
        const members = item.members;
        const button = text('button', 'tl-item tl-cluster', undefined, `left:${x}px;top:${y}px;width:${item.barWidth}px`);
        button.type = 'button';
        button.append(text('span', 'tl-cluster__count', `${members.length}`));
        if (item.barWidth > CLUSTER_WIDTH) button.append(text('span', 'tl-cluster__span', undefined, `width:${item.barWidth - CLUSTER_WIDTH}px`));
        const names = members.slice(0, 6).map((entry) => entry.title);
        if (members.length > names.length) names.push('\u2026');
        button.title = `${words.cluster.replace('{count}', members.length)}\n${names.join('\n')}`;
        button.setAttribute('aria-label', button.title.replace(/\n/g, ', '));
        const [from, to] = [members[0].start, members.at(-1).start];
        button.addEventListener('click', () => zoomTo(from, to));
        return button;
    }

    function itemElement(item, x, y) {
        const {entry} = item;
        const tag = entry.url ? 'a' : 'span';
        const element = text(tag, `tl-item tl-item--${entry.lane}${item.long ? ' tl-item--long' : ''}`);
        if (entry.url) element.href = entry.url;
        element.draggable = false; // a link would otherwise be dragged away instead of the timeline
        element.title = `${entry.title} \u2014 ${entry.when}`;
        element.setAttribute('aria-label', element.title);
        element.style.cssText = `left:${x}px;top:${y}px;width:${item.reach}px`;
        element.style.setProperty('--c', colourOf(entry));
        element.append(text('span', 'tl-bar', undefined, `width:${item.barWidth}px`));
        const label = text('span', 'tl-label', entry.title);
        if (item.inside) {
            // A long bar starts where it starts, or where the screen does, so its name stays readable.
            const shift = Math.min(Math.max(0, -x), Math.max(0, item.barWidth - item.labelWidth - 12));
            label.style.left = `${6 + shift}px`;
            label.classList.add('tl-label--inside');
        } else {
            label.style.left = `${item.barWidth + 4}px`;
        }
        element.append(label);
        return element;
    }

    let clusterNote = null; // the line of the legend that explains the numbered marks
    let said = null;
    function say(count) {
        if (count === said) return;
        said = count;
        status.textContent = words.status.replace('{shown}', count).replace('{total}', data.entries.length);
    }

    // ---------------------------------------------------------------- state in the address
    let remembering = 0;
    function remember() {
        clearTimeout(remembering);
        remembering = setTimeout(() => {
            const params = new URLSearchParams();
            const {type, tag, campaign} = chosen();
            if (type) params.set('type', type);
            if (tag) params.set('tag', tag);
            if (campaign) params.set('campaign', campaign);
            if (!fitted) params.set('view', `${Math.round(view.origin)},${view.scale.toFixed(4)}`);
            history.replaceState(null, '', params.size ? `#${params}` : location.pathname + location.search);
        }, 250);
    }
    function recall() {
        const params = new URLSearchParams(location.hash.slice(1));
        for (const name of ['type', 'tag', 'campaign']) {
            const field = form?.elements[name];
            if (field && params.has(name)) field.value = params.get(name);
        }
        const [origin, scale] = (params.get('view') ?? '').split(',').map(Number);
        if (Number.isFinite(origin) && Number.isFinite(scale) && scale > 0) {
            view.origin = origin;
            view.scale = scale;
            fitted = false;
            opening = false;
        }
    }

    // ---------------------------------------------------------------- gestures
    let drag = null;
    let dragged = false;
    plot.addEventListener('pointerdown', (event) => {
        if (event.button !== 0) return;
        drag = {x: event.clientX, origin: view.origin, moved: false};
    });
    plot.addEventListener('pointermove', (event) => {
        if (!drag) return;
        const delta = event.clientX - drag.x;
        if (!drag.moved) {
            if (Math.abs(delta) < 4) return;
            drag.moved = true;
            plot.setPointerCapture(event.pointerId);
            plot.classList.add('is-dragging');
        }
        view.origin = drag.origin - delta / view.scale;
        clamp();
        fitted = false;
        draw();
    });
    const release = () => {
        if (drag?.moved) {
            dragged = true; // the click that ends the drag is not a click on a link
            setTimeout(() => (dragged = false), 60);
        }
        drag = null;
        plot.classList.remove('is-dragging');
    };
    plot.addEventListener('pointerup', release);
    plot.addEventListener('pointercancel', release);
    plot.addEventListener(
        'click',
        (event) => {
            if (dragged) {
                event.preventDefault();
                event.stopPropagation();
            }
        },
        true,
    );
    plot.addEventListener(
        'wheel',
        (event) => {
            const x = event.clientX - plot.getBoundingClientRect().left;
            if (event.ctrlKey || event.metaKey) {
                event.preventDefault();
                zoomAt(Math.exp(-event.deltaY * 0.0025), x);
            } else if (event.shiftKey || Math.abs(event.deltaX) > Math.abs(event.deltaY)) {
                event.preventDefault();
                panBy(event.shiftKey ? event.deltaY || event.deltaX : event.deltaX);
            }
            // A plain vertical wheel scrolls the page: the timeline does not take it over.
        },
        {passive: false},
    );
    plot.addEventListener('keydown', (event) => {
        if (event.target !== plot) return;
        const keys = {
            '+': () => zoomAt(1.5, width / 2),
            '=': () => zoomAt(1.5, width / 2),
            '-': () => zoomAt(1 / 1.5, width / 2),
            ArrowLeft: () => panBy(-width / 4),
            ArrowRight: () => panBy(width / 4),
            Home: () => {
                fitted = true;
                draw();
            },
        };
        if (!keys[event.key]) return;
        event.preventDefault();
        keys[event.key]();
    });
    const actions = {
        'zoom-in': () => zoomAt(1.6, width / 2),
        'zoom-out': () => zoomAt(1 / 1.6, width / 2),
        fit: () => {
            fitted = true;
            draw();
        },
    };
    for (const button of section.querySelectorAll('[data-timeline-action]')) {
        button.addEventListener('click', () => actions[button.dataset.timelineAction]());
    }
    if (form) {
        form.addEventListener('change', draw);
        form.addEventListener('reset', () => setTimeout(draw));
        form.addEventListener('submit', (event) => event.preventDefault());
    }
    new ResizeObserver(() => {
        if (plot.clientWidth !== width) draw();
    }).observe(plot);

    // ---------------------------------------------------------------- legend
    if (legend) {
        const used = new Set(data.entries.map((entry) => entry.type).filter((type) => data.filters.types[type]));
        for (const type of used) {
            const item = text('li', undefined, data.filters.types[type]);
            item.style.setProperty('--dot', TYPE_COLOURS[type] ?? TYPE_COLOURS.generic);
            legend.append(item);
        }
        clusterNote = text('li', 'tl-legend__cluster', words.legendCluster);
        clusterNote.hidden = true;
        legend.append(clusterNote);
        if (data.entries.some((entry) => entry.lane === 'session')) {
            const item = text('li', undefined, words.laneSession);
            item.style.setProperty('--dot', SESSION_COLOUR);
            legend.append(item);
        }
    }

    recall();
    draw();
}
