"""Quick test script for mood classifier predictions."""
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from recommendations.mood_classifier import predict_mood

tests = [
    "I am feeling very happy today.",
    "I feel lonely and sad.",
    "I am angry right now.",
    "I want something peaceful.",
    "I am excited and energetic.",
    "Exams are finally over and I want to celebrate with friends",
    "Pumping iron at the gym with full power",
    "Sitting quietly listening to the rain on the window",
    "A cozy romantic candlelit dinner",
]

print("=" * 60)
print("TESTING MOOD CLASSIFIER INFERENCE")
print("=" * 60)
for t in tests:
    res = predict_mood(t)
    print(f"Input:       \"{t}\"")
    print(f"Predicted:   {res['mood']['name']} (slug: {res['mood']['slug']}, confidence: {res['confidence']*100:.1f}%)")
    print(f"Status:      {res['status']}")
    print("-" * 60)
