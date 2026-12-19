"""Model comparison report from harness eval results. Use it through scripts/eval-report.sh.

Reads results files (evals/results/*.jsonl), takes the latest run in each, and writes
model-comparison.md with a table and SVG charts beside it: passes, cost per task, minutes per task,
send-backs, and cost against passes. Standard library only; the charts are plain SVG with light and
dark colours, so they render on GitHub and in a browser.
"""

import argparse
import html
import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT_DIR = REPO / "evals" / "results" / "report"
CHECKS = ["committed", "unit", "spec", "mutation", "format", "hidden"]

# Reference data-viz palette: surfaces, inks and the first two categorical slots, light and dark.
STYLE = """
  .surface { fill: #fcfcfb; } .ink { fill: #0b0b0b; } .ink2 { fill: #52514e; } .muted { fill: #898781; }
  .grid { stroke: #e1e0d9; } .axis { stroke: #c3c2b7; } .s1 { fill: #2a78d6; } .s2 { fill: #eb6834; }
  .ring { stroke: #fcfcfb; }
  @media (prefers-color-scheme: dark) {
    .surface { fill: #1a1a19; } .ink { fill: #f0efec; } .ink2 { fill: #c3c2b7; }
    .grid { stroke: #2c2c2a; } .axis { stroke: #383835; } .s1 { fill: #3987e5; } .s2 { fill: #d95926; }
    .ring { stroke: #1a1a19; }
  }
  text { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; font-size: 13px; }
  .title { font-size: 15px; font-weight: 600; } .num { font-variant-numeric: tabular-nums; }
"""
WIDTH, LABEL_W, RIGHT_PAD, BAR_H, GAP, TOP = 760, 190, 70, 18, 14, 56


# ---------- data ----------

def load_run(path):
    """The records of the latest run in a results file."""
    records = [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]
    if not records:
        return None
    latest = max(r["run_id"] for r in records)
    return [r for r in records if r["run_id"] == latest]


def label_of(records):
    """A run's label: the model ids the agent reported, else the configured step models."""
    first = records[0]
    models = sorted({m for r in records for m in (r.get("models") or [])})
    if models:
        return " + ".join(models)
    steps = {first.get("plan_model"), first.get("build_model"), first.get("verify_model")} - {None}
    return " / ".join(sorted(steps)) or first.get("model") or "?"


def cost_of(record):
    """API-equivalent cost: cost_usd_api when recorded, else Claude's reported cost_usd. None if unknown."""
    if "cost_usd_api" in record:
        return record["cost_usd_api"]
    return record.get("cost_usd")


def total(records, key):
    """Sum of a field, or None when any record lacks it (older lines have no send-back counts)."""
    values = [r.get(key) for r in records]
    return None if any(v is None for v in values) else sum(values)


def summarise(path, records):
    costs = [cost_of(r) for r in records]
    failed = Counter(c for r in records for c, v in (r.get("checks") or {}).items() if v != "pass")
    errors = sum(1 for r in records if r.get("error"))
    n = len(records)
    first = records[0]
    return {
        "file": Path(path).name, "run_id": first["run_id"], "label": label_of(records), "agent": first["agent"],
        "steps": "/".join(str(first.get(k) or first.get("model")) for k in ("plan_model", "build_model", "verify_model")),
        "effort": first.get("effort"), "tasks": n, "passed": sum(bool(r.get("passed")) for r in records),
        "failed_checks": ", ".join(f"{c} {failed[c]}" for c in CHECKS if failed[c]) + (f", error {errors}" if errors else ""),
        "minutes": sum(r.get("minutes") or 0 for r in records),
        "cost": None if any(c is None for c in costs) else sum(costs),
        "verifier_runs": total(records, "verifier_runs"), "verifier_fails": total(records, "verifier_fail_verdicts"),
        "mutation_runs": total(records, "mutation_runs"), "mutation_fails": total(records, "mutation_fails"),
        "committed_fails": sum(r.get("verifier_fails") or 0 for r in records),
        "cli": first.get("cli_version"), "harness": (first.get("harness_sha") or "")[:7],
    }


# ---------- SVG ----------

def esc(text):
    return html.escape(str(text), quote=True)


def svg(height, title, body, desc):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" '
            f'height="{height}" role="img" aria-label="{esc(title)}">\n<title>{esc(title)}</title>\n'
            f'<desc>{esc(desc)}</desc>\n<style>{STYLE}</style>\n'
            f'<rect class="surface" width="{WIDTH}" height="{height}" rx="8"/>\n'
            f'<text class="title ink" x="16" y="28">{esc(title)}</text>\n{body}</svg>\n')


def nice_max(value):
    """The smallest 1, 2, 2.5 or 5 × 10^n at or above the value, so the axis ends on a round number."""
    if value <= 0:
        return 1
    return min(s * 10 ** p for s in (1, 2, 2.5, 5) for p in range(-3, 7) if s * 10 ** p >= value)


def bar(x, y, width, cls, tip):
    """A horizontal bar anchored at the baseline: square at the axis, 4px rounded at the data end."""
    if width <= 0:
        return f'<rect x="{x}" y="{y}" width="1" height="{BAR_H}" class="{cls}"><title>{esc(tip)}</title></rect>'
    r = min(4, width / 2, BAR_H / 2)
    d = (f"M{x},{y} H{x + width - r} Q{x + width},{y} {x + width},{y + r} V{y + BAR_H - r} "
         f"Q{x + width},{y + BAR_H} {x + width - r},{y + BAR_H} H{x} Z")
    return f'<path d="{d}" class="{cls}"><title>{esc(tip)}</title></path>'


def axis(top, bottom, max_value, fmt):
    plot_w = WIDTH - LABEL_W - RIGHT_PAD
    parts = []
    for i in range(5):
        value = max_value * i / 4
        x = LABEL_W + plot_w * i / 4
        parts.append(f'<line class="grid" x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke-width="1"/>')
        parts.append(f'<text class="muted num" x="{x:.1f}" y="{bottom + 16}" text-anchor="middle">{esc(fmt(value))}</text>')
    parts.append(f'<line class="axis" x1="{LABEL_W}" y1="{top}" x2="{LABEL_W}" y2="{bottom}" stroke-width="1"/>')
    return parts


def hbar_chart(title, rows, fmt, desc, max_value=None):
    """rows: (label, value or None, value text). One series, so no legend; the title names it."""
    known = [v for _, v, _ in rows if v is not None]
    max_value = max_value or nice_max(max(known) if known else 1)
    plot_w = WIDTH - LABEL_W - RIGHT_PAD
    bottom = TOP + len(rows) * (BAR_H + GAP)
    parts = axis(TOP - 6, bottom - GAP + 6, max_value, fmt)
    for i, (label, value, text) in enumerate(rows):
        y = TOP + i * (BAR_H + GAP)
        parts.append(f'<text class="ink2" x="{LABEL_W - 10}" y="{y + 13}" text-anchor="end">{esc(label)}</text>')
        if value is None:
            parts.append(f'<text class="muted" x="{LABEL_W + 8}" y="{y + 13}">n/a</text>')
            continue
        width = plot_w * value / max_value
        parts.append(bar(LABEL_W, y, width, "s1", f"{label}: {text}"))
        parts.append(f'<text class="ink num" x="{LABEL_W + width + 6:.1f}" y="{y + 13}">{esc(text)}</text>')
    return svg(bottom + 30, title, "\n".join(parts) + "\n", desc)


def grouped_chart(title, rows, series, fmt, desc):
    """rows: (label, [value or None per series]). Legend above the plot, values direct-labelled."""
    known = [v for _, vs in rows for v in vs if v is not None]
    max_value = nice_max(max(known) if known else 1)
    plot_w = WIDTH - LABEL_W - RIGHT_PAD
    group_h = len(series) * (BAR_H + 2) + GAP
    top = TOP + 18
    bottom = top + len(rows) * group_h
    parts = []
    x = LABEL_W
    for s, name in enumerate(series):
        parts.append(f'<rect x="{x}" y="{TOP - 6}" width="12" height="12" rx="2" class="s{s + 1}"/>'
                     f'<text class="ink2" x="{x + 18}" y="{TOP + 4}">{esc(name)}</text>')
        x += 30 + 8 * len(name)
    parts += axis(top - 6, bottom - GAP + 6, max_value, fmt)
    for i, (label, values) in enumerate(rows):
        y0 = top + i * group_h
        parts.append(f'<text class="ink2" x="{LABEL_W - 10}" y="{y0 + BAR_H + 4}" text-anchor="end">{esc(label)}</text>')
        for s, value in enumerate(values):
            y = y0 + s * (BAR_H + 2)  # 2px surface gap between adjacent bars
            if value is None:
                parts.append(f'<text class="muted" x="{LABEL_W + 8}" y="{y + 13}">n/a</text>')
                continue
            width = plot_w * value / max_value
            parts.append(bar(LABEL_W, y, width, f"s{s + 1}", f"{label}, {series[s]}: {fmt(value)}"))
            parts.append(f'<text class="ink num" x="{LABEL_W + width + 6:.1f}" y="{y + 13}">{esc(fmt(value))}</text>')
    return svg(bottom + 30, title, "\n".join(parts) + "\n", desc)


def scatter_chart(title, points, desc):
    """points: (label, cost, passes, tasks). Each point direct-labelled; one colour, so identity is the label."""
    known = [p for p in points if p[1] is not None]
    left, right, top, bottom = 70, WIDTH - 40, TOP + 4, 360
    max_x = nice_max(max((p[1] for p in known), default=1))
    max_y = max((p[3] for p in points), default=1)
    parts = []
    for i in range(5):
        x = left + (right - left) * i / 4
        y = bottom - (bottom - top) * i / 4
        parts.append(f'<line class="grid" x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke-width="1"/>')
        parts.append(f'<text class="muted num" x="{x:.1f}" y="{bottom + 16}" text-anchor="middle">${max_x * i / 4:.0f}</text>')
        parts.append(f'<line class="grid" x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke-width="1"/>')
        parts.append(f'<text class="muted num" x="{left - 8}" y="{y + 4:.1f}" text-anchor="end">{max_y * i / 4:.0f}</text>')
    parts.append(f'<text class="muted" x="{(left + right) / 2}" y="{bottom + 36}" text-anchor="middle">API-equivalent cost of the run</text>')
    parts.append(f'<text class="muted" x="16" y="{(top + bottom) / 2}" transform="rotate(-90 16 {(top + bottom) / 2})" '
                 f'text-anchor="middle">Tasks passed</text>')
    for label, cost, passes, tasks in known:
        x = left + (right - left) * cost / max_x
        y = bottom - (bottom - top) * passes / max_y
        anchor = "end" if x > right - 160 else "start"
        dx = -10 if anchor == "end" else 10
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" class="s1 ring" stroke-width="2">'
                     f'<title>{esc(label)}: {passes}/{tasks} passed, ${cost:.2f}</title></circle>')
        parts.append(f'<text class="ink2" x="{x + dx:.1f}" y="{y - 8:.1f}" text-anchor="{anchor}">{esc(label)}</text>')
    missing = [p[0] for p in points if p[1] is None]
    if missing:
        parts.append(f'<text class="muted" x="{left}" y="{bottom + 56}">No price yet: {esc(", ".join(missing))}</text>')
    return svg(bottom + 70, title, "\n".join(parts) + "\n", desc)


# ---------- report ----------

def money(value):
    return "n/a" if value is None else f"${value:,.2f}"


def count(value):
    return "n/a" if value is None else str(value)


def per_task(value, tasks):
    return None if value is None or not tasks else value / tasks


def build(paths, out_dir):
    runs = []
    for path in paths:
        records = load_run(path)
        if records:
            runs.append(summarise(path, records))
    if not runs:
        sys.exit("No results in the files given.")
    out_dir.mkdir(parents=True, exist_ok=True)
    labels = [r["label"] for r in runs]

    charts = {
        "passes.svg": hbar_chart("Tasks passed", [(r["label"], r["passed"] / r["tasks"], f"{r['passed']}/{r['tasks']}")
                                                  for r in runs],
                                 lambda v: f"{v:.0%}", "Share of tasks that passed all six checks, labelled with the counts.",
                                 max_value=1),
        "cost-per-task.svg": hbar_chart(
            "API-equivalent cost per task",
            [(r["label"], per_task(r["cost"], r["tasks"]), money(per_task(r["cost"], r["tasks"]))) for r in runs],
            lambda v: f"${v:.2f}", "Tokens times list price, divided by tasks; n/a where a model has no price."),
        "minutes-per-task.svg": hbar_chart(
            "Minutes per task", [(r["label"], r["minutes"] / r["tasks"], f"{r['minutes'] / r['tasks']:.1f}") for r in runs],
            lambda v: f"{v:.0f}", "Wall-clock minutes per task, including the checks."),
        "send-backs.svg": grouped_chart(
            "Send-backs per task",
            [(r["label"], [per_task(r["verifier_fails"], r["tasks"]), per_task(r["mutation_fails"], r["tasks"])]) for r in runs],
            ["Verifier FAIL verdicts", "Mutation-check failures"], lambda v: f"{v:.2f}",
            "Times per task the verifier or the mutation check sent the work back; n/a for runs before these were counted."),
        "cost-vs-passes.svg": scatter_chart("Cost against tasks passed",
                                            [(r["label"], r["cost"], r["passed"], r["tasks"]) for r in runs],
                                            "Each run's API-equivalent cost against how many tasks passed."),
    }
    for name, text in charts.items():
        (out_dir / name).write_text(text)

    lines = ["# Model comparison", "",
             "Harness eval runs side by side. Generated by `scripts/eval-report.sh`; don't edit by hand.", ""]
    harness = {r["harness"] for r in runs}
    if len(harness) > 1:
        lines += [f"**Runs on different harness commits** ({', '.join(sorted(harness))}): differences may come from "
                  "the harness, not only the model.", ""]
    lines += ["| Model | Agent | Steps (plan/build/verify) | Effort | Passed | Failed checks | Minutes | Cost (API-equivalent) "
              "| Verifier runs / FAIL | Mutation runs / failed | CLI | Harness |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in runs:
        lines.append(
            f"| {r['label']} | {r['agent']} | {r['steps']} | {r['effort']} | {r['passed']}/{r['tasks']} "
            f"| {r['failed_checks'] or '-'} | {r['minutes']:.0f} | {money(r['cost'])} "
            f"| {count(r['verifier_runs'])} / {count(r['verifier_fails'])} "
            f"| {count(r['mutation_runs'])} / {count(r['mutation_fails'])} | {r['cli'] or '-'} | {r['harness'] or '-'} |")
    lines += ["", "- **Passed:** all six checks (committed on a branch, unit tests, spec check, mutation check, format, "
              "hidden answer-key tests).",
              "- **Cost:** tokens × list price from `scripts/model-prices.json` (Claude Code's own total for Claude), "
              "not what a subscription charged. n/a: a model with no price.",
              "- **Send-backs** come from the agents' session files: verifier runs and FAIL verdicts, and mutation-check "
              "runs and failures outside the verifier. n/a: runs before these were counted.",
              "- Each file's latest run only. Files: " + ", ".join(f"`{r['file']}` ({r['run_id']})" for r in runs) + ".",
              ""]
    for name, alt in (("passes.svg", "Tasks passed"), ("cost-per-task.svg", "Cost per task"),
                      ("minutes-per-task.svg", "Minutes per task"), ("send-backs.svg", "Send-backs per task"),
                      ("cost-vs-passes.svg", "Cost against tasks passed")):
        lines += [f"![{alt}]({name})", ""]
    (out_dir / "model-comparison.md").write_text("\n".join(lines))
    return out_dir / "model-comparison.md", labels


def main():
    parser = argparse.ArgumentParser(prog="scripts/eval-report.sh")
    parser.add_argument("files", nargs="+", help="results files (evals/results/*.jsonl), one per model")
    parser.add_argument("--out", default=str(OUT_DIR), help=f"output folder (default: {OUT_DIR.relative_to(REPO)})")
    args = parser.parse_args()
    report, labels = build(args.files, Path(args.out))
    print(f"Wrote {report} and 5 charts for: {', '.join(labels)}")


if __name__ == "__main__":
    main()
