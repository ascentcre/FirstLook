# FirstLook Step-by-Step Execution Guide

This guide integrates FirstLook script execution with your weekly CCIM cadence, providing clear actions for each day and activity block.

---

## 🚀 Initial Setup (One-Time, Before First Use)

**Time Required**: 30-45 minutes

### Step 1: Verify Environment Setup
```bash
# Activate your virtual environment (if using one)
cd c:\Projects\FirstLook
.\venv\Scripts\Activate.ps1  # Windows PowerShell

# Verify Python can import project modules
python -c "from config.settings import settings; print('OK')"
```

### Step 2: Database Setup
```bash
# Create database tables (if not already done)
python scripts/setup_database.py
```

**Expected Output**: "✓ Database schema created successfully"

### Step 3: Apply Database Migrations
```bash
# Add pipeline routing field
python scripts/apply_pipeline_migration.py

# Add HubSpot sync tracking field (if using HubSpot)
python scripts/apply_hubspot_sync_migration.py
```

**Expected Output**: "✓ Migration applied successfully" for each script

### Step 4: HubSpot Setup (Only if using HubSpot CRM)

**Prerequisite**: You need a HubSpot Private App Access Token
- Log into HubSpot → Settings → Integrations → Private Apps
- Create a new private app with scopes:
  - `crm.objects.contacts.write`
  - `crm.objects.deals.write`
  - `crm.schemas.contacts.write`
  - `crm.schemas.deals.write`
- Copy the access token (starts with `pat-`)

**Create `.env` file** (if it doesn't exist):
```bash
# Create .env in project root: c:\Projects\FirstLook\.env
DATABASE_URL=postgresql://user:password@host:port/database
HUBSPOT_ACCESS_TOKEN=your_token_here
TARGET_COUNTIES=TRAVIS,WILLIAMSON
```

**Setup HubSpot Custom Properties**:
```bash
python scripts/setup_hubspot_properties.py
```

**Expected Output**: "✓ All properties set up successfully!"

---

## 📅 Weekly Cadence Integration

### **DAILY (7:00-7:45 AM) - Prospecting Intelligence Review**

#### Activity: Daily review of distress signals and new prospects

**Action Steps:**

1. **Import fresh leads from last 7 days** (5-10 minutes)
   ```bash
   python scripts/import_leads.py --days 7
   ```
   
   **What This Does:**
   - Fetches sales tax permits from Texas Open Data Portal
   - Filters by your target counties (TRAVIS, WILLIAMSON by default)
   - Processes permits into leads with scores and status
   - Stores in database for routing and sync
   
   **Expected Output:**
   ```
   Fetching sales tax permits from [date] to [date]
   Fetched X permits from Texas Open Data Portal
   Processing permits into leads...
   ✓ Successfully imported X leads
   ```

2. **Route leads to pipelines** (1-2 minutes)
   ```bash
   python cli/review.py route
   ```
   
   **What This Does:**
   - Automatically categorizes leads into:
     - **Leases** (tenant opportunities)
     - **Sales & Acquisitions** (owner-occupied, distressed)
     - **Needs Review** (ambiguous cases)
     - **Skip** (low quality, home-based)
   
   **Expected Output:**
   ```
   Routing leads to pipelines...
   Routed X leads to Leases
   Routed X leads to Sales & Acquisitions
   ...
   ```

3. **Sync high-quality leads to HubSpot** (2-3 minutes, if using HubSpot)
   ```bash
   # Start with small batch to verify
   python cli/hubspot_sync.py all --limit 10 --min-score 60
   ```
   
   **What This Does:**
   - Syncs leads with score ≥ 60 to HubSpot
   - Creates contacts and deals in appropriate pipelines
   - Links contacts to deals automatically
   
   **Expected Output:**
   ```
   Sync Summary:
     Contacts synced: X
     Deals created: X
     Associations created: X
   ```

**Time Total**: 8-15 minutes

---

### **MONDAY (9:00-11:00 AM) - Pipeline Review + Follow-up Calls**

#### Activity: Weekly pipeline review, prioritize follow-up calls, update deal stages

**Action Steps:**

1. **Import leads from last 30 days** (5 minutes)
   ```bash
   python scripts/import_leads.py --days 30
   ```
   
   **Why Monday**: Catch up on weekend/previous week's new permits

2. **Route all unassigned leads** (2 minutes)
   ```bash
   python cli/review.py route
   ```

3. **Check pipeline statistics** (1 minute)
   ```bash
   python cli/review.py stats
   ```
   
   **Use this output to:**
   - Prioritize which pipeline needs attention
   - Identify high-score leads for immediate follow-up
   - Plan your week's outreach

4. **Review ambiguous leads manually** (15-20 minutes, as needed)
   ```bash
   python cli/review.py review 20
   ```
   
   **Interactive Review:**
   - Shows lead details (business, address, score, status)
   - Suggests pipeline assignment
   - Allows manual override: [L] Leases, [S] Sales, [R] Review, [K] Skip

5. **Sync qualified leads to HubSpot** (5 minutes)
   ```bash
   # Sync all pipelines with higher score threshold
   python cli/hubspot_sync.py all --limit 50 --min-score 60
   ```

6. **Follow-up in HubSpot CRM** (Remaining time)
   - Open HubSpot → Deals
   - Review new deals in Leases and Sales & Acquisitions pipelines
   - Update deal stages based on your outreach
   - Schedule calls/meetings for the week

**Time Total**: 30-40 minutes for scripts, rest for CRM follow-up

---

### **TUESDAY (9:00-11:00 AM) - Market/Competitive Deep Dive**

#### Activity: Market research and competitive analysis

**Action Steps:**

1. **Import leads to refresh data** (5 minutes)
   ```bash
   python scripts/import_leads.py --days 14
   ```

2. **Check for expansion opportunities** (5 minutes, optional)
   ```python
   # In Python shell or create a quick script
   from services.lead_detector import LeadDetector
   detector = LeadDetector()
   expansions = detector.detect_expansions()
   print(f"Found {expansions} expansion opportunities")
   ```
   
   **Why Tuesday**: Expansion leads are high-value multi-unit operators perfect for market analysis

3. **Review expansion leads in database/CRM** (Remaining time)
   - Use expansion flags to identify multi-unit operators
   - Cross-reference with market data (STDB, CoStar)
   - Assess submarket vacancy implications
   - Update client reports

**Note**: No HubSpot sync needed unless you discovered high-priority leads requiring immediate action.

**Time Total**: 10 minutes for scripts, rest for market analysis

---

### **WEDNESDAY (9:00-11:00 AM) - Property Tours / Site Visits**

#### Activity: Tour pipeline properties, evaluate access and condition

**Action Steps:**

1. **Export leads for site visits** (5 minutes)
   ```bash
   # Option 1: Export CSV for offline review
   # (You may need to query database directly or use a custom export script)
   
   # Option 2: Sync golden window leads to HubSpot for mobile access
   python cli/hubspot_sync.py leases --limit 30 --min-score 65
   ```

2. **Use HubSpot mobile app** or exported data during site visits
   - Filter by "Golden Window" status (urgent lease opportunities)
   - Filter by city/zip for geographic efficiency
   - Take notes directly in HubSpot deal records

3. **After tours: Update lead scores in database** (10 minutes)
   - If you have a script to update scores, run it
   - Or manually update in HubSpot and note important observations

**Time Total**: 5-15 minutes for scripts, rest for field work

---

### **THURSDAY (9:00-11:00 AM) - Financial Modeling / Deal Analysis**

#### Activity: NOI projections, DCF analysis, lease vs buy

**Action Steps:**

1. **Ensure all leads are synced** (5 minutes)
   ```bash
   # Sync any leads that were updated during week
   python cli/hubspot_sync.py all --limit 100 --min-score 60
   ```

2. **Use HubSpot deal data for financial modeling** (Remaining time)
   - Extract deal properties (sqft estimates, property type, location)
   - Use `firstlook_estimated_sqft_min/max` from Leases pipeline
   - Use `firstlook_cad_market_value` from Sales pipeline
   - Input into DCF Excel workbook
   - Model 5 alternatives for cost-of-occupancy analysis

**Note**: Scripts are minimal on Thursday - focus is on analysis using data already in CRM.

**Time Total**: 5 minutes for scripts, rest for financial modeling

---

### **FRIDAY (9:00-10:00 AM) - Political/Legal Scan + Weekly Review**

#### Activity: Zoning updates, council agendas, tax policy changes, review week's wins

**Action Steps:**

1. **Final lead import for the week** (5 minutes)
   ```bash
   python scripts/import_leads.py --days 7
   ```

2. **Route any remaining leads** (2 minutes)
   ```bash
   python cli/review.py route
   ```

3. **Sync all qualified leads** (5 minutes)
   ```bash
   python cli/hubspot_sync.py all --limit 100 --min-score 60
   ```

4. **Review week's statistics** (3 minutes)
   ```bash
   python cli/review.py stats
   ```

5. **Plan next week** (Remaining time)
   - Review HubSpot pipeline status
   - Identify stuck deals from previous week
   - Note high-priority leads for Monday follow-up
   - Check for zoning/agenda items affecting your pipeline

**Time Total**: 15 minutes for scripts, rest for planning

---

## 📋 Monthly Cadence Integration

### **Last Monday (2:00-3:30 PM) - Client Portfolio Review**

**Action Steps:**

1. **Import leads for extended window** (5 minutes)
   ```bash
   # Get leads from last 60 days for 6-18 month window analysis
   python scripts/import_leads.py --days 60
   ```

2. **Sync all qualified leads** (5 minutes)
   ```bash
   python cli/hubspot_sync.py all --limit 200 --min-score 55
   ```

3. **Use HubSpot for portfolio review** (Remaining time)
   - Filter by client-related properties/addresses
   - Review lease expirations in 6-18 month window
   - Identify market shifts affecting clients
   - Update relationship notes in HubSpot contacts

**Time Total**: 10 minutes for scripts, rest for portfolio analysis

---

## 🔧 Troubleshooting & Common Issues

### Issue: "DATABASE_URL is required"
**Solution**: Create `.env` file in project root with:
```
DATABASE_URL=postgresql://user:password@host:port/database
```

### Issue: "HUBSPOT_ACCESS_TOKEN is required"
**Solution**: Add to `.env` file:
```
HUBSPOT_ACCESS_TOKEN=your_hubspot_token_here
```

### Issue: No leads imported
**Possible Causes:**
- No new permits in date range
- API rate limiting (try again in 5 minutes)
- Target counties don't have new permits

**Solution**: Check date range, verify target counties in `.env`:
```
TARGET_COUNTIES=TRAVIS,WILLIAMSON,HAYS
```

### Issue: HubSpot sync errors
**Check**:
1. Token is valid and has correct scopes
2. Leads are routed to pipelines first (`python cli/review.py route`)
3. Lead scores meet minimum threshold (default: 60)

---

## 📊 Quick Reference: Script Summary

| Script | When to Run | Time | Purpose |
|--------|-------------|------|---------|
| `import_leads.py --days 7` | Daily (7 AM) | 5-10 min | Fetch new permits |
| `import_leads.py --days 30` | Monday morning | 5 min | Weekly catch-up |
| `cli/review.py route` | After import | 1-2 min | Auto-categorize leads |
| `cli/review.py stats` | Monday/Friday | 1 min | Check pipeline stats |
| `cli/review.py review 20` | As needed | 15-20 min | Manual review ambiguous leads |
| `cli/hubspot_sync.py all` | After routing | 2-5 min | Sync to CRM |
| `apply_pipeline_migration.py` | One-time setup | 30 sec | Database migration |
| `apply_hubspot_sync_migration.py` | One-time setup | 30 sec | Database migration |
| `setup_hubspot_properties.py` | One-time setup | 5-10 min | HubSpot properties |

---

## 🎯 Success Metrics

Track these weekly:
- **Leads imported**: Count from `import_leads.py` output
- **Leads routed**: Count from `review.py route` output
- **Leads synced**: Count from `hubspot_sync.py` output
- **HubSpot deals created**: Check in CRM
- **Follow-up calls scheduled**: Track in HubSpot calendar

---

## 💡 Pro Tips

1. **Start small**: Use `--limit 10` when testing syncs
2. **Morning routine**: Make daily 7 AM import part of your coffee routine
3. **Batch processing**: Run imports/routing first, then sync in one batch
4. **Review first**: Check stats before syncing to prioritize high-value leads
5. **Incremental sync**: Sync regularly (daily/weekly) rather than all at once
6. **Use filters**: Filter by counties or score when testing new workflows

---

## 📞 Need Help?

- Check [WORKFLOW_AND_PROCESSES.md](WORKFLOW_AND_PROCESSES.md) for detailed technical docs
- Review [HUBSPOT_SYNC_USAGE.md](HUBSPOT_SYNC_USAGE.md) for sync troubleshooting
- See [PIPELINE_ROUTING.md](PIPELINE_ROUTING.md) for routing logic details
