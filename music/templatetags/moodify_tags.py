import json

from django import template

register = template.Library()


@register.filter
def grad(value):
    """Pick one of 6 fallback gradients for covers without artwork."""
    try:
        return int(value) % 6
    except (TypeError, ValueError):
        return 0


@register.filter
def duration(seconds):
    m, s = divmod(int(seconds or 0), 60)
    return f"{m}:{s:02d}"


@register.filter
def song_json(song):
    """JSON for a data-song attribute; Django's autoescape makes it attribute-safe."""
    return json.dumps(song.to_dict())
