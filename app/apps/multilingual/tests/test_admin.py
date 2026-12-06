from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse

from maps.models import Map, MapMarker
from multilingual.models import Translation
from multilingual.services import store, texts_of
from multilingual.tests.forms import form_data
from pages.models import NavGroup, Page, Relation, Tag
from setup.models import InstanceSettings
from setup.tests.utils import InstanceTestCase, MultilingualTestCase, make_settings
from timeline.models import Calendar, CalendarMonth


class AdminTestCase(MultilingualTestCase):
    def setUp(self):
        super().setUp()
        make_settings(default_language="en")
        user = get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(user)
        self.page = Page.objects.create(
            title="Keep", slug="keep", content_md="The keep."
        )

    def change_url(self, obj, app=None):
        label = type(obj)._meta
        return reverse(
            f"admin:{label.app_label}_{label.model_name}_change", args=[obj.pk]
        )

    def open(self, obj):
        response = self.client.get(self.change_url(obj))
        self.assertEqual(response.status_code, 200)
        return response

    def save(self, obj, **changes):
        html = self.open(obj).content.decode()
        response = self.client.post(self.change_url(obj), form_data(html, **changes))
        if response.status_code != 302:  # show what the form did not accept
            forms = [response.context["adminform"].form]
            forms += [fs.formset for fs in response.context["inline_admin_formsets"]]
            self.fail(f"{response.status_code}: {[f.errors for f in forms]}")
        return response


class PageFormTests(AdminTestCase):
    def test_the_fields_of_the_other_languages(self):
        html = self.open(self.page).content.decode()
        self.assertIn('name="tr_fr_title"', html)
        self.assertIn('name="tr_fr_content_md"', html)
        self.assertNotIn("tr_en_", html)  # English is the main language
        self.assertIn("data-markdown-editor", html)

    def test_the_main_language_is_the_one_of_the_site(self):
        make_settings(default_language="fr")
        html = self.open(self.page).content.decode()
        self.assertIn('name="tr_en_title"', html)
        self.assertNotIn("tr_fr_", html)

    def test_a_tab_for_each_language(self):
        response = self.open(self.page)
        titles = [
            str(title) for title, _options in response.context["adminform"].fieldsets
        ]
        self.assertTrue(any("Français" in title for title in titles), titles)

    def test_nothing_when_the_module_is_off(self):
        make_settings(multilingual_enabled=False)
        html = self.open(self.page).content.decode()
        self.assertNotIn("tr_fr_", html)

    def test_the_stored_translation_is_shown(self):
        store(self.page, "fr", {"title": "Donjon", "content_md": "Le donjon."})
        response = self.open(self.page)
        form = response.context["adminform"].form
        self.assertEqual(form.initial["tr_fr_title"], "Donjon")
        self.assertEqual(form.initial["tr_fr_content_md"], "Le donjon.")
        self.assertContains(response, "Donjon")

    def test_saving_stores_the_translation_and_leaves_the_texts(self):
        self.save(self.page, tr_fr_title="Donjon", tr_fr_content_md="Le donjon.")
        self.assertEqual(
            texts_of(self.page, "fr"), {"title": "Donjon", "content_md": "Le donjon."}
        )
        self.page.refresh_from_db()
        self.assertEqual((self.page.title, self.page.content_md), ("Keep", "The keep."))

    def test_emptying_a_field_removes_the_translation_of_it(self):
        store(self.page, "fr", {"title": "Donjon", "content_md": "Le donjon."})
        self.save(self.page, tr_fr_content_md="")
        self.assertEqual(texts_of(self.page, "fr"), {"title": "Donjon"})
        self.save(self.page, tr_fr_title="")
        self.assertFalse(Translation.objects.filter(object_id=self.page.pk).exists())

    def test_the_main_texts_can_still_be_edited(self):
        self.save(self.page, title="Fortress", tr_fr_title="Forteresse")
        self.page.refresh_from_db()
        self.assertEqual(self.page.title, "Fortress")
        self.assertEqual(texts_of(self.page, "fr")["title"], "Forteresse")

    def test_a_translation_is_not_the_main_text_after_a_save(self):
        # The form shows the main texts, never the ones of the cookie language.
        self.client.cookies["django_language"] = "fr"
        store(self.page, "fr", {"title": "Donjon"})
        html = self.open(self.page).content.decode()
        self.assertIn('value="Keep"', html)

    def test_a_new_page_can_be_created_with_its_translation(self):
        response = self.client.get(reverse("admin:pages_page_add"))
        data = form_data(
            response.content.decode(),
            title="Tower",
            slug="tower",
            type="place",
            tr_fr_title="Tour",
        )
        response = self.client.post(reverse("admin:pages_page_add"), data)
        self.assertEqual(response.status_code, 302, getattr(response, "context", None))
        tower = Page.objects.get(slug="tower")
        self.assertEqual(texts_of(tower, "fr"), {"title": "Tour"})

    def test_translations_are_kept_when_the_module_is_off(self):
        store(self.page, "fr", {"title": "Donjon"})
        make_settings(multilingual_enabled=False)
        html = self.client.get(self.change_url(self.page)).content.decode()
        response = self.client.post(
            self.change_url(self.page), form_data(html, title="Fortress")
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(texts_of(self.page, "fr"), {"title": "Donjon"})


class OtherModelsTests(AdminTestCase):
    def test_tag_and_group(self):
        tag = Tag.objects.create(name="Fortress", slug="fortress")
        self.save(tag, tr_fr_name="Forteresse")
        self.assertEqual(texts_of(tag, "fr"), {"name": "Forteresse"})
        group = NavGroup.objects.create(name="World", order=1)
        self.save(group, tr_fr_name="Monde")
        self.assertEqual(texts_of(group, "fr"), {"name": "Monde"})

    def test_a_relation_is_translated_as_a_row_of_the_page(self):
        other = Page.objects.create(title="Tower", slug="tower", content_md="x")
        relation = Relation.objects.create(
            source=self.page, target=other, type="ally", description="Old allies"
        )
        html = self.open(self.page).content.decode()
        self.assertIn("tr_fr_description", html)
        prefix = next(
            name.rsplit("-", 1)[0]
            for name in form_data(html)
            if name.endswith("-tr_fr_description") and "__prefix__" not in name
        )
        self.save(self.page, **{f"{prefix}-tr_fr_description": "Vieux allies"})
        self.assertEqual(texts_of(relation, "fr"), {"description": "Vieux allies"})

    def test_months_of_a_calendar(self):
        calendar = Calendar.objects.create(name="Reckoning", slug="reckoning")
        month = CalendarMonth.objects.create(
            calendar=calendar, order=1, name="Firstmonth", length_days=30
        )
        html = self.open(calendar).content.decode()
        data = form_data(html)
        name = next(
            n for n in data if n.endswith("-tr_fr_name") and "__prefix__" not in n
        )
        self.save(calendar, **{name: "Premier mois"})
        self.assertEqual(texts_of(month, "fr"), {"name": "Premier mois"})
        # The calendar itself has its own tab.
        self.save(calendar, tr_fr_name="Compte")
        self.assertEqual(texts_of(calendar, "fr"), {"name": "Compte"})
        self.assertEqual(texts_of(month, "fr"), {"name": "Premier mois"})

    def test_a_new_row_gets_its_translation(self):
        calendar = Calendar.objects.create(name="Reckoning", slug="reckoning")
        html = self.open(calendar).content.decode()
        data = form_data(html)
        prefix = next(n.rsplit("-", 1)[0] for n in data if n.endswith("-TOTAL_FORMS"))
        new = {
            f"{prefix}-TOTAL_FORMS": "1",
            f"{prefix}-0-order": "1",
            f"{prefix}-0-name": "Firstmonth",
            f"{prefix}-0-length_days": "30",
            f"{prefix}-0-tr_fr_name": "Premier mois",
        }
        response = self.client.post(self.change_url(calendar), form_data(html, **new))
        self.assertEqual(response.status_code, 302)
        month = CalendarMonth.objects.get(calendar=calendar)
        self.assertEqual(texts_of(month, "fr"), {"name": "Premier mois"})

    def test_markers_of_a_map(self):
        game_map = Map.objects.create(
            title="Veyra", slug="veyra", image="maps/v.webp", width_px=10, height_px=10
        )
        marker = MapMarker.objects.create(
            map=game_map, title="Harbour", x=1, y=1, description="A port."
        )
        html = self.open(game_map).content.decode()
        names = [n for n in form_data(html) if n.endswith("-tr_fr_title")]
        self.assertTrue(names)
        self.assertTrue(any(n.endswith("-tr_fr_description") for n in form_data(html)))
        self.save(game_map, **{names[0]: "Port"})
        self.assertEqual(texts_of(marker, "fr"), {"title": "Port"})

    def test_a_deleted_row_loses_its_translations(self):
        calendar = Calendar.objects.create(name="Reckoning", slug="reckoning")
        month = CalendarMonth.objects.create(
            calendar=calendar, order=1, name="Firstmonth", length_days=30
        )
        store(month, "fr", {"name": "Premier mois"})
        html = self.open(calendar).content.decode()
        data = form_data(html)
        delete = next(n for n in data if n.endswith("-id") and "__prefix__" not in n)
        data[delete.rsplit("-", 1)[0] + "-DELETE"] = "on"
        self.client.post(self.change_url(calendar), data)
        self.assertFalse(CalendarMonth.objects.exists())
        self.assertFalse(Translation.objects.filter(language="fr").exists())


class InstanceSettingsTests(InstanceTestCase):
    def setUp(self):
        make_settings(
            default_language="en", multilingual_enabled=True, site_name="The Keep"
        )
        user = get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(user)
        self.url = reverse("admin:setup_instancesettings_change", args=[1])

    def test_the_identity_can_be_translated(self):
        html = self.client.get(self.url).content.decode()
        for name in ("site_name", "tagline", "meta_description", "footer_text"):
            self.assertIn(f'name="tr_fr_{name}"', html)
        data = form_data(html, tr_fr_site_name="Le Donjon", tr_fr_tagline="Un wiki")
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 302, getattr(response, "context", None))
        row = InstanceSettings.load()
        self.assertEqual(
            texts_of(row, "fr"), {"site_name": "Le Donjon", "tagline": "Un wiki"}
        )
        self.assertEqual(row.site_name, "The Keep")

    @override_settings(INSTANCE_OVERRIDES={"site_name": "Forced"})
    def test_what_the_environment_fixes_is_not_offered(self):
        html = self.client.get(self.url).content.decode()
        self.assertNotIn("tr_fr_site_name", html)
        self.assertIn("tr_fr_tagline", html)

    def test_off_there_is_nothing(self):
        make_settings(multilingual_enabled=False)
        self.assertNotIn("tr_fr_", self.client.get(self.url).content.decode())


class LanguageChangeWarningTests(InstanceTestCase):
    def setUp(self):
        make_settings(default_language="en", multilingual_enabled=True)
        user = get_user_model().objects.create_superuser("root", "r@example.com", "pw")
        self.client.force_login(user)
        self.url = reverse("admin:setup_instancesettings_change", args=[1])

    def change_language(self):
        html = self.client.get(self.url).content.decode()
        return self.client.post(
            self.url, form_data(html, default_language="fr"), follow=True
        )

    def warnings(self, response):
        return [
            str(m) for m in response.context["messages"] if "site language" in str(m)
        ]

    def test_no_warning_without_translations(self):
        self.assertEqual(self.warnings(self.change_language()), [])

    def test_warning_when_translations_exist(self):
        page = Page.objects.create(title="Keep", slug="keep", content_md="x")
        store(page, "fr", {"title": "Donjon"})
        self.assertEqual(len(self.warnings(self.change_language())), 1)
