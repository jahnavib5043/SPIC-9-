"""
Generate 10+ synthetic PIL receipt images across 10 bill categories (with skew, blur,
shadows, blue/purple stamps, and different layouts), run OCR + universal parser,
and print field-level accuracy for OCR + Rules vs OCR + Rules + AI.

Saves evaluation report to backend/receipt_eval_results.md.
"""

from __future__ import annotations

import io
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from modules.receipt_ocr import run_ocr_with_layout  # noqa: E402
from modules.receipt_parser import parse_universal_receipt  # noqa: E402


SYNTHETIC_BILLS = [
    {
        "type": "Restaurant",
        "lines": [
            "SPICE GARDEN",
            "Veg Restaurant",
            "GSTIN: 27AASCS2460H1Z0",
            "Date: 12/12/2025",
            "1 Paneer Tikka    150.00",
            "2 Butter Naan      80.00",
            "3 Dal Tadka        85.00",
            "4 Masala Chaas     40.00",
            "Sub Total         355.00",
            "C.G.S.T @9%        31.95",
            "S.G.S.T @9%        31.95",
            "Total             419.00",
        ],
        "truth": {"merchant": "SPICE GARDEN", "date": "2025-12-12", "total": 419.0, "tax": 63.90, "item_count": 4},
        "fx": "clean",
    },
    {
        "type": "Supermarket",
        "lines": [
            "DMART SUPERMARKET",
            "Date: 05-11-2025",
            "1 Rice 5kg        420.00",
            "2 Milk 2L         120.00",
            "Sub Total         540.00",
            "CGST 2.5%          13.50",
            "SGST 2.5%          13.50",
            "Grand Total       567.00",
        ],
        "truth": {"merchant": "DMART", "date": "2025-11-05", "total": 567.0, "tax": 27.0, "item_count": 2},
        "fx": "skew",
    },
    {
        "type": "Pharmacy",
        "lines": [
            "APOLLO PHARMACY",
            "Date: 19/10/2025",
            "Dolo 650          100.00",
            "Cough Syrup        80.00",
            "Sub Total         180.00",
            "CGST 6%            10.80",
            "SGST 6%            10.80",
            "Grand Total       201.60",
        ],
        "truth": {"merchant": "APOLLO", "date": "2025-10-19", "total": 201.6, "tax": 21.6, "item_count": 2},
        "fx": "stamp",
    },
    {
        "type": "Fuel",
        "lines": [
            "INDIAN OIL PETROL",
            "Date: 02-12-2025",
            "Petrol 10L       1020.00",
            "Sub Total        1020.00",
            "Grand Total      1020.00",
        ],
        "truth": {"merchant": "INDIAN OIL", "date": "2025-12-02", "total": 1020.0, "tax": 0.0, "item_count": 1},
        "fx": "blur",
    },
    {
        "type": "Electronics",
        "lines": [
            "CROMA RETAIL",
            "Date: 01-Jul-2025",
            "USB Hub          1000.00",
            "Sub Total        1000.00",
            "IGST 18%          180.00",
            "Grand Total      1180.00",
        ],
        "truth": {"merchant": "CROMA", "date": "2025-07-01", "total": 1180.0, "tax": 180.0, "item_count": 1},
        "fx": "clean",
    },
    {
        "type": "Clothing",
        "lines": [
            "ZUDIO APPAREL",
            "Date: 14-08-2025",
            "Cotton TShirt     499.00",
            "Denim Jeans       999.00",
            "Sub Total        1498.00",
            "Discount          -98.00",
            "Grand Total      1400.00",
        ],
        "truth": {"merchant": "ZUDIO", "date": "2025-08-14", "total": 1400.0, "tax": 0.0, "item_count": 2},
        "fx": "shadow",
    },
    {
        "type": "Electricity Bill",
        "lines": [
            "BESCOM POWER",
            "Date: 20-09-2025",
            "Energy Charges    850.00",
            "Sub Total         850.00",
            "Grand Total       850.00",
        ],
        "truth": {"merchant": "BESCOM", "date": "2025-09-20", "total": 850.0, "tax": 0.0, "item_count": 1},
        "fx": "clean",
    },
    {
        "type": "Mobile Recharge",
        "lines": [
            "JIO PREPAID",
            "Date: 25-11-2025",
            "28 Day Plan       299.00",
            "Sub Total         299.00",
            "Grand Total       299.00",
        ],
        "truth": {"merchant": "JIO", "date": "2025-11-25", "total": 299.0, "tax": 0.0, "item_count": 1},
        "fx": "clean",
    },
    {
        "type": "E-Commerce",
        "lines": [
            "AMAZON RETAIL",
            "Date: 10-10-2025",
            "Wireless Mouse    500.00",
            "Sub Total         500.00",
            "Delivery           40.00",
            "IGST 18%           90.00",
            "Grand Total       630.00",
        ],
        "truth": {"merchant": "AMAZON", "date": "2025-10-10", "total": 630.0, "tax": 90.0, "item_count": 1},
        "fx": "clean",
    },
    {
        "type": "Taxi",
        "lines": [
            "UBER INDIA",
            "Date: 08-12-2025",
            "Airport Ride      420.00",
            "Sub Total         420.00",
            "CGST 2.5%          10.50",
            "SGST 2.5%          10.50",
            "Grand Total       441.00",
        ],
        "truth": {"merchant": "UBER", "date": "2025-12-08", "total": 441.0, "tax": 21.0, "item_count": 1},
        "fx": "skew",
    },
]


def _render_bill_image(lines: list[str], fx: str) -> bytes:
    h = 80 + len(lines) * 48
    img = Image.new("RGB", (640, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=22)

    if fx == "shadow":
        for x in range(640):
            shade = int(255 - 45 * (x / 640.0))
            draw.line([(x, 0), (x, h)], fill=(shade, shade, shade))

    y = 30
    for ln in lines:
        draw.text((35, y), ln, fill=(15, 15, 15), font=font)
        y += 46

    if fx == "stamp":
        draw.ellipse([380, 40, 560, 140], outline=(30, 50, 220), width=4)
        draw.text((430, 78), "PAID", fill=(30, 50, 220), font=font)
    elif fx == "skew":
        img = img.rotate(2.2, expand=True, fillcolor=(255, 255, 255))
    elif fx == "blur":
        img = img.filter(ImageFilter.GaussianBlur(radius=0.8))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def main() -> None:
    metrics_rules = {"merchant": 0, "date": 0, "total": 0, "tax": 0, "item_count": 0}
    metrics_ai = {"merchant": 0, "date": 0, "total": 0, "tax": 0, "item_count": 0}
    n = len(SYNTHETIC_BILLS)

    rows_md = [
        "# Receipt Scanner Evaluation Results (10 Bill Categories)",
        "",
        "| Bill Type | FX | Merchant | Date | Grand Total | Total Tax | Items |",
        "|---|---|---|---|---:|---:|---:|",
    ]

    for bill in SYNTHETIC_BILLS:
        img_bytes = _render_bill_image(bill["lines"], bill["fx"])
        ocr_res = run_ocr_with_layout(img_bytes)
        parsed = parse_universal_receipt(ocr_res["raw_text"], layout_lines=ocr_res["lines"], use_ai=False)
        parsed_ai = parse_universal_receipt(ocr_res["raw_text"], layout_lines=ocr_res["lines"], use_ai=True)
        t = bill["truth"]

        def _score(p: dict, m: dict) -> None:
            if t["merchant"].lower() in (p["merchant"] or "").lower():
                m["merchant"] += 1
            if p["date"] == t["date"]:
                m["date"] += 1
            if abs((p["grand_total"] or 0.0) - t["total"]) <= 0.5:
                m["total"] += 1
            if abs((p["total_tax"] or 0.0) - t["tax"]) <= 0.5:
                m["tax"] += 1
            if len(p["items"]) == t["item_count"]:
                m["item_count"] += 1

        _score(parsed, metrics_rules)
        _score(parsed_ai, metrics_ai)
        rows_md.append(
            f"| {bill['type']} | {bill['fx']} | {parsed['merchant']} | {parsed['date']} | {parsed['grand_total']} | {parsed['total_tax']} | {len(parsed['items'])}/{t['item_count']} |"
        )

    print("=== Field-Level Accuracy (10 Synthetic Bills) ===")
    summary_md = [
        "",
        "## Field-Level Accuracy Comparison",
        "",
        "| Field | OCR + Rules Only | OCR + Rules + AI |",
        "|---|---:|---:|",
    ]
    for field in ("merchant", "date", "total", "tax", "item_count"):
        r_acc = round(metrics_rules[field] / n * 100, 1)
        a_acc = round(metrics_ai[field] / n * 100, 1)
        print(f"  {field:12s}: Rules={r_acc:5.1f}% | Rules+AI={a_acc:5.1f}%")
        summary_md.append(f"| `{field}` | {r_acc}% | {a_acc}% |")

    out_path = os.path.join(BACKEND_DIR, "receipt_eval_results.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows_md + summary_md) + "\n")
    print(f"Saved evaluation report to {out_path}")


if __name__ == "__main__":
    main()

