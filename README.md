# ClearPO

[**Try the live demo ↗**](https://clearpo.onrender.com/) · [User guide](docs/user-guide.md) · [89 test cases](docs/test-cases.md)

ClearPO helps accounts payable teams decide **how much of an invoice can be approved today**. It checks each item against the purchase order, delivery records and amounts already approved.

If a supplier bills for 30 keyboards and only 25 have arrived, ClearPO can approve those 25 and hold the remaining five. Once the warehouse confirms delivery, it rechecks just how much is still owed.

## Try it in two minutes

Open the demo and follow the quick tour to **Choose a sample**. You can also select **Skip tour** at any step and use **Try a sample** on the workspace. No installation or API key is needed.

| Choose | What to look for |
| --- | --- |
| **All items delivered** | Open both receipts to see why 30 laptops qualify for approval. |
| **Partial delivery** | See ₹7,25,000 approved and ₹5,000 held. [Record the final delivery](docs/user-guide.md#1-approve-part-of-an-invoice-and-resolve-the-balance). |
| **Itemised kit** | Enable **Get AI suggestions for this check** first. Two sets cost ₹53,000. See why the reviewer still needs a packing list. |

> **Use fictional invoices only.** The demo uses temporary records and never sends payments or emails. [What gets shared with AI services](docs/user-guide.md#upload-a-test-pdf)

## How it works

1. **Read the invoice.** ClearPO extracts text from PDFs, uses OCR for scans and offers Azure Document Intelligence for difficult layouts.
2. **Check the evidence.** Matching rules verify the supplier, invoice number, items, quantities, prices and taxes. Optional AI suggestions help reviewers interpret unfamiliar wording.
3. **Resolve exceptions.** Reviewers can correct a reading, confirm an item or record a delivery. ClearPO runs the checks again and keeps the earlier decision in the case history.

## Explore the project

[Python application](src/) · [Web interface](web/) · [Sample data and policies](data/) · [Documentation](docs/)

To run locally with Docker, use these commands from the repository root.

```sh
docker build -t clearpo .
docker run --rm -p 127.0.0.1:8774:8774 clearpo
```

Open [localhost:8774](http://localhost:8774). The standard checks work without cloud credentials.
