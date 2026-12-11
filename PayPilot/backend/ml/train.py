"""
Train and evaluate the PayPilot on-device CRF SMS NER model.
Compares:
  1. Regex only
  2. Regex + CRF ML Model
  3. Regex + Old Heuristic Fallback

Saves:
  - backend/ml/models/sms_ner.pkl
  - backend/ml/results.md

Usage:
    python ml/train.py
"""

from __future__ import annotations

import json
import os
import pickle
import sys
from datetime import UTC, datetime

import sklearn_crfsuite
from sklearn.metrics import classification_report, confusion_matrix

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from ml.build_dataset import DATA_DIR, generate_datasets, save_jsonl  # noqa: E402
from ml.features import LABELS, sent_to_features  # noqa: E402
from ml.predictor import MODEL_PATH, decode_entities  # noqa: E402
from modules.sms_reader import (  # noqa: E402
    _extract_amount,
    _extract_direction,
    _extract_merchant,
)


def _load_jsonl(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _ensure_datasets() -> tuple[list[dict], list[dict], list[dict]]:
    train_p = os.path.join(DATA_DIR, "train.jsonl")
    val_p = os.path.join(DATA_DIR, "val.jsonl")
    test_p = os.path.join(DATA_DIR, "test.jsonl")
    if not (os.path.exists(train_p) and os.path.exists(val_p) and os.path.exists(test_p)):
        tr, va, te = generate_datasets()
        save_jsonl(train_p, tr)
        save_jsonl(val_p, va)
        save_jsonl(test_p, te)
        return tr, va, te
    return _load_jsonl(train_p), _load_jsonl(val_p), _load_jsonl(test_p)


def _norm_merchant_for_eval(m: str | None) -> str:
    if not m:
        return ""
    if "@" in m:
        m = m.split("@")[0].replace(".", " ").replace("_", " ").replace("-", " ")
    return " ".join(m.lower().strip().split())


def _evaluate_approaches(test_rows: list[dict], crf) -> dict[str, dict]:
    """Compare Regex only, Regex + ML, and Regex + Heuristic on unseen test set."""
    results = {
        "Regex Only": {"amount_ok": 0, "type_ok": 0, "merchant_ok": 0, "all_ok": 0},
        "Regex + CRF ML Model": {"amount_ok": 0, "type_ok": 0, "merchant_ok": 0, "all_ok": 0},
        "Regex + Heuristic Fallback": {"amount_ok": 0, "type_ok": 0, "merchant_ok": 0, "all_ok": 0},
    }
    n = len(test_rows)

    for row in test_rows:
        text = row["text"]
        truth = row["truth"]
        t_amt = float(truth["amount"])
        t_type = truth["tx_type"]
        t_merch = _norm_merchant_for_eval(truth["merchant_raw"])

        r_amt = _extract_amount(text)
        r_type = _extract_direction(text)
        r_merch, r_has_m = _extract_merchant(text)
        r_merch_norm = _norm_merchant_for_eval(r_merch if r_has_m else "")

        # 1. Regex Only
        a1 = r_amt is not None and abs(r_amt - t_amt) < 0.01
        d1 = r_type == t_type
        m1 = bool(r_merch_norm and (r_merch_norm in t_merch or t_merch in r_merch_norm))
        results["Regex Only"]["amount_ok"] += int(a1)
        results["Regex Only"]["type_ok"] += int(d1)
        results["Regex Only"]["merchant_ok"] += int(m1)
        results["Regex Only"]["all_ok"] += int(a1 and d1 and m1)

        # 2. Regex + CRF ML Model
        pred_tags = crf.predict_single(sent_to_features(row["tokens"]))
        ml = decode_entities(row["tokens"], pred_tags)
        c_amt = r_amt if r_amt is not None else ml.get("amount")
        c_type = r_type if r_type is not None else ml.get("tx_type")
        c_merch = r_merch_norm if r_has_m else _norm_merchant_for_eval(ml.get("merchant"))

        a2 = c_amt is not None and abs(c_amt - t_amt) < 0.01
        d2 = c_type == t_type
        m2 = bool(c_merch and (c_merch in t_merch or t_merch in c_merch))
        results["Regex + CRF ML Model"]["amount_ok"] += int(a2)
        results["Regex + CRF ML Model"]["type_ok"] += int(d2)
        results["Regex + CRF ML Model"]["merchant_ok"] += int(m2)
        results["Regex + CRF ML Model"]["all_ok"] += int(a2 and d2 and m2)

        # 3. Regex + Old Heuristic Fallback (defaults tx_type to DEBIT)
        h_type = r_type if r_type is not None else "DEBIT"
        d3 = h_type == t_type
        results["Regex + Heuristic Fallback"]["amount_ok"] += int(a1)
        results["Regex + Heuristic Fallback"]["type_ok"] += int(d3)
        results["Regex + Heuristic Fallback"]["merchant_ok"] += int(m1)
        results["Regex + Heuristic Fallback"]["all_ok"] += int(a1 and d3 and m1)

    for k, v in results.items():
        v["amount_acc"] = round(v["amount_ok"] / n * 100, 2)
        v["type_acc"] = round(v["type_ok"] / n * 100, 2)
        v["merchant_acc"] = round(v["merchant_ok"] / n * 100, 2)
        v["exact_match_acc"] = round(v["all_ok"] / n * 100, 2)
    return results


def main() -> None:
    train_rows, val_rows, test_rows = _ensure_datasets()

    X_train = [sent_to_features(r["tokens"]) for r in train_rows]
    y_train = [r["tags"] for r in train_rows]
    X_val = [sent_to_features(r["tokens"]) for r in val_rows]
    y_val = [r["tags"] for r in val_rows]
    X_test = [sent_to_features(r["tokens"]) for r in test_rows]
    y_test = [r["tags"] for r in test_rows]

    crf = sklearn_crfsuite.CRF(
        algorithm="lbfgs",
        c1=0.1,
        c2=0.1,
        max_iterations=120,
        all_possible_transitions=True,
    )
    crf.fit(X_train, y_train)

    y_val_pred = crf.predict(X_val)
    y_test_pred = crf.predict(X_test)

    y_val_flat = [t for seq in y_val for t in seq]
    y_val_pred_flat = [t for seq in y_val_pred for t in seq]
    y_test_flat = [t for seq in y_test for t in seq]
    y_test_pred_flat = [t for seq in y_test_pred for t in seq]

    val_report = classification_report(y_val_flat, y_val_pred_flat, labels=LABELS, output_dict=True, zero_division=0)
    test_report = classification_report(y_test_flat, y_test_pred_flat, labels=LABELS, output_dict=True, zero_division=0)
    test_report_str = classification_report(y_test_flat, y_test_pred_flat, labels=LABELS, digits=4, zero_division=0)

    cm = confusion_matrix(y_test_flat, y_test_pred_flat, labels=LABELS)
    comp = _evaluate_approaches(test_rows, crf)

    per_tag_f1 = {
        lbl: round(float(test_report[lbl]["f1-score"]), 4)
        for lbl in LABELS
        if lbl in test_report
    }
    overall_f1 = round(float(test_report["weighted avg"]["f1-score"]), 4)
    entity_tags = [l for l in LABELS if l != "O"]
    entity_macro_f1 = round(
        sum(per_tag_f1[l] for l in entity_tags) / len(entity_tags), 4
    )

    bundle = {
        "crf": crf,
        "version": "1.0.0",
        "trained_at": datetime.now(UTC).isoformat(),
        "test_f1": overall_f1,
        "entity_macro_f1": entity_macro_f1,
        "val_f1": round(float(val_report["weighted avg"]["f1-score"]), 4),
        "per_tag_f1": per_tag_f1,
    }
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(bundle, f)

    print("=== Validation Weighted F1:", bundle["val_f1"])
    print("=== Test Classification Report (Unseen Templates & Merchants) ===")
    print(test_report_str)
    print(f"Overall Weighted F1: {overall_f1} | Entity Macro F1: {entity_macro_f1}")
    print("\n=== 3-Way Extraction Comparison on Unseen Test Set ===")
    for name, m in comp.items():
        print(
            f"  {name:28s} -> Amount: {m['amount_acc']:5.1f}% | Type: {m['type_acc']:5.1f}% "
            f"| Merchant: {m['merchant_acc']:5.1f}% | Full Match: {m['exact_match_acc']:5.1f}%"
        )

    # Save results.md
    results_md_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.md")
    md_lines = [
        "# PayPilot On-Device SMS NER Model — Training & Evaluation Results",
        "",
        f"- **Model:** `sklearn-crfsuite` (L-BFGS CRF, CPU-only)",
        f"- **Model File:** `backend/ml/models/sms_ner.pkl`",
        f"- **Dataset Split:** Train={len(train_rows)}, Validation={len(val_rows)}, Test={len(test_rows)} (unseen templates & merchants)",
        f"- **Validation Weighted F1:** `{bundle['val_f1']}`",
        f"- **Test Weighted F1:** `{overall_f1}`",
        f"- **Test Entity Macro F1 (excl. O):** `{entity_macro_f1}`",
        "",
        "## Per-Tag Precision, Recall & F1 (Test Set)",
        "",
        "| Tag | Precision | Recall | F1-Score | Support |",
        "|---|---:|---:|---:|---:|",
    ]
    for lbl in LABELS:
        m = test_report[lbl]
        md_lines.append(
            f"| `{lbl}` | {m['precision']:.4f} | {m['recall']:.4f} | {m['f1-score']:.4f} | {int(m['support'])} |"
        )

    md_lines.extend([
        "",
        "## Approach Comparison on Unseen Noisy Test Set",
        "",
        "| Approach | Amount Acc | Txn Type Acc | Merchant Acc | Full Transaction Match |",
        "|---|---:|---:|---:|---:|",
    ])
    for name, m in comp.items():
        md_lines.append(
            f"| {name} | {m['amount_acc']}% | {m['type_acc']}% | {m['merchant_acc']}% | {m['exact_match_acc']}% |"
        )

    md_lines.extend([
        "",
        "## Test Set Token Confusion Matrix",
        "",
        "| True \\ Pred | " + " | ".join(LABELS) + " |",
        "|---|" + "|".join(["---:"] * len(LABELS)) + "|",
    ])
    for lbl, row_vals in zip(LABELS, cm):
        md_lines.append(f"| `{lbl}` | " + " | ".join(str(int(v)) for v in row_vals) + " |")

    with open(results_md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")
    print(f"\nSaved model to {MODEL_PATH} and report to {results_md_path}")


if __name__ == "__main__":
    main()

