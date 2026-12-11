"""
Build synthetic Indian bank/UPI/card/ATM SMS datasets (train, val, test)
with clean (weakly supervised via existing regex rules) and noisy/unseen templates
(hand-labeled from known template ground-truth values).

Usage:
    python ml/build_dataset.py
"""

from __future__ import annotations

import json
import os
import random
import re
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from ml.features import tokenize_sms  # noqa: E402
from modules.sms_reader import (  # noqa: E402
    _extract_account_mask,
    _extract_amount,
    _extract_date,
    _extract_direction,
    _extract_merchant,
    _extract_reference,
)

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

TRAIN_MERCHANTS = [
    ("Swiggy", "swiggy@ybl"),
    ("Zomato", "zomato@okaxis"),
    ("Chaayos Cafe", "chaayos@ybl"),
    ("BigBasket", "bigbasket@icici"),
    ("Uber India", "uber@okhdfcbank"),
    ("Ola Cabs", "olacabs@ybl"),
    ("Apollo Pharmacy", "apollo@okicici"),
    ("Amazon Pay", "amazon@apl"),
    ("Flipkart", "flipkart@axl"),
    ("DMart Ready", "dmart@hdfcbank"),
    ("Blinkit", "blinkit@ybl"),
    ("Metro Rail", "metro@sbi"),
    ("IRCTC Rail", "irctc@paytm"),
    ("IndiGo Airlines", "indigo@okaxis"),
    ("BookMyShow", "bms@icici"),
    ("Netflix India", "netflix@axisbank"),
    ("Blue Tokai", "bluetokai@ybl"),
    ("Airtel Payments", "airtel@ybl"),
    ("JioMart", "jiomart@sbi"),
    ("Tata 1mg", "tata1mg@okhdfcbank"),
]

TRAIN_CREDIT_SOURCES = [
    ("TechCorp Payroll", "payroll@hdfcbank"),
    ("Rahul Sharma", "rahul.sharma@okaxis"),
    ("Ananya Iyer", "ananya@ybl"),
    ("Amazon Refund", "refund@apl"),
    ("Flipkart Refund", "refund@axl"),
    ("Cashback Reward", "cashback@icici"),
]

# Unseen merchants reserved exclusively for test set evaluation
TEST_MERCHANTS = [
    ("Zepto Groceries", "zepto@ybl"),
    ("Nykaa Retail", "nykaa@okaxis"),
    ("Rapido Rides", "rapido@icici"),
    ("Haldiram Foods", "haldiram@sbi"),
    ("PVR Cinemas", "pvr@hdfcbank"),
    ("Cult Fit", "cultfit@axl"),
    ("Lenskart", "lenskart@ybl"),
    ("Decathlon India", "decathlon@okicici"),
]

TEST_CREDIT_SOURCES = [
    ("Acme Solutions", "acme@hdfcbank"),
    ("Vikram Patel", "vikram.patel@ybl"),
    ("Swiggy Refund", "swiggyrefund@icici"),
]

DATES = [
    "12-09-26",
    "24-09-26",
    "03/10/2026",
    "15-Oct-26",
    "28-10-2026",
    "05-11-26",
    "19/11/26",
    "02-12-2026",
    "09-12-26",
]


def _rand_amount(rng: random.Random) -> str:
    val = rng.choice(
        [
            rng.randint(45, 950),
            round(rng.uniform(120, 4999), 2),
            rng.randint(1000, 18500),
        ]
    )
    if isinstance(val, int):
        return f"{val:,}" if val >= 1000 and rng.random() < 0.5 else f"{val}.00"
    return f"{val:,.2f}" if val >= 1000 and rng.random() < 0.4 else f"{val:.2f}"


def _rand_acct(rng: random.Random) -> str:
    return f"{rng.randint(1000, 9999)}"


def _rand_ref(rng: random.Random) -> str:
    return str(rng.randint(100000000000, 999999999999))


def _label_tokens_from_spans(tokens: list[str], truth: dict) -> list[str]:
    """Align ground-truth entity strings onto tokenized SMS tokens."""
    tags = ["O"] * len(tokens)
    amt_str = truth.get("amount_str", "")
    acct_digits = truth.get("acct_digits", "")
    ref_str = truth.get("ref", "")
    date_str = truth.get("date", "")
    txn_word = (truth.get("txn_word") or "").lower()
    merch_tokens = tokenize_sms(truth.get("merchant_raw") or "")

    # Track balance/available balance window so we don't tag balance as AMOUNT
    bal_idx = None
    for i, tok in enumerate(tokens):
        if tok.lower() in {"bal", "balance", "avl", "available"}:
            bal_idx = i
            break

    # 1. Exact single-token matches
    amt_tagged = False
    for i, tok in enumerate(tokens):
        low = tok.lower()
        if bal_idx is not None and i >= bal_idx and tags[i] == "O":
            if low == amt_str.lower():
                continue
        if not amt_tagged and amt_str and (low == amt_str.lower() or low.lstrip("rsinr₹.") == amt_str.lower()):
            if any(c.isdigit() for c in tok):
                tags[i] = "AMOUNT"
                amt_tagged = True
                continue
        if acct_digits and acct_digits in tok and len(tok) <= 8:
            tags[i] = "ACCOUNT_END"
            continue
        if ref_str and tok == ref_str:
            tags[i] = "REFERENCE"
            continue
        if date_str and tok.lower() == date_str.lower():
            tags[i] = "DATE"
            continue
        if txn_word and low == txn_word:
            tags[i] = "TXN_TYPE"
            continue

    # 2. Multi-token merchant span match
    if merch_tokens:
        m_low = [t.lower() for t in merch_tokens]
        m_len = len(m_low)
        for i in range(len(tokens) - m_len + 1):
            window = [t.lower() for t in tokens[i : i + m_len]]
            if window == m_low and all(tags[j] == "O" for j in range(i, i + m_len)):
                for j in range(i, i + m_len):
                    tags[j] = "MERCHANT"
                break

    return tags


def _weak_label_clean(text: str, sender_id: str) -> list[str] | None:
    """Use existing regex rules (weak supervision) to auto-label clean messages."""
    amt = _extract_amount(text)
    direction = _extract_direction(text)
    merch, has_m = _extract_merchant(text)
    tx_date, has_d = _extract_date(text)
    acct = _extract_account_mask(text)
    ref = _extract_reference(text)
    if amt is None or direction is None or not has_m:
        return None

    tokens = tokenize_sms(text)
    tags = ["O"] * len(tokens)
    amt_val_str = f"{amt:.2f}".rstrip("0").rstrip(".")

    bal_idx = next((i for i, t in enumerate(tokens) if t.lower() in {"bal", "balance", "avl"}), None)
    amt_done = False
    for i, tok in enumerate(tokens):
        low = tok.lower()
        if bal_idx is not None and i >= bal_idx:
            continue
        if not amt_done and re.fullmatch(r"[\d,]+(?:\.\d{1,2})?", tok):
            try:
                if abs(float(tok.replace(",", "")) - amt) < 0.01:
                    tags[i] = "AMOUNT"
                    amt_done = True
                    continue
            except ValueError:
                pass
        if low in {"debited", "credited", "spent", "paid", "sent", "withdrawn", "deducted", "received"}:
            tags[i] = "TXN_TYPE"
        elif acct and acct[-4:] in tok and len(tok) <= 8:
            tags[i] = "ACCOUNT_END"
        elif ref and tok == ref:
            tags[i] = "REFERENCE"
        elif has_d and re.match(r"\d{2}[-/][A-Za-z0-9]{2,3}[-/]\d{2,4}", tok):
            tags[i] = "DATE"
        elif "@" in tok and merch.lower() != "unknown":
            tags[i] = "MERCHANT"

    # Match multi-word merchant if not matched via VPA
    if "MERCHANT" not in tags:
        m_toks = [t.lower() for t in tokenize_sms(merch)]
        for i in range(len(tokens) - len(m_toks) + 1):
            if [t.lower() for t in tokens[i : i + len(m_toks)]] == m_toks:
                for j in range(i, i + len(m_toks)):
                    if tags[j] == "O":
                        tags[j] = "MERCHANT"
                break

    _ = (sender_id, tx_date, amt_val_str)
    return tags


def _make_clean_sample(rng: random.Random, credit: bool) -> dict:
    bank = rng.choice(["HDFCBK", "SBIINB", "ICICIB", "AXISBK", "KOTAKB"])
    sender = f"{rng.choice(['AX', 'VM', 'JD', 'AD'])}-{bank}-S"
    amt = _rand_amount(rng)
    acct = _rand_acct(rng)
    dt = rng.choice(DATES)
    ref = _rand_ref(rng)
    bal = _rand_amount(rng)
    m_name, m_vpa = rng.choice(TRAIN_CREDIT_SOURCES if credit else TRAIN_MERCHANTS)

    if credit:
        templates = [
            (f"Rs.{amt} credited to A/c XX{acct} on {dt} from {m_vpa}. UPI Ref {ref}. Avl Bal Rs {bal}.", "credited", m_vpa),
            (f"INR {amt} deposited in Ac X{acct} on {dt} by {m_name}. UTR {ref}. Bal INR {bal}.", "deposited", m_name),
        ]
    else:
        templates = [
            (f"Rs.{amt} debited from A/c XX{acct} on {dt} to {m_vpa}. UPI Ref {ref}. Avl Bal Rs {bal}.", "debited", m_vpa),
            (f"Spent INR {amt} on {bank[:4]} Card XX{acct} at {m_name} on {dt}. Ref {ref}. Avl Bal Rs {bal}.", "spent", m_name),
            (f"Rs {amt} withdrawn from ATM via Card XX{acct} on {dt} at {m_name}. Ref {ref}.", "withdrawn", m_name),
            (f"INR {amt} paid to {m_name} via UPI from A/c XX{acct} on {dt}. UPI Ref {ref}.", "paid", m_name),
        ]
    text, txn_word, merch_raw = rng.choice(templates)
    tags = _weak_label_clean(text, sender)
    truth = {
        "amount_str": amt,
        "amount": float(amt.replace(",", "")),
        "tx_type": "CREDIT" if credit else "DEBIT",
        "merchant_raw": merch_raw,
        "date": dt,
        "acct_digits": acct,
        "ref": ref,
        "txn_word": txn_word,
    }
    tokens = tokenize_sms(text)
    if tags is None:
        tags = _label_tokens_from_spans(tokens, truth)
    return {"sender_id": sender, "text": text, "tokens": tokens, "tags": tags, "truth": truth, "noisy": False}


def _make_noisy_sample(rng: random.Random, credit: bool, test_mode: bool = False) -> dict:
    bank = rng.choice(["HDFCBK", "SBIINB", "ICICIB", "AXISBK", "KOTAKB"])
    sender = f"{rng.choice(['AX', 'VM', 'JD', 'AD'])}-{bank}-S"
    amt = _rand_amount(rng)
    acct = _rand_acct(rng)
    dt = rng.choice(DATES)
    ref = _rand_ref(rng)

    if test_mode:
        m_name, m_vpa = rng.choice(TEST_CREDIT_SOURCES if credit else TEST_MERCHANTS)
    else:
        m_name, m_vpa = rng.choice(TRAIN_CREDIT_SOURCES if credit else TRAIN_MERCHANTS)

    if test_mode:
        # Unseen sentence structures & noisy abbreviations not present in train/val
        if credit:
            templates = [
                (f"txn cr {amt} ac {acct} {m_name} dt {dt} utr {ref}", "cr", m_name),
                (f"{m_name} trf {amt} credited ac XX{acct} {dt} ref {ref}", "credited", m_name),
                (f"amt {amt} rcvd from {m_vpa} into ac {acct} on {dt} rrn {ref}", "rcvd", m_vpa),
            ]
        else:
            templates = [
                (f"txn {m_name} amt {amt} debited ac {acct} dt {dt} utr {ref}", "debited", m_name),
                (f"atm wdl {amt} card {acct} {m_name} {dt} ref {ref}", "wdl", m_name),
                (f"upi trf {amt} {m_vpa} ac {acct} {dt} rrn {ref} not u call bank", "trf", m_vpa),
                (f"card {acct} used {m_name} for {amt} on {dt} ref {ref}", "used", m_name),
            ]
    else:
        if credit:
            templates = [
                (f"ac {acct} credited {amt} from {m_name} {dt} ref {ref}", "credited", m_name),
                (f"trf received {amt} {m_vpa} ac {acct} dt {dt} utr {ref}", "received", m_vpa),
                (f"your ac {acct} cr with {amt} by {m_name} on {dt} rrn {ref}", "cr", m_name),
            ]
        else:
            templates = [
                (f"ac {acct} debited {amt} {m_name} {dt} utr {ref}", "debited", m_name),
                (f"txn {amt} spent {m_name} card {acct} dt {dt} ref {ref}", "spent", m_name),
                (f"wdl {amt} atm {m_name} ac {acct} {dt} rrn {ref}", "wdl", m_name),
                (f"upi pymt {amt} {m_vpa} frm ac {acct} {dt} ref {ref}", "pymt", m_vpa),
                (f"paid {amt} {m_name} via upi ac {acct} {dt} utr {ref}", "paid", m_name),
            ]

    text, txn_word, merch_raw = rng.choice(templates)
    case_choice = rng.random()
    if case_choice < 0.3:
        text = text.lower()
    elif case_choice < 0.5:
        text = text.upper()

    truth = {
        "amount_str": amt,
        "amount": float(amt.replace(",", "")),
        "tx_type": "CREDIT" if credit else "DEBIT",
        "merchant_raw": merch_raw,
        "date": dt,
        "acct_digits": acct,
        "ref": ref,
        "txn_word": txn_word,
    }
    tokens = tokenize_sms(text)
    tags = _label_tokens_from_spans(tokens, truth)
    return {"sender_id": sender, "text": text, "tokens": tokens, "tags": tags, "truth": truth, "noisy": True}


def generate_datasets(seed: int = 42) -> tuple[list[dict], list[dict], list[dict]]:
    rng = random.Random(seed)
    train = [
        _make_clean_sample(rng, credit=(i % 5 == 0)) if i % 2 == 0 else _make_noisy_sample(rng, credit=(i % 5 == 0), test_mode=False)
        for i in range(3000)
    ]
    val = [
        _make_clean_sample(rng, credit=(i % 5 == 0)) if i % 2 == 0 else _make_noisy_sample(rng, credit=(i % 5 == 0), test_mode=False)
        for i in range(750)
    ]
    # Test set uses unseen templates & merchants
    test = [_make_noisy_sample(rng, credit=(i % 5 == 0), test_mode=True) for i in range(750)]
    return train, val, test


def save_jsonl(path: str, rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main() -> None:
    train, val, test = generate_datasets()
    save_jsonl(os.path.join(DATA_DIR, "train.jsonl"), train)
    save_jsonl(os.path.join(DATA_DIR, "val.jsonl"), val)
    save_jsonl(os.path.join(DATA_DIR, "test.jsonl"), test)
    print(f"Dataset built: train={len(train)}, val={len(val)}, test={len(test)} -> {DATA_DIR}")


if __name__ == "__main__":
    main()

