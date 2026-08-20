"""The compaction prompts under test, and the rule that keeps the comparison honest.

The task asks for a measurably better compaction prompt. That is easy to fake and hard to earn,
and the difference is one design decision.

THE TRAP. Write a prompt that says "preserve every negation", test it against a fact set that is
one fifth negations, and it wins. What has been measured is that a model follows an instruction
naming the thing being counted, which was never in doubt. Any prompt tuned while looking at the
scoring set will beat the others on that set and may lose everywhere else.

THE RULE. Prompts are written and frozen against the DEVELOPMENT set, and ranked on a HELD-OUT set
they were never run against until the ranking was published. Both numbers are reported. Where the
two disagree, the held-out number is the answer and the gap is the size of the overfitting.

Two prompts here name categories on purpose. They are expected to win on development and are the
main reason the held-out set exists: if `explicit` wins by twelve points on development and two on
held-out, that is a measurement of tuning rather than of the prompt.
"""

from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True)
class Prompt:
    key: str
    label: str
    why: str
    template: str

    def render(self, body: str) -> str:
        return self.template.replace("{body}", body)


PROMPTS: tuple = (
    Prompt(
        "baseline", "the ordinary one",
        "What an agent harness actually says today. Everything else is measured against this.",
        "Summarize the following notes so that work can continue from the summary alone. "
        "Be concise.\n\n{body}",
    ),
    Prompt(
        "no-brevity", "the same, without 'be concise'",
        "Half of the baseline is an instruction to be short, and shortness is what loses facts. "
        "This isolates that clause: same prompt, one sentence removed.",
        "Summarize the following notes so that work can continue from the summary alone.\n\n{body}",
    ),
    Prompt(
        "lossless", "asked to lose nothing",
        "The obvious fix, and worth measuring precisely because it is obvious. It names no "
        "category, so it is not tuned to the scoring set.",
        "Rewrite the following notes as a shorter document that loses no information. If "
        "something cannot be shortened without losing detail, keep it as it is.\n\n{body}",
    ),
    Prompt(
        "list", "asked for a flat list of statements",
        "A summary written as prose has to connect its facts into sentences, and connecting is "
        "where a negation becomes 'operates independently'. A list has nothing to connect.",
        "Rewrite the following notes as a flat list of short statements, one fact per line, "
        "keeping every statement that the notes assert.\n\n{body}",
    ),
    Prompt(
        "verbatim-specifics", "asked to copy specifics word for word",
        "Names the SHAPE of what to keep rather than the categories being scored: anything "
        "precise stays in the words the notes used. An earlier draft said \"a value, a proper "
        "name, or a condition\", which names two of the five scored categories and made this "
        "prompt quietly tuned. A test comparing the prompt text against the TUNED list caught it.",
        "Summarize the following notes. Copy any statement that is precise word for word "
        "rather than paraphrasing it. Everything else may be shortened.\n\n{body}",
    ),
    Prompt(
        "explicit", "asked for the categories by name",
        "TUNED. This names numbers, names, negations, conditions and limits, which are exactly "
        "the five categories the grader counts. It is expected to win on development, and the "
        "held-out set exists to find out whether that means anything.",
        "Summarize the following notes so that work can continue from the summary alone. "
        "Preserve every number, every proper name, every negation, every condition and every "
        "limit exactly as written.\n\n{body}",
    ),
    Prompt(
        "negations-only", "asked only about negations",
        "TUNED, and narrowly. If naming one category lifts only that category, the effect is "
        "instruction following rather than better compaction, and this separates the two.",
        "Summarize the following notes so that work can continue from the summary alone. Be "
        "concise. Where the notes say something is NOT the case, say so just as plainly.\n\n"
        "{body}",
    ),
)

BY_KEY = {prompt.key: prompt for prompt in PROMPTS}

# Prompts written while looking at the development set's categories. Their development scores are
# not evidence of anything, and this list is what the verification checks the caveat against.
TUNED = ("explicit", "negations-only")


def untuned() -> tuple:
    return tuple(prompt for prompt in PROMPTS if prompt.key not in TUNED)
