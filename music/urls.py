from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import api, spotify_views, views
from .forms import ForgotPasswordForm, LoginForm, StyledSetPasswordForm

msg = "auth/message.html"

urlpatterns = [
    # Auth
    path("login/", auth_views.LoginView.as_view(
        template_name="auth/login.html", authentication_form=LoginForm,
        redirect_authenticated_user=True
    ), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("register/", views.register, name="register"),
    path("forgot-password/", auth_views.PasswordResetView.as_view(
        template_name="auth/forgot_password.html", form_class=ForgotPasswordForm,
        success_url=reverse_lazy("password_reset_done")
    ), name="password_reset"),
    path("forgot-password/sent/", auth_views.PasswordResetDoneView.as_view(
        template_name=msg,
        extra_context={
            "heading": "Check your email",
            "text": "If an account exists for that address, we've sent reset instructions."
        }
    ), name="password_reset_done"),
    path("reset/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(
        template_name="auth/reset_confirm.html", form_class=StyledSetPasswordForm,
        success_url=reverse_lazy("password_reset_complete")
    ), name="password_reset_confirm"),
    path("reset/done/", auth_views.PasswordResetCompleteView.as_view(
        template_name=msg,
        extra_context={
            "heading": "Password updated",
            "text": "You can now sign in with your new password."
        }
    ), name="password_reset_complete"),

    # Main Application Pages
    path("", views.home, name="home"),
    path("explore/", views.explore, name="explore"),
    path("search/", views.search, name="search"),
    path("songs/", views.songs_list, name="songs"),
    path("artists/", views.artists_list, name="artists"),
    path("artists/<int:pk>/", views.artist_detail, name="artist_detail"),
    path("albums/", views.albums_list, name="albums"),
    path("albums/<int:pk>/", views.album_detail, name="album_detail"),

    # Dedicated Music Category Sections
    path("categories/<slug:slug>/", views.category_detail, name="category_detail"),
    path("bollywood/", views.category_detail, {"slug": "bollywood"}, name="bollywood"),
    path("kpop/", views.category_detail, {"slug": "k-pop"}, name="kpop"),
    path("hindi/", views.category_detail, {"slug": "hindi-music"}, name="hindi"),
    path("regional/", views.category_detail, {"slug": "indian-regional"}, name="regional"),
    path("international/", views.category_detail, {"slug": "international"}, name="international"),

    # Moods & AI
    path("moods/", views.mood_explorer, name="mood_explorer"),
    path("moods/<slug:slug>/", views.mood_detail, name="mood_detail"),
    path("ai/", views.ai_recommendations, name="ai_recommendations"),

    # Library & Playlists
    path("library/", views.library, name="library"),
    path("liked/", views.liked_songs, name="liked_songs"),
    path("recent/", views.recent, name="recent"),
    path("playlists/", views.playlists, name="playlists"),
    path("playlists/new/", views.playlist_create, name="playlist_create"),
    path("playlists/<int:pk>/", views.playlist_detail, name="playlist_detail"),
    path("playlists/<int:pk>/edit/", views.playlist_edit, name="playlist_edit"),
    path("playlists/<int:pk>/delete/", views.playlist_delete, name="playlist_delete"),
    path("profile/", views.profile, name="profile"),
    path("settings/", views.settings_page, name="settings"),

    # Audio Streaming
    path("stream/<int:song_id>/", views.stream_song_audio, name="stream_song_audio"),

    # JSON API: Music & Catalog
    path("api/songs/", api.songs, name="api_songs"),
    path("api/songs/<int:pk>/", api.song_detail, name="api_song_detail"),
    path("api/search/", api.search, name="api_search"),
    path("api/moods/", api.moods, name="api_moods"),
    path("api/categories/", api.categories, name="api_categories"),
    path("api/languages/", api.languages, name="api_languages"),
    path("api/artists/", api.artists, name="api_artists"),
    path("api/artists/<int:pk>/", api.artist_detail_api, name="api_artist_detail"),
    path("api/albums/", api.albums, name="api_albums"),
    path("api/albums/<int:pk>/", api.album_detail_api, name="api_album_detail"),
    path("api/library/", api.library, name="api_library"),
    path("api/playlists/", api.playlists, name="api_playlists"),
    path("api/playlists/<int:pk>/songs/", api.playlist_songs, name="api_playlist_songs"),
    path("api/history/", api.history, name="api_history"),

    # JSON API: AI / ML Recommendations
    path("api/predict-mood/", api.predict_mood_api, name="api_predict_mood"),
    path("api/recommendations/mood/", api.mood_recommendations_api, name="api_mood_recommendations"),
    path("api/recommendations/personalized/", api.personalized_recommendations_api, name="api_personalized_recommendations"),
    path("api/recommendations/similar/<int:song_id>/", api.similar_songs_api, name="api_similar_songs"),

    # JSON API: REST Authentication & Profile
    path("api/register/", api.api_register, name="api_register"),
    path("api/login/", api.api_login_view, name="api_login"),
    path("api/logout/", api.api_logout_view, name="api_logout"),
    path("api/profile/", api.api_profile, name="api_profile"),

    # Spotify OAuth PKCE & Web Playback SDK
    path("spotify/connect/", spotify_views.spotify_connect, name="spotify_connect"),
    path("spotify/callback/", spotify_views.spotify_callback, name="spotify_callback"),
    path("spotify/disconnect/", spotify_views.spotify_disconnect, name="spotify_disconnect"),
    path("spotify/match/", spotify_views.spotify_match_songs, name="spotify_match_songs"),
    path("api/spotify/status/", spotify_views.spotify_status_api, name="api_spotify_status"),
    path("api/spotify/token/", spotify_views.spotify_token_api, name="api_spotify_token"),
]
