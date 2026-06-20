"""
architecture_diagram.py  —  WarehouseX
Clean, presentation-ready system architecture diagram.
- Simple top-to-bottom flow
- Straight arrows only, no crossing
- Each box has a title + short subtitle
- Plenty of white space
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch

OUT    = "architecture_diagram.png"
FIG_W  = 24
FIG_H  = 28
BG     = "#FFFFFF"

# colour per layer: (box-fill, box-border, title-text)
COLORS = {
    "title":   ("#1565C0", "#1565C0", "#FFFFFF"),
    "source":  ("#E3F2FD", "#1565C0", "#0D47A1"),
    "etl":     ("#E8F5E9", "#2E7D32", "#1B5E20"),
    "core":    ("#FFF8E1", "#F57F17", "#E65100"),
    "storage": ("#FCE4EC", "#C62828", "#B71C1C"),
    "present": ("#EDE7F6", "#4527A0", "#311B92"),
    "cross":   ("#F3E5F5", "#6A1B9A", "#4A148C"),
}

# ── primitives ─────────────────────────────────────────────────────────────────

def rbox(ax, x, y, w, h, title, subtitle="", style="core", zorder=3):
    fc, ec, tc = COLORS[style]
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.12",
        linewidth=2, edgecolor=ec, facecolor=fc, zorder=zorder))
    if subtitle:
        ax.text(x + w/2, y + h*0.62, title,
                ha="center", va="center",
                fontsize=9, fontweight="bold", color=tc, zorder=zorder+1)
        ax.text(x + w/2, y + h*0.28, subtitle,
                ha="center", va="center",
                fontsize=7.5, color="#444444", zorder=zorder+1)
    else:
        ax.text(x + w/2, y + h/2, title,
                ha="center", va="center",
                fontsize=9, fontweight="bold", color=tc, zorder=zorder+1)


def section_label(ax, x, y, text, style="core"):
    _, ec, _ = COLORS[style]
    ax.text(x, y, text,
            fontsize=8, fontweight="bold", color=ec, va="center")


def down_arrow(ax, x, y_top, y_bot, label="", color="#90A4AE"):
    """Straight vertical arrow going down."""
    ax.annotate("",
                xy=(x, y_bot), xytext=(x, y_top),
                arrowprops=dict(
                    arrowstyle="-|>",
                    color=color, lw=1.8,
                    mutation_scale=14),
                zorder=5)
    if label:
        ax.text(x + 0.12, (y_top + y_bot) / 2, label,
                fontsize=7, color=color, va="center",
                bbox=dict(facecolor="#FFFFFFCC", edgecolor="none",
                          boxstyle="round,pad=0.1"),
                zorder=6)


def right_arrow(ax, x_left, x_right, y, label="", color="#90A4AE"):
    """Straight horizontal arrow going right."""
    ax.annotate("",
                xy=(x_right, y), xytext=(x_left, y),
                arrowprops=dict(
                    arrowstyle="-|>",
                    color=color, lw=1.8,
                    mutation_scale=14),
                zorder=5)
    if label:
        ax.text((x_left + x_right) / 2, y + 0.10, label,
                fontsize=6.8, color=color, ha="center",
                bbox=dict(facecolor="#FFFFFFCC", edgecolor="none",
                          boxstyle="round,pad=0.1"),
                zorder=6)


def build():
    fig, ax = plt.subplots(figsize=(FIG_W, FIG_H))
    ax.set_xlim(0, FIG_W)
    ax.set_ylim(0, FIG_H)
    ax.axis("off")
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)

    # ── TITLE ──────────────────────────────────────────────────────────────────
    fc, ec, tc = COLORS["title"]
    ax.add_patch(FancyBboxPatch((0.3, FIG_H - 1.5), FIG_W - 0.6, 1.2,
                                boxstyle="round,pad=0.1",
                                linewidth=0, facecolor=fc, zorder=3))
    ax.text(FIG_W / 2, FIG_H - 0.75,
            "WarehouseX — System Architecture",
            ha="center", va="center",
            fontsize=20, fontweight="bold", color="white", zorder=4)
    ax.text(FIG_W / 2, FIG_H - 1.25,
            "Enterprise-Scale Analytical Data Warehouse  ·  B.Tech CSE 2024-28  ·  ITM Skills University",
            ha="center", va="center", fontsize=8.5, color="#BBDEFB", zorder=4)

    # ==========================================================================
    #  COLUMN LAYOUT
    #
    #  The diagram has a MAIN COLUMN (left, wide) and a SIDE COLUMN (right).
    #  Layers flow top → bottom in the main column.
    #  Cross-cutting services sit in the side column.
    #
    #  Main column  x: 0.4 → 17.8   width = 17.4
    #  Gap          x: 17.8 → 18.4
    #  Side column  x: 18.4 → 23.6  width = 5.2
    #
    #  Layers (y from top, going down):
    #   L1 Sources     y_top = 24.8
    #   L2 ETL         y_top = 21.5
    #   L3 Core        y_top = 18.0
    #   L4 Storage     y_top = 14.0
    #   L5 Presentation y_top = 10.2
    # ==========================================================================

    MX  = 0.4      # main column left
    MW  = 17.4     # main column width
    SX  = 18.5     # side column left
    SW  = 5.0      # side column width
    GAP = 0.35     # gap between boxes in a row
    BH  = 1.65     # standard box height
    ROW_LABEL_X = MX  # x for row label

    # ──────────────────────────────────────────────────────────────────────────
    # LAYER 1 — SOURCE SYSTEMS
    # ──────────────────────────────────────────────────────────────────────────
    L1_TOP = 25.8
    section_label(ax, MX, L1_TOP + 0.22, "① SOURCE SYSTEMS", "source")

    sources = [
        ("Relational DB",   "MySQL · PostgreSQL\nJDBC / CDC"),
        ("Flat Files",      "CSV · JSON · XML\nBatch ingestion"),
        ("Parquet / ORC",   "S3 · HDFS\nColumnar binary"),
        ("Kafka Streams",   "Real-time topics\nOffset consumption"),
        ("REST API",        "HTTP · OAuth2\nWebhook polling"),
        ("SaaS / CRM",      "Salesforce · SAP\nDelta sync"),
    ]
    n  = len(sources)
    bw = (MW - GAP * (n - 1)) / n
    L1_Y = L1_TOP - BH - 0.35
    for i, (title, sub) in enumerate(sources):
        bx = MX + i * (bw + GAP)
        rbox(ax, bx, L1_Y, bw, BH, title, sub, "source")

    # ──────────────────────────────────────────────────────────────────────────
    # ARROW: L1 → L2
    # ──────────────────────────────────────────────────────────────────────────
    L1_BOT = L1_Y
    L2_TOP = L1_BOT - 0.55
    # one clean centred arrow
    ax_mid = MX + MW / 2
    down_arrow(ax, ax_mid, L1_BOT, L2_TOP - 0.05,
               label="raw data", color=COLORS["source"][1])

    # ──────────────────────────────────────────────────────────────────────────
    # LAYER 2 — ETL PIPELINE
    # ──────────────────────────────────────────────────────────────────────────
    section_label(ax, MX, L2_TOP + 0.18, "② ETL PIPELINE", "etl")

    etl = [
        ("Extractor",      "CSV · JSON · Stream\nWatermark / incremental"),
        ("Transformer",    "Rename · Cast · Dedup\nDerive · Aggregate"),
        ("Loader",         "Full load / Incremental\nWrite Parquet partitions"),
        ("Orchestrator",   "Retry (3×) · Checkpoint\nJob summary report"),
        ("Job Scheduler",  "Cron schedule · DAG deps\nPause / Resume / Cancel"),
    ]
    n  = len(etl)
    bw = (MW - GAP * (n - 1)) / n
    L2_Y = L2_TOP - BH - 0.35
    etl_centers = []
    for i, (title, sub) in enumerate(etl):
        bx = MX + i * (bw + GAP)
        rbox(ax, bx, L2_Y, bw, BH, title, sub, "etl")
        etl_centers.append(bx + bw / 2)

    # horizontal flow arrows inside ETL row
    for i in range(n - 1):
        x_from = MX + i * (bw + GAP) + bw
        x_to   = MX + (i + 1) * (bw + GAP)
        right_arrow(ax, x_from, x_to, L2_Y + BH / 2, color=COLORS["etl"][1])

    # ──────────────────────────────────────────────────────────────────────────
    # ARROW: L2 → L3
    # ──────────────────────────────────────────────────────────────────────────
    L2_BOT = L2_Y
    L3_TOP = L2_BOT - 0.55
    down_arrow(ax, ax_mid, L2_BOT, L3_TOP - 0.05,
               label="transformed data", color=COLORS["etl"][1])

    # ──────────────────────────────────────────────────────────────────────────
    # LAYER 3 — CORE PLATFORM
    # ──────────────────────────────────────────────────────────────────────────
    section_label(ax, MX, L3_TOP + 0.18, "③ CORE PLATFORM", "core")

    core = [
        ("Query Engine",     "Execute SQL · Cache results\nPartition pruning"),
        ("Query Optimizer",  "Column stats · Zone maps\nJoin order · Cost est."),
        ("Metadata Manager", "Table catalog · ETL logs\nSchema versions · Search"),
        ("Access Control",   "SHA-256 auth · RBAC\nSessions · Audit log"),
        ("Schema Registry",  "Versioned DDL history\nBackward-compat checks"),
    ]
    n  = len(core)
    bw = (MW - GAP * (n - 1)) / n
    L3_Y = L3_TOP - BH - 0.35
    core_centers = []
    for i, (title, sub) in enumerate(core):
        bx = MX + i * (bw + GAP)
        rbox(ax, bx, L3_Y, bw, BH, title, sub, "core")
        core_centers.append(bx + bw / 2)

    # horizontal connector lines inside core row
    for i in range(n - 1):
        x_from = MX + i * (bw + GAP) + bw
        x_to   = MX + (i + 1) * (bw + GAP)
        right_arrow(ax, x_from, x_to, L3_Y + BH / 2,
                    color=COLORS["core"][1])

    # ──────────────────────────────────────────────────────────────────────────
    # ARROW: L3 → L4
    # ──────────────────────────────────────────────────────────────────────────
    L3_BOT = L3_Y
    L4_TOP = L3_BOT - 0.55
    down_arrow(ax, ax_mid, L3_BOT, L4_TOP - 0.05,
               label="read / write partitions", color=COLORS["core"][1])

    # ──────────────────────────────────────────────────────────────────────────
    # LAYER 4 — DISTRIBUTED STORAGE
    # ──────────────────────────────────────────────────────────────────────────
    section_label(ax, MX, L4_TOP + 0.18, "④ DISTRIBUTED COLUMNAR STORAGE", "storage")

    storage = [
        ("Columnar Store",      "Apache Parquet + Snappy\n3.4× compression ratio"),
        ("Partition Manager",   "MD5 hash assignment\nAuto-rebalance on add"),
        ("Node-0  (Primary)",   "Shards 0, 4, 8 …\nParquet files + zone maps"),
        ("Node-1  (Replica)",   "Replica of Node-0\nParquet files + zone maps"),
        ("Node-2  (Replica)",   "Replica of Node-1\nAuto-failover ready"),
        ("Node-N  (Scalable)",  "Adds with rebalance\nUnlimited scale-out"),
    ]
    n  = len(storage)
    bw = (MW - GAP * (n - 1)) / n
    L4_Y = L4_TOP - BH - 0.35
    for i, (title, sub) in enumerate(storage):
        bx = MX + i * (bw + GAP)
        rbox(ax, bx, L4_Y, bw, BH, title, sub, "storage")

    # replicate arrows between nodes (boxes 2..5)
    for i in range(2, n - 1):
        x_from = MX + i * (bw + GAP) + bw
        x_to   = MX + (i + 1) * (bw + GAP)
        right_arrow(ax, x_from, x_to, L4_Y + BH * 0.4,
                    label="replicate", color=COLORS["storage"][1])

    # assign arrow: Partition Manager → Node-0
    x_pm_right = MX + 1 * (bw + GAP) + bw
    x_n0_left  = MX + 2 * (bw + GAP)
    right_arrow(ax, x_pm_right, x_n0_left, L4_Y + BH * 0.65,
                label="assign", color=COLORS["storage"][1])

    # ──────────────────────────────────────────────────────────────────────────
    # ARROW: L4 → L5
    # ──────────────────────────────────────────────────────────────────────────
    L4_BOT = L4_Y
    L5_TOP = L4_BOT - 0.55
    down_arrow(ax, ax_mid, L4_BOT, L5_TOP - 0.05,
               label="query results", color=COLORS["storage"][1])

    # ──────────────────────────────────────────────────────────────────────────
    # LAYER 5 — PRESENTATION
    # ──────────────────────────────────────────────────────────────────────────
    section_label(ax, MX, L5_TOP + 0.18, "⑤ PRESENTATION & CONSUMER INTERFACES", "present")

    present = [
        ("Analytics Dashboard", "SQL editor · Charts\nScheduled reports"),
        ("JDBC / ODBC",         "Tableau · Power BI\nTLS 1.2+ encrypted"),
        ("REST API",            "POST /query · GET /tables\nOAuth2 Bearer token"),
        ("BI Tools",            "Metabase · Superset\nDashboards & exports"),
        ("CLI Client",          "Admin & debug\nJSON / CSV output"),
    ]
    n  = len(present)
    bw = (MW - GAP * (n - 1)) / n
    L5_Y = L5_TOP - BH - 0.35
    for i, (title, sub) in enumerate(present):
        bx = MX + i * (bw + GAP)
        rbox(ax, bx, L5_Y, bw, BH, title, sub, "present")

    # ──────────────────────────────────────────────────────────────────────────
    # SIDE COLUMN — CROSS-CUTTING SERVICES
    # Positioned to align with L2..L5, no overlap with main column
    # ──────────────────────────────────────────────────────────────────────────

    # light background for whole strip
    strip_top = L2_TOP + 0.45
    strip_bot = L5_Y
    ax.add_patch(FancyBboxPatch(
        (SX - 0.1, strip_bot - 0.1),
        SW + 0.2, strip_top - strip_bot + 0.2,
        boxstyle="round,pad=0.1",
        linewidth=1.5,
        edgecolor=COLORS["cross"][1],
        facecolor=COLORS["cross"][0],
        alpha=0.15, zorder=1))
    ax.text(SX + SW / 2, strip_top + 0.05,
            "CROSS-CUTTING SERVICES",
            ha="center", va="bottom",
            fontsize=8, fontweight="bold",
            color=COLORS["cross"][1])

    cc_items = [
        ("Monitoring",      "Metrics · Alerts\nASCII dashboard"),
        ("Backup Manager",  "Full + incremental\nSHA-256 verify"),
        ("Fault Tolerance", "RF≥2 · Auto-failover\n30s metadata failover"),
        ("Audit & Security","SHA-256 · TLS 1.2+\nAES-256 · Audit log"),
    ]
    total_h = strip_top - strip_bot - 0.3
    cc_bh   = total_h / len(cc_items) - 0.2
    for i, (title, sub) in enumerate(cc_items):
        cy = strip_top - 0.15 - (cc_bh + 0.2) * (i + 1) + 0.05
        rbox(ax, SX, cy, SW, cc_bh, title, sub, "cross", zorder=3)

    # ──────────────────────────────────────────────────────────────────────────
    # BOTTOM REFERENCE SECTION  (below L5)
    # Split into 2 columns: DB Design | NFR & Tech Stack
    # ──────────────────────────────────────────────────────────────────────────
    REF_TOP = L5_Y - 0.6
    REF_H   = REF_TOP - 0.3          # available height to bottom
    HALF    = (FIG_W - 0.8) / 2

    # ── DB Design (left half) ─────────────────────────────────────────────────
    db_lines = [
        "tables_catalog      table_id, table_name, owner, schema_version",
        "partitions_catalog  partition_id, table_id, key_value, storage_nodes",
        "etl_jobs            job_id, status, records_in/out, error_msg",
        "schema_versions     schema_id, table_id, version, column_defs (JSON)",
        "query_history       query_id, username, sql_text, rows, bytes_scanned",
        "",
        "Star Schema — Analytical Tables",
        "  FACT:  fact_sales  (sale_id, product_id, customer_id,",
        "         quantity, total_amount,  PARTITION: year_month)",
        "  DIM:   dim_product   — id, name, category, price",
        "  DIM:   dim_customer  — id, name, region, segment",
        "  DIM:   dim_date      — id, year, month, quarter",
    ]
    fc, ec, tc = COLORS["source"]
    ax.add_patch(FancyBboxPatch(
        (0.4, 0.3), HALF - 0.2, REF_H - 0.05,
        boxstyle="round,pad=0.12",
        linewidth=1.8, edgecolor="#00695C", facecolor="#E0F2F1", zorder=2))
    ax.text(0.4 + (HALF - 0.2) / 2, 0.3 + REF_H - 0.35,
            "Database & Schema Design",
            ha="center", fontsize=10, fontweight="bold",
            color="#004D40", zorder=3)
    for i, line in enumerate(db_lines):
        ax.text(0.65, 0.3 + REF_H - 0.70 - i * 0.36, line,
                fontsize=7.8, color="#1B5E20" if "FACT" in line or "DIM" in line
                else ("#263238" if line else "#999"),
                fontfamily="monospace", zorder=3)

    # ── NFR & Tech Stack (right half) ─────────────────────────────────────────
    nfr_lines = [
        ("Query latency",   "p95 ≤ 60 s  for datasets up to 1 TB"),
        ("Concurrency",     "≥ 500 simultaneous queries"),
        ("ETL throughput",  "≥ 10 GB / min  with ≥ 10 workers"),
        ("Storage scale",   "≥ 1 Petabyte per cluster"),
        ("Availability",    "99.9 % uptime  (30-day rolling)"),
        ("Durability",      "99.999999 %  —  min 2 replicas"),
        ("Compression",     "≥ 3×  →  3.4× achieved in demo"),
        ("Metadata API",    "≤ 50 ms  p99 response time"),
        ("Failover",        "≤ 30 s  for metadata + storage"),
        ("Tech stack",      "Python · pandas · pyarrow · SQLite"),
        ("Compression fmt", "Apache Parquet + Snappy"),
        ("Auth",            "SHA-256 hashing · UUID4 sessions"),
    ]
    rx = 0.4 + HALF + 0.2
    ax.add_patch(FancyBboxPatch(
        (rx, 0.3), HALF - 0.2, REF_H - 0.05,
        boxstyle="round,pad=0.12",
        linewidth=1.8, edgecolor="#37474F", facecolor="#ECEFF1", zorder=2))
    ax.text(rx + (HALF - 0.2) / 2, 0.3 + REF_H - 0.35,
            "Non-Functional Requirements & Technology",
            ha="center", fontsize=10, fontweight="bold",
            color="#263238", zorder=3)
    for i, (k, v) in enumerate(nfr_lines):
        ax.text(rx + 0.25, 0.3 + REF_H - 0.70 - i * 0.36,
                f"{'  '+k+' :':20s}  {v}",
                fontsize=7.8, color="#263238",
                fontfamily="monospace", zorder=3)

    # ──────────────────────────────────────────────────────────────────────────
    # LEGEND
    # ──────────────────────────────────────────────────────────────────────────
    items = [
        ("Layer 1 — Source Systems",       "source"),
        ("Layer 2 — ETL Pipeline",         "etl"),
        ("Layer 3 — Core Platform",        "core"),
        ("Layer 4 — Distributed Storage",  "storage"),
        ("Layer 5 — Presentation",         "present"),
        ("Cross-Cutting Services",         "cross"),
    ]
    handles = [
        mpatches.Patch(facecolor=COLORS[s][0], edgecolor=COLORS[s][1], label=lbl)
        for lbl, s in items
    ]
    ax.legend(handles=handles,
              loc="upper right",
              bbox_to_anchor=(0.995, 0.355),
              fontsize=8, framealpha=0.97,
              title="Legend", title_fontsize=8.5,
              ncol=1)

    # ──────────────────────────────────────────────────────────────────────────
    # SAVE
    # ──────────────────────────────────────────────────────────────────────────
    plt.tight_layout(pad=0.4)
    plt.savefig(OUT, dpi=150, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    print(f"Saved → {OUT}")
    plt.close()


def build_diagram():
    """Entry point used by main.py demo."""
    build()


if __name__ == "__main__":
    build()
