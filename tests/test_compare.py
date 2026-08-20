"""Tests for the ranking, and for the two things that would quietly ruin it.

A prompt can top the survival table by not compacting, and a prompt can top it by having been
written while looking at the answers. Both happened in the recorded runs, so both are tested
against the real data rather than against a fixture that cannot exhibit them.
"""
import pathlib, statistics, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from compactwell import compare, facts, harness

RUNS = harness.load_runs()


def row(which, prompt, repeat=0, temperature=compare.GREEDY, **kw):
    """A synthetic run. survival is DERIVED from kept rather than passed in.

    The first version took both, so a fixture setting kept=34 and leaving survival at its 30/38
    default described a run that cannot exist, and the test built on it asserted the wrong number.
    A fixture that can contradict itself will eventually be believed.
    """
    base = {"set": which, "prompt": prompt, "repeat": repeat, "temperature": temperature,
            "kept": 30, "total": 38, "corrupted": 0, "compression": 0.2,
            "per_category": {n: {facts.KEPT: 6, facts.LOST: 0, facts.CORRUPTED: 0}
                             for n in facts.CATEGORIES}}
    base.update(kw)
    base["survival"] = base["kept"] / base["total"]
    return base


class TheCeilingKeepsOutPromptsThatDidNotCompact(unittest.TestCase):
    def test_a_prompt_that_reproduced_the_notes_is_excluded(self):
        runs = [row(facts.HELD_OUT, "lossless", r, kept=38, compression=0.95)
                for r in range(3)]
        self.assertEqual(compare.ranking(runs, facts.HELD_OUT), [])
        self.assertEqual([r["prompt"] for r in compare.excluded(runs, facts.HELD_OUT)],
                         ["lossless"])

    def test_the_exclusion_is_reported_rather_than_silent(self):
        """An exclusion nobody sees reads as a prompt that was never tried."""
        runs = [row(facts.HELD_OUT, "lossless", r, compression=0.95) for r in range(3)]
        self.assertTrue(compare.excluded(runs, facts.HELD_OUT))

    def test_a_prompt_at_the_ceiling_exactly_is_kept(self):
        runs = [row(facts.HELD_OUT, "lossless", r, compression=compare.COMPACTION_CEILING)
                for r in range(3)]
        self.assertEqual([r["prompt"] for r in compare.ranking(runs, facts.HELD_OUT)], ["lossless"])

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_the_ceiling_excludes_a_real_prompt_in_the_recorded_data(self):
        """This is not hypothetical: `list` scored 100% on held-out at x0.73 and was excluded."""
        names = [r["prompt"] for r in compare.excluded(RUNS, facts.HELD_OUT)]
        self.assertIn("list", names)

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_the_excluded_prompt_would_otherwise_have_ranked_first(self):
        """If it would have placed mid-table the ceiling would not be doing any work."""
        everything = sorted(compare.summarise(RUNS, facts.HELD_OUT),
                            key=lambda r: -r["survival"])
        self.assertEqual(everything[0]["prompt"], "list")
        self.assertFalse(everything[0]["compacted"])


class TunedPromptsAreHeldApart(unittest.TestCase):
    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_the_default_ranking_contains_no_tuned_prompt(self):
        for entry in compare.ranking(RUNS, facts.HELD_OUT):
            with self.subTest(prompt=entry["prompt"]):
                self.assertFalse(entry["tuned"])

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_asking_for_them_puts_them_back(self):
        with_tuned = compare.ranking(RUNS, facts.HELD_OUT, include_tuned=True)
        self.assertTrue(any(r["tuned"] for r in with_tuned))


class ThePairingIsActuallyPaired(unittest.TestCase):
    def test_repeats_are_matched_rather_than_pooled(self):
        runs = ([row(facts.HELD_OUT, "list", 0, kept=30), row(facts.HELD_OUT, "list", 1, kept=34)]
                + [row(facts.HELD_OUT, "baseline", 0, kept=28),
                   row(facts.HELD_OUT, "baseline", 1, kept=36)])
        result = compare.paired(runs, facts.HELD_OUT, "list")
        self.assertEqual(result["diffs"], [2, -2])
        self.assertEqual(result["won"], 1)
        self.assertEqual(result["lost"], 1)

    def test_a_split_result_is_not_called_consistent(self):
        """The diffs must NOT sum to zero.

        The first version used [+2, -2]. A prompt is consistent if it wins every repeat, and a
        broken version of that rule saying "consistent whenever the mean is not zero" agrees with
        [+2, -2] by accident. [+3, -1] leans one way and is still split, so the two rules differ.
        """
        runs = ([row(facts.HELD_OUT, "list", 0, kept=33), row(facts.HELD_OUT, "list", 1, kept=29)]
                + [row(facts.HELD_OUT, "baseline", 0, kept=30),
                   row(facts.HELD_OUT, "baseline", 1, kept=30)])
        result = compare.paired(runs, facts.HELD_OUT, "list")
        self.assertEqual(result["diffs"], [3, -1])
        self.assertNotEqual(statistics.mean(result["diffs"]), 0)
        self.assertFalse(result["consistent"])

    def test_a_clean_sweep_is_called_consistent(self):
        runs = ([row(facts.HELD_OUT, "list", r, kept=34) for r in range(3)]
                + [row(facts.HELD_OUT, "baseline", r, kept=30) for r in range(3)])
        result = compare.paired(runs, facts.HELD_OUT, "list")
        self.assertTrue(result["consistent"])
        self.assertEqual(result["mean_facts"], 4)

    def test_repeats_present_for_only_one_prompt_are_dropped_not_paired_with_nothing(self):
        runs = ([row(facts.HELD_OUT, "list", r, kept=34) for r in range(4)]
                + [row(facts.HELD_OUT, "baseline", r, kept=30) for r in range(2)])
        self.assertEqual(compare.paired(runs, facts.HELD_OUT, "list")["n"], 2)


class TheTemperatureArmsDoNotMix(unittest.TestCase):
    def test_a_sampled_run_does_not_land_in_the_greedy_summary(self):
        runs = ([row(facts.HELD_OUT, "list", r, kept=34) for r in range(3)]
                + [row(facts.HELD_OUT, "list", r, kept=10, temperature=0.8) for r in range(3)])
        greedy = compare.summarise(runs, facts.HELD_OUT, 0.0)
        self.assertEqual(greedy[0]["n"], 3)
        self.assertAlmostEqual(greedy[0]["survival"], 34 / 38)

    def test_a_row_with_no_temperature_recorded_counts_as_greedy(self):
        """The first recorded file predates the field, and dropping it would lose the headline."""
        legacy = row(facts.HELD_OUT, "list")
        del legacy["temperature"]
        self.assertEqual(compare.temperature_of(legacy), 0.0)


class GreedyDecodingDidNotReproduce(unittest.TestCase):
    """The assumption this project started with, contradicted by its own data.

    Temperature 0 with a fixed seed is supposed to be deterministic. Four identical calls returned
    two distinct texts alternating in a two-cycle. This test pins that to the recorded runs so the
    claim in the README cannot drift away from the evidence.
    """

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_some_prompt_produced_more_than_one_summary_at_temperature_zero(self):
        varied = []
        for which in (facts.DEVELOPMENT, facts.HELD_OUT):
            for entry in compare.summarise(RUNS, which):
                texts = {r["summary"] for r in compare.rows_for(RUNS, which, entry["prompt"])}
                if len(texts) > 1:
                    varied.append(f"{which}/{entry['prompt']}: {len(texts)} distinct summaries")
        self.assertTrue(varied, "every prompt returned one text, so decoding did reproduce "
                                "and the README's claim is wrong")

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_the_spread_is_reported_rather_than_suppressed(self):
        for entry in compare.summarise(RUNS, facts.HELD_OUT):
            with self.subTest(prompt=entry["prompt"]):
                self.assertTrue(entry["spread_is_meaningful"])

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_at_least_one_prompt_shows_real_spread_in_its_score(self):
        """Distinct texts that all score the same would not threaten a single-run comparison."""
        spreads = [e["survival_max"] - e["survival_min"]
                   for which in (facts.DEVELOPMENT, facts.HELD_OUT)
                   for e in compare.summarise(RUNS, which)]
        self.assertGreater(max(spreads), 0.0)

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_the_reported_standard_deviation_is_computed_and_not_a_zero(self):
        """A hardcoded zero passes every test that only reads min and max."""
        sds = [e["survival_sd"] for which in (facts.DEVELOPMENT, facts.HELD_OUT)
               for t in compare.temperatures(RUNS)
               for e in compare.summarise(RUNS, which, t)]
        self.assertGreater(max(sds), 0.0)

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_the_sampled_arm_is_more_variable_than_the_greedy_one(self):
        """If sampling did not widen the spread, one of the two arms is not what it says."""
        if 0.8 not in compare.temperatures(RUNS):
            self.skipTest("no sampled arm recorded")
        def mean_sd(t):
            rows = compare.summarise(RUNS, facts.HELD_OUT, t)
            return statistics.mean(e["survival_sd"] for e in rows)
        self.assertGreater(mean_sd(0.8), mean_sd(0.0))


class TheOverfittingTableComparesTheTwoSets(unittest.TestCase):
    def test_a_prompt_is_scored_on_both_sets_or_left_out(self):
        runs = ([row(facts.DEVELOPMENT, "list", r, kept=38) for r in range(2)]
                + [row(facts.DEVELOPMENT, "no-brevity", r) for r in range(2)]
                + [row(facts.HELD_OUT, "list", r, kept=19) for r in range(2)])
        table = {e["prompt"]: e for e in compare.overfitting(runs)}
        self.assertIn("list", table)
        self.assertNotIn("no-brevity", table)
        self.assertAlmostEqual(table["list"]["drop"], 0.5)

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_the_development_winner_is_recorded_even_when_it_is_not_the_held_out_winner(self):
        table = compare.overfitting(RUNS)
        self.assertTrue(any(e["development_rank"] != e["held_out_rank"] for e in table),
                        "no prompt changed rank between the sets, which would make the held-out "
                        "set pointless")


class TheArithmeticIsConsistent(unittest.TestCase):
    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_every_recorded_survival_is_its_own_kept_over_total(self):
        for r in RUNS:
            with self.subTest(set=r["set"], prompt=r["prompt"], repeat=r["repeat"]):
                self.assertAlmostEqual(r["survival"], r["kept"] / r["total"])

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_every_category_breakdown_sums_to_the_total(self):
        for r in RUNS:
            total = sum(sum(b.values()) for b in r["per_category"].values())
            with self.subTest(set=r["set"], prompt=r["prompt"], repeat=r["repeat"]):
                self.assertEqual(total, r["total"])

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_the_mean_of_the_recorded_rows_is_what_summarise_reports(self):
        for which in (facts.DEVELOPMENT, facts.HELD_OUT):
            for entry in compare.summarise(RUNS, which):
                rows = compare.rows_for(RUNS, which, entry["prompt"])
                with self.subTest(which=which, prompt=entry["prompt"]):
                    self.assertAlmostEqual(entry["survival"],
                                           statistics.mean(r["survival"] for r in rows))


if __name__ == "__main__":
    unittest.main(verbosity=1)


class AnUndeclaredPromptDoesNotVanish(unittest.TestCase):
    """summarise walks the declared prompt list, so anything else is dropped without a word."""

    def test_a_prompt_nobody_declared_is_reported(self):
        runs = [row(facts.HELD_OUT, "some-prompt-nobody-declared", r) for r in range(3)]
        self.assertEqual(compare.summarise(runs, facts.HELD_OUT), [])
        self.assertEqual(compare.unknown_prompts(runs), ["some-prompt-nobody-declared"])

    @unittest.skipUnless(RUNS, "no recorded runs")
    def test_the_recorded_runs_contain_no_undeclared_prompt(self):
        self.assertEqual(compare.unknown_prompts(RUNS), [])
