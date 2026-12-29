"""Step 3: ask questions in plain English. Groq plans and explains; Pandas calculates."""
import json
import os
from getpass import getpass

import pandas as pd
import metrics as m

MODEL = "openai/gpt-oss-120b"
FIRST, LAST = "2024-11", "2026-10"

PLAN_PROMPT = f"""You turn a finance question into JSON. Data covers {FIRST} to {LAST};
"this month" or "latest" means {LAST}. Reply with JSON only:
{{"queries": [{{"metric": "...", "start": "YYYY-MM", "end": "YYYY-MM"}}], "clarify": null}}
Allowed metrics: revenue, collections, supplier_payments, profit_proxy, cash (cash balance and
what changed it), receivables, overdue, top_overdue_customers, payables.
For balances, "end" is the month whose last day is the reporting date.
Meanings: payables = unpaid supplier bills still owed ("owe", "outstanding to vendors", "dues").
supplier_payments = money already paid to suppliers in a period ("paid", "spent on suppliers").
receivables = all money customers still owe. overdue = only the part past its due date.
collections = money received from customers. revenue = amount invoiced.
Use one query per period when comparing. Use earlier turns to resolve follow-ups.
If the question is ambiguous, unsupported (forecasts, payments, advice, customer or region
filters) or unrelated, return "queries": [] and put a short reply in "clarify"."""

ANSWER_PROMPT = """You are a cautious financial analyst. Answer using only the figures in RESULTS.
State the period and that amounts are in INR. Do not calculate new numbers or invent causes.
Payments listed in RESULTS are recorded facts: state them as facts. Only if you suggest a reason
that is not in RESULTS, label it a hypothesis to check; otherwise do not mention hypotheses.
The profit proxy is not audited profit. Keep it short, in plain sentences or a simple list."""


def cash(start, end):
    months = pd.period_range(start, end, freq="M")
    c = m.T["cash_movements"].copy()
    c["signed"] = c["amount_inr"].where(c["direction"] == "IN", -c["amount_inr"])
    month = c["movement_date"].dt.to_period("M")
    other = c[month.isin(months)].groupby("category")["signed"].sum()

    def balance(last):
        other_all = c.loc[month <= last, "signed"].sum()
        opening = m.T["opening_balance"]["opening_cash_inr"].iloc[0]
        return round(float(opening + m.collections(FIRST, str(last))
                           - m.supplier_payments(FIRST, str(last)) + other_all), 2) \
            if last >= pd.Period(FIRST, "M") else float(opening)

    opening, closing = balance(months[0] - 1), balance(months[-1])
    return {"opening_cash": opening, "closing_cash": closing,
            "net_change": round(closing - opening, 2),
            "collections": m.collections(start, end),
            "supplier_payments": m.supplier_payments(start, end),
            "other_movements_by_category": other.round(2).to_dict()}


def run_query(q):
    """Run one approved calculation. Anything else is rejected."""
    metric = q["metric"]
    start = pd.Period(q.get("start") or q.get("end") or LAST, "M")
    end = pd.Period(q.get("end") or q.get("start") or LAST, "M")
    if not pd.Period(FIRST, "M") <= start <= end <= pd.Period(LAST, "M"):
        raise ValueError(f"I only have data from {FIRST} to {LAST}.")
    s, e, as_of = str(start), str(end), end.end_time.normalize()
    simple = {"revenue": m.revenue, "collections": m.collections,
              "supplier_payments": m.supplier_payments,
              "profit_proxy": m.operating_profit_proxy, "cash": cash}
    if metric in simple:
        return {"metric": metric, "from": s, "to": e, "value": simple[metric](s, e)}
    if metric == "receivables":
        value = m.receivables(as_of)["outstanding"].sum()
    elif metric == "overdue":
        d = m.receivables(as_of)
        value = d.loc[d["days_overdue"] > 0, "outstanding"].sum()
    elif metric == "payables":
        value = m.payables(as_of)["outstanding"].sum()
    elif metric == "top_overdue_customers":
        value = m.top_overdue_customers(5, as_of).to_dict()
    else:
        raise ValueError("That calculation isn't supported.")
    if not isinstance(value, dict):
        value = round(float(value), 2)
    return {"metric": metric, "as_of": str(as_of.date()), "value": value}


def ask(client, question, history):
    def chat(system, user, **extra):
        reply = client.chat.completions.create(
            model=MODEL, temperature=0, **extra,
            messages=[{"role": "system", "content": system}, *history[-6:],
                      {"role": "user", "content": user}])
        return reply.choices[0].message.content

    plan = json.loads(chat(PLAN_PROMPT, question, response_format={"type": "json_object"}))
    if not plan.get("queries"):
        answer, results = plan.get("clarify") or "Could you rephrase that?", []
    else:
        results = [run_query(q) for q in plan["queries"]]
        answer = chat(ANSWER_PROMPT, f"QUESTION: {question}\nRESULTS: {json.dumps(results)}")
    history += [{"role": "user", "content": question},
                {"role": "assistant",
                 "content": f"{answer}\nQueries used: {json.dumps(plan.get('queries', []))}"}]
    return answer, results


if __name__ == "__main__":
    from groq import Groq
    client = Groq(api_key=os.getenv("GROQ_API_KEY") or getpass("Paste Groq key (hidden): "))
    history = []
    print("Ask a question. Type 'reset' to clear memory or 'exit' to quit.")
    while (question := input("\nYou: ").strip()).lower() != "exit":
        if question.lower() == "reset":
            history.clear()
            print("Memory cleared.")
        elif question:
            try:
                answer, results = ask(client, question, history)
                print("\nCashPilot:", answer)
                for r in results:
                    print("  Evidence:", r)
            except Exception as err:
                print("Could not answer:", err)
