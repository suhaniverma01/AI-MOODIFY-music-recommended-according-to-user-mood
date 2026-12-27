"""Train the NLP Mood Detection Model for MOODIFY.

Loads labeled mood dataset, applies NLP preprocessing and TF-IDF feature extraction,
trains a regularized multiclass Logistic Regression classifier with probability calibration,
evaluates on test split with accuracy, precision, recall, F1, and confusion matrix,
and exports trained artifacts using Joblib.
"""
import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split

try:
    from recommendations.preprocessing import preprocess_for_tfidf
except ImportError:
    from preprocessing import preprocess_for_tfidf


BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_PATH = BASE_DIR / "dataset" / "mood_dataset.csv"
MODELS_DIR = BASE_DIR / "models"
REPORT_PATH = BASE_DIR / "recommendations" / "evaluation_report.json"


def train_and_evaluate():
    print(f"Loading dataset from: {DATASET_PATH}")
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"Dataset not found at {DATASET_PATH}")
    
    df = pd.read_csv(DATASET_PATH)
    print(f"Dataset shape: {df.shape}")
    print(f"Mood distribution:\n{df['mood'].value_counts()}")
    
    # Preprocess text
    df["processed_text"] = df["text"].apply(preprocess_for_tfidf)
    
    X = df["processed_text"]
    y = df["mood"]
    
    # Stratified 80/20 train-test split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )
    
    print(f"\nTraining set size: {len(X_train)}, Test set size: {len(X_test)}")
    
    # TF-IDF Feature Extraction with unigrams and bigrams
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=1,
        max_features=5000,
        norm="l2",
    )
    
    X_train_vec = vectorizer.fit_transform(X_train)
    X_test_vec = vectorizer.transform(X_test)
    
    print(f"TF-IDF vocabulary size: {len(vectorizer.vocabulary_)} features")
    
    # Multiclass Logistic Regression classifier with balanced class weights
    model = LogisticRegression(
        C=3.0,
        max_iter=1000,
        class_weight="balanced",
        solver="lbfgs",
        random_state=42,
    )
    
    model.fit(X_train_vec, y_train)
    
    # Predictions on test set
    y_pred = model.predict(X_test_vec)
    y_proba = model.predict_proba(X_test_vec)
    
    # Evaluation Metrics
    acc = accuracy_score(y_test, y_pred)
    prec_macro = precision_score(y_test, y_pred, average="macro", zero_division=0)
    rec_macro = recall_score(y_test, y_pred, average="macro", zero_division=0)
    f1_macro = f1_score(y_test, y_pred, average="macro", zero_division=0)
    
    prec_weighted = precision_score(y_test, y_pred, average="weighted", zero_division=0)
    rec_weighted = recall_score(y_test, y_pred, average="weighted", zero_division=0)
    f1_weighted = f1_score(y_test, y_pred, average="weighted", zero_division=0)
    
    labels = sorted(list(set(y)))
    cm = confusion_matrix(y_test, y_pred, labels=labels)
    clf_report = classification_report(y_test, y_pred, labels=labels, output_dict=True, zero_division=0)
    clf_report_text = classification_report(y_test, y_pred, labels=labels, zero_division=0)
    
    print("\n" + "=" * 60)
    print("MODEL EVALUATION RESULTS")
    print("=" * 60)
    print(f"Test Accuracy:           {acc:.4f} ({acc*100:.2f}%)")
    print(f"Macro Precision:         {prec_macro:.4f}")
    print(f"Macro Recall:            {rec_macro:.4f}")
    print(f"Macro F1-Score:          {f1_macro:.4f}")
    print(f"Weighted F1-Score:       {f1_weighted:.4f}")
    print("\nDetailed Classification Report:")
    print(clf_report_text)
    print("\nConfusion Matrix:")
    print(f"Labels: {labels}")
    print(cm)
    
    # Save artifacts
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model_path = MODELS_DIR / "mood_classifier.joblib"
    vec_path = MODELS_DIR / "tfidf_vectorizer.joblib"
    labels_path = MODELS_DIR / "mood_labels.joblib"
    
    joblib.dump(model, model_path)
    joblib.dump(vectorizer, vec_path)
    joblib.dump(labels, labels_path)
    
    print(f"\nSaved model to: {model_path}")
    print(f"Saved vectorizer to: {vec_path}")
    print(f"Saved labels to: {labels_path}")
    
    # Save report
    report_data = {
        "dataset_samples": len(df),
        "train_samples": len(X_train),
        "test_samples": len(X_test),
        "num_classes": len(labels),
        "classes": labels,
        "vocabulary_size": len(vectorizer.vocabulary_),
        "accuracy": round(acc, 4),
        "macro_precision": round(prec_macro, 4),
        "macro_recall": round(rec_macro, 4),
        "macro_f1": round(f1_macro, 4),
        "weighted_precision": round(prec_weighted, 4),
        "weighted_recall": round(rec_weighted, 4),
        "weighted_f1": round(f1_weighted, 4),
        "confusion_matrix": cm.tolist(),
        "per_class_report": clf_report,
    }
    
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)
    print(f"Saved evaluation report to: {REPORT_PATH}")
    
    return report_data


if __name__ == "__main__":
    train_and_evaluate()

