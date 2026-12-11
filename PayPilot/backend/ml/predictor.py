"""Runtime CRF sequence-tagging predictor for PayPilot SMS extraction."""

from __future__ import annotations

import os
import pickle
import re
from functools import lru_cache
from typing import Any

from ml.features import sent_to_features, tokenize_sms

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "sms_ner.pkl")

_CREDIT_WORDS = {"credited", "cr", "received", "rcvd", "deposited", "refund", "refunded"}


@lru_cache(maxsize=1)
def _load_bundle() -> dict[str, Any] | None:
    if not os.path.exists(MODEL_PATH):
        return None
    try:
        with open(MODEL_PATH, "rb") as f:
            bundle = pickle.load(f)
        if isinstance(bundle, dict) and "crf" in bundle:
            return bundle
    except Exception:
        return None
    return None


def clear_model_cache() -> None:
    _load_bundle.cache_clear()


def get_model_info() -> dict[str, Any]:
    bundle = _load_bundle()
    if not bundle:
        return {
            "model_available": False,
            "version": None,
            "test_f1": None,
            "per_tag_f1": {},
            "trained_at": None,
        }
    return {
        "model_available": True,
        "version": bundle.get("version", "1.0.0"),
        "test_f1": bundle.get("test_f1"),
        "per_tag_f1": bundle.get("per_tag_f1", {}),
        "trained_at": bundle.get("trained_at"),
    }


def decode_entities(tokens: list[str], tags: list[str]) -> dict[str, Any]:
    """Convert token-level BIO/flat NER tags into structured transaction fields."""
    spans: dict[str, list[str]] = {}
    current_tag: str | None = None
    current_toks: list[str] = []

    for tok, tag in zip(tokens, tags):
        if tag == current_tag and tag != "O":
            current_toks.append(tok)
        else:
            if current_tag and current_tag != "O" and current_tag not in spans:
                spans[current_tag] = current_toks
            current_tag = tag
            current_toks = [tok] if tag != "O" else []
    if current_tag and current_tag != "O" and current_tag not in spans:
        spans[current_tag] = current_toks

    amount: float | None = None
    if "AMOUNT" in spans:
        raw_amt = "".join(spans["AMOUNT"]).replace(",", "")
        m = re.search(r"\d+(?:\.\d{1,2})?", raw_amt)
        if m:
            try:
                val = float(m.group(0))
                if val > 0:
                    amount = val
            except ValueError:
                pass

    tx_type: str | None = None
    if "TXN_TYPE" in spans:
        word = " ".join(spans["TXN_TYPE"]).lower()
        tx_type = "CREDIT" if any(w in word for w in _CREDIT_WORDS) else "DEBIT"

    merchant: str | None = None
    if "MERCHANT" in spans:
        raw_m = " ".join(spans["MERCHANT"]).strip(" .,-:;")
        if "@" in raw_m:
            handle = raw_m.split("@")[0]
            merchant = re.sub(r"[._-]+", " ", handle).strip().title() or None
        elif raw_m:
            merchant = raw_m.title()

    account_mask: str | None = None
    if "ACCOUNT_END" in spans:
        digits = re.findall(r"\d{4}", "".join(spans["ACCOUNT_END"]))
        if digits:
            account_mask = f"XX{digits[-1]}"

    reference_id: str | None = None
    if "REFERENCE" in spans:
        reference_id = "".join(spans["REFERENCE"]).strip() or None

    date_str: str | None = None
    if "DATE" in spans:
        date_str = "".join(spans["DATE"]).strip() or None

    return {
        "amount": amount,
        "tx_type": tx_type,
        "merchant": merchant,
        "account_mask": account_mask,
        "reference_id": reference_id,
        "date_str": date_str,
    }


def predict_sms_fields(text: str, crf_override: Any = None) -> dict[str, Any] | None:
    """Run on-device CRF model on SMS text. Returns None if model is unavailable."""
    crf = crf_override
    if crf is None:
        bundle = _load_bundle()
        if not bundle:
            return None
        crf = bundle["crf"]

    tokens = tokenize_sms(text)
    if not tokens:
        return None
    feats = sent_to_features(tokens)
    pred_tags = crf.predict_single(feats)
    marginals = crf.predict_marginals_single(feats)

    entity_probs = [
        m.get(tag, 0.5)
        for tag, m in zip(pred_tags, marginals)
        if tag != "O"
    ]
    raw_conf = sum(entity_probs) / len(entity_probs) if entity_probs else 0.45
    # Cap ML confidence strictly below rule-level certainty (0.80)
    capped_conf = round(min(0.78, max(0.35, raw_conf * 0.80)), 2)

    fields = decode_entities(tokens, pred_tags)
    fields["confidence"] = capped_conf
    fields["tokens"] = tokens
    fields["tags"] = pred_tags
    return fields

