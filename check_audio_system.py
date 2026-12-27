import os
import sys
from pathlib import Path
import hashlib

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django
django.setup()

from music.models import Song, MusicCategory
from django.conf import settings

print("=" * 70)
print("INSPECTING AUDIO FILES IN DATABASE AND MEDIA ROOT")
print("=" * 70)
print(f"MEDIA_ROOT: {settings.MEDIA_ROOT}")
print(f"MEDIA_URL:  {settings.MEDIA_URL}")

media_songs_dir = Path(settings.MEDIA_ROOT) / "songs"
if media_songs_dir.exists():
    files_on_disk = list(media_songs_dir.glob("*"))
    print(f"Files in media/songs/: {len(files_on_disk)}")
    for f in files_on_disk[:10]:
        print(f" - {f.name} ({f.stat().st_size} bytes)")
else:
    print(f"Directory {media_songs_dir} does not exist!")

songs = list(Song.objects.select_related("artist", "category").all())
print(f"\nTotal Songs in DB: {len(songs)}")

categories = MusicCategory.objects.all()
print("\nSongs count per Category:")
for c in categories:
    count = Song.objects.filter(category=c).count()
    print(f" - {c.name}: {count} songs")

print("\nDetail of first 15 songs:")
for s in songs[:15]:
    path = s.audio_file.path if s.audio_file else None
    exists = os.path.exists(path) if path else False
    fsize = os.path.getsize(path) if exists else 0
    fhash = "N/A"
    if exists and fsize > 0:
        with open(path, "rb") as fh:
            fhash = hashlib.md5(fh.read()).hexdigest()
    print(f"ID {s.id:2d} | Title: {s.title[:30]:<30} | Artist: {s.artist.name[:15]:<15} | File: {s.audio_file.name} | AudioSrc: {s.audio_source} | Exists: {exists} | Size: {fsize} | MD5: {fhash[:8]}")

