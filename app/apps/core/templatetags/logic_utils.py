from django import template

register = template.Library()


@register.filter
def in_set(value, seq):
    """Return True if value is in seq (list, tuple, set, QuerySet, ValuesList, etc.)."""
    if seq is None:
        return False
    try:
        return value in seq
    except TypeError:
        # ex: seq isn't iterable
        return False


@register.filter
def eq(a, b):
    """Return True if a is equal to b."""
    return a == b
