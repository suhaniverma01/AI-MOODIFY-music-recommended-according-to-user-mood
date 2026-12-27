"""Integration and Verification Test Suite for MOODIFY.

Tests all AI/ML models, Django views, API endpoints, database interactions,
HTTP Range audio streaming, music categories (Bollywood, K-pop, Hindi, Regional, International),
artist/album catalogs, and search filters.
"""
import io
import json
import wave
from django.test import TestCase, Client
from django.core.files.base import ContentFile
from django.contrib.auth import get_user_model

from music.models import (
    Album, Artist, Genre, LikedSong, ListeningHistory, Mood,
    MusicCategory, MusicLanguage, Playlist, PlaylistSong, Song
)
from recommendations.mood_classifier import predict_mood
from recommendations.recommendation_model import (
    recommend_by_mood, recommend_personalized, recommend_similar_songs
)

User = get_user_model()


class MoodifyPhase1IntegrationTests(TestCase):
    def setUp(self):
        self.client = Client()

        # 1. Categories
        self.cat_bolly = MusicCategory.objects.create(name="Bollywood", slug="bollywood", order=1)
        self.cat_kpop = MusicCategory.objects.create(name="K-pop", slug="k-pop", order=2)
        self.cat_hindi = MusicCategory.objects.create(name="Hindi Music", slug="hindi-music", order=3)
        self.cat_regional = MusicCategory.objects.create(name="Indian Regional", slug="indian-regional", order=4)
        self.cat_intl = MusicCategory.objects.create(name="International", slug="international", order=5)

        # 2. Languages
        self.lang_hi = MusicLanguage.objects.create(name="Hindi", code="hi")
        self.lang_ko = MusicLanguage.objects.create(name="Korean", code="ko")
        self.lang_en = MusicLanguage.objects.create(name="English", code="en")
        self.lang_pa = MusicLanguage.objects.create(name="Punjabi", code="pa")

        # 3. Genres
        self.genre_bolly = Genre.objects.create(name="Bollywood")
        self.genre_kpop = Genre.objects.create(name="K-pop")
        self.genre_pop = Genre.objects.create(name="Pop")
        self.genre_rock = Genre.objects.create(name="Rock")

        # 4. Moods
        self.mood_happy = Mood.objects.create(name="Happy", category="emotion")
        self.mood_romantic = Mood.objects.create(name="Romantic", category="emotion")
        self.mood_energetic = Mood.objects.create(name="Energetic", category="vibe")
        self.mood_sad = Mood.objects.create(name="Sad", category="emotion")
        self.mood_calm = Mood.objects.create(name="Calm", category="emotion")

        # 5. Artists
        self.artist_arijit = Artist.objects.create(
            name="Arijit Singh", country="India", artist_type="solo", description="Soulful playback singer"
        )
        self.artist_bts = Artist.objects.create(
            name="BTS", country="South Korea", artist_type="group", description="Global 7-member icons"
        )

        # 6. Albums
        self.album_bolly = Album.objects.create(
            name="Aashiqui Melodies", artist=self.artist_arijit, category=self.cat_bolly, album_type="soundtrack"
        )
        self.album_kpop = Album.objects.create(
            name="Map of the Soul", artist=self.artist_bts, category=self.cat_kpop, album_type="album"
        )

        # 7. Synthesize short test audio for testing Range streaming
        wav_out = io.BytesIO()
        with wave.open(wav_out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            # 1 second of dummy audio for test
            w.writeframes(b"\x00\x00" * 22050)
        self.test_audio_bytes = wav_out.getvalue()

        # 8. Songs
        self.song_bolly = Song.objects.create(
            title="Tum Hi Aana (Sample)",
            artist=self.artist_arijit,
            album=self.album_bolly,
            category=self.cat_bolly,
            language_ref=self.lang_hi,
            genre=self.genre_bolly,
            duration=180,
            popularity=95,
            movie_name="Marjaavaan",
            singer="Arijit Singh",
            composer="Payal Dev",
        )
        self.song_bolly.audio_file.save("test_bolly.wav", ContentFile(self.test_audio_bytes))
        self.song_bolly.moods.add(self.mood_romantic, self.mood_happy)

        self.song_kpop = Song.objects.create(
            title="Dynamite Glow (Sample)",
            artist=self.artist_bts,
            album=self.album_kpop,
            category=self.cat_kpop,
            language_ref=self.lang_ko,
            genre=self.genre_kpop,
            duration=195,
            popularity=98,
        )
        self.song_kpop.audio_file.save("test_kpop.wav", ContentFile(self.test_audio_bytes))
        self.song_kpop.moods.add(self.mood_energetic, self.mood_happy)

        # 9. Test User
        self.user = User.objects.create_user(
            username="testuser", email="testuser@example.com", password="testpassword123"
        )
        self.user.preferred_genres.add(self.genre_bolly)
        self.user.preferred_moods.add(self.mood_happy)
        if hasattr(self.user, "preference"):
            self.user.preference.preferred_categories.add(self.cat_bolly)

    def test_01_nlp_mood_classifier(self):
        """Test NLP Mood Detection on varied emotional inputs."""
        inputs = [
            ("I am feeling very happy today", "Happy"),
            ("I feel lonely and sad", "Sad"),
            ("I am angry right now", "Angry"),
            ("I want something peaceful", "Calm"),
        ]
        for text, expected in inputs:
            res = predict_mood(text)
            self.assertIn("mood", res)
            self.assertIn("confidence", res)
            self.assertGreater(res["confidence"], 0.20)
            print(f"NLP: '{text}' -> {res['mood']['name']} (confidence {res['confidence']*100:.1f}%)")

    def test_02_predict_mood_api(self):
        """Test POST /api/predict-mood/."""
        res = self.client.post(
            "/api/predict-mood/",
            data=json.dumps({"text": "I feel so happy and excited today"}),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["mood"]["slug"], "happy")
        self.assertGreater(data["confidence"], 0.50)

    def test_03_mood_recommendations_with_category(self):
        """Test GET /api/recommendations/mood/ with category filter."""
        res = self.client.get("/api/recommendations/mood/?mood=happy&category=bollywood")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("songs", data)
        self.assertTrue(any(s["category"] == "Bollywood" for s in data["songs"]))
        print(f"Mood recs with category filter returned {len(data['songs'])} songs")

    def test_04_personalized_recommendations(self):
        """Test GET /api/recommendations/personalized/."""
        self.client.login(username="testuser", password="testpassword123")
        LikedSong.objects.create(user=self.user, song=self.song_bolly)
        ListeningHistory.objects.create(user=self.user, song=self.song_bolly, play_count=3)

        res = self.client.get("/api/recommendations/personalized/")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertGreater(len(data["songs"]), 0)
        print("Personalized recommendations verified.")

    def test_05_audio_streaming_http_range(self):
        """Test /stream/<id>/ with HTTP Range header (206 Partial Content)."""
        # 1. Full stream without Range
        res_full = self.client.get(f"/stream/{self.song_bolly.id}/")
        self.assertEqual(res_full.status_code, 200)
        self.assertEqual(res_full["Accept-Ranges"], "bytes")
        self.assertEqual(int(res_full["Content-Length"]), len(self.test_audio_bytes))

        # 2. Partial Content stream with Range: bytes=100-500
        res_range = self.client.get(
            f"/stream/{self.song_bolly.id}/",
            HTTP_RANGE="bytes=100-500"
        )
        self.assertEqual(res_range.status_code, 206)
        self.assertEqual(res_range["Content-Range"], f"bytes 100-500/{len(self.test_audio_bytes)}")
        self.assertEqual(int(res_range["Content-Length"]), 401)
        self.assertEqual(res_range.content, self.test_audio_bytes[100:501])
        print("HTTP Range 206 Partial Content Audio Streaming verified successfully.")

    def test_06_categories_and_languages_api(self):
        """Test /api/categories/ and /api/languages/."""
        self.client.login(username="testuser", password="testpassword123")

        cat_res = self.client.get("/api/categories/")
        self.assertEqual(cat_res.status_code, 200)
        cat_names = [c["name"] for c in cat_res.json()["results"]]
        self.assertIn("Bollywood", cat_names)
        self.assertIn("K-pop", cat_names)

        lang_res = self.client.get("/api/languages/")
        self.assertEqual(lang_res.status_code, 200)
        self.assertTrue(any(l["code"] == "ko" for l in lang_res.json()["results"]))
        print("Categories & Languages API endpoints verified.")

    def test_07_artists_and_albums_api(self):
        """Test /api/artists/, /api/artists/<id>/, /api/albums/, /api/albums/<id>/."""
        self.client.login(username="testuser", password="testpassword123")

        # Artists
        a_res = self.client.get("/api/artists/")
        self.assertEqual(a_res.status_code, 200)
        ad_res = self.client.get(f"/api/artists/{self.artist_bts.id}/")
        self.assertEqual(ad_res.status_code, 200)
        self.assertEqual(ad_res.json()["name"], "BTS")

        # Albums
        alb_res = self.client.get("/api/albums/")
        self.assertEqual(alb_res.status_code, 200)
        albd_res = self.client.get(f"/api/albums/{self.album_kpop.id}/")
        self.assertEqual(albd_res.status_code, 200)
        self.assertEqual(albd_res.json()["name"], "Map of the Soul")
        print("Artists and Albums API endpoints verified.")

    def test_08_search_with_category_and_movie(self):
        """Test Search page and API with category and movie name filters."""
        self.client.login(username="testuser", password="testpassword123")

        # Search by movie name
        res = self.client.get("/search/?q=Marjaavaan")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Tum Hi Aana")

        # Search by category
        res_cat = self.client.get("/search/?category=k-pop")
        self.assertEqual(res_cat.status_code, 200)
        self.assertContains(res_cat, "Dynamite Glow")
        print("Search with movie and category filters verified.")

    def test_09_all_page_views(self):
        """Test rendering of all major Phase 1 application views."""
        self.client.login(username="testuser", password="testpassword123")

        pages = [
            ("/", "Home"),
            ("/explore/", "Explore Music"),
            ("/bollywood/", "Bollywood Section"),
            ("/kpop/", "K-pop Section"),
            ("/hindi/", "Hindi Music Section"),
            ("/regional/", "Indian Regional Section"),
            ("/international/", "International Section"),
            ("/songs/", "All Songs Catalog"),
            ("/artists/", "Artists Catalog"),
            (f"/artists/{self.artist_bts.id}/", "Artist Detail"),
            ("/albums/", "Albums Catalog"),
            (f"/albums/{self.album_kpop.id}/", "Album Detail"),
            ("/search/", "Search"),
            ("/moods/", "Mood Explorer"),
            (f"/moods/{self.mood_happy.slug}/", "Mood Detail"),
            ("/ai/", "MOODIFY AI"),
            ("/library/", "Library"),
            ("/liked/", "Liked Songs"),
            ("/recent/", "Recent"),
            ("/playlists/", "Playlists"),
            ("/profile/", "Profile"),
            ("/settings/", "Settings"),
        ]

        for url, label in pages:
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200, f"Page {label} ({url}) failed with status {res.status_code}")
        print(f"All {len(pages)} application views rendered successfully with HTTP 200 OK.")
