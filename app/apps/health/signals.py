from django.db.models.signals import post_delete, post_save

from core import versions
from health.models import IgnoredTitle

for _signal in (post_save, post_delete):
    _signal.connect(
        versions.ignored_titles.bump,
        sender=IgnoredTitle,
        dispatch_uid=f"ignored-title-{id(_signal)}",
    )
