"""Import cover images for songs from a folder, matching file names to song titles.

    python manage.py import_song_images                       # uses ./seed_images/songs
    python manage.py import_song_images path/to/folder
    python manage.py import_song_images --dry-run             # show matches only

File names only need to resemble the song title: "Rowdy Baby.jpg" matches
"Rowdy Baby (Funky Tamil Groove)". Square-ish images are centre-cropped; portrait/landscape posters
are fitted whole over a blurred copy of themselves so no text gets cut off.
Albums whose current cover is a generated poster take the cover of their most popular song that
has artwork (only songs by the album's own artist). Use --keep-album-posters to skip that.
"""
import io
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from PIL import Image, ImageFilter, ImageOps

from music.models import Album, Song

EXTS = {".jpg", ".jpeg", ".png", ".webp"}
SIZE = 800


def norm(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower().replace("&", " and ")
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def base(title):
    return re.sub(r"\s*[\(\[][^)\]]*[\)\]]\s*", " ", title or "").strip() or title


def to_square(path):
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    w, h = im.size
    if 0.88 <= w / h <= 1.14:                                   # near-square: centre crop
        side = min(w, h)
        im = im.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
    else:                                                       # poster: fit whole image on blurred backdrop
        side = max(w, h)
        bg = ImageOps.fit(im, (side, side), Image.LANCZOS).filter(ImageFilter.GaussianBlur(side / 28))
        bg = Image.blend(bg, Image.new("RGB", bg.size, (12, 8, 30)), .35)
        bg.paste(im, ((side - w) // 2, (side - h) // 2))
        im = bg
    if im.width > SIZE:
        im = im.resize((SIZE, SIZE), Image.LANCZOS)
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=90, optimize=True)
    return buf.getvalue()


def best_song(stem, songs):
    n = norm(stem)
    scored = []
    for s in songs:
        b = norm(base(s.title)); full = norm(s.title)
        if n == b or n == full: sc = 1.0
        elif n and (n in b or b in n): sc = .92
        else: sc = SequenceMatcher(None, n, b).ratio()
        scored.append((sc, s))
    scored.sort(key=lambda x: -x[0])
    return scored[0] if scored and scored[0][0] >= .75 else (0, None)


class Command(BaseCommand):
    help = "Import song cover images from a folder by matching file names to song titles."

    def add_arguments(self, parser):
        parser.add_argument("folder", nargs="?", default=str(Path(settings.BASE_DIR) / "seed_images" / "songs"))
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--keep-album-posters", action="store_true")

    def handle(self, *args, **o):
        folder = Path(o["folder"])
        if not folder.is_dir():
            raise CommandError(f"Folder not found: {folder}")
        songs = list(Song.objects.select_related("artist", "album"))
        done, unmatched, used = 0, [], {}
        for f in sorted(folder.iterdir()):
            if f.suffix.lower() not in EXTS:
                continue
            score, song = best_song(f.stem, songs)
            if not song:
                unmatched.append(f.name); continue
            if song.pk in used:
                self.stdout.write(self.style.WARNING(f"  ! {f.name} also matches '{song.title}' (already set by {used[song.pk]})"))
                continue
            used[song.pk] = f.name
            self.stdout.write(f"  {f.name:34} -> {song.title}  [{song.artist.name}]")
            if not o["dry_run"]:
                if song.cover_image:
                    song.cover_image.delete(save=False)
                song.cover_image.save(f"cover-{song.pk}.jpg", ContentFile(to_square(f)), save=True)
            done += 1

        albums = 0
        if not o["keep_album_posters"] and not o["dry_run"]:
            for al in Album.objects.select_related("artist"):
                cands = [s for s in al.songs.all().order_by("-popularity")
                         if s.pk in used and s.artist_id == al.artist_id]    # never borrow another artist's art
                if cands:
                    src = cands[0]
                    if al.cover_image:
                        al.cover_image.delete(save=False)
                    al.cover_image.save(f"album-{al.pk}.jpg", ContentFile(to_square(folder / used[src.pk])), save=True)
                    albums += 1
        self.stdout.write(self.style.SUCCESS(f"Matched {done} images, updated {albums} album covers."))
        if unmatched:
            self.stdout.write(self.style.WARNING("No song found for: " + ", ".join(unmatched)))
        missing = [s.title for s in songs if s.pk not in used]
        if missing:
            self.stdout.write("Songs without an image: " + "; ".join(missing))
