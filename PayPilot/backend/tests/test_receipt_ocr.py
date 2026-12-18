import io
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from modules.receipt_ocr import group_words_into_lines
from modules.receipt_scanner import parse_receipt_text


def _make_receipt_image_bytes() -> bytes:
    img = Image.new("RGB", (600, 420), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=20)
    lines = [
        "SHIVSAGAR Veg Restaurant",
        "1 Masala Dosa      141.90",
        "Sub Total          141.90",
        "CGST 2.5%            3.55",
        "SGST 2.5%            3.55",
        "Grand Total        149.00",
    ]
    y = 30
    for ln in lines:
        draw.text((30, y), ln, fill=(0, 0, 0), font=font)
        y += 55
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_parse_receipt_extracts_cgst_sgst_gst_total_and_items():
    text = (
        "SHIVSAGAR\n"
        "Veg Restaurant\n"
        "1 Masala Dosa  141.90\n"
        "Sub Total  141.90\n"
        "CGST 2.5%  3.55\n"
        "SGST 2.5%  3.55\n"
        "Grand Total  149.00\n"
    )
    parsed = parse_receipt_text(text)
    assert parsed["shop_name"] == "SHIVSAGAR Veg Restaurant"
    assert parsed["total_amount"] == 149.0
    assert parsed["cgst_amount"] == 3.55
    assert parsed["sgst_amount"] == 3.55
    assert parsed["gst_amount"] == 7.1
    assert parsed["tax_amount"] == 7.1
    assert len(parsed["items"]) >= 1
    assert parsed["items"][0]["amount"] == 141.9


def test_receipt_scan_image_endpoint_end_to_end(client):
    reg = client.post(
        "/register",
        json={
            "name": "OCR Tester",
            "email": "ocr@paypilot.in",
            "phone": "+919876543210",
            "password": "Password123",
        },
    )
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    sample_ocr = (
        "SHIVSAGAR  Veg  Restaurant\n"
        "1 Masala Dosa  141.90\n"
        "Sub Total  141.90\n"
        "CGST 2.5%  3.55\n"
        "SGST 2.5%  3.55\n"
        "Grand Total  149.00"
    )
    img_bytes = _make_receipt_image_bytes()
    with patch("main.extract_text_from_image", return_value=sample_ocr):
        res = client.post(
            "/api/receipts/scan-image",
            headers=headers,
            files={"file": ("bill.png", img_bytes, "image/png")},
        )
    assert res.status_code == 200
    data = res.json()
    assert data["suggested_category"] == "Food"
    assert data["total_amount"] == 149.0
    assert data["cgst_amount"] == 3.55
    assert data["sgst_amount"] == 3.55
    assert data["gst_amount"] == 7.1
    assert len(data["items"]) == 1


def test_group_ocr_boxes_into_lines():
    words = [
        {"text": "Grand Total", "x0": 10, "x1": 100, "y": 110, "h": 20, "conf": 0.99},
        {"text": "149.00", "x0": 300, "x1": 380, "y": 112, "h": 20, "conf": 0.99},
        {"text": "CGST 2.5%", "x0": 10, "x1": 100, "y": 60, "h": 20, "conf": 0.98},
        {"text": "3.55", "x0": 300, "x1": 360, "y": 62, "h": 20, "conf": 0.98},
    ]
    grouped = "\n".join(ln["text"] for ln in group_words_into_lines(words))
    assert "CGST 2.5%  3.55" in grouped
    assert "Grand Total  149.00" in grouped

