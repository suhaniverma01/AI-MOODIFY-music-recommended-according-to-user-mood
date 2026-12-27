import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django
django.setup()

from music.models import Song, MusicCategory

songs = Song.objects.select_related('artist', 'category').all().order_by('id')
print(f"Total songs: {songs.count()}")
for s in songs:
    cat = s.category.name if s.category else "NoCat"
    art = s.artist.name if s.artist else "NoArt"
    fn = s.audio_file.name if s.audio_file else "NO_FILE"
    url = s.audio_url or "NO_URL"
    print(f"[{s.id:2d}] {cat:<17} | {art:<18} | {s.title[:35]:<35} | {fn} | {url}")

