import re

from django.contrib.admin.models import ADDITION, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse

from core.models import MarkdownImage, MarkdownImageUsage
from core.utils.admin_helper import scan_model_markdown
from health.wanted import wanted_pages
from multilingual.services import store, texts_of
from multilingual.tests.forms import form_data
from pages.models import Page, PageTemplate, Tag
from setup.services import get_instance_settings
from setup.tests.utils import InstanceTestCase, MultilingualTestCase, make_settings


class TemplateTestMixin:
    def login_admin(self):
        user = get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(user)
        return user

    def make_template(self, **fields):
        values = {
            "name": "Character",
            "description": "A person of the world.",
            "content_md": "## Look\n\n## Past",
            "type": Page.TYPE_PERSON,
            "icon": "ra-player",
        }
        values.update(fields)
        return PageTemplate.objects.create(**values)

    def add_url(self, **query):
        url = reverse("admin:pages_page_add")
        if query:
            url += "?" + "&".join(f"{k}={v}" for k, v in query.items())
        return url


class PickerTests(TemplateTestMixin, InstanceTestCase):
    def setUp(self):
        make_settings()
        self.login_admin()

    def test_no_picker_without_templates(self):
        html = self.client.get(self.add_url()).content.decode()
        self.assertNotIn("data-template-select", html)

    def test_the_templates_are_listed_on_the_add_form(self):
        template = self.make_template()
        html = self.client.get(self.add_url()).content.decode()
        self.assertIn("data-template-select", html)
        self.assertIn(f'<option value="{template.pk}"', html)
        self.assertIn("A person of the world.", html)

    def test_the_description_is_in_the_text_of_the_option(self):
        self.make_template(description="x" * 200)
        html = self.client.get(self.add_url()).content.decode()
        self.assertIn("Character — " + "x" * 69 + "…", html)

    def test_the_picker_is_not_on_the_change_form(self):
        self.make_template()
        page = Page.objects.create(title="A", slug="a")
        url = reverse("admin:pages_page_change", args=[page.pk])
        self.assertNotIn("data-template-select", self.client.get(url).content.decode())

    def test_the_chosen_template_is_selected(self):
        template = self.make_template()
        html = self.client.get(self.add_url(template=template.pk)).content.decode()
        self.assertRegex(html, rf'<option value="{template.pk}"\s+selected')


class PrefillTests(TemplateTestMixin, InstanceTestCase):
    def setUp(self):
        make_settings()
        self.login_admin()
        self.tag = Tag.objects.create(name="People")
        self.template = self.make_template()
        self.template.tags.add(self.tag)

    def initial(self, **query):
        response = self.client.get(self.add_url(**query))
        self.assertEqual(response.status_code, 200)
        return response.context["adminform"].form.initial

    def test_the_form_starts_from_the_template(self):
        initial = self.initial(template=self.template.pk)
        self.assertEqual(initial["content_md"], "## Look\n\n## Past")
        self.assertEqual(initial["type"], Page.TYPE_PERSON)
        self.assertEqual(initial["icon"], "ra-player")
        self.assertEqual(initial["tags"], [self.tag.pk])

    def test_the_address_keeps_the_title_slug_and_parent(self):
        parent = Page.objects.create(title="People", slug="people")
        initial = self.initial(
            template=self.template.pk, title="Mara", slug="mara", parent=parent.pk
        )
        self.assertEqual(initial["title"], "Mara")
        self.assertEqual(initial["slug"], "mara")
        self.assertEqual(str(initial["parent"]), str(parent.pk))
        self.assertEqual(initial["icon"], "ra-player")

    def test_what_the_address_gives_wins_over_the_template(self):
        initial = self.initial(template=self.template.pk, type="place")
        self.assertEqual(initial["type"], "place")

    def test_an_unknown_template_gives_the_plain_form(self):
        for value in ("999", "abc", ""):
            with self.subTest(value=value):
                initial = self.initial(template=value)
                self.assertNotIn("content_md", initial)

    def test_no_translation_field_while_the_module_is_off(self):
        html = self.client.get(self.add_url(template=self.template.pk)).content.decode()
        self.assertNotIn("tr_fr_", html)

    def test_the_page_is_created_from_the_prefilled_form(self):
        url = self.add_url(template=self.template.pk, title="Mara", slug="mara")
        html = self.client.get(url).content.decode()
        response = self.client.post(url, form_data(html))
        self.assertEqual(response.status_code, 302, getattr(response, "context", None))
        page = Page.objects.get(slug="mara")
        self.assertEqual(page.content_md, "## Look\n\n## Past")
        self.assertEqual(page.type, Page.TYPE_PERSON)
        self.assertEqual(page.icon, "ra-player")
        self.assertEqual(list(page.tags.all()), [self.tag])
        self.template.refresh_from_db()
        self.assertEqual(self.template.content_md, "## Look\n\n## Past")


class TranslationTests(TemplateTestMixin, MultilingualTestCase):
    def setUp(self):
        super().setUp()
        make_settings(default_language="en")
        self.login_admin()
        self.template = self.make_template()
        store(self.template, "fr", {"name": "Personnage", "content_md": "## Allure"})

    def test_the_translated_text_is_prefilled(self):
        response = self.client.get(self.add_url(template=self.template.pk))
        initial = response.context["adminform"].form.initial
        self.assertEqual(initial["tr_fr_content_md"], "## Allure")
        self.assertNotIn("tr_fr_title", initial)

    def test_the_translation_is_kept_with_the_new_page(self):
        url = self.add_url(template=self.template.pk, title="Mara", slug="mara")
        html = self.client.get(url).content.decode()
        response = self.client.post(url, form_data(html))
        self.assertEqual(response.status_code, 302, getattr(response, "context", None))
        page = Page.objects.get(slug="mara")
        self.assertEqual(texts_of(page, "fr"), {"content_md": "## Allure"})

    def test_a_template_has_its_own_translations_in_the_admin(self):
        url = reverse("admin:pages_pagetemplate_change", args=[self.template.pk])
        html = self.client.get(url).content.decode()
        self.assertIn('name="tr_fr_name"', html)
        self.assertIn('name="tr_fr_content_md"', html)


class MakeTemplateTests(TemplateTestMixin, MultilingualTestCase):
    def setUp(self):
        super().setUp()
        make_settings(default_language="en")
        self.user = self.login_admin()
        self.tag = Tag.objects.create(name="People")
        self.page = Page.objects.create(
            title="Mara",
            slug="mara",
            content_md="Mara sails.",
            type=Page.TYPE_PERSON,
            icon="ra-player",
        )
        self.page.tags.add(self.tag)
        store(self.page, "fr", {"title": "Mara FR", "content_md": "Mara navigue."})

    def run_action(self, *pages):
        return self.client.post(
            reverse("admin:pages_page_changelist"),
            {"action": "make_template", "_selected_action": [p.pk for p in pages]},
        )

    def test_a_page_becomes_a_template(self):
        response = self.run_action(self.page)
        template = PageTemplate.objects.get()
        self.assertRedirects(
            response,
            reverse("admin:pages_pagetemplate_change", args=[template.pk]),
            fetch_redirect_response=False,
        )
        self.assertEqual(template.name, "Mara")
        self.assertEqual(template.content_md, "Mara sails.")
        self.assertEqual(template.type, Page.TYPE_PERSON)
        self.assertEqual(template.icon, "ra-player")
        self.assertEqual(list(template.tags.all()), [self.tag])
        self.assertEqual(
            texts_of(template, "fr"), {"name": "Mara FR", "content_md": "Mara navigue."}
        )
        self.assertEqual(Page.objects.count(), 1)

    def test_the_templates_made_are_in_the_admin_history(self):
        self.run_action(self.page)
        template = PageTemplate.objects.get()
        entry = LogEntry.objects.get(object_id=str(template.pk))
        self.assertEqual(entry.action_flag, ADDITION)
        self.assertIn("Mara", entry.change_message)

    def test_a_name_already_taken_gets_a_number(self):
        self.run_action(self.page)
        self.run_action(self.page)
        self.run_action(self.page)
        names = list(
            PageTemplate.objects.order_by("name").values_list("name", flat=True)
        )
        self.assertEqual(names, ["Mara", "Mara (2)", "Mara (3)"])

    def test_several_pages_make_several_templates(self):
        other = Page.objects.create(title="Port", slug="port")
        response = self.run_action(self.page, other)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(PageTemplate.objects.count(), 2)

    def test_the_action_needs_the_right_to_add_templates(self):
        editor = get_user_model().objects.create_user("ed", "e@example.com", "pw")
        editor.is_staff = True
        editor.save()
        editor.user_permissions.set(
            Permission.objects.filter(
                content_type__app_label="pages",
                codename__in=["view_page", "change_page"],
            )
        )
        self.client.force_login(editor)
        self.run_action(self.page)
        self.assertFalse(PageTemplate.objects.exists())


class NotAPageTests(TemplateTestMixin, InstanceTestCase):
    def setUp(self):
        make_settings()

    def test_the_images_of_a_template_are_kept_until_it_goes(self):
        image = MarkdownImage.objects.create(file="markdown_images/tpl.webp")
        template = self.make_template(content_md="![](/media/markdown_images/tpl.webp)")
        self.assertTrue(
            MarkdownImageUsage.objects.filter(
                image=image, object_id=template.pk
            ).exists()
        )
        self.assertTrue(MarkdownImage.objects.filter(pk=image.pk).exists())

        MarkdownImageUsage.objects.all().delete()
        self.assertEqual(scan_model_markdown(PageTemplate, ["content_md"]), 1)

        template.delete()
        self.assertFalse(MarkdownImage.objects.filter(pk=image.pk).exists())

    def test_a_link_in_a_template_is_not_a_wanted_page(self):
        self.make_template(content_md="See [[Nowhere]].")
        self.assertEqual(wanted_pages(get_instance_settings()), [])

    def test_a_template_is_not_found_by_the_search(self):
        self.make_template(content_md="A unique zebra word.")
        response = self.client.get(reverse("search"), {"q": "zebra"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["results"], [])


class PageButtonTests(TemplateTestMixin, MultilingualTestCase):
    """The "Make a template" button of the form of a page."""

    def setUp(self):
        super().setUp()
        make_settings(default_language="en")
        self.login_admin()
        self.tag = Tag.objects.create(name="People")
        self.page = Page.objects.create(
            title="Mara",
            slug="mara",
            content_md="Mara sails.",
            type=Page.TYPE_PERSON,
            icon="ra-player",
        )
        self.page.tags.add(self.tag)
        store(self.page, "fr", {"title": "Mara FR", "content_md": "Mara navigue."})
        self.change_url = reverse("admin:pages_page_change", args=[self.page.pk])

    def button_url(self):
        html = self.client.get(self.change_url).content.decode()
        match = re.search(r'href="([^"]*make_template_from_page[^"]*)"', html)
        self.assertIsNotNone(match, "no button on the form of the page")
        return match.group(1)

    def test_the_form_of_a_page_has_the_button(self):
        self.button_url()

    def test_the_button_opens_a_template_filled_from_the_page(self):
        response = self.client.get(self.button_url())
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.url,
            f"{reverse('admin:pages_pagetemplate_add')}?from_page={self.page.pk}",
        )
        form_page = self.client.get(response.url)
        initial = form_page.context["adminform"].form.initial
        self.assertEqual(initial["name"], "Mara")
        self.assertEqual(initial["content_md"], "Mara sails.")
        self.assertEqual(initial["type"], Page.TYPE_PERSON)
        self.assertEqual(initial["icon"], "ra-player")
        self.assertEqual(initial["tags"], [self.tag.pk])
        self.assertEqual(initial["tr_fr_name"], "Mara FR")
        self.assertEqual(initial["tr_fr_content_md"], "Mara navigue.")
        self.assertFalse(PageTemplate.objects.exists())  # nothing made by the click

    def test_saving_that_form_makes_the_template_with_its_translations(self):
        url = f"{reverse('admin:pages_pagetemplate_add')}?from_page={self.page.pk}"
        html = self.client.get(url).content.decode()
        response = self.client.post(url, form_data(html, name="Sailor"))
        self.assertEqual(response.status_code, 302, getattr(response, "context", None))
        template = PageTemplate.objects.get()
        self.assertEqual(template.name, "Sailor")
        self.assertEqual(template.content_md, "Mara sails.")
        self.assertEqual(
            texts_of(template, "fr"), {"name": "Mara FR", "content_md": "Mara navigue."}
        )

    def test_the_name_is_free_when_the_title_is_taken(self):
        self.make_template(name="Mara")
        url = f"{reverse('admin:pages_pagetemplate_add')}?from_page={self.page.pk}"
        initial = self.client.get(url).context["adminform"].form.initial
        self.assertEqual(initial["name"], "Mara (2)")

    def test_an_unknown_page_gives_the_plain_form(self):
        for value in ("999", "abc"):
            with self.subTest(value=value):
                url = f"{reverse('admin:pages_pagetemplate_add')}?from_page={value}"
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertNotIn(
                    "content_md", response.context["adminform"].form.initial
                )

    def test_a_page_is_not_copied_for_an_account_that_may_not_see_pages(self):
        editor = get_user_model().objects.create_user("ed", "e@example.com", "pw")
        editor.is_staff = True
        editor.save()
        editor.user_permissions.set(
            Permission.objects.filter(
                content_type__app_label="pages",
                codename__in=["add_pagetemplate", "view_pagetemplate"],
            )
        )
        self.client.force_login(editor)
        url = f"{reverse('admin:pages_pagetemplate_add')}?from_page={self.page.pk}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("content_md", response.context["adminform"].form.initial)
        self.assertNotContains(response, "Mara sails.")

    def test_the_address_of_the_button_is_closed_without_the_right(self):
        url = self.button_url()
        self.assertEqual(self.client.get(url).status_code, 302)
        editor = get_user_model().objects.create_user("ed", "e@example.com", "pw")
        editor.is_staff = True
        editor.save()
        editor.user_permissions.set(
            Permission.objects.filter(
                content_type__app_label="pages",
                codename__in=["view_page", "change_page"],
            )
        )
        self.client.force_login(editor)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_no_button_without_the_right_to_add_templates(self):
        editor = get_user_model().objects.create_user("ed", "e@example.com", "pw")
        editor.is_staff = True
        editor.save()
        editor.user_permissions.set(
            Permission.objects.filter(
                content_type__app_label="pages",
                codename__in=["view_page", "change_page"],
            )
        )
        self.client.force_login(editor)
        html = self.client.get(self.change_url).content.decode()
        self.assertNotIn("make_template_from_page", html)
