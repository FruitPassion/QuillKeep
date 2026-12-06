"""Addresses when the multilingual module is on: the public pages start with the language.

``/fr/kingdom/``, ``/en/kingdom/``. The routes without a language (admin, accounts, setup,
JSON endpoints) are the same as in ``quillkeep.urls``. The middleware picks this module for the
requests of an instance where the module is on, rather than the prefix being switched at run
time: Django keeps the reversed addresses of each language, and those would not follow.
"""

from django.conf.urls.i18n import i18n_patterns

from quillkeep.urls import localized, media, shared

urlpatterns = shared() + i18n_patterns(*localized()) + media()
