# Cloud Graph Database Benchmark Report

*Evaluated Platforms: Cognodb, Neo4j, Memgraph, Falkordb, Kuzu*

## Dataset & Methodology
- **Nodes:** 91,489
- **Relationships:** 200,000
- **Deterministic Random Seed:** 42
- **Warm-up Iterations:** 20
- **Measured Iterations:** 100
- **Mixed Workload Concurrency:** 1, 10, 40 concurrent workers (80% read / 20% write)

## 1. Ingestion Performance

| Metric | Cognodb (s) | Neo4j (s) | Memgraph (s) | Falkordb (s) | Kuzu (s) |
|:---| ---: | ---: | ---: | ---: | ---: |
| node_load | 17.1198 | 13.2015 | 9.8182 | 2.4408 | 0.1642 |
| relationship_load | 43.5133 | 37.8128 | 27.5452 | 28.5702 | 0.2422 |
| total_ingestion | 60.6338 | 51.0147 | 37.3634 | 31.0109 | 0.4065 |

## 2. Lookup Performance (p50 / p95 Latency in ms)

| Workload | Cognodb p50 / p95 | Neo4j p50 / p95 | Memgraph p50 / p95 | Falkordb p50 / p95 | Kuzu p50 / p95 |
|:---| ---: | ---: | ---: | ---: | ---: |
| indexed_point_lookup | 317.846 / 379.201 | 6.557 / 78.399 | 200.080 / 249.447 | 35.389 / 47.465 | 0.436 / 0.631 |
| non_indexed_filtered_lookup | 502.430 / 571.192 | 5.652 / 77.971 | 157.091 / 231.818 | 35.617 / 46.288 | 0.448 / 0.651 |
| label_range_filtered_lookup | 480.937 / 525.135 | 5.744 / 79.240 | 204.269 / 256.713 | 47.242 / 58.254 | 1.772 / 3.228 |

## 3. Read / Graph Traversal Latency (p50 / p95 in ms)

| Traversal Depth | Cognodb p50 / p95 | Neo4j p50 / p95 | Memgraph p50 / p95 | Falkordb p50 / p95 | Kuzu p50 / p95 |
|:---| ---: | ---: | ---: | ---: | ---: |
| 1-hop | 304.711 / 409.430 | 4.827 / 77.692 | 204.395 / 255.377 | 44.691 / 53.169 | 1.962 / 3.458 |
| 2-hop | 318.272 / 460.421 | 4.535 / 76.804 | 204.223 / 258.126 | 47.018 / 70.455 | 4.280 / 5.979 |
| 3-hop | 440.881 / 1674.307 | 13.870 / 118.852 | 204.457 / 257.165 | 47.526 / 63.755 | 8.823 / 11.616 |

## 4. Aggregation Latency (p50 / p95 in ms)

| Aggregation Query | Cognodb p50 / p95 | Neo4j p50 / p95 | Memgraph p50 / p95 | Falkordb p50 / p95 | Kuzu p50 / p95 |
|:---| ---: | ---: | ---: | ---: | ---: |
| node_count | 290.551 / 393.379 | 3.817 / 68.832 | 204.628 / 247.991 | 49.089 / 59.300 | 0.691 / 1.244 |
| relationship_type_group_by | 1109.932 / 1279.320 | 87.787 / 180.491 | 210.288 / 255.821 | 392.764 / 455.523 | 25.241 / 36.803 |

## 5. Concurrent Mixed Read/Write Throughput (ops/sec)

| Concurrency (Clients) | Cognodb (ops/s) | Neo4j (ops/s) | Memgraph (ops/s) | Falkordb (ops/s) | Kuzu (ops/s) |
|:---| ---: | ---: | ---: | ---: | ---: |
| 1 clients | 3.16 | 19.30 | 5.19 | 17.13 | 630.44 |
| 10 clients | 30.44 | 58.89 | 57.36 | 125.69 | 3269.50 |
| 40 clients | 92.74 | 108.26 | 232.50 | 301.68 | 5257.67 |

## 6. Resource Specifications & Comparability Notes

- **CognoDB Cloud:** 0.5 vCPU, 256 MB RAM, 1 GB disk (Free tier).
- **Neo4j:** Standard community instance (local / managed).
- **Memgraph Cloud:** In-memory graph engine running on managed cloud instance (minimum tier ~1 GB RAM). Note: In-memory architecture provides ultra-low latency but requires distinct RAM allocation compared to disk-backed engines.

*All workloads were executed using the same deterministic seed, identical client machine/network region conditions, and warm-up cycles.*
