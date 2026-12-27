import json
from django.conf import settings


def moodify(request):
    """Gives every template the user's liked-song ids and Spotify connection status."""
    liked = []
    spotify_account = None
    if request.user.is_authenticated:
        liked = list(request.user.liked_songs.values_list("song_id", flat=True))
        spotify_account = getattr(request.user, "spotify", None)

    return {
        "liked_ids_json": json.dumps(liked),
        "spotify_account": spotify_account,
        "spotify_configured": bool(getattr(settings, "SPOTIFY_CLIENT_ID", "").strip()),
    }

