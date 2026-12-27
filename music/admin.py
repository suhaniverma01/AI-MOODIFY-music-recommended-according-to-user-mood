from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import (
    Album, Artist, FollowedArtist, Genre, LikedSong, ListeningHistory, Mood,
    MusicCategory, MusicLanguage, Playlist, PlaylistSong, SavedAlbum, Song,
    SpotifyAccount, User, UserPreference
)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("MOODIFY profile", {"fields": ("profile_image", "preferred_genres", "preferred_moods")}),
    )
    filter_horizontal = DjangoUserAdmin.filter_horizontal + ("preferred_genres", "preferred_moods")
    list_display = ("username", "email", "is_staff", "date_joined")


@admin.register(MusicCategory)
class MusicCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "icon", "order", "is_featured")
    list_editable = ("order", "is_featured")
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(MusicLanguage)
class MusicLanguageAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "native_name", "slug")
    search_fields = ("name", "code", "native_name")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Mood)
class MoodAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "icon", "gradient_start", "gradient_end")
    list_filter = ("category",)
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Artist)
class ArtistAdmin(admin.ModelAdmin):
    list_display = ("name", "country", "artist_type")
    list_filter = ("artist_type", "country")
    search_fields = ("name", "biography")
    filter_horizontal = ("genres",)


@admin.register(Album)
class AlbumAdmin(admin.ModelAdmin):
    list_display = ("name", "artist", "category", "album_type", "release_date")
    list_filter = ("category", "album_type", "release_date")
    search_fields = ("name", "artist__name")
    autocomplete_fields = ("artist",)
    filter_horizontal = ("artists",)


@admin.register(Song)
class SongAdmin(admin.ModelAdmin):
    list_display = ("title", "artist", "category", "album", "genre", "language", "duration", "popularity", "play_count", "spotify_uri")
    list_editable = ("popularity",)
    list_filter = ("category", "genre", "language", "moods")
    search_fields = ("title", "artist__name", "album__name", "movie_name", "singer", "composer")
    autocomplete_fields = ("artist", "album", "genre")
    filter_horizontal = ("moods", "artists")
    fieldsets = (
        ("Core Information", {
            "fields": ("title", "artist", "artists", "category", "album", "genre", "moods", "language", "language_ref")
        }),
        ("Film & Soundtrack Credits", {
            "fields": ("movie_name", "singer", "composer", "lyricist", "music_director")
        }),
        ("Audio & Artwork", {
            "fields": ("audio_file", "audio_url", "spotify_uri", "cover_image", "duration", "release_date")
        }),
        ("Analytics", {
            "fields": ("popularity", "play_count")
        }),
    )


class PlaylistSongInline(admin.TabularInline):
    model = PlaylistSong
    extra = 1
    autocomplete_fields = ("song",)


@admin.register(Playlist)
class PlaylistAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "is_featured", "mood", "created_at")
    list_filter = ("is_featured", "mood")
    search_fields = ("name", "user__username")
    inlines = [PlaylistSongInline]


@admin.register(UserPreference)
class UserPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user",)
    filter_horizontal = ("preferred_genres", "preferred_moods", "preferred_artists", "preferred_languages", "preferred_categories")


admin.site.register(LikedSong)
admin.site.register(ListeningHistory)
admin.site.register(SavedAlbum)
admin.site.register(FollowedArtist)


@admin.register(SpotifyAccount)
class SpotifyAccountAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "spotify_user_id", "product", "is_connected", "connected_at")
    search_fields = ("user__username", "display_name", "spotify_user_id", "email")
    readonly_fields = ("connected_at", "updated_at")

