# FirstLook Process Map

**Last Updated**: 2026-01-20
**Purpose**: High-level workflow and process map showing how FirstLook identifies and delivers CRE leads

---

## 🎯 What FirstLook Does (One Sentence)

**FirstLook automatically identifies Texas businesses that need commercial real estate by analyzing state permit data, scoring their urgency and fit, and routing qualified leads to CRE brokers via HubSpot.**

---

## 📊 High-Level Process Flow

```
┌─────────────────────────────────────────────────────────────────────┐
│                    TEXAS STATE DATA SOURCES                          │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐  │
│  │  Sales Tax       │  │  Mixed Beverage  │  │  Franchise Tax   │  │
│  │  Permits         │  │  Receipts        │  │  Status          │  │
│  │  (New Permits)   │  │  (Monthly $$$)   │  │  (Not Loaded)    │  │
│  └────────┬─────────┘  └────────┬─────────┘  └──────────────────┘  │
│           │                     │                                    │
└───────────┼─────────────────────┼────────────────────────────────────┘
            │                     │
            ▼                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│                         LAYER 1: DATA INGESTION                      │
│                         (raw.* schema)                               │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  ETL Pipeline: RawDataLoader                                  │  │
│  │  • Fetch via Socrata API (1000 records per batch)            │  │
│  │  • Validate data (taxpayer #, outlet #, dates, NAICS)        │  │
│  │  • Idempotent loading (socrata_id prevents duplicates)       │  │
│  │  • Store in raw.sales_tax_permits & raw.beverage_receipts    │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                       │
│  Scripts: load_sales_tax_permits.py, load_beverage_receipts.py      │
│  Schedule: Daily (new permits) + Weekly (beverage receipts)          │
└───────────────────────────────────┬───────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    LAYER 2: ENRICHMENT & SCORING                     │
│                    (core.* schema)                                   │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  LeadDetector Service                                         │  │
│  │  ┌────────────────────────────────────────────────────────┐  │  │
│  │  │  PATTERN DETECTION                                      │  │  │
│  │  │  • Expansion Detection (outlet_number > 00001)          │  │  │
│  │  │  • Rocket Ships (15%+ MoM growth × 3 months)            │  │  │
│  │  │  • Distressed (20%+ MoM or 40%+ YoY decline)            │  │  │
│  │  │  • Revenue Analytics (join to beverage receipts)        │  │  │
│  │  └────────────────────────────────────────────────────────┘  │  │
│  │                                                               │  │
│  │  ┌────────────────────────────────────────────────────────┐  │  │
│  │  │  LeadScorer Service (0-100 points)                      │  │  │
│  │  │  • Time Urgency (0-30 pts): Days until opening          │  │  │
│  │  │  • Property Type (5-20 pts): Retail > Office > Other    │  │  │
│  │  │  • Revenue (0-20 pts): Beverage receipt trends          │  │  │
│  │  │  • Tenant Status (0-15 pts): Tenant vs Owner            │  │  │
│  │  │  • Expansion Bonus (0-10 pts): Multi-unit operators     │  │  │
│  │  │  • Home-Based Penalty (0-5 pts): Residential addresses  │  │  │
│  │  └────────────────────────────────────────────────────────┘  │  │
│  │                                                               │  │
│  │  ┌────────────────────────────────────────────────────────┐  │  │
│  │  │  STATUS DETERMINATION                                   │  │  │
│  │  │  • Golden Window (30-90 days, TBD address)              │  │  │
│  │  │  • New Entrant (outlet_number = 00001)                  │  │  │
│  │  │  • Expansion (outlet_number > 00001)                    │  │  │
│  │  │  • Rocket Ship (15%+ growth streak)                     │  │  │
│  │  │  • Distressed (revenue decline)                         │  │  │
│  │  │  • Owner-Occupied (location_code = O)                   │  │  │
│  │  │  • Under Review (ambiguous cases)                       │  │  │
│  │  └────────────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                       │
│  Output: core.sales_tax_permits (enriched with scores & statuses)    │
│  Scripts: import_leads.py --days 7                                   │
└───────────────────────────────────┬───────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      LAYER 3: PIPELINE ROUTING                       │
│                      (PipelineRouter Service)                        │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  DECISION LOGIC                                               │  │
│  │                                                               │  │
│  │  ┌──────────────────────────────────────────────────────┐    │  │
│  │  │  LEASES PIPELINE (space-seeking signal)              │    │  │
│  │  │  • Confirmed tenants (is_tenant = true)              │    │  │
│  │  │  • Golden Window leads (TBD address)                 │    │  │
│  │  │  • New Entrants (need first location)                │    │  │
│  │  │  • Expansions (growing chains)                       │    │  │
│  │  │  • Rocket Ships (rapid growth)                       │    │  │
│  │  └──────────────────────────────────────────────────────┘    │  │
│  │                                                               │  │
│  │  ┌──────────────────────────────────────────────────────┐    │  │
│  │  │  SALES & ACQUISITIONS (ownership signal)             │    │  │
│  │  │  • Owner-occupied (is_tenant = false)                │    │  │
│  │  │  • Distressed businesses (potential acquisition)     │    │  │
│  │  │  • High-value properties (score ≥ 60)                │    │  │
│  │  └──────────────────────────────────────────────────────┘    │  │
│  │                                                               │  │
│  │  ┌──────────────────────────────────────────────────────┐    │  │
│  │  │  NEEDS REVIEW (ambiguous)                            │    │  │
│  │  │  • Unknown tenant status                             │    │  │
│  │  │  • Low occupancy confidence (< 0.5)                  │    │  │
│  │  │  • Under Review status                               │    │  │
│  │  └──────────────────────────────────────────────────────┘    │  │
│  │                                                               │  │
│  │  ┌──────────────────────────────────────────────────────┐    │  │
│  │  │  SKIP (filtered out)                                 │    │  │
│  │  │  • Home-based businesses                             │    │  │
│  │  │  • Low quality (score < 30)                          │    │  │
│  │  │  • Excluded NAICS codes                              │    │  │
│  │  └──────────────────────────────────────────────────────┘    │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                       │
│  Scripts: cli/review.py route --limit 100                            │
└───────────────────────────────────┬───────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    LAYER 4: CRM SYNC (HubSpot)                       │
│                    (HubSpotExporter Service)                         │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  SYNC PROCESS                                                 │  │
│  │  • Rate limiting (90 requests per 10 seconds)                │  │
│  │  • Search for existing deal (by taxpayer_number)             │  │
│  │  • Create new deal OR update existing deal                   │  │
│  │  • Map lead fields to HubSpot properties:                    │  │
│  │    - Business name, address, city, county                    │  │
│  │    - NAICS code, industry description                        │  │
│  │    - Lead score, lead status                                 │  │
│  │    - Revenue data (if available)                             │  │
│  │    - Days until opening                                      │  │
│  │    - Expansion indicator, location count                     │  │
│  │  • Assign to pipeline (Leases / Sales / Needs Review)        │  │
│  │  • Handle 429 rate limit errors (retry with backoff)         │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                       │
│  Scripts: cli/hubspot_sync.py all --limit 50 --min-score 60          │
│  Output: Deals created/updated in HubSpot CRM                        │
└───────────────────────────────────┬───────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                   LAYER 5: BROKER INTERFACE (MVP)                    │
│                   (Next.js Frontend + FastAPI)                       │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  DAILY CALL LIST                                              │  │
│  │  • View top 20-50 leads (sorted by score)                    │  │
│  │  • See lead details:                                         │  │
│  │    - Business name, address, industry                        │  │
│  │    - Lead score, status badge                                │  │
│  │    - Days until opening                                      │  │
│  │    - Expansion indicator                                     │  │
│  │  • Research buttons:                                         │  │
│  │    - Google search (business name + city)                    │  │
│  │    - LinkedIn search (business name)                         │  │
│  │  • Log call outcomes:                                        │  │
│  │    - No answer, voicemail, wrong number                      │  │
│  │    - Not interested, already has space, too early            │  │
│  │    - Interested, meeting scheduled                           │  │
│  │  • Capture intelligence:                                     │  │
│  │    - Decision maker name                                     │  │
│  │    - Space needs (sq ft, location)                           │  │
│  │    - Timeline, budget                                        │  │
│  │    - Notes                                                   │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                       │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  CONVERSION ANALYTICS                                         │  │
│  │  • Conversion rates by:                                      │  │
│  │    - Lead status (Golden Window, Expansion, etc.)            │  │
│  │    - NAICS code / industry                                   │  │
│  │    - Timing (days until opening)                             │  │
│  │  • Identify what converts best                               │  │
│  │  • Inform scoring weight adjustments                         │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                       │
│  Access: http://localhost:3000 (frontend)                            │
│  API: http://localhost:8000/api (backend)                            │
└───────────────────────────────────┬───────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      LAYER 6: LEARNING LOOP                          │
│                      (Continuous Improvement)                        │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  FEEDBACK COLLECTION                                          │  │
│  │  • Call logs stored in app.call_log table                    │  │
│  │  • Track outcomes:                                           │  │
│  │    - Which leads convert to meetings?                        │  │
│  │    - Which statuses perform best?                            │  │
│  │    - Which industries have highest conversion?               │  │
│  │    - What timing works best (days until opening)?            │  │
│  │  • Intelligence captured:                                    │  │
│  │    - Decision maker patterns                                 │  │
│  │    - Space needs by industry                                 │  │
│  │    - Common objections                                       │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                       │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  SCORING REFINEMENT (Future)                                 │  │
│  │  • Analyze conversion data                                   │  │
│  │  • Adjust scoring weights:                                   │  │
│  │    - If Golden Window converts at 30%, increase weight       │  │
│  │    - If certain NAICS codes don't convert, reduce weight     │  │
│  │  • A/B test different scoring algorithms                     │  │
│  │  • Continuous improvement based on real outcomes             │  │
│  └──────────────────────────────────────────────────────────────┘  │
└───────────────────────────────────────────────────────────────────────┘
```

---

## 🔄 Complete Workflow (Step-by-Step)

### **Week 1: Initial Data Load**

1. **Monday Morning: Data Ingestion**
   ```bash
   # Load last 30 days of sales tax permits
   python scripts/load_sales_tax_permits.py --start-date 2025-12-20 --end-date 2026-01-20

   # Load last 6 months of beverage receipts
   python scripts/load_beverage_receipts.py --start-date 2025-07-01 --end-date 2025-12-31
   ```

   **What Happens**:
   - Fetches ~2,000 permits from Texas ODP API
   - Fetches ~50,000 beverage receipts (monthly data)
   - Validates data formats (taxpayer numbers, dates, NAICS codes)
   - Stores in `raw.sales_tax_permits` and `raw.beverage_receipts`
   - Idempotent (safe to re-run, no duplicates)

   **Time**: ~5-10 minutes
   **Output**: Raw data tables populated

---

2. **Monday Afternoon: Lead Detection & Scoring**
   ```bash
   # Import leads from last 7 days of permits
   python scripts/import_leads.py --days 7
   ```

   **What Happens**:
   - `LeadDetector` processes raw permits
   - Detects expansion signals (outlet_number analysis)
   - Joins to beverage receipts for revenue trends
   - Calculates MoM/YoY growth rates
   - Identifies Rocket Ships (15%+ growth × 3 months)
   - Identifies Distressed (20%+ MoM or 40%+ YoY decline)
   - `LeadScorer` calculates 0-100 score for each permit
   - Determines lead status (Golden Window, Expansion, etc.)
   - Stores enriched data in `core.sales_tax_permits`

   **Time**: ~2-5 minutes
   **Output**: ~300 scored leads in core schema

---

3. **Tuesday: Pipeline Routing**
   ```bash
   # Route leads to HubSpot pipelines
   python cli/review.py route --limit 100
   ```

   **What Happens**:
   - `PipelineRouter` analyzes each lead
   - Decision logic:
     - Tenant + TBD address → Leases
     - New Entrant → Leases
     - Expansion → Leases
     - Owner-occupied → Sales & Acquisitions
     - Distressed → Sales & Acquisitions
     - Unknown tenant status → Needs Review
     - Home-based or low score → Skip
   - Assigns pipeline designation to each lead
   - Updates `core.sales_tax_permits` with routing decision

   **Time**: ~1 minute
   **Output**:
   - 70 leads → Leases
   - 15 leads → Sales & Acquisitions
   - 10 leads → Needs Review
   - 5 leads → Skip

---

4. **Wednesday: HubSpot Sync**
   ```bash
   # Sync top 50 Leases leads (min score 60)
   python cli/hubspot_sync.py leases --limit 50 --min-score 60

   # Sync top 20 Sales leads (min score 65)
   python cli/hubspot_sync.py sales --limit 20 --min-score 65
   ```

   **What Happens**:
   - `HubSpotExporter` processes each lead
   - Rate limiter ensures 90 requests per 10 seconds
   - For each lead:
     1. Search HubSpot for existing deal (by taxpayer_number)
     2. If found: Update deal with latest data
     3. If not found: Create new deal
     4. Map lead fields to HubSpot properties
     5. Assign to correct pipeline (Leases or Sales)
   - Handles 429 rate limit errors (retry with backoff)

   **Time**: ~10-15 minutes (rate-limited)
   **Output**: 70 deals in HubSpot CRM

---

### **Week 2-4: Daily Operations**

5. **Daily: Broker Call List (MVP)**

   **Morning (9:00 AM)**:
   - Broker opens FirstLook frontend: `http://localhost:3000`
   - Views daily call list (top 20-50 leads sorted by score)
   - Lead cards show:
     - Business name, address, industry
     - Lead score, status badge (color-coded)
     - Days until opening
     - Expansion indicator (if multi-unit)

   **Research Phase (9:00-9:30 AM)**:
   - Click "Google" button → Opens search for business
   - Click "LinkedIn" button → Search for decision makers
   - Review business website, social media
   - Understand business model, space needs

   **Calling Phase (9:30 AM - 12:00 PM)**:
   - Call first lead: (512) 555-1234
   - Outcome: Voicemail
   - Click "Log Call" button
   - Select outcome: "Voicemail"
   - Add notes: "Left message re: site selection help"
   - Click "Save"

   - Call second lead: (512) 555-5678
   - Outcome: Connected with owner
   - Discussion: "Looking for 2,500 sq ft retail space in Domain area"
   - Click "Log Call" button
   - Select outcome: "Interested"
   - Add notes: "Decision maker: Sarah Johnson. Need retail space 2,500 sq ft, Domain/North Austin. Budget $40/sq ft. Timeline: 60 days. Follow up Friday."
   - Click "Save"

   - Call third lead: (512) 555-9012
   - Outcome: Already has space
   - Click "Log Call" button
   - Select outcome: "Already has space"
   - Add notes: "Signed lease last week with another broker"
   - Click "Save"

   **What Happens Behind the Scenes**:
   - Each call log entry saved to `app.call_log` table
   - Fields captured:
     - taxpayer_number (links to permit)
     - outcome (voicemail, interested, not_interested, etc.)
     - notes (freeform text)
     - decision_maker (name extracted from notes)
     - space_needs (extracted from notes)
     - called_at (timestamp)
   - Data used for conversion analytics

   **Afternoon (1:00 PM)**:
   - Check conversion stats: `http://localhost:3000/stats`
   - See metrics:
     - Golden Window leads: 28% conversion to meeting
     - Expansion leads: 22% conversion
     - New Entrant leads: 18% conversion
     - Rocket Ship leads: 35% conversion (!)
     - Distressed leads: 15% conversion
   - Insight: **Rocket Ships convert best** → increase priority

   **Time**: 3-4 hours of calling
   **Output**: 30-40 calls logged, 5-8 meetings scheduled

---

6. **Weekly: Review Ambiguous Leads**
   ```bash
   # Manually review 20 "Needs Review" leads
   python cli/review.py review 20
   ```

   **What Happens**:
   - CLI prompts broker to classify each ambiguous lead
   - Questions:
     - "Is this a tenant or owner?"
     - "What property type fits best?"
     - "Should we pursue this lead?"
   - Broker reviews permit details and makes judgment call
   - System updates lead status based on broker input
   - Leads re-routed to appropriate pipeline

   **Time**: 15-20 minutes
   **Output**: 20 leads moved from "Needs Review" to actionable pipeline

---

7. **Weekly: Statistics Review**
   ```bash
   # Check pipeline statistics
   python cli/review.py stats
   ```

   **Output**:
   ```
   Pipeline Statistics:

   LEASES PIPELINE:
   - Total leads: 245
   - Avg score: 67
   - By status:
     - Golden Window: 45 leads (avg score 72)
     - Expansion: 78 leads (avg score 68)
     - New Entrant: 62 leads (avg score 64)
     - Rocket Ship: 38 leads (avg score 75)
     - Under Review: 22 leads (avg score 58)

   SALES & ACQUISITIONS:
   - Total leads: 52
   - Avg score: 63
   - By status:
     - Owner-Occupied: 32 leads
     - Distressed: 20 leads

   CONVERSION RATES (Last 30 Days):
   - Golden Window: 28% → Meeting
   - Expansion: 22% → Meeting
   - Rocket Ship: 35% → Meeting (best!)
   - Distressed: 15% → Meeting
   ```

---

### **Monthly: Learning Loop**

8. **End of Month: Analyze Outcomes**
   ```sql
   -- Which statuses converted best?
   SELECT
     lead_status,
     COUNT(*) as total_calls,
     SUM(CASE WHEN outcome IN ('interested', 'meeting_scheduled') THEN 1 ELSE 0 END) as conversions,
     ROUND(
       SUM(CASE WHEN outcome IN ('interested', 'meeting_scheduled') THEN 1 ELSE 0 END)::NUMERIC /
       COUNT(*) * 100,
       2
     ) as conversion_rate
   FROM app.call_log cl
   JOIN core.sales_tax_permits p ON cl.taxpayer_number = p.taxpayer_number
   WHERE called_at >= CURRENT_DATE - INTERVAL '30 days'
   GROUP BY lead_status
   ORDER BY conversion_rate DESC;
   ```

   **Insights**:
   - Rocket Ships: 35% conversion (best)
   - Golden Window: 28% conversion
   - Expansions: 22% conversion
   - New Entrants: 18% conversion
   - Distressed: 15% conversion

   **Action**: Adjust scoring weights
   - Increase Rocket Ship bonus points (10 → 15)
   - Increase Golden Window time urgency (30 → 35)
   - Maintain other weights

---

## 🔧 System Components

### **Backend Services**

| Service | File | Purpose | Key Methods |
|---------|------|---------|-------------|
| **RawDataLoader** | [services/raw_data_loader.py](services/raw_data_loader.py) | ETL into raw schema | `load_sales_tax_permits()`, `load_beverage_receipts()` |
| **LeadDetector** | [services/lead_detector.py](services/lead_detector.py) | Pattern detection & enrichment | `process_sales_tax_permits()`, `detect_expansions()`, `calculate_revenue_analytics()` |
| **LeadScorer** | [services/lead_scorer.py](services/lead_scorer.py) | Scoring algorithm (0-100) | `calculate_score()`, `determine_status()` |
| **PipelineRouter** | [services/pipeline_router.py](services/pipeline_router.py) | Route to HubSpot pipelines | `determine_pipeline()`, `route_leads()` |
| **HubSpotExporter** | [services/hubspot_exporter.py](services/hubspot_exporter.py) | CRM sync with rate limiting | `sync_leads_to_hubspot()`, `create_or_update_deal()` |
| **DataValidator** | [services/data_validator.py](services/data_validator.py) | Input validation | `validate_sales_tax_permit()`, `validate_beverage_receipt()`, `validate_batch()` |
| **RateLimiter** | [services/rate_limiter.py](services/rate_limiter.py) | Token bucket rate limiting | `wait_if_needed()`, `acquire()` |

### **Frontend Components**

| Component | File | Purpose |
|-----------|------|---------|
| **Daily Call List** | [frontend/app/page.tsx](frontend/app/page.tsx) | Main lead list UI |
| **Call Log Modal** | [frontend/components/CallLogModal.tsx](frontend/components/CallLogModal.tsx) | Call outcome form |
| **Stats Dashboard** | [frontend/app/stats/page.tsx](frontend/app/stats/page.tsx) | Conversion analytics |

### **API Endpoints**

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/leads` | GET | Fetch daily call list |
| `/api/call-log` | POST | Log call outcome |
| `/api/stats` | GET | Conversion analytics |

### **Database Schema**

| Schema | Tables | Purpose |
|--------|--------|---------|
| **raw.*** | `sales_tax_permits`, `beverage_receipts`, `franchise_tax_status` | Immutable source data |
| **core.*** | `sales_tax_permits`, `mixed_beverage_receipts` | Enriched & scored data |
| **app.*** | `daily_call_list`, `call_log` | Application views |

---

## 📅 Typical Schedule

### **Daily Tasks** (Automated)
- **3:00 AM**: Load new sales tax permits (last 1 day)
- **3:30 AM**: Load new beverage receipts (last 1 month)
- **4:00 AM**: Process leads (detect patterns, score, route)
- **9:00 AM**: Broker views call list and starts calling

### **Weekly Tasks**
- **Monday**: Full data refresh (last 7 days)
- **Wednesday**: HubSpot sync (top 50 leads)
- **Friday**: Review ambiguous leads (Needs Review pipeline)

### **Monthly Tasks**
- **1st of month**: Analyze conversion rates
- **1st of month**: Adjust scoring weights based on outcomes
- **1st of month**: Clean up old leads (closed/lost)

---

## 🎯 Key Metrics

### **Volume Metrics**
- Sales tax permits ingested: ~2,000/month (Travis County)
- Beverage receipts ingested: ~50,000/month (all counties)
- Leads generated: ~300/week
- Leads synced to HubSpot: ~70/week
- Calls made: ~200/week
- Meetings scheduled: ~40/month

### **Quality Metrics**
- Average lead score: 65/100
- Golden Window leads: 15% of total
- Expansion leads: 25% of total
- Rocket Ship leads: 10% of total
- Distressed leads: 5% of total

### **Conversion Metrics**
- Overall conversion rate: 22% (call → meeting)
- Rocket Ship conversion: 35%
- Golden Window conversion: 28%
- Expansion conversion: 22%
- New Entrant conversion: 18%

---

## 🚀 Future Enhancements

### **Short-Term (Next 3 Months)**
1. **Email Integration**: Auto-send personalized emails before calling
2. **Predictive Scoring**: ML model trained on conversion data
3. **Address Matching**: Match permits to CAD property records
4. **Space Needs Prediction**: Predict sq ft needs by industry/revenue

### **Medium-Term (6 Months)**
1. **Franchise Tax Integration**: Load incremental data (180 days, target counties)
2. **Office Tenant Pipeline**: Identify LLC/Corp formations needing office space
3. **Automated Follow-ups**: Trigger follow-up tasks based on call outcomes
4. **Market Intelligence**: Geographic heat maps, industry trends

### **Long-Term (12 Months)**
1. **Multi-Market Expansion**: Support Dallas, Houston, San Antonio
2. **Broker Collaboration**: Multi-broker teams, lead assignments
3. **Client Portal**: Share leads with building owners/landlords
4. **Revenue Attribution**: Track closed deals back to FirstLook leads

---

## 📚 Related Documentation

- [DATA_DICTIONARY.md](DATA_DICTIONARY.md) - Column-level data reference
- [CLAUDE.md](CLAUDE.md) - Technical architecture and commands
- [WORKFLOW_AND_PROCESSES.md](docs/WORKFLOW_AND_PROCESSES.md) - Detailed data flow
- [PIPELINE_ROUTING.md](docs/PIPELINE_ROUTING.md) - Routing rules and logic
- [CRITICAL_FIXES_APPLIED.md](CRITICAL_FIXES_APPLIED.md) - Security improvements
- [HIGH_PRIORITY_FIXES_APPLIED.md](HIGH_PRIORITY_FIXES_APPLIED.md) - Performance improvements
- [MEDIUM_PRIORITY_FIXES_APPLIED.md](MEDIUM_PRIORITY_FIXES_APPLIED.md) - Testing & optimization
- [FRANCHISE_TAX_OPTIMIZATION_PLAN.md](FRANCHISE_TAX_OPTIMIZATION_PLAN.md) - 3.3M record optimization

---

**Questions?** Review the documentation or contact the development team.
