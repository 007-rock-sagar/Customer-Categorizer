# Customer Categorizer

End-to-end **customer personality segmentation, prediction API, and BI reporting platform** built on the Marketing Campaign dataset (`2,240` customers). The project combines unsupervised clustering (PCA + K-Means), a supervised classification model served via FastAPI, a SQLite/SQL marketing analytics layer, and an interactive [Tableau Public Dashboard](https://public.tableau.com/views/CustomerSegmentationMarketingAnalyticsDashboard/CustomerSegmentationDashboard).

---

## Business Problem

Retail and product companies struggle to run effective marketing campaigns when treating all customers as a single audience. By grouping customers using their **demographic**, **transactional**, and **behavioral** signals, marketing teams can:

- Focus high-margin offers and loyalty programs on top-revenue segments.
- Tailor discounts and family bundles to deal-seeking households.
- Avoid over-spending campaign budget on low-conversion browsers.

---

## Architecture & Tech Stack

```text
Raw Dataset (marketing_campaign.csv)
        │
        ▼
Preprocessing & Feature Engineering (src/components/data_transformation.py)
  • SimpleImputer + StandardScaler (numeric features)
  • SimpleImputer + PowerTransformer (skewed spend/age features)
        │
        ├──► ML Pipeline (src/pipeline/)
        │      • PCA (2 components) + K-Means (k = 3) clustering
        │      • LogisticRegression (GridSearchCV) classification
        │      • FastAPI web app & prediction endpoint (app.py)
        │
        └──► SQL & BI Reporting Pipeline (scripts/build_reporting_db.py)
               • Local SQLite database (reporting/segments.db)
               • Marketing Analytics SQL Suite (reporting/analytics_queries.sql)
               • Tableau-ready exports (reporting/exports/*.csv)
```

| Layer | Technologies |
| :--- | :--- |
| **Language & Data** | Python, Pandas, NumPy |
| **Machine Learning** | Scikit-Learn, PCA, K-Means, Logistic Regression (`GridSearchCV`) |
| **API & Web UI** | FastAPI, Uvicorn, Jinja2 |
| **SQL & Storage** | SQLite, SQL (CTEs, `GROUP BY`, `RANK()`, `NTILE()` window functions) |
| **BI & Visualization** | Tableau Public (connected to exported CSVs) |

---

## Methodology

1. **Feature Engineering**: Derives `Age`, `Children`, `Parental Status`, `Total_Spending`, `Days_as_Customer`, and `Total Promo`, and encodes `Education` (`0–4`) and `Marital Status` (`0–1`).
2. **Dimensionality Reduction (PCA)**: Scales and power-transforms skewed spending/age columns to reduce outlier impact. In exploratory analysis, multi-component PCA is evaluated up to the **95% cumulative variance threshold**, while the production clustering pipeline projects features onto **2 principal components (`PCA1`, `PCA2`)** (`PCAConfig` in `src/entity/config_entity.py`, capturing **50.22%** variance) for compact K-Means clustering and 2D BI visualization.
3. **Optimal Clusters (Elbow Method)**: Evaluated `k = 1..10` using WCSS (Elbow Method) and Silhouette Score, selecting **`k = 3`** clusters for K-Means.
4. **Supervised Classification**: Trains a `LogisticRegression` classifier (tuned with `GridSearchCV`) on the cluster labels to serve real-time predictions via FastAPI.

### Customer Personas (`k = 3`)

| Cluster | Persona Name | Customers | Share | Revenue | Revenue Share | Avg Income | Avg Spend | Key Trait |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **0** | **Affluent Top Spenders** | 588 | 26.25% | \$784,005.88 | 57.78% | \$74,669.55 | \$1,333.34 | Mostly no kids; 41.5% promo responders |
| **1** | **Deal-Seeking Family Shoppers** | 715 | 31.92% | \$502,144.00 | 37.01% | \$56,641.98 | \$702.30 | 95.9% parents; highest discount purchases (3.83) |
| **2** | **Budget-Conscious Browsers** | 937 | 41.83% | \$70,796.00 | 5.22% | \$33,911.26 | \$75.56 | Highest web visits/mo (6.49), lowest spend |

---

## SQL & BI Reporting Pipeline

The reporting layer runs independently of `app.py` and builds a local SQLite database plus Tableau-ready CSV exports.

### Run the Reporting Pipeline

```bash
python scripts/build_reporting_db.py
```

### Generated Artifacts

| File | Description | Tracked in Git |
| :--- | :--- | :---: |
| `reporting/segments.db` | Local SQLite DB containing enriched `customer_segments` table (2,240 rows) | No (ignored) |
| `reporting/analytics_queries.sql` | SQLite analytics suite (segment share, KPI averages, `RANK()`/`NTILE(10)` top-decile ranking, executive summary) | Yes |
| `reporting/exports/customer_segments_full.csv` | Row-level customer features, persona labels, `pca1`, and `pca2` (2,240 × 30) | No (ignored) |
| `reporting/exports/segment_kpis.csv` | Aggregated executive KPIs per segment for BI/SLA dashboards (3 × 26) | Yes |

### What `analytics_queries.sql` Covers

- **`segment_share`**: Segment counts, % share of customers, and % share of revenue (CTE + `GROUP BY`).
- **`segment_averages`**: Demographic, behavioral, category-spending, and channel averages per segment.
- **`top_decile_customers`**: High-value customer ranking and top-decile tagging within each segment using `RANK()` and `NTILE(10)` window functions.
- **`segment_kpis`**: Executive summary table combining size, revenue share, top-decile spend thresholds, channel mix, promo response rate, and PCA centroids.

---

## Interactive Tableau Dashboard

- **Live Dashboard**: [View on Tableau Public](https://public.tableau.com/views/CustomerSegmentationMarketingAnalyticsDashboard/CustomerSegmentationDashboard)
- **Built With**: `reporting/exports/customer_segments_full.csv` (`2,240` customers × `30` features)
- **Included Views**:
  - **KPI Summary**: Headline customer count (`2,240`), average income (`$51,866`), and total revenue (`$1.36M`).
  - **Segment Share**: Side-by-side comparison of `% of Customers` vs. `% of Total Revenue` highlighting the `26.25%` vs. `57.78%` Pareto split.
  - **Cluster Map (PCA)**: Interactive 2D scatter plot (`PCA1` vs. `PCA2`) illustrating separation across all 3 customer personas.
  - **Channel Purchases**: Average total channel purchases by segment (`19.25` vs. `16.46` vs. `5.33`), with interactive persona highlighting/filtering.

[![Interactive Tableau Dashboard](docs/Customer%20Segmentation%20Dashboard.png)](https://public.tableau.com/views/CustomerSegmentationMarketingAnalyticsDashboard/CustomerSegmentationDashboard)

---

## Running the FastAPI App

```bash
# Activate virtual environment (Windows)
.\venv\Scripts\activate

# Start the server
python app.py
```

| Route | Description |
| :--- | :--- |
| [http://localhost:5000](http://localhost:5000) | Customer segmentation web form (`POST /` predicts cluster) |
| [http://localhost:5000/train](http://localhost:5000/train) | Runs the end-to-end training pipeline and saves `model.pkl` |
| [http://localhost:5000/docs](http://localhost:5000/docs) | Interactive Swagger API documentation |
| [http://localhost:5000/redoc](http://localhost:5000/redoc) | ReDoc API documentation |

---

## Repository Structure

```text
├── app.py                                      # FastAPI application (prediction & training routes)
├── config/                                     # Model, input, and prediction YAML schemas
├── docs/
│   └── Customer Segmentation Dashboard.png     # Published Tableau Public dashboard preview
├── notebooks/                                  # EDA, feature engineering, clustering & data CSVs
├── reporting/
│   ├── analytics_queries.sql                   # Marketing analytics SQL suite
│   ├── segments.db                             # Generated SQLite reporting DB (gitignored)
│   └── exports/                                # Tableau-ready CSV exports
├── scripts/
│   └── build_reporting_db.py                   # Builds segments.db and exports BI CSVs
├── src/                                        # ML pipeline components (ingestion, transformation, clustering, trainer)
├── templates/ & static/                        # FastAPI HTML form and styles
└── README.md
```