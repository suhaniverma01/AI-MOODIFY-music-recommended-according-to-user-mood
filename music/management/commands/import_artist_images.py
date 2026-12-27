"""Import artist photos from a folder, matching file names to artist names.

    python manage.py import_artist_images --list         # print every artist in your database
    python manage.py import_artist_images                # uses ./seed_images/artists
    python manage.py import_artist_images path/to/folder
    python manage.py import_artist_images --dry-run

"Arijit Singh.jpg", "arijit-singh.png" or "arijit_singh.webp" all match the artist "Arijit Singh".
Photos are cropped to a square, keeping the upper part of the picture so faces are not cut off.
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

from music.models import Artist

EXTS = {".jpg", ".jpeg", ".png", ".webp"}
SIZE = 600


def norm(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower().replace("&", " and ")
    return " ".join(re.sub(r"[^\w\s]", " ", text.replace("_", " ").replace("-", " ")).split())


def to_square(path):
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    w, h = im.size
    if 1.25 < w / h <= 1.6:                  # wide group shot: keep everyone, fill the sides with a blurred copy
        side = w
        bg = ImageOps.fit(im, (side, side), Image.LANCZOS).filter(ImageFilter.GaussianBlur(side / 22))
        bg = Image.blend(bg, Image.new("RGB", bg.size, (12, 8, 30)), .3)
        bg.paste(im, (0, (side - h) // 2))
        im = bg
    else:                                    # portrait / near-square / panoramic: square crop biased to the top so heads stay in frame
        side = min(w, h)
        left = int((w - side) * (0.5 if w / h <= 1.6 else 0.55))
        top = int((h - side) * 0.15)
        im = im.crop((left, top, left + side, top + side))
    if im.width > SIZE:
        im = im.resize((SIZE, SIZE), Image.LANCZOS)
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=90, optimize=True)
    return buf.getvalue()


def best_artist(stem, artists):
    n = norm(stem); best = (0, None)
    for a in artists:
        an = norm(a.name)
        sc = 1.0 if n == an else .92 if (n and (n in an or an in n) and min(len(n), len(an)) >= 4) else SequenceMatcher(None, n, an).ratio()
        if sc > best[0]:
            best = (sc, a)
    return best if best[0] >= .8 else (0, None)


class Command(BaseCommand):
    help = "Import artist photos by matching file names to artist names."

    def add_arguments(self, parser):
        parser.add_argument("folder", nargs="?", default=str(Path(settings.BASE_DIR) / "seed_images" / "artists"))
        parser.add_argument("--list", action="store_true", help="Print all artists in the database and exit.")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **o):
        artists = list(Artist.objects.all().order_by("name"))
        if o["list"]:
            for a in artists:
                self.stdout.write(f"{a.name}   ({a.get_artist_type_display()}{', ' + a.country if a.country else ''})"
                                  f"{'' if a.image else '   [no photo yet]'}")
            self.stdout.write(self.style.SUCCESS(f"{len(artists)} artists"))
            return
        folder = Path(o["folder"])
        if not folder.is_dir():
            raise CommandError(f"Folder not found: {folder}")
        used, unmatched = {}, []
        for f in sorted(folder.iterdir()):
            if f.suffix.lower() not in EXTS:
                continue
            score, a = best_artist(f.stem, artists)
            if not a:
                unmatched.append(f.name); continue
            if a.pk in used:
                self.stdout.write(self.style.WARNING(f"  ! {f.name} also matches '{a.name}' (already set by {used[a.pk]})")); continue
            used[a.pk] = f.name
            self.stdout.write(f"  {f.name:34} -> {a.name}")
            if not o["dry_run"]:
                if a.image:
                    a.image.delete(save=False)
                a.image.save(f"artist-{a.pk}.jpg", ContentFile(to_square(f)), save=True)
        self.stdout.write(self.style.SUCCESS(f"Updated {len(used)} artist photos."))
        if unmatched:
            self.stdout.write(self.style.WARNING("No artist found for: " + ", ".join(unmatched)))
        left = [a.name for a in artists if a.pk not in used]
        if left:
            self.stdout.write("Artists still without a new photo: " + ", ".join(left))
