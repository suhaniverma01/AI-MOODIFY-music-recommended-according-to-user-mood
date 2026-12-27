"""Spotify API service integration for MOODIFY.

Implements Spotify OAuth 2.0 Authorization Code with PKCE (Proof Key for Code Exchange).
No client secrets are used or stored.
"""
import base64
import hashlib
import logging
import secrets
from datetime import timedelta
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.utils import timezone

from .models import SpotifyAccount

logger = logging.getLogger(__name__)

SPOTIFY_AUTH_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_API_ME_URL = "https://api.spotify.com/v1/me"

PKCE_CHARACTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~"


def generate_code_verifier(length: int = 64) -> str:
    """Generate a high-entropy cryptographically random code verifier string (RFC 7636)."""
    return "".join(secrets.choice(PKCE_CHARACTERS) for _ in range(max(43, min(128, length))))


def generate_code_challenge(code_verifier: str) -> str:
    """Calculate the code challenge using SHA-256 and unpadded URL-safe Base64."""
    digest = hashlib.sha256(code_verifier.encode("utf-8")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("utf-8")
    return challenge.rstrip("=")


def generate_state(length: int = 32) -> str:
    """Generate a random state string to protect against CSRF attacks."""
    return secrets.token_urlsafe(length)


def is_spotify_configured() -> bool:
    """Check if SPOTIFY_CLIENT_ID is properly configured."""
    client_id = getattr(settings, "SPOTIFY_CLIENT_ID", "")
    return bool(client_id and client_id.strip())


def build_authorization_url(code_verifier: str, state: str, redirect_uri: str = None) -> str:
    """Build the Spotify authorization URL with PKCE parameters."""
    client_id = getattr(settings, "SPOTIFY_CLIENT_ID", "").strip()
    if not redirect_uri:
        redirect_uri = getattr(settings, "SPOTIFY_REDIRECT_URI", "").strip()
    scopes = " ".join(getattr(settings, "SPOTIFY_SCOPES", []))

    code_challenge = generate_code_challenge(code_verifier)

    params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "state": state,
        "scope": scopes,
        "code_challenge_method": "S256",
        "code_challenge": code_challenge,
    }
    return f"{SPOTIFY_AUTH_URL}?{urlencode(params)}"


def exchange_code_for_token(code: str, code_verifier: str, redirect_uri: str = None) -> dict:
    """Exchange authorization code and PKCE code verifier for access & refresh tokens."""
    client_id = getattr(settings, "SPOTIFY_CLIENT_ID", "").strip()
    if not redirect_uri:
        redirect_uri = getattr(settings, "SPOTIFY_REDIRECT_URI", "").strip()

    payload = {
        "client_id": client_id,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
    }
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
    }

    resp = requests.post(SPOTIFY_TOKEN_URL, data=payload, headers=headers, timeout=15)
    if resp.status_code != 200:
        logger.error("Spotify token exchange failed (%s): %s", resp.status_code, resp.text)
        try:
            err_data = resp.json()
            err_msg = err_data.get("error_description") or err_data.get("error") or "Token exchange failed"
        except Exception:
            err_msg = f"HTTP {resp.status_code}: {resp.text}"
        raise ValueError(f"Spotify token exchange error: {err_msg}")

    return resp.json()


def refresh_spotify_token(refresh_token: str) -> dict:
    """Refresh an expired Spotify access token using PKCE token refresh."""
    client_id = getattr(settings, "SPOTIFY_CLIENT_ID", "").strip()

    payload = {
        "client_id": client_id,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
    }

    resp = requests.post(SPOTIFY_TOKEN_URL, data=payload, headers=headers, timeout=15)
    if resp.status_code != 200:
        logger.error("Spotify token refresh failed (%s): %s", resp.status_code, resp.text)
        try:
            err_data = resp.json()
            err_msg = err_data.get("error_description") or err_data.get("error") or "Token refresh failed"
        except Exception:
            err_msg = f"HTTP {resp.status_code}: {resp.text}"
        raise ValueError(f"Spotify token refresh error: {err_msg}")

    return resp.json()


def fetch_spotify_profile(access_token: str) -> dict:
    """Fetch user profile details from the Spotify Web API."""
    headers = {
        "Authorization": f"Bearer {access_token}",
    }
    resp = requests.get(SPOTIFY_API_ME_URL, headers=headers, timeout=15)
    if resp.status_code != 200:
        logger.error("Failed to fetch Spotify user profile (%s): %s", resp.status_code, resp.text)
        raise ValueError(f"Failed to fetch profile: HTTP {resp.status_code}")

    return resp.json()


def sync_spotify_account(user, token_data: dict, profile_data: dict) -> SpotifyAccount:
    """Create or update a SpotifyAccount record from token and profile data."""
    expires_in = token_data.get("expires_in", 3600)
    expires_at = timezone.now() + timedelta(seconds=int(expires_in))

    # Extract primary avatar URL if available
    images = profile_data.get("images") or []
    avatar_url = ""
    if images and isinstance(images, list):
        avatar_url = images[0].get("url", "")

    account, _ = SpotifyAccount.objects.get_or_create(user=user)
    account.spotify_user_id = profile_data.get("id") or ""
    account.display_name = profile_data.get("display_name") or profile_data.get("id") or ""
    account.email = profile_data.get("email") or ""
    account.product = profile_data.get("product") or "free"
    account.avatar_url = avatar_url
    account.country = profile_data.get("country") or ""
    account.access_token = token_data.get("access_token", "")
    if token_data.get("refresh_token"):
        account.refresh_token = token_data.get("refresh_token")
    account.token_type = token_data.get("token_type", "Bearer")
    account.expires_at = expires_at
    account.scopes = token_data.get("scope", "")
    account.save()

    return account


def get_valid_access_token(account: SpotifyAccount) -> str:
    """Return a valid access token for the SpotifyAccount, refreshing it if expired."""
    if not account or not account.access_token:
        return ""

    if not account.is_token_expired():
        return account.access_token

    if not account.refresh_token:
        logger.warning("Spotify token is expired and no refresh token is present for user %s", account.user)
        return ""

    try:
        new_data = refresh_spotify_token(account.refresh_token)
        account.access_token = new_data.get("access_token", account.access_token)
        expires_in = new_data.get("expires_in", 3600)
        account.expires_at = timezone.now() + timedelta(seconds=int(expires_in))
        if new_data.get("refresh_token"):
            account.refresh_token = new_data.get("refresh_token")
        account.save(update_fields=["access_token", "expires_at", "refresh_token", "updated_at"])
        return account.access_token
    except Exception as exc:
        logger.error("Automatic token refresh failed for %s: %s", account.user, exc)
        return ""



SPOTIFY_API_SEARCH_URL = "https://api.spotify.com/v1/search"


def search_spotify_tracks(access_token: str, query: str, market: str = "", limit: int = 5) -> list:
    """Search Spotify for tracks. Returns a list of track dicts (may be empty).

    Handles HTTP 429 (rate limiting) by waiting for the Retry-After period (max 3 retries).
    Raises ValueError on authorization problems or other API errors.
    """
    import time

    params = {"q": query, "type": "track", "limit": max(1, min(10, int(limit)))}
    if market:
        params["market"] = market
    headers = {"Authorization": f"Bearer {access_token}"}

    for attempt in range(4):
        resp = requests.get(SPOTIFY_API_SEARCH_URL, params=params, headers=headers, timeout=15)
        if resp.status_code == 429 and attempt < 3:
            wait = min(30, int(resp.headers.get("Retry-After", "2") or 2))
            logger.warning("Spotify search rate limited; waiting %ss", wait)
            time.sleep(wait)
            continue
        if resp.status_code == 401:
            raise ValueError("Spotify rejected the access token (401). Reconnect Spotify in Settings and try again.")
        if resp.status_code != 200:
            logger.error("Spotify search failed (%s): %s", resp.status_code, resp.text[:300])
            raise ValueError(f"Spotify search failed: HTTP {resp.status_code}")
        return ((resp.json().get("tracks") or {}).get("items")) or []
    return []


SPOTIFY_API_TRACK_URL = "https://api.spotify.com/v1/tracks/{track_id}"


def fetch_spotify_track(access_token: str, track_id: str, market: str = "") -> dict:
    """Fetch one track's details (name, artists, duration, uri) from the Spotify Web API."""
    params = {"market": market} if market else {}
    resp = requests.get(
        SPOTIFY_API_TRACK_URL.format(track_id=track_id),
        params=params, headers={"Authorization": f"Bearer {access_token}"}, timeout=15,
    )
    if resp.status_code == 404:
        raise ValueError("That Spotify track was not found. Check the link.")
    if resp.status_code == 401:
        raise ValueError("Spotify rejected the access token (401). Reconnect Spotify in Settings and try again.")
    if resp.status_code != 200:
        raise ValueError(f"Spotify track lookup failed: HTTP {resp.status_code}")
    return resp.json()
