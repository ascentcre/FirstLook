# FirstLook MVP Setup Guide

This guide walks you through setting up the FirstLook MVP according to the implementation brief.

## Prerequisites

- Python 3.10+
- Node.js 18+
- PostgreSQL database (Supabase recommended)
- Environment variables configured (`.env` file)

## Step 1: Database Setup

### 1.1 Apply Raw Schema (if not already done)

```bash
python scripts/apply_raw_schema.py
```

This creates the `raw` schema with tables for sales tax permits, beverage receipts, and franchise tax data.

### 1.2 Load Raw Data

```bash
# Load sales tax permits
python scripts/backfill_raw_data.py --data-type sales_tax --start-year 2024

# Load beverage receipts
python scripts/backfill_raw_data.py --data-type beverage --start-year 2024
```

### 1.3 Apply MVP Schema

```bash
python scripts/apply_mvp_schema.py
```

This creates:
- `core` schema with NAICS tiers table and `core.leads` materialized view
- `app` schema with `call_log` table and `daily_call_list` view

### 1.4 Refresh Leads Materialized View

After loading raw data, refresh the leads view:

```sql
SELECT core.refresh_leads();
```

Or run it from Python:

```python
from config.database import db

with db.get_connection() as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT core.refresh_leads()")
```

## Step 2: Backend API Setup

### 2.1 Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 2.2 Run API Server

```bash
cd api
python main.py
```

Or with uvicorn directly:

```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

The API will be available at `http://localhost:8000`

### 2.3 Test API Endpoints

```bash
# Health check
curl http://localhost:8000/

# Get leads
curl http://localhost:8000/api/leads

# Get stats (will be empty until calls are logged)
curl http://localhost:8000/api/stats
```

## Step 3: Frontend Setup

### 3.1 Install Node Dependencies

```bash
cd frontend
npm install
```

### 3.2 Configure Environment

Create `frontend/.env.local`:

```
NEXT_PUBLIC_API_URL=http://localhost:8000
```

### 3.3 Run Development Server

```bash
npm run dev
```

The frontend will be available at `http://localhost:3000`

## Step 4: Daily Workflow

### 4.1 Refresh Leads (Morning)

Each morning, refresh the leads materialized view to get the latest data:

```sql
SELECT core.refresh_leads();
```

Or schedule this to run automatically via cron/script.

### 4.2 View Daily Call List

1. Open `http://localhost:3000`
2. Review the 20 highest-scoring leads
3. Click "Google" or "LinkedIn" to research leads
4. Click "Log Call" to record outcomes

### 4.3 Log Calls

When you call a lead:
1. Click "Log Call" on the lead card
2. Select outcome (interested, not_interested, etc.)
3. Fill in contact details and notes
4. Save - the lead will be filtered out for 14 days

### 4.4 Review Stats

Click "Stats" in the header to see:
- Total calls, conversations, meetings
- Conversion rates by lead status
- Conversion rates by NAICS code
- Conversion rates by timing window

## API Endpoints

### GET /api/leads

Returns today's call list (top 20 leads by score).

**Response:**
```json
{
  "leads": [
    {
      "taxpayer_number": "12345678901",
      "taxpayer_name": "Torchy's Tacos LLC",
      "location_city": "Austin",
      "lead_score": 87,
      "lead_status": "golden_window",
      ...
    }
  ],
  "total": 20,
  "generated_at": "2025-01-17T10:00:00Z"
}
```

### POST /api/call-log

Log a call outcome.

**Request:**
```json
{
  "taxpayer_number": "12345678901",
  "outcome": "interested",
  "notes": "Looking for 2,500 SF in East Austin",
  "decision_maker_name": "Mike Martinez",
  "phone_found": "512-555-1234",
  "space_need_sf": 2500,
  "target_submarket": "East Austin",
  "timeline": "March 2025",
  "would_call_again": true,
  "lead_quality_actual": 5
}
```

### GET /api/stats

Get learning dashboard statistics.

**Response:**
```json
{
  "period": "last_30_days",
  "activity": {
    "total_calls": 47,
    "conversations": 23,
    "meetings": 3
  },
  "by_lead_status": [...],
  "by_naics": [...],
  "by_timing": [...]
}
```

## Database Schema Overview

### Schemas

- **`raw`**: Immutable source data from Texas ODP
- **`core`**: Business entities and computed fields
- **`app`**: Application state and user interactions

### Key Tables/Views

- `raw.sales_tax_permits`: Sales tax permit records
- `raw.beverage_receipts`: Beverage receipt records
- `core.naics_tiers`: NAICS code scoring tiers
- `core.leads`: Materialized view with enriched lead data and scores
- `app.call_log`: Tracks all calls and outcomes
- `app.daily_call_list`: View returning top 20 leads for today

## Troubleshooting

### No leads showing up

1. Check if raw data is loaded: `SELECT COUNT(*) FROM raw.sales_tax_permits;`
2. Refresh the leads view: `SELECT core.refresh_leads();`
3. Check the view: `SELECT * FROM app.daily_call_list LIMIT 5;`

### API connection errors

1. Ensure API server is running on port 8000
2. Check `NEXT_PUBLIC_API_URL` in frontend `.env.local`
3. Verify CORS is enabled (should be for development)

### Database connection errors

1. Verify `DATABASE_URL` in `.env` file
2. Check database is accessible
3. Ensure schemas exist: `SELECT schema_name FROM information_schema.schemata WHERE schema_name IN ('raw', 'core', 'app');`

## Next Steps

After 50+ calls are logged:
1. Review stats to identify what's working
2. Adjust scoring weights if needed
3. Refine lead classification logic
4. Add new features based on learnings

## Production Deployment

### Backend (API)

Deploy to any Python hosting (Railway, Render, etc.) or run as a service.

### Frontend

Deploy to Vercel:

```bash
cd frontend
vercel
```

Configure environment variable `NEXT_PUBLIC_API_URL` to point to your API server.

### Database

The MVP uses Supabase (PostgreSQL). Ensure:
- Connection pooling is enabled for API
- Materialized view refresh is scheduled (cron job or scheduled function)
- Backups are configured
