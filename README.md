\# CognoDB vs Neo4j Benchmark



A reproducible benchmark comparing CognoDB and Neo4j across common graph database workloads using the same dataset, deterministic workload selection, warm-up iterations, and measured iterations.



\## Overview



This project evaluates CognoDB and Neo4j under the same benchmark conditions across:



\* Data ingestion

\* Indexed point lookups

\* Non-indexed filtered lookups

\* Label/range-filtered lookups

\* 1-hop graph traversal

\* 2-hop graph traversal

\* 3-hop graph traversal

\* Node aggregation

\* Relationship-type aggregation

\* Mixed read/write workloads under different concurrency levels



The goal is to provide an objective comparison of the current implementations under a controlled and reproducible workload.



\## Dataset



The benchmark uses a deterministic subset of the Stanford SNAP soc-Pokec relationship dataset.



| Metric              |   Value |

| ------------------- | ------: |

| Nodes               |  91,489 |

| Relationships       | 200,000 |

| Random seed         |      42 |

| Warm-up iterations  |      20 |

| Measured iterations |     100 |



The generated benchmark dataset is stored at:



```text

data/edges.csv

```



The original compressed dataset and extracted source file are also stored under `data/`.



The benchmark dataset is generated using:



```bash

python benchmark/dataset.py

```



The dataset generation process:



1\. Downloads the SNAP soc-Pokec relationship dataset if it is not already present.

2\. Extracts the compressed relationship file.

3\. Selects 200,000 relationships.

4\. Uses random seed `42` to make the selected subset deterministic.

5\. Generates `data/edges.csv`.

6\. Reports the resulting number of unique nodes.



\## Benchmark Methodology



Both databases are evaluated using the same generated dataset and benchmark workload definitions.



Each benchmark uses:



\* The same dataset

\* Deterministic workload selection

\* 20 warm-up iterations

\* 100 measured iterations

\* The same workload categories

\* Client-observed execution time for latency measurements



Latency results are reported using p50 and p95 where applicable.



Mixed read/write workloads are evaluated at:



\* 1 client

\* 10 clients

\* 40 clients



Throughput is reported in operations per second.



\## Workloads



\### Ingestion



Measures:



\* Node loading

\* Relationship loading

\* Total ingestion time



\### Lookups



Measures:



\* Indexed point lookup

\* Non-indexed filtered lookup

\* Label/range-filtered lookup



Latency is reported using p50 and p95.



\### Read / Traversal



Measures graph traversal at:



\* 1 hop

\* 2 hops

\* 3 hops



Latency is reported using p50 and p95.



\### Aggregation



Measures:



\* Node count

\* Relationship-type group-by



Latency is reported using p50 and p95.



\### Mixed Read / Write



Measures mixed workload throughput at 1, 10, and 40 concurrent clients.



Throughput is reported as operations per second.



\## Results



\### 1. Ingestion Performance



| Metric            | CognoDB (s) | Neo4j (s) | CognoDB / Neo4j |

| ----------------- | ----------: | --------: | --------------: |

| Node load         |     17.1198 |   13.2015 |           1.30x |

| Relationship load |     43.5133 |   37.8128 |           1.15x |

| Total ingestion   |     60.6338 |   51.0147 |           1.19x |



CognoDB's total ingestion time was approximately 19% higher than Neo4j under this benchmark configuration.



\### 2. Lookup Performance



| Workload                    | CognoDB p50 (ms) | Neo4j p50 (ms) | CognoDB / Neo4j |

| --------------------------- | ---------------: | -------------: | --------------: |

| Indexed point lookup        |         317.8464 |         6.5572 |          48.47x |

| Non-indexed filtered lookup |         502.4301 |         5.6522 |          88.89x |

| Label/range-filtered lookup |         480.9373 |         5.7443 |          83.72x |



Neo4j recorded substantially lower client-observed latency for the lookup workloads in this test.



\### 3. Read / Traversal Performance



| Traversal | CognoDB p50 (ms) | Neo4j p50 (ms) | CognoDB / Neo4j |

| --------- | ---------------: | -------------: | --------------: |

| 1-hop     |         304.7107 |         4.8270 |          63.13x |

| 2-hop     |         318.2719 |         4.5354 |          70.18x |

| 3-hop     |         440.8810 |        13.8696 |          31.79x |



Neo4j recorded lower median traversal latency across all three traversal depths tested.



\### 4. Aggregation Performance



| Workload                   | CognoDB p50 (ms) | Neo4j p50 (ms) | CognoDB / Neo4j |

| -------------------------- | ---------------: | -------------: | --------------: |

| Node count                 |         290.5506 |         3.8171 |          76.12x |

| Relationship-type group-by |        1109.9319 |        87.7872 |          12.64x |



Neo4j recorded lower median latency for both aggregation workloads.



\### 5. Mixed Read / Write Performance



| Clients | CognoDB ops/s | Neo4j ops/s | CognoDB / Neo4j |

| ------: | ------------: | ----------: | --------------: |

|       1 |        3.1564 |     19.3044 |           0.16x |

|      10 |       30.4403 |     58.8893 |           0.52x |

|      40 |       92.7359 |    108.2626 |           0.86x |



The throughput gap decreases as concurrency increases. At 40 clients, CognoDB reaches approximately 86% of the Neo4j throughput measured in this benchmark.



\## Summary



Under the tested configuration, Neo4j provides substantially lower client-observed latency for lookup, traversal, and aggregation workloads.



CognoDB's ingestion performance is relatively close to Neo4j, with total ingestion taking 60.6338 seconds compared with Neo4j's 51.0147 seconds.



For mixed read/write workloads, CognoDB throughput increases with concurrency and approaches Neo4j at 40 clients, reaching 92.7359 operations per second compared with Neo4j's 108.2626 operations per second.



These results represent the current implementations and benchmark configuration tested in this project. They should not be interpreted as a general statement about the capabilities or performance of either database under all workloads, hardware configurations, datasets, or deployment environments.



\## Project Structure



```text

cognodb-benchmark/

│

├── benchmark/

│   ├── aggregation\_benchmark.py

│   ├── compare\_results.py

│   ├── config.py

│   ├── dataset.py

│   ├── generate\_report.py

│   ├── loader.py

│   ├── lookup\_benchmark.py

│   ├── metrics.py

│   ├── mixed\_workload.py

│   ├── neo4j\_aggregation\_benchmark.py

│   ├── neo4j\_loader.py

│   ├── neo4j\_lookup\_benchmark.py

│   ├── neo4j\_mixed\_workload.py

│   ├── neo4j\_read\_benchmark.py

│   ├── read\_benchmark.py

│   ├── runner.py

│   └── workloads.py

│

├── data/

│   ├── edges.csv

│   ├── soc-pokec-relationships.txt

│   └── soc-pokec-relationships.txt.gz

│

├── results/

│   ├── benchmark\_report.md

│   ├── comparison.json

│   ├── cognodb\_aggregation\_benchmark.json

│   ├── cognodb\_ingestion.json

│   ├── cognodb\_lookup\_benchmark.json

│   ├── cognodb\_mixed\_workload.json

│   ├── cognodb\_read\_benchmark.json

│   ├── neo4j\_aggregation\_benchmark.json

│   ├── neo4j\_ingestion.json

│   ├── neo4j\_lookup\_benchmark.json

│   ├── neo4j\_mixed\_workload.json

│   └── neo4j\_read\_benchmark.json

│

├── .env

├── .gitignore

├── README.md

├── requirements.txt

└── test\_connection.py

```



\## Running the Benchmark



\### 1. Install dependencies



Create and activate a virtual environment if desired, then install:



```bash

pip install -r requirements.txt

```



\### 2. Configure database credentials



Create a `.env` file containing the required CognoDB and Neo4j connection settings used by the benchmark configuration.



The `.env` file is intentionally excluded from version control.



\### 3. Test the connection



```bash

python test\_connection.py

```



\### 4. Generate the deterministic dataset



```bash

python benchmark/dataset.py

```



\### 5. Run the benchmarks



Run the CognoDB and Neo4j benchmark scripts using the benchmark configuration in `benchmark/config.py`.



The benchmark scripts generate JSON result files under:



```text

results/

```



\### 6. Generate the comparison



```bash

python benchmark/compare\_results.py

```



This creates:



```text

results/comparison.json

```



\### 7. Generate the report



```bash

python benchmark/generate\_report.py

```



This creates:



```text

results/benchmark\_report.md

```



\## Reproducibility



The benchmark uses a fixed random seed of `42` when constructing the benchmark subset. This ensures that the generated relationship subset is deterministic when starting from the same source dataset.



The workload configuration also specifies fixed warm-up and measured iteration counts.



For meaningful comparisons, both databases should be evaluated using the same dataset and benchmark configuration.



\## Result Files



The `results/` directory contains the raw benchmark outputs as JSON as well as the generated comparison and Markdown report.



The final report can be found at:



```text

results/benchmark\_report.md

```



The machine-readable comparison is available at:



```text

results/comparison.json

```



\## Limitations



This benchmark is intended as a controlled comparison of the implementations and configuration used for this assessment.



Performance can vary based on:



\* Hardware

\* Database configuration

\* Client implementation

\* Network conditions

\* Dataset characteristics

\* Index configuration

\* Cache state

\* Concurrency

\* Query implementation



Therefore, the reported results should be interpreted within the scope of this benchmark rather than as universal database performance claims.
