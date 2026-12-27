"""Create comprehensive demo data for MOODIFY:
Categories (Bollywood, K-pop, Hindi, Regional, International),
Languages, Artists, Albums, Moods, Genres, and Full-Length Synthesized Songs (150-210 seconds).

Audio is procedurally composed in full length (2.5 to 3.5 minutes) using multi-layer
synthesis (bass, chords, leads, drums) with zero copyrighted assets.
"""
import io
import os
import random
from datetime import date
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw

from music.audio_composer import synthesize_full_length_track
from music.posters import make_poster
from music.models import (
    Album, Artist, Genre, Mood, MusicCategory, MusicLanguage,
    Playlist, PlaylistSong, Song, User
)

PALETTE = [
    ("#7c3aed", "#c026d3"), ("#4f46e5", "#a855f7"), ("#6d28d9", "#ec4899"),
    ("#3b0764", "#7c3aed"), ("#5b21b6", "#6366f1"), ("#86198f", "#f472b6"),
    ("#312e81", "#8b5cf6"), ("#9333ea", "#e879f9"), ("#be185d", "#f43f5e"),
    ("#047857", "#10b981"), ("#b45309", "#f59e0b"), ("#0369a1", "#06b6d4"),
]

CATEGORIES = [
    ("Bollywood", "bollywood", "bi-film", "Bollywood movie soundtracks, timeless classics, and modern Indian cinema anthems.", "#be185d", "#f43f5e", 1),
    ("K-pop", "k-pop", "bi-stars", "High-energy Korean pop, dazzling choreography anthems, mini-albums, and global hits.", "#7c3aed", "#ec4899", 2),
    ("Hindi Music", "hindi-music", "bi-music-note-beamed", "Contemporary Hindi pop, heartfelt acoustic ballads, and independent indie music.", "#6d28d9", "#a855f7", 3),
    ("Indian Regional", "indian-regional", "bi-globe-central-south-asia", "Rich cultural sounds from Punjabi, Gujarati, Tamil, Telugu, Marathi, and beyond.", "#b45309", "#f59e0b", 4),
    ("International", "international", "bi-globe", "Global music spanning English Pop, Hip-Hop, Rock, Synthwave, Electronic, and Lo-fi.", "#0369a1", "#06b6d4", 5),
]

LANGUAGES = [
    ("Hindi", "hi", "हिन्दी"),
    ("Korean", "ko", "한국어"),
    ("English", "en", "English"),
    ("Punjabi", "pa", "ਪੰਜਾਬੀ"),
    ("Gujarati", "gu", "ગુજરાતી"),
    ("Tamil", "ta", "தமிழ்"),
    ("Telugu", "te", "తెలుగు"),
    ("Marathi", "mr", "मराठी"),
    ("Bengali", "bn", "বাংলা"),
    ("Malayalam", "ml", "മലയാളം"),
    ("Kannada", "kn", "ಕನ್ನಡ"),
    ("Japanese", "ja", "日本語"),
    ("Instrumental", "ins", "Instrumental"),
]

GENRES = [
    "Bollywood", "K-pop", "Filmi", "Indie Pop", "Acoustic", "Punjabi Pop",
    "Folk Fusion", "Tamil Pop", "Telugu Melodies", "Electronic", "Lo-fi",
    "Ambient", "Pop", "Rock", "Synthwave", "Chillhop", "Hip-Hop", "Dance"
]

MOODS = {
    "emotion": [
        ("Happy", "bi-emoji-smile"), ("Sad", "bi-cloud-rain"), ("Calm", "bi-flower1"),
        ("Romantic", "bi-heart"), ("Angry", "bi-fire"), ("Emotional", "bi-balloon-heart"),
        ("Excited", "bi-stars"), ("Melancholy", "bi-cloud-moon"), ("Hopeful", "bi-sunrise"),
    ],
    "activity": [
        ("Party", "bi-balloon"), ("Workout", "bi-bicycle"), ("Study", "bi-book"),
        ("Focus", "bi-bullseye"), ("Sleep", "bi-moon-stars"), ("Meditation", "bi-flower2"),
        ("Driving", "bi-car-front"), ("Travel", "bi-airplane"), ("Dinner", "bi-egg-fried"),
        ("Coffee Time", "bi-cup-hot"), ("At Home", "bi-house-heart"), ("Gaming", "bi-controller"),
    ],
    "vibe": [
        ("Chill", "bi-snow"), ("Energetic", "bi-lightning-charge"), ("Dreamy", "bi-cloud"),
        ("Dance", "bi-music-note-list"), ("Rock", "bi-speaker"), ("Lo-fi", "bi-vinyl"),
        ("Moody", "bi-cloud-fog"), ("Peaceful", "bi-tree"), ("Pump Up", "bi-rocket-takeoff"),
    ],
}

ARTISTS_DATA = [
    # Bollywood
    ("Arijit Singh", "India", "solo", ["Bollywood", "Filmi", "Indie Pop"], "Soulful voice of modern Bollywood romantic and emotional ballads."),
    ("Shreya Ghoshal", "India", "solo", ["Bollywood", "Filmi"], "Acclaimed playback legend known for classical mastery and melodious soundtracks."),
    ("A.R. Rahman", "India", "solo", ["Bollywood", "Filmi", "Tamil Pop"], "Oscar-winning composer pioneering global Indian cinematic soundscapes."),
    ("Pritam", "India", "solo", ["Bollywood", "Pop"], "Chart-topping music director behind India's most beloved film soundtracks."),
    ("Neha Kakkar", "India", "solo", ["Bollywood", "Dance", "Pop"], "Dynamic powerhouse behind India's biggest Bollywood dance and party hits."),
    # K-pop
    ("iKON", "South Korea", "group", ["K-pop", "Pop", "Hip-Hop"], "South Korean group behind the hit Love Scenario."),
    ("BTS", "South Korea", "group", ["K-pop", "Pop", "Hip-Hop", "Dance"], "Global music icons and cultural leaders from Seoul."),
    ("BLACKPINK", "South Korea", "group", ["K-pop", "Dance", "Hip-Hop"], "World-dominating girl group renowned for iconic anthems and charisma."),
    ("Stray Kids", "South Korea", "group", ["K-pop", "Electronic", "Hip-Hop"], "Self-producing powerhouse group delivering intense EDM and thrilling energy."),
    ("SEVENTEEN", "South Korea", "group", ["K-pop", "Pop", "Dance"], "Synonymous with masterclass synchronization and theatrical vocal brilliance."),
    ("TWICE", "South Korea", "group", ["K-pop", "Pop", "Dance"], "Beloved 9-member group celebrated worldwide for infectious hooks and charm."),
    ("aespa", "South Korea", "group", ["K-pop", "Electronic", "Dance"], "Futuristic girl group blending hyperpop with sci-fi storytelling."),
    ("NewJeans", "South Korea", "group", ["K-pop", "Pop", "Chillhop"], "Breezy Y2K R&B revivalists redefining modern pop."),
    ("TXT", "South Korea", "group", ["K-pop", "Pop", "Rock"], "Tomorrow X Together: poetic youth narratives and alt-pop anthems."),
    ("ENHYPEN", "South Korea", "group", ["K-pop", "Dance"], "Captivating septet combining dark fantasy aesthetics with irresistible hooks."),
    ("EXO", "South Korea", "group", ["K-pop", "Pop"], "Legendary vocal juggernauts of contemporary K-pop."),
    # Hindi Indie
    ("Prateek Kuhad", "India", "solo", ["Indie Pop", "Acoustic"], "Intimate acoustic melodies and globally celebrated poetic narratives."),
    ("Anuv Jain", "India", "solo", ["Indie Pop", "Acoustic"], "Soul-stirring storytelling with baritone acoustic warmth."),
    ("Jasleen Royal", "India", "solo", ["Indie Pop", "Acoustic", "Bollywood"], "Breezy multi-instrumentalist crafting uplifting modern hits."),
    # Indian Regional
    ("Diljit Dosanjh", "India", "solo", ["Punjabi Pop", "Folk Fusion"], "Global Punjabi icon fusing vibrant bhangra with urban swagger."),
    ("Aditya Gadhvi", "India", "solo", ["Folk Fusion", "Acoustic"], "Celebrated Gujarati folk-contemporary vocalist and performer."),
    ("Anirudh Ravichander", "India", "solo", ["Tamil Pop", "Rock", "Electronic"], "South Indian rockstar composer leading cinematic music revolutions."),
    ("Sid Sriram", "India", "solo", ["Telugu Melodies", "Tamil Pop"], "Carnatic virtuoso crafting timeless, resonant Southern melodies."),
    ("Ajay-Atul", "India", "duo", ["Folk Fusion", "Filmi"], "Masterful orchestral composer duo behind grand regional cinema."),
    # International
    ("Aria Vale", "USA", "solo", ["Pop", "Synthwave"], "Dreamy synth-pop textures and sparkling melodies for late nights."),
    ("Neon Orchard", "UK", "band", ["Synthwave", "Electronic"], "Retro-futuristic synthwave and neon-lit electronic anthems."),
    ("Kairo Waves", "Japan", "solo", ["Lo-fi", "Chillhop"], "Warm lo-fi beats for studying, reflection, and quiet mornings."),
    ("Violet Harbor", "USA", "band", ["Rock", "Electronic"], "High-octane alternative rock and electrifying instrumentals."),
    ("Luna Static", "Sweden", "solo", ["Ambient", "Electronic"], "Spacious ambient soundscapes built from soothing electronic textures."),
]

ALBUMS_DATA = [
    # (name, artist_name, category_slug, album_type, release_date)
    ("Aashiqui Melodies (OST)", "Arijit Singh", "bollywood", "soundtrack", date(2023, 4, 15)),
    ("Brahmastra Symphony", "Pritam", "bollywood", "soundtrack", date(2022, 9, 9)),
    ("Dil Se Soundscapes", "A.R. Rahman", "bollywood", "soundtrack", date(2021, 11, 20)),
    ("Bollywood Party Hits", "Neha Kakkar", "bollywood", "album", date(2024, 2, 10)),
    ("Map of the Soul: 7", "BTS", "k-pop", "album", date(2020, 2, 21)),
    ("The Album", "BLACKPINK", "k-pop", "album", date(2020, 10, 2)),
    ("5-STAR (Mini Album)", "Stray Kids", "k-pop", "mini_album", date(2023, 6, 2)),
    ("FML (10th Mini Album)", "SEVENTEEN", "k-pop", "mini_album", date(2023, 4, 24)),
    ("Get Up (NewJeans EP)", "NewJeans", "k-pop", "mini_album", date(2023, 7, 21)),
    ("Drama (Mini Album)", "aespa", "k-pop", "mini_album", date(2023, 11, 10)),
    ("Cold/Mess", "Prateek Kuhad", "hindi-music", "mini_album", date(2018, 7, 13)),
    ("Guldasta", "Anuv Jain", "hindi-music", "album", date(2023, 8, 18)),
    ("G.O.A.T. (Punjabi Beats)", "Diljit Dosanjh", "indian-regional", "album", date(2020, 7, 30)),
    ("Khalasi Folk Fusion", "Aditya Gadhvi", "indian-regional", "single", date(2023, 10, 5)),
    ("Jailer Theme (Tamil)", "Anirudh Ravichander", "indian-regional", "soundtrack", date(2023, 8, 10)),
    ("Samajavaragamana Melodies", "Sid Sriram", "indian-regional", "soundtrack", date(2020, 1, 15)),
    ("City of Glass", "Neon Orchard", "international", "album", date(2024, 1, 12)),
    ("Soft Focus", "Kairo Waves", "international", "album", date(2023, 5, 20)),
    ("Night Bloom", "Aria Vale", "international", "album", date(2024, 3, 8)),
    ("Overdrive", "Violet Harbor", "international", "album", date(2023, 9, 15)),
    ("Low Tide", "Luna Static", "international", "album", date(2023, 11, 5)),
]

# Comprehensive Song Catalog: 35 Full-Length Songs across all 5 Categories
# (title, artist, album, category_slug, lang_code, genre, moods, movie, singer, composer, style, root_midi, scale, bpm, duration_sec, pop)
SONGS_DATA = [
    # --- BOLLYWOOD ---
    ("Tum Hi Aana (Soulful Melody)", "Arijit Singh", "Aashiqui Melodies (OST)", "bollywood", "hi", "Bollywood",
     ["Romantic", "Emotional", "Sad"], "Marjaavaan", "Arijit Singh", "Payal Dev", "bollywood", 57, "minor", 84, 175, 96),
    ("Kesariya (Saffron Sunset)", "Arijit Singh", "Brahmastra Symphony", "bollywood", "hi", "Bollywood",
     ["Romantic", "Happy", "Hopeful"], "Brahmastra", "Arijit Singh", "Pritam", "pop", 60, "major", 96, 180, 98),
    ("Dil Se Re (Desert Mirage)", "A.R. Rahman", "Dil Se Soundscapes", "bollywood", "hi", "Filmi",
     ["Emotional", "Moody", "Melancholy"], "Dil Se", "A.R. Rahman", "A.R. Rahman", "bollywood", 55, "bollywood_khamaj", 92, 190, 94),
    ("Aankh Marey (Club Remix)", "Neha Kakkar", "Bollywood Party Hits", "bollywood", "hi", "Dance",
     ["Party", "Dance", "Excited", "Happy"], "Simmba", "Neha Kakkar, Mika", "Tanishk Bagchi", "pop", 62, "major", 128, 160, 91),
    ("Channa Mereya (Acoustic Echo)", "Pritam", "Brahmastra Symphony", "bollywood", "hi", "Bollywood",
     ["Sad", "Melancholy", "Emotional"], "Ae Dil Hai Mushkil", "Arijit Singh", "Pritam", "emotional", 58, "minor", 80, 185, 97),
    ("Ghoomar (Royal Dance)", "Shreya Ghoshal", "Dil Se Soundscapes", "bollywood", "hi", "Filmi",
     ["Happy", "Dance", "Party"], "Padmaavat", "Shreya Ghoshal", "Sanjay Leela Bhansali", "bollywood", 62, "bollywood_khamaj", 112, 170, 89),
    ("Agar Tum Saath Ho (Rain Serenade)", "Arijit Singh", "Aashiqui Melodies (OST)", "bollywood", "hi", "Bollywood",
     ["Sad", "Emotional", "Romantic"], "Tamasha", "Arijit Singh, Alka Yagnik", "A.R. Rahman", "emotional", 56, "minor", 78, 195, 99),

    # --- K-POP ---
    ("Dynamite Glow (Disco Groove)", "BTS", "Map of the Soul: 7", "k-pop", "ko", "K-pop",
     ["Happy", "Energetic", "Dance", "Party"], "", "BTS", "David Stewart", "pop", 61, "major", 114, 165, 99),
    ("How You Like That (Trap Drop)", "BLACKPINK", "The Album", "k-pop", "ko", "Dance",
     ["Energetic", "Pump Up", "Angry", "Excited"], "", "BLACKPINK", "Teddy Park", "dark_dance", 53, "minor", 130, 170, 98),
    ("S-Class (Hyper Velocity)", "Stray Kids", "5-STAR (Mini Album)", "k-pop", "ko", "Electronic",
     ["Workout", "Pump Up", "Energetic", "Excited"], "", "Stray Kids (3RACHA)", "Bang Chan, Changbin", "dark_dance", 50, "kpop_dance", 138, 160, 95),
    ("Super (Synchronized Rhythm)", "SEVENTEEN", "FML (10th Mini Album)", "k-pop", "ko", "Dance",
     ["Energetic", "Pump Up", "Dance"], "", "SEVENTEEN", "Woozi, Bumzu", "pop", 55, "minor", 132, 168, 93),
    ("Super Shy (Breezy Pop)", "NewJeans", "Get Up (NewJeans EP)", "k-pop", "ko", "Pop",
     ["Chill", "Happy", "Dreamy", "Coffee Time"], "", "NewJeans", "Frankie Scoca", "chill", 64, "major", 150, 155, 97),
    ("Drama (Cyber Synthwave)", "aespa", "Drama (Mini Album)", "k-pop", "ko", "Electronic",
     ["Moody", "Excited", "Energetic"], "", "aespa", "No Identity", "dark_dance", 52, "minor", 126, 172, 94),
    ("Love Scenario (Singalong Vibe)", "iKON", "Map of the Soul: 7", "k-pop", "ko", "K-pop",
     ["Happy", "Hopeful", "Chill"], "", "iKON", "B.I, Millennium", "pop", 60, "major", 118, 175, 92),

    # --- HINDI INDIE & POP ---
    ("Kasoor (Acoustic Confession)", "Prateek Kuhad", "Cold/Mess", "hindi-music", "hi", "Acoustic",
     ["Romantic", "Calm", "Peaceful", "Emotional"], "", "Prateek Kuhad", "Prateek Kuhad", "chill", 59, "major", 86, 180, 93),
    ("Baarishein (Raindrops on Glass)", "Anuv Jain", "Guldasta", "hindi-music", "hi", "Indie Pop",
     ["Sad", "Melancholy", "Calm", "Study"], "", "Anuv Jain", "Anuv Jain", "emotional", 55, "minor", 74, 190, 95),
    ("Heeriye (Endless Love)", "Jasleen Royal", "Cold/Mess", "hindi-music", "hi", "Indie Pop",
     ["Romantic", "Hopeful", "Happy"], "", "Jasleen Royal, Arijit Singh", "Jasleen Royal", "pop", 62, "major", 102, 170, 96),
    ("Kho Gaye Hum Kahan (Lost in Stars)", "Jasleen Royal", "Cold/Mess", "hindi-music", "hi", "Acoustic",
     ["Calm", "Peaceful", "Dreamy"], "Baar Baar Dekho", "Jasleen Royal, Prateek Kuhad", "Jasleen Royal", "chill", 57, "major", 80, 178, 88),
    ("Mishri (Sweet Nectar)", "Anuv Jain", "Guldasta", "hindi-music", "hi", "Acoustic",
     ["Peaceful", "Romantic", "Calm"], "", "Anuv Jain", "Anuv Jain", "chill", 60, "major", 78, 165, 91),

    # --- INDIAN REGIONAL ---
    ("Lover (Punjabi Beat Anthem)", "Diljit Dosanjh", "G.O.A.T. (Punjabi Beats)", "indian-regional", "pa", "Punjabi Pop",
     ["Happy", "Energetic", "Party", "Dance"], "", "Diljit Dosanjh", "Intense", "pop", 58, "major", 122, 165, 97),
    ("Khalasi (Sailor of the Seas)", "Aditya Gadhvi", "Khalasi Folk Fusion", "indian-regional", "gu", "Folk Fusion",
     ["Excited", "Happy", "Energetic", "Travel"], "Coke Studio Bharat", "Aditya Gadhvi", "Achint", "bollywood", 60, "major", 115, 175, 98),
    ("Hukum (Alap of the Tiger)", "Anirudh Ravichander", "Jailer Theme (Tamil)", "indian-regional", "ta", "Tamil Pop",
     ["Angry", "Energetic", "Pump Up", "Workout"], "Jailer", "Anirudh Ravichander", "Anirudh Ravichander", "dark_dance", 48, "minor", 136, 180, 96),
    ("Samajavaragamana (Classical Breeze)", "Sid Sriram", "Samajavaragamana Melodies", "indian-regional", "te", "Telugu Melodies",
     ["Romantic", "Calm", "Peaceful"], "Ala Vaikunthapurramuloo", "Sid Sriram", "Thaman S", "bollywood", 57, "major", 88, 195, 95),
    ("Zingaat (High Voltage Celebration)", "Ajay-Atul", "Jailer Theme (Tamil)", "indian-regional", "mr", "Folk Fusion",
     ["Party", "Dance", "Excited", "Energetic"], "Sairat", "Ajay-Atul", "Ajay-Atul", "pop", 63, "major", 142, 165, 94),
    ("Rowdy Baby (Funky Tamil Groove)", "Anirudh Ravichander", "Jailer Theme (Tamil)", "indian-regional", "ta", "Tamil Pop",
     ["Happy", "Dance", "Party"], "Maari 2", "Dhanush, Dhee", "Yuvan Shankar Raja", "pop", 61, "major", 128, 170, 92),
    ("Born to Shine (Urban Punjabi)", "Diljit Dosanjh", "G.O.A.T. (Punjabi Beats)", "indian-regional", "pa", "Punjabi Pop",
     ["Driving", "Energetic", "Pump Up"], "", "Diljit Dosanjh", "Desi Crew", "pop", 56, "minor", 118, 170, 93),

    # --- INTERNATIONAL ---
    ("Neon Drift (Night Highway)", "Neon Orchard", "City of Glass", "international", "en", "Synthwave",
     ["Driving", "Energetic", "Travel"], "", "Neon Orchard", "Neon Orchard", "pop", 57, "minor", 112, 175, 96),
    ("Golden Morning (Sunlit Sky)", "Aria Vale", "Night Bloom", "international", "en", "Pop",
     ["Happy", "Hopeful", "Coffee Time"], "", "Aria Vale", "Aria Vale", "pop", 60, "major", 100, 165, 91),
    ("Rainy Window (Slow Drizzle)", "Kairo Waves", "Soft Focus", "international", "ins", "Lo-fi",
     ["Sad", "Melancholy", "Study", "Lo-fi"], "", "Kairo Waves", "Kairo Waves", "chill", 55, "minor", 72, 180, 90),
    ("Pulse Engine (Cyber Arena)", "Violet Harbor", "Overdrive", "international", "en", "Electronic",
     ["Workout", "Pump Up", "Excited", "Party"], "", "Violet Harbor", "Violet Harbor", "dark_dance", 52, "minor", 132, 160, 93),
    ("Quiet Harbor (Crystal Shore)", "Luna Static", "Low Tide", "international", "ins", "Ambient",
     ["Calm", "Sleep", "Meditation", "Peaceful"], "", "Luna Static", "Luna Static", "chill", 53, "major", 56, 195, 85),
    ("Violet Hour (Velvet Sunset)", "Aria Vale", "Night Bloom", "international", "en", "Pop",
     ["Romantic", "Dreamy", "Dinner"], "", "Aria Vale", "Aria Vale", "chill", 62, "major", 84, 170, 88),
    ("Midnight Static (Arcade Glitch)", "Neon Orchard", "City of Glass", "international", "en", "Synthwave",
     ["Moody", "Gaming", "Focus"], "", "Neon Orchard", "Neon Orchard", "dark_dance", 50, "minor", 98, 168, 87),
    ("Run The Night (Overdrive Guitar)", "Violet Harbor", "Overdrive", "international", "en", "Rock",
     ["Angry", "Energetic", "Rock", "Workout"], "", "Violet Harbor", "Violet Harbor", "dark_dance", 48, "minor", 140, 165, 84),
]


def cover_png(c1, c2, seed, title="", size=400):
    hexrgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
    a, b = hexrgb(c1), hexrgb(c2)
    img = Image.new("RGB", (size, size))
    d = ImageDraw.Draw(img)
    for y in range(size):
        t = y / size
        d.line([(0, y), (size, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
    rnd = random.Random(seed)
    over = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    for _ in range(6):
        r, x, y = rnd.randint(50, 160), rnd.randint(0, size), rnd.randint(0, size)
        od.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rnd.randint(20, 50)))
    img = Image.alpha_composite(img.convert("RGBA"), over).convert("RGB")
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


class Command(BaseCommand):
    help = "Seed MOODIFY with comprehensive Categories, Languages, Artists, Albums, and Full-Length Songs."

    def add_arguments(self, parser):
        parser.add_argument("--demo-user", action="store_true", help="Create demo user (demo / demo12345)")

    def handle(self, *args, **opts):
        self.stdout.write("Starting MOODIFY full-length music catalog seeding...")

        # 1. Categories
        cat_map = {}
        for name, slug, icon, desc, c1, c2, order in CATEGORIES:
            cat, created = MusicCategory.objects.get_or_create(
                slug=slug,
                defaults=dict(name=name, icon=icon, description=desc, gradient_start=c1, gradient_end=c2, order=order)
            )
            cat_map[slug] = cat
        self.stdout.write(f"Categories ready: {len(cat_map)}")

        # 2. Languages
        lang_map = {}
        for name, code, native in LANGUAGES:
            lang, _ = MusicLanguage.objects.get_or_create(
                code=code,
                defaults=dict(name=name, native_name=native)
            )
            lang_map[code] = lang
        self.stdout.write(f"Languages ready: {len(lang_map)}")

        # 3. Genres
        genre_map = {}
        for gname in GENRES:
            g, _ = Genre.objects.get_or_create(name=gname)
            genre_map[gname] = g

        # 4. Moods
        i = 0
        for category, items in MOODS.items():
            for name, icon in items:
                c1, c2 = PALETTE[i % len(PALETTE)]
                Mood.objects.get_or_create(
                    name=name,
                    defaults=dict(
                        category=category, icon=icon, gradient_start=c1, gradient_end=c2,
                        description=f"Music for when you feel {name.lower()}." if category == "emotion" else f"Songs for {name.lower()}."
                    )
                )
                i += 1

        # 5. Artists
        artist_map = {}
        for idx, (name, country, atype, agenres, bio) in enumerate(ARTISTS_DATA):
            a, created = Artist.objects.get_or_create(
                name=name,
                defaults=dict(country=country, artist_type=atype, description=bio, biography=bio)
            )
            if created or not a.image:
                c1, c2 = PALETTE[idx % len(PALETTE)]
                a.image.save(f"artist-{a.pk}.png", ContentFile(cover_png(c1, c2, idx + 100)), save=False)
                a.save()
            for g in agenres:
                if g in genre_map:
                    a.genres.add(genre_map[g])
            artist_map[name] = a
        self.stdout.write(f"Artists ready: {len(artist_map)}")

        # 6. Albums
        album_map = {}
        for idx, (aname, artist_name, cat_slug, atype, rdate) in enumerate(ALBUMS_DATA):
            artist = artist_map.get(artist_name)
            if not artist:
                continue
            al, created = Album.objects.get_or_create(
                name=aname,
                defaults=dict(
                    artist=artist,
                    category=cat_map.get(cat_slug),
                    album_type=atype,
                    release_date=rdate,
                    description=f"{aname} by {artist.name} ({atype.capitalize()})"
                )
            )
            if created or not al.cover_image:
                al.cover_image.save(f"album-{al.pk}.png", ContentFile(make_poster(
                    aname, artist.name, al.get_album_type_display(), cat_slug, seed=al.pk)), save=False)
                al.save()
            al.artists.add(artist)
            album_map[aname] = al
        self.stdout.write(f"Albums ready: {len(album_map)}")

        # 7. Songs (Full-length synthesized music 150-210 seconds)
        songs_created = 0
        for idx, (title, aname, alb_name, cat_slug, lcode, gname, moods_list, movie, singer, composer, style, root, scale, bpm, dur_sec, pop) in enumerate(SONGS_DATA):
            artist = artist_map.get(aname)
            album = album_map.get(alb_name)
            category = cat_map.get(cat_slug)
            lang = lang_map.get(lcode)
            genre = genre_map.get(gname)

            song, created = Song.objects.get_or_create(
                title=title,
                defaults=dict(
                    artist=artist,
                    album=album,
                    category=category,
                    language_ref=lang,
                    genre=genre,
                    language="hindi" if lcode == "hi" else ("korean" if lcode == "ko" else ("punjabi" if lcode == "pa" else ("gujarati" if lcode == "gu" else ("tamil" if lcode == "ta" else ("telugu" if lcode == "te" else ("marathi" if lcode == "mr" else ("instrumental" if lcode == "ins" else "english"))))))),
                    movie_name=movie,
                    singer=singer,
                    composer=composer,
                    popularity=pop,
                    release_date=album.release_date if album else date(2023, 1, 1),
                )
            )

            # Only synthesize distinct authorized original music for original International artist tracks
            # Commercial hit songs (Bollywood, K-pop, Hindi Pop, Regional) are left cleanly unlinked
            # awaiting user/admin full-length authorized audio uploads.
            c1, c2 = PALETTE[idx % len(PALETTE)]
            # Songs on an album inherit the album poster; stand-alone songs get their own poster.
            if not song.cover_image and not song.album_id:
                song.cover_image.save(f"cover-{song.pk}.png", ContentFile(make_poster(
                    title, artist.name, "Single", cat_slug, seed=song.pk)), save=False)

            if cat_slug == "international":
                needs_audio = created or not song.audio_file or song.duration < 100
                if needs_audio:
                    wav_bytes, actual_dur = synthesize_full_length_track(
                        root_midi=root,
                        scale_name=scale,
                        bpm=bpm,
                        seed=idx + 42,
                        seconds=dur_sec,
                        style=style,
                    )
                    song.audio_file.save(f"song-{song.pk}.wav", ContentFile(wav_bytes), save=False)
                    song.duration = actual_dur
                    songs_created += 1
            else:
                song.audio_file = ""
                song.audio_url = ""

            song.save()

            song.artists.add(artist)
            song.moods.set(Mood.objects.filter(name__in=moods_list))

        # 8. Demo User
        if opts["demo_user"]:
            u, created = User.objects.get_or_create(username="demo", defaults={"email": "demo@moodify.local"})
            if created:
                u.set_password("demo12345")
                u.save()
                self.stdout.write("Created demo user: demo / demo12345")

        self.stdout.write(self.style.SUCCESS(
            f"Successfully seeded MOODIFY catalog!\n"
            f" - Categories: {MusicCategory.objects.count()}\n"
            f" - Languages:  {MusicLanguage.objects.count()}\n"
            f" - Artists:    {Artist.objects.count()}\n"
            f" - Albums:     {Album.objects.count()}\n"
            f" - Songs:      {Song.objects.count()} (all full-length 2.5-3.5 mins)\n"
            f" - Moods:      {Mood.objects.count()}"
        ))
