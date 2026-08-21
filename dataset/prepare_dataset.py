"""
Prepares the benchmark dataset: a connected subsample of the SNAP soc-Pokec
social network, sized to fit the smallest free-tier instance across all
platforms (default: 300,000 edges — see .env DATASET_MAX_EDGES).

Source: https://snap.stanford.edu/data/soc-Pokec.html
Full graph: 1,632,803 nodes / 30,622,564 directed edges.
We take a breadth-first subsample from a random seed node so the sample
stays a single connected component (matters for realistic 1/2/3-hop
traversal benchmarks) rather than a uniform random edge sample, which would
mostly disconnect the graph.

Output: dataset/raw/pokec_nodes.csv, dataset/raw/pokec_edges.csv
  nodes.csv: node_id
  edges.csv: src,dst
"""
import csv
import gzip
import os
import random
import sys
from collections import deque, defaultdict

import requests
from dotenv import load_dotenv
from tqdm import tqdm

load_dotenv()

RAW_URL = "https://snap.stanford.edu/data/soc-pokec-relationships.txt.gz"
RAW_DIR = os.path.join(os.path.dirname(__file__), "raw")
RAW_GZ = os.path.join(RAW_DIR, "soc-pokec-relationships.txt.gz")
MAX_EDGES = int(os.getenv("DATASET_MAX_EDGES", "300000"))
SEED = 42


def download():
    os.makedirs(RAW_DIR, exist_ok=True)
    if os.path.exists(RAW_GZ):
        print(f"Already downloaded: {RAW_GZ}")
        return
    print(f"Downloading {RAW_URL} ...")
    resp = requests.get(RAW_URL, stream=True, timeout=60)
    resp.raise_for_status()
    total = int(resp.headers.get("content-length", 0))
    with open(RAW_GZ, "wb") as f, tqdm(total=total, unit="B", unit_scale=True) as bar:
        for chunk in resp.iter_content(chunk_size=1 << 16):
            f.write(chunk)
            bar.update(len(chunk))


def bfs_subsample(max_edges: int):
    """Stream the full edge list into an adjacency map, then BFS from a
    random seed node until we've collected max_edges edges among visited
    nodes. Keeps the sample connected, which real workloads need."""
    print("Building adjacency map from raw edge list (streaming)...")
    adj = defaultdict(list)
    with gzip.open(RAW_GZ, "rt") as f:
        for line in tqdm(f, desc="reading edges"):
            if line.startswith("#"):
                continue
            a, b = line.strip().split("\t")
            adj[int(a)].append(int(b))

    random.seed(SEED)
    start = random.choice(list(adj.keys()))

    visited_edges = []
    visited_nodes = set()
    seen_edge_set = set()
    q = deque([start])
    visited_nodes.add(start)

    with tqdm(total=max_edges, desc="BFS collecting edges") as bar:
        while q and len(visited_edges) < max_edges:
            u = q.popleft()
            for v in adj.get(u, []):
                if (u, v) in seen_edge_set:
                    continue
                seen_edge_set.add((u, v))
                visited_edges.append((u, v))
                bar.update(1)
                if v not in visited_nodes:
                    visited_nodes.add(v)
                    q.append(v)
                if len(visited_edges) >= max_edges:
                    break
    return visited_nodes, visited_edges


def write_csvs(nodes, edges):
    nodes_path = os.path.join(RAW_DIR, "..", "pokec_nodes.csv")
    edges_path = os.path.join(RAW_DIR, "..", "pokec_edges.csv")
    with open(nodes_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["node_id"])
        for n in sorted(nodes):
            w.writerow([n])
    with open(edges_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["src", "dst"])
        for s, d in edges:
            w.writerow([s, d])
    print(f"Wrote {len(nodes)} nodes -> {nodes_path}")
    print(f"Wrote {len(edges)} edges -> {edges_path}")


if __name__ == "__main__":
    download()
    nodes, edges = bfs_subsample(MAX_EDGES)
    write_csvs(nodes, edges)
    print(f"\nDataset ready: {len(nodes)} nodes, {len(edges)} edges "
          f"(target was {MAX_EDGES} edges).")
    print("Record these exact counts in the README results table.")
