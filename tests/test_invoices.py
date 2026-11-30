from datetime import date
from decimal import Decimal
from pathlib import Path

import invoices
from invoices import build_email, load_invoices, render_pdf

DATA = Path(__file__).parent.parent / "sample_data"
SELLER = {"name": "Me", "address": "Here", "email": "me@example.com", "payment": "UPI"}


def load():
    return load_invoices(DATA / "line_items.csv", DATA / "clients.csv", date(2026, 11, 1),
                         14, Decimal("18"), "INR", "INV")


def test_groups_items_per_client():
    invs = load()
    assert [i.client_id for i in invs] == ["C001", "C002", "C003"]
    assert invs[0].number == "INV-202611-001"
    assert invs[0].due_date == date(2026, 11, 15)


def test_totals_use_exact_decimal_math():
    acme = load()[0]
    assert acme.subtotal == Decimal("20000")
    assert acme.tax == Decimal("3600.00")
    assert acme.total == Decimal("23600.00")


def test_unknown_client_skipped(tmp_path):
    items = tmp_path / "items.csv"
    items.write_text("client_id,description,quantity,unit_price\nZZZ,x,1,10\nC001,y,1,10\n")
    invs = load_invoices(items, DATA / "clients.csv", date(2026, 1, 1), 7, Decimal("0"), "USD", "A")
    assert len(invs) == 1


def test_pdf_and_email(tmp_path):
    inv = load()[1]
    pdf = render_pdf(inv, SELLER, tmp_path)
    assert pdf.read_bytes().startswith(b"%PDF")
    msg = build_email(inv, pdf, SELLER)
    assert msg["To"] == "owner@bluelotus.example"
    assert [a.get_filename() for a in msg.iter_attachments()] == [pdf.name]


def test_cli_dry_run_never_sends(tmp_path, monkeypatch):
    monkeypatch.setattr(invoices, "send_all", lambda m: (_ for _ in ()).throw(AssertionError("sent!")))
    rc = invoices.main(["--items", str(DATA / "line_items.csv"), "--clients", str(DATA / "clients.csv"),
                        "--out", str(tmp_path), "--date", "2026-11-01"])
    assert rc == 0
    assert len(list(tmp_path.glob("*.pdf"))) == 3
