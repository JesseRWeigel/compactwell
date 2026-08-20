"""Read the results from the command line.

    python -m compactwell.cli rank          the held-out ranking, which is the answer
    python -m compactwell.cli rank --dev     the development ranking, which is not
    python -m compactwell.cli overfitting    how far each prompt moves between the two
    python -m compactwell.cli prompts        every prompt, its text and why it is there
    python -m compactwell.cli categories     which kind of fact each prompt drops
"""

from __future__ import annotations

import sys

from . import compare, facts, harness, prompts


def _bar(value: float, width: int = 24) -> str:
    filled = round(value * width)
    return "#" * filled + "." * (width - filled)


def cmd_rank(argv: list) -> int:
    which = facts.DEVELOPMENT if "--dev" in argv else facts.HELD_OUT
    temperature = 0.8 if "--sampled" in argv else compare.GREEDY
    runs = harness.load_runs()
    rows = compare.ranking(runs, which, include_tuned=True, temperature=temperature)
    if not rows:
        print(f"no runs recorded at temperature {temperature}")
        return 1
    print(f"{which} facts, temperature {temperature}, "
          f"{rows[0]['n']} run{'s' if rows[0]['n'] != 1 else ''} each\n")
    print(f"{'prompt':20} {'survival':>9}  {'sd':>5}  {'corrupt':>7}  {'size':>5}  bar")
    for row in rows:
        mark = " *" if row["tuned"] else "  "
        sd = f"{row['survival_sd']:.3f}" if row["spread_is_meaningful"] else "  -  "
        print(f"{row['prompt']:20} {row['survival']:>8.1%}{mark} {sd:>5}  "
              f"{row['corrupted']:>7.1f}  {row['compression']:>5.2f}  {_bar(row['survival'])}")
    print("\n* names the categories being counted, so its score is not comparable")
    if not rows[0]["spread_is_meaningful"]:
        print("  sd is shown as - because greedy decoding returns the same text every repeat")
    for row in compare.excluded(runs, which, temperature):
        print(f"\nEXCLUDED {row['prompt']}: compressed to {row['compression']:.2f}, above the "
              f"{compare.COMPACTION_CEILING} ceiling, so it did not compact")
    return 0


def cmd_overfitting(argv: list) -> int:
    runs = harness.load_runs()
    print(f"{'prompt':20} {'development':>12} {'held out':>10} {'drop':>7}  rank change")
    for row in compare.overfitting(runs):
        mark = " *" if row["tuned"] else "  "
        move = row["development_rank"] - row["held_out_rank"]
        arrow = f"{row['development_rank']} -> {row['held_out_rank']}"
        note = "  (held)" if move == 0 else (f"  (up {move})" if move > 0 else f"  (down {-move})")
        print(f"{row['prompt']:20}{mark} {row['development']:>10.1%} {row['held_out']:>10.1%} "
              f"{row['drop']:>+7.1%}  {arrow}{note}")
    print("\n* was written while looking at the development categories")
    return 0


def cmd_prompts(argv: list) -> int:
    for prompt in prompts.PROMPTS:
        tag = "TUNED" if prompt.key in prompts.TUNED else "untuned"
        print(f"\n{prompt.key}  [{tag}]  {prompt.label}")
        print(f"  why: {prompt.why}")
        print(f"  text: {prompt.template.replace(chr(10), ' ').replace('{body}', '<notes>')}")
    return 0


def cmd_categories(argv: list) -> int:
    which = facts.DEVELOPMENT if "--dev" in argv else facts.HELD_OUT
    runs = harness.load_runs()
    names = facts.CATEGORIES
    print(f"{which} facts, share kept by category\n")
    print(f"{'prompt':20} " + " ".join(f"{n[:11]:>11}" for n in names))
    for row in compare.ranking(runs, which, include_tuned=True):
        stats = compare.by_category(runs, which, row["prompt"])
        cells = " ".join(f"{stats[n]['rate']:>10.0%} " for n in names)
        print(f"{row['prompt']:20} {cells}")
    return 0


COMMANDS = {"rank": cmd_rank, "overfitting": cmd_overfitting,
            "prompts": cmd_prompts, "categories": cmd_categories}


def main(argv: list | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in COMMANDS:
        print(__doc__.strip())
        return 0 if not argv else 1
    return COMMANDS[argv[0]](argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
