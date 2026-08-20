"""Turns the recorded runs into a ranking, and refuses to let a prompt win by not compacting.

THE CONFOUND, and it is the whole reason this file is more than a mean. A prompt told to lose
nothing can obey by copying the notes out again. It would score a perfect survival rate and be
useless, because the point of compaction is to make the text SMALLER. Survival on its own ranks
that prompt first.

So every number here carries its compression ratio, and a prompt whose output is not materially
shorter than its input is marked NOT COMPACTION and excluded from the ranking rather than
quietly listed at the top. The threshold is stated as a constant and the excluded prompts are
printed, because an exclusion nobody sees is a result nobody can check.

PAIRING. Within one repeat every prompt sees the same notes and the same seed, so prompts are
compared repeat by repeat rather than as two pools of numbers. With five repeats the honest
summary is the mean difference and how many repeats it held in, not a p-value.

DECODING IS NOT REPRODUCIBLE HERE, and it is worth knowing before reading any number below.
Temperature 0 with a fixed seed is supposed to return the same text every time. On this stack it
does not: four identical calls returned two distinct summaries alternating in a two-cycle, and the
same alternation appears across the recorded repeats. Any comparison of prompts run once each at
temperature 0 is therefore comparing one of two possible answers per prompt, which is why every
figure here is a mean over repeats and carries its spread.
"""

from __future__ import annotations

import statistics

from . import facts as facts_mod
from . import prompts as prompts_mod

# A summary longer than this fraction of its input has not compacted anything worth the name.
# Chosen before the results were read, and deliberately loose: it is meant to catch a prompt that
# reproduced the notes, not to referee close finishes.
COMPACTION_CEILING = 0.60


# The greedy arm is the headline, because it is the one a reader can reproduce exactly. The
# sampled arm is where the spread across repeats means anything at all.
GREEDY = 0.0


def temperature_of(row: dict) -> float:
    return float(row.get("temperature", 0.0))


def rows_for(runs: list, which: str, prompt_key: str, temperature: float = GREEDY) -> list:
    return [r for r in runs if r["set"] == which and r["prompt"] == prompt_key
            and temperature_of(r) == temperature]


def temperatures(runs: list) -> list:
    return sorted({temperature_of(r) for r in runs})


def unknown_prompts(runs: list) -> list:
    """Prompt keys in the data that no declared prompt accounts for.

    `summarise` walks the declared list, so a run recorded under a key nobody declared is silently
    dropped: it never appears in a ranking, an exclusion or a total, and nothing says so. Reported
    here and included in the fingerprint so that stops being possible.
    """
    return sorted({r["prompt"] for r in runs} - set(prompts_mod.BY_KEY))


def summarise(runs: list, which: str, temperature: float = GREEDY) -> list:
    out = []
    for prompt in prompts_mod.PROMPTS:
        rows = rows_for(runs, which, prompt.key, temperature)
        if not rows:
            continue
        survivals = [r["survival"] for r in rows]
        compressions = [r["compression"] for r in rows]
        out.append({
            "prompt": prompt.key,
            "label": prompt.label,
            "tuned": prompt.key in prompts_mod.TUNED,
            "n": len(rows),
            "temperature": temperature,
            # This started as "spread only means something above temperature 0", on the reasoning
            # that greedy decoding returns the same text every time. It does not. Four identical
            # calls, same prompt, same seed, temperature 0, returned two distinct texts
            # ALTERNATING in a two-cycle, and the recorded runs show the same pattern. So the
            # spread is a real measurement at every temperature, and a single run at temperature 0
            # lands on one of two answers depending on the parity of when it was made.
            "spread_is_meaningful": True,
            "survival": statistics.mean(survivals),
            "survival_sd": statistics.pstdev(survivals) if len(survivals) > 1 else 0.0,
            "survival_min": min(survivals),
            "survival_max": max(survivals),
            "corrupted": statistics.mean(r["corrupted"] for r in rows),
            "compression": statistics.mean(compressions),
            "compacted": statistics.mean(compressions) <= COMPACTION_CEILING,
        })
    return out


def ranking(runs: list, which: str, include_tuned: bool = False,
            temperature: float = GREEDY) -> list:
    """Prompts that actually compacted, best survival first.

    Tuned prompts are excluded by default. Their scores are real, but a prompt naming the five
    categories being counted is not competing on the same terms as one that does not, and putting
    it in the same ordered list invites the reader to treat the ranking as if it were.
    """
    rows = [r for r in summarise(runs, which, temperature) if r["compacted"]]
    if not include_tuned:
        rows = [r for r in rows if not r["tuned"]]
    return sorted(rows, key=lambda r: -r["survival"])


def excluded(runs: list, which: str, temperature: float = GREEDY) -> list:
    return [r for r in summarise(runs, which, temperature) if not r["compacted"]]


def paired(runs: list, which: str, challenger: str, reference: str = "baseline",
           temperature: float = GREEDY) -> dict:
    """Compare two prompts repeat by repeat. Same repeat means same seed and same notes."""
    left = {r["repeat"]: r for r in rows_for(runs, which, challenger, temperature)}
    right = {r["repeat"]: r for r in rows_for(runs, which, reference, temperature)}
    shared = sorted(set(left) & set(right))
    if not shared:
        return {"challenger": challenger, "reference": reference, "n": 0}
    diffs = [left[i]["kept"] - right[i]["kept"] for i in shared]
    return {
        "challenger": challenger,
        "reference": reference,
        "n": len(shared),
        "mean_facts": statistics.mean(diffs),
        "won": sum(1 for d in diffs if d > 0),
        "tied": sum(1 for d in diffs if d == 0),
        "lost": sum(1 for d in diffs if d < 0),
        "diffs": diffs,
        # A difference that does not hold in every repeat is not a difference this many repeats
        # can establish. Said plainly rather than dressed as significance.
        "consistent": all(d > 0 for d in diffs) or all(d < 0 for d in diffs),
    }


def by_category(runs: list, which: str, prompt_key: str,
                temperature: float = GREEDY) -> dict:
    rows = rows_for(runs, which, prompt_key, temperature)
    out = {}
    for name in facts_mod.CATEGORIES:
        kept = [r["per_category"][name][facts_mod.KEPT] for r in rows if name in r["per_category"]]
        total = len(facts_mod.by_category(which)[name])
        out[name] = {
            "kept": statistics.mean(kept) if kept else 0.0,
            "total": total,
            "rate": (statistics.mean(kept) / total) if kept and total else 0.0,
        }
    return out


def overfitting(runs: list, temperature: float = GREEDY) -> list:
    """How far each prompt's development standing moves when it meets facts it never saw.

    This is the number the held-out set exists to produce. A prompt that wins on development and
    holds on held-out is a finding. One that wins on development and drops is a measurement of
    how it was written.
    """
    dev = {r["prompt"]: r for r in summarise(runs, facts_mod.DEVELOPMENT, temperature)}
    held = {r["prompt"]: r for r in summarise(runs, facts_mod.HELD_OUT, temperature)}
    dev_order = [r["prompt"] for r in sorted(dev.values(), key=lambda r: -r["survival"])]
    held_order = [r["prompt"] for r in sorted(held.values(), key=lambda r: -r["survival"])]
    out = []
    for key in dev:
        if key not in held:
            continue
        out.append({
            "prompt": key,
            "tuned": key in prompts_mod.TUNED,
            "development": dev[key]["survival"],
            "held_out": held[key]["survival"],
            "drop": dev[key]["survival"] - held[key]["survival"],
            "development_rank": dev_order.index(key) + 1,
            "held_out_rank": held_order.index(key) + 1,
        })
    return sorted(out, key=lambda r: r["held_out_rank"])
