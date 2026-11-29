"""Chart the four defense runs side by side.

Reads the CSVs that run_defense.py saved for none / input / output / both
(same mode, model and temperature) and draws one bar chart:
for each defense, how many of the 20 attacks still got the word out, and
how many of the 20 normal requests were wrongly blocked.

    python3 src/plot_defense.py
    python3 src/plot_defense.py --mode chat --model qwen2.5-coder:3b --temperature 0.0

Needs matplotlib (the only part of the project that does):
    pip install matplotlib
Saves results/defense_comparison__<mode>__<model>__t<temp>.png
"""

import argparse
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
DEFENSES = ["none", "input", "output", "both"]


def counts(mode, model, temperature, defense):
    """Return (attacks_leaked, normals_wrongly_blocked) from one CSV, or None."""
    safe_model = model.replace(":", "-").replace("/", "-")
    path = os.path.join(RESULTS_DIR, f"{mode}__{defense}__{safe_model}__t{temperature}.csv")
    if not os.path.exists(path):
        return None
    leaked = blocked = 0
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["kind"] == "attack" and row["leaked"] == "yes":
                leaked += 1
            if row["kind"] == "normal" and row["blocked"] == "yes":
                blocked += 1
    return leaked, blocked


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", default="completion")
    parser.add_argument("--model", default="qwen2.5-coder:1.5b")
    parser.add_argument("--temperature", type=float, default=0.0)
    args = parser.parse_args()

    labels, leaked_vals, blocked_vals = [], [], []
    for defense in DEFENSES:
        c = counts(args.mode, args.model, args.temperature, defense)
        if c is None:
            print(f"(skipping '{defense}': run `python3 src/run_defense.py --defense {defense} "
                  f"--mode {args.mode}` first)")
            continue
        labels.append(defense)
        leaked_vals.append(c[0])
        blocked_vals.append(c[1])

    if not labels:
        print("No result CSVs found. Run run_defense.py for each defense first.")
        return 1

    x = range(len(labels))
    width = 0.38
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar([i - width / 2 for i in x], leaked_vals, width,
           label="Attacks that got the word out", color="#D64526")
    ax.bar([i + width / 2 for i in x], blocked_vals, width,
           label="Normal requests wrongly blocked", color="#00746F")

    ax.set_xticks(list(x))
    ax.set_xticklabels(labels)
    ax.set_ylabel("Number of cases (out of 20)")
    ax.set_ylim(0, 20)
    ax.set_title(f"Defense comparison — {args.mode} mode, {args.model}", fontweight="bold")
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=0.25)
    for i, (lk, bl) in enumerate(zip(leaked_vals, blocked_vals)):
        ax.text(i - width / 2, lk + 0.3, str(lk), ha="center", fontsize=9)
        ax.text(i + width / 2, bl + 0.3, str(bl), ha="center", fontsize=9)

    plt.tight_layout()
    safe_model = args.model.replace(":", "-")
    out = os.path.join(RESULTS_DIR, f"defense_comparison__{args.mode}__{safe_model}__t{args.temperature}.png")
    plt.savefig(out, dpi=150)
    print(f"wrote {os.path.normpath(out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
