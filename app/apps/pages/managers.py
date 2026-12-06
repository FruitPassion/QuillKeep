from multilingual.query import TranslatableQuerySet


class PageQuerySet(TranslatableQuerySet):
    def published(self):
        return self.filter(is_published=True)

    def with_visibility_relations(self):
        return self.select_related("nav_group").prefetch_related(
            "allowed_groups", "allowed_users"
        )

    def visible_for_user(self, user):
        """The published pages ``user`` may see (a list)."""
        from pages import access

        visible = access.visible_page_ids(user)
        return [
            p for p in self.published().select_related("nav_group") if p.pk in visible
        ]
