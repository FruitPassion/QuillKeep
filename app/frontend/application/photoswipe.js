import PhotoSwipeLightbox from 'photoswipe/lightbox';
import PhotoSwipeDynamicCaption from 'photoswipe-dynamic-caption-plugin';
import 'photoswipe/style.css';
import 'photoswipe-dynamic-caption-plugin/photoswipe-dynamic-caption-plugin.css';

function getBestSrc(img) {
    if (img.srcset) {
        // take the largest candidate
        const candidates = img.srcset.split(',').map(s => {
            const [url, size] = s.trim().split(/\s+/);
            const width = size?.endsWith('w') ? parseInt(size) : 0;
            return {
                url,
                width
            };
        }).sort((a, b) => b.width - a.width);
        if (candidates[0]?.url) return candidates[0].url;
    }
    return img.currentSrc || img.src;
}

async function enhancePostContent(selector = '.page-content') {
    const root = document.querySelector(selector);
    if (!root) return;

    const MIN_WRAP_WIDTH = 100; // px

    const imgs = [...root.querySelectorAll('img')].filter(img => {
        const parentA = img.closest('a.pswp-link');
        return !parentA;
    });

    for (const img of imgs) {
        let a = img.closest('a');
        const bestSrc = getBestSrc(img);

        try {
            await img.decode?.();
        } catch {}

        const w = img.naturalWidth || img.width;
        const h = img.naturalHeight || img.height;

        if (Math.max(w, img.clientWidth || 0) < MIN_WRAP_WIDTH) continue;

        if (!a) {
            a = document.createElement('a');
            a.className = 'pswp-link';
            img.replaceWith(a);
            a.appendChild(img);
        } else {
            a.classList.add('pswp-link');
        }

        a.href = bestSrc;
        if (!a.hasAttribute('target')) a.target = '_blank';

        if (w && h) {
            a.dataset.pswpWidth = w;
            a.dataset.pswpHeight = h;
        }
    }

    const lightbox = new PhotoSwipeLightbox({
        gallery: selector,
        children: 'a.pswp-link',
        pswpModule: () => import('photoswipe'),
        wheelToZoom: true,
        showHideOpacity: true,
    });
    const captionPlugin = new PhotoSwipeDynamicCaption(lightbox, {
        type: 'below',
    });
    lightbox.init();
}

document.addEventListener('DOMContentLoaded', () => enhancePostContent('.page-content'));