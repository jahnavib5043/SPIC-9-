import re

from sqlalchemy.orm import Session

from models import MerchantCategoryRule, Transaction, UserCategory
from modules.ai_client import ai_client

DEFAULT_CATEGORIES: list[str] = [
    "Food",
    "Shopping",
    "Bills",
    "Travel",
    "Medical",
    "Entertainment",
    "Education",
    "Investment",
    "Income",
    "Other",
]

# Built-in Indian merchant dictionary (lowercase keys matched on WHOLE WORDS)
KNOWN_INDIAN_MERCHANTS: dict[str, str] = {
    # Food
    "swiggy": "Food",
    "zomato": "Food",
    "blinkit": "Food",
    "zepto": "Food",
    "instamart": "Food",
    "bigbasket": "Food",
    "dominos": "Food",
    "mcdonalds": "Food",
    "kfc": "Food",
    "starbucks": "Food",
    "chaayos": "Food",
    "haldirams": "Food",
    "bbnow": "Food",
    "eatfit": "Food",
    "faasos": "Food",
    "box8": "Food",
    # Travel
    "irctc": "Travel",
    "uber": "Travel",
    "ola": "Travel",
    "rapido": "Travel",
    "makemytrip": "Travel",
    "goibibo": "Travel",
    "redbus": "Travel",
    "indigo": "Travel",
    "air india": "Travel",
    "vistara": "Travel",
    "akasa": "Travel",
    "fastag": "Travel",
    "dmrc": "Travel",
    "namma metro": "Travel",
    "indian oil": "Travel",
    "iocl": "Travel",
    "bpcl": "Travel",
    "hpcl": "Travel",
    "shell": "Travel",
    # Bills
    "airtel": "Bills",
    "jio": "Bills",
    "vi": "Bills",
    "vodafone": "Bills",
    "bsnl": "Bills",
    "act fibernet": "Bills",
    "tatapower": "Bills",
    "tata power": "Bills",
    "bescom": "Bills",
    "msedcl": "Bills",
    "adani electricity": "Bills",
    "indane": "Bills",
    "bharatgas": "Bills",
    "hp gas": "Bills",
    "mahanagar gas": "Bills",
    # Shopping
    "amazon": "Shopping",
    "flipkart": "Shopping",
    "myntra": "Shopping",
    "ajio": "Shopping",
    "nykaa": "Shopping",
    "meesho": "Shopping",
    "tatacliq": "Shopping",
    "croma": "Shopping",
    "reliance digital": "Shopping",
    "dmart": "Shopping",
    "zudio": "Shopping",
    "westside": "Shopping",
    "ikea": "Shopping",
    "decathlon": "Shopping",
    # Medical
    "apollo": "Medical",
    "pharmeasy": "Medical",
    "1mg": "Medical",
    "tata 1mg": "Medical",
    "netmeds": "Medical",
    "medplus": "Medical",
    "practo": "Medical",
    "fortis": "Medical",
    "max healthcare": "Medical",
    "manipal": "Medical",
    "lal pathlabs": "Medical",
    # Entertainment
    "netflix": "Entertainment",
    "spotify": "Entertainment",
    "hotstar": "Entertainment",
    "jiohotstar": "Entertainment",
    "prime video": "Entertainment",
    "bookmyshow": "Entertainment",
    "pvr": "Entertainment",
    "inox": "Entertainment",
    "sonyliv": "Entertainment",
    "zee5": "Entertainment",
    "youtube": "Entertainment",
    "steam": "Entertainment",
    # Education
    "udemy": "Education",
    "coursera": "Education",
    "byjus": "Education",
    "unacademy": "Education",
    "physicswallah": "Education",
    "upgrad": "Education",
    "vedantu": "Education",
    "duolingo": "Education",
    # Investment
    "zerodha": "Investment",
    "groww": "Investment",
    "upstox": "Investment",
    "angel one": "Investment",
    "kuvera": "Investment",
    "coin": "Investment",
    "smallcase": "Investment",
    "cams": "Investment",
    "kfintech": "Investment",
    "ppf": "Investment",
    "nps": "Investment",
}

KEYWORD_HINTS: list[tuple[str, str]] = [
    ("cafe", "Food"),
    ("coffee", "Food"),
    ("bakery", "Food"),
    ("restaurant", "Food"),
    ("biryani", "Food"),
    ("dhaba", "Food"),
    ("kitchen", "Food"),
    ("sweet", "Food"),
    ("grocery", "Food"),
    ("supermarket", "Food"),
    ("hospital", "Medical"),
    ("clinic", "Medical"),
    ("pharmacy", "Medical"),
    ("chemist", "Medical"),
    ("medical", "Medical"),
    ("diagnostic", "Medical"),
    ("petrol", "Travel"),
    ("diesel", "Travel"),
    ("fuel", "Travel"),
    ("cab", "Travel"),
    ("metro", "Travel"),
    ("airline", "Travel"),
    ("railway", "Travel"),
    ("toll", "Travel"),
    ("recharge", "Bills"),
    ("electricity", "Bills"),
    ("broadband", "Bills"),
    ("wifi", "Bills"),
    ("water bill", "Bills"),
    ("gas bill", "Bills"),
    ("postpaid", "Bills"),
    ("dth", "Bills"),
    ("mart", "Shopping"),
    ("store", "Shopping"),
    ("mall", "Shopping"),
    ("apparel", "Shopping"),
    ("fashion", "Shopping"),
    ("cinema", "Entertainment"),
    ("theatre", "Entertainment"),
    ("multiplex", "Entertainment"),
    ("gaming", "Entertainment"),
    ("school", "Education"),
    ("college", "Education"),
    ("university", "Education"),
    ("tuition", "Education"),
    ("books", "Education"),
    ("mutual fund", "Investment"),
    ("sip", "Investment"),
    ("equity", "Investment"),
    ("demat", "Investment"),
    ("salary", "Income"),
    ("dividend", "Income"),
    ("refund", "Income"),
]

# In-memory cache for AI guesses keyed by normalized merchant
_AI_CATEGORY_CACHE: dict[str, str] = {}


def normalize_merchant(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (name or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _whole_word_match(needle: str, haystack: str) -> bool:
    if not needle or not haystack:
        return False
    pattern = r"(?<!\w)" + re.escape(needle) + r"(?!\w)"
    return re.search(pattern, haystack) is not None


def get_allowed_categories(db: Session, user_id: int) -> list[str]:
    custom = (
        db.query(UserCategory)
        .filter(UserCategory.user_id == user_id)
        .order_by(UserCategory.name.asc())
        .all()
    )
    return DEFAULT_CATEGORIES + [c.name for c in custom]


def create_custom_category(db: Session, user_id: int, name: str) -> UserCategory:
    cleaned = re.sub(r"\s+", " ", name.strip())
    if not cleaned or len(cleaned) > 40:
        raise ValueError("Category name must be between 1 and 40 characters.")

    lowered = cleaned.lower()
    if any(d.lower() == lowered for d in DEFAULT_CATEGORIES):
        raise ValueError(f"'{cleaned}' clashes with a default category.")

    existing = db.query(UserCategory).filter(UserCategory.user_id == user_id).all()
    if any(c.name.lower() == lowered for c in existing):
        raise ValueError(f"Category '{cleaned}' already exists.")

    cat = UserCategory(user_id=user_id, name=cleaned)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def save_merchant_rule(
    db: Session,
    user_id: int,
    merchant_name: str,
    category: str,
    apply_to_existing: bool = False,
    is_custom: bool = True,
) -> MerchantCategoryRule:
    norm = normalize_merchant(merchant_name)
    if not norm:
        raise ValueError("Merchant name cannot be empty.")

    rule = (
        db.query(MerchantCategoryRule)
        .filter(
            MerchantCategoryRule.user_id == user_id,
            MerchantCategoryRule.merchant_name == norm,
        )
        .first()
    )
    if rule:
        rule.category = category
        rule.is_custom = is_custom
    else:
        rule = MerchantCategoryRule(
            user_id=user_id,
            merchant_name=norm,
            category=category,
            is_custom=is_custom,
        )
        db.add(rule)

    if apply_to_existing:
        txs = db.query(Transaction).filter(Transaction.user_id == user_id).all()
        for tx in txs:
            if normalize_merchant(tx.merchant) == norm:
                tx.category = category

    db.commit()
    db.refresh(rule)
    return rule


def categorize_with_source(
    db: Session,
    user_id: int,
    merchant: str,
    amount: float | None = None,
    tx_type: str = "DEBIT",
) -> tuple[str, str, float]:
    """Return (category, source, confidence) using learned rules -> known merchants -> keywords -> AI."""
    if (tx_type or "DEBIT").upper() == "CREDIT":
        return ("Income", "credit_rule", 0.99)

    norm = normalize_merchant(merchant)
    if not norm:
        return ("Other", "fallback", 0.3)

    # 1. User's learned rules: exact normalized match first, then longest whole-word match
    rules = (
        db.query(MerchantCategoryRule)
        .filter(MerchantCategoryRule.user_id == user_id)
        .all()
    )
    for r in rules:
        if r.merchant_name == norm:
            return (r.category, "user_rule_exact", 0.99)

    word_matches = [r for r in rules if _whole_word_match(r.merchant_name, norm)]
    if word_matches:
        best_rule = max(word_matches, key=lambda r: len(r.merchant_name))
        return (best_rule.category, "user_rule_word", 0.95)

    # 2. Built-in Indian merchant dictionary (longest whole-word match)
    dict_matches = [
        (key, cat)
        for key, cat in KNOWN_INDIAN_MERCHANTS.items()
        if _whole_word_match(key, norm)
    ]
    if dict_matches:
        _, best_cat = max(dict_matches, key=lambda item: len(item[0]))
        return (best_cat, "known_merchant", 0.92)

    # 3. Keyword hints (whole-word match)
    for kw, cat in KEYWORD_HINTS:
        if _whole_word_match(kw, norm):
            return (cat, "keyword_hint", 0.78)

    # 4. AI guess (cached per normalized merchant, restricted to allowed categories)
    allowed = get_allowed_categories(db, user_id)
    if norm in _AI_CATEGORY_CACHE:
        cached = _AI_CATEGORY_CACHE[norm]
        if cached in allowed:
            return (cached, "ai_cache", 0.72)

    if ai_client.is_configured():
        amt_str = f"₹{amount:.2f}" if amount is not None else "unknown amount"
        sys_prompt = (
            "Classify an Indian merchant payment into exactly ONE category from the allowed list. "
            'Respond ONLY with JSON: {"category": "<allowed category>"}.'
        )
        usr_prompt = (
            f"Merchant: {merchant}\nAmount: {amt_str}\n"
            f"Allowed categories: {', '.join(allowed)}"
        )
        res = ai_client.call_json(sys_prompt, usr_prompt, max_tokens=60)
        if res and isinstance(res.get("category"), str):
            guess = res["category"].strip()
            matched = next((c for c in allowed if c.lower() == guess.lower()), "Other")
            _AI_CATEGORY_CACHE[norm] = matched
            return (matched, "ai", 0.72 if matched != "Other" else 0.45)

    return ("Other", "fallback", 0.35)


def categorize_merchant(
    db: Session,
    user_id: int,
    merchant: str,
    amount: float | None = None,
    tx_type: str = "DEBIT",
) -> str:
    category, _, _ = categorize_with_source(
        db=db, user_id=user_id, merchant=merchant, amount=amount, tx_type=tx_type
    )
    return category
