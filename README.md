# CognoDB Cloud vs. the Field: A Fair Graph Database Cloud Benchmark

Every graph database vendor's own benchmark shows their database winning. This benchmark is designed not to — it's built to be re-run by anyone with free-tier accounts and a laptop, and to tell you honestly where CognoDB Cloud is fast, where it isn't, and why.

## TL;DR

The benchmark is currently being executed platform-by-platform. **Neo4j AuraDB Free has been successfully benchmarked**, providing a baseline for data loading, graph traversal, point lookups, aggregations, and mixed read/write workloads.

Neo4j AuraDB showed relatively stable read latency across 1-hop, 2-hop, 3-hop traversal and point lookup workloads, while aggregation queries were noticeably more expensive. Its mixed read/write throughput scaled from **9.7 queries/sec with 1 client to 379.6 queries/sec with 40 clients**.

The remaining platforms will be added as their benchmark runs complete. No cross-platform winner is claimed until all platforms have been measured using the same methodology.

## Platforms compared

| Platform        | Tier used     | Advertised specs                                                                | Query language      |
| --------------- | ------------- | ------------------------------------------------------------------------------- | ------------------- |
| CognoDB Cloud   | Free (c0)     | 0.5 vCPU (burstable), 256 MB RAM, 1 GB disk                                     | Cypher (Bolt)       |
| Neo4j AuraDB    | Free          | *Confirm from instance console — Aura Free specifications may change over time* | Cypher (Bolt)       |
| FalkorDB Cloud  | Free          | *Fill in from console after provisioning*                                       | Cypher (Redis/RESP) |
| ArangoDB Oasis  | Free trial    | *Fill in from console after provisioning*                                       | AQL                 |
| SurrealDB Cloud | Free instance | *Fill in from console after provisioning*                                       | SurrealQL           |

**Why these five:** CognoDB is Bolt/Cypher-compatible, so pairing it against Neo4j AuraDB and FalkorDB isolates the database engine as the closest thing to a controlled variable — all three run the same Cypher query strings, just over different transports/engines (Bolt for the first two, Redis protocol for FalkorDB).

ArangoDB (AQL) and SurrealDB (SurrealQL, with native graph edges via `RELATE`) are included specifically because they differ — a multi-model document+graph engine and a record-links/graph-edge hybrid model — to show whether CognoDB's numbers hold up against structurally different architectures, not just other Cypher engines.

**Fairness note:** free tiers are not identical in resources across vendors — that's a real constraint of "use the free tier of everything," not a flaw in this methodology. Actual advertised specifications should be recorded once each platform is provisioned because free-tier resources can change over time and may vary by signup path.

## Dataset

[SNAP soc-Pokec social network](https://snap.stanford.edu/data/soc-Pokec.html)

The original dataset contains 1,632,803 nodes and 30,622,564 directed edges. This benchmark takes a breadth-first-search subsample from a random seed node, sized to `DATASET_MAX_EDGES` (default 300,000 relationships).

BFS rather than uniform-random sampling keeps the subsample as a connected graph component, which matters for multi-hop traversal queries to return meaningful, non-zero results.

Run:

```bash
python dataset/prepare_dataset.py
```

This writes:

* `dataset/pokec_nodes.csv` — generated node dataset
* `dataset/pokec_edges.csv` — generated relationship dataset

The exact generated counts should be recorded after the dataset preparation step.

## Reproducing this benchmark

### 1. Provision every platform

1. **CognoDB Cloud** — sign up at `https://console.cognodb.com/signup`, create a free (c0) instance, and save the `bolt+s://` URI and password.

2. **Neo4j AuraDB Free** — use `https://console.neo4j.io`, create a free instance, and save the connection URI and credentials.

3. **FalkorDB Cloud** — use `https://app.falkordb.cloud` or `https://falkordb.com`, sign up and create a free-tier instance. Note the host, port, and password.

4. **ArangoDB Oasis** — use `https://cloud.arangodb.com` and start a free trial deployment.

5. **SurrealDB Cloud** — use `https://surrealdb.com/cloud`, sign in with GitHub/Google, create a free instance, and note the connection URL and database credentials.

### 2. Configure

```bash
cp .env.example .env

# Fill in every URI/user/password from step 1.
# .env is gitignored and should never be committed.
```

### 3. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

On Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### 4. Build the dataset

```bash
python dataset/prepare_dataset.py
```

### 5. Run the benchmark

Run all configured platforms:

```bash
python -m harness.run_benchmark --all
```

Or run one platform at a time:

```bash
python -m harness.run_benchmark --platform neo4j_aura
```

Each benchmark run:

1. Wipes existing benchmark data.
2. Loads the dataset.
3. Performs a warm-up phase.
4. Runs the read workloads.
5. Runs the mixed read/write concurrency sweep.
6. Writes results to `results/<platform>.json`.

The read workloads use 100 measured iterations after warm-up. The mixed read/write workload is tested with 1, 10, and 40 concurrent clients.

## Results

### Neo4j AuraDB

Neo4j AuraDB has currently been completed successfully.

### Data loading

| Platform   | Nodes/sec | Relationships/sec | Total load time (s) |
| ---------- | --------: | ----------------: | ------------------: |
| neo4j_aura |    29,290 |            10,769 |               33.97 |

Neo4j AuraDB loaded the benchmark dataset in **33.97 seconds**, with approximately **29.3K nodes/sec** and **10.8K relationships/sec**.

### 1-hop traversal latency

| Platform   | p50 (ms) | p95 (ms) |
| ---------- | -------: | -------: |
| neo4j_aura |    96.38 |   191.40 |

The median 1-hop traversal latency was **96.38 ms**, while the p95 latency reached **191.40 ms**, showing a wider tail than the median.

### 2-hop traversal latency

| Platform   | p50 (ms) | p95 (ms) |
| ---------- | -------: | -------: |
| neo4j_aura |    94.26 |   109.88 |

The 2-hop traversal showed relatively stable latency, with a p50 of **94.26 ms** and p95 of **109.88 ms**.

### 3-hop traversal latency

| Platform   | p50 (ms) | p95 (ms) |
| ---------- | -------: | -------: |
| neo4j_aura |    95.78 |   133.35 |

The 3-hop traversal had a p50 of **95.78 ms** and p95 of **133.35 ms**.

### Point lookup latency

| Platform   | p50 (ms) | p95 (ms) |
| ---------- | -------: | -------: |
| neo4j_aura |    92.59 |   116.08 |

Point lookups produced a p50 latency of **92.59 ms** and p95 latency of **116.08 ms**.

### Aggregation query latency

| Platform   | p50 (ms) | p95 (ms) |
| ---------- | -------: | -------: |
| neo4j_aura |   195.20 |   271.08 |

Aggregation was the most expensive read workload measured for Neo4j AuraDB, with a p50 of **195.20 ms** and p95 of **271.08 ms**.

### Mixed read/write throughput

| Platform   | 1 client | 10 clients | 40 clients |
| ---------- | -------: | ---------: | ---------: |
| neo4j_aura |  9.7 q/s |   95.6 q/s |  379.6 q/s |

Neo4j AuraDB scaled strongly as concurrency increased, rising from **9.7 queries/sec with one client** to **95.6 queries/sec with ten clients** and **379.6 queries/sec with forty clients**.

### Footprint

| Platform   | Observation                                     |
| ---------- | ----------------------------------------------- |
| neo4j_aura | Not observable via Bolt driver on this platform |

Stored-size and memory footprint could not be measured through the Bolt driver for Neo4j AuraDB, so no footprint value is reported rather than estimating or inventing one.

### Current benchmark status

| Platform        | Status          |
| --------------- | --------------- |
| Neo4j AuraDB    | ✅ Completed     |
| CognoDB Cloud   | 🔄 Benchmarking |
| FalkorDB Cloud  | ⏳ Pending       |
| ArangoDB Oasis  | ⏳ Pending       |
| SurrealDB Cloud | ⏳ Pending       |

**Important:** The Neo4j results above are a baseline, not a claim that Neo4j is faster or slower than CognoDB. Cross-platform conclusions will only be made after the same benchmark has been executed on the remaining platforms.

## Methodology notes & honest caveats

* **Query language parity:** CognoDB, AuraDB, and FalkorDB run near-identical Cypher queries. FalkorDB's dialect has minor differences from Neo4j's, such as index syntax — see `harness/adapters/falkordb_adapter.py`.

* **ArangoDB and SurrealDB:** These platforms use logically equivalent queries translated into AQL and SurrealQL respectively. They should not be treated as executing the exact same query string because query planners, syntax, and underlying data models differ.

* **SurrealDB multi-hop traversal:** SurrealDB's multi-hop traversal syntax is newer and may vary between versions. The `{1..N}` recursive-path operator should be verified against the version running on the selected SurrealDB Cloud instance before trusting those results.

* **SurrealDB edge loading:** SurrealDB's edge ingest uses batched `RELATE` statements rather than a single documented bulk relationship import equivalent to some other platforms. Its relationship ingest throughput should therefore be interpreted carefully.

* **Free-tier throttling:** Any visible throttling, timeout, rate limiting, or resource exhaustion will be recorded rather than hidden. Free-tier behavior under sustained benchmark load is itself a relevant practical result.

* **Network variance:** All runs are performed from the same client machine/region where possible to reduce client-side network variance. However, each platform may place its free-tier instance in a different region.

* **Footprint observability:** Stored size and memory usage are not uniformly exposed by every platform. Missing footprint measurements are reported as "not observable" rather than estimated.

* **Repeated runs:** Final analysis should report variance across repeated runs where available. A single benchmark run should not be presented as definitive evidence of engine-wide performance.

* **Failed workloads:** Any failed or unsupported workload will be reported explicitly. A failed query should not silently become a missing data point or be replaced with a different query without documentation.

## Analysis

### Neo4j AuraDB baseline

Neo4j AuraDB showed relatively consistent latency across the graph traversal workloads. The p50 values for 1-hop, 2-hop, and 3-hop traversal were **96.38 ms, 94.26 ms, and 95.78 ms**, respectively. This indicates that, for this particular dataset and workload, increasing traversal depth from one to three hops did not produce a proportional increase in median latency.

The largest difference appeared in the tail latency of the 1-hop traversal, where p95 reached **191.40 ms** compared with a p50 of **96.38 ms**. In comparison, the 2-hop traversal had a much tighter p95 of **109.88 ms**, while the 3-hop traversal reached **133.35 ms**. This suggests that latency variability, rather than simply traversal depth, is an important factor in this run.

Point lookups were also relatively inexpensive, with a p50 of **92.59 ms** and p95 of **116.08 ms**. Aggregation queries were significantly more expensive, reaching a p50 of **195.20 ms** and p95 of **271.08 ms**. This is plausible because aggregation requires processing and combining a larger result set rather than simply locating or traversing a comparatively small portion of the graph.

The mixed read/write workload showed strong scaling with concurrency, increasing from **9.7 queries/sec at one client** to **95.6 queries/sec at ten clients** and **379.6 queries/sec at forty clients**. This indicates that the database was able to utilize additional concurrency effectively during the benchmark, although the results should not be interpreted as a maximum platform throughput limit because the workload, instance tier, client machine, network conditions, and benchmark implementation all affect the measured value.

These results provide the baseline against which CognoDB Cloud and the remaining platforms will be compared. The most important comparison will be whether CognoDB can achieve similar traversal latency and concurrency scaling while operating within its smaller advertised free-tier resource footprint.

## Generating the report

After completing benchmark runs:

```bash
python analysis/generate_report.py
```

This generates:

* `analysis/results_tables.md` — benchmark result tables
* `analysis/charts/` — generated performance charts

The generated tables and charts should be included in the final repository so that the reported results can be independently inspected.

## Repo layout

```text
dataset/
    dataset download + BFS subsampling

harness/
    adapters/
        one file per platform, implementing adapters/base.py
    platforms.py
        wires adapters to .env configuration
    run_benchmark.py
        orchestrates loading + workloads
        writes results/*.json

analysis/
    generate_report.py
        turns results/*.json into markdown tables + charts

results/
    per-platform JSON output
    (gitignored except .gitkeep)
```

## Benchmark Run Status

The benchmark was executed across all configured platforms using the same
dataset and workload harness.

| Platform | Status | Notes |
|---|---|---|
| CognoDB | Failed | Connection to the CognoDB Bolt endpoint became defunct during the benchmark (`No data` / connection failure). No performance result was recorded. |
| Neo4j Aura | Completed | Benchmark completed successfully and results were written to `results/neo4j_aura.json`. |
| FalkorDB | Failed | Benchmark stopped during aggregation because query memory consumption exceeded the platform capacity. No complete result was recorded. |
| ArangoDB | Completed | Benchmark completed successfully and results were written to `results/arangodb.json`. |
| SurrealDB | Failed | Benchmark could not start because the configured client connection object did not expose the expected `connect` method. No performance result was recorded. |

### Caveats

Failed platforms are intentionally not assigned performance scores.
Their failures are reported as observed rather than being treated as
zero-performance results.

The successful comparison therefore covers Neo4j Aura and ArangoDB only.
CognoDB, FalkorDB, and SurrealDB require further investigation before
meaningful performance conclusions can be drawn.

All reported performance numbers are workload- and configuration-specific
and should not be interpreted as universal claims about the platforms.


