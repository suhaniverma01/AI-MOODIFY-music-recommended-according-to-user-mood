"""Query helpers shared by the page views and the JSON API."""
from django.db.models import Q

from .models import Playlist, Song, UserPreference


def base_songs():
    return Song.objects.select_related(
        "artist", "album", "genre", "category", "language_ref"
    ).prefetch_related("moods", "artists")


def filter_songs(
    qs, q="", mood="", genre="", language="", category="", movie="", artist="", year=""
):
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(artist__name__icontains=q)
            | Q(artists__name__icontains=q)
            | Q(album__name__icontains=q)
            | Q(genre__name__icontains=q)
            | Q(moods__name__icontains=q)
            | Q(movie_name__icontains=q)
            | Q(singer__icontains=q)
            | Q(composer__icontains=q)
            | Q(category__name__icontains=q)
        )
    if mood:
        qs = qs.filter(moods__slug=mood)
    if genre:
        qs = qs.filter(genre__slug=genre)
    if language:
        qs = qs.filter(
            Q(language=language)
            | Q(language_ref__code=language)
            | Q(language_ref__slug=language)
        )
    if category:
        qs = qs.filter(Q(category__slug=category) | Q(category__name__iexact=category))
    if movie:
        qs = qs.filter(movie_name__icontains=movie)
    if artist:
        qs = qs.filter(Q(artist__name__icontains=artist) | Q(artists__name__icontains=artist))
    if year:
        try:
            qs = qs.filter(release_date__year=int(year))
        except (ValueError, TypeError):
            pass
    return qs.distinct()


def visible_playlists(user):
    return Playlist.objects.filter(Q(user=user) | Q(is_featured=True)).distinct()


def prefs_for(user):
    obj, _ = UserPreference.objects.get_or_create(user=user)
    return obj


def preference_songs(user):
    """Songs matching the user's saved moods/genres/categories (plain DB filter, not ML)."""
    moods = user.preferred_moods.all()
    genres = user.preferred_genres.all()
    
    cats = []
    if hasattr(user, "preference"):
        cats = user.preference.preferred_categories.all()

    q_filter = Q()
    if moods.exists():
        q_filter |= Q(moods__in=moods)
    if genres.exists():
        q_filter |= Q(genre__in=genres)
    if cats and cats.exists():
        q_filter |= Q(category__in=cats)

    if not q_filter:
        return base_songs().none()
    return base_songs().filter(q_filter).distinct()


def recent_songs(user, limit=20):
    rows = user.history.select_related(
        "song__artist", "song__album", "song__genre", "song__category"
    ).prefetch_related("song__moods", "song__artists")[:limit]
    return [r.song for r in rows]
