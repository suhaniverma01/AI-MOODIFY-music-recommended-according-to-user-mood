from django.core.management.base import BaseCommand, CommandError

from music.models import Song, SpotifyAccount
from music.spotify_match import match_songs


class Command(BaseCommand):
    help = ("Find each catalog song on Spotify and store its track URI, so connected Premium users "
            "can play full songs through the Spotify Web Playback SDK.")

    def add_arguments(self, parser):
        parser.add_argument("--user", help="Username whose connected Spotify account is used (default: first connected account).")
        parser.add_argument("--song-id", type=int, help="Only match this song id.")
        parser.add_argument("--force", action="store_true", help="Re-match songs that already have a Spotify track.")
        parser.add_argument("--loose", action="store_true", help="Accept the top Spotify result even if the artist/title don't match closely.")
        parser.add_argument("--dry-run", action="store_true", help="Show matches without saving them.")
        parser.add_argument("--limit", type=int, help="Maximum number of songs to look up.")

    def handle(self, *args, **opts):
        accounts = SpotifyAccount.objects.select_related("user")
        if opts["user"]:
            accounts = accounts.filter(user__username=opts["user"])
        account = next((a for a in accounts if a.is_connected), None)
        if not account:
            raise CommandError("No connected Spotify account found. Log in to MOODIFY, open Settings and click 'Connect Spotify' first.")

        songs = Song.objects.select_related("artist").prefetch_related("artists").order_by("id")
        if opts["song_id"]:
            songs = songs.filter(pk=opts["song_id"])

        self.stdout.write(f"Using Spotify account: {account.display_name or account.user.username}"
                          f"{' (dry run)' if opts['dry_run'] else ''}\n")

        def show(res):
            label = f"#{res.song.id:<3} {res.song.title[:42]:<42} | {res.song.artist.name[:20]:<20} -> "
            if res.status == "matched":
                self.stdout.write(self.style.SUCCESS(label + res.detail))
            elif res.status == "skipped":
                self.stdout.write(label + "(already matched)")
            elif res.status == "not_found":
                self.stdout.write(self.style.WARNING(label + "NOT FOUND"))
            else:
                self.stdout.write(self.style.ERROR(label + f"ERROR: {res.detail}"))

        try:
            results = match_songs(account, songs, force=opts["force"], loose=opts["loose"],
                                  dry_run=opts["dry_run"], limit=opts["limit"], progress=show)
        except ValueError as exc:
            raise CommandError(str(exc))

        count = lambda s: sum(1 for r in results if r.status == s)
        self.stdout.write(f"\nMatched: {count('matched')}  Already had: {count('skipped')}  "
                          f"Not found: {count('not_found')}  Errors: {count('error')}")
        if count("not_found"):
            self.stdout.write("Tip: add a missing track by hand in /admin/ (Song -> Spotify uri), or retry with --loose.")
