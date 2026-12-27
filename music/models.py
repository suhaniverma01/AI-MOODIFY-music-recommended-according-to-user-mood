"""MOODIFY database models.

Includes models for Songs, Artists, Albums, Genres, Moods, Playlists,
MusicCategories, MusicLanguages, Likes, Listening History, and User Preferences.
"""
import os
from datetime import timedelta
from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from .spotify_utils import normalize_spotify_uri


def _safe_url(field):
    try:
        return field.url if field else ""
    except ValueError:
        return ""


class SlugMixin(models.Model):
    slug = models.SlugField(max_length=90, unique=True, blank=True)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "item"
            slug, n = base, 2
            while type(self).objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)


class MusicCategory(SlugMixin):
    """Broad musical categories: Bollywood, K-pop, Hindi Music, Indian Regional, International."""
    name = models.CharField(max_length=80, unique=True)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=50, default="bi-music-note-beamed", help_text="Bootstrap Icons class")
    cover_image = models.ImageField(upload_to="categories/", blank=True)
    gradient_start = models.CharField(max_length=7, default="#7c3aed")
    gradient_end = models.CharField(max_length=7, default="#c026d3")
    order = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "music categories"

    def __str__(self):
        return self.name

    @property
    def cover_source(self):
        return _safe_url(self.cover_image)


class MusicLanguage(SlugMixin):
    """Specific music languages: Hindi, Korean, English, Punjabi, Tamil, Telugu, etc."""
    name = models.CharField(max_length=60, unique=True)
    code = models.CharField(max_length=15, unique=True, help_text="ISO or short code: hi, ko, en, pa, etc.")
    native_name = models.CharField(max_length=60, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class Genre(SlugMixin):
    name = models.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Mood(SlugMixin):
    EMOTION, ACTIVITY, VIBE = "emotion", "activity", "vibe"
    CATEGORY_CHOICES = [(EMOTION, "Emotion"), (ACTIVITY, "Activity"), (VIBE, "Vibe")]

    name = models.CharField(max_length=60, unique=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default=EMOTION)
    description = models.TextField(blank=True)
    artwork = models.ImageField(upload_to="moods/", blank=True)
    icon = models.CharField(max_length=40, default="bi-music-note-beamed", help_text="Bootstrap Icons class")
    gradient_start = models.CharField(max_length=7, default="#7c3aed")
    gradient_end = models.CharField(max_length=7, default="#c026d3")

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} ({self.get_category_display()})"

    @property
    def cover_source(self):
        return _safe_url(self.artwork)


class User(AbstractUser):
    email = models.EmailField("email address", unique=True)
    profile_image = models.ImageField(upload_to="profiles/", blank=True)
    preferred_genres = models.ManyToManyField(Genre, blank=True, related_name="fans")
    preferred_moods = models.ManyToManyField(Mood, blank=True, related_name="fans")

    @property
    def display_name(self):
        return self.first_name or self.username

    @property
    def avatar(self):
        return _safe_url(self.profile_image)

    @property
    def spotify(self):
        try:
            return self.spotify_account
        except Exception:
            return None


class Artist(models.Model):
    ARTIST_TYPES = [
        ("solo", "Solo Artist"),
        ("group", "Group"),
        ("band", "Band"),
        ("duo", "Duo"),
        ("other", "Other"),
    ]
    name = models.CharField(max_length=120)
    image = models.ImageField(upload_to="artists/", blank=True)
    description = models.TextField(blank=True)
    biography = models.TextField(blank=True)
    country = models.CharField(max_length=80, blank=True, default="")
    artist_type = models.CharField(max_length=20, choices=ARTIST_TYPES, default="solo")
    genres = models.ManyToManyField(Genre, blank=True, related_name="artists")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def cover_source(self):
        return _safe_url(self.image)

    @property
    def bio(self):
        return self.biography or self.description


class Album(models.Model):
    ALBUM_TYPES = [
        ("album", "Studio Album"),
        ("mini_album", "Mini Album / EP"),
        ("single", "Single"),
        ("soundtrack", "Soundtrack / OST"),
        ("compilation", "Compilation"),
    ]
    name = models.CharField(max_length=150)
    artist = models.ForeignKey(Artist, on_delete=models.CASCADE, related_name="albums")
    artists = models.ManyToManyField(Artist, blank=True, related_name="featured_albums")
    category = models.ForeignKey(MusicCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name="albums")
    release_date = models.DateField(null=True, blank=True)
    album_type = models.CharField(max_length=20, choices=ALBUM_TYPES, default="album")
    cover_image = models.ImageField(upload_to="albums/", blank=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["-release_date", "name"]

    def __str__(self):
        return f"{self.name} - {self.artist}"

    @property
    def cover_source(self):
        return _safe_url(self.cover_image) or self.artist.cover_source


class Song(models.Model):
    LANGUAGES = [
        ("english", "English"), ("hindi", "Hindi"), ("gujarati", "Gujarati"),
        ("punjabi", "Punjabi"), ("tamil", "Tamil"), ("telugu", "Telugu"),
        ("marathi", "Marathi"), ("bengali", "Bengali"), ("korean", "Korean"),
        ("japanese", "Japanese"), ("spanish", "Spanish"), ("instrumental", "Instrumental"),
        ("other", "Other"),
    ]
    title = models.CharField(max_length=200)
    artist = models.ForeignKey(Artist, on_delete=models.CASCADE, related_name="songs")
    artists = models.ManyToManyField(Artist, blank=True, related_name="contributed_songs")
    album = models.ForeignKey(Album, on_delete=models.SET_NULL, null=True, blank=True, related_name="songs")
    genre = models.ForeignKey(Genre, on_delete=models.SET_NULL, null=True, blank=True, related_name="songs")
    category = models.ForeignKey(MusicCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name="songs")
    language_ref = models.ForeignKey(MusicLanguage, on_delete=models.SET_NULL, null=True, blank=True, related_name="songs")
    moods = models.ManyToManyField(Mood, blank=True, related_name="songs")
    language = models.CharField(max_length=20, choices=LANGUAGES, default="english")
    duration = models.PositiveIntegerField(default=0, help_text="Seconds")
    audio_file = models.FileField(upload_to="songs/", blank=True)
    audio_url = models.URLField(blank=True, help_text="Use instead of a file for licensed/royalty-free hosted audio")
    spotify_uri = models.CharField(
        max_length=64, blank=True, db_index=True,
        help_text="Spotify track, e.g. spotify:track:4uLU6hMCjMI75M1A2tKUQC (you can paste an open.spotify.com link). "
                  "Played through the Spotify Web Playback SDK for connected Premium users.",
    )
    cover_image = models.ImageField(upload_to="covers/", blank=True)
    movie_name = models.CharField(max_length=200, blank=True, default="", help_text="Optional movie name for Bollywood/soundtracks")
    singer = models.CharField(max_length=255, blank=True, default="")
    composer = models.CharField(max_length=255, blank=True, default="")
    lyricist = models.CharField(max_length=255, blank=True, default="")
    music_director = models.CharField(max_length=255, blank=True, default="")
    popularity = models.PositiveIntegerField(default=0)
    play_count = models.PositiveIntegerField(default=0)
    release_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-popularity", "title"]

    def __str__(self):
        return f"{self.title} - {self.artist}"

    def clean(self):
        super().clean()
        if self.spotify_uri:
            normalized = normalize_spotify_uri(self.spotify_uri)
            if not normalized:
                from django.core.exceptions import ValidationError
                raise ValidationError({"spotify_uri": "Enter a Spotify track URI (spotify:track:...) or an open.spotify.com/track link."})
            self.spotify_uri = normalized

    def save(self, *args, **kwargs):
        self.spotify_uri = normalize_spotify_uri(self.spotify_uri)
        super().save(*args, **kwargs)

    @property
    def audio_source(self):
        # Return streaming endpoint only if actual audio file exists on disk
        if self.audio_file:
            try:
                if self.audio_file.name and hasattr(self.audio_file, "path") and os.path.exists(self.audio_file.path):
                    return f"/stream/{self.pk}/"
            except (ValueError, Exception):
                pass
        if self.audio_url:
            return self.audio_url
        return ""

    @property
    def cover_source(self):
        return (_safe_url(self.cover_image)
                or (self.album.cover_source if self.album_id else "")
                or self.artist.cover_source)

    @property
    def all_artists_display(self):
        all_arts = [self.artist.name]
        for a in self.artists.all():
            if a.name not in all_arts:
                all_arts.append(a.name)
        return ", ".join(all_arts)

    def to_dict(self):
        """Shared song JSON shape used by the player, the API and the AI page."""
        return {
            "id": self.pk,
            "title": self.title,
            "artist": self.artist.name,
            "artist_id": self.artist_id,
            "artists": [a.name for a in self.artists.all()] or [self.artist.name],
            "album": self.album.name if self.album_id else "",
            "album_id": self.album_id,
            "genre": self.genre.name if self.genre_id else "",
            "category": self.category.name if self.category_id else "",
            "category_slug": self.category.slug if self.category_id else "",
            "movie_name": self.movie_name,
            "singer": self.singer,
            "composer": self.composer,
            "lyricist": self.lyricist,
            "music_director": self.music_director,
            "moods": [m.name for m in self.moods.all()],
            "language": self.get_language_display(),
            "duration": self.duration,
            "audio": self.audio_source,
            "has_audio": bool(self.audio_source),
            "spotify_uri": self.spotify_uri,
            "has_spotify": bool(self.spotify_uri),
            "cover": self.cover_source,
            "popularity": self.popularity,
            "play_count": self.play_count,
            "release_date": str(self.release_date) if self.release_date else "",
        }


class Playlist(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="playlists")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    cover_image = models.ImageField(upload_to="playlists/", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_featured = models.BooleanField(default=False, help_text="Curated by staff; visible to every user")
    mood = models.ForeignKey(Mood, on_delete=models.SET_NULL, null=True, blank=True, related_name="playlists")
    songs = models.ManyToManyField(Song, through="PlaylistSong", related_name="playlists")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.user})"

    @property
    def cover_source(self):
        if self.cover_image:
            return _safe_url(self.cover_image)
        first = self.songs.order_by("playlistsong__added_at").first()
        return first.cover_source if first else ""


class PlaylistSong(models.Model):
    playlist = models.ForeignKey(Playlist, on_delete=models.CASCADE, related_name="entries")
    song = models.ForeignKey(Song, on_delete=models.CASCADE)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["added_at", "id"]
        unique_together = [("playlist", "song")]

    def __str__(self):
        return f"{self.playlist.name}: {self.song.title}"


class LikedSong(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="liked_songs")
    song = models.ForeignKey(Song, on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = [("user", "song")]


class ListeningHistory(models.Model):
    """One row per (user, song); ``played_at`` is the latest play."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="history")
    song = models.ForeignKey(Song, on_delete=models.CASCADE, related_name="plays")
    played_at = models.DateTimeField(auto_now=True)
    play_count = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["-played_at"]
        unique_together = [("user", "song")]
        verbose_name_plural = "listening history"


class UserPreference(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preference")
    preferred_genres = models.ManyToManyField(Genre, blank=True)
    preferred_moods = models.ManyToManyField(Mood, blank=True)
    preferred_artists = models.ManyToManyField(Artist, blank=True)
    preferred_languages = models.ManyToManyField(MusicLanguage, blank=True)
    preferred_categories = models.ManyToManyField(MusicCategory, blank=True)

    def __str__(self):
        return f"Preferences of {self.user}"


class SavedAlbum(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_albums")
    album = models.ForeignKey(Album, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = [("user", "album")]


class FollowedArtist(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="followed_artists")
    artist = models.ForeignKey(Artist, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = [("user", "artist")]


class SpotifyAccount(models.Model):
    """Connected Spotify account for a MOODIFY user via OAuth 2.0 PKCE.

    Stores user authorization tokens, profile info, and subscription tier.
    Tokens are refreshed automatically when expired using the PKCE refresh flow.
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="spotify_account"
    )
    spotify_user_id = models.CharField(max_length=120, blank=True, db_index=True)
    display_name = models.CharField(max_length=150, blank=True)
    email = models.CharField(max_length=254, blank=True)
    product = models.CharField(
        max_length=30,
        blank=True,
        default="free",
        help_text="Spotify subscription product tier: 'premium', 'free', etc."
    )
    avatar_url = models.URLField(max_length=500, blank=True)
    country = models.CharField(max_length=10, blank=True)
    access_token = models.TextField(blank=True)
    refresh_token = models.TextField(blank=True)
    token_type = models.CharField(max_length=30, default="Bearer")
    expires_at = models.DateTimeField(null=True, blank=True)
    scopes = models.TextField(blank=True)
    connected_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Spotify Account"
        verbose_name_plural = "Spotify Accounts"

    def __str__(self):
        name = self.display_name or self.spotify_user_id or self.user.username
        tier = f" ({self.product})" if self.product else ""
        return f"Spotify: {name}{tier}"

    @property
    def is_connected(self):
        return bool(self.access_token and self.spotify_user_id)

    @property
    def is_premium(self):
        return str(self.product).lower() == "premium"

    def is_token_expired(self, buffer_seconds=60):
        if not self.expires_at:
            return True
        return timezone.now() >= (self.expires_at - timedelta(seconds=buffer_seconds))

