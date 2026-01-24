# Next Steps - MVP Implementation

## Step 1: Apply the Database Schema

```powershell
# Make sure you're in the project root with venv activated
cd c:\Projects\FirstLook
.\venv\Scripts\Activate.ps1

# Apply the MVP schema
python scripts/apply_mvp_schema.py
```

Expected output:
- ✅ Schema applied successfully!
- It should execute ~18 SQL statements

## Step 2: Load Raw Data (if not already done)

```powershell
# Load sales tax permits (recent data - last 6 months)
python scripts/backfill_raw_data.py --data-type sales_tax --start-year 2024

# Load beverage receipts (if needed)
python scripts/backfill_raw_data.py --data-type beverage --start-year 2024
```

## Step 3: Refresh the Leads Materialized View

After loading raw data, refresh the leads view:

```powershell
python -c "from config.database import db; exec('with db.get_connection() as conn:\n    with conn.cursor() as cur:\n        cur.execute(\"SELECT core.refresh_leads()\")\n        print(\"Leads view refreshed!\")')"
```

Or via SQL directly (if you have psql or a database client):
```sql
SELECT core.refresh_leads();
```

## Step 4: Verify the Setup

Check that leads are being generated:

```powershell
python -c "from config.database import db; exec('with db.get_connection() as conn:\n    with conn.cursor() as cur:\n        cur.execute(\"SELECT COUNT(*) as count FROM app.daily_call_list\")\n        row = cur.fetchone()\n        print(f\"Daily call list has {row[\"count\"]} leads\")')"
```

## Step 5: Start the API Server

```powershell
# Make sure venv is activated
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at: `http://localhost:8000`

Test it:
```powershell
# In another terminal
curl http://localhost:8000/
curl http://localhost:8000/api/leads
```

## Step 6: Set Up and Start the Frontend

```powershell
# Navigate to frontend directory
cd frontend

# Install dependencies (first time only)
npm install

# Create environment file
# Create .env.local with:
# NEXT_PUBLIC_API_URL=http://localhost:8000

# Start development server
npm run dev
```

The frontend will be available at: `http://localhost:3000`

## Step 7: Test the Complete Flow

1. Open browser: `http://localhost:3000`
2. You should see the daily call list (if you have leads in the database)
3. Click "Log Call" on a lead to test call logging
4. Click "Stats" to see the learning dashboard

## Troubleshooting

### No leads showing up?

1. Check raw data is loaded:
   ```sql
   SELECT COUNT(*) FROM raw.sales_tax_permits WHERE responsibility_end_date IS NULL;
   ```

2. Refresh the leads view:
   ```sql
   SELECT core.refresh_leads();
   ```

3. Check the daily call list directly:
   ```sql
   SELECT * FROM app.daily_call_list LIMIT 5;
   ```

### API connection errors?

- Make sure the API server is running on port 8000
- Check `NEXT_PUBLIC_API_URL` in `frontend/.env.local`
- Check browser console for CORS errors

### Database connection errors?

- Verify `DATABASE_URL` in your `.env` file
- Test connection: `python -c "from config.database import db; print('Connected!' if db.get_connection() else 'Failed')"`
