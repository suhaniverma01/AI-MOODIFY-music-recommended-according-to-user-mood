# MOODIFY — Complete AI-Based Music Streaming & Recommendation Platform
## Phase 1 Implementation

An independent, full-stack AI-based music streaming platform featuring full-length audio streaming, procedural audio synthesis, NLP mood detection, content-based personalized recommendations, relational database models, and dedicated musical universes (Bollywood, K-pop, Hindi Music, Indian Regional, International).

---

## 1. System Architecture

```text
MOODIFY/
├── config/                      # Django project configuration
│   ├── settings.py              # Custom User model, media/static configuration
│   ├── urls.py                  # Main routing (admin, music app include, media)
│   └── wsgi.py
├── dataset/
│   ├── mood_dataset.csv         # 1,202-sample NLP training dataset across 12 mood classes
│   ├── mood_dataset_orig_602.csv # Original 602-sample dataset (kept as frozen test source)
│   └── generate_dataset.py      # Reproducible dataset generator script
├── models/
│   ├── mood_classifier.joblib   # Trained soft-voting ensemble (LogReg + ComplementNB + Calibrated LinearSVC)
│   ├── tfidf_vectorizer.joblib  # Word (1-2 gram) + character (3-5 gram) TF-IDF feature union
│   ├── mood_labels.joblib       # Target class label array
│   └── evaluation_report.json   # Accuracy, per-class metrics, cross-validation results
├── music/
│   ├── models.py                # ORM Models (Song, Artist, Album, Genre, Mood, Category, Language, etc.)
│   ├── api.py                   # JSON REST endpoints for catalog, library, AI, and auth
│   ├── views.py                 # 22 page controllers & HTTP Range 206 audio streaming
│   ├── urls.py                  # URL routing configuration
│   ├── forms.py                 # Django forms (auth, profile, playlists)
│   ├── services.py              # Multi-factor ORM query filtering helpers
│   ├── audio_composer.py        # Procedural multi-layer full-length (150-210s) music synthesizer
│   ├── spotify_service.py       # Spotify OAuth 2.0 (PKCE) and API helpers
│   ├── spotify_match.py         # Fuzzy matching of catalog songs to Spotify tracks
│   ├── spotify_views.py         # Spotify connect / callback / token / match views
│   ├── admin.py                 # Django admin configuration for all entities
│   ├── tests.py                 # Automated integration test suite
│   └── management/commands/
│       └── seed_demo.py         # Full-length catalog generator with WAV audio and album art
├── recommendations/
│   ├── __init__.py
│   ├── preprocessing.py         # NLP text cleaning, negation preservation & tokenization
│   ├── mood_classifier.py       # Production inference engine with confidence & graceful fallbacks
│   ├── recommendation_model.py  # Mood, Personalized & Similar-song recommendation engines
│   ├── train_model.py           # Model training, validation split, metric computation & artifact export
├── retrain_mood_model.py        # Retrains the ensemble on the expanded 1,202-sample dataset
│   ├── evaluation.py            # Evaluation script (accuracy, precision, recall, F1, confusion matrix)
│   └── evaluation_report.json   # Exported evaluation metrics report
├── static/
│   ├── css/                     # Theme styles (style.css, player.css, responsive.css)
│   └── js/                      # Client scripts (main.js, player.js, recommendations.js, auth.js)
├── templates/                   # Django templates (home, explore, categories, songs, artists, albums, search, ai, auth)
├── manage.py                    # Django CLI entrypoint
└── requirements.txt             # Project dependencies
```

---

## 2. Database Models (All 12 Core Entities)

1. **`Song`**: Title, primary artist (`Artist`), multiple contributing artists (M2M `Artist`), album (`Album`), genre (`Genre`), category (`MusicCategory`), language reference (`MusicLanguage`), moods (M2M `Mood`), duration (seconds), audio file (`FileField`), cover artwork, movie name, singer, composer, lyricist, music director, popularity, play count, release date, timestamps.
2. **`Artist`**: Name, profile image, biography, country, artist type (`solo`, `group`, `band`, `duo`), associated genres (M2M `Genre`).
3. **`Album`**: Name, primary artist, contributing artists (M2M `Artist`), category (`MusicCategory`), album type (`album`, `mini_album`, `single`, `soundtrack`), release date, cover image, description.
4. **`Genre`**: Name, slug.
5. **`Mood`**: Name, category (`emotion`, `activity`, `vibe`), description, icon, gradient colors, artwork.
6. **`MusicCategory`**: Name, slug, description, icon, gradient colors, display order, featured flag (Bollywood, K-pop, Hindi Music, Indian Regional, International).
7. **`MusicLanguage`**: Name, code (`hi`, `ko`, `en`, `pa`, `gu`, `ta`, `te`, `mr`, `bn`, etc.), native name.
8. **`Playlist`**: User, name, description, cover image, featured flag, mood, songs.
9. **`PlaylistSong`**: Intermediary table between Playlist and Song with addition timestamp.
10. **`LikedSong`**: User favorite songs with timestamp.
11. **`ListeningHistory`**: User song play tracking with timestamp and frequency (`play_count`).
12. **`UserPreference`**: User explicit affinities for genres, moods, artists, languages, and categories.

---

## 3. Dedicated Music Categories

- **Bollywood Music** (`/bollywood/`): Classic and modern movie tracks, romantic melodies, sad ballads, and party hits with movie names, singers, composers, and soundtrack credits.
- **K-pop Music** (`/kpop/`): Groups and soloists (BTS, BLACKPINK, Stray Kids, SEVENTEEN, TWICE, aespa, NewJeans, TXT, ENHYPEN, EXO) with mini-albums, title tracks, B-sides, and dance choreo hits.
- **Hindi Music** (`/hindi/`): Independent Hindi pop, acoustic singer-songwriters (Prateek Kuhad, Anuv Jain, Jasleen Royal).
- **Indian Regional Music** (`/regional/`): Regional tracks across Punjabi, Gujarati, Tamil, Telugu, Marathi, Bengali, Malayalam, and Kannada with dedicated language filter tabs.
- **International Music** (`/international/`): Global genres including English Pop, Synthwave, Lo-fi, Alternative Rock, Electronic, and Ambient.

---

## 4. Full-Length Music Streaming Architecture

- **Actual Full-Length Tracks**: Songs have authentic, multi-section synthesized instrumental compositions ranging from 150 to 210 seconds (2:30 to 3:30 minutes), composed with Intro, Verse 1, Pre-chorus, Chorus / Hook, Verse 2, Bridge, and Outro.
- **4 Polyphonic Layers**: Bassline (sub-bass / 808 decay), Harmonic Chords (warm synth pad / piano triads), Melodic Leads (arpeggiated scale motifs), and Drum Percussion (synthesized kick, snare/clap, closed/open hi-hats).
- **HTTP Range 206 Partial Content Streaming**: The `/stream/<song_id>/` endpoint handles `HTTP_RANGE` headers (`Range: bytes=start-end`), enabling instant, buffer-free seeking to any point in the 3-minute track across all modern browsers.
- **Zero Copyright Issues**: Procedurally composed sample audio is 100% royalty-free and public domain.

---

## 5. AI/ML Mood Detection & Recommendations

- **Features**: Combined TF-IDF — word n-grams (1-2) plus character n-grams (3-5, `char_wb`), about 24,730 features in total. Character n-grams make the model robust to spelling mistakes.
- **Model**: Soft-voting ensemble of Logistic Regression (`C=10`), Complement Naive Bayes (`alpha=0.25`) and a Calibrated Linear SVC (`C=0.5`), trained on **1,202 labelled sentences**.
- **Performance**: ~82.6% accuracy and ~95.9% top-2 accuracy on a held-out test set (121 samples); 5-fold cross-validation mean accuracy ~86.3% (see `models/evaluation_report.json`).
- **12 Target Moods**: Happy, Sad, Calm, Romantic, Angry, Emotional, Excited, Melancholy, Hopeful, Chill, Energetic, Peaceful.
- **Calibrated Confidence**: Outputs margin-over-second-best and ratio-to-uniform-prior (capped at 96%; very unclear input falls back to a keyword-based heuristic).
- **Cross-Filtering**: Supports mood recommendations filtered by category (e.g. *"Happy Bollywood"* or *"Energetic K-pop"*).
- **Personalized Recommender**: Multi-factor scoring weighting liked songs (3.5x), listening frequency (up to 4.0x), playlists (2.0x), and user preferences (3.0x), with cold-start fallback.

---

## 6. Main Application Views

| Page | URL | Description |
|---|---|---|
| **Home** | `/` | Dashboard featuring categories, trending songs, Bollywood & K-pop hits, recent tracks, and AI entrypoint. |
| **Explore Music** | `/explore/` | Central hub for all 5 musical universes, languages, genres, and trending albums. |
| **Bollywood Section** | `/bollywood/` | Dedicated Bollywood film soundtrack catalog with romantic, sad, party filters and movie pills. |
| **K-pop Section** | `/kpop/` | Dedicated K-pop interface featuring groups, mini-albums, and dance tracks. |
| **Hindi Music** | `/hindi/` | Hindi pop, indie acoustic ballads, and non-film music. |
| **Indian Regional** | `/regional/` | Regional Indian music with language tabs (Punjabi, Gujarati, Tamil, Telugu, Marathi, etc.). |
| **International** | `/international/` | Global hits spanning Pop, Synthwave, Rock, Lo-fi, and Electronic. |
| **All Songs Catalog** | `/songs/` | Paginated catalog with search, category, genre, mood, language, and sorting filters. |
| **Artists** | `/artists/` | Grid of artists with filtering by category and artist type (solo, group, band). |
| **Artist Detail** | `/artists/<id>/` | Artist profile with biography, country, type, top tracks, and discography. |
| **Albums** | `/albums/` | Grid of albums with category and album type filters. |
| **Album Detail** | `/albums/<id>/` | Album details, release date, category, and tracklist with play buttons. |
| **Search** | `/search/` | Multi-field search across songs, artists, albums, movie names, singers, and composers. |
| **Mood Explorer** | `/moods/` | Emotional, activity, and vibe mood cards. |
| **MOODIFY AI** | `/ai/` | Text-based mood prediction and AI song recommendations. |
| **Library** | `/library/` | User saved albums, followed artists, liked songs, and playlists. |
| **Liked Songs** | `/liked/` | Liked tracks page. |
| **Recently Played** | `/recent/` | Listening history page. |
| **Playlists** | `/playlists/` | User and featured playlists. |
| **Profile & Settings** | `/profile/`, `/settings/` | Preference management and password update. |

---

## 7. Quickstart & Execution Instructions

```bash
# Navigate to project directory
cd MOODIFY

# Activate virtual environment
venv\Scripts\activate       # Windows
# source venv/bin/activate  # Linux/macOS

# Install dependencies
pip install -r requirements.txt

# Apply database migrations
python manage.py migrate

# Seed catalog (5 categories, 13 languages, artists, albums and songs; counts may vary by seed version)
python manage.py seed_demo --demo-user

# Run automated test suite
python manage.py test music

# Start development server
python manage.py runserver
```

- Application URL: **http://127.0.0.1:8000/**
- Demo Account: Username `demo` | Password `demo12345`
- Admin Panel: **http://127.0.0.1:8000/admin/**

---

## 8. Phase 2 Preparation (Future Expansion)

The Phase 1 architecture is built to be directly expandable for Phase 2:
- Database fields (`audio_url`, `cover_image`) support cloud object storage (S3 / GCS / CDN).
- Models support multi-artist collaborations, soundtrack movie references, and international language codes.
- The recommendation engine is decoupled from views, ready for collaborative filtering matrices.

## Spotify playback (full songs)

Songs play through the Spotify Web Playback SDK when they have a `spotify_uri` and a **Spotify Premium** account is connected.

1. Connect Spotify: **Settings -> Connect Spotify**.
2. Find the songs on Spotify: **Settings -> Match catalog songs with Spotify**
   (or run `python manage.py match_spotify_tracks`; add `--dry-run` to preview, `--loose` to accept looser matches).
3. Songs that could not be matched can be fixed by hand in `/admin/` (Song -> *Spotify uri*; an open.spotify.com link works).

Songs that also have a local audio file or `audio_url` fall back to it if Spotify is unavailable.
