# ClearPO user guide

[Open ClearPO](https://clearpo.onrender.com/) · [Browse all 89 test cases](test-cases.md) · [Home](../README.md)

Use the built-in samples or fictional invoices. Never upload real supplier, bank or personal details. The workspace is temporary. Approvals update demo records only. ClearPO does not send payments or emails.

## Try your first invoice

No installation or API key is needed. Start in a fresh workspace and use one browser tab.

On your first visit, a short tour highlights the sample invoices, PDF uploads, procurement records and test cases. Use **Back** or **Next** to move between steps. **Skip tour** or Escape closes it at any step. ClearPO remembers your choice in this browser. Select **Take a quick tour** on the workspace to replay it.

1. Open [ClearPO](https://clearpo.onrender.com/). Select **Choose a sample** at the end of the tour or **Try a sample** on the workspace.
2. Choose **All items delivered**. The check starts automatically.
3. Look for **Invoice approved** and **₹15,00,000** cleared.
4. Open **PO-101** to check the order, then open **GRN-101-1** and **GRN-101-2** to verify the deliveries. GRN means *goods receipt note*.
5. Open **View PDF and invoice details** to check what ClearPO read against the original invoice.

**Why did 30 laptops clear?** The company ordered 100 laptops at ₹50,000 each. The two receipts show 40 and 30 delivered. Earlier invoices had already used 40 of those 70, leaving 30 available. This invoice bills exactly 30.

The results table shows the quantities at the time of the check. After approval, the live order shows **0** available to bill because this invoice used the remaining 30.

## Try two more scenarios

Use **＋ Upload PDF** from a result to reach the sample list again. Run each sample once in the same workspace.

### 1. Approve part of an invoice and resolve the balance

Choose **Partial delivery**. The supplier billed ₹7,30,000. Only 25 of the 30 keyboards have a receipt. ClearPO approves ₹7,25,000 and holds ₹5,000 for the five remaining keyboards. Open **GRN-102-1** to check the quantities.

To simulate the last five keyboards arriving in this demo:

1. Find **Confirm a delivery** and enter **5** under **Newly received**.
2. Tick **I verified this delivery** and select **Record & recheck**.
3. Check that only **₹5,000** was newly approved. The full **₹7,30,000** is now cleared and **₹0** remains on hold.

If the warehouse already recorded the delivery, select **Recheck existing receipts** instead. This checks for updates without creating another receipt. If nothing has changed, the hold stays in place.

### 2. Review an AI suggestion

1. Select **＋ Upload PDF** and tick **Get AI suggestions for this check** before choosing **Itemised kit**.
2. Select **Check kit contents**. In the purple **AI match suggestions** card, look for the invoice wording on the left and the proposed items on the right.
3. Check both options. A laptop, keyboard and mouse fit the wording, but two different sets cost **₹53,000**. The price alone cannot tell you which models arrived.
4. Leave the invoice on hold unless you have a packing list or supplier confirmation identifying every component. With that evidence, select the matching set, record the reference and confirm the check.

An AI suggestion cannot approve an invoice. If the model is unavailable or finds no reliable match, use the order and supplier evidence to review the options manually.

## Feature guide

The other five samples let you explore different kinds of uncertainty. Select **Get AI suggestions for this check** before picking a sample if you want help interpreting its wording.

| Sample | What to try |
| --- | --- |
| **Missing order number** | Open both possible orders. Confirm one only when the buyer can identify it. |
| **Unclear bundle** | Check why the price alone cannot identify the kit. Ask for a component list. |
| **Missing invoice number** | Inspect the PDF. Request a corrected copy if the number is absent. |
| **Different product wording** | Check whether the product description and model refer to the ordered item. |
| **Unusual invoice label** | Look for “Billing Ref” and verify the suggested field against the PDF. |

### Tools for reviewers

- **Procurement** lets you inspect the approved supplier list, purchase orders and delivery records. Open a linked record from a result to verify a price, model or quantity.
- **Check and correct invoice details** lets you fix misread fields and add or remove item rows. Check the PDF before selecting **Save correction & recheck**.
- **Product verification** lets you record evidence for a match. If the products differ, choose **Record mismatch & escalate** when offered. The invoice stays on hold for Procurement.
- **Review a corrected supplier invoice** shows what changed in a replacement PDF. Check the changes before **Save & recheck**. Both versions are kept in the temporary workspace.
- **Manage case** lets you update the owner, status, priority and notes. **Invoice history** lets you search by invoice, supplier or order, filter by status and revisit earlier decisions.

Available actions depend on the issue. Use **Test cases** for tax, freight, discounts, payment terms, currency conversion, rounding and duplicate checks.

## Read a decision

| Result | What to do |
| --- | --- |
| **Invoice approved** | Check the approved amount and supporting records. No further review is needed. |
| **Partially approved** | Check which items or units are on hold. Resolve only the outstanding amount. |
| **Review required** | Read the reason and follow the suggested action. If a field was misread, open **Check and correct invoice details** when available. Only enter values you can verify on the PDF. |
| **Duplicate rejected** | Open the earlier result in **Invoice history**. The same invoice cannot be approved twice. |
| **Invoice rejected** | Read the reason and check the source document before trying again. |

Return to **Workspace → Needs attention** to resume an open case. Under **Manage case**, use **Draft request** to prepare a message, edit it and select **Save case update** to keep it with the case. No message is sent.

## Upload a test PDF

Select **Upload a PDF** or **＋ Upload PDF**, choose an unlocked PDF of **up to 4 MB and 5 pages**, then select **Check invoice**. ClearPO reads digital text directly and uses optical character recognition (OCR) for scans.

The demo already contains sample suppliers, orders and receipts. Open **Procurement** to inspect them before making a fictional invoice. A perfectly readable PDF can still need review if it references an unknown supplier or order.

| Optional feature | What it shares |
| --- | --- |
| **Get AI suggestions for this check** | Groq receives unclear field labels or item descriptions and possible matches for eligible reviews. |
| **Check with Azure if needed** | If details are unclear, Microsoft receives the full PDF for extraction. This option supports up to two pages. |

Both options depend on service availability. You can run the standard check without either one.

## Repeat a test or start over

- **Want to replay a scenario?** Open **Test cases**, choose a case and select **Run case**. Each test starts with fresh records and replaces the previous test. Select **Return to workspace** to go back to your main invoices.
- **Seeing a duplicate or different balance?** The main workspace remembers earlier approvals. Check **Invoice history** before running the same sample again.
- **Workspace expired?** Select **Start new workspace**. Temporary history can disappear after an hour of inactivity or a server restart.
- **Scan unclear?** Check the original PDF. If the invoice itself is missing information, ask for a corrected copy rather than guessing a value.
