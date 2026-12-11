# PayPilot On-Device SMS NER Model — Training & Evaluation Results

- **Model:** `sklearn-crfsuite` (L-BFGS CRF, CPU-only)
- **Model File:** `backend/ml/models/sms_ner.pkl`
- **Dataset Split:** Train=3000, Validation=750, Test=750 (unseen templates & merchants)
- **Validation Weighted F1:** `1.0`
- **Test Weighted F1:** `0.8797`
- **Test Entity Macro F1 (excl. O):** `0.9127`

## Per-Tag Precision, Recall & F1 (Test Set)

| Tag | Precision | Recall | F1-Score | Support |
|---|---:|---:|---:|---:|
| `O` | 0.8563 | 0.8784 | 0.8672 | 3494 |
| `AMOUNT` | 0.9921 | 1.0000 | 0.9960 | 750 |
| `MERCHANT` | 0.6358 | 0.7057 | 0.6689 | 1247 |
| `DATE` | 1.0000 | 1.0000 | 1.0000 | 750 |
| `TXN_TYPE` | 0.9942 | 0.6853 | 0.8114 | 750 |
| `ACCOUNT_END` | 1.0000 | 1.0000 | 1.0000 | 750 |
| `REFERENCE` | 1.0000 | 1.0000 | 1.0000 | 750 |

## Approach Comparison on Unseen Noisy Test Set

| Approach | Amount Acc | Txn Type Acc | Merchant Acc | Full Transaction Match |
|---|---:|---:|---:|---:|
| Regex Only | 0.0% | 26.67% | 26.4% | 0.0% |
| Regex + CRF ML Model | 99.2% | 68.53% | 73.33% | 43.33% |
| Regex + Heuristic Fallback | 0.0% | 86.27% | 26.4% | 0.0% |

## Test Set Token Confusion Matrix

| True \ Pred | O | AMOUNT | MERCHANT | DATE | TXN_TYPE | ACCOUNT_END | REFERENCE |
|---|---:|---:|---:|---:|---:|---:|---:|
| `O` | 3069 | 0 | 424 | 0 | 1 | 0 | 0 |
| `AMOUNT` | 0 | 750 | 0 | 0 | 0 | 0 | 0 |
| `MERCHANT` | 359 | 6 | 880 | 0 | 2 | 0 | 0 |
| `DATE` | 0 | 0 | 0 | 750 | 0 | 0 | 0 |
| `TXN_TYPE` | 156 | 0 | 80 | 0 | 514 | 0 | 0 |
| `ACCOUNT_END` | 0 | 0 | 0 | 0 | 0 | 750 | 0 |
| `REFERENCE` | 0 | 0 | 0 | 0 | 0 | 0 | 750 |
