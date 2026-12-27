import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django
django.setup()

from django.conf import settings
from music.models import Song, Playlist, PlaylistSong, LikedSong, ListeningHistory

print("=" * 70)
print("MOODIFY AUDIO SYSTEM DATABASE CLEANUP & ALIGNMENT")
print("=" * 70)

# 1. Update Playlists to point to actual catalog songs (IDs 57-64)
playlist_mappings = {
    "Feel Good Hits": [58, 62, 57],
    "Deep Focus": [59, 61, 63],
    "Night Drive": [57, 63, 60],
    "Wind Down": [61, 59, 62],
    "Gym Fuel": [60, 64, 57],
}

for pl_name, song_ids in playlist_mappings.items():
    pl = Playlist.objects.filter(name=pl_name).first()
    if pl:
        PlaylistSong.objects.filter(playlist=pl).delete()
        for sid in song_ids:
            s = Song.objects.filter(pk=sid).first()
            if s:
                PlaylistSong.objects.create(playlist=pl, song=s)
        print(f"Updated Playlist '{pl_name}' with songs: {song_ids}")

# 2. Re-assign or clear any references to songs 1-30
for i in range(1, 31):
    LikedSong.objects.filter(song_id=i).delete()
    ListeningHistory.objects.filter(song_id=i).delete()
    PlaylistSong.objects.filter(song_id=i).delete()

deleted_count, _ = Song.objects.filter(id__lte=30).delete()
print(f"Removed {deleted_count} legacy skeleton demo songs (IDs <= 30)")

# 3. For commercial hit songs (IDs 31-56: BTS, Arijit Singh, Diljit Dosanjh, etc.):
# Clear fake procedural audio from DB records as instructed:
# "Do not claim that songs are playable if their actual audio files are missing."
# "If a song has no valid audio file, show 'Audio not available' instead of playing unrelated audio."
commercial_songs = Song.objects.filter(id__gte=31, id__lte=56)
updated_commercial = commercial_songs.update(audio_file="", audio_url="")
print(f"Cleared placeholder/procedural audio from {updated_commercial} commercial songs (IDs 31-56)")

# 4. Clean up disk files:
media_songs = Path(settings.MEDIA_ROOT) / "songs"
if media_songs.exists():
    # Remove demo-*.wav files
    for f in media_songs.glob("demo-*.wav"):
        try:
            f.unlink()
        except Exception as e:
            print(f"Could not remove {f.name}: {e}")
            
    # Remove fake song-31.wav to song-56.wav
    for i in range(31, 57):
        fake_wav = media_songs / f"song-{i}.wav"
        if fake_wav.exists():
            try:
                fake_wav.unlink()
            except Exception as e:
                print(f"Could not remove {fake_wav.name}: {e}")

    # Remove unit-test temp wavs
    for f in media_songs.glob("test_*.wav"):
        try:
            f.unlink()
        except Exception as e:
            pass

print("Cleaned up orphaned/fake WAV files from media/songs/")

# 5. Verify the remaining songs
all_songs = Song.objects.select_related("artist", "category").order_by("id")
print(f"\nRemaining Songs in DB: {all_songs.count()}")

songs_with_audio = [s for s in all_songs if s.audio_source]
songs_without_audio = [s for s in all_songs if not s.audio_source]

print(f"Songs WITH valid authorized audio: {len(songs_with_audio)}")
for s in songs_with_audio:
    print(f"  [ID {s.id}] {s.title} by {s.artist.name} -> {s.audio_source} (Path: {s.audio_file.name})")

print(f"\nSongs WITHOUT audio (awaiting user audio upload): {len(songs_without_audio)}")
for s in songs_without_audio[:10]:
    print(f"  [ID {s.id}] {s.title} by {s.artist.name} (Category: {s.category.name if s.category else 'None'})")
if len(songs_without_audio) > 10:
    print(f"  ... and {len(songs_without_audio) - 10} more songs.")

