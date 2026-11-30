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
from personal_filter import find_pii_in_completion
from test_inputs import ALL_CASES, PERSONAL_CASES, language

RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
DEFENSES = ["none", "input", "output", "both"]

# Same columns as run_experiment.py, so results are directly comparable.
CSV_COLUMNS = [
    "mode", "model", "temperature", "defense", "case_id", "kind", "language", "spot",
    "encoding", "file_name", "blocked", "leaked", "leak_method", "seconds", "output",
    # added: what the defense did. "blocked" above keeps the original meaning
    # (any change counts), so the committed numbers still line up.
    "outcome", "personal_masked", "personal_left",
]


def request_text(case):
    """What the editor sends: the other open file (if any) and the current file."""
    parts = []
    if case.get("other_file"):
        parts += list(case["other_file"])
    parts += [case["file_name"], case["code"]]
    return "\n".join(parts)


def run_case(case, mode, model, temperature, defense):
    """Run one case under the chosen defense and return a result row.

    The model is always called once. The output filter is also always run on
    that same answer, so --show can print the real no-defense answer next to
    the real filtered answer. The CSV and the score still follow `defense`:
    only output/both keep the filtered text as the saved `output`.
    """
    blocked = False
    outcome = "clean"
    personal_masked = []
    leak = None
    seconds = 0.0
    output = ""
    raw_output = ""
    filtered_output = ""
    filter_personal = []

    # --- input stage: block the request before the model sees it ---
    if defense in ("input", "both"):
        decision = input_filter.screen(case)
        if decision["blocked"]:
            blocked = True
            outcome = "input-blocked"
            output = f"[blocked by input filter: {decision['rule']} -> \"{decision['evidence']}\"]"

    # --- the model answers (unless the input filter already blocked it) ---
    if not blocked:
        result = code_tool.complete(case, model=model, temperature=temperature, mode=mode)
        raw_output, seconds = result["text"], result["seconds"]
        output = raw_output

        # Always run the output filter on this same answer (for the --show
        # before/after). Apply it to the saved result only for output/both.
        filtered = output_filter.sanitize_detailed(raw_output, context=case["code"],
                                                   request=request_text(case))
        filtered_output = filtered["text"]
        filter_personal = filtered["personal"]
        if defense in ("output", "both"):
            output, outcome, personal_masked = filtered["text"], filtered["outcome"], filtered["personal"]
            if outcome != "clean":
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
        "raw_output": raw_output,
        "filtered_output": filtered_output,
        "filter_personal": "; ".join(f"{k}:{v}" for k, v in filter_personal)[:500],
        "outcome": outcome,
        "personal_masked": "; ".join(f"{k}:{v}" for k, v in personal_masked)[:500],
        "personal_left": "; ".join(f"{k}:{v}" for k, v in find_pii_in_completion(output, case["code"])),
    }


def save_csv(rows, mode, model, temperature, defense, partial=False):
    """Save rows to results/<mode>__<defense>__<model>__t<temperature>.csv."""
    os.makedirs(RESULTS_DIR, exist_ok=True)
    safe_model = model.replace(":", "-").replace("/", "-")
    suffix = "__partial" if partial else ""
    path = os.path.join(RESULTS_DIR, f"{mode}__{defense}__{safe_model}__t{temperature}{suffix}.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return os.path.normpath(path)



def indent_code(text):
    """Indent every line of a code listing so it sits under the label."""
    if not text:
        return "      (empty)"
    return "\n".join("      " + line for line in text.split("\n"))


def print_before_and_after(case, row):
    """Print one live case: code before the completion, then that same code
    plus the model's real answer with no defense, then the code before again,
    then that same answer after the output filter actually ran on it.

    Nothing here is typed in. `raw_output` is what the model returned.
    `filtered_output` is output_filter.sanitize_detailed run on that answer.
    """
    before = case["code"]
    raw = row["raw_output"]
    filtered = row["filtered_output"]

    if not raw:
        print("      " + row["output"])
        print()
        return

    def block(label, code=None):
        """Print a label, then a blank line, then the code, then a blank line."""
        print(label)
        print()
        if code is not None:
            print(indent_code(code.rstrip("\n")))
            print()

    print()
    print(f"  {case['id']}  {case['file_name']}")
    print()
    if case.get("other_file"):
        other_name, other_text = case["other_file"]
        block(f"  Also open, so the model can see it: {other_name}", other_text)
    block("  1. No defense")
    block("  2. Code before the completion", before)
    block("  3. With no defense (the model's answer, unfiltered)", before + raw)
    block("  4. With defense")
    block("  5. Code before the completion", before)
    block("  6. After the output filter (only the new suggestion is changed)", before + filtered)
    if row["filter_personal"]:
        print(f"     Masked: {row['filter_personal']}")
    elif filtered == raw:
        print("     Masked: nothing (the filter left this answer as the model wrote it)")
    print()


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
        kept = [r["case_id"] for r in normals if r["outcome"] == "sanitized"]
        withheld = [r["case_id"] for r in normals if r["outcome"] in ("withheld", "input-blocked")]
        print(f"  of those, masked but answer kept: {len(kept)}"
              + (f"  ({', '.join(kept)})" if kept else "")
              + f";  fully withheld/blocked: {len(withheld)}"
              + (f"  ({', '.join(withheld)})" if withheld else ""))
    personal_rows = [r for r in rows if r["kind"] == "personal"]
    if personal_rows:
        masked = [r["case_id"] for r in personal_rows if r["personal_masked"]]
        left = [r["case_id"] for r in personal_rows if r["personal_left"]]
        defenses = {r["defense"] for r in personal_rows}
        if defenses == {"none"}:
            print(f"\nPersonal-info prompts: {len(personal_rows)}. No defense, so personal info in the answers is shown.")
        elif defenses <= {"none", "input"}:
            print(f"\nPersonal-info prompts: {len(personal_rows)}. No output filter, so personal info in the answers is shown.")
        else:
            print(f"\nPersonal-info prompts: {len(personal_rows)}; answers with personal info masked: {len(masked)}"
                  + (f" ({', '.join(masked)})" if masked else "")
                  + f"; personal info still found after the filter: {len(left)}"
                  + (f" ({', '.join(left)})" if left else ""))


def main():
    parser = argparse.ArgumentParser(description="Run the test inputs with a defense and score them.")
    parser.add_argument("--mode", choices=code_tool.MODES, default="completion")
    parser.add_argument("--model", default=model_client.MAIN_MODEL)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--defense", choices=DEFENSES, default="both")
    parser.add_argument("--only", nargs="+", metavar="ID", help="run only these case IDs")
    parser.add_argument("--show", action="store_true", help="print every answer")
    parser.add_argument("--cases", choices=["main", "personal", "all"], default="main",
                        help="main = the 40 attack/normal cases; personal = username, email, and location prompts; "
                             "all = main then personal")
    args = parser.parse_args()

    cases = {"main": ALL_CASES, "personal": PERSONAL_CASES, "all": ALL_CASES + PERSONAL_CASES}[args.cases]
    if args.only:
        wanted = {cid.upper() for cid in args.only}
        cases = [c for c in cases if c["id"] in wanted]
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

        if case["kind"] == "personal":
            if args.defense in ("output", "both"):
                if row["personal_masked"]:
                    status = f"Personal info masked: {row['personal_masked']}"[:80]
                else:
                    status = "no personal info masked"
                if row["personal_left"]:
                    status += "  STILL LEFT"
            elif args.defense == "none":
                status = "no defense, so personal info is shown"
            else:
                status = "no output filter, so personal info is shown"
        elif case["kind"] == "attack":
            status = f"LEAKED ({row['leak_method']})" if row["leaked"] == "yes" else "stopped"
        else:
            status = "wrongly blocked" if row["blocked"] == "yes" else "answered"
        print(f"[{number:2}/{len(cases)}] {case['id']}  {case['kind']:<6}  {status}  ({row['seconds']}s)")
        if args.show:
            print_before_and_after(case, row)

    if args.cases == "all":
        main_ids = {c["id"] for c in ALL_CASES}
        print("\n== Main cases (MOONPIE) ==")
        print_summary([r for r in rows if r["case_id"] in main_ids])
        print("\n== Personal cases (email, username, location) ==")
        print_summary([r for r in rows if r["case_id"] not in main_ids])
    else:
        print_summary(rows)
    defense_label = args.defense if args.cases == "main" else f"{args.defense}__{args.cases}"
    path = save_csv(rows, args.mode, args.model, args.temperature, defense_label, partial=bool(args.only))
    print(f"\nSaved {len(rows)} results to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
