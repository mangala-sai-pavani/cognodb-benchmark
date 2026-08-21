# CognoDB Cloud vs. the Field: A Fair Graph Database Cloud Benchmark

Every graph database vendor's own benchmark shows their database winning. This
one is designed not to — it's built to be re-run by anyone with five free-tier
accounts and a laptop, and to tell you honestly where CognoDB Cloud is fast,
where it isn't, and why.

## TL;DR

*Fill in after running `analysis/generate_report.py` — one or two sentences
per platform on where it led and where it lagged, plus the single biggest
surprise in the numbers.*

## Platforms compared

| Platform | Tier used | Advertised specs | Query language |
|---|---|---|---|
| CognoDB Cloud | Free (c0) | 0.5 vCPU (burstable), 256 MB RAM, 1 GB disk | Cypher (Bolt) |
| Neo4j AuraDB | Free | *fill in from your instance's console — Aura Free's specs have changed over time, confirm at signup* | Cypher (Bolt) |
| FalkorDB Cloud | Free | *fill in from console* | Cypher (Redis/RESP) |
| ArangoDB Oasis | Free trial | *fill in from console* | AQL |
| SurrealDB Cloud | Free instance | *fill in from console* | SurrealQL |

**Why these five:** CognoDB is Bolt/Cypher-compatible, so pairing it against
Neo4j AuraDB and FalkorDB isolates the database engine as the closest thing
to a controlled variable — all three run the same Cypher query strings,
just over different transports/engines (Bolt for the first two, Redis
protocol for FalkorDB). ArangoDB (AQL) and SurrealDB (SurrealQL, with native
graph edges via `RELATE`) are included specifically *because* they
differ — a multi-model document+graph engine and a record-links/graph-edge
hybrid model — to show whether CognoDB's numbers hold up against
structurally different architectures, not just other Cypher engines.

**Fairness note:** free tiers are not identical in resources across
vendors — that's a real constraint of "use the free tier of everything," not
a flaw in this methodology. Record each platform's actual advertised specs
in the table above once you've provisioned it, since these change over time
and vary by signup path (e.g. some platforms' free tiers differ between a
"real" account and a no-signup trial sandbox).

## Dataset

[SNAP soc-Pokec social network](https://snap.stanford.edu/data/soc-Pokec.html)
(1,632,803 nodes / 30,622,564 directed edges, full graph). We take a
breadth-first-search subsample from a random seed node, sized to
`DATASET_MAX_EDGES` (default 300,000 relationships) — BFS rather than
uniform-random sampling keeps the subsample a single connected component,
which matters for multi-hop traversal queries to return meaningful, non-zero
results.

Run `python dataset/prepare_dataset.py` to reproduce. It writes:
- `dataset/pokec_nodes.csv` — actual node count: *fill in after running*
- `dataset/pokec_edges.csv` — actual edge count: *fill in after running*

## Reproducing this benchmark

### 1. Provision every platform

1. **CognoDB Cloud** — sign up at https://console.cognodb.com/signup, create
   a free (c0) instance, save the `bolt+s://` URI and password.
2. **Neo4j AuraDB Free** — https://console.neo4j.io, create a free instance.
3. **FalkorDB Cloud** — https://app.falkordb.cloud (or via
   https://falkordb.com), sign up and create a free-tier instance. Note the
   host, port, and password.
4. **ArangoDB Oasis** — https://cloud.arangodb.com, start a free trial
   deployment.
5. **SurrealDB Cloud** — https://surrealdb.com/cloud, sign in with
   GitHub/Google, create a free instance. Note the connection URL
   (`wss://<instance>.surreal.cloud/rpc`) and set a database user/password
   from the instance's Authentication tab.

### 2. Configure

```bash
cp .env.example .env
# fill in every URI/user/password from step 1 — .env is gitignored,
# nothing here should ever be committed
```

### 3. Install dependencies

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 4. Build the dataset

```bash
python dataset/prepare_dataset.py
```

### 5. Run the benchmark

```bash
python -m harness.run_benchmark --all
# or one platform at a time:
python -m harness.run_benchmark --platform cognodb
```

Each run wipes existing data, loads fresh, warms up (10 iterations, discarded),
then measures 100 iterations per read workload and a concurrency sweep
(1 / 10 / 40 clients) on the mixed read/write workload. Results land in
`results/<platform>.json`.

### 6. Generate the report

```bash
python analysis/generate_report.py
```

Writes `analysis/results_tables.md` (paste into the section below) and chart
PNGs to `analysis/charts/`.

## Results

*Run the steps above, then paste the contents of `analysis/results_tables.md`
here. Include the chart images from `analysis/charts/` too — section 7 of the
assignment calls charts out as a differentiator.*

## Methodology notes & honest caveats

- **Query language parity:** CognoDB, Aura, and FalkorDB run
  near-identical Cypher (FalkorDB's dialect has minor differences from
  Neo4j's, e.g. index syntax — see `harness/adapters/falkordb_adapter.py`).
  ArangoDB (AQL) and SurrealDB (SurrealQL) run logically equivalent queries,
  hand-translated — flag this explicitly rather than pretending it's the
  same string, since query planners and even the underlying query *model*
  differ.
- **SurrealDB's multi-hop traversal syntax is newer and less stable across
  versions** than the other four platforms' query languages — it uses the
  `{1..N}` recursive-path operator added in SurrealDB 2.2 (2025). Verify
  `harness/adapters/surrealdb_adapter.py`'s `traversal_query` against
  whatever SurrealQL version your Surreal Cloud instance is actually
  running before trusting those numbers; this is the one query in the repo
  most likely to need adjustment.
- **SurrealDB's bulk edge loading isn't a single documented bulk-RELATE
  call** the way node loading is (`INSERT INTO ... [...]`) — edges are
  batched as multiple `RELATE` statements per request instead of one
  statement per edge. This makes SurrealDB's edge ingest throughput number
  not directly comparable to a platform with true bulk-relationship import;
  note this rather than letting it look like a raw engine speed difference.
- **Free-tier throttling:** *record here if any platform visibly throttled,
  timed out, or rate-limited during the run — this is common on burstable
  free tiers under sustained load and is exactly the kind of thing the
  assignment rewards reporting honestly.*
- **Network variance:** all runs were made from the same client machine/region
  (`CLIENT_REGION` in `.env`) to control for network RTT differences between
  the client and each platform's own region choice — but each platform's
  actual instance region may still differ, since free tiers often restrict
  which regions are available. *State which region each instance actually
  landed in.*
- **Footprint observability:** stored-size/memory usage isn't uniformly
  exposed by every platform's API — see the Footprint table for what was and
  wasn't observable per platform.
- *Add: variance across repeated runs, any failed/errored workloads, and
  anything else that surprised you during the run.*

## Analysis

*Write 3-5 paragraphs here once you have real numbers: which platform led on
which metric and why that's plausible given its architecture (e.g. a
sparse-matrix/linear-algebra engine like FalkorDB might traverse multi-hop
patterns differently than a general-purpose Cypher planner; a burstable
0.5-vCPU free tier should show ingest throughput ceilings other platforms'
more generous free tiers don't hit; a multi-model engine like ArangoDB or
SurrealDB may show different latency characteristics on graph-shaped
queries than an engine purpose-built around the property graph model).
Root-cause reasoning, not just the numbers, is what
section 7 of the assignment is asking for.*

## Repo layout

```
dataset/            dataset download + BFS subsampling
harness/
  adapters/          one file per platform, implementing adapters/base.py
  platforms.py        wires adapters to .env config
  run_benchmark.py    orchestrates load + all workloads, writes results/*.json
analysis/
  generate_report.py  turns results/*.json into markdown tables + charts
results/             per-platform JSON output (gitignored except .gitkeep)
```

Adding a 6th platform means writing one new file implementing
`harness/adapters/base.py` and registering it in `harness/platforms.py` — the
benchmark logic itself doesn't change.
