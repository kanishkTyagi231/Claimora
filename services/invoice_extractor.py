"""Extract invoice text from digital PDFs and, when available, scanned files."""
import os
import re
from io import BytesIO
from pathlib import Path

import pymupdf


def _ocr_image(image):
    try:
        import pytesseract
        from PIL import ImageOps
    except ImportError as error:
        raise RuntimeError("OCR packages are not installed") from error

    if os.environ.get("TESSERACT_CMD"):
        pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]
    try:
        return pytesseract.image_to_string(ImageOps.exif_transpose(image).convert("RGB"), lang="eng")
    except pytesseract.TesseractNotFoundError as error:
        raise RuntimeError("Tesseract OCR is not installed or not on PATH") from error
    except pytesseract.TesseractError as error:
        raise RuntimeError("Tesseract could not read this invoice") from error


def extract_invoice_text(file_path):
    """Returns detected text; never guesses missing invoice or warranty values."""
    file_path = Path(file_path)
    suffix = file_path.suffix.lower()

    if suffix == ".pdf":
        with pymupdf.open(file_path) as pdf:
            text = "\n".join(page.get_text("text") for page in pdf)
            if len(text.strip()) < 40:
                # Image-only PDFs have no selectable text. OCR first 3 pages only
                # to keep local processing practical for a student project.
                from PIL import Image
                ocr_pages = []
                for page in list(pdf)[:3]:
                    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
                    image = Image.open(BytesIO(pixmap.tobytes("png")))
                    ocr_pages.append(_ocr_image(image))
                text = "\n".join(ocr_pages)
    elif suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        from PIL import Image
        with Image.open(file_path) as image:
            text = _ocr_image(image)
    else:
        raise ValueError("Please upload a PDF, PNG, JPG or WebP invoice.")

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 40:
        raise ValueError("Not enough readable text was found")
    return text
