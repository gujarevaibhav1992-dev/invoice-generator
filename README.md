# Bulk Invoice Generator: CSV → PDF → Email

![tests](https://github.com/gujarevaibhav1992-dev/invoice-generator/actions/workflows/tests.yml/badge.svg)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

This tool reads a spreadsheet of billable items, creates a professional PDF invoice for each client, and emails each one with the PDF attached.

> **Business use case:** small agencies and service businesses build invoices one at a time in Word. With this tool, month-end billing is a single command.

![Invoice preview](docs/invoice-preview.png)

## Features
- **Groups line items by client** and gives each invoice a sequential number, such as `INV-202611-001`.
- **Calculates money exactly** with `Decimal`, so there are no floating-point rounding errors on totals or tax.
- **Lets you set** the tax rate, currency, payment terms and number prefix.
- **Produces clean A4 PDFs** with reportlab, including your company details and payment instructions.
- **Is safe by default.** Emails are only built and logged until you pass `--send`.
- **Keeps secrets out of the code.** Settings are read from environment variables or a `.env` file.
- **Is tested** with pytest, and the tests run in GitHub Actions CI.

## Quick start
```bash
git clone https://github.com/gujarevaibhav1992-dev/invoice-generator.git
cd invoice-generator
pip install -r requirements.txt
cp .env.example .env            # add your company + SMTP details
python invoices.py              # dry run: PDFs in ./output, no emails sent
python invoices.py --send       # actually email clients
```
```
INFO INV-202611-001.pdf  Acme Retail Pvt Ltd       INR 23,600.00
INFO INV-202611-002.pdf  Blue Lotus Cafe           INR 12,272.00
INFO INV-202611-003.pdf  Nimbus Logistics          INR 34,810.00
INFO Dry run: 3 emails prepared, none sent (use --send)
```

## Options
| Flag | Default | Meaning |
|---|---|---|
| `--items` | `sample_data/line_items.csv` | client_id, description, quantity, unit_price |
| `--clients` | `sample_data/clients.csv` | client_id, name, email, address |
| `--tax` | `18` | tax % (e.g. GST) |
| `--currency` | `INR` | currency label |
| `--terms` | `14` | days until due |
| `--date` | today | issue date (YYYY-MM-DD) |
| `--send` | off | send emails via SMTP |

For Gmail, create an [App Password](https://support.google.com/accounts/answer/185833) and put it in `SMTP_PASSWORD`.

## Tech
Python · reportlab · smtplib · Decimal · pytest · GitHub Actions

---
**Want your billing, reports or emails automated?** [Contact me](https://github.com/gujarevaibhav1992-dev).
