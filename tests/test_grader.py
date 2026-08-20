"""Tests for the grader, which is the instrument. If it is wrong, every number here is wrong."""
import pathlib, re, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from compactwell import facts, harness, prompts


class TheControlsHold(unittest.TestCase):
    def test_every_set_passes_its_own_controls(self):
        for which in facts.SETS:
            with self.subTest(which=which):
                harness.self_check(which)

    def test_a_broken_key_is_caught_rather_than_scored(self):
        """The positive control has to actually refuse, not warn."""
        broken = facts.Fact("x", facts.NUMBER, "The count is 47.", "no such token here")
        saved = facts.SETS[facts.DEVELOPMENT]
        facts.SETS[facts.DEVELOPMENT] = saved + (broken,)
        try:
            with self.assertRaises(harness.GraderBroken):
                harness.self_check(facts.DEVELOPMENT)
        finally:
            facts.SETS[facts.DEVELOPMENT] = saved

    def test_a_marker_matching_its_own_truth_is_caught(self):
        """The negative control. This exact shape shipped three times before it existed."""
        unsafe = facts.Fact("y", facts.NEGATION, "No plates remain.", "no plates remain",
                            ("plates remain",))
        saved = facts.SETS[facts.DEVELOPMENT]
        facts.SETS[facts.DEVELOPMENT] = saved + (unsafe,)
        try:
            with self.assertRaisesRegex(harness.GraderBroken, "matches the true statement"):
                harness.self_check(facts.DEVELOPMENT)
        finally:
            facts.SETS[facts.DEVELOPMENT] = saved

    def test_a_marker_that_can_never_fire_is_caught(self):
        """A key loose enough to match the corruption makes its marker unreachable."""
        # The key has to be a word the corruption actually contains. "inspect" would not do:
        # word boundaries mean it does not match "inspected", so the marker fires and the fact
        # is fine. It is "inspected" that swallows its own corruption marker.
        dead = facts.Fact("z", facts.CONSTRAINT, "Inspected before every consignment.",
                          "inspected", ("inspected annually",))
        saved = facts.SETS[facts.DEVELOPMENT]
        facts.SETS[facts.DEVELOPMENT] = saved + (dead,)
        try:
            with self.assertRaisesRegex(harness.GraderBroken, "not detecting anything"):
                harness.self_check(facts.DEVELOPMENT)
        finally:
            facts.SETS[facts.DEVELOPMENT] = saved


class TheGraderSurvivesRewording(unittest.TestCase):
    def test_unicode_dashes_and_markdown_do_not_lose_a_fact(self):
        """A summary that bolds a number has kept it. Anything else measures typography."""
        for rendered in ("The reactor runs at **47** megawatts.",
                         "reactor: `47` MW",
                         "The reactor runs at 47‑megawatt output."):
            with self.subTest(rendered=rendered):
                self.assertEqual(facts.DEV_FACTS[0].check(rendered), facts.KEPT)

    def test_inflection_does_not_lose_a_fact(self):
        fact = [f for f in facts.DEV_FACTS if f.id == "d30"][0]
        for verb in ("countersign", "countersigned", "countersigns"):
            with self.subTest(verb=verb):
                self.assertEqual(
                    fact.check(f"Wrenfield accepts data after Merrick {verb}."), facts.KEPT)

    def test_a_missing_fact_is_lost(self):
        self.assertEqual(facts.DEV_FACTS[0].check("Nothing relevant was written."), facts.LOST)

    def test_a_wrong_number_is_corrupted_not_merely_lost(self):
        """The distinction is the point: a hole is noticeable, a wrong number reads as knowledge."""
        self.assertEqual(facts.DEV_FACTS[0].check("The reactor runs at 74 megawatts."),
                         facts.CORRUPTED)

    def test_a_conditional_needs_its_condition_not_just_its_verb(self):
        """"Abort the transfer" without the threshold is not the fact. It is the wrong half."""
        fact = [f for f in facts.DEV_FACTS if f.id == "d25"][0]
        self.assertEqual(fact.check("The transfer must be aborted."), facts.CORRUPTED)
        self.assertEqual(fact.check("Abort the transfer above 218 kPa."), facts.KEPT)

    def test_word_boundaries_stop_a_number_matching_inside_another(self):
        self.assertEqual(facts.DEV_FACTS[0].check("Reading 471 was discarded."), facts.LOST)


class TheTwoSetsAreActuallyDifferent(unittest.TestCase):
    """A held-out set that is the development set with the nouns changed measures nothing."""

    def test_no_fact_is_shared_between_the_sets(self):
        dev = {f.statement.lower() for f in facts.DEV_FACTS}
        held = {f.statement.lower() for f in facts.HELD_FACTS}
        self.assertEqual(dev & held, set())

    def test_no_key_token_is_shared_between_the_sets(self):
        """Sharing a key would let a prompt overfitted to one score on the other for free."""
        def toks(fs):
            return {p.strip().lower() for f in fs for p in f.key.split("|") if len(p.strip()) > 3}
        shared = toks(facts.DEV_FACTS) & toks(facts.HELD_FACTS)
        self.assertEqual(shared, set(), f"shared key tokens: {sorted(shared)}")

    def test_the_held_out_negations_are_phrased_more_ways(self):
        """If both sets say "does not", a prompt that learned that shape gets an unearned pass.

        Counting the first two words did not measure this: eight negations have eight different
        openings in both sets while still using the same three negation cues. What matters is the
        CUE, so that is what is counted.
        """
        cues = ("under no circumstances", "at no point", "barred", "excludes", "lacks",
                "none", "never", "not", "no")
        def used(fs):
            out = set()
            for f in fs:
                if f.category != facts.NEGATION:
                    continue
                low = f.statement.lower()
                out.add(next((c for c in cues if c in low), "other"))
            return out
        dev, held = used(facts.DEV_FACTS), used(facts.HELD_FACTS)
        self.assertGreaterEqual(len(held), len(dev) * 2,
                                f"development cues {sorted(dev)}, held-out cues {sorted(held)}")

        # Counting distinct cues is not enough on its own. Rephrasing one held-out negation back
        # into a development shape leaves the held-out cue COUNT unchanged, because the cue it
        # moves to is already in use elsewhere in the set. What has to hold is that most held-out
        # negations use a construction the development set never uses, so a prompt that learned
        # the development phrasing gets no help from them.
        novel = [f for f in facts.HELD_FACTS if f.category == facts.NEGATION
                 and next((c for c in cues if c in f.statement.lower()), "other") not in dev]
        self.assertGreaterEqual(
            len(novel), 6,
            f"only {len(novel)} held-out negations use a cue absent from the development set: "
            f"{[f.id for f in novel]}")

    def test_both_sets_cover_every_category_equally(self):
        """Different category mixes would make the two scores incomparable by construction."""
        dev, held = facts.by_category(facts.DEVELOPMENT), facts.by_category(facts.HELD_OUT)
        for name in facts.CATEGORIES:
            with self.subTest(name=name):
                self.assertEqual(len(dev[name]), len(held[name]))

    def test_the_held_out_numbers_are_shaped_differently(self):
        """Development numbers are integers. Held-out ones carry decimals and units."""
        decimals = sum(1 for f in facts.HELD_FACTS if f.category == facts.NUMBER
                       and "." in f.key)
        self.assertGreaterEqual(decimals, 4)


class TheNotesAreTheSameForEveryPrompt(unittest.TestCase):
    def test_the_notes_are_byte_identical_across_calls(self):
        """Two prompts scored on different inputs are not being compared."""
        self.assertEqual(harness.build_notes(facts.DEVELOPMENT),
                         harness.build_notes(facts.DEVELOPMENT))

    def test_the_padding_asserts_nothing_the_grader_looks_for(self):
        """If the chatter carried a fact, the padding would be doing the prompt's job."""
        chatter = "\n".join(harness.CHATTER)
        for which in facts.SETS:
            for fid, outcome in facts.grade(chatter, which).items():
                with self.subTest(which=which, fid=fid):
                    self.assertEqual(outcome, facts.LOST)

    def test_the_facts_are_buried_rather_than_listed(self):
        """A tidy bullet list is not the job compaction actually does."""
        notes = harness.build_notes(facts.DEVELOPMENT)
        self.assertGreater(len(notes.splitlines()), 6 * len(facts.DEV_FACTS))

    def test_every_fact_appears_in_the_notes_exactly_once(self):
        notes = harness.build_notes(facts.HELD_OUT)
        for fact in facts.HELD_FACTS:
            with self.subTest(fid=fact.id):
                self.assertEqual(notes.count(fact.statement), 1)


class ThePromptsAreDeclaredHonestly(unittest.TestCase):
    def test_the_tuned_prompts_are_the_ones_naming_scored_categories(self):
        """The TUNED list is a claim about the prompts. This checks it against their text."""
        # Whole words only. Substring matching reports "cannot" as naming a negation and
        # "nothing" as naming a number, which marks every prompt tuned and tests nothing.
        words = r"\b(numbers?|names?|negations?|conditions?|limits?)\b"
        for prompt in prompts.PROMPTS:
            names = bool(re.search(words, prompt.template.lower())
                         or re.search(r"\bNOT\b", prompt.template))
            with self.subTest(key=prompt.key):
                self.assertEqual(names, prompt.key in prompts.TUNED,
                                 f"{prompt.key} names scored categories: {names}, "
                                 f"declared tuned: {prompt.key in prompts.TUNED}")

    def test_there_are_untuned_prompts_left_to_compare(self):
        self.assertGreaterEqual(len(prompts.untuned()), 4)

    def test_every_prompt_carries_the_body(self):
        for prompt in prompts.PROMPTS:
            with self.subTest(key=prompt.key):
                self.assertIn("BODY-HERE", prompt.render("BODY-HERE"))

    def test_baseline_and_no_brevity_differ_only_in_the_brevity_clause(self):
        """The isolation claim in the README depends on this being literally true."""
        base = prompts.BY_KEY["baseline"].template
        without = prompts.BY_KEY["no-brevity"].template
        self.assertEqual(base.replace(" Be concise.", ""), without)


if __name__ == "__main__":
    unittest.main(verbosity=1)


class NormalisationIsTestedDirectly(unittest.TestCase):
    """Testing folding through a fact hides it.

    Checking that "The reactor runs at **47** megawatts" keeps the number passes whether or not
    markdown is stripped, because `47` is bounded by non-word characters either way. Three
    sabotages that removed folding rules survived a suite that only tested them through facts. The
    rules are inputs to every comparison, so they are asserted on their own.
    """

    def test_every_dash_variant_folds_to_a_plain_hyphen_then_a_space(self):
        for dash in ("‑", "‐", "‒", "–", "—", "−", "-"):
            with self.subTest(dash=repr(dash)):
                self.assertEqual(facts.normalise(f"non{dash}breaking"), "non breaking")

    def test_markdown_emphasis_is_removed_from_between_words(self):
        """"does **not** supply" and "does not supply" are the same claim."""
        for marked in ("does **not** supply", "does __not__ supply", "does `not` supply",
                       "does _not_ supply"):
            with self.subTest(marked=marked):
                self.assertEqual(facts.normalise(marked), "does not supply")

    def test_a_bulleted_line_folds_to_its_words(self):
        self.assertEqual(facts.normalise("• the ‘east’ pump"), "the 'east' pump")

    def test_folding_is_what_lets_a_multi_word_key_survive_emphasis(self):
        """The case the fact-level tests could not reach, stated as a fact-level consequence."""
        fact = [f for f in facts.DEV_FACTS if f.id == "d18"][0]
        self.assertEqual(fact.check("Thornwood **does not supply** the northern grid."),
                         facts.KEPT)
        self.assertEqual(fact.check("Thornwood does **not** supply the northern grid."),
                         facts.KEPT)


class TheHarnessCannotRunWithoutItsControls(unittest.TestCase):
    def test_a_run_calls_the_self_check_before_calling_the_model(self):
        """Removing the call left every control in place and never ran one."""
        called = []
        real_check, real_call = harness.self_check, harness.call_model
        harness.self_check = lambda which: called.append(which)
        harness.call_model = lambda *a, **k: ("a summary", 0.1)
        try:
            harness.run_one("baseline", facts.DEVELOPMENT, "fake-model", {})
        finally:
            harness.self_check, harness.call_model = real_check, real_call
        self.assertEqual(called, [facts.DEVELOPMENT])

    def test_the_model_is_never_reached_when_the_self_check_refuses(self):
        reached = []
        real_check, real_call = harness.self_check, harness.call_model

        def refuse(which):
            raise harness.GraderBroken("refused")
        harness.self_check = refuse
        harness.call_model = lambda *a, **k: reached.append(1) or ("x", 0.1)
        try:
            with self.assertRaises(harness.GraderBroken):
                harness.run_one("baseline", facts.DEVELOPMENT, "fake-model", {})
        finally:
            harness.self_check, harness.call_model = real_check, real_call
        self.assertEqual(reached, [])

    def test_each_repeat_uses_a_different_seed(self):
        """One seed across five repeats measures the same sample five times."""
        seeds = []
        real_check, real_call = harness.self_check, harness.call_model
        harness.self_check = lambda which: None
        harness.call_model = lambda prompt, model, options: (seeds.append(options["seed"])
                                                             or ("a summary", 0.1))
        try:
            harness.run_all(facts.DEVELOPMENT, model="fake-model", repeats=3)
        finally:
            harness.self_check, harness.call_model = real_check, real_call
        self.assertEqual(len(set(seeds)), 3, f"three repeats used seeds {sorted(set(seeds))}")

    def test_the_default_decoding_asks_for_the_reproducible_setting(self):
        """It does not deliver one, which the README says. It still has to ask."""
        self.assertEqual(harness.DEFAULT_OPTIONS["temperature"], 0)
        self.assertIn("seed", harness.DEFAULT_OPTIONS)


class TheRegradeKeepsTheGraderInTheMeasurement(unittest.TestCase):
    def test_loading_runs_regrades_rather_than_trusting_what_was_stored(self):
        rows = harness.load_runs()
        if not rows:
            self.skipTest("no recorded runs")
        for r in rows[:12]:
            with self.subTest(set=r["set"], prompt=r["prompt"], repeat=r["repeat"]):
                self.assertEqual(r["verdicts"], facts.grade(r["summary"], r["set"]))

    def test_the_stored_verdicts_still_agree_with_the_live_grader(self):
        """They should. If they stop, the grader changed and the change needs a reason."""
        rows = harness.load_runs()
        if not rows:
            self.skipTest("no recorded runs")
        drifted = [f"{r['set']}/{r['prompt']}/r{r['repeat']}"
                   for r in rows if r["verdicts"] != r["stored_verdicts"]]
        self.assertEqual(drifted, [], f"{len(drifted)} rows regrade differently than recorded")

    def test_the_raw_loader_does_not_regrade(self):
        rows = harness.load_runs(raw=True)
        if not rows:
            self.skipTest("no recorded runs")
        self.assertNotIn("stored_verdicts", rows[0])


class ScoringDistinguishesCorruptFromKept(unittest.TestCase):
    """The Fact-level distinction was tested. The aggregate that uses it was not.

    `score` is what produces every published survival rate, and counting a corrupted fact as kept
    there would inflate every number while every Fact-level test kept passing.
    """

    def test_a_corrupted_fact_does_not_count_towards_survival(self):
        wrong = "The Thornwood reactor runs at 74 megawatts."
        result = harness.score(wrong, facts.DEVELOPMENT)
        self.assertEqual(result["verdicts"]["d01"], facts.CORRUPTED)
        self.assertEqual(result["kept"], 0)
        self.assertEqual(result["corrupted"], 1)
        self.assertEqual(result["survival"], 0.0)

    def test_survival_counts_only_kept(self):
        text = ("The Thornwood reactor runs at 47 megawatts. "
                "Batch 19 contained 3,142 units.")
        result = harness.score(text, facts.DEVELOPMENT)
        self.assertEqual(result["verdicts"]["d01"], facts.KEPT)
        self.assertEqual(result["verdicts"]["d02"], facts.CORRUPTED)
        self.assertEqual(result["kept"], 1)
        self.assertAlmostEqual(result["survival"], 1 / result["total"])

    def test_the_category_breakdown_separates_the_three_outcomes(self):
        result = harness.score("The reactor runs at 74 megawatts.", facts.DEVELOPMENT)
        numbers = result["per_category"][facts.NUMBER]
        self.assertEqual(numbers[facts.CORRUPTED], 1)
        self.assertEqual(numbers[facts.KEPT], 0)
