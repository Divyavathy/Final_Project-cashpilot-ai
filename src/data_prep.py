"""Step 1: load, validate and reconcile the CashPilot CSV files."""
from pathlib import Path
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
# table name -> (ID column, date columns)
TABLES = {
    "customers": ("customer_id", []),
    "invoices": ("invoice_id", ["invoice_date", "due_date"]),
    "invoice_receipts": ("receipt_id", ["receipt_date"]),
    "vendors": ("vendor_id", []),
    "bills": ("bill_id", ["bill_date", "due_date"]),
    "bill_payments": ("payment_id", ["payment_date"]),
    "cash_movements": ("movement_id", ["movement_date"]),
    "opening_balance": (None, ["as_of_date"]),
}
# (child table, parent table, linking column)
LINKS = [("invoices", "customers", "customer_id"),
         ("invoice_receipts", "invoices", "invoice_id"),
         ("bills", "vendors", "vendor_id"),
         ("bill_payments", "bills", "bill_id")]


def load():
    return {name: pd.read_csv(DATA / f"{name}.csv", parse_dates=dates)
            for name, (_, dates) in TABLES.items()}


def validate(t):
    """Return a list of problems; an empty list means all checks passed."""
    problems = []
    for name, (key, _) in TABLES.items():
        df = t[name]
        if df.isna().any().any():
            problems.append(f"{name}: missing values")
        if key and df[key].duplicated().any():
            problems.append(f"{name}: duplicate {key}")
        for col in df.filter(like="amount_inr"):
            if (df[col] <= 0).any():
                problems.append(f"{name}: non-positive {col}")
    for child, parent, key in LINKS:
        n = (~t[child][key].isin(t[parent][key])).sum()
        if n:
            problems.append(f"{child}: {n} rows with unknown {key}")
    for doc, pay, key, doc_date, pay_date in [
            ("invoices", "invoice_receipts", "invoice_id", "invoice_date", "receipt_date"),
            ("bills", "bill_payments", "bill_id", "bill_date", "payment_date")]:
        m = t[pay].merge(t[doc][[key, doc_date]], on=key)
        early = (m[pay_date] < m[doc_date]).sum()
        if early:
            problems.append(f"{pay}: {early} payments dated before the document")
        paid = t[pay].groupby(key)["amount_inr"].sum()
        billed = t[doc].set_index(key)["amount_inr"]
        over = (paid - billed.reindex(paid.index) > 0.01).sum()
        if over:
            problems.append(f"{doc}: {over} overpaid")
    if not set(t["cash_movements"]["direction"]) <= {"IN", "OUT"}:
        problems.append("cash_movements: unknown direction")
    return problems


def monthly_cash(t):
    """Cash roll-forward: receipts - supplier payments + other movements."""
    def by_month(df, date, values):
        return values.groupby(df[date].dt.to_period("M")).sum()

    r, p, c = t["invoice_receipts"], t["bill_payments"], t["cash_movements"]
    signed = c["amount_inr"].where(c["direction"] == "IN", -c["amount_inr"])
    out = pd.DataFrame({
        "collections": by_month(r, "receipt_date", r["amount_inr"]),
        "supplier_payments": by_month(p, "payment_date", p["amount_inr"]),
        "other_net": by_month(c, "movement_date", signed),
    }).fillna(0).sort_index()
    out["net_change"] = out["collections"] - out["supplier_payments"] + out["other_net"]
    opening = t["opening_balance"]["opening_cash_inr"].iloc[0]
    out["closing_cash"] = opening + out["net_change"].cumsum()
    return out.round(2)


if __name__ == "__main__":
    tables = load()
    for name, df in tables.items():
        print(f"{name:18} {len(df):4} rows")
    print("Problems:", validate(tables) or "none")
    mine = monthly_cash(tables)
    print(mine.to_string())
    ref = pd.read_csv(DATA / "monthly_financial_summary.csv")
    ref.index = pd.PeriodIndex(ref["month"], freq="M")
    for a, b in [("collections", "customer_collections_inr"),
                 ("supplier_payments", "supplier_payments_inr"),
                 ("net_change", "net_cash_change_inr"),
                 ("closing_cash", "closing_cash_inr")]:
        gap = (mine[a] - ref[b].reindex(mine.index)).abs()
        print(f"{a}: max gap {gap.max():.2f}, unmatched months {gap.isna().sum()}")
