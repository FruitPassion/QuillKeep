"""Querysets that translate what they fetch (when a translation language is active).

``QuerySet._fetch_all`` is where every evaluation ends: ``get()``, iteration, ``in_bulk``,
related managers, prefetches. So the views and templates need no change to show translated texts,
and the code that saves objects (the admin) never sees translations: no language is active there.
Not touched on purpose: ``values()``, ``values_list()`` and ``iterator()``, which build no
instances (the navigation and the search read the translations themselves).
"""

from django.db import models
from django.db.models.query import ModelIterable
from mptt.managers import TreeManager
from mptt.querysets import TreeQuerySet

from . import context


class TranslatableQuerySetMixin:
    def _fetch_all(self):
        fresh = self._result_cache is None
        super()._fetch_all()
        if (
            fresh
            and (language := context.active())
            and issubclass(self._iterable_class, ModelIterable)
        ):
            from .apply import apply_translations

            apply_translations(self._result_cache, language)


class TranslatableQuerySet(TranslatableQuerySetMixin, models.QuerySet):
    pass


class TranslatableTreeQuerySet(TranslatableQuerySetMixin, TreeQuerySet):
    pass


TranslatableManager = models.Manager.from_queryset(TranslatableQuerySet)
# For the models of django-mptt: ``get_children()``, ``get_ancestors()``... go through the tree manager.
TranslatableTreeManager = TreeManager.from_queryset(TranslatableTreeQuerySet)
