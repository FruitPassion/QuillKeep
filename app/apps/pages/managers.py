from django.db.models import Exists, OuterRef

from multilingual.query import TranslatableQuerySet


class PageQuerySet(TranslatableQuerySet):
    def published(self):
        return self.filter(is_published=True)

    def reachable(self):
        """The published pages whose address answers: under an unpublished page it says 404."""
        unpublished_above = self.model.objects.filter(
            tree_id=OuterRef("tree_id"),
            lft__lt=OuterRef("lft"),
            rght__gt=OuterRef("rght"),
            is_published=False,
        )
        return self.published().exclude(Exists(unpublished_above))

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
