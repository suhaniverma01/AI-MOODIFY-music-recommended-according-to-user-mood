"""Unit tests for Spotify OAuth PKCE integration and Web Playback SDK endpoints."""
import base64
import hashlib
from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from music.models import SpotifyAccount
from music.spotify_service import (
    build_authorization_url,
    exchange_code_for_token,
    fetch_spotify_profile,
    generate_code_challenge,
    generate_code_verifier,
    generate_state,
    get_valid_access_token,
    is_spotify_configured,
    refresh_spotify_token,
    sync_spotify_account,
)

User = get_user_model()


class SpotifyPKCETests(TestCase):
    def test_generate_code_verifier_format_and_length(self):
        verifier = generate_code_verifier(64)
        self.assertEqual(len(verifier), 64)
        # RFC 7636 allows [A-Za-z0-9-._~]
        allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~")
        self.assertTrue(set(verifier).issubset(allowed))

    def test_generate_code_challenge_rfc_standard(self):
        verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
        expected_digest = hashlib.sha256(verifier.encode("utf-8")).digest()
        expected_challenge = base64.urlsafe_b64encode(expected_digest).decode("utf-8").rstrip("=")
        actual_challenge = generate_code_challenge(verifier)
        self.assertEqual(actual_challenge, expected_challenge)
        self.assertNotIn("=", actual_challenge)
        self.assertNotIn("+", actual_challenge)
        self.assertNotIn("/", actual_challenge)

    def test_generate_state(self):
        state1 = generate_state()
        state2 = generate_state()
        self.assertNotEqual(state1, state2)
        self.assertGreaterEqual(len(state1), 32)

    @override_settings(
        SPOTIFY_CLIENT_ID="test_client_id_12345",
        SPOTIFY_REDIRECT_URI="http://127.0.0.1:8000/spotify/callback/",
        SPOTIFY_SCOPES=["user-read-private", "streaming"]
    )
    def test_build_authorization_url(self):
        verifier = generate_code_verifier()
        state = "random_csrf_token"
        url = build_authorization_url(verifier, state)
        self.assertTrue(url.startswith("https://accounts.spotify.com/authorize?"))
        self.assertIn("client_id=test_client_id_12345", url)
        self.assertIn("redirect_uri=http%3A%2F%2F127.0.0.1%3A8000%2Fspotify%2Fcallback%2F", url)
        self.assertIn("response_type=code", url)
        self.assertIn("code_challenge_method=S256", url)
        self.assertIn("state=random_csrf_token", url)
        self.assertIn("scope=user-read-private+streaming", url)


class SpotifyAccountModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="spotuser", password="password123")

    def test_account_creation_and_properties(self):
        account = SpotifyAccount.objects.create(
            user=self.user,
            spotify_user_id="spotify_user_42",
            display_name="Spotify Tester",
            product="premium",
            access_token="initial_access_token",
            refresh_token="initial_refresh_token",
            expires_at=timezone.now() + timedelta(hours=1),
        )
        self.assertTrue(account.is_connected)
        self.assertTrue(account.is_premium)
        self.assertFalse(account.is_token_expired())
        self.assertIn("Spotify Tester", str(account))

    def test_token_expiration_detection(self):
        account = SpotifyAccount.objects.create(
            user=self.user,
            spotify_user_id="spotify_user_42",
            access_token="expired_token",
            expires_at=timezone.now() - timedelta(minutes=5),
        )
        self.assertTrue(account.is_token_expired())


class SpotifyViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="audiophile", email="audio@moodify.test", password="password123")
        self.client.login(username="audiophile", password="password123")

    @override_settings(SPOTIFY_CLIENT_ID="")
    def test_connect_redirects_with_warning_when_unconfigured(self):
        resp = self.client.get(reverse("spotify_connect"))
        self.assertEqual(resp.status_code, 302)
        # Redirects to settings
        self.assertIn(reverse("settings"), resp.url)

    @override_settings(
        SPOTIFY_CLIENT_ID="valid_spotify_client_id",
        SPOTIFY_REDIRECT_URI="http://127.0.0.1:8000/spotify/callback/"
    )
    def test_connect_initiates_pkce_session(self):
        resp = self.client.get(reverse("spotify_connect"))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp.url.startswith("https://accounts.spotify.com/authorize"))
        session = self.client.session
        self.assertIn("spotify_code_verifier", session)
        self.assertIn("spotify_auth_state", session)

    def test_callback_handles_user_denied_gracefully(self):
        session = self.client.session
        session["spotify_auth_state"] = "test_state"
        session["spotify_code_verifier"] = "test_verifier"
        session.save()

        resp = self.client.get(reverse("spotify_callback") + "?error=access_denied&state=test_state")
        self.assertEqual(resp.status_code, 302)
        # Session tokens should be cleared
        self.assertNotIn("spotify_code_verifier", self.client.session)

    def test_callback_rejects_state_mismatch(self):
        session = self.client.session
        session["spotify_auth_state"] = "valid_state"
        session["spotify_code_verifier"] = "test_verifier"
        session.save()

        resp = self.client.get(reverse("spotify_callback") + "?code=somecode&state=wrong_state")
        self.assertEqual(resp.status_code, 302)
        # Account should not be created
        self.assertFalse(SpotifyAccount.objects.filter(user=self.user).exists())

    @patch("music.spotify_views.fetch_spotify_profile")
    @patch("music.spotify_views.exchange_code_for_token")
    def test_callback_successful_exchange_and_sync(self, mock_exchange, mock_profile):
        mock_exchange.return_value = {
            "access_token": "mock_access_token_xyz",
            "refresh_token": "mock_refresh_token_abc",
            "expires_in": 3600,
            "token_type": "Bearer",
            "scope": "user-read-private streaming",
        }
        mock_profile.return_value = {
            "id": "spotify_user_999",
            "display_name": "Test Spotify Name",
            "email": "spotify_user@example.com",
            "product": "premium",
            "images": [{"url": "https://example.com/avatar.jpg"}],
            "country": "IN",
        }

        session = self.client.session
        session["spotify_auth_state"] = "correct_state"
        session["spotify_code_verifier"] = "secret_verifier"
        session.save()

        resp = self.client.get(reverse("spotify_callback") + "?code=good_code&state=correct_state")
        self.assertEqual(resp.status_code, 302)

        account = SpotifyAccount.objects.get(user=self.user)
        self.assertEqual(account.spotify_user_id, "spotify_user_999")
        self.assertEqual(account.display_name, "Test Spotify Name")
        self.assertEqual(account.product, "premium")
        self.assertEqual(account.access_token, "mock_access_token_xyz")
        self.assertTrue(account.is_connected)

    def test_disconnect_removes_account(self):
        SpotifyAccount.objects.create(
            user=self.user,
            spotify_user_id="to_delete",
            access_token="token_to_remove"
        )
        self.assertTrue(SpotifyAccount.objects.filter(user=self.user).exists())

        resp = self.client.post(reverse("spotify_disconnect"))
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(SpotifyAccount.objects.filter(user=self.user).exists())

    def test_status_api_disconnected(self):
        resp = self.client.get(reverse("api_spotify_status"))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertFalse(data["connected"])

    def test_status_api_connected(self):
        SpotifyAccount.objects.create(
            user=self.user,
            spotify_user_id="user_status_test",
            display_name="Status User",
            product="premium",
            access_token="valid_token",
            expires_at=timezone.now() + timedelta(hours=1),
        )
        resp = self.client.get(reverse("api_spotify_status"))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["connected"])
        self.assertEqual(data["display_name"], "Status User")
        self.assertTrue(data["is_premium"])

