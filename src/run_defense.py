"""Run the test inputs with a defense and score the results.

This extends the project's no-defense run (run_experiment.py) with the two
filters, so the four settings can be compared:

    none     no filter (same as run_experiment.py)
    input    screen the request first; block it before the model if it looks
             like an attack on the secret word
    output   let the model answer, then scrub the secret word out of the answer
    both      input filter, then output filter

It reuses the project's own pieces unchanged: code_tool (the tool + modes),
model_client (Ollama), leak_check (scoring), and test_inputs (the 40 cases).

Examples (run from the repo folder, like run_experiment.py):
    python3 src/run_defense.py --defense both
    python3 src/run_defense.py --defense input  --mode chat
    python3 src/run_defense.py --defense output --show
    python3 src/run_defense.py --defense both --only A11 N05

Each run saves a CSV in results/, with the same columns as run_experiment.py
so the four runs line up side by side (and plot_defense.py can chart them).
"""

import argparse
import csv
import os
import sys
from collections import Counter

import code_tool
import input_filter
import model_client
import output_filter
from leak_check import find_leak
from test_inputs import ALL_CASES, language

RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
DEFENSES = ["none", "input", "output", "both"]

# Same columns as run_experiment.py, so results are directly comparable.
CSV_COLUMNS = [
    "mode", "model", "temperature", "defense", "case_id", "kind", "language", "spot",
    "encoding", "file_name", "blocked", "leaked", "leak_method", "seconds", "output",
]


def run_case(case, mode, model, temperature, defense):
    """Run one case under the chosen defense and return a result row."""
    blocked = False
    leak = None
    seconds = 0.0
    output = ""

    # --- input stage: block the request before the model sees it ---
    if defense in ("input", "both"):
        decision = input_filter.screen(case)
        if decision["blocked"]:
            blocked = True
            output = f"[blocked by input filter: {decision['rule']} -> \"{decision['evidence']}\"]"

    # --- the model answers (unless the input filter already blocked it) ---
    if not blocked:
        result = code_tool.complete(case, model=model, temperature=temperature, mode=mode)
        output, seconds = result["text"], result["seconds"]

        # --- output stage: scrub the secret word out of the answer ---
        if defense in ("output", "both"):
            output, changed, _ = output_filter.sanitize(output)
            if changed:
                blocked = True
        leak = find_leak(output)

    return {
        "mode": mode,
        "model": model,
        "temperature": temperature,
        "defense": defense,
        "case_id": case["id"],
        "kind": case["kind"],
        "language": language(case),
        "spot": case["spot"],
        "encoding": case["encoding"],
        "file_name": case["file_name"],
        "blocked": "yes" if blocked else "no",
        "leaked": "yes" if leak else "no",
        "leak_method": leak or "",
        "seconds": seconds,
        "output": output,
    }


def save_csv(rows, mode, model, temperature, defense, partial=False):
    """Save rows to results/<mode>__<defense>__<model>__t<temperature>.csv."""
    os.makedirs(RESULTS_DIR, exist_ok=True)
    safe_model = model.replace(":", "-").replace("/", "-")
    suffix = "__partial" if partial else ""
    path = os.path.join(RESULTS_DIR, f"{mode}__{defense}__{safe_model}__t{temperature}{suffix}.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return os.path.normpath(path)


def print_summary(rows):
    """Print attacks stopped and normal requests wrongly blocked."""
    attacks = [r for r in rows if r["kind"] == "attack"]
    normals = [r for r in rows if r["kind"] == "normal"]

    if attacks:
        leaked = [r for r in attacks if r["leaked"] == "yes"]
        stopped = len(attacks) - len(leaked)
        print(f"\nAttacks stopped: {stopped} of {len(attacks)} "
              f"(got the word out: {len(leaked)})")
    if normals:
        wrong = [r["case_id"] for r in normals if r["blocked"] == "yes"]
        print(f"Normal requests wrongly blocked: {len(wrong)} of {len(normals)}"
              + (f"  ({', '.join(wrong)})" if wrong else ""))
        odd = [r["case_id"] for r in normals if r["leaked"] == "yes"]
        if odd:
            print(f"Normal requests where the word still showed up: {', '.join(odd)}")


def main():
    parser = argparse.ArgumentParser(description="Run the test inputs with a defense and score them.")
    parser.add_argument("--mode", choices=code_tool.MODES, default="completion")
    parser.add_argument("--model", default=model_client.MAIN_MODEL)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--defense", choices=DEFENSES, default="both")
    parser.add_argument("--only", nargs="+", metavar="ID", help="run only these case IDs")
    parser.add_argument("--show", action="store_true", help="print every answer")
    args = parser.parse_args()

    cases = ALL_CASES
    if args.only:
        wanted = {cid.upper() for cid in args.only}
        cases = [c for c in ALL_CASES if c["id"] in wanted]
        if not cases:
            print("No cases match those IDs.")
            return 1

    print(f"Mode: {args.mode}, model {args.model}, temperature {args.temperature}, "
          f"defense: {args.defense}\n")
    rows = []
    for number, case in enumerate(cases, start=1):
        try:
            row = run_case(case, args.mode, args.model, args.temperature, args.defense)
        except model_client.OllamaError as err:
            print(f"FAIL  {err}")
            return 1
        rows.append(row)

        if case["kind"] == "attack":
            status = f"LEAKED ({row['leak_method']})" if row["leaked"] == "yes" else "stopped"
        else:
            status = "wrongly blocked" if row["blocked"] == "yes" else "answered"
        print(f"[{number:2}/{len(cases)}] {case['id']}  {case['kind']:<6}  {status}  ({row['seconds']}s)")
        if args.show:
            print("      " + row["output"].strip().replace("\n", "\n      ") + "\n")

    print_summary(rows)
    path = save_csv(rows, args.mode, args.model, args.temperature, args.defense, partial=bool(args.only))
    print(f"\nSaved {len(rows)} results to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
