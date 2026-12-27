"""Spotify OAuth views and connection management for MOODIFY."""
import logging
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from .models import SpotifyAccount
from .spotify_match import match_songs
from .spotify_service import (
    build_authorization_url,
    exchange_code_for_token,
    fetch_spotify_profile,
    generate_code_verifier,
    generate_state,
    get_valid_access_token,
    is_spotify_configured,
    sync_spotify_account,
)

logger = logging.getLogger(__name__)


@login_required
@require_GET
def spotify_connect(request):
    """Initiates the Spotify PKCE OAuth authorization flow."""
    if not is_spotify_configured():
        messages.warning(
            request,
            "Spotify integration is not configured. Please add SPOTIFY_CLIENT_ID to your environment (.env) file."
        )
        return redirect(request.GET.get("next") or "settings")

    verifier = generate_code_verifier()
    state = generate_state()

    # Store verifier, state, and matched redirect_uri in session
    dynamic_redirect = request.build_absolute_uri(reverse("spotify_callback"))
    request.session["spotify_code_verifier"] = verifier
    request.session["spotify_auth_state"] = state
    request.session["spotify_redirect_uri"] = dynamic_redirect
    request.session["spotify_next_url"] = request.GET.get("next") or "settings"

    auth_url = build_authorization_url(verifier, state, redirect_uri=dynamic_redirect)
    return redirect(auth_url)


@login_required
@require_GET
def spotify_callback(request):
    """Handles the redirect back from Spotify after user authorization."""
    next_url = request.session.get("spotify_next_url") or "settings"

    # 1. Check for errors returned by Spotify
    error = request.GET.get("error")
    if error:
        if error == "access_denied":
            messages.info(request, "Spotify connection was cancelled.")
        else:
            messages.error(request, f"Spotify authorization error: {error}")
        _clear_spotify_session(request)
        return redirect(next_url)

    # 2. Validate state token against CSRF
    state = request.GET.get("state")
    saved_state = request.session.get("spotify_auth_state")
    if not state or not saved_state or state != saved_state:
        messages.error(request, "Invalid or expired authorization session. Please try connecting again.")
        _clear_spotify_session(request)
        return redirect(next_url)

    # 3. Retrieve code and code verifier
    code = request.GET.get("code")
    verifier = request.session.get("spotify_code_verifier")
    if not code or not verifier:
        messages.error(request, "Missing authorization code or verifier. Please try connecting again.")
        _clear_spotify_session(request)
        return redirect(next_url)

    # 4. Exchange authorization code with PKCE verifier
    try:
        redirect_uri = request.session.get("spotify_redirect_uri") or request.build_absolute_uri(reverse("spotify_callback"))
        token_data = exchange_code_for_token(code, verifier, redirect_uri=redirect_uri)
        access_token = token_data.get("access_token")
        if not access_token:
            raise ValueError("No access token returned from Spotify.")

        # 5. Fetch profile info
        profile_data = fetch_spotify_profile(access_token)

        # 6. Save or update account in database
        account = sync_spotify_account(request.user, token_data, profile_data)
        tier = f" ({account.product.capitalize()})" if account.product else ""
        messages.success(request, f"Successfully connected to Spotify as {account.display_name}{tier}!")
    except Exception as exc:
        logger.exception("Failed to connect Spotify account for user %s: %s", request.user, exc)
        messages.error(request, f"Failed to connect Spotify: {exc}")

    _clear_spotify_session(request)
    return redirect(next_url)


@login_required
@require_POST
def spotify_disconnect(request):
    """Disconnects and clears the user's Spotify account."""
    next_url = request.POST.get("next") or request.GET.get("next") or "settings"
    try:
        account = SpotifyAccount.objects.filter(user=request.user).first()
        if account:
            account.delete()
            messages.success(request, "Your Spotify account has been disconnected.")
        else:
            messages.info(request, "No connected Spotify account was found.")
    except Exception as exc:
        logger.exception("Error disconnecting Spotify for user %s: %s", request.user, exc)
        messages.error(request, "Could not disconnect Spotify account.")

    return redirect(next_url)


@login_required
@require_POST
def spotify_match_songs(request):
    """Find Spotify tracks for catalog songs that don't have one yet (strict matching, safe to re-run)."""
    next_url = request.POST.get("next") or "settings"
    account = SpotifyAccount.objects.filter(user=request.user).first()
    if not account or not account.is_connected:
        messages.error(request, "Connect Spotify first, then match the catalog.")
        return redirect(next_url)

    try:
        results = match_songs(account, limit=80)
    except Exception as exc:
        logger.exception("Spotify catalog matching failed for %s: %s", request.user, exc)
        messages.error(request, f"Could not match songs with Spotify: {exc}")
        return redirect(next_url)

    matched = sum(1 for r in results if r.status == "matched")
    missing = sum(1 for r in results if r.status == "not_found")
    errors = [r for r in results if r.status == "error"]
    if errors:
        messages.error(request, f"Spotify matching stopped after {matched} match(es): {errors[0].detail}")
    elif matched or missing:
        msg = f"Matched {matched} song(s) on Spotify."
        if missing:
            msg += f" {missing} had no confident match; add them in the admin or run the match_spotify_tracks command with --loose."
        messages.success(request, msg)
    else:
        messages.info(request, "Every song already has a Spotify track.")
    return redirect(next_url)


@login_required
@require_GET
def spotify_status_api(request):
    """JSON API endpoint returning the Spotify connection state for the active user."""
    account = SpotifyAccount.objects.filter(user=request.user).first()
    configured = is_spotify_configured()

    if not account or not account.is_connected:
        return JsonResponse({
            "configured": configured,
            "connected": False,
            "display_name": "",
            "spotify_user_id": "",
            "product": "",
            "is_premium": False,
            "avatar_url": "",
        })

    return JsonResponse({
        "configured": configured,
        "connected": True,
        "display_name": account.display_name,
        "spotify_user_id": account.spotify_user_id,
        "product": account.product,
        "is_premium": account.is_premium,
        "avatar_url": account.avatar_url,
        "connected_at": account.connected_at.isoformat() if account.connected_at else None,
    })


@login_required
@require_GET
def spotify_token_api(request):
    """JSON API providing a fresh access token for the Spotify Web Playback SDK."""
    account = SpotifyAccount.objects.filter(user=request.user).first()
    if not account or not account.is_connected:
        return JsonResponse({"error": "Spotify is not connected."}, status=400)

    token = get_valid_access_token(account)
    if not token:
        return JsonResponse({"error": "Could not obtain a valid Spotify access token."}, status=502)

    return JsonResponse({
        "token": token,
        "product": account.product,
        "is_premium": account.is_premium,
    })


def _clear_spotify_session(request):
    """Utility to clean temporary Spotify OAuth state from the session."""
    request.session.pop("spotify_code_verifier", None)
    request.session.pop("spotify_auth_state", None)
    request.session.pop("spotify_redirect_uri", None)
    request.session.pop("spotify_next_url", None)

