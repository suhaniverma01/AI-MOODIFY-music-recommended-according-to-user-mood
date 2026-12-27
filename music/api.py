"""JSON REST API endpoints used by the frontend and external API clients.

Includes:
- Music & Catalog: /api/songs/, /api/songs/<id>/, /api/search/, /api/moods/
- Categories & Languages: /api/categories/, /api/languages/
- Artists & Albums: /api/artists/, /api/artists/<id>/, /api/albums/, /api/albums/<id>/
- User Library: /api/library/, /api/playlists/, /api/playlists/<id>/songs/, /api/history/
- AI/ML Mood Detection: /api/predict-mood/
- AI/ML Music Recommendations:
    /api/recommendations/mood/
    /api/recommendations/personalized/
    /api/recommendations/similar/<song_id>/
- REST Authentication & Profile:
    /api/register/, /api/login/, /api/logout/, /api/profile/
"""
import json
from functools import wraps

from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST, require_GET

from .models import (
    Album, Artist, FollowedArtist, Genre, LikedSong, ListeningHistory, Mood,
    MusicCategory, MusicLanguage, Playlist, PlaylistSong, SavedAlbum, Song,
    User, UserPreference
)
from .services import base_songs, filter_songs, preference_songs, recent_songs, visible_playlists
from recommendations.mood_classifier import predict_mood
from recommendations.recommendation_model import (
    recommend_by_mood, recommend_personalized, recommend_similar_songs
)


def api_login(view):
    """Ensure user is authenticated before accessing endpoint."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Authentication required"}, status=401)
        return view(request, *args, **kwargs)
    return wrapper


def body(request):
    """Safely parse incoming JSON or form request body."""
    if request.content_type == "application/json" or (request.body and request.body.startswith(b"{")):
        try:
            return json.loads(request.body.decode("utf-8") or "{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}
    if request.POST:
        return request.POST.dict()
    return {}


def int_or_none(v):
    """Safely cast integer parameter."""
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# =====================================================================
# AI / ML MODULE ENDPOINTS
# =====================================================================

@csrf_exempt
@require_POST
def predict_mood_api(request):
    """AI/ML Module 1: Predict mood from user-provided descriptive text."""
    data = body(request)
    user_text = data.get("text", "")
    if not user_text and "text" in request.POST:
        user_text = request.POST.get("text", "")

    user_text = str(user_text).strip()
    if not user_text:
        return JsonResponse({"error": "Text is required for mood prediction"}, status=400)

    try:
        prediction = predict_mood(user_text)
        return JsonResponse(prediction, status=200)
    except Exception as e:
        return JsonResponse({"error": f"Prediction failed: {str(e)}"}, status=500)


@require_GET
def mood_recommendations_api(request):
    """AI/ML Module 2: Recommend songs based on detected or selected mood."""
    mood_slug = request.GET.get("mood", "").strip()
    if not mood_slug:
        return JsonResponse({"error": "Parameter 'mood' is required"}, status=400)

    category = request.GET.get("category", "").strip() or None
    language = request.GET.get("language", "").strip() or None
    limit = min(int_or_none(request.GET.get("limit")) or 20, 50)
    try:
        result = recommend_by_mood(mood_slug, limit=limit, category=category, language=language)
        return JsonResponse(result, status=200)
    except Exception as e:
        return JsonResponse({"error": f"Recommendation failed: {str(e)}"}, status=500)


@api_login
@require_GET
def personalized_recommendations_api(request):
    """AI/ML Module 3: Content-based personalized recommendations."""
    limit = min(int_or_none(request.GET.get("limit")) or 20, 50)
    try:
        songs = recommend_personalized(request.user, limit=limit)
        return JsonResponse({"count": len(songs), "songs": songs}, status=200)
    except Exception as e:
        return JsonResponse({"error": f"Personalized recommendation failed: {str(e)}"}, status=500)


@require_GET
def similar_songs_api(request, song_id):
    """Recommend similar songs based on metadata similarity to a given song."""
    limit = min(int_or_none(request.GET.get("limit")) or 10, 30)
    try:
        songs = recommend_similar_songs(song_id, limit=limit)
        return JsonResponse({"song_id": song_id, "count": len(songs), "songs": songs}, status=200)
    except Exception as e:
        return JsonResponse({"error": f"Similar songs recommendation failed: {str(e)}"}, status=500)


# =====================================================================
# REST AUTHENTICATION & PROFILE ENDPOINTS
# =====================================================================

@csrf_exempt
@require_POST
def api_register(request):
    """Register a new user account via API."""
    data = body(request)
    username = data.get("username", "").strip()
    email = data.get("email", "").strip()
    password = data.get("password", "").strip()

    if not username or not email or not password:
        return JsonResponse({"error": "Username, email, and password are required"}, status=400)

    if User.objects.filter(username=username).exists():
        return JsonResponse({"error": "A user with that username already exists"}, status=400)

    if User.objects.filter(email=email).exists():
        return JsonResponse({"error": "A user with that email already exists"}, status=400)

    user = User.objects.create_user(username=username, email=email, password=password)
    UserPreference.objects.get_or_create(user=user)
    auth_login(request, user)

    return JsonResponse({
        "ok": True,
        "message": "User registered successfully",
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "display_name": user.display_name,
        }
    }, status=201)


@csrf_exempt
@require_POST
def api_login_view(request):
    """Authenticate and log in user via API."""
    data = body(request)
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()

    if not username or not password:
        return JsonResponse({"error": "Username and password are required"}, status=400)

    user = authenticate(request, username=username, password=password)
    if user is None:
        return JsonResponse({"error": "Invalid username or password"}, status=401)

    auth_login(request, user)
    return JsonResponse({
        "ok": True,
        "message": "Logged in successfully",
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "display_name": user.display_name,
            "avatar": user.avatar,
        }
    }, status=200)


@csrf_exempt
@require_POST
def api_logout_view(request):
    """Log out current user via API."""
    auth_logout(request)
    return JsonResponse({"ok": True, "message": "Logged out successfully"}, status=200)


@api_login
@require_GET
def api_profile(request):
    """Retrieve profile and preferences for the authenticated user."""
    u = request.user
    return JsonResponse({
        "id": u.id,
        "username": u.username,
        "email": u.email,
        "display_name": u.display_name,
        "avatar": u.avatar,
        "preferred_genres": [g.name for g in u.preferred_genres.all()],
        "preferred_moods": [m.name for m in u.preferred_moods.all()],
        "stats": {
            "liked_songs": u.liked_songs.count(),
            "playlists": u.playlists.count(),
            "followed_artists": u.followed_artists.count(),
            "history_count": u.history.count(),
        }
    }, status=200)


# =====================================================================
# CORE MUSIC & CATALOG ENDPOINTS
# =====================================================================

@api_login
def songs(request):
    g = request.GET
    qs = preference_songs(request.user) if g.get("for_me") else base_songs()
    qs = filter_songs(
        qs,
        q=g.get("q", "").strip(),
        mood=g.get("mood", ""),
        genre=g.get("genre", ""),
        language=g.get("language", ""),
        category=g.get("category", ""),
        movie=g.get("movie", ""),
        artist=g.get("artist", ""),
        year=g.get("year", ""),
    )
    if g.get("ordering") == "new":
        qs = qs.order_by("-created_at")
    elif g.get("ordering") == "title":
        qs = qs.order_by("title")
    else:
        qs = qs.order_by("-popularity")

    limit = min(int_or_none(g.get("limit")) or 50, 100)
    items = [s.to_dict() for s in qs[:limit]]
    return JsonResponse({"count": len(items), "results": items})


@api_login
def song_detail(request, pk):
    return JsonResponse(get_object_or_404(base_songs(), pk=pk).to_dict())


@api_login
def categories(request):
    """List all music categories (Bollywood, K-pop, Hindi, Regional, International)."""
    items = [
        {
            "id": c.id,
            "name": c.name,
            "slug": c.slug,
            "description": c.description,
            "icon": c.icon,
            "cover": c.cover_source,
            "song_count": c.songs.count(),
        }
        for c in MusicCategory.objects.all()
    ]
    return JsonResponse({"results": items})


@api_login
def languages(request):
    """List all supported music languages."""
    items = [
        {"id": l.id, "name": l.name, "code": l.code, "native_name": l.native_name}
        for l in MusicLanguage.objects.all()
    ]
    return JsonResponse({"results": items})


@api_login
def artists(request):
    """List and filter artists."""
    q = request.GET.get("q", "").strip()
    cat = request.GET.get("category", "")
    atype = request.GET.get("type", "")
    
    qs = Artist.objects.all()
    if q:
        qs = qs.filter(name__icontains=q)
    if cat:
        qs = qs.filter(songs__category__slug=cat)
    if atype:
        qs = qs.filter(artist_type=atype)
        
    items = [
        {
            "id": a.id,
            "name": a.name,
            "image": a.cover_source,
            "country": a.country,
            "type": a.artist_type,
            "description": a.bio,
        }
        for a in qs.distinct()[:50]
    ]
    return JsonResponse({"results": items})


@api_login
def artist_detail_api(request, pk):
    """Single artist detail with songs and albums."""
    a = get_object_or_404(Artist, pk=pk)
    top_songs = [s.to_dict() for s in base_songs().filter(Q(artist=a) | Q(artists=a)).distinct().order_by("-popularity")[:15]]
    albums = [
        {"id": alb.id, "name": alb.name, "cover": alb.cover_source, "type": alb.album_type, "release_date": str(alb.release_date)}
        for alb in a.albums.all()
    ]
    return JsonResponse({
        "id": a.id,
        "name": a.name,
        "image": a.cover_source,
        "country": a.country,
        "type": a.artist_type,
        "biography": a.bio,
        "top_songs": top_songs,
        "albums": albums,
    })


@api_login
def albums(request):
    """List and filter albums."""
    q = request.GET.get("q", "").strip()
    cat = request.GET.get("category", "")
    
    qs = Album.objects.select_related("artist", "category")
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(artist__name__icontains=q))
    if cat:
        qs = qs.filter(category__slug=cat)
        
    items = [
        {
            "id": alb.id,
            "name": alb.name,
            "artist": alb.artist.name,
            "artist_id": alb.artist_id,
            "cover": alb.cover_source,
            "category": alb.category.name if alb.category_id else "",
            "type": alb.album_type,
            "release_date": str(alb.release_date),
        }
        for alb in qs[:50]
    ]
    return JsonResponse({"results": items})


@api_login
def album_detail_api(request, pk):
    """Single album detail with tracklist."""
    alb = get_object_or_404(Album.objects.select_related("artist", "category"), pk=pk)
    tracks = [s.to_dict() for s in base_songs().filter(album=alb).order_by("created_at")]
    return JsonResponse({
        "id": alb.id,
        "name": alb.name,
        "artist": alb.artist.name,
        "artist_id": alb.artist_id,
        "cover": alb.cover_source,
        "category": alb.category.name if alb.category_id else "",
        "type": alb.album_type,
        "release_date": str(alb.release_date),
        "description": alb.description,
        "tracks": tracks,
    })


@api_login
def search(request):
    q = request.GET.get("q", "").strip()
    if not q:
        return JsonResponse({"songs": [], "artists": [], "albums": [], "genres": [], "categories": [], "playlists": []})
        
    cat = request.GET.get("category", "")
    mood = request.GET.get("mood", "")
    genre = request.GET.get("genre", "")
    lang = request.GET.get("language", "")

    matching_songs = filter_songs(base_songs(), q=q, mood=mood, genre=genre, language=lang, category=cat)[:25]
    
    return JsonResponse({
        "songs": [s.to_dict() for s in matching_songs],
        "artists": [
            {"id": a.id, "name": a.name, "image": a.cover_source, "country": a.country, "type": a.artist_type}
            for a in Artist.objects.filter(name__icontains=q)[:10]
        ],
        "albums": [
            {"id": a.id, "name": a.name, "artist": a.artist.name, "cover": a.cover_source, "type": a.album_type}
            for a in Album.objects.filter(name__icontains=q).select_related("artist")[:10]
        ],
        "categories": [
            {"id": c.id, "name": c.name, "slug": c.slug, "cover": c.cover_source}
            for c in MusicCategory.objects.filter(name__icontains=q)
        ],
        "genres": [{"id": g.id, "name": g.name, "slug": g.slug} for g in Genre.objects.filter(name__icontains=q)],
        "playlists": [
            {"id": p.id, "name": p.name, "cover": p.cover_source}
            for p in visible_playlists(request.user).filter(name__icontains=q)[:10]
        ],
    })


@api_login
def moods(request):
    return JsonResponse({"results": [
        {"id": m.id, "name": m.name, "slug": m.slug, "category": m.category, "description": m.description,
         "icon": m.icon, "artwork": m.cover_source} for m in Mood.objects.all()
    ]})


LIB_ACTIONS = {
    "like": (LikedSong, "song", Song), "unlike": (LikedSong, "song", Song),
    "follow_artist": (FollowedArtist, "artist", Artist), "unfollow_artist": (FollowedArtist, "artist", Artist),
    "save_album": (SavedAlbum, "album", Album), "unsave_album": (SavedAlbum, "album", Album),
}


@api_login
@require_http_methods(["GET", "POST"])
def library(request):
    u = request.user
    if request.method == "GET":
        return JsonResponse({
            "liked": list(u.liked_songs.values_list("song_id", flat=True)),
            "followed_artists": list(u.followed_artists.values_list("artist_id", flat=True)),
            "saved_albums": list(u.saved_albums.values_list("album_id", flat=True)),
            "recent": [s.to_dict() for s in recent_songs(u, 20)],
        })
    data = body(request)
    action, obj_id = data.get("action"), int_or_none(data.get("id"))
    if action not in LIB_ACTIONS or obj_id is None:
        return JsonResponse({"error": "Invalid action or id"}, status=400)
    model, field, target = LIB_ACTIONS[action]
    obj = get_object_or_404(target, pk=obj_id)
    if action in ("like", "follow_artist", "save_album"):
        model.objects.get_or_create(user=u, **{field: obj})
    else:
        model.objects.filter(user=u, **{field: obj}).delete()
    return JsonResponse({"ok": True, "action": action, "id": obj_id})


@api_login
@require_http_methods(["GET", "POST"])
def playlists(request):
    if request.method == "POST":
        data = body(request)
        name = (data.get("name") or "").strip()
        if not name:
            return JsonResponse({"error": "Playlist name is required"}, status=400)
        pl = Playlist.objects.create(user=request.user, name=name[:120], description=data.get("description", ""))
        return JsonResponse({"id": pl.id, "name": pl.name}, status=201)
    qs = request.user.playlists.annotate(n=Count("entries"))
    song_id = int_or_none(request.GET.get("song"))
    have = set(PlaylistSong.objects.filter(playlist__user=request.user, song_id=song_id).values_list("playlist_id", flat=True)) if song_id else set()
    return JsonResponse({"results": [
        {"id": p.id, "name": p.name, "count": p.n, "cover": p.cover_source, "has_song": p.id in have} for p in qs
    ]})


@api_login
@require_http_methods(["POST", "DELETE"])
def playlist_songs(request, pk):
    pl = get_object_or_404(Playlist, pk=pk, user=request.user)
    song = get_object_or_404(Song, pk=int_or_none(body(request).get("song_id")) or 0)
    if request.method == "POST":
        _, created = PlaylistSong.objects.get_or_create(playlist=pl, song=song)
        return JsonResponse({"ok": True, "added": created, "playlist": pl.name})
    PlaylistSong.objects.filter(playlist=pl, song=song).delete()
    return JsonResponse({"ok": True})


@api_login
@require_POST
def history(request):
    song = get_object_or_404(Song, pk=int_or_none(body(request).get("song_id")) or 0)
    row, created = ListeningHistory.objects.get_or_create(user=request.user, song=song)
    if not created:
        row.play_count += 1
        row.save()
    # Also update song play count
    song.play_count += 1
    song.save(update_fields=["play_count"])
    return JsonResponse({"ok": True, "play_count": row.play_count})
