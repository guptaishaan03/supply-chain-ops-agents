"""Document Intelligence parsing + schema validation (Phase A3).

Pedestal's document variant ingests purchase orders from email, PDF and
EDI and validates each document against a per-customer schema before
anything reaches the ERP. OpsGraph's parsers are deterministic (the
project's stance: extraction that must be exact lives outside the LLM):
a PDF-text layout parser and an EDI-850 segment parser, both producing
the same field dict, which is then checked against the customer's
schema for that document kind.
"""
from __future__ import annotations
import re

_LINE = re.compile(r"(SKU-\d+)\s*x\s*(\d+)\s*@\s*([0-9.]+)", re.IGNORECASE)
_PO = re.compile(r"PO Number:\s*(PO-\d+)", re.IGNORECASE)
_ADDR = re.compile(r"Delivery Address:\s*(.+)", re.IGNORECASE)

def parse_pdf_text(text: str) -> dict:
    fields: dict = {}
    m = _PO.search(text)
    if m: fields["po_number"] = m.group(1).upper()
    lines = [{"sku": s.upper(), "qty": int(q), "price": float(p)}
             for s, q, p in _LINE.findall(text)]
    if lines: fields["lines"] = lines
    m = _ADDR.search(text)
    if m: fields["delivery_address"] = m.group(1).strip()
    return fields

def parse_edi_850(text: str) -> dict:
    fields: dict = {}
    segs = [s for s in text.replace("\n", "").split("~") if s]
    for seg in segs:
        parts = seg.split("*")
        if parts[0] == "BEG" and len(parts) > 3:
            fields["po_number"] = parts[3].upper()
        if parts[0] == "PO1" and len(parts) > 6:
            # PO1*line*qty*uom*price**SK*sku
            sku = parts[7] if len(parts) > 7 and parts[6] == "SK" else None
            if sku:
                fields.setdefault("lines", []).append(
                    {"sku": sku.upper(), "qty": int(parts[2]), "price": float(parts[4])})
    return fields

def parse_document(doc: dict) -> dict:
    if doc["kind"] == "edi_po":
        return parse_edi_850(doc["text"])
    return parse_pdf_text(doc["text"])

def validate_schema(fields: dict, schema: list[str]) -> list[str]:
    """Per-field errors against the customer's schema for this doc kind."""
    return [f"missing required field: {f}" for f in schema if f not in fields]
