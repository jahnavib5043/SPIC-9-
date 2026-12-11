"""Shared tokenization and CRF feature extraction for PayPilot SMS NER."""

from __future__ import annotations

import re

LABELS = [
    "O",
    "AMOUNT",
    "MERCHANT",
    "DATE",
    "TXN_TYPE",
    "ACCOUNT_END",
    "REFERENCE",
]

CUE_WORDS = {
    "rs",
    "rs.",
    "inr",
    "₹",
    "debited",
    "credited",
    "spent",
    "paid",
    "sent",
    "withdrawn",
    "deducted",
    "received",
    "trf",
    "wdl",
    "to",
    "at",
    "from",
    "by",
    "towards",
    "for",
    "on",
    "ref",
    "utr",
    "rrn",
    "ac",
    "a/c",
    "acct",
    "card",
    "xx",
}

_TOKEN_RE = re.compile(
    r"""
    [A-Za-z0-9._-]+@[A-Za-z0-9]+          # UPI VPA
    | \d{1,2}[-/]\d{1,2}[-/]\d{2,4}       # Numeric date
    | \d{1,2}[-/][A-Za-z]{3}[-/]\d{2,4}   # Month-name date
    | \d{1,2}[A-Za-z]{3}\d{2,4}           # Compact date 30Sep26
    | \d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?  # Comma-formatted amount
    | \d+(?:\.\d{1,2})?                   # Plain number / decimal
    | [A-Za-z]+/[A-Za-z]+                 # a/c etc.
    | [A-Za-z0-9]+                        # Alphanumeric word
    | ₹                                   # Rupee symbol
    | [^\sA-Za-z0-9]                      # Single punctuation
    """,
    re.VERBOSE,
)


def tokenize_sms(text: str) -> list[str]:
    """Tokenize an SMS while preserving numbers, dates, and UPI handles."""
    return _TOKEN_RE.findall(text or "")


def word_shape(token: str) -> str:
    """Map characters to shape classes (d=digit, X=upper, x=lower)."""
    out = []
    for ch in token:
        if ch.isdigit():
            out.append("d")
        elif ch.isupper():
            out.append("X")
        elif ch.islower():
            out.append("x")
        else:
            out.append(ch)
    return "".join(out)[:12]


def _token_local_features(tokens: list[str], idx: int, prefix: str) -> dict:
    tok = tokens[idx]
    low = tok.lower()
    return {
        f"{prefix}word": tok,
        f"{prefix}lower": low,
        f"{prefix}shape": word_shape(tok),
        f"{prefix}prefix2": low[:2],
        f"{prefix}prefix3": low[:3],
        f"{prefix}suffix2": low[-2:],
        f"{prefix}suffix3": low[-3:],
        f"{prefix}is_digit": tok.isdigit(),
        f"{prefix}is_upper": tok.isupper(),
        f"{prefix}is_title": tok.istitle(),
        f"{prefix}has_digit": any(c.isdigit() for c in tok),
        f"{prefix}has_at": "@" in tok,
        f"{prefix}has_dot": "." in tok,
        f"{prefix}is_cue": low in CUE_WORDS,
    }


def token_to_features(tokens: list[str], i: int) -> dict:
    """Extract rich CPU-friendly CRF features for token i."""
    feats = _token_local_features(tokens, i, "")
    n = len(tokens)
    feats["pos_norm"] = round(i / max(n - 1, 1), 2)
    feats["is_first"] = i == 0
    feats["is_last"] = i == n - 1

    prev1 = tokens[i - 1].lower() if i > 0 else ""
    prev2 = tokens[i - 2].lower() if i > 1 else ""
    feats["follows_currency"] = prev1 in {"rs", "rs.", "inr", "₹"} or prev2 in {
        "rs",
        "rs.",
        "inr",
        "₹",
    }
    feats["follows_txn_verb"] = prev1 in {
        "debited",
        "credited",
        "spent",
        "paid",
        "sent",
        "withdrawn",
        "deducted",
        "received",
        "trf",
        "wdl",
    }
    feats["follows_prep"] = prev1 in {"to", "at", "from", "by", "towards"}
    feats["follows_ref_cue"] = prev1 in {"ref", "utr", "rrn", "no", "id", ":"} and (
        prev2 in {"ref", "utr", "rrn", "upi"} or prev1 in {"ref", "utr", "rrn"}
    )
    feats["follows_acct_cue"] = prev1 in {"ac", "a/c", "acct", "account", "card", "xx"} or prev2 in {
        "ac",
        "a/c",
        "acct",
        "account",
        "card",
    }

    if i > 0:
        feats.update(_token_local_features(tokens, i - 1, "-1:"))
    else:
        feats["BOS"] = True

    if i > 1:
        feats["-2:lower"] = tokens[i - 2].lower()
        feats["-2:is_cue"] = tokens[i - 2].lower() in CUE_WORDS

    if i < n - 1:
        feats.update(_token_local_features(tokens, i + 1, "+1:"))
    else:
        feats["EOS"] = True

    if i < n - 2:
        feats["+2:lower"] = tokens[i + 2].lower()

    return feats


def sent_to_features(tokens: list[str]) -> list[dict]:
    return [token_to_features(tokens, i) for i in range(len(tokens))]

