"""NLP Preprocessing pipeline for Moodify mood detection.

Self-contained with zero required network downloads, with optional NLTK integration.
Handles contraction expansion, negation preservation, normalization, and tokenization.
"""
import re
from typing import List

# English contractions map
CONTRACTIONS = {
    r"can\'t": "cannot",
    r"won\'t": "will not",
    r"n\'t": " not",
    r"\'re": " are",
    r"\'s": " is",
    r"\'d": " would",
    r"\'ll": " will",
    r"\'t": " not",
    r"\'ve": " have",
    r"\'m": " am",
}

# Emotion-relevant words that MUST NOT be removed as stopwords
PRESERVED_WORDS = {
    "not", "no", "never", "hardly", "barely", "scarcely", "without", "over",
    "under", "again", "very", "too", "more", "most", "so", "down", "up",
}

# Standard English stopwords (curated, excluding emotion modifiers)
BASE_STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and",
    "any", "are", "as", "at", "be", "because", "been", "before", "being", "below",
    "between", "both", "but", "by", "could", "did", "do", "does", "doing", "down",
    "during", "each", "few", "for", "from", "further", "had", "has", "have", "having",
    "he", "her", "here", "hers", "herself", "him", "himself", "his", "how", "i",
    "if", "in", "into", "is", "it", "its", "itself", "just", "me", "more", "most",
    "my", "myself", "of", "off", "on", "once", "only", "or", "other", "ought", "our",
    "ours", "ourselves", "out", "own", "same", "she", "should", "so", "some", "such",
    "than", "that", "the", "their", "theirs", "them", "themselves", "then", "there",
    "these", "they", "this", "those", "through", "to", "too", "until", "up", "very",
    "was", "we", "were", "what", "when", "where", "which", "while", "who", "whom",
    "why", "with", "would", "you", "your", "yours", "yourself", "yourselves"
} - PRESERVED_WORDS


def expand_contractions(text: str) -> str:
    """Expand conversational English contractions."""
    lower = text.lower()
    for pattern, replacement in CONTRACTIONS.items():
        lower = re.sub(pattern, replacement, lower)
    return lower


def normalize_repeated_chars(text: str) -> str:
    """Normalize elongated words like 'sooooo haaaappy' to 'soo happy'."""
    return re.sub(r"(.)\1{2,}", r"\1\1", text)


def clean_text(text: str) -> str:
    """Clean and standardize input text for NLP."""
    if not text or not isinstance(text, str):
        return ""
    
    text = expand_contractions(text)
    text = normalize_repeated_chars(text)
    # Remove non-alphabetical characters except apostrophes and spaces
    text = re.sub(r"[^a-zA-Z\s]", " ", text)
    # Collapse multiple whitespaces
    text = re.sub(r"\s+", " ", text).strip()
    return text


def tokenize(text: str) -> List[str]:
    """Tokenize cleaned text into lowercase word tokens."""
    cleaned = clean_text(text)
    if not cleaned:
        return []
    return cleaned.split()


def preprocess_for_tfidf(text: str) -> str:
    """Full preprocessing string representation for TF-IDF vectorizer.
    
    Transforms negations (e.g. 'not happy' -> 'not_happy') so sentiment polarity
    is preserved, and filters out non-informative stop words.
    """
    tokens = tokenize(text)
    if not tokens:
        return ""
    
    processed = []
    negation_active = False
    
    for token in tokens:
        if token in {"not", "no", "never", "without"}:
            negation_active = True
            processed.append(token)
            continue
        
        if token in BASE_STOPWORDS:
            continue
        
        if negation_active:
            processed.append(f"not_{token}")
            negation_active = False
        else:
            processed.append(token)
            
    return " ".join(processed) if processed else text.lower()

