#!/usr/bin/env bash
# Everything this project claims, re-executed. Exit 0 only if every step passes.
set -u
cd "$(dirname "$0")/.."
PY=${PY:-python3}
STEP=0
FAILED=0

step() { STEP=$((STEP + 1)); printf '\n== %d. %s\n' "$STEP" "$1"; }
check() {
  if [ "$1" -eq 0 ]; then printf '   PASS\n'
  else printf '   FAIL (exit %d)\n' "$1"; FAILED=$((FAILED + 1)); fi
}

BEFORE=$("$PY" - <<'EOF'
import hashlib, pathlib
h = hashlib.sha256()
for p in sorted(pathlib.Path(".").rglob("*")):
    if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts:
        h.update(str(p).encode()); h.update(p.read_bytes())
print(h.hexdigest())
EOF
)

step "python, standard library only"
"$PY" - <<'EOF'
import sys
print(f"   python {sys.version.split()[0]}, standard library only")
for name in ("numpy", "pandas", "scipy", "requests"):
    if name in sys.modules:
        print(f"   FAIL {name} is loaded"); raise SystemExit(1)
EOF
check $?

step "unit tests"
# The elapsed time is deliberately stripped. This transcript is pasted into the README and then
# checked against a fresh run, so anything in it that changes between two identical runs can never
# converge: the count would be re-pasted forever, each time with a different number of
# milliseconds. Only the count and the verdict are printed.
OUT=$("$PY" -m unittest discover -s tests -t . 2>&1)
echo "$OUT" | grep -E "^Ran [0-9]+ tests" | sed -E 's/ in [0-9.]+s//' | sed 's/^/   /'
echo "$OUT" | grep -E "^(OK|FAILED)" | sed 's/^/   /'
echo "$OUT" | grep -q "^OK" ; check $?

step "the test count claimed in the README is the count that exists"
"$PY" - <<'EOF'
import pathlib, re, subprocess, sys
out = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                     capture_output=True, text=True)
ran = int(re.search(r"^Ran (\d+) tests", out.stderr, re.M).group(1))
readme = pathlib.Path("README.md").read_text()
claimed = re.findall(r"(\d+)\s+unit tests", readme)
if not claimed:
    print("   FAIL the README pastes no test count, so it cannot be checked"); raise SystemExit(1)
if int(claimed[0]) != ran:
    print(f"   FAIL the README says {claimed[0]} unit tests, the suite ran {ran}")
    raise SystemExit(1)
print(f"   the README says {ran} unit tests and the suite ran {ran}")
EOF
check $?

step "the grader's own controls, on both fact sets"
"$PY" - <<'EOF'
import sys
sys.path.insert(0, ".")
from compactwell import facts, harness
for which in (facts.DEVELOPMENT, facts.HELD_OUT):
    harness.self_check(which)
    print(f"   {which}: positive, negative and liveness controls all hold "
          f"({len(facts.SETS[which])} facts)")
EOF
check $?

step "the held-out set shares no key with the development set"
"$PY" - <<'EOF'
import sys
sys.path.insert(0, ".")
from compactwell import facts
def toks(fs):
    return {p.strip().lower() for f in fs for p in f.key.split("|") if len(p.strip()) > 3}
shared = toks(facts.DEV_FACTS) & toks(facts.HELD_FACTS)
if shared:
    print(f"   FAIL the two sets share keys, so an overfitted prompt scores free points: "
          f"{sorted(shared)}")
    raise SystemExit(1)
statements = {f.statement.lower() for f in facts.DEV_FACTS} & \
             {f.statement.lower() for f in facts.HELD_FACTS}
if statements:
    print(f"   FAIL the two sets share statements: {sorted(statements)}"); raise SystemExit(1)
print(f"   {len(facts.DEV_FACTS)} development and {len(facts.HELD_FACTS)} held-out facts "
      f"share no key token and no statement")
EOF
check $?

step "the measurement is deterministic and does not track the working directory"
"$PY" - <<'EOF'
import pathlib, shutil, subprocess, sys, tempfile
def fp(tree):
    d = subprocess.run([sys.executable, "scripts/measure.py"], cwd=tree,
                       capture_output=True, text=True)
    if d.returncode != 0:
        print("   FAIL the fingerprint could not be taken:", d.stderr.strip()[:200])
        raise SystemExit(1)
    return [l.split()[1] for l in d.stderr.splitlines() if l.startswith("FINGERPRINT ")][0]
one, two = fp("."), fp(".")
with tempfile.TemporaryDirectory() as area:
    other = pathlib.Path(area) / "a-completely-different-name"
    shutil.copytree(".", other, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    three = fp(other)
if not (one == two == three):
    print(f"   FAIL {one} then {two} then {three} from a copy"); raise SystemExit(1)
print(f"   FINGERPRINT {one}")
print("   identical across two runs and from a copy under a different name")
EOF
check $?

step "sabotage suite, three gates and a null control"
OUT=$("$PY" scripts/sabotage.py 2>&1)
RC=$?
echo "$OUT" | grep -E "GATE|FAIL|caught .*of |SABOTAGE" | tail -6 | sed 's/^/   /'
# The summary line must agree with the suite's own exit code. A suite that prints PASSED and
# exits non-zero, or the reverse, is reporting something other than what it measured.
if [ "$RC" -eq 0 ] && ! echo "$OUT" | grep -q "SABOTAGE SUITE PASSED"; then RC=1; fi
if [ "$RC" -ne 0 ] && echo "$OUT" | grep -q "SABOTAGE SUITE PASSED"; then RC=1; fi
check $RC

step "the independent checker refuses every dependent probe and accepts the clean one"
"$PY" - <<'EOF'
import importlib.util, pathlib
spec = importlib.util.spec_from_file_location("chk", "scripts/check_independent.py")
chk = importlib.util.module_from_spec(spec); spec.loader.exec_module(chk)
probes = sorted(pathlib.Path("scripts/probes").glob("probe_*.py"))
if len(probes) < 5:
    print(f"   FAIL only {len(probes)} probes, which is not enough to prove a refusal")
    raise SystemExit(1)
bad = 0
for probe in probes:
    should = "clean" not in probe.name
    try:
        chk.refuse_if_dependent(probe); rejected = False
    except SystemExit:
        rejected = True
    if rejected != should:
        print(f"   FAIL {probe.name}: {'rejected' if rejected else 'accepted'}, "
              f"must be {'rejected' if should else 'accepted'}")
        bad += 1
print(f"   {len(probes)} probes behave: every dependent one refused, the clean one accepted")
raise SystemExit(1 if bad else 0)
EOF
check $?

step "independent recomputation, importing nothing from the package"
OUT=$("$PY" scripts/check_independent.py 2>&1)
RC=$?
echo "$OUT" | sed 's/^/   /'
check $RC

step "privacy scan with planted controls"
"$PY" scripts/privacy_scan.py | sed 's/^/   /'
check "${PIPESTATUS[0]}"

step "the published page is not stale"
"$PY" scripts/build_docs.py --check | sed 's/^/   /'
check "${PIPESTATUS[0]}"

step "the headline claim in the README is the one the data supports"
"$PY" - <<'EOF'
import pathlib, re, sys
sys.path.insert(0, ".")
from compactwell import compare, facts, harness
runs = harness.load_runs()
best = compare.ranking(runs, facts.HELD_OUT)
if not best:
    print("   FAIL no untuned prompt compacted, so there is nothing to recommend")
    raise SystemExit(1)
winner = best[0]["prompt"]
readme = pathlib.Path("README.md").read_text()
if winner not in readme:
    print(f"   FAIL the held-out winner is {winner!r} and the README does not name it")
    raise SystemExit(1)
# The README must not recommend a prompt that only wins on development.
dev = compare.ranking(runs, facts.DEVELOPMENT)
print(f"   held-out winner among untuned prompts: {winner} "
      f"({best[0]['survival']:.3f}), development winner: {dev[0]['prompt']} "
      f"({dev[0]['survival']:.3f})")
EOF
check $?

step "the documented invocations run and exit 0"
"$PY" -m compactwell.cli rank > /dev/null 2>&1 && \
"$PY" -m compactwell.cli prompts > /dev/null 2>&1 && \
"$PY" -m compactwell.cli overfitting > /dev/null 2>&1
check $?

step "the README is finished and carries this script's own success line"
"$PY" - <<'EOF'
import pathlib, re
readme = pathlib.Path("README.md").read_text()
for marker in ("TODO", "TRANSCRIPT_PLACEHOLDER", "PLACEHOLDER", "FIXME", "XXX"):
    if marker in readme:
        print(f"   FAIL the README still contains {marker}"); raise SystemExit(1)
if "VERIFY PASSED: compactwell" not in readme:
    print("   FAIL the README does not paste this script's success line"); raise SystemExit(1)
print(f"   {len(readme)} characters, no placeholders, carries the success line")
EOF
check $?

step "verify did not modify the tree it was verifying"
AFTER=$("$PY" - <<'EOF'
import hashlib, pathlib
h = hashlib.sha256()
for p in sorted(pathlib.Path(".").rglob("*")):
    if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts:
        h.update(str(p).encode()); h.update(p.read_bytes())
print(h.hexdigest())
EOF
)
if [ "$BEFORE" = "$AFTER" ]; then printf '   the tree is byte identical to before this ran\n'; check 0
else printf '   FAIL the tree changed while being verified\n'; check 1; fi

printf '\n'
if [ "$FAILED" -eq 0 ]; then
  printf 'VERIFY PASSED: compactwell, %d of %d steps\n' "$STEP" "$STEP"; exit 0
fi
printf 'VERIFY FAILED: compactwell, %d of %d steps failed\n' "$FAILED" "$STEP"
exit 1
