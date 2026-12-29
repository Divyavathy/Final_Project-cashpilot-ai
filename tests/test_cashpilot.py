"""Offline tests: no API key needed. Run with:  python -m pytest -q"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import assistant as a
import metrics as m
from data_prep import DATA, validate

REF = pd.read_csv(DATA / "monthly_financial_summary.csv")


class FakeGroq:
    """Stands in for Groq and records what the program sends to it."""
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []
        self.chat = NS(completions=self)

    def create(self, **kw):
        self.calls.append(kw["messages"])
        return NS(choices=[NS(message=NS(content=self.replies.pop(0)))])


def plan(month):
    return json.dumps({"queries": [{"metric": "revenue", "start": month, "end": month}]})


def test_data_is_valid():
    assert validate(m.T) == []


@pytest.mark.parametrize("row", REF.to_dict("records"), ids=REF["month"].tolist())
def test_monthly_figures(row):
    month = row["month"]
    assert m.revenue(month) == pytest.approx(row["invoiced_revenue_inr"], abs=0.01)
    assert m.operating_profit_proxy(month) == pytest.approx(row["operating_profit_proxy_inr"], abs=0.01)
    assert a.cash(month, month)["closing_cash"] == pytest.approx(row["closing_cash_inr"], abs=0.01)


def test_receivables_match_aging_file():
    aging = pd.read_csv(DATA / "receivables_aging_asof_2026-10-31.csv")
    assert m.receivables()["outstanding"].sum() == pytest.approx(aging["outstanding_inr"].sum(), abs=0.01)


def test_explanation_receives_calculated_figure():
    fake = FakeGroq(plan("2026-10"), "answer")
    a.ask(fake, "Revenue in October 2026?", [])
    assert "5250080.05" in fake.calls[1][-1]["content"]


def test_follow_up_receives_earlier_turn():
    fake = FakeGroq(plan("2026-10"), "answer one", plan("2026-09"), "answer two")
    history = []
    a.ask(fake, "Revenue in October 2026?", history)
    a.ask(fake, "And the previous month?", history)
    assert any("October 2026" in msg["content"] for msg in fake.calls[2][1:-1])


def test_unsupported_question_runs_no_calculation():
    fake = FakeGroq(json.dumps({"queries": [], "clarify": "I can't predict that."}))
    answer, results = a.ask(fake, "Who will default?", [])
    assert results == [] and len(fake.calls) == 1


@pytest.mark.parametrize("query", [{"metric": "revenue", "start": "2027-01"}, {"metric": "delete"}])
def test_bad_query_rejected(query):
    with pytest.raises(ValueError):
        a.run_query(query)
