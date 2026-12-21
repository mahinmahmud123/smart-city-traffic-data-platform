# X01 — Mobility Graph Analytics Report

**Student ID:** 231091015
**Extension product:** `zone_mobility_graph_v1` (extension output, not one of the four official T07 products)
**Output directory:** `outputs/extensions/graph/`
**Builder:** `src/extensions/graph/builder.py`
**Operator script:** `scripts/101_build_mobility_graph.ps1`
**Status:** verified — all 8 internal graph checks passed, unit tests passed.

---

## 1. What the graph is, and what it is not

The graph is a **directed, weighted origin–destination (OD) mobility graph** built from the
genuine, already-accepted Silver NYC TLC trip table that the core pipeline produced:

```
nyc_tlc_trips -> Silver tlc_trips_clean -> zone_mobility_graph_v1
```

Each **node** is a NYC TLC taxi zone ID. Each **edge** is an observed accepted yellow-taxi
trip from a pickup zone to a dropoff zone, weighted by `trip_count` (the number of accepted
trips observed on that directed pair).

It is **not** a physical road network. No road geometry, travel time, turn restriction,
speed limit or connectivity claim is made. The local project has no official TLC zone
lookup or shapefile, so zone IDs are retained exactly as recorded and **no zone names or
coordinates are invented**. Any map-like interpretation would be unsupported and is not
presented.

This is a *separate mobility semantic* from the I-94 road-volume products. The dashboard and
reports never add taxi trips to road-sensor vehicle counts.

---

## 2. Provenance and preprocessing

| Item | Recorded value |
|---|---|
| Source | HDFS `hdfs://namenode:9000/silver/tlc_trips_clean` (read-only export) |
| Silver files scanned | 248 Parquet files (87,155,881 bytes) |
| Silver rows scanned | **2,926,120** |
| Columns read | `pickup_location_id`, `dropoff_location_id`, `trip_distance`, `fare_amount`, `total_amount` |
| Valid-zone rule | TLC location IDs within `[1, 265]` |
| Null zone rows excluded | **0** |
| Out-of-range zone rows excluded | **0** |
| Self-zone trip rows excluded | **152,309** (reported separately, not movement edges) |
| Trips represented by graph edges | **2,773,811** |
| Reconciliation | 2,773,811 + 152,309 = 2,926,120 scanned rows |
| Batching | Bounded 100,000-row Parquet batches, streamed; no full-table pandas load |
| Build wall time | 28.17 s on the local host |

Preprocessing is deterministic: the builder accumulates edge sums and distance/fare/total
sums per ordered `(pickup_zone, dropoff_zone)` pair in a single pass over bounded batches,
then constructs the graph. A second run over the same input produces byte-identical node,
edge and metric tables (verified by `tests/unit/test_extension_graph.py`).

Only **262 distinct zones** appear as either origin or destination. Zone IDs outside that
observed set are not fabricated as isolated nodes.

---

## 3. Graph structure

| Metric | Value |
|---|---|
| Nodes (zones) | **262** |
| Unique directed edges | **26,029** |
| Represented trips | **2,773,811** |
| Self-loop rows excluded | **152,309** |
| Graph type | directed, weighted |
| Edge weight | `trip_count` |
| Communities | **4** |
| Modularity | **0.20820184584066725** |
| PageRank sum | 0.9999999999999998 (normalised) |
| Maximum betweenness | 0.5517462422634837 |

Edge attributes: `trip_count`, `avg_trip_distance_miles`, `avg_fare_amount_usd`,
`avg_total_amount_usd`. Node attributes: `observed_as_pickup`, `observed_as_dropoff`,
`total_incident_trips`.

---

## 4. Algorithms and explicit settings

### 4.1 Degree

Directed in-degree and out-degree (number of distinct partner zones) plus trip-weighted
in/out degree (`weighted_in_degree`, `weighted_out_degree`, `weighted_degree`). The identity
`weighted_degree = weighted_in_degree + weighted_out_degree` holds for every node and is
asserted by the verifier.

### 4.2 PageRank

NetworkX `pagerank` on the directed graph with `weight="weight"`, `alpha=0.85`, `tol=1e-10`,
`max_iter=500`. PageRank is normalised to sum to 1. It measures the relative importance of
zones under the observed trip flow, not passenger demand or revenue.

### 4.3 Weighted betweenness

Betweenness uses NetworkX `betweenness_centrality` (normalised) with the explicit distance
transform:

```
distance(u, v) = 1 / log1p(trip_count(u, v))
```

**Justification:** betweenness requires a *cost* where larger values mean "farther". Raw
trip counts are a *strength* measure, so using them directly as distance would perversely
treat busy routes as expensive. The inverse-log transform is monotone decreasing in trip
count, keeps every edge positive, compresses the very heavy tail, and makes high-volume
corridors *shorter* paths. It is an analytical weighting, **not** travel time or physical
distance. This caveat is repeated in the graph metadata and the dashboard.

### 4.4 Communities

Louvain community detection (`networkx.community.louvain_communities`) on an **undirected
projection** whose edge weight is the sum of both directed trip counts, with `seed=42` and
`resolution=1.0`. The seed makes the partition reproducible. Communities are descriptive
clusters of observed OD flow; they are not ground-truth districts and have no official
geographic meaning here.

---

## 5. Actual results

### 5.1 Top origin zones (weighted out-degree)

| Zone | Departing trips | Out-degree | PageRank | Community |
|---:|---:|---:|---:|---:|
| 161 | 135,929 | 225 | 0.023944 | 3 |
| 132 | 134,941 | 257 | 0.011561 | 0 |
| 237 | 126,673 | 210 | 0.026415 | 3 |
| 236 | 119,669 | 201 | 0.029201 | 3 |
| 186 | 101,874 | 233 | 0.014835 | 1 |

### 5.2 Top destination zones (weighted in-degree)

| Zone | Arriving trips | In-degree | PageRank | Community |
|---:|---:|---:|---:|---:|
| 236 | 125,119 | 161 | 0.029201 | 3 |
| 237 | 114,313 | 156 | 0.026415 | 3 |
| 161 | 104,812 | 166 | 0.023944 | 3 |
| 230 | 85,275 | 164 | 0.018918 | 1 |
| 142 | 83,507 | 171 | 0.020382 | 2 |

### 5.3 Strongest directed edges

| Rank | Edge | Trips | Avg distance (mi) | Avg fare (USD) | Avg total (USD) |
|---:|---|---:|---:|---:|---:|
| 1 | 237 → 236 | 21,709 | 1.0581 | 8.9065 | 15.7420 |
| 2 | 236 → 237 | 19,268 | 1.0452 | 9.2990 | 16.0774 |
| 3 | 161 → 237 | 10,170 | 1.0742 | 9.8921 | 17.0586 |
| 4 | 142 → 239 | 8,884 | 0.9856 | 8.0678 | 14.9824 |
| 5 | 237 → 161 | 8,752 | 1.0573 | 9.8006 | 16.4713 |

The 237↔236 pair is a strong reciprocal corridor; its two directions are separate directed
edges and are not merged in the graph.

### 5.4 Centrality

Highest PageRank zones: **236** (0.029201), **237** (0.026415), **161** (0.023944),
**239** (0.020497), **142** (0.020382).

Highest betweenness zones: **132** (0.551746), **138** (0.085912), **140** (0.059144),
**137** (0.043811), **75** (0.036737).

Zone 132 is a strong bridge under the inverse-log distance transform even though it is not
the highest-PageRank zone, which is the expected difference between flow centrality and
shortest-path brokerage.

### 5.5 Communities

| Community | Zones | Total weighted degree |
|---:|---:|---:|
| 0 | 197 | 546,763 |
| 1 | 34 | 2,286,921 |
| 2 | 17 | 903,036 |
| 3 | 14 | 1,810,902 |

The partition is imbalanced (one large peripheral community and three dense cores). With
modularity 0.208 the separation is modest; this is reported rather than overstated.

### 5.6 Weighted degree distribution

| Statistic | Value |
|---|---:|
| Mean | 21,174.13 |
| Std. dev. | 47,458.90 |
| Min | 1 |
| 25th percentile | 395 |
| Median | 1,090.5 |
| 75th percentile | 7,553.25 |
| Max | 244,788 |

The distribution is extremely heavy-tailed: a small number of zones carry most trips.

---

## 6. Verification

`verify_graph_outputs()` re-reads the written files and checks:

| Check | Result |
|---|---|
| `node_row_count_matches_summary` | true |
| `edge_row_count_matches_summary` | true |
| `metrics_row_count_matches_nodes` | true |
| `unique_directed_edges` | true |
| `weight_sum_matches_represented_trips` | true |
| `zone_ids_valid` | true |
| `centrality_valid` | true |
| `community_membership_complete` | true |
| `graphml_present` | true |
| `metadata_matches_summary` | true |
| **Overall** | **passed** |

Evidence: `evidence/extensions/X01/graph_verification.json`, `graph_build.log`,
`build_resources.json`, and the generated `graph_summary.json` / `graph_metadata.json`.

---

## 7. Repeatability

* A fresh build over a genuine two-file Silver fixture with `batch_size=2500` and
  `batch_size=1000` produced identical `nodes.parquet`, `edges.parquet` and
  `node_metrics.parquet` frames and identical node/edge/trip/community counts.
* The full build is deterministic given the same Silver files; metadata records the
  per-file SHA-256 hashes of the scanned input files.
* The build does not modify HDFS or any core product.

---

## 8. Limitations

1. TLC taxi OD mobility is **not** a verified physical road network.
2. No official zone lookup or geometry was available locally; genuine zone IDs are retained
   without invented names or coordinates.
3. Edge counts are not weighted by passenger count or trip duration; averages describe
   observed accepted trips only.
4. Betweenness uses the explicit inverse-log trip-count distance transform and is an
   analytical weighting, not travel time.
5. Community detection is an undirected weighted projection and is descriptive, not a
   ground-truth partition.
6. TLC records cover January 2024 yellow taxis only and are supplied by technology providers
   without an accuracy warranty.
7. The graph is an extension product. The four official T07 products and their contracts are
   unchanged.

---

## 9. Reproduction

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\101_build_mobility_graph.ps1
```

The script:

1. checks free disk (>= 8 GiB guard);
2. verifies HDFS `/silver/tlc_trips_clean` is reachable in the existing NameNode container;
3. exports the Silver directory read-only to a temporary folder if not already present;
4. runs `python -m src.extensions.graph.builder` with 100,000-row batches;
5. writes `graph_build.log`, `graph_verification.json` and `build_resources.json` under
   `evidence/extensions/X01/`;
6. deletes only the temporary export it created (unless `-KeepExport` is passed).

The script never starts Spark, Kafka, Flink, Qdrant or the dashboard, and never writes to
HDFS.

---

## 10. Citations and technology references

- NetworkX 3.7 — graph construction, PageRank, betweenness, Louvain
  (<https://networkx.org/documentation/stable/>).
- Hagberg, A., Schult, D., Swart, P. (2008). *Exploring network structure, dynamics, and
  function using NetworkX*. SciPy 2008.
- Blondel, V. D., Guillaume, J.-L., Lambiotte, R., Lefebvre, E. (2008). *Fast unfolding of
  communities in large networks*. Journal of Statistical Mechanics.
- Page, L., Brin, S., Motwani, R., Winograd, T. (1999). *The PageRank citation ranking*.
  Stanford technical report.
- Brandes, U. (2001). *A faster algorithm for betweenness centrality*. Journal of
  Mathematical Sociology.
- NYC Taxi & Limousine Commission. *TLC Trip Record Data*.
  <https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page>
