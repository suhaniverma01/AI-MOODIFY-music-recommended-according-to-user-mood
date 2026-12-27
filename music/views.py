import mimetypes
import os
import re
from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import PlaylistForm, ProfileForm, RegisterForm, StyledPasswordChangeForm
from .models import (
    Album, Artist, FollowedArtist, Genre, Mood, MusicCategory, MusicLanguage,
    Playlist, SavedAlbum, Song
)
from .services import (
    base_songs, filter_songs, preference_songs, prefs_for, recent_songs,
    visible_playlists
)


def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        prefs_for(user)
        login(request, user)
        messages.success(request, "Welcome to MOODIFY! Pick your favourite moods and genres in your profile.")
        return redirect("home")
    return render(request, "auth/register.html", {"form": form})


@login_required
def home(request):
    user = request.user
    recommended = list(preference_songs(user)[:10])
    categories = MusicCategory.objects.filter(is_featured=True)
    
    ctx = {
        "categories": categories,
        "featured": Playlist.objects.filter(is_featured=True).prefetch_related("songs")[:8],
        "trending": base_songs()[:12],
        "recent": recent_songs(user, 8),
        "recommended": recommended or list(base_songs().order_by("-created_at")[:10]),
        "has_preferences": bool(recommended),
        "artists": Artist.objects.annotate(total=Sum("songs__popularity")).order_by("-total", "name")[:8],
        "moods": Mood.objects.all()[:12],
        "bollywood_hits": base_songs().filter(category__slug="bollywood")[:6],
        "kpop_hits": base_songs().filter(category__slug="k-pop")[:6],
        "regional_hits": base_songs().filter(category__slug="indian-regional")[:6],
        "new_releases": base_songs().order_by("-created_at")[:10],
    }
    return render(request, "home.html", ctx)


@login_required
def explore(request):
    """Explore Music Hub: Categories, Genres, Languages, and Trending tracks."""
    categories = MusicCategory.objects.all()
    genres = Genre.objects.annotate(song_count=Count("songs")).filter(song_count__gt=0)
    languages = MusicLanguage.objects.all()
    moods = Mood.objects.all()
    
    ctx = {
        "categories": categories,
        "genres": genres,
        "languages": languages,
        "moods": moods,
        "trending_songs": base_songs()[:16],
        "featured_albums": Album.objects.all()[:8],
    }
    return render(request, "explore.html", ctx)


@login_required
def category_detail(request, slug):
    """Dedicated category page: Bollywood, K-pop, Hindi Music, Indian Regional, International."""
    cat = get_object_or_404(MusicCategory, slug=slug)
    
    q = request.GET.get("q", "").strip()
    sel_mood = request.GET.get("mood", "")
    sel_genre = request.GET.get("genre", "")
    sel_lang = request.GET.get("lang", "")
    sel_movie = request.GET.get("movie", "")
    
    songs_qs = base_songs().filter(category=cat)
    songs_qs = filter_songs(songs_qs, q=q, mood=sel_mood, genre=sel_genre, language=sel_lang, movie=sel_movie)
    
    artists = Artist.objects.filter(songs__category=cat).distinct()[:12]
    albums = Album.objects.filter(category=cat)[:8]
    
    # Category specific highlights
    movies = []
    if slug == "bollywood":
        movies = list(
            Song.objects.filter(category=cat)
            .exclude(movie_name="")
            .values_list("movie_name", flat=True)
            .distinct()[:15]
        )
        
    regional_langs = []
    if slug == "indian-regional":
        regional_langs = MusicLanguage.objects.filter(
            code__in=["pa", "gu", "ta", "te", "mr", "bn", "ml", "kn"]
        )

    ctx = {
        "category": cat,
        "songs": songs_qs[:40],
        "artists": artists,
        "albums": albums,
        "movies": movies,
        "regional_langs": regional_langs,
        "moods": Mood.objects.all(),
        "genres": Genre.objects.filter(songs__category=cat).distinct(),
        "sel_mood": sel_mood,
        "sel_genre": sel_genre,
        "sel_lang": sel_lang,
        "sel_movie": sel_movie,
        "q": q,
    }
    return render(request, "category_detail.html", ctx)


@login_required
def songs_list(request):
    """Comprehensive Songs catalog with multi-factor filtering and search."""
    q = request.GET.get("q", "").strip()
    cat = request.GET.get("category", "")
    genre = request.GET.get("genre", "")
    mood = request.GET.get("mood", "")
    lang = request.GET.get("language", "")
    order = request.GET.get("order", "popularity")
    
    qs = filter_songs(base_songs(), q=q, mood=mood, genre=genre, language=lang, category=cat)
    
    if order == "new":
        qs = qs.order_by("-created_at")
    elif order == "title":
        qs = qs.order_by("title")
    else:
        qs = qs.order_by("-popularity")
        
    paginator = Paginator(qs, 30)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)
    
    ctx = {
        "page_obj": page_obj,
        "songs": page_obj.object_list,
        "total_count": paginator.count,
        "q": q,
        "sel_cat": cat,
        "sel_genre": genre,
        "sel_mood": mood,
        "sel_lang": lang,
        "order": order,
        "categories": MusicCategory.objects.all(),
        "genres": Genre.objects.all(),
        "moods": Mood.objects.all(),
        "languages": MusicLanguage.objects.all(),
    }
    return render(request, "songs.html", ctx)


@login_required
def artists_list(request):
    """Catalog of all Artists with category and type filtering."""
    q = request.GET.get("q", "").strip()
    atype = request.GET.get("type", "")
    cat = request.GET.get("category", "")
    
    qs = Artist.objects.annotate(song_count=Count("songs")).filter(song_count__gt=0)
    if q:
        qs = qs.filter(name__icontains=q)
    if atype:
        qs = qs.filter(artist_type=atype)
    if cat:
        qs = qs.filter(songs__category__slug=cat)
        
    qs = qs.distinct()
    
    ctx = {
        "artists": qs,
        "q": q,
        "sel_type": atype,
        "sel_cat": cat,
        "categories": MusicCategory.objects.all(),
        "artist_types": Artist.ARTIST_TYPES,
        "followed_ids": set(request.user.followed_artists.values_list("artist_id", flat=True)),
    }
    return render(request, "artists.html", ctx)


@login_required
def artist_detail(request, pk):
    """Artist profile page with bio, top songs, and discography."""
    artist = get_object_or_404(Artist, pk=pk)
    top_songs = base_songs().filter(Q(artist=artist) | Q(artists=artist)).distinct().order_by("-popularity")[:15]
    albums = Album.objects.filter(Q(artist=artist) | Q(artists=artist)).distinct()
    is_following = request.user.followed_artists.filter(artist=artist).exists()
    
    ctx = {
        "artist": artist,
        "songs": top_songs,
        "albums": albums,
        "is_following": is_following,
    }
    return render(request, "artist_detail.html", ctx)


@login_required
def albums_list(request):
    """Catalog of all Albums with category filtering."""
    q = request.GET.get("q", "").strip()
    cat = request.GET.get("category", "")
    
    qs = Album.objects.select_related("artist", "category")
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(artist__name__icontains=q))
    if cat:
        qs = qs.filter(category__slug=cat)
        
    ctx = {
        "albums": qs,
        "q": q,
        "sel_cat": cat,
        "categories": MusicCategory.objects.all(),
        "saved_ids": set(request.user.saved_albums.values_list("album_id", flat=True)),
    }
    return render(request, "albums.html", ctx)


@login_required
def album_detail(request, pk):
    """Album detail page with tracklist and play controls."""
    album = get_object_or_404(Album.objects.select_related("artist", "category"), pk=pk)
    tracks = base_songs().filter(album=album).order_by("created_at")
    is_saved = request.user.saved_albums.filter(album=album).exists()
    
    ctx = {
        "album": album,
        "songs": tracks,
        "is_saved": is_saved,
    }
    return render(request, "album_detail.html", ctx)


@login_required
def search(request):
    """Enhanced search across title, artist, album, movie, singer, composer, category."""
    q = request.GET.get("q", "").strip()
    mood = request.GET.get("mood", "")
    genre = request.GET.get("genre", "")
    language = request.GET.get("language", "")
    category = request.GET.get("category", "")
    movie = request.GET.get("movie", "")
    year = request.GET.get("year", "")
    
    searched = bool(q or mood or genre or language or category or movie or year)
    ctx = {
        "q": q,
        "sel_mood": mood,
        "sel_genre": genre,
        "sel_language": language,
        "sel_category": category,
        "sel_movie": movie,
        "sel_year": year,
        "searched": searched,
        "moods": Mood.objects.all(),
        "genres": Genre.objects.all(),
        "languages": MusicLanguage.objects.all(),
        "categories": MusicCategory.objects.all(),
        "followed_ids": set(request.user.followed_artists.values_list("artist_id", flat=True)),
        "saved_ids": set(request.user.saved_albums.values_list("album_id", flat=True)),
    }
    if searched:
        ctx["songs"] = filter_songs(
            base_songs(), q=q, mood=mood, genre=genre, language=language,
            category=category, movie=movie, year=year
        )[:40]
        if q:
            ctx["artists"] = Artist.objects.filter(name__icontains=q)[:8]
            ctx["albums"] = Album.objects.filter(name__icontains=q).select_related("artist")[:8]
            ctx["genre_hits"] = Genre.objects.filter(name__icontains=q)
            ctx["category_hits"] = MusicCategory.objects.filter(name__icontains=q)
            ctx["playlists"] = visible_playlists(request.user).filter(name__icontains=q)[:8]
    return render(request, "search.html", ctx)


def stream_song_audio(request, song_id):
    """HTTP Range 206 Partial Content Audio Streaming.
    
    Allows smooth, instant seeking across any timestamp in full-length audio tracks
    with proper MIME type detection for MP3, WAV, OGG, M4A, etc.
    """
    song = get_object_or_404(Song, pk=song_id)
    if not song.audio_file:
        if song.audio_url:
            return redirect(song.audio_url)
        return HttpResponse("Audio not configured for this song.", status=404, content_type="text/plain")
        
    try:
        path = song.audio_file.path
    except (ValueError, Exception):
        return HttpResponse("Invalid audio file configuration.", status=404, content_type="text/plain")
        
    if not os.path.exists(path):
        return HttpResponse("Audio file not found on disk.", status=404, content_type="text/plain")

    file_size = os.path.getsize(path)
    content_type, _ = mimetypes.guess_type(path)
    if not content_type:
        ext = os.path.splitext(path)[1].lower()
        content_type = {
            ".wav": "audio/wav",
            ".mp3": "audio/mpeg",
            ".ogg": "audio/ogg",
            ".m4a": "audio/mp4",
            ".aac": "audio/aac",
            ".flac": "audio/flac",
        }.get(ext, "audio/mpeg")

    range_header = request.META.get("HTTP_RANGE", "").strip()
    range_match = re.match(r"bytes=(\d+)-(\d*)", range_header)

    if range_match:
        first_byte = int(range_match.group(1))
        last_byte = int(range_match.group(2)) if range_match.group(2) else file_size - 1
        if first_byte >= file_size:
            return HttpResponse(status=416)
        last_byte = min(last_byte, file_size - 1)
        length = last_byte - first_byte + 1

        with open(path, "rb") as f:
            f.seek(first_byte)
            data = f.read(length)

        response = HttpResponse(data, status=206, content_type=content_type)
        response["Content-Range"] = f"bytes {first_byte}-{last_byte}/{file_size}"
        response["Accept-Ranges"] = "bytes"
        response["Content-Length"] = str(length)
        return response
    else:
        with open(path, "rb") as f:
            data = f.read()
        response = HttpResponse(data, status=200, content_type=content_type)
        response["Accept-Ranges"] = "bytes"
        response["Content-Length"] = str(file_size)
        return response


@login_required
def mood_explorer(request):
    moods = Mood.objects.all()
    groups = [(label, [m for m in moods if m.category == key]) for key, label in Mood.CATEGORY_CHOICES]
    return render(request, "mood_explorer.html", {"groups": [g for g in groups if g[1]]})


@login_required
def mood_detail(request, slug):
    mood = get_object_or_404(Mood, slug=slug)
    return render(request, "mood_detail.html", {
        "mood": mood,
        "songs": base_songs().filter(moods=mood),
        "playlists": visible_playlists(request.user).filter(mood=mood),
    })


@login_required
def ai_recommendations(request):
    return render(request, "ai_recommendations.html", {"moods": Mood.objects.all()})


@login_required
def library(request):
    u = request.user
    return render(request, "library.html", {
        "liked": [l.song for l in u.liked_songs.select_related("song__artist", "song__album", "song__genre").prefetch_related("song__moods")],
        "albums": [s.album for s in u.saved_albums.select_related("album__artist")],
        "artists": [f.artist for f in u.followed_artists.select_related("artist")],
        "recent": recent_songs(u, 20),
        "playlists": u.playlists.prefetch_related("songs"),
    })


@login_required
def liked_songs(request):
    songs = [l.song for l in request.user.liked_songs.select_related("song__artist", "song__album", "song__genre").prefetch_related("song__moods")]
    return render(request, "song_list_page.html", {
        "title": "Liked Songs", "icon": "bi-heart-fill", "songs": songs, "liked_page": True,
        "empty": "Songs you like with the heart button will show up here.",
    })


@login_required
def recent(request):
    return render(request, "song_list_page.html", {
        "title": "Recently Played", "icon": "bi-clock-history", "songs": recent_songs(request.user, 50),
        "empty": "Nothing played yet. Start listening and your history appears here.",
    })


# ---------- playlists ----------
@login_required
def playlists(request):
    return render(request, "playlists.html", {
        "mine": request.user.playlists.prefetch_related("songs"),
        "featured": Playlist.objects.filter(is_featured=True).exclude(user=request.user),
    })


@login_required
def playlist_create(request):
    form = PlaylistForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        pl = form.save(commit=False)
        pl.user = request.user
        pl.save()
        messages.success(request, "Playlist created. Add some songs!")
        return redirect("playlist_detail", pk=pl.pk)
    return render(request, "playlist_form.html", {"form": form, "heading": "Create playlist"})


@login_required
def playlist_detail(request, pk):
    pl = get_object_or_404(Playlist, pk=pk)
    if pl.user_id != request.user.id and not pl.is_featured:
        raise Http404
    songs = [e.song for e in pl.entries.select_related("song__artist", "song__album", "song__genre").prefetch_related("song__moods")]
    return render(request, "playlist.html", {"playlist": pl, "songs": songs, "is_owner": pl.user_id == request.user.id})


@login_required
def playlist_edit(request, pk):
    pl = get_object_or_404(Playlist, pk=pk, user=request.user)
    form = PlaylistForm(request.POST or None, request.FILES or None, instance=pl)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Playlist updated.")
        return redirect("playlist_detail", pk=pl.pk)
    return render(request, "playlist_form.html", {"form": form, "heading": "Edit playlist", "playlist": pl})


@login_required
@require_POST
def playlist_delete(request, pk):
    pl = get_object_or_404(Playlist, pk=pk, user=request.user)
    pl.delete()
    messages.success(request, "Playlist deleted.")
    return redirect("playlists")


# ---------- profile ----------
@login_required
def profile(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated.")
        return redirect("profile")
    u = request.user
    return render(request, "profile.html", {
        "form": form,
        "stats": {"liked": u.liked_songs.count(), "playlists": u.playlists.count(), "artists": u.followed_artists.count()},
    })


@login_required
def settings_page(request):
    form = StyledPasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, "Password changed.")
        return redirect("settings")
    return render(request, "settings.html", {"form": form})
