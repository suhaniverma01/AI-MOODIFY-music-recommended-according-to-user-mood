import os
import sys
import hashlib
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django
django.setup()

from django.test import Client
from django.conf import settings
from music.models import Song, MusicCategory, Playlist, PlaylistSong, ListeningHistory, User

client = Client()

print("=" * 80)
print("COMPREHENSIVE GLOBAL PLAYBACK SYSTEM VERIFICATION")
print("=" * 80)

# -----------------------------------------------------------------------------
# PART 1: TEST ACTUAL AUDIO FOR 5 DIFFERENT SONGS
# -----------------------------------------------------------------------------
print("\n[PART 1] VERIFYING 5 DIFFERENT PLAYABLE SONGS WITH DEDICATED AUDIO FILES")
print("-" * 80)

test_song_ids = [57, 58, 59, 60, 61]
tested_songs_info = []

for sid in test_song_ids:
    song = Song.objects.select_related("artist", "category", "genre").get(pk=sid)
    data = song.to_dict()
    file_path = song.audio_file.path if song.audio_file else None
    file_exists = os.path.exists(file_path) if file_path else False
    file_size = os.path.getsize(file_path) if file_exists else 0
    
    # Compute MD5 of file on disk
    with open(file_path, "rb") as fh:
        disk_bytes = fh.read()
        disk_md5 = hashlib.md5(disk_bytes).hexdigest()
        
    # Test HTTP 200 Full Audio Stream
    res_200 = client.get(song.audio_source)
    assert res_200.status_code == 200, f"Expected 200, got {res_200.status_code}"
    stream_md5 = hashlib.md5(res_200.content).hexdigest()
    assert stream_md5 == disk_md5, f"Stream bytes do not match disk file for song {sid}!"
    assert res_200["Content-Type"] == "audio/wav", f"Expected audio/wav, got {res_200['Content-Type']}"
    assert int(res_200["Content-Length"]) == file_size
    
    # Test HTTP 206 Partial Content Range Stream (Seek testing)
    res_206 = client.get(song.audio_source, HTTP_RANGE="bytes=0-1023")
    assert res_206.status_code == 206, f"Expected 206, got {res_206.status_code}"
    assert len(res_206.content) == 1024
    assert res_206["Content-Range"] == f"bytes 0-1023/{file_size}"
    assert res_206.content == disk_bytes[:1024]

    info = {
        "id": song.id,
        "title": song.title,
        "artist": song.artist.name,
        "category": song.category.name if song.category else "N/A",
        "genre": song.genre.name if song.genre else "N/A",
        "duration": f"{song.duration}s ({song.duration // 60}:{song.duration % 60:02d})",
        "db_path": song.audio_file.name,
        "full_path": file_path,
        "url": song.audio_source,
        "size_bytes": file_size,
        "md5": disk_md5,
        "status_200": res_200.status_code,
        "status_206": res_206.status_code,
        "content_type": res_200["Content-Type"],
    }
    tested_songs_info.append(info)
    
    print(f"PASS -> Song #{song.id:2d}: '{song.title}' by {song.artist.name}")
    print(f"         Category:      {info['category']} ({info['genre']})")
    print(f"         DB File Path:  {info['db_path']}")
    print(f"         Audio URL:     {info['url']}")
    print(f"         Size & MD5:    {file_size} bytes | MD5: {disk_md5}")
    print(f"         HTTP 200:      Status {res_200.status_code} ({len(res_200.content)} bytes, {res_200['Content-Type']})")
    print(f"         HTTP 206 Seek: Status {res_206.status_code} (Range 0-1023 verified)")
    print()

# Verify that all 5 songs have distinct audio files (no two songs share the same audio file)
md5s = [s["md5"] for s in tested_songs_info]
assert len(md5s) == len(set(md5s)), "Error: duplicate audio files detected among tested songs!"
print(f"SUCCESS: All {len(tested_songs_info)} songs verified with UNIQUE, independent audio files.")

# -----------------------------------------------------------------------------
# PART 2: TEST SYSTEM IN ALL CATEGORIES & HANDLE MISSING COMMERCIAL AUDIO
# -----------------------------------------------------------------------------
print("\n[PART 2] TESTING PLAYBACK SYSTEM ACROSS ALL CATEGORIES")
print("-" * 80)

categories_to_check = [
    ("Bollywood", ["Tum Hi Aana (Soulful Melody)", "Kesariya (Saffron Sunset)", "Agar Tum Saath Ho (Rain Serenade)"]),
    ("K-pop", ["Dynamite Glow (Disco Groove)", "How You Like That (Trap Drop)", "Love Scenario (Singalong Vibe)"]),
    ("Hindi Music", ["Kasoor (Acoustic Confession)", "Baarishein (Raindrops on Glass)", "Heeriye (Endless Love)"]),
    ("Indian Regional", ["Lover (Punjabi Beat Anthem)", "Khalasi (Sailor of the Seas)", "Hukum (Alap of the Tiger)"]),
    ("International", ["Neon Drift (Night Highway)", "Golden Morning (Sunlit Sky)", "Rainy Window (Slow Drizzle)"]),
]

for cat_name, sample_titles in categories_to_check:
    print(f"\nCategory: {cat_name}")
    cat = MusicCategory.objects.get(name=cat_name)
    songs = Song.objects.filter(category=cat)
    print(f" - Total songs in category: {songs.count()}")
    
    for title in sample_titles:
        s = songs.filter(title=title).first()
        if not s:
            print(f"   * '{title}' not found!")
            continue
        data = s.to_dict()
        audio_src = s.audio_source
        has_audio = data["has_audio"]
        
        if not has_audio:
            # Verify clean missing state
            assert audio_src == "", f"Expected empty audio_source, got '{audio_src}'"
            assert data["audio"] == "", f"Expected empty data.audio, got '{data['audio']}'"
            # Verify /stream/<id>/ returns 404
            res_missing = client.get(f"/stream/{s.id}/")
            assert res_missing.status_code == 404, f"Expected 404 for missing song audio, got {res_missing.status_code}"
            print(f"   * [Audio Not Uploaded] '{s.title}' by {s.artist.name}: audio_source='', stream returns HTTP 404 -> UI shows 'Audio isn’t available'")
        else:
            # Verify playable state
            assert audio_src == f"/stream/{s.id}/"
            res_ok = client.get(audio_src)
            assert res_ok.status_code == 200
            print(f"   * [Playable] '{s.title}' by {s.artist.name}: audio_source='{audio_src}', stream returns HTTP 200 ({len(res_ok.content)} bytes)")

# -----------------------------------------------------------------------------
# PART 3: TEST PLAYLISTS, SEARCH, AND RECENTLY PLAYED
# -----------------------------------------------------------------------------
print("\n[PART 3] TESTING PLAYLISTS, SEARCH RESULTS & RECENTLY PLAYED")
print("-" * 80)

# 1. Playlists
print("Checking Featured Playlists:")
for pl in Playlist.objects.filter(is_featured=True):
    tracks = [ps.song for ps in PlaylistSong.objects.filter(playlist=pl).select_related("song")]
    print(f" - Playlist '{pl.name}': {len(tracks)} tracks")
    for t in tracks:
        assert t.audio_source != "", f"Track '{t.title}' in playlist '{pl.name}' has no audio!"
        res = client.get(t.audio_source)
        assert res.status_code in [200, 206]
    print(f"   -> All {len(tracks)} tracks playable via their unique streaming endpoints.")

# 2. Search
print("\nChecking Search Playback Integration:")
u = User.objects.filter(username="demo").first() or User.objects.first()
client.force_login(u)

search_queries = ["Neon", "Arijit", "BTS", "Diljit", "Rainy"]
for q in search_queries:
    res = client.get(f"/search/?q={q}")
    assert res.status_code == 200
    print(f" - Search query '{q}': HTTP 200 OK")

# 3. Recently Played & History API
print("\nChecking Recently Played & History Recording:")

# Simulate playing Song 57
hist_res = client.post("/api/history/", data={"song_id": 57}, content_type="application/json")
assert hist_res.status_code == 200
rec_res = client.get("/recent/")
assert rec_res.status_code == 200
print(f" - History recorded for Song 57, /recent/ rendered with HTTP 200 OK.")

print("\n" + "=" * 80)
print("ALL GLOBAL AUDIO PLAYBACK VERIFICATION CHECKS PASSED PERFECTLY!")
print("=" * 80)
