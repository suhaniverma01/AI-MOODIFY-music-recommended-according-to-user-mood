"""Match MOODIFY catalog songs to Spotify tracks so they can play through the Web Playback SDK."""
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Callable, Iterable, List, Optional

from .models import Song
from .spotify_service import get_valid_access_token, search_spotify_tracks

_PARENS_RE = re.compile(r"\s*[\(\[][^)\]]*[\)\]]\s*")
_NON_WORD_RE = re.compile(r"[^\w\s]", re.UNICODE)
TITLE_THRESHOLD = 0.78


def normalize(text: str) -> str:
    """Lowercase, strip accents/punctuation and collapse whitespace for fuzzy comparison."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    text = _NON_WORD_RE.sub(" ", text.replace("&", " and "))
    return " ".join(text.split())


def base_title(title: str) -> str:
    """'Agar Tum Saath Ho (Rain Serenade)' -> 'Agar Tum Saath Ho'."""
    stripped = _PARENS_RE.sub(" ", title or "").strip()
    return stripped or (title or "").strip()


def song_artist_names(song: Song) -> List[str]:
    names = [song.artist.name]
    names += [a.name for a in song.artists.all() if a.name not in names]
    return [n for n in names if n]


def _artist_matches(wanted: Iterable[str], found: Iterable[str]) -> bool:
    for w in (normalize(x) for x in wanted):
        for f in (normalize(x) for x in found):
            if w and f and (w == f or w in f or f in w):
                return True
    return False


def score_track(track: dict, title: str, artists: List[str]) -> tuple:
    """Return (title_similarity, artist_matches) for a Spotify track result."""
    want = normalize(base_title(title))
    got = normalize(base_title(track.get("name", "")))
    ratio = 1.0 if want and want == got else SequenceMatcher(None, want, got).ratio()
    found_artists = [a.get("name", "") for a in track.get("artists", [])]
    return ratio, _artist_matches(artists, found_artists)


def find_track(access_token: str, title: str, artists: List[str], market: str = "", loose: bool = False) -> Optional[dict]:
    """Find the best Spotify track for a title + artists.

    Strict mode (default) only accepts a result whose artist matches and whose title is similar,
    so a wrong song never gets attached. Loose mode accepts the top search result.
    """
    clean_title = base_title(title)
    primary = artists[0] if artists else ""
    queries = [f'track:"{clean_title}" artist:"{primary}"'] if primary else [f'track:"{clean_title}"']
    queries.append(f"{clean_title} {primary}".strip())

    first_result = None
    for q in queries:
        tracks = search_spotify_tracks(access_token, q, market=market)
        if tracks and first_result is None:
            first_result = tracks[0]
        best, best_score = None, 0.0
        for t in tracks:
            ratio, artist_ok = score_track(t, title, artists)
            if artist_ok and ratio >= TITLE_THRESHOLD and ratio > best_score:
                best, best_score = t, ratio
        if best:
            return best
    return first_result if loose else None


@dataclass
class MatchResult:
    song: Song
    status: str            # "matched" | "skipped" | "not_found" | "error"
    track: Optional[dict] = None
    detail: str = ""


def describe_track(track: dict) -> str:
    names = ", ".join(a.get("name", "") for a in track.get("artists", []))
    return f'{track.get("name", "")} - {names}'


def match_songs(account, songs=None, *, force=False, loose=False, dry_run=False, limit=None,
                progress: Optional[Callable[[MatchResult], None]] = None) -> List[MatchResult]:
    """Match songs to Spotify tracks using the connected account's token.

    By default only songs without a spotify_uri are processed. Songs that already have playable
    local audio are still matched (Spotify then plays the full track for connected Premium users).
    """
    token = get_valid_access_token(account)
    if not token:
        raise ValueError("Could not get a valid Spotify access token. Reconnect Spotify in Settings.")
    market = (getattr(account, "country", "") or "").strip()

    qs = songs if songs is not None else Song.objects.select_related("artist").prefetch_related("artists").all()
    results: List[MatchResult] = []
    processed = 0
    for song in qs:
        if song.spotify_uri and not force:
            res = MatchResult(song, "skipped", detail="already has a Spotify track")
        elif limit is not None and processed >= limit:
            break
        else:
            processed += 1
            try:
                track = find_track(token, song.title, song_artist_names(song), market=market, loose=loose)
            except ValueError as exc:
                res = MatchResult(song, "error", detail=str(exc))
            else:
                if not track:
                    res = MatchResult(song, "not_found", detail="no confident match on Spotify")
                else:
                    res = MatchResult(song, "matched", track=track, detail=describe_track(track))
                    if not dry_run:
                        song.spotify_uri = track["uri"]
                        fields = ["spotify_uri", "updated_at"]
                        if not song.duration and track.get("duration_ms"):
                            song.duration = int(track["duration_ms"] // 1000)
                            fields.append("duration")
                        song.save(update_fields=fields)
        results.append(res)
        if progress:
            progress(res)
        if res.status == "error":
            break  # auth/API problem: stop instead of hammering Spotify
    return results
