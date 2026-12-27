"""Content-based Recommendation Models for MOODIFY.

Implements:
1. MoodRecommender: Mood-based music recommendation with exact matching,
   semantic mood taxonomy expansion, popularity ranking, and graceful fallback.
2. PersonalizedRecommender: Content-based user personalization utilizing liked songs,
   listening history (with frequency weighting), playlist entries, followed artists,
   and profile preferences, with robust cold-start handling.
3. SimilarSongsRecommender: Item-item content similarity using genre, moods, and artist metadata.
"""
import random
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set
from django.db.models import Count, Q

# Semantic mood relationship graph for fallback / expanded matching
MOOD_RELATIONSHIPS: Dict[str, List[str]] = {
    "happy": ["hopeful", "excited", "dance", "party", "coffee-time"],
    "sad": ["melancholy", "emotional", "lo-fi", "rainy", "study"],
    "calm": ["peaceful", "meditation", "sleep", "chill", "ambient"],
    "romantic": ["dreamy", "emotional", "dinner", "happy"],
    "angry": ["rock", "energetic", "pump-up", "workout"],
    "emotional": ["romantic", "melancholy", "sad", "dreamy"],
    "excited": ["energetic", "party", "dance", "pump-up", "happy"],
    "melancholy": ["sad", "emotional", "lo-fi", "moody", "calm"],
    "hopeful": ["happy", "excited", "travel", "peaceful"],
    "chill": ["lo-fi", "at-home", "coffee-time", "focus", "calm"],
    "energetic": ["workout", "pump-up", "rock", "driving", "party"],
    "peaceful": ["calm", "meditation", "sleep", "ambient", "chill"],
}


class MoodRecommender:
    """Recommends songs matching a specified mood or semantically related moods."""
    
    @staticmethod
    def recommend(
        mood_slug_or_name: str,
        limit: int = 20,
        category: Optional[str] = None,
        language: Optional[str] = None
    ) -> Dict[str, Any]:
        """Fetch and rank songs for a given mood identifier with optional category/language filters."""
        from music.models import Mood, Song
        from music.services import base_songs
        
        slug = str(mood_slug_or_name).lower().strip()
        mood_obj = Mood.objects.filter(Q(slug=slug) | Q(name__iexact=slug)).first()
        
        display_name = mood_obj.name if mood_obj else mood_slug_or_name.capitalize()
        effective_slug = mood_obj.slug if mood_obj else slug
        
        qs = base_songs()
        if category:
            qs = qs.filter(Q(category__slug=category) | Q(category__name__iexact=category))
        if language:
            qs = qs.filter(Q(language=language) | Q(language_ref__code=language))
        
        # 1. Exact mood matches
        exact_songs = list(qs.filter(moods__slug=effective_slug).distinct())
        
        # 2. Related moods matches if needed to reach desired limit
        related_slugs = MOOD_RELATIONSHIPS.get(effective_slug, [])
        related_songs = []
        if len(exact_songs) < limit and related_slugs:
            exclude_ids = {s.id for s in exact_songs}
            related_songs = list(
                qs.filter(moods__slug__in=related_slugs)
                .exclude(id__in=exclude_ids)
                .distinct()
            )
        
        # Score and rank candidates
        scored_candidates = []
        
        # Exact matches score: 3.0 base + popularity/50 + jitter
        for s in exact_songs:
            pop_score = (s.popularity or 50) / 50.0
            score = 3.0 + pop_score + random.uniform(0.0, 0.1)
            scored_candidates.append((score, s))
            
        # Related matches score: 1.5 base + popularity/50 + jitter
        for s in related_songs:
            pop_score = (s.popularity or 50) / 50.0
            score = 1.5 + pop_score + random.uniform(0.0, 0.1)
            scored_candidates.append((score, s))
            
        # 3. Fallback to general popular songs if still sparse
        if len(scored_candidates) < limit:
            seen_ids = {s.id for _, s in scored_candidates}
            fill_songs = list(qs.exclude(id__in=seen_ids).order_by("-popularity")[:limit])
            for s in fill_songs:
                score = 0.5 + ((s.popularity or 50) / 100.0)
                scored_candidates.append((score, s))
            seen_ids = {s.id for _, s in scored_candidates}
            fill_songs = list(qs.exclude(id__in=seen_ids).order_by("-popularity")[:limit])
            for s in fill_songs:
                score = 0.5 + ((s.popularity or 50) / 100.0)
                scored_candidates.append((score, s))
        
        # Sort by score descending
        scored_candidates.sort(key=lambda x: x[0], reverse=True)
        
        # Unique ordered results
        final_songs = []
        seen: Set[int] = set()
        for _, song in scored_candidates:
            if song.id not in seen:
                seen.add(song.id)
                final_songs.append(song.to_dict())
            if len(final_songs) >= limit:
                break
                
        return {
            "mood": display_name,
            "slug": effective_slug,
            "count": len(final_songs),
            "songs": final_songs,
        }


class PersonalizedRecommender:
    """Content-based personalized recommendation engine based on user activity."""
    
    @staticmethod
    def recommend(user, limit: int = 20) -> List[Dict[str, Any]]:
        """Generate personalized song recommendations for an authenticated user."""
        from music.models import Song, UserPreference
        from music.services import base_songs
        
        if not user or not user.is_authenticated:
            # Anonymous fallback: top popular songs
            return [s.to_dict() for s in base_songs().order_by("-popularity")[:limit]]
        
        # 1. Collect user explicit and implicit interaction signals
        liked_song_ids = set(user.liked_songs.values_list("song_id", flat=True))
        
        history_rows = list(user.history.select_related("song__genre", "song__artist").prefetch_related("song__moods"))
        history_song_ids = {h.song_id for h in history_rows}
        
        playlist_song_ids = set(
            Song.objects.filter(playlists__user=user).values_list("id", flat=True)
        )
        
        followed_artist_ids = set(user.followed_artists.values_list("artist_id", flat=True))
        
        # Explicit preferences from user profile
        pref_genres = set(user.preferred_genres.values_list("id", flat=True))
        pref_moods = set(user.preferred_moods.values_list("id", flat=True))
        
        pref_artists: Set[int] = set()
        try:
            if hasattr(user, "preference") and user.preference:
                pref_artists = set(user.preference.preferred_artists.values_list("id", flat=True))
        except Exception:
            pass

        # 2. Check for Cold Start User (no likes, no history, no playlists)
        is_cold_start = (not liked_song_ids) and (not history_song_ids) and (not playlist_song_ids)
        
        if is_cold_start:
            # Handle cold-start using explicit profile preferences if available
            if pref_genres or pref_moods:
                pref_qs = base_songs().filter(
                    Q(genre_id__in=pref_genres) | Q(moods__id__in=pref_moods)
                ).distinct().order_by("-popularity")
                
                results = [s.to_dict() for s in pref_qs[:limit]]
                if len(results) >= limit:
                    return results
                
                # Backfill with diverse popular songs
                existing_ids = {r["id"] for r in results}
                fillers = base_songs().exclude(id__in=existing_ids).order_by("-popularity")[:limit - len(results)]
                results.extend([s.to_dict() for s in fillers])
                return results
            else:
                # Default cold-start: diverse top trending songs
                return [s.to_dict() for s in base_songs().order_by("-popularity")[:limit]]

        # 3. Warm User: Calculate User Affinity Vectors
        genre_affinities = defaultdict(float)
        mood_affinities = defaultdict(float)
        artist_affinities = defaultdict(float)
        
        # Add weights from explicit profile preferences
        for gid in pref_genres:
            genre_affinities[gid] += 3.0
        for mid in pref_moods:
            mood_affinities[mid] += 3.0
        for aid in pref_artists:
            artist_affinities[aid] += 3.0
        for aid in followed_artist_ids:
            artist_affinities[aid] += 2.5
            
        # Add weights from Liked Songs (strong explicit signal: 3.5 pts)
        liked_songs = base_songs().filter(id__in=liked_song_ids)
        for s in liked_songs:
            if s.genre_id:
                genre_affinities[s.genre_id] += 3.5
            if s.artist_id:
                artist_affinities[s.artist_id] += 3.5
            for m in s.moods.all():
                mood_affinities[m.id] += 2.0
                
        # Add weights from Listening History (implicit frequency signal)
        for h in history_rows:
            s = h.song
            weight = min(4.0, 1.0 + 0.5 * h.play_count)
            if s.genre_id:
                genre_affinities[s.genre_id] += weight
            if s.artist_id:
                artist_affinities[s.artist_id] += weight
            for m in s.moods.all():
                mood_affinities[m.id] += weight * 0.7
                
        # Add weights from User Playlists (active curation: 2.0 pts)
        playlist_songs = base_songs().filter(id__in=playlist_song_ids)
        for s in playlist_songs:
            if s.genre_id:
                genre_affinities[s.genre_id] += 2.0
            if s.artist_id:
                artist_affinities[s.artist_id] += 2.0
            for m in s.moods.all():
                mood_affinities[m.id] += 1.5

        # Normalize max affinities to scale 0-1
        max_genre = max(genre_affinities.values()) if genre_affinities else 1.0
        max_mood = max(mood_affinities.values()) if mood_affinities else 1.0
        max_artist = max(artist_affinities.values()) if artist_affinities else 1.0

        # 4. Score all candidate songs in catalog
        all_candidates = list(base_songs())
        scored_songs = []
        
        for s in all_candidates:
            # Component scores
            g_score = (genre_affinities.get(s.genre_id, 0.0) / max_genre) if s.genre_id else 0.0
            a_score = (artist_affinities.get(s.artist_id, 0.0) / max_artist) if s.artist_id else 0.0
            
            m_sum = sum(mood_affinities.get(m.id, 0.0) for m in s.moods.all())
            m_score = (m_sum / (max_mood * 2.0)) if max_mood > 0 else 0.0
            
            pop_score = (s.popularity or 50) / 100.0
            
            # Discovery / Novelty factor: slightly encourage songs user hasn't overplayed
            played_count = next((h.play_count for h in history_rows if h.song_id == s.id), 0)
            if played_count == 0:
                novelty_factor = 0.25  # unplayed discovery bonus
            else:
                novelty_factor = max(0.0, 0.15 - 0.03 * played_count)
            
            total_score = (
                0.35 * g_score +
                0.30 * m_score +
                0.20 * a_score +
                0.10 * pop_score +
                novelty_factor +
                random.uniform(0.0, 0.05)  # slight exploration jitter
            )
            
            scored_songs.append((total_score, s))

        # Sort descending by personalized match score
        scored_songs.sort(key=lambda x: x[0], reverse=True)
        
        return [s.to_dict() for _, s in scored_songs[:limit]]


class SimilarSongsRecommender:
    """Item-to-item similarity recommendations based on song metadata."""
    
    @staticmethod
    def recommend(song_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        from music.models import Song
        from music.services import base_songs
        
        target = base_songs().filter(pk=song_id).first()
        if not target:
            return []
        
        target_mood_ids = set(target.moods.values_list("id", flat=True))
        target_genre_id = target.genre_id
        target_artist_id = target.artist_id
        
        candidates = list(base_songs().exclude(pk=song_id))
        scored = []
        
        for s in candidates:
            score = 0.0
            if s.artist_id == target_artist_id:
                score += 3.0
            if s.genre_id == target_genre_id:
                score += 2.5
            shared_moods = sum(1 for m in s.moods.all() if m.id in target_mood_ids)
            score += shared_moods * 1.5
            score += (s.popularity / 100.0) * 0.5
            scored.append((score, s))
            
        scored.sort(key=lambda x: x[0], reverse=True)
        return [s.to_dict() for _, s in scored[:limit]]


# Convenient top-level functions
def recommend_by_mood(
    mood_slug_or_name: str,
    limit: int = 20,
    category: Optional[str] = None,
    language: Optional[str] = None
) -> Dict[str, Any]:
    return MoodRecommender.recommend(mood_slug_or_name, limit=limit, category=category, language=language)


def recommend_personalized(user, limit: int = 20) -> List[Dict[str, Any]]:
    return PersonalizedRecommender.recommend(user, limit)


def recommend_similar_songs(song_id: int, limit: int = 10) -> List[Dict[str, Any]]:
    return SimilarSongsRecommender.recommend(song_id, limit)

