"""Run every prompt against both fact sets and write the results to data/runs/."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from compactwell import facts, harness

model = sys.argv[1] if len(sys.argv) > 1 else harness.DEFAULT_MODEL
repeats = int(sys.argv[2]) if len(sys.argv) > 2 else 3
temperature = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
tag = sys.argv[4] if len(sys.argv) > 4 else ""

# Repeats at temperature 0 are copies, not samples. Greedy decoding ignores the seed, so the five
# runs are byte identical and their spread is zero by construction rather than by stability. The
# spread that means anything comes from the arm that actually samples.
options = dict(harness.DEFAULT_OPTIONS, temperature=temperature)

out = []
for which in (facts.DEVELOPMENT, facts.HELD_OUT):
    for row in harness.run_all(which, model=model, repeats=repeats, options=options):
        row["temperature"] = temperature
        keep = {k: v for k, v in row.items() if k != "verdicts"}
        keep["verdicts"] = row["verdicts"]
        out.append(keep)
        print(f"{which:12s} {row['prompt']:19s} r{row['repeat']} "
              f"kept {row['kept']:2d}/{row['total']}  corrupt {row['corrupted']}  "
              f"{row['seconds']:6.1f}s  x{row['compression']:.3f}", flush=True)
name = model.replace(":", "-").replace("/", "-") + (f"-{tag}" if tag else "")
dest = harness.RUNS / f"{name}.json"
dest.parent.mkdir(parents=True, exist_ok=True)
dest.write_text(json.dumps(out, indent=1))
print(f"\nwrote {dest} ({len(out)} rows)")
