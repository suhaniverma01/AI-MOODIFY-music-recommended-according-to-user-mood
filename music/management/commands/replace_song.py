from django.core.management.base import BaseCommand, CommandError

from music.models import Artist, Song, SpotifyAccount
from music.spotify_match import describe_track
from music.spotify_service import fetch_spotify_track, get_valid_access_token, search_spotify_tracks
from music.spotify_utils import normalize_spotify_uri


class Command(BaseCommand):
    help = ("Replace an existing catalog song with a real Spotify track. The song keeps its moods, genre, "
            "category and playlist entries; its title, artist, duration and Spotify track change, and old local audio is removed.")

    def add_arguments(self, parser):
        parser.add_argument("song_id", type=int, help="ID of the song to replace (shown as #id by match_spotify_tracks).")
        parser.add_argument("query", help='A Spotify link/URI, or search text like "Blinding Lights The Weeknd".')
        parser.add_argument("--pick", type=int, help="When searching, use result number N without asking.")
        parser.add_argument("--language", help="Also set the song language (e.g. english, hindi, instrumental).")
        parser.add_argument("--user", help="Username whose connected Spotify account is used.")

    def handle(self, *args, **opts):
        try:
            song = Song.objects.select_related("artist").get(pk=opts["song_id"])
        except Song.DoesNotExist:
            raise CommandError(f"No song with id {opts['song_id']}.")

        accounts = SpotifyAccount.objects.select_related("user")
        if opts["user"]:
            accounts = accounts.filter(user__username=opts["user"])
        account = next((a for a in accounts if a.is_connected), None)
        if not account:
            raise CommandError("No connected Spotify account found. Open Settings in MOODIFY and click 'Connect Spotify' first.")
        token = get_valid_access_token(account)
        if not token:
            raise CommandError("Could not get a Spotify token. Reconnect Spotify in Settings.")
        market = (account.country or "").strip()

        try:
            track = self._choose_track(token, market, opts)
        except ValueError as exc:
            raise CommandError(str(exc))
        if not track:
            self.stdout.write("Cancelled. Nothing was changed.")
            return

        old = f"#{song.id} {song.title} - {song.artist.name}"
        names = [a["name"] for a in track.get("artists", []) if a.get("name")]
        if not names:
            raise CommandError("Spotify returned a track with no artist; nothing changed.")
        main = Artist.objects.filter(name__iexact=names[0]).first() or Artist.objects.create(name=names[0])

        song.title = track["name"][:200]
        song.artist = main
        song.spotify_uri = track["uri"]
        song.duration = int((track.get("duration_ms") or 0) // 1000) or song.duration
        song.audio_file = ""
        song.audio_url = ""
        if opts.get("language"):
            valid = {k for k, _ in Song.LANGUAGES}
            if opts["language"] not in valid:
                raise CommandError(f"Unknown language. Choose from: {', '.join(sorted(valid))}")
            song.language = opts["language"]
        song.save()
        extra = [Artist.objects.filter(name__iexact=n).first() or Artist.objects.create(name=n) for n in names]
        song.artists.set(extra)

        self.stdout.write(self.style.SUCCESS(f"Replaced {old}\n   -> {describe_track(track)}  ({song.spotify_uri})"))

    def _choose_track(self, token, market, opts):
        query = opts["query"].strip()
        uri = normalize_spotify_uri(query)
        if uri:
            track = fetch_spotify_track(token, uri.split(":")[-1], market=market)
            if opts.get("pick") is None:
                self.stdout.write(f"Found: {describe_track(track)}")
                if input("Replace the song with this track? [y/N] ").strip().lower() != "y":
                    return None
            return track

        results = search_spotify_tracks(token, query, market=market, limit=5)
        if not results:
            raise ValueError("Spotify found nothing for that search. Try different words, or paste a Spotify link.")
        pick = opts.get("pick")
        if pick is None:
            self.stdout.write("Spotify results:")
            for i, t in enumerate(results, 1):
                self.stdout.write(f"  {i}. {describe_track(t)}")
            answer = input("Type the number to use (or press Enter to cancel): ").strip()
            if not answer.isdigit():
                return None
            pick = int(answer)
        if not 1 <= pick <= len(results):
            raise ValueError(f"Pick a number between 1 and {len(results)}.")
        return results[pick - 1]
