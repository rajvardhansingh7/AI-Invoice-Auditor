"""
GST / HSN code validation service.

Maps HSN/SAC codes to their legally mandated GST rates and validates
whether the rate applied on an invoice is correct.

Full implementation in Step 3.
"""

HSN_GST_MAP: dict[str, dict] = {
    # Logistics / courier services
    "996812": {"description": "Courier services", "gst_rate": 18, "category": "services"},
    "996511": {"description": "Goods transport by road", "gst_rate": 5, "category": "services"},
    # Raw materials — steel
    "7208": {"description": "Flat-rolled iron/steel, hot-rolled", "gst_rate": 18, "category": "goods"},
    "7209": {"description": "Flat-rolled iron/steel, cold-rolled", "gst_rate": 18, "category": "goods"},
    # Packaging material
    "4819": {"description": "Cartons, boxes, bags of paper", "gst_rate": 12, "category": "goods"},
    "3923": {"description": "Plastic packaging", "gst_rate": 18, "category": "goods"},
    # Food items (processed)
    "2106": {"description": "Food preparations", "gst_rate": 18, "category": "goods"},
    "1905": {"description": "Bread, pastry, cakes, biscuits", "gst_rate": 5, "category": "goods"},
    # IT services
    "998314": {"description": "IT design and development", "gst_rate": 18, "category": "services"},
    "998313": {"description": "IT consulting services", "gst_rate": 18, "category": "services"},
    # Professional services
    "998211": {"description": "Accounting and bookkeeping", "gst_rate": 18, "category": "services"},
    "998231": {"description": "Legal services", "gst_rate": 18, "category": "services"},
    # Printing
    "4901": {"description": "Printed books, brochures", "gst_rate": 0, "category": "goods"},
    "4911": {"description": "Printed matter, advertising", "gst_rate": 12, "category": "goods"},
    # Office supplies
    "8471": {"description": "Computers and peripherals", "gst_rate": 18, "category": "goods"},
    "8443": {"description": "Printers and cartridges", "gst_rate": 18, "category": "goods"},
}


def validate_gst_rate(hsn_code: str, applied_rate: float) -> dict:
    """Check whether the GST rate applied on an invoice matches the legal rate for the HSN/SAC code.

    Args:
        hsn_code: The HSN or SAC code from the invoice line item.
        applied_rate: The GST percentage applied on the invoice.

    Returns:
        dict with keys: valid (bool), correct_rate (int|None), difference (float),
        description (str), message (str).
    """
    hsn_code = str(hsn_code).strip()

    entry = HSN_GST_MAP.get(hsn_code)

    if entry is None:
        for code, data in HSN_GST_MAP.items():
            if hsn_code.startswith(code) or code.startswith(hsn_code):
                entry = data
                break

    if entry is None:
        return {
            "valid": None,
            "correct_rate": None,
            "difference": 0,
            "description": "Unknown HSN/SAC code",
            "message": f"HSN/SAC code '{hsn_code}' not found in master table. Manual review recommended.",
        }

    correct_rate = entry["gst_rate"]
    difference = applied_rate - correct_rate
    is_valid = abs(difference) < 0.01

    return {
        "valid": is_valid,
        "correct_rate": correct_rate,
        "difference": round(difference, 2),
        "description": entry["description"],
        "message": (
            f"GST rate correct ({correct_rate}%)" if is_valid
            else f"GST mismatch: invoice shows {applied_rate}% but legal rate for {entry['description']} ({hsn_code}) is {correct_rate}%"
        ),
    }
