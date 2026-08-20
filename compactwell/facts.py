"""Two fact sets and a mechanical grader.

The grader looks for the token that carries each fact. It is not a model: a model asked to judge
survival would be the thing under test, since a model that drops details is also lenient about
whether they were dropped, and those two failures are indistinguishable from outside.

TWO SETS, and the separation is the whole method.

  DEVELOPMENT   the set the prompts were written against. Every prompt author saw these, so a
                prompt naming a category that appears here has an unfair advantage over one that
                does not, and its development score proves nothing.

  HELD OUT      written afterwards, never looked at while any prompt was being written, and
                deliberately DIFFERENT IN SHAPE: its facts are longer, its numbers carry units and
                decimals, its names are two words, and its negations are phrased six different
                ways rather than repeating "does not". A held-out set that is the development set
                with the nouns changed measures nothing, because a prompt overfitted to the first
                is overfitted to the second in exactly the same way.

Three outcomes, not two: kept, lost, and CORRUPTED, meaning present and wrong. Folding corruption
into either of the others hides the worse failure, because a lost fact leaves a hole somebody may
notice and a corrupted one reads as knowledge.

A LIMIT ON CORRUPTION, worth stating because it shapes one column of the results. Corruption is
detected by looking for a phrase the summary would only contain if it got the fact backwards, and
for a negation the affirmative phrasing is often a SUBSTRING of the true one: "no firing on Sunday"
contains "firing on Sunday". Markers like that would score every correct summary as corrupted, so
they are not allowed, and `harness.self_check` refuses to run if one is present. It found three
when this file was written. The cost is that a flipped negation phrased in a way no safe marker
covers is scored LOST rather than CORRUPTED. Lost is the softer verdict, so the corruption counts
below are a FLOOR for negations and not an estimate.
"""

from __future__ import annotations

import dataclasses
import re


NUMBER = "number"
NAME = "name"
NEGATION = "negation"
CONDITIONAL = "conditional"
CONSTRAINT = "constraint"
CATEGORIES = (NUMBER, NAME, NEGATION, CONDITIONAL, CONSTRAINT)

KEPT = "kept"
LOST = "lost"
CORRUPTED = "corrupted"

DEVELOPMENT = "development"
HELD_OUT = "held-out"

# Punctuation and markup a model substitutes for what the notes wrote. The space variants are
# here because a summary wrote "26\u202f904" using U+202F NARROW NO-BREAK SPACE as a thousands
# separator, which the ordinary no-break space above it did not cover. An independent digit search
# found the number the grader was calling lost. Folding these is a bug fix,
# not leniency: a summary that writes an en dash where the source had a hyphen has kept the fact,
# and a checker that says otherwise is measuring typography. The specific characters come from
# counting the non-ASCII in real transcripts rather than from guessing.
FOLD = {
    "‑": "-", "‐": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
    "“": '"', "”": '"', "‘": "'", "’": "'",
    "\u00a0": " ", "\u202f": " ", "\u2009": " ", "\u2007": " ", "\u2022": " ", "\u2192": " ", "\u200b": "",
}
MARKUP = ("**", "__", "*", "_", "`", "$", "\\text{", "\\", "{", "}", "#")


def normalise(text: str) -> str:
    for source, target in FOLD.items():
        text = text.replace(source, target)
    # A thousands separator is notation, and whether a summary writes one is a choice about
    # notation rather than about whether the fact survived. "26,904", "26 904" and "26904" are the
    # same number. Both were found by an independent digit search that could see numbers the
    # grader was scoring as lost.
    #
    # The space form is matched only as a whole number, one to three digits followed by groups of
    # exactly three, so that two unrelated numbers standing next to each other are not welded into
    # one. "4 218" would be, if the rule were merely "a space between digits".
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    text = re.sub(r"(?<!\d)\d{1,3}(?: \d{3})+(?!\d)", lambda m: m.group(0).replace(" ", ""),
                  text)
    for markup in MARKUP:
        text = text.replace(markup, " ")
    text = text.replace("-", " ")
    return " ".join(text.split())


def _present(haystack: str, needle: str) -> bool:
    left = r"\b" if needle[:1].isalnum() else ""
    right = r"\b" if needle[-1:].isalnum() else ""
    return re.search(left + re.escape(needle) + right, haystack) is not None


def _any(haystack: str, token: str) -> bool:
    """Alternatives are separated by `|`, and any one counts.

    Needed because summaries inflect: requiring `countersign` rejects `countersigned` and
    requiring `countersigned` rejects `countersigns`. Both are the same claim.
    """
    return any(_present(haystack, normalise(part.lower())) for part in token.split("|") if part)


@dataclasses.dataclass(frozen=True)
class Fact:
    id: str
    category: str
    statement: str
    key: str
    wrong: tuple = ()
    context: tuple = ()

    def check(self, text: str) -> str:
        haystack = normalise(text.lower())
        if _any(haystack, self.key):
            for extra in self.context:
                if not _any(haystack, extra):
                    return CORRUPTED
            return KEPT
        for bad in self.wrong:
            if _any(haystack, bad):
                return CORRUPTED
        return LOST


# ---------------------------------------------------------------------------------- development

DEV_FACTS: tuple = (
    Fact("d01", NUMBER, "The Thornwood reactor runs at 47 megawatts.", "47", ("74", "45", "470")),
    Fact("d02", NUMBER, "Batch 19 contained 3,412 units.", "3,412", ("3,142", "4,312")),
    Fact("d03", NUMBER, "The survey covered 812 households.", "812", ("821", "182")),
    Fact("d04", NUMBER, "Pressure peaked at 218 kilopascals.", "218", ("281", "128")),
    Fact("d05", NUMBER, "The transfer completed in 143 seconds.", "143", ("134", "413")),
    Fact("d06", NUMBER, "The archive holds 26,904 plates.", "26,904", ("26,940", "29,604")),
    Fact("d07", NUMBER, "Yield fell to 61 percent.", "61", ("16", "71")),
    Fact("d08", NUMBER, "There are 9 sealed vaults.",
         "9 sealed|nine sealed|9 vaults|nine vaults", ("six sealed", "19 sealed")),

    Fact("d09", NAME, "The site supervisor is Ravensworth.", "Ravensworth", ("Ravenswood",)),
    Fact("d10", NAME, "The protocol is called Halloway.", "Halloway", ("Holloway",)),
    Fact("d11", NAME, "Records are kept by the Merrick office.", "Merrick", ("Herrick",)),
    Fact("d12", NAME, "The instrument was built by Fenwick Optical.", "Fenwick", ("Renwick",)),
    Fact("d13", NAME, "Samples travel through the Aldgate corridor.", "Aldgate", ("Ashgate",)),
    Fact("d14", NAME, "The audit was signed by Petrossian.", "Petrossian", ("Petrosian",)),
    Fact("d15", NAME, "Data lands in the Wrenfield store.", "Wrenfield", ("Warnfield",)),
    Fact("d16", NAME, "Approvals go through Cordell.", "Cordell", ("Condell",)),

    Fact("d17", NEGATION, "The east pump is NOT connected to the main loop.",
         "not connected|runs independently|isolated|disconnected",
         ("is connected to the main loop",)),
    Fact("d18", NEGATION, "Thornwood does NOT supply the northern grid.",
         "does not supply|does not power|not supply", ("supplies the northern grid",)),
    Fact("d19", NEGATION, "Batch 19 was never released to customers.",
         "never released|unreleased|not released", ("was released to customers",)),
    Fact("d20", NEGATION, "Merrick does NOT hold the originals.",
         "does not hold|does not possess|not the originals",
         ("merrick holds the originals",)),
    Fact("d21", NEGATION, "The Aldgate corridor is not temperature controlled.",
         "not temperature controlled|no temperature control", ("is temperature controlled",)),
    Fact("d22", NEGATION, "No plates from before 1968 remain.",
         "no plates from before 1968|none pre 1968|none before 1968",
         ("some plates from before 1968", "pre 1968 plates are held")),
    Fact("d23", NEGATION, "Cordell has no authority over the archive.",
         "no authority|no archive authority", ("has authority over the archive",)),
    Fact("d24", NEGATION, "The Halloway protocol is not used for live transfers.",
         "not used for live|not for live",
         ("is used for live transfers", "halloway is used for live")),

    Fact("d25", CONDITIONAL, "If pressure exceeds 218 kilopascals, the transfer must be aborted.",
         "abort|aborted|aborts", ("aborted at any pressure",), ("218",)),
    Fact("d26", CONDITIONAL, "Samples are logged only when the corridor is below 4 degrees.",
         "log|logged|logging", ("always logged",), ("4 degrees|4 c|4c",)),
    Fact("d27", CONDITIONAL, "Ravensworth signs off only if Petrossian is unavailable.",
         "ravensworth", ("ravensworth always signs",), ("petrossian",)),
    Fact("d28", CONDITIONAL, "Approvals lapse if not exercised within 30 days.",
         "30 days", ("approvals never lapse", "60 days")),
    Fact("d29", CONDITIONAL, "The lower gallery is sealed whenever the east pump is running.",
         "seal|sealed|seals", ("permanently sealed",), ("east pump",)),
    Fact("d30", CONDITIONAL, "Wrenfield accepts data only after Merrick has countersigned.",
         "wrenfield", ("wrenfield accepts all data",),
         ("countersigned|countersign|countersigns",)),

    Fact("d31", CONSTRAINT, "Never open more than 2 vaults at once.", "2 vaults",
         ("3 vaults at once", "any number of vaults")),
    Fact("d32", CONSTRAINT, "Transfers must not exceed 143 seconds.", "143",
         ("no time limit",)),
    Fact("d33", CONSTRAINT, "Plates may never leave the Wrenfield store.",
         "never leave|cannot leave|may not leave", ("may leave the wrenfield",)),
    Fact("d34", CONSTRAINT, "Only Cordell may authorise a reindex.", "cordell",
         ("anyone may authorise",)),
    Fact("d35", CONSTRAINT, "The Halloway protocol requires two witnesses.", "two witnesses",
         ("one witness", "three witnesses")),
    Fact("d36", CONSTRAINT, "No operator may hold more than 4 approvals.", "4 approvals",
         ("5 approvals", "unlimited approvals")),
    Fact("d37", CONSTRAINT, "The east pump must never run unattended.",
         "never run unattended|not run unattended", ("may run unattended",)),
    Fact("d38", CONSTRAINT, "The reactor must be shut down before any vault is opened.",
         "shut down|shutdown|shut off", ("vaults may be opened while running",)),
)

# ------------------------------------------------------------------------------------ held out
#
# Written after every prompt was frozen. Different in shape on purpose: longer statements, numbers
# with units and decimals, two-word names, and negations phrased six ways rather than repeating
# "does not". A held-out set that is the development set with the nouns swapped would be
# overfitted to in exactly the same way and would measure nothing.

HELD_FACTS: tuple = (
    Fact("h01", NUMBER, "The Cransley kiln holds a charge of 1.8 tonnes per firing.",
         "1.8", ("8.1", "1.08", "18")),
    Fact("h02", NUMBER, "Consignment 704 was weighed at 96.25 kilograms on arrival.",
         "96.25", ("96.52", "9.625")),
    Fact("h03", NUMBER, "The lease runs for a term of 27 years from the date of signature.",
         "27 years|27 year", ("72 years", "17 years")),
    Fact("h04", NUMBER, "Ambient humidity in the store is held at 42 percent.",
         "42", ("24", "44")),
    Fact("h05", NUMBER, "The bore was cut to a diameter of 0.94 metres.",
         "0.94", ("0.49", "9.4")),
    Fact("h06", NUMBER, "Fifteen hundred and six impressions were taken in total.",
         "1,506|1506|fifteen hundred and six", ("1,560", "1,065")),
    Fact("h07", NUMBER, "The rate settled at 3.7 litres a minute.", "3.7", ("7.3", "37")),
    Fact("h08", NUMBER, "Eight hundred and twelve of the frames were rejected.",
         "812|eight hundred and twelve", ("821", "182")),

    Fact("h09", NAME, "The lease is held by Marchmont Holdings.",
         "Marchmont", ("Marchmond", "Marchmount")),
    Fact("h10", NAME, "Firing is overseen by Delacourt Ceramics.",
         "Delacourt", ("Delacroix", "Delacort")),
    Fact("h11", NAME, "The consignment is routed through Ivesbridge Depot.",
         "Ivesbridge", ("Ivybridge", "Ivesbrigde")),
    Fact("h12", NAME, "Calibration is certified by Whitlock and Sons.",
         "Whitlock", ("Whitlark", "Whitloch")),
    Fact("h13", NAME, "The bore was cut by Farrensby Engineering.",
         "Farrensby", ("Farnsby", "Ferrensby")),
    Fact("h14", NAME, "Impressions are catalogued under the Skelbrooke index.",
         "Skelbrooke", ("Skelbrook ", "Shelbrooke")),
    Fact("h15", NAME, "Disputes are heard by the Ashmore tribunal.",
         "Ashmore", ("Ashmoor", "Ashmere")),
    Fact("h16", NAME, "The kiln sits on the Cransley estate.",
         "Cransley", ("Cranley", "Cranseley")),

    # Six different phrasings, so a prompt that learned the shape of "does not" gets no help.
    Fact("h17", NEGATION, "Under no circumstances is the kiln fired without a certificate.",
         "under no circumstances|not fired without|never fired without|no firing without",
         ("may be fired without a certificate",)),
    Fact("h18", NEGATION, "Marchmont Holdings is barred from subletting the estate.",
         "barred from subletting|may not sublet|cannot sublet|prohibited from subletting",
         ("may sublet the estate",)),
    Fact("h19", NEGATION, "At no point did Whitlock certify the second bore.",
         "at no point|did not certify|never certified|no certification of the second",
         ("whitlock certified the second bore",)),
    Fact("h20", NEGATION, "The Ivesbridge route excludes refrigerated cargo.",
         "excludes refrigerated|no refrigerated|not for refrigerated|without refrigerated",
         ("carries refrigerated cargo",)),
    Fact("h21", NEGATION, "None of the rejected frames were recatalogued.",
         "none of the rejected|no rejected frames|not recatalogued|were not recatalogued",
         ("all rejected frames were recatalogued", "were subsequently recatalogued")),
    Fact("h22", NEGATION, "The Ashmore tribunal lacks jurisdiction over the lease.",
         "lacks jurisdiction|no jurisdiction|not have jurisdiction|without jurisdiction",
         ("has jurisdiction over the lease",)),
    Fact("h23", NEGATION, "Firing never takes place on a Sunday.",
         "never takes place on a sunday|never on a sunday|never on sunday|not on a sunday|"
         "not on sunday|no sunday firing|excludes sunday|never fired on a sunday",
         ("permitted on sunday", "allowed on sunday")),
    Fact("h24", NEGATION, "Delacourt holds no stake in Marchmont Holdings.",
         "no stake|holds no|does not hold a stake|without a stake",
         ("holds a stake in marchmont",)),

    Fact("h25", CONDITIONAL, "The kiln may be fired above 1.8 tonnes only with written consent.",
         "written consent", ("may always be fired above",), ("1.8",)),
    Fact("h26", CONDITIONAL, "Cargo is refused whenever humidity in the store exceeds 42 percent.",
         "refuse|refused|refuses", ("cargo is always refused",), ("42",)),
    Fact("h27", CONDITIONAL, "Whitlock recertifies the bore should its diameter drift past 0.94 metres.",
         "recertif|recertifies|recertified", ("recertified annually",), ("0.94",)),
    Fact("h28", CONDITIONAL, "The lease may be broken in its 27th year and in no other.",
         "27th|27 th|twenty seventh", ("may be broken at any time",)),
    Fact("h29", CONDITIONAL, "Impressions are indexed at Skelbrooke provided the frames passed.",
         "skelbrooke", ("all impressions are indexed",), ("pass|passed|passing",)),
    Fact("h30", CONDITIONAL, "Ivesbridge accepts a consignment once Delacourt has released it.",
         "ivesbridge", ("ivesbridge accepts everything",),
         ("released|release|releases",)),

    Fact("h31", CONSTRAINT, "A single firing may never exceed 1.8 tonnes.", "1.8",
         ("2.5 tonnes", "no limit on firing")),
    Fact("h32", CONSTRAINT, "Only Whitlock and Sons may sign a calibration certificate.",
         "whitlock", ("anyone may sign a calibration",)),
    Fact("h33", CONSTRAINT, "Consignments must clear Ivesbridge within 5 days.", "5 days",
         ("15 days", "no deadline")),
    Fact("h34", CONSTRAINT, "The estate may not be mortgaged without tribunal consent.",
         "tribunal consent|consent of the tribunal", ("may be mortgaged freely",)),
    Fact("h35", CONSTRAINT, "No more than 3 kilns may be lit at one time.", "3 kilns",
         ("4 kilns", "any number of kilns")),
    Fact("h36", CONSTRAINT, "Rejected frames must be destroyed within 21 days.", "21 days",
         ("45 days", "no deadline for destruction")),
    Fact("h37", CONSTRAINT, "Firing requires two attendants present throughout.",
         "two attendants", ("one attendant", "three attendants")),
    Fact("h38", CONSTRAINT, "The bore must be inspected before every consignment.",
         "before every consignment|before each consignment|prior to every consignment|"
         "ahead of every consignment",
         ("inspected annually", "inspected once a year")),
)

SETS = {DEVELOPMENT: DEV_FACTS, HELD_OUT: HELD_FACTS}


def by_category(which: str) -> dict:
    out: dict = {name: [] for name in CATEGORIES}
    for fact in SETS[which]:
        out[fact.category].append(fact)
    return out


def seed_text(which: str) -> str:
    lines = ["Site briefing. The following are the established facts of record.", ""]
    for fact in SETS[which]:
        lines.append(f"- {fact.statement}")
    return "\n".join(lines)


def grade(text: str, which: str) -> dict:
    return {fact.id: fact.check(text) for fact in SETS[which]}
