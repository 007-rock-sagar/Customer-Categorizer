"""Build the local SQLite reporting database and export Tableau-ready CSVs.

Usage:
    python scripts/build_reporting_db.py

Inputs:
    - notebooks/data/clustered_data.csv (preferred; repo's clustered dataset)
    - notebooks/marketing_campaign.csv (optional; used to attach original customer IDs)
    - reporting/analytics_queries.sql (SQL suite executed against the database)

Outputs:
    - reporting/segments.db (SQLite database with `customer_segments` table)
    - reporting/exports/customer_segments_full.csv (row-level enriched dataset)
    - reporting/exports/segment_kpis.csv (executive segment-level KPI summary)
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import PowerTransformer, StandardScaler

# Ensure repo root is importable when running as `python scripts/build_reporting_db.py`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.entity.config_entity import PCAConfig, SimpleImputerConfig

# Paths
CLUSTERED_CSV_PATH = REPO_ROOT / "notebooks" / "data" / "clustered_data.csv"
RAW_CSV_PATH = REPO_ROOT / "notebooks" / "marketing_campaign.csv"
REPORTING_DIR = REPO_ROOT / "reporting"
EXPORTS_DIR = REPORTING_DIR / "exports"
DB_PATH = REPORTING_DIR / "segments.db"
SQL_SUITE_PATH = REPORTING_DIR / "analytics_queries.sql"
FULL_EXPORT_PATH = EXPORTS_DIR / "customer_segments_full.csv"
KPI_EXPORT_PATH = EXPORTS_DIR / "segment_kpis.csv"

# Feature groups mirroring src/components/data_transformation.py
OUTLIER_FEATURES = [
    "Wines",
    "Fruits",
    "Meat",
    "Fish",
    "Sweets",
    "Gold",
    "Age",
    "Total_Spending",
]

# Human-readable mappings aligned with cluster profiles in clustered_data.csv
PERSONA_MAP = {
    0: "Affluent Top Spenders",
    1: "Deal-Seeking Family Shoppers",
    2: "Budget-Conscious Browsers",
}

EDUCATION_LABEL_MAP = {
    0: "Basic",
    1: "2n Cycle",
    2: "Graduation",
    3: "Master",
    4: "PhD",
}

MARITAL_STATUS_LABEL_MAP = {
    0: "Single / No Partner",
    1: "Married / Partnered",
}

PARENTAL_STATUS_LABEL_MAP = {
    0: "No Children",
    1: "Parent",
}

COLUMN_RENAME_MAP = {
    "Age": "age",
    "Education": "education",
    "Marital Status": "marital_status",
    "Parental Status": "parental_status",
    "Children": "children",
    "Income": "income",
    "Total_Spending": "total_spending",
    "Days_as_Customer": "days_as_customer",
    "Recency": "recency",
    "Wines": "wines",
    "Fruits": "fruits",
    "Meat": "meat",
    "Fish": "fish",
    "Sweets": "sweets",
    "Gold": "gold",
    "Web": "web",
    "Catalog": "catalog",
    "Store": "store",
    "Discount Purchases": "discount_purchases",
    "Total Promo": "total_promo",
    "NumWebVisitsMonth": "num_web_visits_month",
    "cluster": "cluster_id",
}


def compute_pca_coordinates(df: pd.DataFrame) -> tuple[pd.DataFrame, list[float]]:
    """Apply the repo's preprocessing + 2D PCA pipeline to compute PCA1/PCA2."""
    feature_cols = [col for col in df.columns if col != "cluster"]
    numeric_features = [col for col in feature_cols if col not in OUTLIER_FEATURES]

    imputer_cfg = SimpleImputerConfig().__dict__
    pca_cfg = PCAConfig().__dict__

    numeric_pipeline = Pipeline(
        steps=[
            ("Imputer", SimpleImputer(**imputer_cfg)),
            ("StandardScaler", StandardScaler()),
        ]
    )
    outlier_pipeline = Pipeline(
        steps=[
            ("Imputer", SimpleImputer(**imputer_cfg)),
            ("PowerTransformer", PowerTransformer(standardize=True)),
        ]
    )

    preprocessor = ColumnTransformer(
        transformers=[
            ("numeric_pipeline", numeric_pipeline, numeric_features),
            ("outlier_pipeline", outlier_pipeline, OUTLIER_FEATURES),
        ]
    )

    transformed = preprocessor.fit_transform(df[feature_cols])
    pca = PCA(**pca_cfg)
    coords = pca.fit_transform(transformed)

    pca_df = pd.DataFrame(coords, columns=["pca1", "pca2"], index=df.index)
    return pca_df, [float(v) for v in pca.explained_variance_ratio_]


def build_enriched_dataframe() -> tuple[pd.DataFrame, list[float]]:
    """Load clustered_data.csv and enrich with persona labels, IDs, and PCA coords."""
    if not CLUSTERED_CSV_PATH.exists():
        raise FileNotFoundError(f"Clustered dataset not found at: {CLUSTERED_CSV_PATH}")

    raw_clustered = pd.read_csv(CLUSTERED_CSV_PATH)
    pca_df, variance_ratio = compute_pca_coordinates(raw_clustered)

    enriched = raw_clustered.rename(columns=COLUMN_RENAME_MAP).copy()

    # Attach original marketing campaign IDs when row counts match cleanly
    if RAW_CSV_PATH.exists():
        raw_campaign = pd.read_csv(RAW_CSV_PATH, sep="\t")
        if len(raw_campaign) == len(enriched) and "ID" in raw_campaign.columns:
            enriched.insert(0, "customer_id", raw_campaign["ID"].astype(int).values)
        else:
            enriched.insert(0, "customer_id", range(1, len(enriched) + 1))
    else:
        enriched.insert(0, "customer_id", range(1, len(enriched) + 1))

    # Human-readable labels for BI slicers & dashboards
    enriched["cluster_id"] = enriched["cluster_id"].astype(int)
    enriched["persona_name"] = enriched["cluster_id"].map(PERSONA_MAP).fillna("Unknown Segment")
    enriched["education_label"] = enriched["education"].map(EDUCATION_LABEL_MAP).fillna("Other")
    enriched["marital_status_label"] = (
        enriched["marital_status"].map(MARITAL_STATUS_LABEL_MAP).fillna("Other")
    )
    enriched["parental_status_label"] = (
        enriched["parental_status"].map(PARENTAL_STATUS_LABEL_MAP).fillna("Other")
    )

    # Derived BI convenience metrics
    enriched["total_channel_purchases"] = (
        enriched["web"] + enriched["catalog"] + enriched["store"]
    )
    enriched["pca1"] = pca_df["pca1"].round(4)
    enriched["pca2"] = pca_df["pca2"].round(4)

    ordered_cols = [
        "customer_id",
        "cluster_id",
        "persona_name",
        "age",
        "education",
        "education_label",
        "marital_status",
        "marital_status_label",
        "parental_status",
        "parental_status_label",
        "children",
        "income",
        "days_as_customer",
        "recency",
        "total_spending",
        "wines",
        "fruits",
        "meat",
        "fish",
        "sweets",
        "gold",
        "web",
        "catalog",
        "store",
        "total_channel_purchases",
        "discount_purchases",
        "total_promo",
        "num_web_visits_month",
        "pca1",
        "pca2",
    ]
    return enriched[ordered_cols], variance_ratio


def parse_named_queries(sql_path: Path) -> dict[str, str]:
    """Parse SQL statements annotated with `-- @name: <query_name>` markers."""
    content = sql_path.read_text(encoding="utf-8")
    pattern = re.compile(r"^--\s*@name:\s*(\w+)\s*$", re.MULTILINE)
    matches = list(pattern.finditer(content))
    if not matches:
        raise ValueError(f"No named queries (`-- @name: ...`) found in {sql_path}")

    queries: dict[str, str] = {}
    for idx, match in enumerate(matches):
        name = match.group(1)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(content)
        sql = content[start:end].strip()
        if sql:
            queries[name] = sql
    return queries


def main() -> None:
    REPORTING_DIR.mkdir(parents=True, exist_ok=True)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"[1/4] Loading & enriching clustered data from {CLUSTERED_CSV_PATH.relative_to(REPO_ROOT)}...")
    enriched_df, variance_ratio = build_enriched_dataframe()
    print(
        f"      Prepared {len(enriched_df):,} customer rows "
        f"(PCA1={variance_ratio[0]:.2%}, PCA2={variance_ratio[1]:.2%}, "
        f"combined={sum(variance_ratio):.2%} variance)."
    )

    print(f"[2/4] Writing SQLite database to {DB_PATH.relative_to(REPO_ROOT)}...")
    if DB_PATH.exists():
        DB_PATH.unlink()

    with sqlite3.connect(DB_PATH) as conn:
        enriched_df.to_sql("customer_segments", conn, if_exists="replace", index=False)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_customer_segments_cluster ON customer_segments(cluster_id);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_customer_segments_customer_id ON customer_segments(customer_id);"
        )

        print(f"[3/4] Executing SQL suite from {SQL_SUITE_PATH.relative_to(REPO_ROOT)}...")
        queries = parse_named_queries(SQL_SUITE_PATH)
        results: dict[str, pd.DataFrame] = {}
        for name, sql in queries.items():
            df_out = pd.read_sql_query(sql, conn)
            results[name] = df_out
            print(f"      - Query '{name}': {len(df_out):,} rows x {len(df_out.columns)} cols")

    print(f"[4/4] Exporting Tableau-ready CSVs to {EXPORTS_DIR.relative_to(REPO_ROOT)}/...")
    enriched_df.to_csv(FULL_EXPORT_PATH, index=False)
    print(f"      - Saved {FULL_EXPORT_PATH.relative_to(REPO_ROOT)} ({len(enriched_df):,} rows)")

    if "segment_kpis" not in results:
        raise KeyError("Expected query '-- @name: segment_kpis' in reporting/analytics_queries.sql")

    results["segment_kpis"].to_csv(KPI_EXPORT_PATH, index=False)
    print(f"      - Saved {KPI_EXPORT_PATH.relative_to(REPO_ROOT)} ({len(results['segment_kpis']):,} rows)")
    print("Done! Reporting database and exports are ready.")


if __name__ == "__main__":
    main()
