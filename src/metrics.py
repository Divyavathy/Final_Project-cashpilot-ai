"""Step 2: financial metrics. Months are 'YYYY-MM'; all amounts are INR."""
import pandas as pd
from data_prep import DATA, load

T = load()


def _total(table, date_col, start, end, mask=None):
    df = T[table] if mask is None else T[table][mask]
    months = df[date_col].dt.to_period("M")
    keep = (months >= pd.Period(start, "M")) & (months <= pd.Period(end or start, "M"))
    return round(float(df.loc[keep, "amount_inr"].sum()), 2)


def revenue(start, end=None):
    return _total("invoices", "invoice_date", start, end)


def collections(start, end=None):
    return _total("invoice_receipts", "receipt_date", start, end)


def supplier_payments(start, end=None):
    return _total("bill_payments", "payment_date", start, end)


def operating_profit_proxy(start, end=None):
    """Invoiced revenue - supplier bills - operating expenses paid. Not audited profit."""
    opex = T["cash_movements"]["profit_treatment"] == "operating_expense"
    return round(revenue(start, end)
                 - _total("bills", "bill_date", start, end)
                 - _total("cash_movements", "movement_date", start, end, opex), 2)


def _open_items(doc, pay, key, date_col, pay_date, as_of):
    """Unpaid balance of each invoice or bill on the as-of date."""
    as_of = pd.Timestamp(as_of)
    d = T[doc][T[doc][date_col] <= as_of].copy()
    paid = T[pay][T[pay][pay_date] <= as_of].groupby(key)["amount_inr"].sum()
    d["outstanding"] = (d["amount_inr"] - d[key].map(paid).fillna(0)).round(2)
    d["days_overdue"] = (as_of - d["due_date"]).dt.days.clip(lower=0)
    return d[d["outstanding"] > 0]


def receivables(as_of="2026-10-31"):
    d = _open_items("invoices", "invoice_receipts", "invoice_id",
                    "invoice_date", "receipt_date", as_of)
    return d.merge(T["customers"][["customer_id", "customer_name", "region"]],
                   on="customer_id")


def payables(as_of="2026-10-31"):
    d = _open_items("bills", "bill_payments", "bill_id",
                    "bill_date", "payment_date", as_of)
    return d.merge(T["vendors"][["vendor_id", "vendor_name"]], on="vendor_id")


def top_overdue_customers(n=3, as_of="2026-10-31"):
    d = receivables(as_of)
    d = d[d["days_overdue"] > 0]
    return d.groupby("customer_name")["outstanding"].sum().nlargest(n).round(2)


if __name__ == "__main__":
    month = "2026-10"
    print("Revenue          ", revenue(month))
    print("Collections      ", collections(month))
    print("Supplier payments", supplier_payments(month))
    print("Profit proxy     ", operating_profit_proxy(month))
    r, p = receivables(), payables()
    print("Receivables      ", round(r["outstanding"].sum(), 2))
    print("Overdue          ", round(r.loc[r["days_overdue"] > 0, "outstanding"].sum(), 2))
    print("Payables         ", round(p["outstanding"].sum(), 2))
    print(top_overdue_customers().to_string())

    # checks against the supplied reference files
    ref = pd.read_csv(DATA / "monthly_financial_summary.csv")
    bad = [m for m, a, b in zip(ref["month"], ref["invoiced_revenue_inr"],
                                ref["operating_profit_proxy_inr"])
           if abs(revenue(m) - a) > 0.01 or abs(operating_profit_proxy(m) - b) > 0.01]
    aging = pd.read_csv(DATA / "receivables_aging_asof_2026-10-31.csv")
    gap = abs(r["outstanding"].sum() - aging["outstanding_inr"].sum())
    print("Months that disagree:", bad or "none")
    print(f"Receivables gap: {gap:.2f}")
