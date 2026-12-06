from django import template

from setup.forms import INPUT_CLASS

register = template.Library()


@register.filter
def styled(field):
    """Renders a form field with the look of the sign-in pages (their forms come from allauth)."""
    return field.as_widget(attrs={"class": INPUT_CLASS})
