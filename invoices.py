"""Bulk invoice generator: CSV line items -> branded PDF invoices -> optional email.

Usage:
    python invoices.py --items sample_data/line_items.csv --clients sample_data/clients.csv
    python invoices.py ... --send          # actually email (default is a safe dry run)

SMTP settings come from environment variables (see .env.example).
"""
from __future__ import annotations

import argparse
import csv
import logging
import os
import smtplib
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from email.message import EmailMessage
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

log = logging.getLogger("invoices")
CENT = Decimal("0.01")
BRAND = colors.HexColor("#1F4E78")


@dataclass
class LineItem:
    description: str
    quantity: Decimal
    unit_price: Decimal

    @property
    def amount(self) -> Decimal:
        return (self.quantity * self.unit_price).quantize(CENT, ROUND_HALF_UP)


@dataclass
class Invoice:
    number: str
    client_id: str
    client_name: str
    client_email: str
    client_address: str
    issue_date: date
    due_date: date
    tax_rate: Decimal
    currency: str
    items: list[LineItem] = field(default_factory=list)

    @property
    def subtotal(self) -> Decimal:
        return sum((i.amount for i in self.items), Decimal("0"))

    @property
    def tax(self) -> Decimal:
        return (self.subtotal * self.tax_rate / 100).quantize(CENT, ROUND_HALF_UP)

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.tax


def money(value: Decimal, currency: str) -> str:
    return f"{currency} {value:,.2f}"


# ---------------------------------------------------------------- loading

def load_invoices(items_csv: Path, clients_csv: Path, issue: date, terms_days: int,
                  tax_rate: Decimal, currency: str, prefix: str) -> list[Invoice]:
    with open(clients_csv, newline="", encoding="utf-8") as f:
        clients = {row["client_id"]: row for row in csv.DictReader(f)}

    grouped: dict[str, list[LineItem]] = defaultdict(list)
    with open(items_csv, newline="", encoding="utf-8") as f:
        for n, row in enumerate(csv.DictReader(f), start=2):
            cid = row["client_id"].strip()
            if cid not in clients:
                log.warning("Line %d: unknown client %r, skipped", n, cid)
                continue
            grouped[cid].append(LineItem(row["description"].strip(),
                                         Decimal(row["quantity"]), Decimal(row["unit_price"])))

    invoices = []
    for seq, (cid, items) in enumerate(sorted(grouped.items()), start=1):
        c = clients[cid]
        invoices.append(Invoice(
            number=f"{prefix}-{issue:%Y%m}-{seq:03d}",
            client_id=cid, client_name=c["name"], client_email=c["email"],
            client_address=c.get("address", ""),
            issue_date=issue, due_date=issue + timedelta(days=terms_days),
            tax_rate=tax_rate, currency=currency, items=items,
        ))
    return invoices


# ---------------------------------------------------------------- PDF

def render_pdf(inv: Invoice, seller: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{inv.number}.pdf"
    styles = getSampleStyleSheet()
    h = ParagraphStyle("h", parent=styles["Title"], textColor=BRAND, alignment=0, fontSize=24)
    small = ParagraphStyle("s", parent=styles["Normal"], fontSize=9, leading=12)

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm,
                            title=f"Invoice {inv.number}", author=seller["name"])
    story = [
        Table([[Paragraph("INVOICE", h),
                Paragraph(f"<b>{seller['name']}</b><br/>{seller['address']}<br/>{seller['email']}", small)]],
              colWidths=[90 * mm, 84 * mm],
              style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]),
        Spacer(1, 8 * mm),
        Table([[Paragraph(f"<b>Bill to</b><br/>{inv.client_name}<br/>{inv.client_address}<br/>{inv.client_email}", small),
                Paragraph(f"<b>Invoice #</b> {inv.number}<br/><b>Issued</b> {inv.issue_date:%d %b %Y}"
                          f"<br/><b>Due</b> {inv.due_date:%d %b %Y}", small)]],
              colWidths=[110 * mm, 64 * mm], style=[("VALIGN", (0, 0), (-1, -1), "TOP")]),
        Spacer(1, 8 * mm),
    ]

    rows = [["Description", "Qty", "Unit price", "Amount"]]
    rows += [[Paragraph(i.description, small), f"{i.quantity:g}",
              money(i.unit_price, inv.currency), money(i.amount, inv.currency)] for i in inv.items]
    n = len(rows)
    rows += [["", "", "Subtotal", money(inv.subtotal, inv.currency)],
             ["", "", f"Tax ({inv.tax_rate:g}%)", money(inv.tax, inv.currency)],
             ["", "", "Total due", money(inv.total, inv.currency)]]
    table = Table(rows, colWidths=[88 * mm, 18 * mm, 34 * mm, 34 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, n - 1), [colors.white, colors.HexColor("#F2F6FA")]),
        ("LINEBELOW", (0, n - 1), (-1, n - 1), 0.5, colors.grey),
        ("FONTNAME", (2, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (2, -1), (-1, -1), 1, BRAND),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [table, Spacer(1, 10 * mm),
              Paragraph(f"<b>Payment details</b><br/>{seller.get('payment', '')}", small),
              Spacer(1, 4 * mm),
              Paragraph("Thank you for your business!", small)]
    doc.build(story)
    return path


# ---------------------------------------------------------------- email

def build_email(inv: Invoice, pdf: Path, seller: dict) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = f"Invoice {inv.number} from {seller['name']}"
    msg["From"] = seller["email"]
    msg["To"] = inv.client_email
    msg.set_content(
        f"Hi {inv.client_name},\n\nPlease find attached invoice {inv.number} for "
        f"{money(inv.total, inv.currency)}, due on {inv.due_date:%d %b %Y}.\n\n"
        f"Thanks,\n{seller['name']}"
    )
    msg.add_attachment(pdf.read_bytes(), maintype="application", subtype="pdf", filename=pdf.name)
    return msg


def send_all(messages: list[EmailMessage]) -> None:
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port) as s:
        s.starttls()
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        for m in messages:
            s.send_message(m)
            log.info("Sent %s to %s", m["Subject"], m["To"])


def load_dotenv(path: Path = Path(".env")) -> None:
    """Tiny .env loader so the project has no extra dependency."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--items", type=Path, default=Path("sample_data/line_items.csv"))
    p.add_argument("--clients", type=Path, default=Path("sample_data/clients.csv"))
    p.add_argument("--out", type=Path, default=Path("output"))
    p.add_argument("--date", type=date.fromisoformat, default=date.today(), help="issue date YYYY-MM-DD")
    p.add_argument("--terms", type=int, default=14, help="payment terms in days")
    p.add_argument("--tax", type=Decimal, default=Decimal("18"), help="tax rate %%")
    p.add_argument("--currency", default="INR")
    p.add_argument("--prefix", default="INV")
    p.add_argument("--send", action="store_true", help="email invoices (otherwise dry run)")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    load_dotenv()

    seller = {
        "name": os.environ.get("SELLER_NAME", "Your Company"),
        "address": os.environ.get("SELLER_ADDRESS", "City, Country"),
        "email": os.environ.get("SELLER_EMAIL", "billing@example.com"),
        "payment": os.environ.get("SELLER_PAYMENT", "Bank transfer / UPI"),
    }
    invoices = load_invoices(args.items, args.clients, args.date, args.terms,
                             args.tax, args.currency, args.prefix)
    messages = []
    for inv in invoices:
        pdf = render_pdf(inv, seller, args.out)
        log.info("%s  %-25s %s", pdf.name, inv.client_name, money(inv.total, inv.currency))
        messages.append(build_email(inv, pdf, seller))

    if args.send:
        send_all(messages)
    else:
        log.info("Dry run: %d emails prepared, none sent (use --send)", len(messages))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
