# CognoDB vs Neo4j Benchmark Report

## Dataset

- Nodes: **91,489**
- Relationships: **200,000**
- Random seed: **42**
- Warm-up iterations: **20**
- Measured iterations: **100**

## 1. Ingestion Performance

| Metric | CognoDB (s) | Neo4j (s) | CognoDB / Neo4j |
|---|---:|---:|---:|
| node_load | 17.1198 | 13.2015 | 1.30x |
| relationship_load | 43.5133 | 37.8128 | 1.15x |
| total_ingestion | 60.6338 | 51.0147 | 1.19x |

## 2. Lookup Performance

| Workload | CognoDB p50 (ms) | Neo4j p50 (ms) | Ratio |
|---|---:|---:|---:|
| indexed_point_lookup | 317.8464 | 6.5572 | 48.47x |
| non_indexed_filtered_lookup | 502.4301 | 5.6522 | 88.89x |
| label_range_filtered_lookup | 480.9373 | 5.7443 | 83.72x |

## 3. Read / Traversal Performance

| Traversal | CognoDB p50 (ms) | Neo4j p50 (ms) | Ratio |
|---|---:|---:|---:|
| 1-hop | 304.7107 | 4.8270 | 63.13x |
| 2-hop | 318.2719 | 4.5354 | 70.18x |
| 3-hop | 440.8810 | 13.8696 | 31.79x |

## 4. Aggregation Performance

| Workload | CognoDB p50 (ms) | Neo4j p50 (ms) | Ratio |
|---|---:|---:|---:|
| node_count | 290.5506 | 3.8171 | 76.12x |
| relationship_type_group_by | 1109.9319 | 87.7872 | 12.64x |

## 5. Mixed Read / Write Performance

| Clients | CognoDB ops/s | Neo4j ops/s | CognoDB / Neo4j |
|---:|---:|---:|---:|
| 1 | 3.1564 | 19.3044 | 0.16x |
| 10 | 30.4403 | 58.8893 | 0.52x |
| 40 | 92.7359 | 108.2626 | 0.86x |

## 6. Summary

The benchmark evaluates CognoDB and Neo4j using the same dataset, deterministic workload selection, warm-up iterations, and measured iterations.

The results show that Neo4j currently provides substantially lower client-observed latency across point lookups, filtered queries, graph traversals, and aggregation workloads.

CognoDB ingestion performance is relatively close to Neo4j, while Neo4j demonstrates higher throughput under the tested mixed read/write workloads.

These results should be interpreted as a benchmark of the current implementations and configurations rather than a general statement about the capabilities of either database.