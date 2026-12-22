---
title: Bank statements to checked Excel
description: Upload a bank statement as a PDF, scan or phone photo. LipiParse reads the rows and checks that every balance equals the previous balance plus credits minus debits.
cta: Upload a file
ctaHref: /workspace/
status: First release
---

## What you give it

- **Input.** Digital PDF, scanned PDF, JPG or PNG. Locked PDFs ask for the password once and never store it.
- **Languages.** English, Gujarati and Hindi narrations stay in their own script.

## What you get back

- **Columns.** Date, narration, debit, credit, balance.
- **Check.** The running balance, row by row. The row that does not agree is named, and the cell is ringed.
- **Output.** Excel (.xlsx), CSV or Markdown, from the latest revision.

## Where this stands

Table extraction is in the first release. The balance check comes with the bank statement module.

For the steps, see [how to convert a bank statement to Excel](/how-to/bank-statement-to-excel/).
