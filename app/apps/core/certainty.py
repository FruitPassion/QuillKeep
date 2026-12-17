from django.utils.translation import gettext_lazy as _

# How sure the wiki is of what a page, or a version of a passage, says. Confirmed is the default
# and has no mark.
CONFIRMED = ""
PROBABLE = "probable"
SPECULATIVE = "speculative"
RUMOUR = "rumour"

CERTAINTY_CHOICES = [
    (CONFIRMED, _("Confirmed")),
    (PROBABLE, _("Probable")),
    (SPECULATIVE, _("Speculative")),
    (RUMOUR, _("Rumour")),
]

# The levels that are marked (the words of ``:::pov Narrator | rumour``).
MARKED_LEVELS = (PROBABLE, SPECULATIVE, RUMOUR)
