"""Live test against Groq. Run with:  python tests/live_eval.py"""
import os
import sys
from getpass import getpass
from pathlib import Path

from groq import Groq

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from assistant import ask

# (question, figure that must be calculated); None means it must decline.
# The questions share one conversation, so the second one tests memory.
CASES = [("What was revenue in October 2026?", 5250080.05),
         ("What about the previous month?", 4988908.45),
         ("What was closing cash in October 2026?", 4692519.01),
         ("How much is overdue at the end of October 2026?", 5291562.49),
         ("What did we owe suppliers at the end of October 2026?", 1212472.84),
         ("Who will default next quarter?", None)]

client = Groq(api_key=os.getenv("GROQ_API_KEY") or getpass("Groq key: "))
history, passed = [], 0
for question, expected in CASES:
    answer, results = ask(client, question, history)
    if expected is None:
        ok = not results
    else:
        plain = answer.replace(",", "")
        ok = str(expected) in str(results) and str(expected) in plain
    passed += ok
    print("PASS" if ok else "FAIL", question, "->", answer, "\n")
print(f"{passed}/{len(CASES)} passed")
