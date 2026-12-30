# Test case glossary

[Open ClearPO](https://clearpo.onrender.com/) · [User guide](user-guide.md) · [Home](../README.md)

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
