(function() {
    let tip, hideTimer;

    function ensureTip() {
        if (!tip) {
            tip = document.createElement('div');
            tip.className = 'wikilink-tooltip';
            document.body.appendChild(tip);
        }
    }

    function positionTip(x, y) {
        const pad = 10;
        const w = tip.offsetWidth;
        const h = tip.offsetHeight;
        tip.style.left = Math.min(globalThis.innerWidth - w - pad, x + pad) + "px";
        tip.style.top = Math.min(globalThis.innerHeight - h - pad, y + pad) + "px";
    }

    function showTip(html, x, y) {
        ensureTip();
        tip.innerHTML = html;
        tip.style.opacity = '1';
        tip.style.pointerEvents = 'auto';
        positionTip(x, y);
    }

    function hideTipSoon() {
        clearTimeout(hideTimer);
        hideTimer = setTimeout(() => {
            if (tip) {
                tip.style.opacity = '0';
                tip.style.pointerEvents = 'none';
            }
        }, 120);
    }

    async function fetchPreview(id) {
        // The language is in the address and not in a cookie, so that the gateway can keep the answer.
        const lang = encodeURIComponent(document.documentElement.lang || "");
        const r = await fetch(`/api/page/preview/${id}/?lang=${lang}`, {
            headers: {
                'X-Requested-With': 'fetch'
            }
        });
        if (!r.ok) throw new Error("not ok");
        return await r.json();
    }

    function escapeHtml(text) {
        const node = document.createElement('span');
        node.textContent = text;
        return node.innerHTML;
    }

    function htmlFromPreview(p) {
        const thumb = p.thumb_url ? `<img class="wl-thumb" src="${p.thumb_url}" alt="">` : "";
        const certainty = p.certainty
            ? ` <span class="wl-certainty" title="${escapeHtml(p.certainty_hint || "")}">${escapeHtml(p.certainty)}</span>`
            : "";
        return `
      <div class="wl-row bg-[var(--neutral-200)]">
        ${thumb}
        <div class="wl-col">
          <div class="wl-title">${p.title}${certainty}</div>
          <div class="wl-summary">${p.content_html}</div>
        </div>
      </div>
    `;
    }

    function handleEnter(e) {
        const a = e.currentTarget;
        const id = a.dataset.pageId;
        if (!id) return;
        fetchPreview(id).then(p => {
            showTip(htmlFromPreview(p), e.clientX, e.clientY);
        }).catch(() => {
            /* noop */
        });
    }

    function handleMove(e) {
        if (tip && tip.style.opacity === '1') {
            positionTip(e.clientX, e.clientY);
        }
    }

    function boot() {
        document.addEventListener('mouseover', function(ev) {
            const a = ev.target.closest('a.wikilink');
            if (!a) return;
            handleEnter({
                currentTarget: a,
                clientX: ev.clientX,
                clientY: ev.clientY
            });
        });
        document.addEventListener('mousemove', handleMove);
        document.addEventListener('mouseout', function(ev) {
            if (ev.relatedTarget && (ev.relatedTarget.closest('.wikilink-tooltip') || ev.relatedTarget.closest('a.wikilink'))) {
                return;
            }
            hideTipSoon();
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }
})();