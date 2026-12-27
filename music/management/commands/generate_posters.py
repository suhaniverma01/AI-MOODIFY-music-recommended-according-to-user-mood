"""Regenerate poster-style artwork for albums (and songs) already in the database.

    python manage.py generate_posters              # every album + song covers
    python manage.py generate_posters --missing    # only albums with no cover yet
    python manage.py generate_posters --albums-only

Albums get an original typographic poster. Songs that belong to an album drop their old placeholder
so they inherit the album poster; stand-alone songs get their own poster.
Want official artwork instead? Upload it per album in /admin/ (Album -> Cover image); this command
will skip any album you pass --missing for.
"""
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand

from music.models import Album, Song
from music.posters import make_poster


class Command(BaseCommand):
    help = "Generate poster-style cover artwork for albums and songs."

    def add_arguments(self, parser):
        parser.add_argument("--missing", action="store_true", help="Only albums/songs without a cover image.")
        parser.add_argument("--albums-only", action="store_true", help="Leave song covers untouched.")

    def handle(self, *args, **opts):
        n_alb = n_song = 0
        for al in Album.objects.select_related("artist", "category"):
            if opts["missing"] and al.cover_image:
                continue
            if al.cover_image:
                al.cover_image.delete(save=False)
            slug = al.category.slug if al.category_id else ""
            al.cover_image.save(f"album-{al.pk}.png", ContentFile(make_poster(
                al.name, al.artist.name, al.get_album_type_display(), slug, seed=al.pk)), save=True)
            n_alb += 1
            self.stdout.write(f"  album  {al.name}")

        if not opts["albums_only"]:
            for song in Song.objects.select_related("artist", "album", "category", "album__category"):
                if song.album_id:
                    if song.cover_image and not opts["missing"]:
                        song.cover_image.delete(save=False)
                        song.cover_image = ""
                        song.save(update_fields=["cover_image"])
                        n_song += 1
                    continue
                if opts["missing"] and song.cover_image:
                    continue
                slug = song.category.slug if song.category_id else ""
                song.cover_image.save(f"cover-{song.pk}.png", ContentFile(make_poster(
                    song.title, song.artist.name, "Single", slug, seed=song.pk)), save=True)
                n_song += 1
        self.stdout.write(self.style.SUCCESS(f"Done: {n_alb} album posters, {n_song} song covers updated."))
