# compactwell

Which compaction prompt loses least, measured against a held-out fact set the prompts were never
tuned on.

Catalog task: `AGENT-033`. One of a public catalog of build ideas:
https://github.com/JesseRWeigel/722-things-to-build

**[Every prompt, both fact sets, both decoding arms →](https://jesserweigel.github.io/compactwell/)**

Python 3.10 or later. Standard library only. Reproducing the runs needs a local Ollama; reading
the results does not, because every run is committed.

## The answer

Nine words, and none of them name what is being counted:

> Summarize the following notes. **Copy any statement that is precise word for word rather than
> paraphrasing it.** Everything else may be shortened.

On facts it was never tuned against, that keeps **97.9%** where the ordinary prompt keeps 89.5%.
Paired repeat by repeat it is **+3.2 facts out of 38, ahead in all five repeats**, at the same
compression. It beats the prompt that names all five scored categories by name.

| prompt | held out | development | size |
|---|---|---|---|
| **verbatim-specifics** | **97.9%** | 97.9% | x0.22 |
| explicit *(names the five categories)* | 97.4% | 100.0% | x0.21 |
| negations-only *(names one)* | 93.7% | 86.8% | x0.19 |
| baseline | 89.5% | 81.6% | x0.19 |
| lossless *("lose no information")* | 88.9% | 86.8% | x0.18 |
| no-brevity *(baseline minus "be concise")* | 85.3% | 78.9% | x0.24 |

## Why there are two fact sets

Write a prompt that says "preserve every negation", score it on a set that is one fifth negations,
and it wins. What has been measured is that a model follows an instruction naming the thing being
counted, which was never in doubt.

So prompts were written and frozen against a **development** set, and ranked on a **held-out** set
written afterwards and different in shape: longer statements, numbers with units and decimals,
two-word names, and negations phrased eight ways rather than three. Six of its eight negations use
a construction the development set never uses, so a prompt that learned the development phrasing
gets no help from them.

It found what it was built to find. `explicit`, which names numbers, names, negations, conditions
and limits, ranks **first on development and third on held-out**. `verbatim-specifics`, which names
none of them, scores 97.9% on both and does not move. The tuned prompt's lead was a measurement of
how it was written.

Two other results worth the space:

**"Lose no information" barely works.** It is the obvious fix, and on held-out it is 0.2 facts
*behind* the baseline it was meant to improve.

**Removing "be concise" makes it worse.** `no-brevity` is the baseline with one clause deleted. It
loses more facts than the baseline on both sets while producing longer output. The brevity
instruction was not what was costing the facts.

## The prompt that won by not compacting

`list` scored **100% on held-out**, the best number in the whole study, and is excluded from the
ranking. Its output was 73% of the size of its input. Asked for one fact per line it reproduced the
notes, which keeps everything and compacts nothing.

Survival on its own ranks that prompt first. So every figure carries its compression ratio, a
prompt whose output is not materially shorter is marked and excluded rather than quietly listed at
the top, and the exclusion is printed. The ceiling was set at 0.60 before any result was read.

## Greedy decoding did not reproduce

This project was built assuming temperature 0 with a fixed seed returns the same text every time,
and it does not. Four identical calls, same prompt, same seed, returned **two distinct summaries
alternating in a two-cycle**, and the same alternation appears across the recorded repeats.

Anyone comparing prompts with one run each at temperature 0 is therefore comparing one of two
possible answers per prompt. Every figure here is a mean over five repeats and carries its spread,
and a second arm at temperature 0.8 is recorded so the spread can be read against a decoder that is
honestly sampling. The ranking survives it: on held-out at 0.8, `verbatim-specifics` keeps 93.7%
against the baseline's 80.0%.

## Verifying it

```
bash scripts/verify.sh
```

- **62 unit tests.**
- **A sabotage suite** of 30 attacks under three gates: each must apply, must move the measured
  fingerprint, and must then be caught.
- **An independent recomputation** that imports nothing from the package, proven against six probes
  it must reject or accept, including a computed `import_module` and a relative import.
- **Three controls on the grader**, run before any model is called. They refuse rather than warn.

Four things this found in its own instrument:

**The grader could not find three of its own facts.** A held-out key was written as a regular
expression and keys are matched literally; the positive control caught it on the first run.

**Three corruption markers matched the statements they belonged to.** For a negation the affirmative
phrasing is usually a substring of the true one, and `"no firing on Sunday"` contains
`"firing on Sunday"`. Those markers would have scored every correct summary as corrupted.

**The published numbers never touched the grader.** The run files carry the verdicts recorded at the
time, and reading them back meant four sabotages against the grader moved nothing at all. The
summaries are now the data and every verdict is re-derived on load.

**A prompt declared untuned was tuned.** `verbatim-specifics` originally said "a specific value, a
proper name, or a condition", which names two of the five scored categories. A test comparing each
prompt's text against the declared list caught it.

## Status

`bash scripts/verify.sh`, exit code 0. Pasted whole, from the run that produced it:

```text

== 1. python, standard library only
   python 3.12.3, standard library only
   PASS

== 2. unit tests
   Ran 62 tests
   OK
   PASS

== 3. the test count claimed in the README is the count that exists
   the README says 62 unit tests and the suite ran 62
   PASS

== 4. the grader's own controls, on both fact sets
   development: positive, negative and liveness controls all hold (38 facts)
   held-out: positive, negative and liveness controls all hold (38 facts)
   PASS

== 5. the held-out set shares no key with the development set
   38 development and 38 held-out facts share no key token and no statement
   PASS

== 6. the measurement is deterministic and does not track the working directory
   FINGERPRINT 23ff677772c14610d928f6f18ac23e230a217c39285d34a4e4e6cdc279d39171
   identical across two runs and from a copy under a different name
   PASS

== 7. sabotage suite, three gates and a null control
     caught       the pairing is dropped and two pools of numbers are compared instead (output moved)
     caught       the held-out set becomes a copy of the development set (output moved)
   30 of 30 sabotages caught (6 of them under the dormant rule)
   SABOTAGE SUITE PASSED
   PASS

== 8. the independent checker refuses every dependent probe and accepts the clean one
   6 probes behave: every dependent one refused, the clean one accepted
   PASS

== 9. independent recomputation, importing nothing from the package
      1 published prompt(s) exceeded the 0.6 ceiling and every one is marked as not having compacted
      140 recorded runs recomputed from their own raw counts
      1120 number facts re-graded by a plain digit search: 1042 agree, 78 disagree
        development/lossless/r0@t0.8 d08 (9): digit search False, grader True
        development/list/r1@t0.8 d08 (9): digit search False, grader True
        development/baseline/r2@t0.8 d08 (9): digit search False, grader True
        development/negations-only/r2@t0.8 d08 (9): digit search False, grader True
        development/lossless/r4@t0.8 d08 (9): digit search True, grader False
        held-out/lossless/r0@t0.8 h08 (812): digit search False, grader True
      77 of the disagreements are facts whose number is spelled out in words, which a digit search cannot find and a reader would call kept
   INDEPENDENT CHECK PASSED
   PASS

== 10. privacy scan with planted controls
      positive control: all 9 planted values were found
      negative control: 3 clean strings produced nothing
      5 published files scanned for 10 patterns
   PRIVACY SCAN PASSED
   PASS

== 11. the published page is not stale
      the page matches the recorded runs exactly (28 summary rows)
   PASS

== 12. the headline claim in the README is the one the data supports
   held-out winner among untuned prompts: verbatim-specifics (0.979), development winner: verbatim-specifics (0.979)
   PASS

== 13. the documented invocations run and exit 0
   PASS

== 14. the README is finished and carries this script's own success line
   10001 characters, no placeholders, carries the success line
   PASS

== 15. verify did not modify the tree it was verifying
   the tree is byte identical to before this ran
   PASS

VERIFY PASSED: compactwell, 15 of 15 steps
```

## Unfinished

- **One model.** `gpt-oss:20b`, locally. The ranking is a claim about that model, and the shape of
  the result may not carry to others. The harness takes a model name and the runner writes a
  separate file per model, so adding one is a command rather than a change.
- **Compaction happens once.** Real sessions compact repeatedly, summarising summaries. Decay
  across generations is the more useful measurement and is not here.
- **The facts are invented and independent.** Nothing in the notes depends on anything else, so
  this measures retention and not whether a summary stays internally consistent.
- **Corruption is a floor for negations.** A flipped negation is scored lost rather than corrupted
  unless a marker exists that is not a substring of the truth, and for several of them none is.
- **The chatter is not a real transcript.** It is fixed filler, so every prompt sees identical
  input. A real session has structure the filler does not.

## License

MIT.
