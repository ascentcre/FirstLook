# HubSpot Pipeline Routing Guide

## Overview

The FirstLook system automatically routes leads to two HubSpot pipelines:
- **Leases**: Businesses looking for commercial space to lease
- **Sales & Acquisitions**: Property owners or distressed businesses (acquisition opportunities)

Leads that are ambiguous are flagged for **manual review** before assignment.

## Automated Routing Rules

### → Leases Pipeline
Leads are automatically routed to **Leases** if they meet ANY of these criteria:

1. **Confirmed Tenant** (`is_tenant = True`)
   - CAD matching confirmed the business is a tenant
   - High confidence lease opportunity

2. **Golden Window** (Status)
   - New business opening in 30-90 days
   - Address is TBD or missing (actively seeking space)

3. **New Entrant** (Status)
   - First outlet for this business (`outlet_number = "00001"`)
   - New business needing initial space

4. **Expansion** (Status)
   - Multi-unit operator opening new location
   - Needs additional space

5. **Rocket Ship** (Status)
   - 15%+ revenue growth for 3+ consecutive months
   - Likely needs expansion space

### → Sales & Acquisitions Pipeline
Leads are automatically routed to **Sales & Acquisitions** if they meet ANY of these criteria:

1. **Owner-Occupied** (`is_tenant = False`)
   - Business owns the property
   - Potential property sale opportunity

2. **Distressed** (Status)
   - Revenue decline > 20% for 2+ months
   - 12-month revenue decline > 40%
   - Below median revenue by > 30%
   - Potential acquisition target

3. **High-Value Owner-Occupied**
   - Owner-occupied + Lead Score ≥ 60 + Property Type (Retail/Office)
   - Premium property sale opportunity

### → Needs Review
Leads are flagged for **manual review** if:

1. **Unknown Tenant Status** (`is_tenant = None`)
   - CAD matching couldn't determine tenant vs owner
   - Requires manual verification

2. **Under Review** (Status)
   - Default status for unclassified leads
   - Needs human judgment

3. **Low Confidence Match**
   - `occupancy_confidence < 0.5`
   - CAD matching was uncertain

### → Skip
Leads are **skipped** (not sent to HubSpot) if:

1. **Low Lead Score** (`lead_score < 30`)
   - Below quality threshold

2. **Home-Based Business** (`is_home_based = True`)
   - Not a commercial real estate opportunity

## Usage

### 1. Apply Database Migration

First, add the pipeline field to your database:

```bash
python scripts/apply_pipeline_migration.py
```

### 2. Auto-Route Leads

Automatically route all unassigned leads:

```bash
# Route all unassigned leads
python cli/review.py route

# Route up to 100 leads
python cli/review.py route 100
```

Or in Python:

```python
from services.pipeline_router import PipelineRouter

# Route all leads
PipelineRouter.route_leads()

# Route with limits
PipelineRouter.route_leads(limit=100, min_score=40)
```

### 3. Review Ambiguous Leads

Manually review leads that need human judgment:

```bash
# Review 20 leads (default)
python cli/review.py review

# Review 50 leads
python cli/review.py review 50
```

Or use interactive mode:

```bash
python cli/review.py
# Then select option 3
```

### 4. Check Statistics

View pipeline assignment statistics:

```bash
python cli/review.py stats
```

## Review Interface

When reviewing leads, you'll see:

- **Lead Details**: Business name, address, status, score, tenant status
- **Suggested Pipeline**: System's recommendation
- **Options**:
  - `L` - Assign to Leases
  - `S` - Assign to Sales & Acquisitions
  - `R` - Keep as Needs Review
  - `K` - Skip (don't send to HubSpot)
  - `N` - Next (keep current assignment)
  - `Q` - Quit review session

## Integration with HubSpot Sync (Phase 3)

When implementing HubSpot sync, filter leads by `hubspot_pipeline`:

```python
# Get leads for Leases pipeline
leases_query = """
    SELECT * FROM sales_tax_permits
    WHERE hubspot_pipeline = 'Leases'
    AND lead_score >= 60
    ORDER BY lead_score DESC
"""

# Get leads for Sales & Acquisitions pipeline
sales_query = """
    SELECT * FROM sales_tax_permits
    WHERE hubspot_pipeline = 'Sales & Acquisitions'
    AND lead_score >= 60
    ORDER BY lead_score DESC
"""
```

## Customization

To adjust routing rules, edit `services/pipeline_router.py`:

- Modify `determine_pipeline()` method to change routing logic
- Adjust `min_score` threshold in `route_leads()`
- Add custom status-based rules

## Best Practices

1. **Run Auto-Route First**: Let the system handle clear cases automatically
2. **Review Daily**: Check the review queue regularly for ambiguous leads
3. **Monitor Stats**: Use statistics to identify patterns and improve rules
4. **Adjust Rules**: Refine routing logic based on your business needs
5. **Quality Over Quantity**: Focus on high-score leads (≥60) for HubSpot sync
