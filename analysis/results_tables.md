### Data loading
| Platform | Nodes/sec | Relationships/sec | Total load time (s) |
|---|---|---|---|
| neo4j_aura | 29290 | 10769 | 33.97 |

### 1-hop traversal latency (ms)
| Platform | p50 | p95 |
|---|---|---|
| neo4j_aura | 96.38 | 191.40 |

### 2-hop traversal latency (ms)
| Platform | p50 | p95 |
|---|---|---|
| neo4j_aura | 94.26 | 109.88 |

### 3-hop traversal latency (ms)
| Platform | p50 | p95 |
|---|---|---|
| neo4j_aura | 95.78 | 133.35 |

### Point lookup latency (ms)
| Platform | p50 | p95 |
|---|---|---|
| neo4j_aura | 92.59 | 116.08 |

### Aggregation query latency (ms)
| Platform | p50 | p95 |
|---|---|---|
| neo4j_aura | 195.20 | 271.08 |

### Mixed read/write throughput (queries/sec)
| Platform | 1 clients | 10 clients | 40 clients |
|---|---|---|---|
| neo4j_aura | 9.7 | 95.6 | 379.6 |

### Footprint
| Platform | Observation |
|---|---|
| neo4j_aura | not observable via Bolt driver on this platform |