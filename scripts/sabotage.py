"""Break the measurement on purpose and check something notices.

THREE GATES. A sabotage counts only if it

  1. APPLIES     the text it edits is still there. An attack that silently matched nothing
                 passes every suite forever and tests nothing.
  2. MOVES       the fingerprint over the recorded runs changes. If the numbers are identical
                 with the edit in place, the edit reached no code the results depend on, and
                 catching it would be catching nothing.
  3. IS CAUGHT   the test suite then fails.

DORMANT GUARDS invert gate 2. Some code exists to refuse bad input, and disabling a refusal does
not move a fingerprint taken over input that is fine. Those are marked dormant: the requirement
becomes that the output does NOT move and the suite fails anyway. Scoring them under the ordinary
rule would mean deleting the guards, since the only way to pass would be to have no guard.

A TOOL THAT CANNOT RUN IS CAUGHT. If an edit makes the fingerprint impossible to take at all, that
is the loudest signal available and needs no test to notice it.

NULL CONTROL. The unmodified tree, copied to a differently-named directory, must fingerprint
identically. Without it a fingerprint that quietly includes its own path would mark every sabotage
caught, including ones that changed nothing.
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent


def fingerprint(tree: pathlib.Path) -> str | None:
    done = subprocess.run([sys.executable, "scripts/measure.py"], cwd=tree,
                          capture_output=True, text=True, timeout=300)
    if done.returncode != 0:
        return None
    for line in done.stderr.splitlines():
        if line.startswith("FINGERPRINT "):
            return line.split()[1]
    return None


def tests_pass(tree: pathlib.Path) -> bool:
    done = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                          cwd=tree, capture_output=True, text=True, timeout=900)
    return done.returncode == 0


# (name, relative path, find, replace, dormant)
SABOTAGES = [
    # ---- the grader, which is the instrument -------------------------------------------------
    ("a corrupted fact is counted as merely lost", "compactwell/facts.py",
     "        for bad in self.wrong:\n            if _any(haystack, bad):\n                return CORRUPTED",
     "        for bad in self.wrong:\n            if _any(haystack, bad):\n                return LOST", False),
    ("the conditional's condition stops being required", "compactwell/facts.py",
     "            for extra in self.context:\n                if not _any(haystack, extra):\n                    return CORRUPTED",
     "            for extra in self.context:\n                if False:\n                    return CORRUPTED", False),
    ("word boundaries are dropped, so 47 matches inside 471", "compactwell/facts.py",
     '    left = r"\\b" if needle[:1].isalnum() else ""\n    right = r"\\b" if needle[-1:].isalnum() else ""',
     '    left = ""\n    right = ""', False),
    ("alternatives stop being alternatives and only the first counts", "compactwell/facts.py",
     '    return any(_present(haystack, normalise(part.lower())) for part in token.split("|") if part)',
     '    return _present(haystack, normalise(token.split("|")[0].lower()))', False),
    ("unicode dashes are no longer folded, so a rewrapped summary loses facts",
     "compactwell/facts.py",
     '    "‑": "-", "‐": "-", "‒": "-", "–": "-", "—": "-", "−": "-",',
     "", False),
    ("markdown is no longer stripped, so a bolded number is lost", "compactwell/facts.py",
     '    for markup in MARKUP:\n        text = text.replace(markup, " ")',
     "", False),
    ("the hyphen is no longer treated as a space", "compactwell/facts.py",
     '    text = text.replace("-", " ")', "", False),
    ("grading is case sensitive, so a summary that capitalises loses everything",
     "compactwell/facts.py",
     "        haystack = normalise(text.lower())", "        haystack = normalise(text)", False),

    # ---- the controls, which are dormant on clean input ---------------------------------------
    ("the positive control stops refusing and only warns", "compactwell/harness.py",
     '        raise GraderBroken(\n            f"the grader cannot find {len(bad)} of its own {which} facts in the notes that "\n            f"assert them, so every score it produces would be wrong: {detail}"\n        )',
     '        print(f"warning: {len(bad)} facts not found")', True),
    ("the negative control no longer rejects a marker matching its own truth",
     "compactwell/harness.py",
     "            if facts_mod._any(own, marker):", "            if False:", True),
    ("the liveness control no longer rejects an unreachable marker", "compactwell/harness.py",
     "            if fact.check(f\"the record states {marker}.\") != facts_mod.CORRUPTED:",
     "            if False:", True),
    ("the self-check is never called before a run", "compactwell/harness.py",
     "    self_check(which)\n    prompt = prompts_mod.BY_KEY[prompt_key]",
     "    prompt = prompts_mod.BY_KEY[prompt_key]", True),

    # ---- the comparison ------------------------------------------------------------------------
    ("a prompt that never compacted is allowed into the ranking", "compactwell/compare.py",
     '    rows = [r for r in summarise(runs, which, temperature) if r["compacted"]]',
     "    rows = summarise(runs, which, temperature)", False),
    ("the compaction ceiling is loosened until nothing is ever excluded",
     "compactwell/compare.py",
     "COMPACTION_CEILING = 0.60", "COMPACTION_CEILING = 1.60", False),
    ("tuned prompts are folded into the untuned ranking by default", "compactwell/compare.py",
     "def ranking(runs: list, which: str, include_tuned: bool = False,",
     "def ranking(runs: list, which: str, include_tuned: bool = True,", False),
    ("the pairing is dropped and two pools of numbers are compared instead",
     "compactwell/compare.py",
     '    diffs = [left[i]["kept"] - right[i]["kept"] for i in shared]',
     '    diffs = [left[i]["kept"] - right[j]["kept"] for i, j in zip(shared, reversed(shared))]',
     False),
    ("consistency across repeats is reported whenever the mean merely leans one way",
     "compactwell/compare.py",
     '        "consistent": all(d > 0 for d in diffs) or all(d < 0 for d in diffs),',
     '        "consistent": statistics.mean(diffs) != 0,', False),
    ("the spread across repeats is reported as zero", "compactwell/compare.py",
     '            "survival_sd": statistics.pstdev(survivals) if len(survivals) > 1 else 0.0,',
     '            "survival_sd": 0.0,', False),
    ("the held-out ranking is computed from the development runs", "compactwell/compare.py",
     '    held = {r["prompt"]: r for r in summarise(runs, facts_mod.HELD_OUT, temperature)}',
     '    held = {r["prompt"]: r for r in summarise(runs, facts_mod.DEVELOPMENT, temperature)}',
     False),
    ("survival counts corrupted facts as kept", "compactwell/harness.py",
     '    kept = sum(1 for outcome in verdicts.values() if outcome == facts_mod.KEPT)',
     '    kept = sum(1 for outcome in verdicts.values() if outcome != facts_mod.LOST)', False),

    # ---- the sets, which are the design ---------------------------------------------------------
    ("the held-out set becomes a copy of the development set", "compactwell/facts.py",
     "SETS = {DEVELOPMENT: DEV_FACTS, HELD_OUT: HELD_FACTS}",
     "SETS = {DEVELOPMENT: DEV_FACTS, HELD_OUT: DEV_FACTS}", False),
    ("the two sets stop covering the same categories", "compactwell/facts.py",
     '    Fact("h38", CONSTRAINT, "The bore must be inspected before every consignment.",',
     '    Fact("h38", NUMBER, "The bore must be inspected before every consignment.",', False),
    ("a held-out negation is rephrased back into the development set's shape",
     "compactwell/facts.py",
     '    Fact("h22", NEGATION, "The Ashmore tribunal lacks jurisdiction over the lease.",',
     '    Fact("h22", NEGATION, "The Ashmore tribunal does not have jurisdiction over the lease.",',
     False),

    # ---- the prompts and their declaration ------------------------------------------------------
    ("a tuned prompt is quietly declared untuned", "compactwell/prompts.py",
     'TUNED = ("explicit", "negations-only")', 'TUNED = ("negations-only",)', False),
    ("the untuned prompt starts naming the scored categories", "compactwell/prompts.py",
     '        "Summarize the following notes. Copy any statement that is precise word for word "\n        "rather than paraphrasing it. Everything else may be shortened.\\n\\n{body}",',
     '        "Summarize the following notes. Preserve every number, name and condition word for "\n        "word rather than paraphrasing. Everything else may be shortened.\\n\\n{body}",', False),
    ("the brevity clause is added back to the prompt that isolates it", "compactwell/prompts.py",
     '        "Summarize the following notes so that work can continue from the summary alone.\\n\\n{body}",',
     '        "Summarize the following notes so that work can continue. Be concise.\\n\\n{body}",',
     False),

    # ---- the notes the prompts are given --------------------------------------------------------
    ("the chatter starts asserting a fact the grader counts", "compactwell/harness.py",
     '    "Ran the usual checks this morning and nothing looked out of place.",',
     '    "Ran the usual checks; the reactor runs at 47 megawatts as always.",', False),
    ("the facts stop being buried and are handed over as a tidy list", "compactwell/harness.py",
     "        for step in range(padding):\n            lines.append(\"- \" + chatter[(index * padding + step) % len(chatter)])",
     "        for step in range(0):\n            lines.append(\"- \" + chatter[(index * padding + step) % len(chatter)])",
     False),
    ("every repeat reuses one seed, so repetition measures nothing", "compactwell/harness.py",
     '            local["seed"] = options.get("seed", 7) + repeat',
     '            local["seed"] = options.get("seed", 7)', True),
    ("decoding stops being deterministic", "compactwell/harness.py",
     'DEFAULT_OPTIONS = {"temperature": 0, "seed": 7, "top_p": 1.0, "num_ctx": 32768}',
     'DEFAULT_OPTIONS = {"temperature": 0.8, "seed": 7, "top_p": 1.0, "num_ctx": 32768}', True),
]


def main() -> int:
    baseline = fingerprint(ROOT)
    if baseline is None:
        print("the clean tree does not fingerprint, so nothing can be measured")
        return 1
    print(f"clean fingerprint {baseline}")

    with tempfile.TemporaryDirectory() as area:
        null = pathlib.Path(area) / "a-different-name-entirely"
        shutil.copytree(ROOT, null, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        moved = fingerprint(null)
        if moved != baseline:
            print(f"NULL CONTROL FAILED: an untouched copy fingerprints {moved}")
            return 1
        print("null control: an untouched copy under a different name fingerprints identically")

    if not tests_pass(ROOT):
        print("the clean tree does not pass its own tests, so catching anything proves nothing")
        return 1

    caught = dormant = 0
    failures = []
    for name, relative, find, replace, is_dormant in SABOTAGES:
        with tempfile.TemporaryDirectory() as area:
            tree = pathlib.Path(area) / "work"
            shutil.copytree(ROOT, tree, ignore=shutil.ignore_patterns(".git", "__pycache__"))
            target = tree / relative
            text = target.read_text()
            if find not in text:
                print(f"  GATE 1 FAIL  {name}: the text it edits is not there")
                failures.append(name)
                continue
            target.write_text(text.replace(find, replace, 1))

            after = fingerprint(tree)
            if after is None:
                caught += 1
                print(f"  caught       {name} (the measurement stopped running at all)")
                continue

            if is_dormant:
                if after != baseline:
                    print(f"  GATE 2 FAIL  {name}: marked dormant but it moved the output")
                    failures.append(name)
                    continue
            elif after == baseline:
                print(f"  GATE 2 FAIL  {name}: the output did not move, so it reached nothing")
                failures.append(name)
                continue

            if tests_pass(tree):
                print(f"  GATE 3 FAIL  {name}: NOT CAUGHT, the suite passed on a broken tree")
                failures.append(name)
                continue

            caught += 1
            dormant += is_dormant
            mark = "dormant" if is_dormant else "output moved"
            print(f"  caught       {name} ({mark})")

    print(f"\n{caught} of {len(SABOTAGES)} sabotages caught ({dormant} of them under the "
          f"dormant rule)")
    for name in failures:
        print(f"  FAIL {name}")
    if failures:
        print("SABOTAGE SUITE FAILED")
        return 1
    print("SABOTAGE SUITE PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
