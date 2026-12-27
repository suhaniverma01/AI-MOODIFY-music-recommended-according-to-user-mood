"""Retrain the MOODIFY mood classifier on the expanded 1,202-sample dataset.

Uses a weighted FeatureUnion of word n-grams (1-2) and subword char_wb n-grams
(3-5) feeding a soft-voting ensemble of LogisticRegression, ComplementNB, and
calibrated LinearSVC.

Preserves original baseline artifacts in models/backup/, evaluates honestly on:
  1. The untouched frozen 121-sample hold-out split from the original 602-row
     dataset (0% overlap with training data)
  2. 5-fold stratified cross-validation on the expanded 1,202-sample dataset

Then refits the final drop-in model on all 1,202 samples and saves:
  - models/tfidf_vectorizer.joblib  (FeatureUnion supporting .transform())
  - models/mood_classifier.joblib   (VotingClassifier supporting .predict()/.predict_proba())
  - models/mood_labels.joblib
  - models/evaluation_report.json
"""
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import VotingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

ROOT = Path(__file__).resolve().parent
ORIG_DATASET_PATH = ROOT / "dataset" / "mood_dataset_orig_602.csv"
DATASET_PATH = ROOT / "dataset" / "mood_dataset.csv"
MODELS_DIR = ROOT / "models"
BACKUP_DIR = MODELS_DIR / "backup"

ARTIFACT_NAMES = (
    "mood_classifier.joblib",
    "tfidf_vectorizer.joblib",
    "mood_labels.joblib",
)


def make_vectorizer() -> FeatureUnion:
    return FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True
                ),
            ),
        ],
        transformer_weights={"word": 0.5, "char": 1.0},
    )


def make_classifier() -> VotingClassifier:
    return VotingClassifier(
        estimators=[
            (
                "lr",
                LogisticRegression(
                    C=10.0, class_weight="balanced", max_iter=1000, random_state=42
                ),
            ),
            ("cnb", ComplementNB(alpha=0.25)),
            (
                "svc",
                CalibratedClassifierCV(
                    LinearSVC(C=0.5, class_weight="balanced", random_state=42), cv=3
                ),
            ),
        ],
        voting="soft",
    )


def backup_existing_models() -> list[str]:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backed_up = []
    for name in ARTIFACT_NAMES:
        src = MODELS_DIR / name
        dst = BACKUP_DIR / name
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)
            backed_up.append(name)
    return backed_up


def main() -> None:
    df_orig = pd.read_csv(ORIG_DATASET_PATH)
    df_exp = pd.read_csv(DATASET_PATH)
    X_all = df_exp["text"].astype(str)
    y_all = df_exp["mood"].astype(str)
    labels = sorted(y_all.unique().tolist())

    backed_up = backup_existing_models()
    if backed_up:
        print(f"Backed up existing artifacts to {BACKUP_DIR}: {', '.join(backed_up)}")

    # 1. Freeze the original 80/20 hold-out test set (121 samples, 0 overlap)
    _, X_frozen_test, _, y_frozen_test = train_test_split(
        df_orig["text"].astype(str),
        df_orig["mood"].astype(str),
        test_size=0.2,
        stratify=df_orig["mood"],
        random_state=42,
    )
    frozen_keys = set(X_frozen_test.str.strip().str.lower())
    df_train_exp = df_exp[~df_exp["text"].str.strip().str.lower().isin(frozen_keys)]
    X_train_exp = df_train_exp["text"].astype(str)
    y_train_exp = df_train_exp["mood"].astype(str)

    split_vec = make_vectorizer()
    X_train_v = split_vec.fit_transform(X_train_exp)
    X_test_v = split_vec.transform(X_frozen_test)

    split_clf = make_classifier()
    split_clf.fit(X_train_v, y_train_exp)

    y_pred_train = split_clf.predict(X_train_v)
    y_probs_test = split_clf.predict_proba(X_test_v)
    y_pred_test = split_clf.classes_[np.argmax(y_probs_test, axis=1)]

    top2_idx = np.argsort(y_probs_test, axis=1)[:, -2:]
    top2_acc = float(
        np.mean(
            [yt in split_clf.classes_[idx] for yt, idx in zip(y_frozen_test, top2_idx)]
        )
    )
    train_acc = float(accuracy_score(y_train_exp, y_pred_train))
    frozen_test_acc = float(accuracy_score(y_frozen_test, y_pred_test))

    # 2. 5-fold stratified CV on the full expanded 1,202-sample dataset
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_pipe = Pipeline([("vec", make_vectorizer()), ("clf", make_classifier())])
    cv_scores = cross_val_score(cv_pipe, X_all, y_all, cv=skf, scoring="accuracy")

    # 3. Refit final production artifacts on all 1,202 samples
    final_vec = make_vectorizer()
    X_full_v = final_vec.fit_transform(X_all)
    final_clf = make_classifier()
    final_clf.fit(X_full_v, y_all)

    word_vocab = len(final_vec.transformer_list[0][1].vocabulary_)
    char_vocab = len(final_vec.transformer_list[1][1].vocabulary_)
    total_vocab = word_vocab + char_vocab

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(final_vec, MODELS_DIR / "tfidf_vectorizer.joblib")
    joblib.dump(final_clf, MODELS_DIR / "mood_classifier.joblib")
    joblib.dump(final_clf.classes_.tolist(), MODELS_DIR / "mood_labels.joblib")

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset": str(DATASET_PATH.relative_to(ROOT)),
        "original_dataset_backup": str(ORIG_DATASET_PATH.relative_to(ROOT)),
        "num_samples": int(len(df_exp)),
        "num_classes": len(labels),
        "classes": labels,
        "model": {
            "vectorizer": "FeatureUnion(word=Tfidf(1-2, w=0.5), char=Tfidf(char_wb 3-5, w=1.0))",
            "classifier": "VotingClassifier(soft: LogReg(C=10), ComplementNB(alpha=0.25), CalibratedLinearSVC(C=0.5))",
            "word_vocab_size": int(word_vocab),
            "char_vocab_size": int(char_vocab),
            "full_vocab_size": int(total_vocab),
            "final_fit_on": "full_expanded_dataset",
        },
        "metrics_frozen_orig_test": {
            "train_samples": int(len(X_train_exp)),
            "test_samples": int(len(X_frozen_test)),
            "overlap_with_train": 0,
            "train_accuracy": round(train_acc, 4),
            "test_accuracy": round(frozen_test_acc, 4),
            "test_top2_accuracy": round(top2_acc, 4),
            "test_correct": int((y_frozen_test == y_pred_test).sum()),
            "classification_report": classification_report(
                y_frozen_test, y_pred_test, labels=labels, output_dict=True, zero_division=0
            ),
            "confusion_matrix": confusion_matrix(
                y_frozen_test, y_pred_test, labels=labels
            ).tolist(),
        },
        "metrics_cv_5fold_expanded": {
            "num_samples": int(len(df_exp)),
            "fold_accuracies": [round(float(s), 4) for s in cv_scores],
            "mean_accuracy": round(float(cv_scores.mean()), 4),
            "std_accuracy": round(float(cv_scores.std()), 4),
        },
    }

    report_path = MODELS_DIR / "evaluation_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"\nExpanded dataset: {len(df_exp)} samples across {len(labels)} classes")
    print(f"Frozen orig test (n=121, 0 overlap): {frozen_test_acc*100:.2f}% ({(y_frozen_test == y_pred_test).sum()}/{len(y_frozen_test)})")
    print(f"Frozen orig Top-2 accuracy:          {top2_acc*100:.2f}%")
    print(f"5-Fold Stratified CV (1,202 rows):   {cv_scores.mean()*100:.2f}% ± {cv_scores.std()*100:.2f}%")
    print(f"Final vocab size: word={word_vocab}, char={char_vocab}, total={total_vocab}")
    print("\nFrozen Original Test Classification Report:")
    print(classification_report(y_frozen_test, y_pred_test, labels=labels, digits=4, zero_division=0))
    print(f"Saved model artifacts to {MODELS_DIR} and report to {report_path}")


if __name__ == "__main__":
    main()
