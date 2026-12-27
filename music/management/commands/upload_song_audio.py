import os
from pathlib import Path
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from music.models import Song


class Command(BaseCommand):
    help = "Upload and associate an authorized audio file (MP3, WAV, etc.) with a Song in the MOODIFY catalog."

    def add_arguments(self, parser):
        parser.add_argument("--song-id", type=int, help="ID of the song to update")
        parser.add_argument("--title", type=str, help="Title of the song (partial or exact match)")
        parser.add_argument("--file", type=str, required=True, help="Path to the audio file on disk (.mp3, .wav, .ogg, .m4a)")

    def handle(self, *args, **options):
        song_id = options.get("song_id")
        title = options.get("title")
        file_path = options.get("file")

        if not song_id and not title:
            raise CommandError("Please specify either --song-id or --title.")

        if song_id:
            song = Song.objects.filter(pk=song_id).first()
        else:
            song = Song.objects.filter(title__icontains=title).first()

        if not song:
            raise CommandError(f"Song not found matching query (id={song_id}, title={title}).")

        path = Path(file_path).resolve()
        if not path.exists():
            raise CommandError(f"Audio file not found on disk at: {path}")

        ext = path.suffix.lower()
        if ext not in [".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac"]:
            raise CommandError(f"Unsupported audio format: {ext}. Supported: mp3, wav, ogg, m4a, aac, flac.")

        dest_name = f"song-{song.pk}{ext}"
        with open(path, "rb") as fh:
            song.audio_file.save(dest_name, File(fh), save=True)

        self.stdout.write(self.style.SUCCESS(
            f"Successfully updated audio for Song #{song.id}: '{song.title}' by {song.artist.name}!\n"
            f" - File saved: {song.audio_file.name}\n"
            f" - Audio URL:  {song.audio_source}\n"
            f" - Size:       {os.path.getsize(song.audio_file.path)} bytes"
        ))

