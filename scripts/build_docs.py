"""Build docs/index.html and docs/measured.json from the recorded runs.

--check rebuilds into memory and compares against what is on disk, so a page that has drifted from
the data is a verify failure rather than something a reader discovers.

WHAT IS DELIBERATELY NOT PUBLISHED. Wall-clock seconds are recorded in the run files but not shown
here: they are a property of one machine under whatever else it was doing, and putting them beside
survival rates invites a reader to compare prompts on speed measurements that mean nothing. The
model name IS published, because the results are about that model and hiding it would make them
unattributable.
"""

from __future__ import annotations

import html
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from compactwell import compare, facts, harness, prompts

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"


def measured() -> dict:
    runs = harness.load_runs()
    out: dict = {"model": sorted({r["model"] for r in runs}),
                 "temperatures": compare.temperatures(runs),
                 "ceiling": compare.COMPACTION_CEILING,
                 "sets": {}, "overfitting": compare.overfitting(runs),
                 "prompts": [{"key": p.key, "label": p.label, "why": p.why,
                              "tuned": p.key in prompts.TUNED,
                              "text": p.template.replace("{body}", "<notes>")}
                             for p in prompts.PROMPTS]}
    for which in (facts.DEVELOPMENT, facts.HELD_OUT):
        block = {"temperature": {}}
        for temperature in compare.temperatures(runs):
            rows = compare.summarise(runs, which, temperature)
            if not rows:
                continue
            block["temperature"][str(temperature)] = [{
                "prompt": r["prompt"], "survival": round(r["survival"], 4),
                "survival_sd": round(r["survival_sd"], 4),
                "spread_is_meaningful": r["spread_is_meaningful"],
                "corrupted": round(r["corrupted"], 3),
                "compression": round(r["compression"], 4),
                "compacted": r["compacted"], "tuned": r["tuned"], "n": r["n"],
                "categories": {n: round(s["rate"], 4)
                               for n, s in compare.by_category(runs, which, r["prompt"],
                                                               temperature).items()},
            } for r in rows]
        out["sets"][which] = block
    return out


CSS = """
:root{--bg:#fbfbf9;--fg:#1b1b18;--dim:#6b6b62;--line:#e0e0d8;--good:#2f6b3f;--warn:#8a5a12}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--fg);font:16px/1.55 -apple-system,BlinkMacSystemFont,
"Segoe UI",Roboto,sans-serif;margin:0;padding:2.5rem 1.25rem 5rem}
main{max-width:60rem;margin:0 auto}
h1{font-size:1.85rem;margin:0 0 .35rem;letter-spacing:-.02em}
h2{font-size:1.15rem;margin:2.75rem 0 .6rem;letter-spacing:-.01em}
p.lede{color:var(--dim);margin:0 0 2rem;max-width:44rem}
p{max-width:44rem}
table{border-collapse:collapse;width:100%;font-size:.9rem;margin:.5rem 0 1rem}
th,td{text-align:right;padding:.42rem .55rem;border-bottom:1px solid var(--line)}
th:first-child,td:first-child{text-align:left;font-variant-numeric:tabular-nums}
th{color:var(--dim);font-weight:600;font-size:.78rem;text-transform:uppercase;
letter-spacing:.04em}
td{font-variant-numeric:tabular-nums}
tr.tuned td{color:var(--warn)}
tr.excluded td{color:var(--dim);text-decoration:line-through}
.bar{display:inline-block;height:.55rem;background:var(--good);border-radius:1px;
vertical-align:middle}
.note{color:var(--dim);font-size:.85rem;max-width:44rem}
code{background:#efefe8;padding:.1rem .3rem;border-radius:3px;font-size:.86em}
pre{background:#efefe8;padding:.8rem 1rem;border-radius:5px;overflow-x:auto;font-size:.82rem;
max-width:100%}
.wrap{overflow-x:auto}
@media (prefers-color-scheme:dark){
:root{--bg:#16160f;--fg:#e8e8de;--dim:#9a9a8c;--line:#33332a;--good:#7fc08d;--warn:#d8a94a}
}
"""


def table(rows: list, ceiling: float) -> str:
    best = max((r["survival"] for r in rows if r["compacted"] and not r["tuned"]), default=0)
    out = ['<div class="wrap"><table><thead><tr><th>prompt</th><th>survival</th>'
           '<th>sd</th><th>corrupted</th><th>size</th><th></th></tr></thead><tbody>']
    for r in rows:
        cls = "tuned" if r["tuned"] else ("excluded" if not r["compacted"] else "")
        sd = f"{r['survival_sd']:.3f}" if r["spread_is_meaningful"] else "&ndash;"
        width = round(r["survival"] * 160)
        note = " *" if r["tuned"] else (" (did not compact)" if not r["compacted"] else "")
        out.append(
            f'<tr class="{cls}"><td>{html.escape(r["prompt"])}{note}</td>'
            f'<td>{r["survival"]:.1%}</td><td>{sd}</td>'
            f'<td>{r["corrupted"]:.1f}</td><td>{r["compression"]:.2f}</td>'
            f'<td><span class="bar" style="width:{width}px"></span></td></tr>')
    out.append("</tbody></table></div>")
    return "".join(out)


def page(data: dict) -> str:
    dev = data["sets"][facts.DEVELOPMENT]["temperature"]
    held = data["sets"][facts.HELD_OUT]["temperature"]
    greedy = str(compare.GREEDY)
    parts = [
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">",
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">",
        "<title>compactwell</title><style>", CSS, "</style></head><body><main>",
        "<h1>compactwell</h1>",
        "<p class=\"lede\">Which compaction prompt loses least, measured against a held-out fact "
        "set the prompts were never tuned on. Model: ",
        html.escape(", ".join(data["model"])), ".</p>",

        "<h2>Held out, which is the answer</h2>",
        "<p>These facts were written after every prompt was frozen, and are different in shape: "
        "longer statements, numbers with units and decimals, two-word names, and negations "
        "phrased eight ways rather than three.</p>",
        table(held.get(greedy, []), data["ceiling"]),

        "<h2>Development, which is not</h2>",
        "<p>The set the prompts were written against. A prompt naming the five categories being "
        "counted has an advantage here that means nothing.</p>",
        table(dev.get(greedy, []), data["ceiling"]),

        "<h2>How far each prompt moves between the two</h2>",
        '<div class="wrap"><table><thead><tr><th>prompt</th><th>development</th>'
        '<th>held out</th><th>drop</th><th>rank</th></tr></thead><tbody>',
    ]
    for row in data["overfitting"]:
        cls = "tuned" if row["tuned"] else ""
        mark = " *" if row["tuned"] else ""
        parts.append(
            f'<tr class="{cls}"><td>{html.escape(row["prompt"])}{mark}</td>'
            f'<td>{row["development"]:.1%}</td><td>{row["held_out"]:.1%}</td>'
            f'<td>{row["drop"]:+.1%}</td>'
            f'<td>{row["development_rank"]} &rarr; {row["held_out_rank"]}</td></tr>')
    parts.append("</tbody></table></div>")
    parts.append('<p class="note">* written while looking at the development categories, so its '
                 'development score is a measurement of how it was written.</p>')

    parts.append("<h2>Which kind of fact each prompt drops</h2>")
    parts.append('<div class="wrap"><table><thead><tr><th>prompt</th>'
                 + "".join(f"<th>{html.escape(n)}</th>" for n in facts.CATEGORIES)
                 + "</tr></thead><tbody>")
    for r in held.get(greedy, []):
        cls = "tuned" if r["tuned"] else ""
        parts.append(f'<tr class="{cls}"><td>{html.escape(r["prompt"])}</td>' + "".join(
            f'<td>{r["categories"][n]:.0%}</td>' for n in facts.CATEGORIES) + "</tr>")
    parts.append("</tbody></table></div>")

    parts.append("<h2>The prompts</h2>")
    for p in data["prompts"]:
        tag = "TUNED" if p["tuned"] else "untuned"
        parts.append(f'<p><strong>{html.escape(p["key"])}</strong> <span class="note">[{tag}] '
                     f'{html.escape(p["label"])}</span><br>'
                     f'<span class="note">{html.escape(p["why"])}</span></p>'
                     f'<pre>{html.escape(p["text"].strip())}</pre>')

    parts.append('<p class="note">Wall-clock timings are recorded but not published: they measure '
                 'one machine under whatever else it was doing, and beside a survival rate they '
                 'invite a comparison that means nothing.</p>')
    parts.append('<p class="note"><a href="measured.json">measured.json</a> &middot; '
                 '<a href="https://github.com/JesseRWeigel/compactwell">source</a></p>')
    parts.append("</main></body></html>")
    return "".join(parts)


def main() -> int:
    data = measured()
    page_text = page(data)
    json_text = json.dumps(data, indent=1, sort_keys=True)
    if "--check" in sys.argv:
        problems = []
        for name, wanted in (("index.html", page_text), ("measured.json", json_text)):
            path = DOCS / name
            if not path.exists():
                problems.append(f"{name} does not exist")
            elif path.read_text() != wanted:
                problems.append(f"{name} does not match the recorded runs")
        if problems:
            for line in problems:
                print(f"FAIL {line}")
            return 1
        rows = sum(len(v) for block in data["sets"].values()
                   for v in block["temperature"].values())
        print(f"   the page matches the recorded runs exactly ({rows} summary rows)")
        return 0
    DOCS.mkdir(exist_ok=True)
    (DOCS / "index.html").write_text(page_text)
    (DOCS / "measured.json").write_text(json_text)
    print(f"wrote docs/index.html ({len(page_text)} chars) and docs/measured.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
