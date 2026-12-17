// Syntax colouring of the Markdown editor: a CodeMirror 5 mode that lays the syntaxes of the wiki
// (see core.utils.markdown and pages.wikilinks) over GitHub-flavoured Markdown.
//
// What the overlay adds, as token classes (`cm-wf-*`) and line classes (`wf-*`, on the line's
// background so that a block is tinted from edge to edge):
//   [[Title]], ![[Title]], !page:Label:slug  -> wf-wikilink, wf-embed
//   !map:slug                                -> wf-map
//   {: .img-left }                           -> wf-attr
//   :::gm Title ... :::, !!! gm              -> wf-fence on the markers, line class wf-gm on the block
//   :::pov Narrator ... :::                  -> the same, with wf-pov (and wf-gm when marked "gm")
//   | a | b | tables                         -> wf-table-pipe, wf-table-rule
//   fenced code                              -> line classes wf-code, wf-code-text (the language
//                                               colours come from the Markdown mode itself)
// Nothing is coloured inside code, as the server does not read it either.
//
// This module imports nothing: `defineWikiMode` takes the CodeMirror object, so that the mode can
// also be run outside the browser.

export const MODE = "wiki-markdown";

const FENCE_OPEN = /^ {0,3}(`{3,}|~{3,})[ \t]*[\w/+#-]*[^\n`]*$/;
const GM_BLOCK_OPEN = /^ {0,3}:::[ \t]*gm(?![\w-])/i;
const POV_BLOCK_OPEN = /^ {0,3}:::[ \t]*pov(?![\w-])(.*)$/i;
// The words after the last "|" of a ":::pov" line, as the server reads them.
const POV_OPTIONS = new Set(["gm", "probable", "speculative", "rumour"]);
const BLOCK_MARKER = /^ {0,3}:::[ \t]*[\w-]*/;
const BLOCK_ANY_OPEN = /^ {0,3}:::[ \t]*[\w-]/;
const BLOCK_CLOSE = /^ {0,3}:::[ \t]*$/;
const ADMONITION_OPEN = /^((?:[ \t]*>)*)([ \t]*)!!! ?([\w-]+(?: +[\w-]+)*)(?: +".*?")? *$/;
const QUOTE_PREFIX = /^(?:[ \t]*>)*/;
const TABLE_RULE = /^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$/;
const WIKILINK = /^(!?)\[\[([^[\]\n]+?)\]\]/;
const PAGE_MENTION = /^!page:[^:\n]+:[\w-]+/;
const MAP_MENTION = /^!map:[a-zA-Z0-9_-]{1,100}/;
const ATTR_LIST = /^\{:[^}\n]*\}/;
const CODE_SPAN = /^(`+)(?!`)[^]*?[^`]\1(?!`)/;
// What ends a run of plain text: the first character that may start one of the syntaxes above.
const PLAIN_RUN = /^[^\\!`[{|]+/;

/** Width of the indentation of a line, once its blockquote marks are removed (tabs count 4). */
function bodyIndent(line) {
    const text = line.slice(QUOTE_PREFIX.exec(line)[0].length).replaceAll("\t", "    ");
    return text.length - text.trimStart().length;
}

function freshState() {
    return {
        fence: null, // { char, length } while inside a fenced code block
        // The blocks open at this line, outermost first: "gm", "pov", "povgm" (a version for game
        // masters only), or "other" for a block written inside one (the server counts them, so
        // that the closing line of the inner block does not end the one around it).
        blocks: [],
        admonition: null, // { indent } while inside "!!! gm" and its indented body
        table: false, // after the delimiter row of a table, until a blank line
        previousHasPipe: false,
        // The current line.
        marker: 0, // characters of the line that hold a fence marker
        title: false, // the rest of the line after the marker is a title
        skip: false, // the line is not read (code, blank)
        tableLine: false,
        rule: false, // the line is the delimiter row of a table
        linkEnd: -1, // column of the "]]" that closes the link being read
        linkKind: "",
    };
}

/**
 * Line classes of a block line. The background ones sit on a layer behind the text, so that a
 * block is tinted from edge to edge: the code and GM layers stack on one element. `wf-code-text`
 * goes on the line itself (a fixed-width font).
 */
function lineClasses(state, extra = []) {
    const classes = [...extra];
    if (state.fence) classes.push("wf-code");
    if (state.blocks.some((kind) => kind === "gm" || kind === "povgm") || state.admonition) {
        classes.push("wf-gm");
    }
    if (state.blocks.some((kind) => kind === "pov" || kind === "povgm")) classes.push("wf-pov");
    const lines = classes.map((name) => `line-background-${name}`);
    if (state.fence) lines.push("line-wf-code-text");
    return lines.join(" ");
}

/** The kind of block a line opens, if the server reads it as one: "gm", "pov" or "povgm". */
function blockKind(text) {
    if (GM_BLOCK_OPEN.test(text)) return "gm";
    const pov = POV_BLOCK_OPEN.exec(text);
    if (!pov) return null;
    const bar = pov[1].lastIndexOf("|");
    const words = bar < 0 ? [] : pov[1].slice(bar + 1).split(/[,\s]+/).filter(Boolean).map((w) => w.toLowerCase());
    const options = words.length > 0 && words.every((word) => POV_OPTIONS.has(word));
    return options && words.includes("gm") ? "povgm" : "pov";
}

/** The class of the opening and closing lines of a block: a version is tinted apart from a note. */
const edge = (kind) => (kind === "pov" ? "pov" : "gm");

/** Reads the start of a line: moves the block state on, and returns the line classes. */
function startLine(state, text) {
    state.marker = 0;
    state.title = false;
    state.skip = false;
    state.tableLine = false;
    state.rule = false;
    state.linkEnd = -1;

    // Inside fenced code: nothing is read, up to the closing fence.
    if (state.fence) {
        const { char, length } = state.fence;
        const closing = new RegExp(`^ {0,3}${char === "`" ? "`" : "~"}{${length},}[ \\t]*$`);
        state.skip = true;
        const classes = lineClasses(state);
        if (closing.test(text)) state.fence = null;
        return classes;
    }

    const blank = !text.trim();

    if (state.admonition && !blank && bodyIndent(text) < state.admonition.indent + 4) {
        state.admonition = null; // the indented body is over
    }

    if (blank) {
        state.skip = true;
        state.table = false;
        state.previousHasPipe = false;
        return lineClasses(state);
    }

    // ":::gm" ... ":::": the closing line is the one that matches the last opening line.
    if (state.blocks.length && BLOCK_CLOSE.test(text)) {
        const classes = lineClasses(
            state,
            state.blocks.length === 1 ? [`wf-${edge(state.blocks[0])}-close`] : [],
        );
        state.blocks.pop();
        state.marker = text.length;
        return classes;
    }
    const kind = blockKind(text);
    if (BLOCK_ANY_OPEN.test(text) && (state.blocks.length || kind)) {
        const outermost = !state.blocks.length;
        state.blocks.push(kind || "other");
        state.marker = BLOCK_MARKER.exec(text)[0].length;
        state.title = true;
        return lineClasses(state, outermost ? [`wf-${edge(kind)}-open`] : []);
    }
    if (BLOCK_MARKER.test(text)) {
        // Another kind of block, or a closing line without its block.
        state.marker = BLOCK_MARKER.exec(text)[0].length;
        state.title = !BLOCK_CLOSE.test(text);
        return lineClasses(state);
    }

    const fence = FENCE_OPEN.exec(state.admonition ? text.trimStart() : text);
    if (fence) {
        state.fence = { char: fence[1][0], length: fence[1].length };
        state.skip = true;
        return lineClasses(state);
    }

    const admonition = ADMONITION_OPEN.exec(text);
    if (admonition && /(?:^| )gm(?: |$)/i.test(admonition[3])) {
        state.admonition = { indent: bodyIndent(text) };
        state.marker = text.length;
        return lineClasses(state, ["wf-gm-open"]);
    }

    // Tables: the delimiter row (`|---|:-:|`) comes under a line that has pipes.
    if (!state.table && state.previousHasPipe && text.includes("|") && TABLE_RULE.test(text)) {
        state.table = true;
        state.rule = true;
    }
    state.tableLine = state.table || /^\s*\|/.test(text);
    state.previousHasPipe = text.includes("|");
    return lineClasses(state);
}

/** One token of a line that is read. Always moves the stream on. */
function readToken(stream, state) {
    if (state.marker) {
        stream.pos = Math.min(stream.start + state.marker, stream.string.length);
        state.marker = 0;
        return "wf-fence";
    }
    if (state.rule) {
        stream.skipToEnd();
        return "wf-table-rule";
    }
    if (state.title) {
        state.title = false;
        stream.skipToEnd();
        return "wf-fence-title";
    }

    // Inside a [[link]]: its text, then the two closing brackets.
    if (state.linkEnd >= 0) {
        const kind = `wf-${state.linkKind}`;
        if (stream.pos < state.linkEnd) {
            stream.pos = state.linkEnd;
            return kind;
        }
        stream.pos += 2;
        state.linkEnd = -1;
        return `${kind} wf-bracket`;
    }

    const rest = stream.string.slice(stream.pos);
    let match;

    if (rest[0] === "\\") {
        stream.pos = Math.min(stream.pos + 2, stream.string.length); // an escaped character
        return null;
    }
    if (rest[0] === "`") {
        match = CODE_SPAN.exec(rest);
        stream.pos += match ? match[0].length : /^`+/.exec(rest)[0].length;
        return null;
    }
    if ((match = WIKILINK.exec(rest)) && (match[1] || stream.string[stream.pos - 1] !== "!")) {
        state.linkKind = match[1] ? "embed" : "wikilink";
        const open = match[1].length + 2;
        state.linkEnd = stream.pos + match[0].length - 2;
        stream.pos += open;
        return `wf-${state.linkKind} wf-bracket`;
    }
    if ((match = PAGE_MENTION.exec(rest))) {
        stream.pos += match[0].length;
        return "wf-wikilink";
    }
    if ((match = MAP_MENTION.exec(rest))) {
        stream.pos += match[0].length;
        return "wf-map";
    }
    if ((match = ATTR_LIST.exec(rest))) {
        stream.pos += match[0].length;
        return "wf-attr";
    }
    if (rest[0] === "|" && state.tableLine) {
        stream.pos += 1;
        return "wf-table-pipe";
    }
    match = PLAIN_RUN.exec(rest);
    stream.pos += match ? match[0].length : 1;
    return null;
}

function copyState(state) {
    return {
        ...state,
        blocks: [...state.blocks],
        fence: state.fence && { ...state.fence },
        admonition: state.admonition && { ...state.admonition },
    };
}

const overlay = {
    startState: freshState,
    copyState,
    token(stream, state) {
        const lines = stream.sol() ? startLine(state, stream.string) : "";
        let style = null;
        if (state.skip) stream.skipToEnd();
        else style = readToken(stream, state);
        return [lines, style].filter(Boolean).join(" ") || null;
    },
    blankLine(state) {
        return startLine(state, "") || null;
    },
};

/** Defines the "wiki-markdown" mode: GFM, with the overlay above. */
export function defineWikiMode(CodeMirror) {
    CodeMirror.defineMode(MODE, (config, modeConfig) =>
        CodeMirror.overlayMode(CodeMirror.getMode(config, { ...modeConfig, name: "gfm" }), overlay, true),
    );
}
