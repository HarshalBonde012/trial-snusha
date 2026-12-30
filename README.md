# SNUSHA — Retail Intelligence Platform

Full-stack implementation of the **SNUSHA: Application Architecture Report**, combining a **D0 → D4 data & ML pipeline**, **FastAPI backend**, **SQLAlchemy storage (SQLite default / PostgreSQL-ready)**, **Excel & PDF reporting**, **grounded read-only AI assistant**, and a **React + TypeScript dashboard**.

## Key Features Implemented

| # | Architecture Requirement | Implementation |
|---|---|---|
| 1 | Stock transfers between stores based on demand | `d4_forecast.py` compares each store's 30d forecast against stock; recommends transfer when `unit_margin > transfer_cost` |
| 2 | Product details tagged with supplier name, city & picture | `d2_clean.py` joins Product, Supplier, City (from `supplier_return.xlsx` / uploads) & picture link; editable cards in **Product Catalogue** |
| 3 | Order quantity for each supplier | `forecast_demand(lead_time + review_period) + safety_stock − stock_on_hand − stock_on_order`, weighted by supplier score |
| 4 | Supplier payment schedules & due dates | Estimated due date = `inward_date + credit_days` (editable in app); manual **Paid / Unpaid / Unknown** status; never delays due payments |
| 5 | Stock value & units held per store | Estimated as `inward − sales + returns` (adjusted for transfers & freight charges) or uploaded `stock.xlsx`; `stock_value = units × unit_cost` |
| 6 | Continue / stop with each supplier | Weighted scorecard: **On-Time 30% + Quality 30% + Sell-Through 25% + Margin 15%** → `Continue` / `Review` / `Stop` |
| 7 | Tiered liquidation margin rules | `0–3m`: **80%** · `>3m`: **55%** · `>6m`: **30%** · `>9m`: **20%** · `>12m`: **≤0%** (requires manual approval in Actions Center) |

### Sales Forecasting Horizons
- **10 days** (Daily) — transfers & urgent refills
- **30 days** (Daily/Weekly) — supplier orders
- **90 days** (Weekly) — purchase & payment planning
- **1 year** (Monthly) — budget & range planning
- Bottom-up at **store × product** level, grouped consistently by category, sub-category, colour, theme, store, or supplier.

### Two-Layer ML Forecasting Lab (Tally Historical + ERP Current)
- **Layer 1 (`TALLY`)** learns seasonality & long-run patterns from ~2 years of historical sales.
- **Layer 2 (`ERP`)** aligns ~4–5 months of current trading data via canonical `ProductID` matching (`matched`, `cold_start`, `needs_review`).
- **5 Candidate Algorithms** compared via chronological holdout backtesting (no random splits, no fabricated accuracy):
  `Seasonal Naive Baseline`, `SARIMAX Benchmark`, `Random Forest Regressor`, `XGBoost / LightGBM`, and `CatBoost Regressor`.
- **Honest Validation Metrics**: `WAPE (%)`, `MAE`, `RMSE`, `Bias (%)`, `sMAPE (%)`, sample size, and explicit **`insufficient validation data`** labeling (e.g., ERP 365-day backtest).
- **Model Governance**: Explicit **Choose This Model** approval, versioned active model pointer, and one-click **Rollback**.
- **Trending Rankings**: Transparent ranked lists for Products, Categories, and Subcategories with momentum %, confidence label, and calculated `why_trending` notes.
- **Documentation**: [SNUSHA_Required_Datasets_and_Schemas.pdf](docs/SNUSHA_Required_Datasets_and_Schemas.pdf) documents every input dataset & canonical schema.

---

## Project Structure

```
snusha/
├── backend/
│   ├── app/
│   │   ├── api/            # auth, health, pipeline, analytics, reports, chat
│   │   ├── core/           # config, business rules, security tokens
│   │   ├── db/             # SQLAlchemy engine, ORM models, seeded demo users
│   │   ├── pipelines/      # D0→D1 ingest, D2 clean, D3 analytics, D4 forecast & actions
│   │   ├── schemas/        # Pydantic v2 models
│   │   ├── services/       # data_store, report_service (openpyxl/ReportLab), ai_service
│   │   └── main.py         # FastAPI app entrypoint with CORS & lifespan init
│   └── scripts/
│       └── exploration/    # Preserved original exploration scripts & conflict reports
├── frontend/               # Vite + React + TypeScript + Recharts + Lucide UI
├── data/
│   ├── raw/                # Your Excel files (sales, inward, supplier/customer returns)
│   ├── uploads/            # Runtime Excel uploads via Upload & Pipeline tab
│   ├── processed/          # D0→D4 Parquet snapshots & manifests
│   └── snusha.db           # Default SQLite database (switch to PostgreSQL via DATABASE_URL)
├── models/                 # Versioned trusted forecast model pickle + metadata JSON
├── tests/                  # Pytest suite verifying business rules, auth & API
├── .env.example
└── requirements.txt
```

---

## How to Run (Windows PowerShell)

### Prerequisites
- Python virtual environment `.venv` in `c:\JSC\snusha` (already created)
- Node.js & npm (already installed)

### Step 1 — Start the Backend API (Terminal 1)
Open PowerShell in `c:\JSC\snusha`:
```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- Backend API: `http://127.0.0.1:8000`
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/api/v1/health`

> **Tip:** If you ever see a `websockets` import error when launching `uvicorn`, repair it with:
> ```powershell
> .\.venv\Scripts\python.exe -m pip install --force-reinstall --no-deps websockets
> ```
> (Already repaired and verified in this workspace.)

### Step 2 — Start the React Frontend (Terminal 2)
Open a **second** PowerShell window in `c:\JSC\snusha`:
```powershell
cd frontend
npm run dev
```
- Open the app in your browser: `http://localhost:5173`
- Vite automatically proxies all `/api/*` requests to `http://127.0.0.1:8000`.

> If `frontend/node_modules` is missing on a new machine, run `npm install` inside `frontend/` first.

### Step 3 — (Optional) Re-run the Pipelines
Both pipelines have already been executed on your Excel files in `data/raw/`. You can re-run them anytime from the UI (**Upload & Pipeline** / **Two-Layer ML Lab** tabs) or from PowerShell:
```powershell
# Classic D0 → D4 pipeline
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -c "from app.db.database import init_db; from app.pipelines.runner import run_full_pipeline; init_db(); print(run_full_pipeline())"

# Two-Layer ML pipeline (Tally + ERP canonicalization, 5-model backtest, multi-level forecasts & trending)
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -c "from app.db.database import init_db, SessionLocal; from app.db.models import TwoLayerPipelineJob; from app.pipelines.two_layer_ml import execute_two_layer_pipeline; init_db(); db = SessionLocal(); db.add(TwoLayerPipelineJob(pipeline_run_id='manual_run_1', status='queued', stage='Queued', progress_pct=0)); db.commit(); db.close(); print(execute_two_layer_pipeline('manual_run_1'))"
```

### Step 4 — Run Tests & Build Checks
```powershell
# Backend unit & API tests
.\.venv\Scripts\pytest.exe -v

# Frontend TypeScript check & production build
cd frontend
npx tsc --noEmit
npm run build
```

---

## Troubleshooting

| Issue | Fix |
|---|---|
| `ImportError: cannot import name 'extensions' from 'websockets'` | Run `.\.venv\Scripts\python.exe -m pip install --force-reinstall --no-deps websockets` (or start uvicorn with `--ws none`). |
| Port `8000` already in use (`WinError 10048`) | Stop the previous uvicorn window or run with `--port 8001` (and update `target` in `frontend/vite.config.ts`). |
| `lightgbm` / `sklearn` OpenMP DLL error on Python 3.15 | Handled automatically! `d4_forecast.py` falls back seamlessly to pure-NumPy `Seasonal Ridge Regression` so forecasting never crashes. |
| Frontend cannot reach backend API | Make sure **Terminal 1** (FastAPI on `127.0.0.1:8000`) is running before opening `http://localhost:5173`. |

---

## Demo Accounts (Seeded Automatically)
- **Admin**: `admin@snusha.local` / `admin123`
- **Manager**: `manager@snusha.local` / `manager123`
- **Shopper**: `shopper@snusha.local` / `shopper123` (restricted view — hides cost, margin & supplier data)
