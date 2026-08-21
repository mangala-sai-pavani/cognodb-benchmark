### Data loading
| Platform | Nodes/sec | Relationships/sec | Total load time (s) |
|---|---|---|---|
| arangodb | 6590 | 4627 | 92.02 |
| falkordb | 33693 | 6246 | 53.34 |
| neo4j_aura | 29290 | 10769 | 33.97 |

### 1-hop traversal latency (ms)
| Platform | p50 | p95 |
|---|---|---|
| arangodb | 301.94 | 361.65 |
| falkordb | 76.27 | 101.53 |
| neo4j_aura | 96.38 | 191.40 |

### 2-hop traversal latency (ms)
| Platform | p50 | p95 |
|---|---|---|
| arangodb | 303.36 | 385.82 |
| falkordb | 73.76 | 95.04 |
| neo4j_aura | 94.26 | 109.88 |

### 3-hop traversal latency (ms)
| Platform | p50 | p95 |
|---|---|---|
| arangodb | 309.57 | 478.05 |
| falkordb | 71.62 | 128.18 |
| neo4j_aura | 95.78 | 133.35 |

### Point lookup latency (ms)
| Platform | p50 | p95 |
|---|---|---|
| arangodb | 307.39 | 377.85 |
| falkordb | 70.02 | 85.16 |
| neo4j_aura | 92.59 | 116.08 |

### Aggregation query latency (ms)
| Platform | p50 | p95 |
|---|---|---|
| arangodb | 1897.48 | 2126.21 |
| falkordb | 455.89 | 528.85 |
| neo4j_aura | 195.20 | 271.08 |

### Mixed read/write throughput (queries/sec)
| Platform | 1 clients | 10 clients | 40 clients |
|---|---|---|---|
| arangodb | 3.2 | 31.5 | 110.8 |
| falkordb | 13.6 | 125.6 | 471.2 |
| neo4j_aura | 9.7 | 95.6 | 379.6 |

### Footprint
| Platform | Observation |
|---|---|
| arangodb | from ArangoDB collection statistics API |
| falkordb | not observable |
| neo4j_aura | not observable via Bolt driver on this platform |