from core.utils.markdown import PAGE_MENTION_RE, strip_gm_notes
from pages.models import Page, PageLink


def rebuild_page_links_for(page: Page):
    # Delete existing links
    PageLink.objects.filter(from_page=page).delete()

    # A link written inside a GM note is not a link of the page.
    text = strip_gm_notes(page.content_md or "")
    for m in PAGE_MENTION_RE.finditer(text):
        label = m.group(1).strip()
        slug = m.group(2).strip()

        target_page = Page.objects.filter(slug=slug).first()
        PageLink.objects.create(
            from_page=page,
            to_page=target_page,
            target_slug=slug,
            label=label,
        )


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
