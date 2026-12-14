from django.db.models import Q

from core.utils.markdown import PAGE_MENTION_RE, strip_gm_notes, wikilinks_in
from pages import wikilinks
from pages.models import Page, PageLink


def links_in(text: str, source_id: int | None = None):
    """The links of a text to pages, as ``(id of the page or None, its address, the name
    written between brackets, what is shown)``. ``source_id``: the page the text belongs to.

    A link written inside a GM note is not counted.
    """
    text = strip_gm_notes(text or "")
    for m in PAGE_MENTION_RE.finditer(text):
        label, slug = m.group(1).strip(), m.group(2).strip()
        yield wikilinks.by_slug(slug), slug, "", label
    for link in wikilinks_in(text):
        if not link.name:  # a heading of the text itself
            continue
        pk = wikilinks.resolve(link.name, source_id)
        slug = (
            wikilinks.slug_for_missing(link.name)
            if pk is None
            else wikilinks.slug_of(pk)
        )
        yield pk, slug, link.name, link.text


def rebuild_page_links_for(page: Page):
    # Delete existing links
    PageLink.objects.filter(from_page=page).delete()

    PageLink.objects.bulk_create(
        PageLink(
            from_page=page,
            to_page_id=pk,
            target_slug=slug[:200],
            target_title=title[:200],
            label=label[:200],
        )
        for pk, slug, title, label in links_in(page.content_md, page.pk)
    )


def rebuild_links_about(page: Page):
    """``page`` has appeared, or changed its name or place: the pages whose links may now lead
    elsewhere are linked again."""
    sources = (
        PageLink.objects.filter(
            Q(to_page=page)
            | Q(target_title__iexact=page.title)
            | Q(
                to_page=None,
                target_slug__in=[page.slug, wikilinks.slug_for_missing(page.title)],
            )
        )
        .exclude(from_page=page)
        .values("from_page")
    )
    for source in Page.objects.filter(pk__in=sources):
        rebuild_page_links_for(source)


def extract_first_paragraph(md):
    # the first paragraph that is not empty (kept simple)
    for block in (md or "").split("\n\n"):
        if block.strip():
            return block.strip()
    return ""


def extract_first_image_url(md):
    import re

    m = re.search(r"!\[[^\]]*\]\(([^)]+)\)", md or "")
    if m:
        return m.group(1)
    return ""
