"""
Reads results/*.json (one file per platform, written by harness.run_benchmark)
and produces:
  - analysis/results_tables.md   (markdown tables, paste straight into README)
  - analysis/charts/*.png        (bar charts per metric)

Run after every platform has a results/<name>.json file.
"""
import glob
import json
import os

import matplotlib.pyplot as plt

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")
CHARTS_DIR = os.path.join(os.path.dirname(__file__), "charts")
OUT_MD = os.path.join(os.path.dirname(__file__), "results_tables.md")


def load_results():
    results = {}
    for path in glob.glob(os.path.join(RESULTS_DIR, "*.json")):
        with open(path) as f:
            data = json.load(f)
            results[data["platform"]] = data
    return results


def fmt(x, decimals=2):
    return "N/A" if x is None else f"{x:.{decimals}f}"


def md_table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def build_tables(results):
    platforms = sorted(results.keys())
    sections = []

    # Ingest
    rows = []
    for p in platforms:
        r = results[p]["ingest"]
        rows.append([p, fmt(r["nodes_per_second"], 0), fmt(r["edges_per_second"], 0),
                     fmt(r["total_seconds"])])
    sections.append("### Data loading\n" + md_table(
        ["Platform", "Nodes/sec", "Relationships/sec", "Total load time (s)"], rows))

    # Traversals
    for hop_key, label in [("1_hop", "1-hop"), ("2_hop", "2-hop"), ("3_hop", "3-hop")]:
        rows = []
        for p in platforms:
            r = results[p]["traversals"][hop_key]
            rows.append([p, fmt(r["p50"]), fmt(r["p95"])])
        sections.append(f"### {label} traversal latency (ms)\n" + md_table(
            ["Platform", "p50", "p95"], rows))

    # Point lookup
    rows = []
    for p in platforms:
        r = results[p]["point_lookup"]
        rows.append([p, fmt(r["p50"]), fmt(r["p95"])])
    sections.append("### Point lookup latency (ms)\n" + md_table(["Platform", "p50", "p95"], rows))

    # Aggregation
    rows = []
    for p in platforms:
        r = results[p]["aggregation"]
        rows.append([p, fmt(r["p50"]), fmt(r["p95"])])
    sections.append("### Aggregation query latency (ms)\n" + md_table(["Platform", "p50", "p95"], rows))

    # Mixed workload
    concurrencies = sorted({
        int(k.split("_")[1])
        for p in platforms
        for k in results[p]["mixed_workload"].keys()
    })
    rows = []
    for p in platforms:
        row = [p]
        for c in concurrencies:
            key = f"concurrency_{c}"
            qps = results[p]["mixed_workload"].get(key, {}).get("queries_per_second")
            row.append(fmt(qps, 1))
        rows.append(row)
    sections.append("### Mixed read/write throughput (queries/sec)\n" + md_table(
        ["Platform"] + [f"{c} clients" for c in concurrencies], rows))

    # Footprint
    rows = []
    for p in platforms:
        rows.append([p, results[p]["footprint"].get("note", "")])
    sections.append("### Footprint\n" + md_table(["Platform", "Observation"], rows))

    return "\n\n".join(sections)


def build_charts(results):
    os.makedirs(CHARTS_DIR, exist_ok=True)
    platforms = sorted(results.keys())

    # p95 traversal latency by hop depth, grouped bar chart
    fig, ax = plt.subplots(figsize=(8, 5))
    hop_labels = ["1-hop", "2-hop", "3-hop"]
    width = 0.8 / len(platforms)
    for i, p in enumerate(platforms):
        vals = [results[p]["traversals"][f"{h}_hop"]["p95"] or 0 for h in (1, 2, 3)]
        xs = [x + i * width for x in range(len(hop_labels))]
        ax.bar(xs, vals, width=width, label=p)
    ax.set_xticks([x + width * len(platforms) / 2 for x in range(len(hop_labels))])
    ax.set_xticklabels(hop_labels)
    ax.set_ylabel("p95 latency (ms)")
    ax.set_title("Traversal p95 latency by hop depth")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(CHARTS_DIR, "traversal_p95.png"), dpi=150)

    # Mixed workload throughput vs concurrency
    fig, ax = plt.subplots(figsize=(8, 5))
    for p in platforms:
        mw = results[p]["mixed_workload"]
        concurrencies = sorted(int(k.split("_")[1]) for k in mw.keys())
        qps = [mw[f"concurrency_{c}"]["queries_per_second"] for c in concurrencies]
        ax.plot(concurrencies, qps, marker="o", label=p)
    ax.set_xlabel("Concurrent clients")
    ax.set_ylabel("Queries/sec")
    ax.set_title("Mixed workload throughput vs. concurrency")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(CHARTS_DIR, "mixed_workload_throughput.png"), dpi=150)


if __name__ == "__main__":
    results = load_results()
    if not results:
        raise SystemExit("No results/*.json found — run harness.run_benchmark first.")
    tables_md = build_tables(results)
    with open(OUT_MD, "w") as f:
        f.write(tables_md)
    build_charts(results)
    print(f"Wrote {OUT_MD} and chart PNGs to {CHARTS_DIR}/")
    print("Paste results_tables.md into the README's results section.")
