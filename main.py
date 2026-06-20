"""
main.py
-------
End-to-end demonstration of the WarehouseX Data Warehouse Platform.

Workflow
--------
1.  Initialise all platform components
2.  Create users & assign roles (admin, analyst, engineer)
3.  Authenticate users and obtain session tokens
4.  Register table schemas (sales_fact, dim_product, dim_customer)
5.  Generate realistic sample data with Faker
6.  Run ETL pipeline: Extract → Transform → Load
7.  Execute analytical SQL queries
8.  Display query results
9.  Run a full backup and verify it
10. Show the monitoring dashboard
11. Print a final system summary

Run:
    python main.py
"""

import logging
import os
import sys
import uuid
from datetime import datetime

# ── Logging setup ─────────────────────────────────────────────────────────────
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.WARNING,          # keep console clean; detailed logs go to file
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler("logs/warehousex.log"),
        logging.StreamHandler(sys.stdout),
    ],
)
# Silence noisy sub-loggers in the demo
for mod in ["warehousex.etl", "warehousex.storage", "warehousex.query",
            "warehousex.metadata", "warehousex.access", "warehousex.backup",
            "warehousex.monitor", "warehousex.scheduler"]:
    logging.getLogger(mod).setLevel(logging.ERROR)

# ── Third-party imports ───────────────────────────────────────────────────────
try:
    from colorama import Fore, Style, init as colorama_init
    colorama_init(autoreset=True)
    HAS_COLOR = True
except ImportError:
    HAS_COLOR = False

try:
    from tabulate import tabulate
    HAS_TABULATE = True
except ImportError:
    HAS_TABULATE = False

try:
    from faker import Faker
    fake = Faker()
    HAS_FAKER = True
except ImportError:
    HAS_FAKER = False
    fake = None

import pandas as pd

# ── WarehouseX imports ────────────────────────────────────────────────────────
from warehousex.metadata import MetadataManager
from warehousex.storage import ColumnarStore, PartitionManager
from warehousex.etl import Extractor, Transformer, Loader, ETLPipeline
from warehousex.query import QueryEngine, QueryOptimizer
from warehousex.scheduler import JobScheduler
from warehousex.access import AccessControlManager
from warehousex.backup import BackupManager
from warehousex.monitoring import Monitor
from warehousex.models import (
    TableSchema, ColumnDef, ETLJob, SchemaVersion
)
from warehousex.config import STORAGE_PATH, BACKUP_PATH


# ── Helpers ───────────────────────────────────────────────────────────────────

def _c(color, text):
    return f"{color}{text}{Style.RESET_ALL}" if HAS_COLOR else text

def _header(title):
    bar = "═" * 60
    print()
    print(_c(Fore.CYAN, bar))
    print(_c(Fore.CYAN, f"  {title}"))
    print(_c(Fore.CYAN, bar))

def _ok(msg):
    print(_c(Fore.GREEN, f"  ✓ {msg}"))

def _info(msg):
    print(f"    {msg}")

def _show_table(df, title="", max_rows=10):
    if df is None or df.empty:
        print("    (no results)")
        return
    sample = df.head(max_rows)
    if HAS_TABULATE:
        print(f"\n    {title}")
        print(tabulate(sample, headers="keys", tablefmt="rounded_outline",
                       showindex=False))
        if len(df) > max_rows:
            print(f"    … {len(df) - max_rows} more rows not shown")
    else:
        print(f"\n    {title}")
        print(sample.to_string(index=False))


# ── Data generators ───────────────────────────────────────────────────────────

def generate_products(n=20):
    categories = ["Electronics", "Clothing", "Food", "Books", "Home", "Sports"]
    rows = []
    for i in range(1, n + 1):
        rows.append({
            "product_id": i,
            "product_name": (fake.word().capitalize() + " " + fake.word().capitalize())
                            if HAS_FAKER else f"Product-{i}",
            "category": categories[i % len(categories)],
            "unit_price": round(10 + (i * 3.7) % 490, 2),
        })
    return pd.DataFrame(rows)

def generate_customers(n=50):
    segments = ["Enterprise", "SMB", "Consumer"]
    regions  = ["North", "South", "East", "West", "Central"]
    rows = []
    for i in range(1, n + 1):
        rows.append({
            "customer_id": i,
            "customer_name": fake.company() if HAS_FAKER else f"Customer-{i}",
            "region": regions[i % len(regions)],
            "segment": segments[i % len(segments)],
        })
    return pd.DataFrame(rows)

def generate_sales(products_df, customers_df, n=1000):
    import random
    rows = []
    pids = products_df["product_id"].tolist()
    cids = customers_df["customer_id"].tolist()
    prices = dict(zip(products_df["product_id"], products_df["unit_price"]))
    for i in range(1, n + 1):
        pid = random.choice(pids)
        cid = random.choice(cids)
        qty = random.randint(1, 20)
        up  = prices[pid]
        month = f"2024-{str(random.randint(1, 12)).zfill(2)}"
        rows.append({
            "sale_id":      i,
            "product_id":   pid,
            "customer_id":  cid,
            "quantity":     qty,
            "unit_price":   up,
            "total_amount": round(qty * up, 2),
            "year_month":   month,
        })
    return pd.DataFrame(rows)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print()
    print(_c(Fore.MAGENTA,
             "╔══════════════════════════════════════════════════════════╗"))
    print(_c(Fore.MAGENTA,
             "║       WarehouseX — Data Warehouse Platform Demo          ║"))
    print(_c(Fore.MAGENTA,
             "╚══════════════════════════════════════════════════════════╝"))

    # ── 1. Initialise components ──────────────────────────────────────────────
    _header("1. Initialising Platform Components")

    metadata   = MetadataManager()
    store      = ColumnarStore(STORAGE_PATH)
    partmgr    = PartitionManager(num_nodes=4)
    extractor  = Extractor()
    transformer = Transformer()
    loader     = Loader(store, metadata)
    pipeline   = ETLPipeline(extractor, transformer, loader, metadata)
    qengine    = QueryEngine(store, metadata)
    optimizer  = QueryOptimizer()
    acm        = AccessControlManager()
    backup_mgr = BackupManager(store, metadata, BACKUP_PATH)
    monitor    = Monitor(metadata)
    scheduler  = JobScheduler(pipeline, metadata)

    _ok("All components initialised")
    _info(f"Storage path : {STORAGE_PATH}")
    _info(f"Metadata DB  : warehousex.db")

    # ── 2. Users & roles ──────────────────────────────────────────────────────
    _header("2. Creating Users & Assigning Roles")

    users_to_create = [
        ("admin_user",    "Admin@123",    "admin"),
        ("alice_analyst", "Alice@123",    "analyst"),
        ("bob_engineer",  "Bob@123",      "engineer"),
    ]
    created_users = {}
    for uname, pwd, role in users_to_create:
        try:
            u = acm.create_user(uname, pwd, initial_roles=[role])
            created_users[uname] = pwd
            _ok(f"User '{uname}' created with role '{role}'")
        except ValueError:
            # User already exists (re-run scenario)
            created_users[uname] = pwd
            _ok(f"User '{uname}' already exists — skipping creation")

    # ── 3. Authentication ─────────────────────────────────────────────────────
    _header("3. Authenticating Users")

    tokens = {}
    for uname, pwd in created_users.items():
        token = acm.authenticate(uname, pwd)
        if token:
            tokens[uname] = token
            _ok(f"'{uname}' authenticated — token: {token[:12]}…")
        else:
            print(_c(Fore.RED, f"  ✗ Authentication failed for '{uname}'"))

    # Authorisation check demo
    alice_token = tokens.get("alice_analyst", "")
    can_select = acm.authorize(alice_token, "SELECT", "sales_fact")
    can_drop   = acm.authorize(alice_token, "DROP",   "sales_fact")
    _info(f"alice_analyst SELECT on sales_fact : {'GRANTED' if can_select else 'DENIED'}")
    _info(f"alice_analyst DROP   on sales_fact : {'GRANTED' if can_drop   else 'DENIED'}")

    # ── 4. Register table schemas ─────────────────────────────────────────────
    _header("4. Registering Table Schemas")

    tables = [
        TableSchema(
            table_id="t001",
            table_name="dim_product",
            columns=[
                ColumnDef("product_id",   "int",    nullable=False),
                ColumnDef("product_name", "string", nullable=False),
                ColumnDef("category",     "string"),
                ColumnDef("unit_price",   "float"),
            ],
            partition_key="category",
            owner="bob_engineer",
        ),
        TableSchema(
            table_id="t002",
            table_name="dim_customer",
            columns=[
                ColumnDef("customer_id",   "int",    nullable=False),
                ColumnDef("customer_name", "string", nullable=False),
                ColumnDef("region",        "string"),
                ColumnDef("segment",       "string"),
            ],
            partition_key="region",
            owner="bob_engineer",
        ),
        TableSchema(
            table_id="t003",
            table_name="sales_fact",
            columns=[
                ColumnDef("sale_id",      "int",    nullable=False),
                ColumnDef("product_id",   "int"),
                ColumnDef("customer_id",  "int"),
                ColumnDef("quantity",     "int"),
                ColumnDef("unit_price",   "float"),
                ColumnDef("total_amount", "float"),
                ColumnDef("year_month",   "string", is_partition_key=True),
            ],
            partition_key="year_month",
            owner="bob_engineer",
        ),
    ]

    for schema in tables:
        metadata.create_table(schema)
        _ok(f"Schema registered: {schema.table_name} (partitioned by '{schema.partition_key}')")

    # ── 5. Generate sample data ───────────────────────────────────────────────
    _header("5. Generating Sample Data")

    products_df  = generate_products(20)
    customers_df = generate_customers(50)
    sales_df     = generate_sales(products_df, customers_df, 1000)

    _ok(f"Products  : {len(products_df)} rows")
    _ok(f"Customers : {len(customers_df)} rows")
    _ok(f"Sales     : {len(sales_df)} rows across {sales_df['year_month'].nunique()} months")

    # ── 6. ETL Pipeline ───────────────────────────────────────────────────────
    _header("6. Running ETL Pipelines")

    etl_jobs = [
        (products_df,  "dim_product",  "category",   "t001-load-products"),
        (customers_df, "dim_customer", "region",     "t002-load-customers"),
        (sales_df,     "sales_fact",   "year_month", "t003-load-sales"),
    ]

    transform_config = {
        "fill_nulls": {"category": "Unknown", "region": "Unknown", "segment": "Unknown"},
        "deduplicate": True,
    }

    for df, table, part_col, job_name in etl_jobs:
        job = ETLJob(
            job_id=str(uuid.uuid4())[:8],
            job_name=job_name,
            source="in-memory",
            target_table=table,
        )
        summary = pipeline.run_job(
            job,
            source_path="in-memory",
            target_table=table,
            partition_col=part_col,
            transform_config=transform_config,
            source_type="memory",
            records=df.to_dict("records"),
        )
        status_color = Fore.GREEN if HAS_COLOR and summary["status"] == "completed" else Fore.RED if HAS_COLOR else ""
        print(f"  {_c(status_color, '✓')} ETL '{job_name}': "
              f"{summary['records_loaded']} rows loaded | "
              f"{summary['records_rejected']} rejected | "
              f"{summary['elapsed_seconds']}s")

    # ── 7. Compression stats ──────────────────────────────────────────────────
    print()
    comp = store.apply_compression_stats(sales_df)
    _info(f"Compression — raw: {comp['raw_bytes']:,} B  "
          f"→ compressed: {comp['compressed_bytes']:,} B  "
          f"(ratio: {comp['compression_ratio']}×)")

    # ── 8. Analytical queries ─────────────────────────────────────────────────
    _header("7. Executing Analytical SQL Queries")

    queries = [
        (
            "Q1 — Total Revenue by Product Category",
            """
            SELECT p.category,
                   COUNT(s.sale_id)       AS total_orders,
                   SUM(s.total_amount)    AS total_revenue,
                   ROUND(AVG(s.total_amount), 2) AS avg_order_value
            FROM   sales_fact s
            JOIN   dim_product p ON s.product_id = p.product_id
            GROUP  BY p.category
            ORDER  BY total_revenue DESC
            """,
        ),
        (
            "Q2 — Top 10 Customers by Revenue",
            """
            SELECT c.customer_name,
                   c.region,
                   c.segment,
                   SUM(s.total_amount)  AS total_spent,
                   COUNT(s.sale_id)     AS orders
            FROM   sales_fact s
            JOIN   dim_customer c ON s.customer_id = c.customer_id
            GROUP  BY c.customer_name, c.region, c.segment
            ORDER  BY total_spent DESC
            LIMIT  10
            """,
        ),
        (
            "Q3 — Monthly Revenue Trend (2024)",
            """
            SELECT year_month,
                   COUNT(sale_id)       AS orders,
                   SUM(total_amount)    AS revenue,
                   SUM(quantity)        AS units_sold
            FROM   sales_fact
            GROUP  BY year_month
            ORDER  BY year_month
            """,
        ),
        (
            "Q4 — Revenue by Customer Segment & Region",
            """
            SELECT c.segment,
                   c.region,
                   ROUND(SUM(s.total_amount), 2) AS revenue
            FROM   sales_fact s
            JOIN   dim_customer c ON s.customer_id = c.customer_id
            GROUP  BY c.segment, c.region
            ORDER  BY c.segment, revenue DESC
            """,
        ),
    ]

    user_token = tokens.get("alice_analyst", "")

    for title, sql in queries:
        if not acm.authorize(user_token, "SELECT", "sales_fact"):
            print(_c(Fore.RED, f"  ✗ Not authorised to run: {title}"))
            continue

        result_df, qr = qengine.execute(sql.strip(), user="alice_analyst")
        status_color = Fore.GREEN if HAS_COLOR and qr.status == "completed" else Fore.RED if HAS_COLOR else ""
        print(f"\n  {_c(status_color, '●')} {title}")
        _info(f"Query ID: {qr.query_id}  |  Status: {qr.status}  "
              f"|  Rows: {qr.rows_returned}  |  Bytes scanned: {qr.bytes_scanned:,}")
        _show_table(result_df, title)

    # ── 9. Query optimiser demo ───────────────────────────────────────────────
    _header("8. Query Optimizer — Column Statistics")

    sample = sales_df[["total_amount", "quantity", "year_month"]].head(500)
    stats  = optimizer.compute_table_stats(sample)
    for col, s in stats.items():
        _info(f"{col:15s} : min={s.get('min', 'N/A')!s:>10}  "
              f"max={s.get('max', 'N/A')!s:>10}  "
              f"distinct={s['distinct_count']:>4}  "
              f"nulls={s['null_count']}")

    zone_min, zone_max = optimizer.get_zone_map(sample, "total_amount")
    _info(f"\n  Zone map for 'total_amount': [{zone_min}, {zone_max}]")

    # ── 10. Scheduler demo ────────────────────────────────────────────────────
    _header("9. Job Scheduler Demo")

    refresh_job = ETLJob(
        job_id=str(uuid.uuid4())[:8],
        job_name="daily-sales-refresh",
        source="in-memory",
        target_table="sales_fact",
    )
    scheduler.schedule_job(refresh_job, interval_seconds=86400)
    _ok(f"Scheduled '{refresh_job.job_name}' — interval: 86400s (daily)")

    for j in scheduler.list_jobs():
        _info(f"Job: {j['job_name']:30s}  Status: {j['status']:12s}  "
              f"Next run: {j.get('next_run', 'N/A')}")

    # ── 11. Storage stats ─────────────────────────────────────────────────────
    _header("10. Storage Statistics")

    stats_raw = store.get_storage_stats()
    _ok(f"Total stored: {stats_raw['total_mb']} MB across {stats_raw['total_tables']} tables")
    for tbl, parts in stats_raw["partitions_per_table"].items():
        size_kb = round(stats_raw["bytes_per_table"].get(tbl, 0) / 1024, 1)
        _info(f"{tbl:20s} : {parts:3d} partitions,  {size_kb:8.1f} KB")

    # Cluster status
    cluster = partmgr.get_cluster_status()
    _info(f"\n  Cluster nodes : {cluster['nodes']}")
    _info(f"  Failed nodes  : {cluster['failed_nodes'] or 'None'}")

    # ── 12. Backup ────────────────────────────────────────────────────────────
    _header("11. Backup & Verification")

    record = backup_mgr.full_backup()
    _ok(f"Full backup completed  — ID: {record.backup_id}  Path: {record.path}")

    verified = backup_mgr.verify_backup(record.backup_id)
    _ok(f"Backup verification   : {'PASSED' if verified else 'FAILED'}")

    inc_record = backup_mgr.incremental_backup()
    _ok(f"Incremental backup    — ID: {inc_record.backup_id}")

    _info(f"\n  Backups on file:")
    for b in backup_mgr.list_backups():
        _info(f"  [{b['type']:12s}] ID={b['backup_id']}  ts={b['timestamp']}  status={b['status']}")

    # ── 13. Monitoring dashboard ──────────────────────────────────────────────
    _header("12. System Monitoring Dashboard")

    monitor.record_metric("ETL",     "active_jobs",    len(metadata.get_etl_jobs(status="running")))
    monitor.record_metric("ETL",     "completed_jobs", len(metadata.get_etl_jobs(status="completed")))
    monitor.record_metric("Storage", "total_mb",       stats_raw["total_mb"])
    monitor.record_metric("Query",   "queries_total",  len(metadata.get_query_history()))
    engine_stats = qengine.get_engine_stats()
    monitor.record_metric("Query",   "cache_hit_rate", engine_stats["cache_hit_rate"])

    monitor.set_threshold("total_mb", 1024)   # alert if storage > 1 GB

    monitor.print_dashboard()
    monitor.export_metrics_csv("logs/metrics.csv")
    _ok("Metrics exported to logs/metrics.csv")

    # ── 14. Metadata search ───────────────────────────────────────────────────
    _header("13. Metadata Search & Catalog Stats")

    results = metadata.search("sales")
    _ok(f"Search 'sales' → {len(results['tables'])} table(s) found")
    for t in results["tables"]:
        _info(f"  Table: {t['table_name']}  (owner: {t['owner']})")

    stats_catalog = metadata.get_table_stats()
    _info(f"\n  Catalog summary:")
    for k, v in stats_catalog.items():
        _info(f"    {k:22s}: {v}")

    # ── 15. Architecture diagram ──────────────────────────────────────────────
    _header("14. Generating Architecture Diagram")
    try:
        from architecture_diagram import build_diagram
        build_diagram()
        _ok("Architecture diagram saved: architecture_diagram.png")
    except Exception as exc:
        print(_c(Fore.YELLOW, f"  ⚠ Diagram generation skipped: {exc}"))

    # ── Final summary ─────────────────────────────────────────────────────────
    _header("✅ Demo Complete — Platform Summary")
    _ok(f"Tables registered       : {stats_catalog['tables']}")
    _ok(f"Partitions created      : {stats_catalog['partitions']}")
    _ok(f"ETL jobs completed      : {stats_catalog['etl_completed']}")
    _ok(f"ETL jobs failed         : {stats_catalog['etl_failed']}")
    _ok(f"Queries executed        : {stats_catalog['queries_executed']}")
    _ok(f"Cache hit rate          : {engine_stats['cache_hit_rate']}%")
    _ok(f"Storage used            : {stats_raw['total_mb']} MB")
    _ok(f"Backups created         : {len(backup_mgr.list_backups())}")
    _ok(f"Platform ready ✓")
    print()


if __name__ == "__main__":
    main()
