"""What the HTML of a rendered text may contain, whatever the library that cleans it.

The XSS tests check properties of the output (no unknown tag, no ``on*`` attribute, no dangerous
URL) rather than its exact shape, so they hold for any sanitiser.
"""

from html.parser import HTMLParser

from django.test import TestCase

from core.utils.markdown import _ALLOWED_TAGS, render_markdown

SAFE_SCHEMES = ("http", "https", "mailto")
URL_ATTRIBUTES = {
    "href",
    "src",
    "action",
    "formaction",
    "background",
    "poster",
    "xlink:href",
}


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.text: list[str] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    handle_startendtag = handle_starttag

    def handle_data(self, data):
        self.text.append(data)


def parse(html: str) -> _Collector:
    collector = _Collector()
    collector.feed(html)
    collector.close()
    return collector


def render(text: str, **options) -> str:
    return render_markdown(text, cache=False, **options)


def is_safe_url(value: str) -> bool:
    value = "".join(value.split()).lower()
    if ":" not in value.split("/")[0].split("?")[0].split("#")[0]:
        return True  # relative
    return value.split(":", 1)[0] in SAFE_SCHEMES


# Classic vectors, then the ones that rely on how a browser re-parses the output.
VECTORS = [
    "<script>alert(1)</script>",
    "<SCRIPT SRC=//evil.example/x.js></SCRIPT>",
    "<img src=x onerror=alert(1)>",
    '<img src="x" onerror="alert(1)">',
    "<IMG SRC=JaVaScRiPt:alert(1)>",
    "<svg onload=alert(1)>",
    "<svg><script>alert(1)</script></svg>",
    "<body onload=alert(1)>",
    '<iframe src="javascript:alert(1)"></iframe>',
    '<iframe srcdoc="<script>alert(1)</script>"></iframe>',
    '<object data="javascript:alert(1)"></object>',
    '<embed src="javascript:alert(1)">',
    '<math><mi xlink:href="javascript:alert(1)">x</mi></math>',
    "<style>@import 'javascript:alert(1)';</style>",
    "<link rel=stylesheet href=//evil.example/x.css>",
    '<base href="javascript:alert(1)//">',
    '<meta http-equiv="refresh" content="0;url=javascript:alert(1)">',
    '<form action="javascript:alert(1)"><button formaction="javascript:alert(1)">x</button></form>',
    "<input autofocus onfocus=alert(1)>",
    '<a href="javascript:alert(1)">x</a>',
    '<a href="JaVaScRiPt:alert(1)">x</a>',
    '<a href=" javascript:alert(1)">x</a>',
    '<a href="java\nscript:alert(1)">x</a>',
    '<a href="java&#09;script:alert(1)">x</a>',
    '<a href="&#106;avascript:alert(1)">x</a>',
    '<a href="&#x6A;avascript&colon;alert(1)">x</a>',
    '<a href="vbscript:msgbox(1)">x</a>',
    '<a href="data:text/html,<script>alert(1)</script>">x</a>',
    '<a href="x" onclick="alert(1)" onmouseover="alert(2)">x</a>',
    '<a href=x style="background:url(javascript:alert(1))">x</a>',
    "[x](javascript:alert(1))",
    "[x](JAVASCRIPT:alert(1))",
    "[x](data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==)",
    "![x](javascript:alert(1))",
    "![x](data:image/svg+xml;base64,PHN2ZyBvbmxvYWQ9YWxlcnQoMSk+)",
    '<a href="https://e.example" target="_blank" rel="opener">x</a>',
    '<img src=x alt="" title="a" onerror="alert(1)" onload="alert(2)">',
    '<div style="position:fixed;top:0;left:0;width:100%;height:100%">x</div>',
    '<div onmouseover=alert(1) data-map="x">x</div>',
    "<details open ontoggle=alert(1)><summary>x</summary></details>",
    '<table background="javascript:alert(1)"><tr><td>x</td></tr></table>',
    "<video src=x onerror=alert(1)></video>",
    "<audio src=x onerror=alert(1)></audio>",
    '<p data-gm-label="<script>alert(1)</script>">x</p>',
    '<span class="map-missing" onclick="alert(1)">x</span>',
    '<h1 id="x" onclick="alert(1)">x</h1>',
    # Mutation vectors: safe in one parse, dangerous once the browser re-parses them.
    '<noscript><p title="</noscript><img src=x onerror=alert(1)>">',
    "<svg><style><img src=x onerror=alert(1)></style></svg>",
    "<math><mtext></form><form><mglyph><style></math><img src onerror=alert(1)>",
    '<svg><p><style><a title="</style><img src onerror=alert(1)>">',
    '<xmp><p title="</xmp><img src=x onerror=alert(1)>">',
    '<textarea><p title="</textarea><img src=x onerror=alert(1)>">',
    '<title><p title="</title><img src=x onerror=alert(1)>">',
    "<template><img src=x onerror=alert(1)></template>",
    "<!--><img src=x onerror=alert(1)>-->",
    "<!--[if IE]><img src=x onerror=alert(1)><![endif]-->",
    "<![CDATA[<img src=x onerror=alert(1)>]]>",
    "<<script>alert(1);//<</script>",
    '<img src="x"onerror="alert(1)">',
    "<img/src=x/onerror=alert(1)>",
    '<a href="http://e.example/"onclick="alert(1)">x</a>',
    "[[<img src=x onerror=alert(1)>]]",
    "[[Page|<script>alert(1)</script>]]",
    "![[<img src=x onerror=alert(1)>]]",
    "!page:<img src=x onerror=alert(1)>:slug",
    "`<script>alert(1)</script>`",
    "```\n<script>alert(1)</script>\n```",
    "# <img src=x onerror=alert(1)>",
    "| <img src=x onerror=alert(1)> |\n|---|\n| x |",
    '[x](http://e.example "<img src=x onerror=alert(1)>")',
    "[x](<javascript:alert(1)>)",
    '<http://e.example/"onmouseover="alert(1)>',
    'http://e.example/"onmouseover="alert(1)',
    'www.e.example/"onmouseover="alert(1)',
]


class NothingDangerousSurvivesTests(TestCase):
    def check(self, text: str, html: str):
        found = parse(html)
        for tag, attributes in found.tags:
            self.assertIn(tag, _ALLOWED_TAGS, f"{tag} in {html!r} for {text!r}")
            for name, value in attributes.items():
                self.assertFalse(
                    name.startswith("on"), f"{name} in {html!r} for {text!r}"
                )
                self.assertNotEqual(name, "style", f"style in {html!r} for {text!r}")
                if name in URL_ATTRIBUTES:
                    self.assertTrue(
                        is_safe_url(value or ""),
                        f"{name}={value!r} in {html!r} for {text!r}",
                    )

    def test_vectors_alone(self):
        for text in VECTORS:
            with self.subTest(text=text):
                self.check(text, render(text))

    def test_vectors_in_a_paragraph_and_in_a_gm_note(self):
        for text in VECTORS:
            with self.subTest(text=text):
                self.check(text, render(f"Before {text} after\n\nAnother."))
                self.check(text, render(f":::gm\n{text}\n:::\n", gm_notes=True))

    def test_the_output_is_stable_once_parsed_again(self):
        """A second pass (what a browser does when it re-serialises) finds nothing new."""
        for text in VECTORS:
            with self.subTest(text=text):
                self.check(text, render(render(text)))

    def test_the_text_of_a_script_is_not_shown(self):
        html = render("Hello <script>stolen()</script> world <style>p{}</style>")
        self.assertNotIn("<script", html)
        self.assertNotIn("<style", html)


class WhatIsKeptTests(TestCase):
    def test_a_map_embed_keeps_its_data(self):
        html = (
            '<div id="m" class="c" data-map="veyra" data-lat="1.5" data-lng="2" data-zoom="3" '
            'data-geojson="{}" data-error="e" data-evil="1" style="color:red">d</div>'
        )
        (tag, attributes) = parse(render(html)).tags[0]
        self.assertEqual(tag, "div")
        self.assertEqual(attributes["id"], "m")
        self.assertEqual(attributes["data-map"], "veyra")
        self.assertEqual(attributes["data-geojson"], "{}")
        self.assertNotIn("data-evil", attributes)
        self.assertNotIn("style", attributes)

    def test_headings_keep_their_anchor(self):
        for level in range(1, 7):
            with self.subTest(level=level):
                (tag, attributes) = parse(render(f"{'#' * level} The Keep")).tags[0]
                self.assertEqual((tag, attributes["id"]), (f"h{level}", "the-keep"))

    def test_structure_is_kept(self):
        html = render(
            "<details><summary>More</summary>Text</details>\n\n"
            "| a | b |\n|---|---|\n| 1 | 2 |\n\n- one\n- two\n\n> quoted\n\n---\n"
        )
        tags = {tag for tag, _ in parse(html).tags}
        self.assertTrue(
            {"details", "summary", "table", "thead", "tbody", "tr", "th", "td"} <= tags
        )
        self.assertTrue({"ul", "li", "blockquote", "hr"} <= tags)

    def test_the_label_of_a_gm_note_is_kept(self):
        html = render('<p data-gm-label="Secret">x</p>')
        self.assertEqual(parse(html).tags[0][1], {"data-gm-label": "Secret"})

    def test_only_the_marks_of_a_missing_target_keep_their_class(self):
        html = render(
            '<span class="map-missing">a</span> <span class="image-missing">b</span> '
            '<span class="other">c</span> <span class="map-missing other">d</span>'
        )
        classes = [
            attributes.get("class")
            for tag, attributes in parse(html).tags
            if tag == "span"
        ]
        self.assertEqual(classes, ["map-missing", "image-missing", None, None])

    def test_unknown_tags_lose_their_markup_but_keep_their_text(self):
        html = render(
            "<u>under</u> <font color=red>font</font> <center>center</center>"
        )
        self.assertEqual({tag for tag, _ in parse(html).tags}, {"p"})
        self.assertIn("under font center", "".join(parse(html).text))

    def test_relative_and_mailto_links_are_kept_and_others_lose_their_address(self):
        html = render(
            '<a href="/a/b/">rel</a> <a href="mailto:a@b.example">mail</a> '
            '<a href="#top">anchor</a> <a href="javascript:x()">js</a>'
        )
        hrefs = [
            attributes.get("href") for tag, attributes in parse(html).tags if tag == "a"
        ]
        self.assertEqual(hrefs, ["/a/b/", "mailto:a@b.example", "#top", None])

    def test_an_image_keeps_its_attributes_and_is_lazy(self):
        html = render(
            '<img src="/m/x.png" alt="A" title="T" width="10" height="20" onerror="x">'
        )
        (tag, attributes) = parse(html).tags[1]
        self.assertEqual(tag, "img")
        self.assertEqual(attributes["src"], "/m/x.png")
        self.assertEqual(attributes["alt"], "A")
        self.assertEqual(attributes["loading"], "lazy")
        self.assertNotIn("onerror", attributes)

    def test_a_special_character_in_a_text_is_escaped_once(self):
        self.assertEqual(
            render("&lt;b&gt; &amp; a < b > c"),
            "<p>&lt;b&gt; &amp; a &lt; b &gt; c</p>",
        )

    def test_a_title_may_hold_a_closing_bracket(self):
        html = render('[x](https://e.example "a > b")')
        self.assertEqual(parse(html).tags[1][1]["title"], "a > b")


class LinksTests(TestCase):
    def link(self, text: str) -> dict[str, str | None]:
        links = [
            attributes for tag, attributes in parse(render(text)).tags if tag == "a"
        ]
        self.assertEqual(len(links), 1, text)
        return links[0]

    def test_an_external_link_opens_in_a_new_tab(self):
        attributes = self.link("[out](https://e.example/x)")
        self.assertEqual(attributes["href"], "https://e.example/x")
        self.assertIn("external-link", attributes["class"])
        self.assertEqual(attributes["target"], "_blank")
        self.assertIn("noopener", attributes["rel"])
        self.assertIn("noreferrer", attributes["rel"])

    def test_a_link_to_a_heading_of_the_page_stays_there(self):
        attributes = self.link("# Title\n\n[[#Title]]")
        self.assertEqual(attributes["href"], "#title")
        self.assertNotIn("target", attributes)

    def test_a_link_to_a_missing_page_stays_there(self):
        attributes = self.link("[[Nowhere]]")
        self.assertNotIn("target", attributes)
        self.assertIn("wikilink--missing", attributes["class"])

    def test_a_link_written_in_html_gets_the_same_attributes(self):
        attributes = self.link(
            '<a href="https://e.example" target="_self" rel="x">r</a>'
        )
        self.assertEqual(attributes["target"], "_blank")
        self.assertIn("noopener", attributes["rel"])


class BareAddressesTests(TestCase):
    def links(self, text: str) -> list[dict[str, str | None]]:
        return [
            attributes for tag, attributes in parse(render(text)).tags if tag == "a"
        ]

    def hrefs(self, text: str) -> list[str | None]:
        return [attributes.get("href") for attributes in self.links(text)]

    def test_an_address_becomes_a_link_like_any_external_one(self):
        (attributes,) = self.links("See https://e.example/a?b=1&c=2 now")
        self.assertEqual(attributes["href"], "https://e.example/a?b=1&c=2")
        self.assertEqual(attributes["target"], "_blank")
        self.assertEqual(attributes["rel"], "noopener noreferrer nofollow")

    def test_www_gets_a_scheme(self):
        self.assertEqual(
            self.hrefs("Go to www.e.example/x"), ["https://www.e.example/x"]
        )

    def test_the_end_of_a_sentence_is_not_part_of_the_address(self):
        for text in (
            "See https://e.example.",
            "See https://e.example, then",
            "(see https://e.example)",
            "**https://e.example**",
            "Is it https://e.example?",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.hrefs(text), ["https://e.example"])

    def test_brackets_of_the_address_stay(self):
        self.assertEqual(
            self.hrefs("https://e.example/a_(b)"), ["https://e.example/a_(b)"]
        )

    def test_underscores_inside_do_not_become_emphasis(self):
        html = render("https://e.example/a_b_c and x")
        self.assertNotIn("<em>", html)
        self.assertEqual(
            self.hrefs("https://e.example/a_b_c"), ["https://e.example/a_b_c"]
        )

    def test_a_dotted_name_is_not_an_address(self):
        for text in (
            "readme.md",
            "node.js",
            "example.com",
            "e.g. this",
            "bob@example.com",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.links(text), [])

    def test_nothing_after_the_scheme_is_not_an_address(self):
        for text in ("https://", "see https:// there", "www.", "http://. x"):
            with self.subTest(text=text):
                self.assertEqual(self.links(text), [])

    def test_code_is_left_alone(self):
        self.assertEqual(self.links("`https://e.example`"), [])
        self.assertEqual(self.links("```\nhttps://e.example\n```"), [])
        self.assertEqual(self.links("    https://e.example"), [])

    def test_an_address_is_not_linked_twice(self):
        for text in (
            "[https://e.example](https://e.example)",
            "<https://e.example>",
            '<a href="https://e.example">https://e.example</a>',
            '<a href="https://e.example">see https://other.example</a>',
            "[x](https://e.example)",
            '<img src="https://e.example/x.png">',
        ):
            with self.subTest(text=text):
                self.assertLessEqual(len(self.links(text)), 1)

    def test_an_address_after_a_link_is_still_linked(self):
        self.assertEqual(
            self.hrefs('<a href="https://a.example">a</a> and https://b.example'),
            ["https://a.example", "https://b.example"],
        )

    def test_the_address_cannot_leave_its_attribute(self):
        (attributes,) = self.links('https://e.example/"onmouseover="alert(1)')
        self.assertEqual(attributes["href"], "https://e.example/")
        self.assertFalse(any(name.startswith("on") for name in attributes))

    def test_a_table_cell_and_a_list_item_get_links(self):
        self.assertEqual(
            self.hrefs("| a |\n|---|\n| https://e.example |"), ["https://e.example"]
        )
        self.assertEqual(self.hrefs("- https://e.example"), ["https://e.example"])


class RelTests(TestCase):
    def rels(self, text: str) -> dict[str, str | None]:
        return {
            attributes["href"]: attributes.get("rel")
            for tag, attributes in parse(render(text)).tags
            if tag == "a" and "href" in attributes
        }

    def test_only_the_external_links_ask_not_to_be_followed(self):
        rels = self.rels("# Title\n\n[[#Title]] [[Nowhere]] [out](https://e.example)")
        self.assertEqual(rels["#title"], None)
        self.assertEqual(rels["#"], None)
        self.assertEqual(rels["https://e.example"], "noopener noreferrer nofollow")


class RenderedHtmlIsKeptByVersionTests(TestCase):
    def test_the_key_of_a_kept_result_carries_the_version_of_the_rendering(self):
        from unittest import mock

        from core.utils import markdown

        text = "A paragraph that is long enough to be kept in the cache. **bold**"
        seen = []
        with mock.patch.object(
            markdown.django_cache, "get", side_effect=lambda key: seen.append(key)
        ):
            with mock.patch.object(markdown.django_cache, "set"):
                render_markdown(text)
        self.assertTrue(
            [key for key in seen if key.startswith(f"{markdown.RENDER_VERSION}:")]
        )
        self.assertNotEqual(markdown.RENDER_VERSION, "md")
