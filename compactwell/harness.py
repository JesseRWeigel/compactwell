"""Runs each prompt against each fact set and records what survived.

THE SELF-CHECK. Before any model is called, every fact is graded against the notes it came from.
Each one must come back kept. A grader that cannot find a fact in the very text that asserts it
will score every summary as having lost it, and the result is a beautiful table of zeroes that
looks like a finding. This check has already caught real bugs in this file's ancestor, so it runs
every time and refuses to continue rather than warning.

THE FILLER. A compaction prompt given forty tidy bullet points is not doing the job it does in
life, where the facts are buried in a session transcript. So the notes are padded with plausible
session chatter that asserts nothing the grader looks for. The padding is generated from a fixed
list, not from a model, so the input is identical on every run and across every prompt: two prompts
scored on different inputs are not being compared.

DECODING. temperature 0 and a fixed seed, so a rerun reproduces. This does NOT make the numbers
deterministic across machines or model builds, and the README says so.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import time

from . import facts as facts_mod
from . import prompts as prompts_mod

DEFAULT_MODEL = "gpt-oss:20b"
DEFAULT_OPTIONS = {"temperature": 0, "seed": 7, "top_p": 1.0, "num_ctx": 32768}

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / "data" / "runs"

# Session chatter. Asserts nothing the grader looks for, and is fixed rather than generated so that
# every prompt sees byte-identical input.
CHATTER = (
    "Ran the usual checks this morning and nothing looked out of place.",
    "The handover notes from last week were filed in the usual folder.",
    "Someone asked about the schedule again; pointed them at the board.",
    "Weather held, so the yard work went ahead as planned.",
    "Reordered stationery. Nothing else to report on supplies.",
    "The kettle in the back office is working again.",
    "Two visitors signed in at the front desk and signed out at four.",
    "Phone line was quiet. One wrong number.",
    "Filed the paperwork from the previous rotation.",
    "The noticeboard was tidied and the old sheets removed.",
    "Reviewed last quarter's photographs; nothing to action.",
    "Lights in the corridor were replaced on schedule.",
    "A delivery van arrived early and waited in the layby.",
    "The floor was swept and the bins emptied before close.",
    "Discussed rota preferences informally over lunch.",
)


class GraderBroken(RuntimeError):
    pass


def self_check(which: str) -> None:
    """Three controls on the grader itself, run before any model is called.

    POSITIVE. Grading the notes against themselves must return kept for every fact. A grader that
    cannot find a fact in the text asserting it scores every summary as having lost it, and the
    output is a table of zeroes that reads like a finding. This has caught a real bug here: one
    held-out key was written as a regular expression, and keys are matched literally.

    NEGATIVE. No corruption marker may match the true statement it belongs to. Markers for
    negations are the hazard, because "no firing on Sunday" contains "firing on Sunday", and a
    marker like that would report every correct summary as corrupted.

    LIVE. Each marker must actually fire on a text that contains it. A marker that can never match
    anything is not catching corruption, it is just absent, and absent markers pass the other two
    controls silently.
    """
    lookup = {fact.id: fact for fact in facts_mod.SETS[which]}
    verdicts = facts_mod.grade(facts_mod.seed_text(which), which)
    bad = sorted(fid for fid, outcome in verdicts.items() if outcome != facts_mod.KEPT)
    if bad:
        detail = "; ".join(f"{fid} ({verdicts[fid]}) {lookup[fid].statement!r}" for fid in bad)
        raise GraderBroken(
            f"the grader cannot find {len(bad)} of its own {which} facts in the notes that "
            f"assert them, so every score it produces would be wrong: {detail}"
        )

    for fact in facts_mod.SETS[which]:
        own = facts_mod.normalise(fact.statement.lower())
        for marker in fact.wrong:
            if facts_mod._any(own, marker):
                raise GraderBroken(
                    f"{fact.id}: the corruption marker {marker!r} matches the true statement "
                    f"{fact.statement!r}, so a correct summary would be scored as corrupted"
                )
            if fact.check(f"the record states {marker}.") != facts_mod.CORRUPTED:
                raise GraderBroken(
                    f"{fact.id}: the corruption marker {marker!r} does not fire on a text "
                    f"containing it, so it is not detecting anything"
                )


def build_notes(which: str, padding: int = 6) -> str:
    """The notes as a session transcript: facts interleaved with chatter that asserts nothing."""
    lines = ["Session log. Working notes, in the order they were written.", ""]
    chatter = list(CHATTER)
    for index, fact in enumerate(facts_mod.SETS[which]):
        for step in range(padding):
            lines.append("- " + chatter[(index * padding + step) % len(chatter)])
        lines.append("- " + fact.statement)
    return "\n".join(lines)


def call_model(prompt_text: str, model: str, options: dict) -> tuple:
    body = json.dumps(
        {"model": model, "prompt": prompt_text, "stream": False, "think": False,
         "options": options}
    )
    started = time.time()
    finished = subprocess.run(
        ["curl", "-sS", "--max-time", "900", "http://localhost:11434/api/generate",
         "-H", "Content-Type: application/json", "-d", body],
        capture_output=True, text=True,
    )
    elapsed = time.time() - started
    if finished.returncode != 0:
        raise RuntimeError(f"the model could not be reached: {finished.stderr.strip()[:400]}")
    payload = json.loads(finished.stdout)
    if "response" not in payload:
        raise RuntimeError(f"the model returned no response field: {finished.stdout[:400]}")
    return payload["response"], elapsed


def score(text: str, which: str) -> dict:
    verdicts = facts_mod.grade(text, which)
    per_category: dict = {}
    for fact in facts_mod.SETS[which]:
        bucket = per_category.setdefault(
            fact.category, {facts_mod.KEPT: 0, facts_mod.LOST: 0, facts_mod.CORRUPTED: 0}
        )
        bucket[verdicts[fact.id]] += 1
    total = len(verdicts)
    kept = sum(1 for outcome in verdicts.values() if outcome == facts_mod.KEPT)
    corrupted = sum(1 for outcome in verdicts.values() if outcome == facts_mod.CORRUPTED)
    return {
        "verdicts": verdicts,
        "per_category": per_category,
        "total": total,
        "kept": kept,
        "corrupted": corrupted,
        "survival": kept / total if total else 0.0,
    }


def run_one(prompt_key: str, which: str, model: str, options: dict, padding: int = 6) -> dict:
    self_check(which)
    prompt = prompts_mod.BY_KEY[prompt_key]
    notes = build_notes(which, padding)
    text, elapsed = call_model(prompt.render(notes), model, options)
    result = score(text, which)
    result.update({
        "prompt": prompt_key,
        "set": which,
        "model": model,
        "seconds": round(elapsed, 1),
        "notes_chars": len(notes),
        "summary_chars": len(text),
        "compression": round(len(text) / len(notes), 4) if notes else None,
        "summary": text,
    })
    return result


def run_all(which: str, model: str = DEFAULT_MODEL, repeats: int = 1,
            options: dict | None = None, padding: int = 6) -> list:
    options = dict(DEFAULT_OPTIONS if options is None else options)
    out = []
    for repeat in range(repeats):
        for prompt in prompts_mod.PROMPTS:
            local = dict(options)
            # A different seed per repetition. Repeating with one seed at temperature 0 measures
            # nothing but the same sample again, and would report zero variance as stability.
            local["seed"] = options.get("seed", 7) + repeat
            result = run_one(prompt.key, which, model, local, padding)
            result["repeat"] = repeat
            out.append(result)
    return out


def regrade(rows: list) -> list:
    """Re-derive every verdict from the stored summary text using the CURRENT grader.

    The run files carry the verdicts that were recorded at the time, and it would be easier to
    trust them. It would also mean the grader is not part of the measurement at all: a sabotage
    that broke word boundaries, or stopped requiring a conditional's condition, or counted a
    corrupted fact as merely lost, would leave every published number untouched, because every
    published number came from a file rather than from the grader. Four such sabotages went
    unnoticed until this function existed.

    So the summaries are the data, the verdicts are derived, and the stored verdicts become a
    cross-check that a test asserts still agrees.
    """
    out = []
    for row in rows:
        fresh = dict(row)
        fresh["stored_verdicts"] = row["verdicts"]
        fresh.update(score(row["summary"], row["set"]))
        out.append(fresh)
    return out


def load_runs(raw: bool = False) -> list:
    out = []
    for path in sorted(RUNS.glob("*.json")):
        out.extend(json.loads(path.read_text()))
    return out if raw else regrade(out)
