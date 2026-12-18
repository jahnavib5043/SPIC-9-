import io
from PIL import Image, ImageDraw

from models import ReceiptCorrection
from modules.receipt_ocr import prepare_receipt_variants, stitch_receipt_images
from modules.receipt_parser import parse_universal_receipt


def test_required_restaurant_bill_case():
    text = (
        "SPICE GARDEN\n"
        "Veg Restaurant\n"
        "GSTIN: 27AASCS2460H1Z0\n"
        "Date: 12/12/2025  Time: 20:15\n"
        "Item              Qty   Rate   Amount\n"
        "1 Paneer Tikka      1  150.00  150.00\n"
        "2 Butter Naan       2   40.00   80.00\n"
        "3 Dal Tadka         1   85.00   85.00\n"
        "4 Masala Chaas      1   40.00   40.00\n"
        "Sub Total                      355.00\n"
        "C.G.S.T @9%                     31.95\n"
        "S.G.S.T @9%                     31.95\n"
        "Total                          419\n"
    )
    res = parse_universal_receipt(text)
    assert res["gstin"] == "27AASCS2460H1Z0"
    assert len(res["items"]) == 4
    assert res["subtotal"] == 355.0
    assert res["total_tax"] == 63.90
    assert res["grand_total"] == 419.0
    assert res["needs_review"] is False


def test_gstin_not_parsed_as_tax_and_sgst_variants():
    text = (
        "APOLLO PHARMACY\n"
        "GST 29AABCA1234D1Z5\n"
        "Paracetamol 650mg    100.00\n"
        "Sub Total            100.00\n"
        "SGST 9%                9.00\n"
        "CGST 9%                9.00\n"
        "Grand Total          118.00\n"
    )
    res = parse_universal_receipt(text)
    assert res["gstin"] == "29AABCA1234D1Z5"
    assert res["total_tax"] == 18.0
    assert res["grand_total"] == 118.0


def test_total_printed_twice_table_number_and_cash_change():
    text = (
        "DARSHINI CAFE\n"
        "Table No: 12\n"
        "Coffee               355.00\n"
        "Sub Total            355.00\n"
        "CGST @9%              31.95\n"
        "SGST @9%              31.95\n"
        "Total                418.90\n"
        "Total                419\n"
        "Cash Tendered        500.00\n"
        "Change                81.00\n"
    )
    res = parse_universal_receipt(text)
    assert res["table_no"] == "12"
    assert res["grand_total"] == 419.0
    assert res["amount_paid"] == 500.0
    assert res["change_returned"] == 81.0


def test_tax_inclusive_mrp_bill():
    text = (
        "RELIANCE SMART\n"
        "MRP inclusive of all taxes\n"
        "Basmati Rice 5kg     450.00\n"
        "Cooking Oil 1L       180.00\n"
        "Sub Total            630.00\n"
        "CGST 2.5%             15.00\n"
        "SGST 2.5%             15.00\n"
        "Grand Total          630.00\n"
    )
    res = parse_universal_receipt(text)
    assert res["tax_inclusive"] is True
    assert res["grand_total"] == 630.0
    assert res["needs_review"] is False


def test_multi_slab_gst_igst_service_charge_discount_and_indian_number():
    text = (
        "CROMA ELECTRONICS\n"
        "Date: 01-Jul-2025\n"
        "Laptop Pro           1,25,000.00\n"
        "Sub Total            1,25,000.00\n"
        "Discount                  -50.00\n"
        "Service Charge            100.00\n"
        "CGST 9%                    50.00\n"
        "SGST 9%                    50.00\n"
        "IGST 18%                  100.00\n"
        "Grand Total          1,25,250.00\n"
    )
    res = parse_universal_receipt(text)
    assert res["date"] == "2025-07-01"
    assert res["subtotal"] == 125000.0
    assert res["discounts"] == 50.0
    assert res["charges"]["service_charge"] == 100.0
    assert len(res["taxes"]) == 3
    assert res["total_tax"] == 200.0
    assert res["grand_total"] == 125250.0
    assert res["needs_review"] is False


def test_wrapped_item_name_and_hindi_telugu_header():
    text = (
        "शिवसागर भोजनालय\n"
        "1st July 25\n"
        "Item  Amount\n"
        "Special Masala Paneer\n"
        "Tikka Platter  240.00\n"
        "Sub Total  240.00\n"
        "Tota1  240.00\n"
    )
    res = parse_universal_receipt(text)
    assert res["date"] == "2025-07-01"
    assert len(res["items"]) == 1
    assert "Special Masala Paneer" in res["items"][0]["name"]
    assert res["grand_total"] == 240.0


def test_stitch_and_prepare_variants_and_correction_learning(client, db_session):
    img1 = Image.new("RGB", (300, 120), (255, 255, 255))
    img2 = Image.new("RGB", (300, 120), (250, 250, 250))
    d1 = ImageDraw.Draw(img1)
    d1.rectangle([20, 20, 100, 60], fill=(0, 0, 200))  # blue stamp
    b1, b2 = io.BytesIO(), io.BytesIO()
    img1.save(b1, format="PNG")
    img2.save(b2, format="PNG")

    stitched = stitch_receipt_images([b1.getvalue(), b2.getvalue()])
    variants = dict(prepare_receipt_variants(stitched))
    assert "gray_enhanced" in variants
    assert "red_channel" in variants
    assert "adaptive_thresh" in variants

    reg = client.post(
        "/register",
        json={"name": "Corr User", "email": "corr@paypilot.in", "phone": "+919876543210", "password": "Password123"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    save_res = client.post(
        "/api/receipts/save",
        headers=headers,
        json={
            "shop_name": "Spice Garden",
            "total_amount": 419.0,
            "tax_amount": 63.90,
            "category": "Food",
            "items": [{"name": "Paneer Tikka", "amount": 150.0}],
            "taxes": [{"type": "CGST", "rate": 9, "amount": 31.95}, {"type": "SGST", "rate": 9, "amount": 31.95}],
            "corrections": [{"field_name": "grand_total", "original_value": "418.9", "corrected_value": "419.0"}],
        },
    )
    assert save_res.status_code == 201
    corrs = db_session.query(ReceiptCorrection).all()
    assert len(corrs) == 1
    assert corrs[0].field_name == "grand_total"


def test_decimal_and_normal_whole_number_preservation():
    # Decimal bill: 1.5kg weight, decimal GST/CGST (31.95) and decimal total (149.75)
    dec_text = (
        "FRESH MART\n"
        "Apples  1.5kg  142.75\n"
        "Sub Total  142.75\n"
        "CGST 2.5%  3.50\n"
        "SGST 2.5%  3.50\n"
        "Grand Total  149.75\n"
    )
    d = parse_universal_receipt(dec_text)
    assert d["items"][0]["qty"] == 1.5
    assert d["items"][0]["unit"] == "kg"
    assert d["items"][0]["amount"] == 142.75
    assert d["grand_total"] == 149.75
    assert isinstance(d["grand_total"], float)

    # Normal whole-number bill: 2 kg, whole GST (18), whole total (419)
    int_text = (
        "NORMAL STORE\n"
        "Rice  2 kg  401\n"
        "Sub Total  401\n"
        "CGST 9  9\n"
        "SGST 9  9\n"
        "Grand Total  419\n"
    )
    w = parse_universal_receipt(int_text)
    assert w["items"][0]["qty"] == 2
    assert type(w["items"][0]["qty"]) is int
    assert w["total_tax"] == 18
    assert type(w["total_tax"]) is int
    assert w["grand_total"] == 419
    assert type(w["grand_total"]) is int

