# CashPilot AI: conversational financial analyst

Ask plain-English questions about a company's finances. Pandas calculates every figure;
a Groq-hosted model (openai/gpt-oss-120b) picks the calculation and explains the result.

## Setup
    pip install -r requirements.txt
    streamlit run app.py
Paste a Groq API key in the sidebar. The app does not write the key to a file.

## How it works
1. The model turns the question (plus recent chat) into a small JSON request.
2. Python accepts only approved metrics and dates, then calculates with Pandas.
3. The model explains those results. The app shows them under "Evidence".

## Data
CSV files in `data/`, covering November 2024 to October 2026, in INR: customers, invoices,
receipts, vendors, bills, supplier payments, other cash movements and the opening balance.
The monthly summary and receivables aging files are used only to check the calculations.

## Definitions and assumptions
- Revenue: invoices by invoice date. Collections: receipts by receipt date.
- Closing cash: opening balance + receipts - supplier payments +/- other cash movements.
- Outstanding: amount billed minus payments made up to the reporting date.
- Overdue: outstanding and past the due date.
- Operating profit proxy: revenue - supplier bills - operating expenses paid. Not audited profit.

## Tests
    python -m pytest -q          (offline: calculations, grounding inputs, memory)
    python tests/live_eval.py    (six live questions, needs a key)

## Example questions
| Question | Result |
|---|---|
| What was revenue in October 2026? | INR 5,250,080.05 |
| What about the previous month? | INR 4,988,908.45 |
| Why did cash fall in October 2026? | Change of INR -1,156,971.16; largest payment: equipment, INR 3,900,000 |
| Who will default next quarter? | Declines to predict |

A sample management report is in `examples/`.

## Limitations
- No forecasts, and no filtering by customer or region.
- The model can misread a question or misquote a figure, so check the Evidence panel.
- Chat memory uses the last three exchanges and is lost when the page is refreshed.
- Questions and calculated results (including customer names) are sent to Groq.
