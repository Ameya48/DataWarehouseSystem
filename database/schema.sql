-- ============================================================
-- WarehouseX  –  Database Schema (SQLite / portable SQL DDL)
-- ============================================================
-- This file documents every catalog and log table used by the
-- WarehouseX metadata layer.  The MetadataManager executes
-- equivalent CREATE TABLE IF NOT EXISTS statements on startup.
-- ============================================================


-- ------------------------------------------------------------
-- 1. Tables Catalog
-- Stores one row per managed analytical table.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tables_catalog (
    table_id        TEXT PRIMARY KEY,          -- UUID
    table_name      TEXT UNIQUE NOT NULL,      -- e.g. "sales_fact"
    schema_id       TEXT,                      -- FK → schema_versions
    owner           TEXT,                      -- owning user/team
    created_at      TEXT,                      -- ISO-8601 UTC timestamp
    schema_version  INTEGER DEFAULT 1          -- current schema version number
);


-- ------------------------------------------------------------
-- 2. Partitions Catalog
-- Maps each partition to the storage nodes holding its replicas.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS partitions_catalog (
    partition_id        TEXT PRIMARY KEY,      -- UUID
    table_id            TEXT NOT NULL,         -- FK → tables_catalog
    partition_key_value TEXT,                  -- e.g. "2024-01" (month partition)
    storage_nodes       TEXT,                  -- JSON array of node IDs
    replica_status      TEXT DEFAULT 'healthy',-- healthy | degraded | rebuilding
    last_modified       TEXT,                  -- ISO-8601 UTC timestamp
    FOREIGN KEY (table_id) REFERENCES tables_catalog (table_id)
);

CREATE INDEX IF NOT EXISTS idx_partitions_table
    ON partitions_catalog (table_id);


-- ------------------------------------------------------------
-- 3. ETL Jobs Log
-- Records every ETL job execution for audit and observability.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS etl_jobs (
    job_id              TEXT PRIMARY KEY,      -- UUID
    job_name            TEXT,                  -- human-readable name
    source              TEXT,                  -- source path or topic
    target_table        TEXT,                  -- destination table name
    start_time          TEXT,                  -- ISO-8601 UTC
    end_time            TEXT,                  -- ISO-8601 UTC (NULL if running)
    status              TEXT,                  -- pending|running|completed|failed
    records_extracted   INTEGER DEFAULT 0,
    records_loaded      INTEGER DEFAULT 0,
    records_rejected    INTEGER DEFAULT 0,
    error_message       TEXT,                  -- NULL on success
    checkpoint          TEXT                   -- path to last checkpoint file
);

CREATE INDEX IF NOT EXISTS idx_etl_jobs_status
    ON etl_jobs (status);

CREATE INDEX IF NOT EXISTS idx_etl_jobs_target
    ON etl_jobs (target_table);


-- ------------------------------------------------------------
-- 4. Schema Versions
-- Versioned history of every table schema.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS schema_versions (
    schema_id           TEXT PRIMARY KEY,      -- "schema-<table_id>"
    table_id            TEXT,                  -- FK → tables_catalog
    version             INTEGER,               -- monotonically increasing
    column_definitions  TEXT,                  -- JSON: [{name, data_type, nullable, is_partition_key}]
    effective_timestamp TEXT,                  -- ISO-8601 UTC when version became active
    FOREIGN KEY (table_id) REFERENCES tables_catalog (table_id)
);


-- ------------------------------------------------------------
-- 5. Query History
-- Audit log of every SQL query submitted to the query engine.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS query_history (
    query_id        TEXT PRIMARY KEY,          -- short UUID
    username        TEXT,                      -- submitting user
    sql_text        TEXT,                      -- full SQL statement
    submitted_at    TEXT,                      -- ISO-8601 UTC
    completed_at    TEXT,                      -- ISO-8601 UTC (NULL if pending)
    status          TEXT,                      -- pending|running|completed|failed
    rows_returned   INTEGER DEFAULT 0,
    bytes_scanned   INTEGER DEFAULT 0,
    node_id         TEXT                       -- query coordinator node
);

CREATE INDEX IF NOT EXISTS idx_query_history_user
    ON query_history (username);

CREATE INDEX IF NOT EXISTS idx_query_history_status
    ON query_history (status);


-- ============================================================
-- Star-Schema Example: Sales Data Warehouse
-- Fact + Dimension tables for WarehouseX analytical workloads.
-- ============================================================

-- Dimension: Product
CREATE TABLE IF NOT EXISTS dim_product (
    product_id      INTEGER PRIMARY KEY,
    product_name    TEXT NOT NULL,
    category        TEXT,
    unit_price      REAL
);

-- Dimension: Customer
CREATE TABLE IF NOT EXISTS dim_customer (
    customer_id     INTEGER PRIMARY KEY,
    customer_name   TEXT NOT NULL,
    region          TEXT,
    segment         TEXT
);

-- Dimension: Date
CREATE TABLE IF NOT EXISTS dim_date (
    date_id         INTEGER PRIMARY KEY,       -- YYYYMMDD integer key
    full_date       TEXT,                      -- ISO date string
    year            INTEGER,
    month           INTEGER,
    day             INTEGER,
    quarter         INTEGER
);

-- Fact: Sales
-- Partitioned by year_month (handled by columnar storage layer).
CREATE TABLE IF NOT EXISTS fact_sales (
    sale_id         INTEGER PRIMARY KEY,
    date_id         INTEGER,                   -- FK → dim_date
    product_id      INTEGER,                   -- FK → dim_product
    customer_id     INTEGER,                   -- FK → dim_customer
    quantity        INTEGER,
    unit_price      REAL,
    total_amount    REAL,
    year_month      TEXT,                      -- partition key e.g. "2024-01"
    FOREIGN KEY (date_id)     REFERENCES dim_date (date_id),
    FOREIGN KEY (product_id)  REFERENCES dim_product (product_id),
    FOREIGN KEY (customer_id) REFERENCES dim_customer (customer_id)
);

CREATE INDEX IF NOT EXISTS idx_fact_sales_date
    ON fact_sales (date_id);

CREATE INDEX IF NOT EXISTS idx_fact_sales_product
    ON fact_sales (product_id);

CREATE INDEX IF NOT EXISTS idx_fact_sales_yearmonth
    ON fact_sales (year_month);
