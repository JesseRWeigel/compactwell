"""The fingerprint: every published number, as measurements rather than verdicts.

Model calls are not reproducible, so the fingerprint is NOT taken over fresh inference. It is
taken over the analysis applied to the RECORDED runs committed in data/runs/. That makes it exact
and makes the sabotage suite meaningful: an edit to the grader, the fact sets or the comparison
moves this fingerprint, and an edit that moves nothing was not testing anything.

Measurements, not verdicts. "explicit ranks first" is a verdict, and a sabotage that changes which
prompt wins would leave it unchanged whenever the winner happens to survive. The survival rate of
every prompt on every set is a measurement, and any real change moves it.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from compactwell import compare, facts, harness, prompts


def measurements() -> dict:
    runs = harness.load_runs()
    if not runs:
        raise SystemExit("no recorded runs in data/runs/, so there is nothing to measure")
    out: dict = {"rows": len(runs), "sets": {}, "grader": {}}

    out["temperatures"] = compare.temperatures(runs)
    for which in (facts.DEVELOPMENT, facts.HELD_OUT):
        block: dict = {"prompts": {}}
        for temperature in compare.temperatures(runs):
          for row in compare.summarise(runs, which, temperature):
            block["prompts"][f"{row['prompt']}@{temperature}"] = {
                "survival": round(row["survival"], 6),
                "survival_sd": round(row["survival_sd"], 6),
                "survival_min": round(row["survival_min"], 6),
                "survival_max": round(row["survival_max"], 6),
                "corrupted": round(row["corrupted"], 6),
                "compression": round(row["compression"], 6),
                "compacted": row["compacted"],
                "n": row["n"],
                "temperature": temperature,
                "categories": {
                    name: round(stat["rate"], 6)
                    for name, stat in compare.by_category(runs, which, row["prompt"],
                                                          temperature).items()
                },
            }
        block["paired_against_baseline"] = {
            f"{prompt.key}@{temperature}": {
                k: v for k, v in compare.paired(runs, which, prompt.key,
                                                temperature=temperature).items()
                if k != "reference"}
            for temperature in compare.temperatures(runs)
            for prompt in prompts.PROMPTS if prompt.key != "baseline"
        }
        block["ranking"] = {
            str(temperature): {
                "untuned": [r["prompt"] for r in compare.ranking(runs, which,
                                                                 temperature=temperature)],
                "all": [r["prompt"] for r in compare.ranking(runs, which, include_tuned=True,
                                                             temperature=temperature)],
                "excluded": [r["prompt"] for r in compare.excluded(runs, which, temperature)],
            }
            for temperature in compare.temperatures(runs)
        }
        out["sets"][which] = block

    out["overfitting"] = compare.overfitting(runs)

    # The grader is part of the measurement, so its behaviour is fingerprinted too. Without this a
    # sabotage could loosen the matcher on facts no recorded summary happens to contain and move
    # nothing at all.
    for which in (facts.DEVELOPMENT, facts.HELD_OUT):
        probe = " ".join(f.statement for f in facts.SETS[which])
        out["grader"][which] = {
            "facts": len(facts.SETS[which]),
            "self_grade": sorted(set(facts.grade(probe, which).values())),
            "normalise_probe": facts.normalise("A **47**-megawatt unit — see `notes`."),
            "markers": sum(len(f.wrong) for f in facts.SETS[which]),
            "keys": sum(len(f.key.split("|")) for f in facts.SETS[which]),
        }
    out["prompts"] = {p.key: {"tuned": p.key in prompts.TUNED,
                              "chars": len(p.template),
                              "digest": hashlib.sha256(p.template.encode()).hexdigest()[:16]}
                      for p in prompts.PROMPTS}

    # The notes the prompts are given, and the statements the facts assert, are inputs to every
    # number above. Neither reached this fingerprint until now, so burying the facts differently
    # or letting the padding assert one of them moved nothing at all and could not be caught by
    # a rule about the output changing.
    out["inputs"] = {}
    for which in (facts.DEVELOPMENT, facts.HELD_OUT):
        notes = harness.build_notes(which)
        out["inputs"][which] = {
            "notes_chars": len(notes),
            "notes_lines": len(notes.splitlines()),
            "notes_digest": hashlib.sha256(notes.encode()).hexdigest()[:16],
            "statements_digest": hashlib.sha256(
                "\n".join(f.statement for f in facts.SETS[which]).encode()).hexdigest()[:16],
            "categories": [f.category for f in facts.SETS[which]],
        }
    out["chatter_digest"] = hashlib.sha256("\n".join(harness.CHATTER).encode()).hexdigest()[:16]
    out["ceiling"] = compare.COMPACTION_CEILING
    out["unknown_prompts"] = compare.unknown_prompts(runs)
    return out


def fingerprint(data: dict | None = None) -> str:
    data = measurements() if data is None else data
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    data = measurements()
    if "--json" in sys.argv:
        print(json.dumps(data, indent=1))
    else:
        print(json.dumps(data, sort_keys=True))
        print(f"FINGERPRINT {fingerprint(data)}", file=sys.stderr)
