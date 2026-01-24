# Franchise Tax Data Optimization Plan

**Date**: 2026-01-20
**Issue**: Franchise Tax Status endpoint has 3.3 million rows
**Impact**: Critical performance and storage concern

---

## 🔴 Problem Analysis

### Current Situation
- **Dataset Size**: 3.3 million records (Texas franchise tax filings)
- **Endpoint**: `https://data.texas.gov/api/v3/views/9cir-efmm/query.json`
- **Current Usage**: **NOT ACTIVELY USED IN PRODUCTION**
- **Loading Script**: [scripts/load_franchise_tax.py](scripts/load_franchise_tax.py)
- **Storage**: `raw.franchise_tax_status` table

### Key Finding: ⚠️ **FRANCHISE TAX DATA IS NOT USED**

**Evidence**:
1. ✅ No queries join with `franchise_tax_status` or `franchise_tax_permits` in services
2. ✅ Only usage is in progress check script (counts records)
3. ✅ Not mentioned in lead detection, scoring, or pipeline routing
4. ✅ Not referenced in HubSpot export
5. ✅ Documentation says "Office tenant pipeline data" but it's **not implemented**

**CLAUDE.md says**:
> `franchise_tax_permits` Table: "Currently not in main import script, but available"

This is a **future feature that was designed but never implemented**.

---

## 💡 Recommended Solutions (Prioritized)

### **Option 1: Don't Load It (Recommended - Immediate)**

**Action**: Skip franchise tax loading entirely until needed

**Rationale**:
- ✅ **Data is not used** - no impact on current functionality
- ✅ **Saves storage** - 3.3M rows = hundreds of MB
- ✅ **Saves API quota** - Texas ODP has rate limits
- ✅ **Saves processing time** - no need to load/process
- ✅ **Maintains optionality** - can load later if needed

**Implementation**:
```bash
# Simply don't run the franchise tax load script
# Remove from load_from_2024.py and backfill scripts

# Comment in CLAUDE.md:
# Franchise tax data (3.3M records) not loaded - reserved for future office tenant pipeline
```

**When to Revisit**:
- When implementing "office tenant pipeline" feature
- When need to identify LLC/Corporation formations
- When need business entity type for lead qualification

---

### **Option 2: Incremental Loading (If/When Needed)**

**Action**: Only load recent formations + target counties

**Rationale**:
- Most valuable data: **Recent formations** (last 90-180 days)
- Geographic focus: **TARGET_COUNTIES only** (Travis, Williamson, Hays)
- Historical data: **Low value** for CRE lead generation

**Implementation**:
```python
# Optimized load strategy
def load_franchise_tax_incremental():
    """
    Load only actionable franchise tax data:
    - Last 180 days only
    - Target counties only
    - Active status only
    """
    client = TexasOpenDataClient()

    # Estimate: ~30K records instead of 3.3M (100x reduction)
    records = client.fetch_franchise_tax_permits_by_date_range(
        start_date=(datetime.now() - timedelta(days=180)).strftime("%Y-%m-%d"),
        end_date=datetime.now().strftime("%Y-%m-%d"),
        counties=["TRAVIS", "WILLIAMSON", "HAYS"]
    )

    # Further filter to active businesses only
    active_records = [
        r for r in records
        if r.get("right_to_transact_business_code") == "A"  # Active
    ]

    loader.load_franchise_tax_status(active_records)
```

**Estimated Data Volume**:
```
Full dataset: 3.3M records
Last 180 days: ~180K records (5.5% of total)
Target counties: ~30K records (10% of last 180 days)
Active only: ~25K records (80-90% of county data)

Final: ~25K records (0.75% of original 3.3M)
```

---

### **Option 3: Materialized View / Summary Table (Future)**

**Action**: Store only aggregated/summary data

**Use Case**: If needed for analytics (not lead generation)

**Example**:
```sql
-- Instead of storing 3.3M rows, store summary by county/month
CREATE MATERIALIZED VIEW franchise_tax_summary AS
SELECT
    taxpayer_county_code,
    DATE_TRUNC('month', responsibility_beginning_date) as formation_month,
    taxpayer_organizational_type,
    COUNT(*) as formation_count,
    COUNT(DISTINCT taxpayer_number) as unique_businesses
FROM raw.franchise_tax_status
WHERE right_to_transact_business_code = 'A'
GROUP BY 1, 2, 3;

-- Result: ~50K summary rows instead of 3.3M detail rows (66x reduction)
```

---

## 📊 Comparative Analysis

| Approach | Storage | API Calls | Load Time | Data Freshness | Complexity |
|----------|---------|-----------|-----------|----------------|------------|
| **Option 1: Skip** | 0 MB | 0 | 0s | N/A | ✅ Trivial |
| **Option 2: Incremental** | ~50 MB | ~30 pages | ~2 min | 90-180 days | ⚠️ Moderate |
| **Option 3: Summary** | ~5 MB | All (1-time) | ~30 min | Monthly refresh | ❌ High |
| **Current: Full Load** | ~500 MB | ~3,300 pages | ~2 hours | Complete | ❌ Overkill |

---

## 🎯 Recommended Implementation

### **Phase 1: Immediate (Today)**

1. **Remove franchise tax from default loading scripts**
   ```bash
   # Edit scripts/load_from_2024.py
   # Comment out franchise tax loading section
   ```

2. **Update documentation**
   ```markdown
   # CLAUDE.md
   ## Data Sources

   **NOT LOADED**: Franchise Tax Status (3.3M records)
   - Reserved for future office tenant pipeline feature
   - Can be loaded incrementally if needed (last 180 days, target counties only)
   ```

3. **Add comment to script**
   ```python
   # scripts/load_franchise_tax.py
   # WARNING: This dataset has 3.3M records. Only use for:
   # 1. Incremental loads (last 180 days + target counties)
   # 2. Specific research/analysis
   # Do NOT load full dataset without business justification.
   ```

### **Phase 2: If/When Office Tenant Pipeline Implemented**

1. **Design the feature first**
   - What business questions does franchise tax data answer?
   - How does it integrate with lead scoring?
   - What subset of data is actually valuable?

2. **Implement incremental loading**
   ```python
   # Add to texas_odp.py
   def fetch_franchise_tax_incremental(
       days_back: int = 180,
       counties: Optional[List[str]] = None,
       active_only: bool = True
   ) -> List[Dict]:
       """
       Fetch recent franchise tax formations for target counties only.

       Args:
           days_back: Days to look back (default 180)
           counties: Target counties (default from settings)
           active_only: Only active businesses (default True)

       Returns:
           List of recent formations (~25K records)
       """
   ```

3. **Create dedicated table**
   ```sql
   CREATE TABLE IF NOT EXISTS core.recent_business_formations AS
   SELECT
       taxpayer_number,
       taxpayer_name,
       responsibility_beginning_date,
       taxpayer_organizational_type,
       taxpayer_county_code,
       right_to_transact_business_code
   FROM raw.franchise_tax_status
   WHERE responsibility_beginning_date >= CURRENT_DATE - INTERVAL '180 days'
     AND right_to_transact_business_code = 'A'
     AND taxpayer_county_code IN ('227', '246', '105');  -- Travis, Williamson, Hays
   ```

---

## ⚠️ Risks of Full Load

### Storage Impact
```
3.3M rows × ~200 bytes/row = ~660 MB (raw table)
+ Indexes (~30% overhead) = ~850 MB total
+ WAL/transaction logs = ~1 GB peak usage
```

**For Supabase free tier**: 500 MB limit exceeded ❌

### API Rate Limiting
```
3.3M records ÷ 1000 per page = 3,300 API requests
At Texas ODP rate limits: ~2-3 hours minimum
Risk of throttling/blocking
```

### Processing Time
```
Fetch: ~2 hours (rate-limited)
Insert: ~30 minutes (batch processing)
Indexes: ~15 minutes (on 3.3M rows)
Total: ~3 hours for data you don't use
```

### Maintenance Burden
```
Weekly refresh: 3 hours × 52 weeks = 156 hours/year
Just for data that sits unused
```

---

## 🔍 When You WOULD Need Franchise Tax Data

### Valid Use Cases:
1. **Office Tenant Pipeline**
   - Identify new LLC/Corp formations
   - Target professional services (law, accounting, consulting)
   - Focus on businesses needing office space (not retail/food)

2. **Business Intelligence**
   - Market trend analysis (# formations by month)
   - Entity type distribution
   - Geographic concentration analysis

3. **Lead Qualification**
   - Business age (days since formation)
   - Entity type scoring (LLC vs Sole Proprietor)
   - Formation timing (seasonal patterns)

### Current Reality:
- ❌ None of the above are implemented
- ❌ No queries reference the data
- ❌ No scoring uses franchise tax info
- ❌ No pipeline routing considers it

**Verdict**: Don't load data you won't use.

---

## 📝 Action Items

### Immediate (Today)
- [x] Analyze current franchise tax usage → **NOT USED**
- [ ] Remove from `scripts/load_from_2024.py`
- [ ] Update CLAUDE.md documentation
- [ ] Add warning comment to `load_franchise_tax.py`
- [ ] Update backfill script to skip franchise tax

### Future (When Office Pipeline Implemented)
- [ ] Design office tenant pipeline feature
- [ ] Determine required data subset
- [ ] Implement incremental loading (180 days, target counties)
- [ ] Create `core.recent_business_formations` table
- [ ] Add franchise tax data to lead scoring
- [ ] Integrate with pipeline routing

---

## 💾 Estimated Savings

### By NOT Loading Franchise Tax:

**Storage**:
- Saved: ~850 MB (table + indexes)
- Supabase free tier: 500 MB limit freed up

**API Quota**:
- Saved: 3,300 API requests
- Texas ODP: Stays under rate limits

**Processing Time**:
- Saved: ~3 hours per full load
- Saved: ~156 hours/year (weekly refreshes)

**Database Performance**:
- No queries scanning 3.3M unused rows
- Faster backups
- Simpler schema maintenance

---

## ✅ Recommendation Summary

**DO THIS NOW**:
1. ✅ **Skip franchise tax loading** - data is not used
2. ✅ **Document decision** - explain why it's skipped
3. ✅ **Preserve option** - keep script for future use

**DO THIS LATER** (if office pipeline implemented):
1. Load **incremental only** (last 180 days, target counties)
2. Estimate **25K records** instead of 3.3M (99.2% reduction)
3. Design **feature first**, then load data

**DON'T DO THIS**:
1. ❌ Load full 3.3M dataset "just in case"
2. ❌ Use franchise tax without business justification
3. ❌ Ignore storage/API limits

---

## 🎓 Key Lesson

**"Don't load data you're not using"**

This is a common trap in data engineering:
- ✅ **Good**: Load data when you have a use case
- ❌ **Bad**: Load all available data "for completeness"

FirstLook is focused on **CRE lead generation from sales tax permits and beverage data**. That's working well. Franchise tax is a **future feature** that should only be implemented when there's a clear business need and implementation plan.

---

**Status**: Recommendation complete. Ready to implement Option 1 (skip franchise tax loading).
