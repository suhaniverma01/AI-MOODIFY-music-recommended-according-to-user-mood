"""Tests for matching catalog songs to Spotify tracks and the spotify_uri field."""
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from music.models import Artist, Song, SpotifyAccount
from music.spotify_match import base_title, find_track, match_songs, normalize
from music.spotify_utils import normalize_spotify_uri

User = get_user_model()
ID1, ID2 = "4uLU6hMCjMI75M1A2tKUQC", "7ouMYWpwJ422jRcDASZB7P"


def track(name, artist, tid=ID1, duration_ms=200000):
    return {"name": name, "uri": f"spotify:track:{tid}", "duration_ms": duration_ms, "artists": [{"name": artist}]}


class UriTests(TestCase):
    def test_normalize_variants(self):
        self.assertEqual(normalize_spotify_uri(f"spotify:track:{ID1}"), f"spotify:track:{ID1}")
        self.assertEqual(normalize_spotify_uri(f"https://open.spotify.com/track/{ID1}?si=abc"), f"spotify:track:{ID1}")
        self.assertEqual(normalize_spotify_uri(f"https://open.spotify.com/intl-hi/track/{ID1}"), f"spotify:track:{ID1}")
        self.assertEqual(normalize_spotify_uri(ID1), f"spotify:track:{ID1}")
        self.assertEqual(normalize_spotify_uri("nonsense"), "")
        self.assertEqual(normalize_spotify_uri(""), "")

    def test_song_save_and_clean(self):
        a = Artist.objects.create(name="Arijit Singh")
        s = Song.objects.create(title="Kesariya", artist=a, spotify_uri=f"https://open.spotify.com/track/{ID1}")
        self.assertEqual(s.spotify_uri, f"spotify:track:{ID1}")
        self.assertEqual(s.to_dict()["spotify_uri"], f"spotify:track:{ID1}")
        self.assertTrue(s.to_dict()["has_spotify"])
        s.spotify_uri = "bad value"
        with self.assertRaises(ValidationError):
            s.clean()


class TitleTests(TestCase):
    def test_base_title_and_normalize(self):
        self.assertEqual(base_title("Agar Tum Saath Ho (Rain Serenade)"), "Agar Tum Saath Ho")
        self.assertEqual(base_title("(Only Parens)"), "(Only Parens)")
        self.assertEqual(normalize("Tum Hi Aana!  "), "tum hi aana")


class FindTrackTests(TestCase):
    @patch("music.spotify_match.search_spotify_tracks")
    def test_strict_requires_artist_match(self, search):
        search.return_value = [track("Kesariya", "Some Cover Band")]
        self.assertIsNone(find_track("tok", "Kesariya (Saffron Sunset)", ["Arijit Singh"]))
        search.return_value = [track("Kesariya", "Pritam, Arijit Singh")]
        self.assertEqual(find_track("tok", "Kesariya (Saffron Sunset)", ["Arijit Singh"])["uri"], f"spotify:track:{ID1}")

    @patch("music.spotify_match.search_spotify_tracks")
    def test_loose_takes_top_result(self, search):
        search.return_value = [track("Something Else", "Nobody")]
        self.assertIsNone(find_track("tok", "Kesariya", ["Arijit Singh"]))
        self.assertIsNotNone(find_track("tok", "Kesariya", ["Arijit Singh"], loose=True))


class MatchSongsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("manvi", email="manvi@example.com", password="pw12345!")
        self.account = SpotifyAccount.objects.create(
            user=self.user, spotify_user_id="manvi123", access_token="tok", refresh_token="r", product="premium",
            expires_at=timezone.now() + timedelta(hours=1))
        self.arijit = Artist.objects.create(name="Arijit Singh")
        self.s1 = Song.objects.create(title="Kesariya (Saffron Sunset)", artist=self.arijit, duration=0)
        self.s2 = Song.objects.create(title="Totally Fake Song", artist=Artist.objects.create(name="Neon Orchard"))
        self.s3 = Song.objects.create(title="Already", artist=self.arijit, spotify_uri=f"spotify:track:{ID2}")

    def fake_search(self, token, q, market="", limit=5):
        return [track("Kesariya", "Arijit Singh", duration_ms=268000)] if "Kesariya" in q else []

    @patch("music.spotify_match.search_spotify_tracks")
    def test_match_saves_and_skips(self, search):
        search.side_effect = self.fake_search
        res = match_songs(self.account)
        status = {r.song.id: r.status for r in res}
        self.assertEqual(status, {self.s1.id: "matched", self.s2.id: "not_found", self.s3.id: "skipped"})
        self.s1.refresh_from_db(); self.s3.refresh_from_db()
        self.assertEqual(self.s1.spotify_uri, f"spotify:track:{ID1}")
        self.assertEqual(self.s1.duration, 268)                      # filled because it was 0
        self.assertEqual(self.s3.spotify_uri, f"spotify:track:{ID2}")  # untouched without force

    @patch("music.spotify_match.search_spotify_tracks")
    def test_dry_run_saves_nothing(self, search):
        search.side_effect = self.fake_search
        match_songs(self.account, dry_run=True)
        self.s1.refresh_from_db()
        self.assertEqual(self.s1.spotify_uri, "")

    @patch("music.spotify_match.search_spotify_tracks", side_effect=ValueError("boom"))
    def test_error_stops_run(self, _):
        res = match_songs(self.account)
        self.assertEqual(res[-1].status, "error")
        self.assertEqual(sum(1 for r in res if r.status == "error"), 1)
        self.assertLess(len(res), 3)   # stopped before processing every song

    @patch("music.spotify_match.search_spotify_tracks")
    def test_command(self, search):
        search.side_effect = self.fake_search
        out = StringIO()
        call_command("match_spotify_tracks", stdout=out)
        self.assertIn("Matched: 1", out.getvalue())
        self.s1.refresh_from_db()
        self.assertTrue(self.s1.spotify_uri)

    @patch("music.spotify_match.search_spotify_tracks")
    def test_settings_button_endpoint(self, search):
        search.side_effect = self.fake_search
        self.client.force_login(self.user)
        resp = self.client.post(reverse("spotify_match_songs"), {"next": "settings"}, follow=True)
        self.assertContains(resp, "Matched 1 song(s) on Spotify.")
        self.assertContains(resp, "Match catalog songs with Spotify")
        self.assertEqual(self.client.get(reverse("spotify_match_songs")).status_code, 405)

    def test_endpoint_requires_connection(self):
        other = User.objects.create_user("other", email="other@example.com", password="pw12345!")
        self.client.force_login(other)
        resp = self.client.post(reverse("spotify_match_songs"), follow=True)
        self.assertContains(resp, "Connect Spotify first")


class SearchHelperTests(TestCase):
    @patch("time.sleep")
    @patch("music.spotify_service.requests.get")
    def test_retries_on_rate_limit_then_returns_items(self, get, sleep):
        from unittest.mock import MagicMock
        from music.spotify_service import search_spotify_tracks
        limited = MagicMock(status_code=429, headers={"Retry-After": "1"})
        ok = MagicMock(status_code=200)
        ok.json.return_value = {"tracks": {"items": [track("Kesariya", "Arijit Singh")]}}
        get.side_effect = [limited, ok]
        items = search_spotify_tracks("tok", 'track:"Kesariya"', market="IN")
        self.assertEqual(len(items), 1)
        sleep.assert_called_once_with(1)
        self.assertEqual(get.call_args.kwargs["params"]["market"], "IN")

    @patch("music.spotify_service.requests.get")
    def test_401_raises_helpful_error(self, get):
        from unittest.mock import MagicMock
        from music.spotify_service import search_spotify_tracks
        get.return_value = MagicMock(status_code=401)
        with self.assertRaises(ValueError):
            search_spotify_tracks("bad", "q")


class ReplaceSongCommandTests(TestCase):
    def setUp(self):
        user = User.objects.create_user("manvi", email="manvi@example.com", password="pw12345!")
        SpotifyAccount.objects.create(user=user, spotify_user_id="m1", access_token="tok", product="premium",
                                      expires_at=timezone.now() + timedelta(hours=1))
        from music.models import Mood
        self.mood = Mood.objects.create(name="Driving")
        self.song = Song.objects.create(title="Neon Drift (Night Highway)", artist=Artist.objects.create(name="Neon Orchard"),
                                        duration=175, audio_url="https://example.com/a.mp3")
        self.song.moods.add(self.mood)

    @patch("music.management.commands.replace_song.search_spotify_tracks")
    def test_replace_by_search_keeps_moods(self, search):
        search.return_value = [track("Blinding Lights", "The Weeknd", duration_ms=200040)]
        out = StringIO()
        call_command("replace_song", self.song.id, "Blinding Lights The Weeknd", pick=1, stdout=out)
        self.song.refresh_from_db()
        self.assertEqual((self.song.title, self.song.artist.name), ("Blinding Lights", "The Weeknd"))
        self.assertEqual(self.song.spotify_uri, f"spotify:track:{ID1}")
        self.assertEqual(self.song.duration, 200)
        self.assertEqual(self.song.audio_url, "")
        self.assertEqual(list(self.song.moods.all()), [self.mood])
        self.assertEqual([a.name for a in self.song.artists.all()], ["The Weeknd"])

    @patch("music.management.commands.replace_song.fetch_spotify_track")
    def test_replace_by_link(self, fetch):
        fetch.return_value = track("Perfect", "Ed Sheeran", tid=ID2)
        call_command("replace_song", self.song.id, f"https://open.spotify.com/track/{ID2}?si=x", pick=1, stdout=StringIO())
        fetch.assert_called_once()
        self.song.refresh_from_db()
        self.assertEqual(self.song.title, "Perfect")

    def test_unknown_song_and_bad_language(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            call_command("replace_song", 99999, "x", pick=1, stdout=StringIO())
        with patch("music.management.commands.replace_song.search_spotify_tracks", return_value=[track("A", "B")]):
            with self.assertRaises(CommandError):
                call_command("replace_song", self.song.id, "q", pick=1, language="klingon", stdout=StringIO())
