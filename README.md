# WarehouseX — Enterprise-Scale Analytical Data Warehouse Platform

> **B.Tech CSE 2024-28 | System Design | Semester IV**  
> ITM Skills University — Case Study: Designing a Data Warehouse System

---

## Project Overview

WarehouseX is a Python-based simulation of an enterprise-scale analytical data warehouse platform, inspired by real-world systems like Snowflake and Google BigQuery. It demonstrates the complete lifecycle of analytical data:

- **Ingestion** — Multi-source ETL pipelines (CSV, JSON, streaming, in-memory)
- **Transformation** — Configurable transforms: rename, cast, fill nulls, deduplicate, derive, aggregate
- **Columnar Storage** — Partitioned Parquet/compressed-CSV storage with simulated replication
- **Distributed Query Engine** — SQL execution via in-memory SQLite + pandas with result caching
- **Metadata Management** — SQLite-backed catalog: tables, partitions, ETL logs, schema versions, query history
- **Access Control** — RBAC with SHA-256 authentication, session management, and audit logging
- **Backup & Recovery** — Full and incremental backups with SHA-256 checksum verification
- **Monitoring** — Real-time metrics, threshold alerting, and a coloured console dashboard
- **Job Scheduler** — Cron-based ETL orchestration with dependency resolution and retry logic

---

## System Architecture Diagrams

Five architecture diagrams are included in the `NewDiagrams/` folder:

| # | File | What it shows |
|---|---|---|
| 1 | `High-level_Topology_diagram.drawio.png` | Full 5-layer system overview — Sources → ETL → Core Platform → Storage → Presentation |
| 2 | `ETL_Workflow.drawio.png` | Complete Extract → Transform → Load pipeline with retry, checkpointing, and scheduler |
| 3 | `QueryExecutionEngine&OptimizationPipeline.drawio.png` | SQL query lifecycle — parse → plan → optimize → execute → cache → return |
| 4 | `HashRing_FailoverStratergy.drawio.png` | Distributed storage — hash ring partition assignment, replication, and node failover |
| 5 | `MetadataCatalogDatabaseDesign.drawio.png` | SQLite metadata catalog — all 5 tables with columns, star schema DB design |

```
NewDiagrams/
├── High-level_Topology_diagram.drawio.png
├── ETL_Workflow.drawio.png
├── QueryExecutionEngine&OptimizationPipeline.drawio.png
├── HashRing_FailoverStratergy.drawio.png
└── MetadataCatalogDatabaseDesign.drawio.png
```

---

## Project Structure

```
DataWarehouseSystem/
├── main.py                        # End-to-end demo script
├── architecture_diagram.py        # Generates architecture_diagram.png
├── requirements.txt               # Python dependencies
├── DOCUMENTATION.md               # Full project documentation
├── README.md                      # Quick-start guide
├── PRESENTATION.md                # Panel presentation guide
│
├── NewDiagrams/                   # Architecture diagrams (draw.io exports)
│   ├── High-level_Topology_diagram.drawio.png
│   ├── ETL_Workflow.drawio.png
│   ├── QueryExecutionEngine&OptimizationPipeline.drawio.png
│   ├── HashRing_FailoverStratergy.drawio.png
│   └── MetadataCatalogDatabaseDesign.drawio.png
│
├── warehousex/                    # Core platform package
│   ├── config.py                  # System-wide configuration constants
│   ├── models.py                  # Domain dataclasses
│   ├── etl/
│   │   ├── extractor.py           # Multi-source data extraction
│   │   ├── transformer.py         # Configurable data transformations
│   │   ├── loader.py              # Full/incremental load to columnar store
│   │   └── pipeline.py            # ETL orchestrator with retry & checkpointing
│   ├── storage/
│   │   ├── columnar_store.py      # Parquet/CSV columnar storage layer
│   │   └── partition_manager.py   # Hash-based partition assignment
│   ├── query/
│   │   ├── query_engine.py        # SQL engine (SQLite in-memory + pandas)
│   │   └── query_optimizer.py     # Stats, zone maps, join order, cost estimate
│   ├── metadata/
│   │   └── metadata_manager.py    # SQLite-backed catalog manager
│   ├── scheduler/
│   │   └── job_scheduler.py       # Cron scheduler with dependency resolution
│   ├── access/
│   │   └── access_control.py      # RBAC, auth, sessions, audit log
│   ├── backup/
│   │   └── backup_manager.py      # Full/incremental backup and recovery
│   └── monitoring/
│       └── monitor.py             # Metrics, alerts, console dashboard
│
├── database/
│   └── schema.sql                 # Complete DDL for all catalog tables
│
├── data/                          # Runtime data (auto-created)
│   ├── storage/                   # Columnar partition files
│   ├── backups/                   # Backup archives
│   └── checkpoints/               # ETL job checkpoints
│
└── logs/                          # Runtime logs (auto-created)
    ├── warehousex.log
    ├── audit.log
    └── metrics.csv
```

---

## Technology Stack

| Component            | Technology                          |
|----------------------|-------------------------------------|
| Language             | Python 3.9+                         |
| Columnar Storage     | Apache Parquet via pyarrow + pandas |
| Metadata Catalog     | SQLite 3 (stdlib)                   |
| Query Engine         | SQLite in-memory + pandas           |
| ETL Framework        | Pure Python (custom)                |
| Data Generation      | Faker                               |
| Visualisation        | Matplotlib                          |
| CLI Formatting       | Tabulate + Colorama                 |
| Scheduling           | Custom threading-based scheduler    |
| Authentication       | SHA-256 password hashing (stdlib)   |
| Compression          | Snappy (via pyarrow) / gzip         |
| Architecture Diagram | Matplotlib (patches + arrows)       |

---

## Dependencies

```
pandas>=1.5.0
numpy>=1.23.0
faker>=18.0.0
matplotlib>=3.6.0
tabulate>=0.9.0
colorama>=0.4.6
schedule>=1.2.0
pyarrow>=10.0.0
```

---

## Setup Instructions

### Prerequisites
- Python 3.9 or higher
- pip

### Step 1 — Clone the repository

```bash
git clone https://github.com/<your-username>/DataWarehouseSystem.git
cd DataWarehouseSystem
```

### Step 2 — Create a virtual environment (recommended)

```bash
python -m venv venv
source venv/bin/activate        # macOS / Linux
# venv\Scripts\activate         # Windows
```

### Step 3 — Install dependencies

```bash
pip install -r requirements.txt
```

---

## Execution Steps

### Run the full demo

```bash
python main.py
```

This runs the complete end-to-end workflow:
1. Initialises all platform components
2. Creates users with roles (admin, analyst, engineer)
3. Authenticates users and checks RBAC permissions
4. Registers table schemas (dim_product, dim_customer, sales_fact)
5. Generates 1000 rows of synthetic sales data
6. Runs 3 ETL jobs (extract → transform → load)
7. Executes 4 analytical SQL queries
8. Shows query optimizer statistics
9. Demonstrates the job scheduler
10. Runs full + incremental backup with checksum verification
11. Prints the monitoring dashboard
12. Generates the architecture diagram (`architecture_diagram.png`)

### Generate only the architecture diagram

```bash
python architecture_diagram.py
```

### Run individual components

```python
from warehousex.metadata import MetadataManager
from warehousex.storage import ColumnarStore
from warehousex.etl import Extractor, Transformer, Loader, ETLPipeline

# Initialise
metadata = MetadataManager()
store    = ColumnarStore()
loader   = Loader(store, metadata)
pipeline = ETLPipeline(Extractor(), Transformer(), loader, metadata)
```

---

## Module Descriptions

### `warehousex/config.py`
Central configuration: file paths, ETL retry settings, replication factor, cache TTL, session timeout, and monitoring thresholds.

### `warehousex/models.py`
Python dataclasses representing all domain objects: `ETLJob`, `TableSchema`, `ColumnDef`, `Partition`, `QueryRecord`, `User`, `Role`, `BackupRecord`, `MetricSnapshot`.

### `warehousex/metadata/metadata_manager.py`
SQLite-backed catalog providing: table/schema registration, partition map, ETL job log, versioned schema history, query history, and keyword search.

### `warehousex/storage/columnar_store.py`
Columnar storage using Parquet (with Snappy compression) or gzip-CSV fallback. Supports write/read by partition, full table reads, replica copies, and storage statistics.

### `warehousex/storage/partition_manager.py`
Hash-based partition-to-node assignment. Supports node addition with rebalancing and node failure simulation with replica fallback.

### `warehousex/etl/extractor.py`
Extracts data from CSV files, JSON files, dict lists (simulated DB), and streaming record batches. Supports watermark-based incremental extraction.

### `warehousex/etl/transformer.py`
Applies a configurable pipeline of transforms: column rename, type casting (with per-row error capture), null imputation, deduplication, derived columns (pandas eval), and aggregation (sum/count/mean/min/max).

### `warehousex/etl/loader.py`
Loads DataFrames into the columnar store. Supports full-load (partitioned by column) and incremental-load (watermark filtering). Registers each partition in the metadata catalog.

### `warehousex/etl/pipeline.py`
Orchestrates Extract → Transform → Load. Handles retry with exponential back-off, JSON checkpointing, and produces a structured summary report on completion.

### `warehousex/query/query_engine.py`
Executes SQL by loading partitions into an in-memory SQLite database and running `pd.read_sql_query`. Includes result caching with TTL, cache invalidation on table updates, and query history logging.

### `warehousex/query/query_optimizer.py`
Computes column statistics (min, max, distinct count, null count), zone maps, suggests optimal join order, applies predicate pushdown for partition pruning, and estimates query cost.

### `warehousex/scheduler/job_scheduler.py`
Thread-based scheduler with configurable intervals, dependency-graph resolution, retry-on-failure, and manual trigger/pause/resume/cancel controls.

### `warehousex/access/access_control.py`
RBAC with SHA-256 hashed passwords, UUID session tokens with 30-minute timeout, role assignment, per-request authorisation checks, and append-only audit log.

### `warehousex/backup/backup_manager.py`
Full backups (entire storage + metadata DB) and incremental backups (files modified since last run). SHA-256 checksum manifest for verification. Point-in-time restore with optional isolated test target.

### `warehousex/monitoring/monitor.py`
Records `MetricSnapshot` data points, evaluates configurable thresholds, prints a colour-coded ASCII dashboard, and exports metrics to CSV.

---

## Database Design

The metadata layer uses a relational star-schema approach:

| Table               | Purpose                                               |
|---------------------|-------------------------------------------------------|
| `tables_catalog`    | Registry of all managed analytical tables             |
| `partitions_catalog`| Partition → storage node mapping with replica status  |
| `etl_jobs`          | Complete audit log of every ETL job execution         |
| `schema_versions`   | Versioned DDL history for schema evolution tracking   |
| `query_history`     | Full query audit: SQL text, user, timing, row counts  |

Analytical data is organised in a **star schema** (fact_sales → dim_product, dim_customer, dim_date) with time-based partitioning (`year_month`) to enable efficient partition pruning on date-range queries.

---

## Descriptive Questions — Answers Summary

| Q  | Topic                       | Implementation Reference                          |
|----|-----------------------------|---------------------------------------------------|
| Q1 | Requirements Analysis       | `requirements.md` + `models.py`                   |
| Q2 | System Architecture Design  | `architecture_diagram.py` + `README.md`           |
| Q3 | Data Ingestion & Analytics  | `etl/` package + `query/` package                 |
| Q4 | Database Design             | `database/schema.sql` + `metadata_manager.py`     |
| Q5 | Algorithm & Implementation  | `etl/transformer.py`, `etl/pipeline.py`, `main.py`|
| Q6 | Scalability & Fault Tolerance| `partition_manager.py`, `job_scheduler.py`        |

---

## Future Scope

- **True distributed execution** — Replace SQLite in-memory with Apache Arrow Flight or Trino
- **Apache Kafka integration** — Real streaming ingestion via `confluent-kafka-python`
- **Apache Parquet zone maps** — Native row-group skipping using PyArrow metadata
- **Vectorised query execution** — Leverage DuckDB or Polars for faster analytical scans
- **REST API layer** — FastAPI-based query submission and admin endpoints
- **Web dashboard** — React + Plotly frontend for the analytics dashboard
- **Kubernetes deployment** — Helm chart for deploying WarehouseX on k8s
- **Data lineage graph** — Visualise ETL dependency DAGs with networkx or d3.js
- **Column-level encryption** — Per-column AES-256 encryption for sensitive attributes
- **Automatic schema evolution** — Backward-compatible ADD COLUMN with zero downtime

---

## GitHub Repository

> 📌 Upload this project to GitHub and add the link here:

```
https://github.com/<your-username>/DataWarehouseSystem
```

---

## Author

B.Tech CSE 2024-28 | System Design | Semester IV  
ITM Skills University
