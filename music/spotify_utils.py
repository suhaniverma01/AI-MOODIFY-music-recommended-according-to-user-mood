"""Small helpers for Spotify track URIs (no Django model imports, so models.py can use them)."""
import re

_TRACK_RE = re.compile(
    r"(?:spotify:track:|open\.spotify\.com/(?:intl-[a-zA-Z-]+/)?track/)([A-Za-z0-9]{22})"
)
_BARE_ID_RE = re.compile(r"^[A-Za-z0-9]{22}$")


def normalize_spotify_uri(value: str) -> str:
    """Turn a Spotify track URI, open.spotify.com link or bare 22-char ID into 'spotify:track:<id>'.

    Returns "" when the value is empty or is not a recognisable Spotify track reference.
    """
    value = (value or "").strip()
    if not value:
        return ""
    match = _TRACK_RE.search(value)
    if match:
        return f"spotify:track:{match.group(1)}"
    if _BARE_ID_RE.match(value):
        return f"spotify:track:{value}"
    return ""
