"""
Image preparation, multi-photo stitching, and layout-aware OCR for universal receipt scanning.
Supports Tesseract (--oem 1, --psm 6/4, word bounding boxes) and EasyOCR with OpenCV preprocessing.
"""

from __future__ import annotations

import io
from functools import lru_cache
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps


def stitch_receipt_images(image_bytes_list: list[bytes]) -> bytes:
    """Vertically stitch multiple receipt photos (long bills) into one upright image."""
    if not image_bytes_list:
        raise ValueError("No images provided")
    if len(image_bytes_list) == 1:
        return image_bytes_list[0]

    pil_imgs: list[Image.Image] = []
    max_w = 0
    for raw in image_bytes_list:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
        pil_imgs.append(im)
        max_w = max(max_w, im.width)

    resized: list[Image.Image] = []
    total_h = 0
    for im in pil_imgs:
        if im.width != max_w:
            new_h = max(1, int(im.height * (max_w / im.width)))
            im = im.resize((max_w, new_h), Image.Resampling.LANCZOS)
        resized.append(im)
        total_h += im.height

    canvas = Image.new("RGB", (max_w, total_h), (255, 255, 255))
    y_off = 0
    for im in resized:
        canvas.paste(im, (0, y_off))
        y_off += im.height

    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()


def _auto_crop_receipt(rgb: np.ndarray) -> np.ndarray:
    """Crop to receipt rectangle if a clear bright/paper contour sits on a darker background."""
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    _, thresh = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return rgb
    largest = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(largest)
    img_area = float(h * w)
    # Only crop if contour covers 20%..92% of image (avoids cropping into a single word or full-bleed)
    if 0.20 * img_area <= area <= 0.92 * img_area:
        x, y, cw, ch = cv2.boundingRect(largest)
        pad = 12
        x0 = max(0, x - pad)
        y0 = max(0, y - pad)
        x1 = min(w, x + cw + pad)
        y1 = min(h, y + ch + pad)
        return rgb[y0:y1, x0:x1]
    return rgb


def _deskew_gray(gray: np.ndarray) -> np.ndarray:
    """Deskew receipt image using minimum-area bounding rectangle of dark text pixels."""
    inv = cv2.bitwise_not(gray)
    _, bw = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(bw > 0))
    if len(coords) < 200:
        return gray
    rect = cv2.minAreaRect(coords)
    angle = rect[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle
    if abs(angle) < 1.5 or abs(angle) > 10.0:
        return gray
    h, w = gray.shape[:2]
    mat = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
    return cv2.warpAffine(
        gray, mat, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )


def prepare_receipt_variants(image_bytes: bytes) -> list[tuple[str, np.ndarray]]:
    """
    Prepare multiple clean RGB variants for OCR:
      1. gray_enhanced (upscaled, deskewed, denoised, CLAHE contrast)
      2. red_channel (suppresses blue/purple stamps)
      3. adaptive_thresh (handles heavy shadows/uneven lighting)
    """
    pil_img = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))).convert("RGB")
    rgb = np.array(pil_img)
    rgb = _auto_crop_receipt(rgb)

    h, w = rgb.shape[:2]
    if w < 1400:
        scale = min(2.5, 1400.0 / max(w, 1))
        rgb = cv2.resize(
            rgb, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC
        )

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    gray = _deskew_gray(gray)
    denoised = cv2.fastNlMeansDenoising(gray, None, h=4, templateWindowSize=7, searchWindowSize=21)
    clahe = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)

    # Red channel suppresses blue/purple ink stamps
    red_ch = rgb[:, :, 0]
    red_ch = _deskew_gray(red_ch)
    red_enh = clahe.apply(red_ch)

    adaptive = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 12
    )

    return [
        ("clean_rgb", rgb),
        ("gray_enhanced", cv2.cvtColor(enhanced, cv2.COLOR_GRAY2RGB)),
        ("red_channel", cv2.cvtColor(red_enh, cv2.COLOR_GRAY2RGB)),
        ("adaptive_thresh", cv2.cvtColor(adaptive, cv2.COLOR_GRAY2RGB)),
    ]


def group_words_into_lines(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group word/box dicts {text, x0, x1, y, h, conf} into visual lines sorted top-to-bottom, left-to-right."""
    clean = [w for w in words if str(w.get("text", "")).strip()]
    if not clean:
        return []
    clean.sort(key=lambda w: w["y"])
    rows: list[list[dict[str, Any]]] = []
    for w in clean:
        if not rows:
            rows.append([w])
            continue
        last_y = sum(x["y"] for x in rows[-1]) / len(rows[-1])
        tol = max(12.0, rows[-1][0].get("h", 20.0) * 0.6)
        if abs(w["y"] - last_y) <= tol:
            rows[-1].append(w)
        else:
            rows.append([w])

    lines: list[dict[str, Any]] = []
    for row in rows:
        row.sort(key=lambda w: w["x0"])
        lines.append({
            "text": "  ".join(str(w["text"]).strip() for w in row),
            "words": row,
        })
    return lines


@lru_cache(maxsize=1)
def _get_easyocr_reader():
    import easyocr

    return easyocr.Reader(["en"], gpu=False, verbose=False)


def _try_tesseract_ocr(rgb: np.ndarray) -> list[dict[str, Any]] | None:
    try:
        import pytesseract

        pytesseract.get_tesseract_version()
        langs_avail = set(pytesseract.get_languages(config=""))
        lang_parts = [l for l in ("eng", "hin", "tel") if l in langs_avail]
        lang = "+".join(lang_parts) if lang_parts else "eng"

        best_words: list[dict[str, Any]] = []
        for psm in (6, 4):
            cfg = f"--oem 1 --psm {psm} -c preserve_interword_spaces=1"
            data = pytesseract.image_to_data(
                rgb, lang=lang, config=cfg, output_type=pytesseract.Output.DICT
            )
            words = []
            for i, txt in enumerate(data.get("text", [])):
                s = str(txt).strip()
                if not s:
                    continue
                conf = float(data["conf"][i]) if str(data["conf"][i]) != "-1" else 60.0
                x0 = float(data["left"][i])
                y0 = float(data["top"][i])
                w = float(data["width"][i])
                h = float(data["height"][i])
                words.append({
                    "text": s,
                    "x0": x0,
                    "x1": x0 + w,
                    "y": y0 + h / 2.0,
                    "h": max(10.0, h),
                    "conf": max(0.0, min(1.0, conf / 100.0)),
                })
            if len(words) > len(best_words):
                best_words = words
        return best_words if best_words else None
    except Exception:
        return None


def _run_easyocr(rgb: np.ndarray) -> list[dict[str, Any]]:
    reader = _get_easyocr_reader()
    results = reader.readtext(rgb, detail=1, paragraph=False)
    words: list[dict[str, Any]] = []
    for bbox, text, conf in results:
        s = str(text).strip()
        if not s:
            continue
        xs = [float(pt[0]) for pt in bbox]
        ys = [float(pt[1]) for pt in bbox]
        words.append({
            "text": s,
            "x0": min(xs),
            "x1": max(xs),
            "y": (min(ys) + max(ys)) / 2.0,
            "h": max(10.0, max(ys) - min(ys)),
            "conf": float(conf),
        })
    return words


def _score_ocr_words(words: list[dict[str, Any]]) -> float:
    if not words:
        return 0.0
    avg_conf = sum(w.get("conf", 0.5) for w in words) / len(words)
    return avg_conf * len(words)


def run_ocr_with_layout(image_bytes: bytes) -> dict[str, Any]:
    """Run image preparation + Tesseract/EasyOCR layout extraction, picking highest-confidence variant."""
    variants = prepare_receipt_variants(image_bytes)
    best_lines: list[dict[str, Any]] = []
    best_score = -1.0
    best_engine = "none"
    best_variant = "clean_rgb"

    for v_name, rgb in variants[:2]:  # clean_rgb + gray_enhanced
        t_words = _try_tesseract_ocr(rgb)
        if t_words:
            sc = _score_ocr_words(t_words)
            if sc > best_score:
                best_score = sc
                best_lines = group_words_into_lines(t_words)
                best_engine = "tesseract"
                best_variant = v_name
            continue

        e_words = _run_easyocr(rgb)
        sc = _score_ocr_words(e_words)
        if sc > best_score:
            best_score = sc
            best_lines = group_words_into_lines(e_words)
            best_engine = "easyocr"
            best_variant = v_name

    raw_text = "\n".join(ln["text"] for ln in best_lines)
    return {
        "raw_text": raw_text,
        "lines": best_lines,
        "engine": best_engine,
        "variant": best_variant,
    }

