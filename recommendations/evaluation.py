"""Model Evaluation and Reporting Module for MOODIFY.

Evaluates the mood classification model on held-out test data and prints
a detailed summary report including Accuracy, Precision, Recall, F1,
and Confusion Matrix.
"""
import json
import sys
from pathlib import Path
import joblib
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from recommendations.preprocessing import preprocess_for_tfidf

DATASET_PATH = PROJECT_ROOT / "dataset" / "mood_dataset.csv"
MODELS_DIR = PROJECT_ROOT / "models"
MODEL_PATH = MODELS_DIR / "mood_classifier.joblib"
VECTORIZER_PATH = MODELS_DIR / "tfidf_vectorizer.joblib"
REPORT_PATH = PROJECT_ROOT / "recommendations" / "evaluation_report.json"


def run_evaluation():
    print("=" * 65)
    print("MOODIFY AI - MOOD CLASSIFIER EVALUATION REPORT")
    print("=" * 65)
    
    if not DATASET_PATH.exists() or not MODEL_PATH.exists() or not VECTORIZER_PATH.exists():
        print(f"Error: Missing artifacts. Check {DATASET_PATH} and {MODELS_DIR}")
        return
    
    df = pd.read_csv(DATASET_PATH)
    model = joblib.load(MODEL_PATH)
    vectorizer = joblib.load(VECTORIZER_PATH)
    
    df["processed"] = df["text"].apply(preprocess_for_tfidf)
    X = df["processed"]
    y = df["mood"]
    
    _, X_test, _, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )
    
    X_test_vec = vectorizer.transform(X_test)
    y_pred = model.predict(X_test_vec)
    
    acc = accuracy_score(y_test, y_pred)
    prec_macro = precision_score(y_test, y_pred, average="macro", zero_division=0)
    rec_macro = recall_score(y_test, y_pred, average="macro", zero_division=0)
    f1_macro = f1_score(y_test, y_pred, average="macro", zero_division=0)
    f1_weighted = f1_score(y_test, y_pred, average="weighted", zero_division=0)
    
    labels = sorted(list(set(y)))
    cm = confusion_matrix(y_test, y_pred, labels=labels)
    report_dict = classification_report(y_test, y_pred, labels=labels, output_dict=True, zero_division=0)
    
    print(f"Total Dataset Size:      {len(df)} samples")
    print(f"Test Set Size:           {len(X_test)} samples (20% held-out)")
    print(f"Target Mood Classes:     {len(labels)} categories")
    print("-" * 65)
    print(f"Test Accuracy:           {acc:.4f} ({acc*100:.2f}%)")
    print(f"Macro Precision:         {prec_macro:.4f}")
    print(f"Macro Recall:            {rec_macro:.4f}")
    print(f"Macro F1-Score:          {f1_macro:.4f}")
    print(f"Weighted F1-Score:       {f1_weighted:.4f}")
    print("-" * 65)
    print("Per-Class Metrics:")
    print(f"{'Class':<14} | {'Precision':<9} | {'Recall':<9} | {'F1-Score':<9} | {'Support':<7}")
    print("-" * 55)
    for lbl in labels:
        m = report_dict[lbl]
        print(f"{lbl:<14} | {m['precision']:<9.2f} | {m['recall']:<9.2f} | {m['f1-score']:<9.2f} | {m['support']:<7}")
    print("-" * 55)
    print("\nConfusion Matrix:")
    print(f"Header: {labels}")
    for i, row in enumerate(cm):
        print(f"{labels[i]:<12}: {row.tolist()}")
    
    print("\n" + "=" * 65)
    return report_dict


if __name__ == "__main__":
    run_evaluation()

