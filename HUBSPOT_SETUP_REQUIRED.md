# HubSpot Setup Required

## ✅ Good News: Connection Works!

The HubSpot sync is connecting successfully and attempting to create deals. The errors you're seeing are expected - they just mean these custom properties haven't been created in your HubSpot account yet.

---

## 🔧 Required: Create Custom Deal Properties in HubSpot

Before you can sync leads, you need to create these custom properties in HubSpot.

**IMPORTANT:** These properties must be created on the **DEAL** object (not Contacts or Companies).

### **How to Create Custom Properties**

1. Go to **HubSpot Settings** (gear icon)
2. Click **Objects** → **Deals** ⚠️ **DEALS, not Contacts!**
3. Click **Go to deal properties**
4. Click **Create property** (top right)
5. Create each property below

---

## 📋 Properties to Create

### 1. **taxpayer_number**
- **Label**: Taxpayer Number
- **Type**: Single-line text
- **Description**: 11-digit Texas Comptroller taxpayer ID
- **Group**: Lead Information

### 2. **outlet_number**
- **Label**: Outlet Number
- **Type**: Single-line text
- **Description**: Location/outlet identifier for this business
- **Group**: Lead Information

### 3. **business_name**
- **Label**: Business Name
- **Type**: Single-line text
- **Description**: Full legal business name
- **Group**: Lead Information

### 4. **address**
- **Label**: Address
- **Type**: Single-line text
- **Description**: Physical street address
- **Group**: Lead Information

### 5. **city**
- **Label**: City
- **Type**: Single-line text
- **Description**: City location
- **Group**: Lead Information

### 6. **zip**
- **Label**: ZIP Code
- **Type**: Single-line text
- **Description**: Postal code
- **Group**: Lead Information

### 7. **county**
- **Label**: County
- **Type**: Single-line text
- **Description**: Texas county name or code
- **Group**: Lead Information

### 8. **naics_code**
- **Label**: NAICS Code
- **Type**: Single-line text
- **Description**: Industry classification code
- **Group**: Lead Information

### 9. **industry**
- **Label**: Industry
- **Type**: Single-line text
- **Description**: Industry description from NAICS code
- **Group**: Lead Information

### 10. **lead_score**
- **Label**: Lead Score
- **Type**: Number
- **Description**: Lead quality score (0-100)
- **Group**: Lead Information
- **Format**: Number (no decimals)

### 11. **lead_status**
- **Label**: Lead Status
- **Type**: Dropdown select
- **Description**: Lead categorization
- **Group**: Lead Information
- **Options** (add these exact values):
  - `golden_window` → Golden Window
  - `new_entrant` → New Entrant
  - `expansion` → Expansion
  - `rocket_ship` → Rocket Ship
  - `distressed` → Distressed
  - `owner_occupied` → Owner Occupied
  - `home_based` → Home Based
  - `under_review` → Under Review

---

## 🔄 After Creating Properties

Once all properties are created, run the sync again:

```bash
python cli/hubspot_sync_simple.py leases --limit 3 --min-score 60
```

You should see:
```
[1/3] Syncing: CHIPOTLE MEXICAN GRILL OF COLORADO,
  City: AUSTIN | Score: 75 | Status: Expansion
  Pipeline: Leases
  [OK] Created deal 12345678

[2/3] Syncing: TACOS JALISCO EL GUERO LLC
  City: LIBERTY | Score: 72 | Status: Expansion
  Pipeline: Leases
  [OK] Created deal 12345679

[3/3] Syncing: NAKWONJUNG KOREAN RESTAURANT INC
  City: MCALLEN | Score: 65 | Status: New Entrant
  Pipeline: Leases
  [OK] Created deal 12345680

======================================================================
Sync Summary:
  Deals created: 3
  Deals updated: 0
  Errors: 0
======================================================================
```

---

## 🎯 Current Test Status

### ✅ **What's Working**
1. Database table created with 1,000 test leads
2. Leads scored and routed to pipelines:
   - **11 leads** → Leases pipeline (scores 60-75)
   - **989 leads** → Needs Review (score 55)
3. HubSpot API connection successful
4. Rate limiting working (90 requests/10 seconds)
5. Authentication working (access token valid)

### ⚠️ **Waiting On**
- Create custom properties in HubSpot (10-15 minutes)

---

## 💡 Quick Property Creation Tip

To speed this up, you can use the HubSpot API to create properties programmatically. But the UI method above is faster for one-time setup and easier to verify.

---

## 🐛 Troubleshooting

### **If you see different errors after creating properties**:

1. **"Property 'X' does not exist"** (still showing after creating properties)
   - ⚠️ **Most Common Issue**: Properties were created on **Contacts** instead of **Deals**
   - **Solution**: Go to Settings → Objects → **Deals** → Properties and create them there
   - Note: The sync creates **Deal** records, not Contact records

2. **"Pipeline does not exist"** → Update pipeline IDs in `services/hubspot_exporter_simple.py` line ~220

3. **"Deal stage does not exist"** → Change `dealstage` value in same file to match your pipeline stages

4. **"401 Unauthorized"** → Check `HUBSPOT_ACCESS_TOKEN` in `.env` file

---

## 🚀 Next Steps After First Successful Sync

1. **Verify in HubSpot**: Check that deals were created with all properties populated
2. **Test update**: Run sync again (should update existing deals instead of creating new ones)
3. **Increase limit**: `--limit 10` to sync more leads
4. **Try other pipelines**: `python cli/hubspot_sync_simple.py sales --limit 3`

---

**Ready to create the properties?** Follow the steps above and then re-run the sync command!
