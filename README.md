# ClearPO

[**Open ClearPO in your browser →**](https://clearpo.onrender.com/)

ClearPO helps accounts payable teams decide how much of an invoice to approve. It checks the supplier’s invoice against the purchase order (what you ordered) and goods receipts (what arrived). This is called **three-way matching**.

> **Demo only.** Use the built-in samples or fictional invoices. Never upload real supplier, bank or personal details. The workspace is temporary. Approvals update demo records only. ClearPO does not send payments or emails.

[First invoice](#try-your-first-invoice) · [Feature guide](#feature-guide) · [All 89 test cases](#test-case-glossary) · [Upload a PDF](#upload-a-test-pdf)

## Try your first invoice

No installation or API key is needed. Start in a fresh workspace and use one browser tab.

1. Open [ClearPO](https://clearpo.onrender.com/) and select **Try a sample**.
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

## Test case glossary

Open **Test cases**, pick a number and select **Run case**. Use **View input PDF** to inspect the document and **Expected outcome** to check your result. Expand a group below for a one-line explanation of each case.

**Short tour:** Try **02** for partial approval, **13** for a wrong model, **23–24** for tax, **50** for a duplicate, **60** for a scan and **70–71** for mixed tax rates.

The last column shows the expected **first** decision, before you make any corrections. **Review** means evidence is needed. **Blocked** means the file could not be accepted as an invoice. Some cases simulate different buyer policies. Limits and exchange rates are demo examples.

<details>
<summary>01–08 · First checks and missing details</summary>

| Case | What to look for | Expected result |
| --- | --- | --- |
| 01 | 30 laptops match the order and both deliveries after earlier invoices are counted. | Approved ₹15,00,000 |
| 02 | Five keyboards are missing. Record them only after delivery. | ₹7,25,000 cleared, ₹5,000 held |
| 03 | Two orders fit. Confirm PO-104 only with evidence from the buyer. | Review |
| 04 | Two sets have the same price. Check the packing list. | Review |
| 05 | Invoice number missing. Request a corrected invoice. | Review |
| 06 | Invoice date missing. Ask the supplier for the date. | Review |
| 07 | The invoice has no clear total. Request a complete copy. | Review |
| 08 | The required tax amount is missing. Do not assume zero tax. | Review |

</details>

<details>
<summary>09–14 · Suppliers and product identity</summary>

| Case | What to look for | Expected result |
| --- | --- | --- |
| 09 | The supplier uses a recognised alternative name. | Approved ₹50,000 |
| 10 | The supplier name and ID disagree. | Review |
| 11 | The supplier is missing from the approved list. | Review |
| 12 | The order belongs to another supplier. | Review |
| 13 | The price matches but the model differs. Verify it or flag the mismatch. | Review |
| 14 | The product code (SKU) differs from the order. | Review |

</details>

<details>
<summary>15–22 · Prices and rounding</summary>

| Case | What to look for | Expected result |
| --- | --- | --- |
| 15 | The fixed unit price increased by 50 paise. | Review |
| 16 | The contract requires approval for this lower price. | Review |
| 17 | An extra 50 paise of freight is outside the agreement. | Review |
| 18 | A 50-paise difference has no explanation. | Review |
| 19 | The invoice documents a ₹1 upward rounding adjustment. | Approved ₹50,001 |
| 20 | The invoice documents a ₹1 downward rounding adjustment. | Approved ₹49,999 |
| 21 | The rounding adjustment exceeds the ₹1 allowance. | Review |
| 22 | Three lines each round by 40 paise. Check each line separately. | Approved ₹61,001.2 |

</details>

<details>
<summary>23–33 · Tax, payment terms, discounts and freight</summary>

| Case | What to look for | Expected result |
| --- | --- | --- |
| 23 | 18% tax is included in the price. Check the 30-day payment term. | Approved ₹1,18,000 |
| 24 | 18% tax is added separately. The final total matches case 23. | Approved ₹1,18,000 |
| 25 | The invoice uses a tax calculation the system cannot verify. | Review |
| 26 | The tax included in the price conflicts with the figures. | Review |
| 27 | The payment terms differ from the agreement. | Review |
| 28 | The contract allows the lower price. Ask why it is ₹5,000 lower. Nothing extra is due. | Approved ₹85,000 |
| 29 | A documented discount explains the lower price. No follow-up is needed. | Approved ₹85,000 |
| 30 | The contract allows this freight charge. | Approved ₹50,500 |
| 31 | The condition that allows freight has not been met. | Review |
| 32 | The contract allows the price to change with a published index. | Approved ₹50,025 |
| 33 | Evidence for the index change is missing. | Review |

</details>

<details>
<summary>34–46 · Approval limits and bundle matching</summary>

| Case | What to look for | Expected result |
| --- | --- | --- |
| 34 | The invoice is one paisa below the demo approval limit. | Approved ₹49,99,999.99 |
| 35 | The invoice is exactly at the ₹50 lakh limit. | Approved ₹50,00,000 |
| 36 | The invoice is one paisa above the limit. | Review |
| 37 | A single item matches at ₹62,499.99. | Approved ₹62,499.99 |
| 38 | The same matching rule applies at ₹62,500. | Approved ₹62,500 |
| 39 | One paisa above ₹62,500 still qualifies. There is no separate item limit. | Approved ₹62,500.01 |
| 40 | A bundle matches at ₹24,999.99. | Approved ₹24,999.99 |
| 41 | The same bundle rule applies at ₹25,000. | Approved ₹25,000 |
| 42 | One paisa above ₹25,000 still qualifies. There is no separate bundle limit. | Approved ₹25,000.01 |
| 43 | The total matches but the bundle description is unrelated. | Review |
| 44 | The ₹51 lakh invoice exceeds the limit before any partial approval. | Review |
| 45 | The ₹40 lakh invoice gives an explicit match. | Approved ₹40,00,000 |
| 46 | The ₹40 lakh match can be inferred from the available details. | Approved ₹40,00,000 |

</details>

<details>
<summary>47–49 · Delivery evidence and partial approval</summary>

| Case | What to look for | Expected result |
| --- | --- | --- |
| 47 | There is no receipt confirming delivery. | Review |
| 48 | This buyer allows only complete lines. The partly delivered line waits. | ₹50,000 cleared, ₹2,000 held |
| 49 | This buyer requires the full invoice to be ready before approval. | Review |

</details>

<details>
<summary>50–59 · Duplicates and repeat billing</summary>

| Case | What to look for | Expected result |
| --- | --- | --- |
| 50 | Invoice 000-A was already approved. Nothing clears twice. | Rejected |
| 51 | The same invoice number now has a different amount. Check the revision. | Review |
| 52 | Lowercase 000-a is different from 000-A. | Approved ₹50,000 |
| 53 | 0-A has fewer leading zeros than 000-A. | Approved ₹50,000 |
| 54 | 000A has no hyphen. It is a separate ID. | Approved ₹50,000 |
| 55 | The ID has a trailing space. The demo preserves it. | Approved ₹50,000 |
| 56 | Two similar invoices were issued four seconds apart. Confirm with the supplier. | Review |
| 57 | Five seconds apart still triggers a check. | Review |
| 58 | Six seconds apart falls outside the demo time check. | Approved ₹50,000 |
| 59 | The second bill is for 20 units. Only 10 received units remain available. | ₹5,00,000 cleared, ₹5,00,000 held |

</details>

<details>
<summary>60–69 · Scans, incorrect files and invoice number recovery</summary>

| Case | What to look for | Expected result |
| --- | --- | --- |
| 60 | The three-column scan can be read and verified automatically. | Approved ₹3,00,000 |
| 61 | The scan is hard to read. Check the original before confirming. | Review |
| 62 | An added image requires a visual check. | Review |
| 63 | A résumé was uploaded instead of an invoice. | Blocked |
| 64 | A purchase order was uploaded instead of an invoice. | Blocked |
| 65 | A delivery receipt was uploaded instead of an invoice. | Blocked |
| 66 | The document is blank. | Blocked |
| 67 | The document is too unclear to identify. | Blocked |
| 68 | Check Document No on the PDF, then enter REC-001 and recheck. | Review |
| 69 | Verify and enter 000-A. The next check should catch the duplicate. | Review |

</details>

<details>
<summary>70–80 · Mixed tax rates, charges and order checks</summary>

| Case | What to look for | Expected result |
| --- | --- | --- |
| 70 | The laptop has 18% tax and the keyboard 5%. Both amounts match. | Approved ₹60,050 |
| 71 | The tax on a mixed-rate invoice is incorrect. | Review |
| 72 | The currency is unsupported. | Review |
| 73 | The PDF uses different field labels that the reader recognises. | Approved ₹50,000 |
| 74 | Freight is allowed but the amount is wrong. | Review |
| 75 | A rounding note cannot justify a higher unit price. | Review |
| 76 | The same product appears twice. Check the line split. | Review |
| 77 | Separate rounding adjustments at subtotal and final total are documented. | Approved ₹50,002 |
| 78 | The invoice references the wrong purchase order. | Review |
| 79 | The tax summary and contract confirm tax is included in the price. | Approved ₹1,18,000 |
| 80 | A price that is 18% higher is insufficient proof that it includes tax. | Review |

</details>

<details>
<summary>81–89 · Currencies and unfamiliar layouts</summary>

| Case | What to look for | Expected result |
| --- | --- | --- |
| 81 | US$1,000 at a sample ₹85 per dollar equals ₹85,000. | Approved US$1,000 |
| 82 | The same US$1,000 at ₹86 equals ₹86,000. The dollar amount stays the same. | Approved US$1,000 |
| 83 | The invoice and order are both in euros. | Approved €1,000 |
| 84 | The invoice and order are both in pounds sterling. | Approved £1,000 |
| 85 | There is no approved exchange rate for this check. | Review |
| 86 | The contract does not allow this currency conversion. | Review |
| 87 | The contract permits conversion from dollars to rupees. | Approved ₹85,000 |
| 88 | The converted rupee value exceeds the approval limit. | Review |
| 89 | The layout is unfamiliar. Verify the fields against the PDF. | Review |

</details>
