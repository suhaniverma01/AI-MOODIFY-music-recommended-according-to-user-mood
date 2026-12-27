"""Mood Classification Inference Engine.

Loads trained TF-IDF vectorizer and classification model.
Provides robust text prediction, confidence scoring, input validation,
and graceful fallback handling for unknown or ambiguous user inputs.
"""
import re
from pathlib import Path
from typing import Any, Dict, Optional
import joblib

try:
    from recommendations.preprocessing import clean_text, preprocess_for_tfidf
except ImportError:
    from preprocessing import clean_text, preprocess_for_tfidf

BASE_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = BASE_DIR / "models"
MODEL_PATH = MODELS_DIR / "mood_classifier.joblib"
VECTORIZER_PATH = MODELS_DIR / "tfidf_vectorizer.joblib"
LABELS_PATH = MODELS_DIR / "mood_labels.joblib"

# Pre-defined slug mapping for consistency
MOOD_SLUGS = {
    "Happy": "happy",
    "Sad": "sad",
    "Calm": "calm",
    "Romantic": "romantic",
    "Angry": "angry",
    "Emotional": "emotional",
    "Excited": "excited",
    "Melancholy": "melancholy",
    "Hopeful": "hopeful",
    "Chill": "chill",
    "Energetic": "energetic",
    "Peaceful": "peaceful",
}


def slugify_mood(name: str) -> str:
    """Standardize mood slug."""
    if name in MOOD_SLUGS:
        return MOOD_SLUGS[name]
    return re.sub(r"[^a-z0-9]+", "-", name.lower().strip()).strip("-")


class MoodClassifier:
    """Production mood classifier with lazy loading, caching, and fallback."""
    
    _instance: Optional["MoodClassifier"] = None
    
    def __init__(self):
        self.model = None
        self.vectorizer = None
        self.labels = None
        self.is_loaded = False
        self._load()
    
    @classmethod
    def get_instance(cls) -> "MoodClassifier":
        if cls._instance is None:
            cls._instance = MoodClassifier()
        return cls._instance
    
    def _load(self):
        """Load serialized model artifacts from disk."""
        if MODEL_PATH.exists() and VECTORIZER_PATH.exists():
            try:
                self.model = joblib.load(MODEL_PATH)
                self.vectorizer = joblib.load(VECTORIZER_PATH)
                if LABELS_PATH.exists():
                    self.labels = joblib.load(LABELS_PATH)
                else:
                    self.labels = list(self.model.classes_)
                self.is_loaded = True
            except Exception as e:
                print(f"[MoodClassifier] Warning: Could not load trained models: {e}")
                self.is_loaded = False
        else:
            print(f"[MoodClassifier] Warning: Model artifacts not found in {MODELS_DIR}")
            self.is_loaded = False

    def predict(self, text: str) -> Dict[str, Any]:
        """Predict mood from input text.
        
        Returns a structured dictionary:
        {
            "mood": {
                "name": "Happy",
                "slug": "happy"
            },
            "confidence": 0.85,
            "status": "success" | "low_confidence" | "empty" | "fallback",
            "probabilities": {"Happy": 0.85, "Excited": 0.08, ...}
        }
        """
        if not text or not isinstance(text, str) or not text.strip():
            return {
                "mood": {"name": "Calm", "slug": "calm"},
                "confidence": 0.0,
                "status": "empty",
                "message": "Please enter some text describing how you feel.",
                "probabilities": {},
            }
        
        raw_text = text.strip()
        cleaned = clean_text(raw_text)
        
        # Check for gibberish or extremely short non-informative input
        if len(cleaned) < 2 or not re.search(r"[a-zA-Z]", cleaned):
            return {
                "mood": {"name": "Chill", "slug": "chill"},
                "confidence": 0.1,
                "status": "low_confidence",
                "message": "Input was too short or unclear; default chill mood suggested.",
                "probabilities": {},
            }
        
        # Fallback if model not loaded
        if not self.is_loaded or self.model is None or self.vectorizer is None:
            self._load()
            if not self.is_loaded:
                # Rule-based heuristic fallback if model artifact is unavailable
                return self._rule_based_fallback(cleaned)
        
        # Preprocess text
        processed = preprocess_for_tfidf(raw_text)
        features = self.vectorizer.transform([processed])
        
        # Check if any vocabulary words matched
        if features.nnz == 0:
            # None of the words are in the vocabulary
            fallback = self._rule_based_fallback(cleaned)
            fallback["status"] = "unrecognized_vocabulary"
            fallback["message"] = "Text contains words outside training vocabulary. Heuristic mood matched."
            return fallback
        
        # Compute probabilities
        if hasattr(self.model, "predict_proba"):
            probs = self.model.predict_proba(features)[0]
            classes = self.model.classes_
            prob_dict = {str(cls_name): round(float(p), 4) for cls_name, p in zip(classes, probs)}
            
            # Sort probabilities to find top and second-highest
            sorted_indices = probs.argsort()[::-1]
            top_idx = sorted_indices[0]
            second_idx = sorted_indices[1] if len(sorted_indices) > 1 else sorted_indices[0]
            
            top_mood = str(classes[top_idx])
            raw_top_p = float(probs[top_idx])
            raw_second_p = float(probs[second_idx])
            
            # Calibrated confidence for 12-class distribution:
            # Baseline is 1/K = 1/12 ~ 0.0833. We measure margin over second class and ratio to baseline.
            margin_ratio = raw_top_p / (raw_top_p + raw_second_p) if (raw_top_p + raw_second_p) > 0 else 0.5
            k_baseline = 1.0 / len(classes)
            baseline_boost = min(1.0, raw_top_p / (k_baseline * 3.0))
            
            calibrated_conf = round(0.40 * margin_ratio + 0.60 * baseline_boost, 4)
            top_conf = min(0.96, max(0.25, calibrated_conf))
        else:
            pred = self.model.predict(features)[0]
            top_mood = str(pred)
            top_conf = 0.75
            prob_dict = {top_mood: 1.0}
        
        # Low confidence guard: random baseline for 12 classes is ~0.083
        status = "success"
        message = ""
        if top_conf < 0.20:
            status = "low_confidence"
            message = "Confidence is relatively low; mood may be subtle or mixed."
        
        return {
            "mood": {
                "name": top_mood,
                "slug": slugify_mood(top_mood),
            },
            "confidence": top_conf,
            "status": status,
            "message": message,
            "probabilities": prob_dict,
        }

    def _rule_based_fallback(self, text: str) -> Dict[str, Any]:
        """Heuristic fallback keyword detector if model is missing or out-of-vocab."""
        lower = text.lower()
        keyword_map = {
            "Happy": ["happy", "glad", "joy", "great", "smile", "laugh", "cheerful", "good", "delight", "celebrat"],
            "Sad": ["sad", "lonely", "cry", "depress", "heartbreak", "miser", "grief", "pain", "down", "sorrow"],
            "Angry": ["angry", "mad", "furious", "rage", "pissed", "irritat", "hate", "annoy", "frustrat"],
            "Calm": ["calm", "gentle", "still", "breathe", "sooth", "quiet", "relax", "seren", "soft"],
            "Romantic": ["love", "romance", "date", "cuddle", "kiss", "heart", "darling", "sweetheart", "smitten"],
            "Excited": ["excite", "hyped", "pumped", "thrill", "can't wait", "epic", "stoked", "party"],
            "Melancholy": ["melancholy", "wistful", "bittersweet", "nostalg", "gloomy", "rainy", "autumn"],
            "Hopeful": ["hope", "optimis", "future", "tomorrow", "miracle", "faith", "better", "dawn"],
            "Chill": ["chill", "kick back", "lo-fi", "couch", "lazy", "easy", "vibe", "unwind", "mellow"],
            "Energetic": ["energy", "workout", "gym", "run", "sprint", "power", "pump", "cardio", "beast"],
            "Peaceful": ["peace", "harmony", "forest", "nature", "temple", "solace", "garden", "tranquil"],
            "Emotional": ["emotion", "touching", "tears", "sentimental", "vulnerable", "soul", "stirring"],
        }
        
        best_mood = "Chill"
        best_score = 0
        for mood, kws in keyword_map.items():
            score = sum(1 for kw in kws if kw in lower)
            if score > best_score:
                best_score = score
                best_mood = mood
        
        conf = 0.50 if best_score > 0 else 0.25
        return {
            "mood": {"name": best_mood, "slug": slugify_mood(best_mood)},
            "confidence": conf,
            "status": "fallback",
            "message": "Heuristic keyword analysis used.",
            "probabilities": {best_mood: conf},
        }


def predict_mood(user_text: str) -> Dict[str, Any]:
    """Top-level functional interface requested in the specification."""
    return MoodClassifier.get_instance().predict(user_text)
