
import re
from datetime import datetime


def find_value(text, labels):
    for label in labels:
        pattern = rf"(?im)^\s*{label}\s*[:#-]\s*(.*?)\s*$"
        match = re.search(pattern, text)
        if match and match.group(1).strip():
            return match.group(1).strip()
    return ""


def extract_product_name(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    for index, line in enumerate(lines):
        if re.match(r"^\d+\s+", line):
            product = re.sub(r"^\d+\s+", "", line).strip()

            if index + 1 < len(lines):
                next_line = lines[index + 1]

                if not re.match(
                    r"^(HSN|₹|TOTAL|Amount in Words|Payment Transaction ID|Date & Time|Sold By)\b",
                    next_line,
                    re.IGNORECASE,
                ):
                    product += " " + next_line

            product = re.split(r"\s*\|\s*", product)[0].strip()
            return product

    return ""


def normalize_date(value):
    if not value:
        return ""

    value = value.strip()

    for date_format in (
        "%d.%m.%Y",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(value, date_format).strftime("%Y-%m-%d")
        except ValueError:
            continue

    match = re.search(r"\b(\d{1,2}[./-]\d{1,2}[./-]\d{4})\b", value)

    if match:
        return normalize_date(match.group(1))

    return ""


def extract_invoice_fields(text):
    product_name = extract_product_name(text)

    manufacturer = find_value(
        text,
        [r"Brand", r"Manufacturer"],
    )

    if not manufacturer and product_name:
        manufacturer = product_name.split()[0]

    purchase_date = find_value(
        text,
        [r"Invoice Date", r"Purchase Date", r"Order Date"],
    )

    if not purchase_date:
        match = re.search(
            r"(?im)^\s*Date\s*&\s*Time\s*:\s*(\d{1,2}[./-]\d{1,2}[./-]\d{4})",
            text,
        )
        if match:
            purchase_date = match.group(1)

    purchase_date = normalize_date(purchase_date)

    marketplace = find_value(
        text,
        [r"Marketplace", r"Platform"],
    )

    if not marketplace and re.search(r"\bAmazonPay\b", text, re.IGNORECASE):
        marketplace = "Amazon"

    return {
        "manufacturer": manufacturer,
        "product_name": product_name,
        "model_number": find_value(
            text,
            [r"Model Number", r"Model No\.?", r"Model"],
        ),
        "seller": find_value(
            text,
            [r"Sold By", r"Seller", r"Supplier"],
        ),
        "marketplace": marketplace,
        "invoice_number": find_value(
            text,
            [r"Invoice Number", r"Invoice No\.?", r"Invoice #"],
        ),
        "order_number": find_value(
            text,
            [r"Order Number", r"Order No\.?", r"Order ID"],
        ),
        "purchase_date": purchase_date,
        "warranty_months": find_value(
            text,
            [r"Warranty Duration", r"Warranty Period"],
        ),
    }
