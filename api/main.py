"""
FastAPI application for FirstLook MVP
Provides endpoints for daily call list, call logging, and stats
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, date
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config.database import db

app = FastAPI(
    title="FirstLook API",
    description="API for FirstLook MVP - Daily call list and lead tracking",
    version="1.0.0"
)

# CORS middleware for frontend
# Configure allowed origins based on environment
import os
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
allowed_origins = [FRONTEND_URL]

# Allow multiple origins in development
if os.getenv("ENVIRONMENT", "development") == "development":
    allowed_origins.extend([
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ])

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


# ============================================================================
# REQUEST/RESPONSE MODELS
# ============================================================================

class Lead(BaseModel):
    taxpayer_number: str
    taxpayer_name: str
    location_city: Optional[str]
    location_address: Optional[str]
    naics_code: Optional[str]
    naics_description: Optional[str]
    responsibility_begin_date: Optional[date]
    days_since_permit: Optional[int]
    existing_location_count: int
    lead_score: int
    lead_status: str
    google_url: str
    linkedin_url: str


class LeadsResponse(BaseModel):
    leads: List[Lead]
    total: int
    generated_at: str


class CallLogRequest(BaseModel):
    taxpayer_number: str
    outcome: str
    notes: Optional[str] = None
    decision_maker_name: Optional[str] = None
    decision_maker_title: Optional[str] = None
    phone_found: Optional[str] = None
    email_found: Optional[str] = None
    space_need_sf: Optional[int] = None
    target_submarket: Optional[str] = None
    timeline: Optional[str] = None
    objection: Optional[str] = None
    would_call_again: Optional[bool] = None
    lead_quality_actual: Optional[int] = Field(None, ge=1, le=5)


class CallLogResponse(BaseModel):
    success: bool
    call_id: int


class StatBucket(BaseModel):
    label: str
    total: int
    converted: int
    rate: float


class StatsResponse(BaseModel):
    period: str
    activity: Dict[str, int]
    by_lead_status: List[Dict[str, Any]]
    by_naics: List[Dict[str, Any]]
    by_timing: List[Dict[str, Any]]


# ============================================================================
# ENDPOINTS
# ============================================================================

@app.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "ok", "service": "FirstLook API"}


@app.get("/api/leads", response_model=LeadsResponse)
async def get_leads():
    """
    Get today's call list - top 20 leads sorted by score
    """
    query = """
        SELECT 
            taxpayer_number,
            taxpayer_name,
            location_city,
            location_address,
            naics_code,
            naics_description,
            responsibility_begin_date,
            days_since_permit,
            existing_location_count,
            lead_score,
            lead_status,
            google_url,
            linkedin_url
        FROM app.daily_call_list
    """
    
    try:
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query)
                rows = cur.fetchall()
                
                leads = [
                    Lead(
                        taxpayer_number=row["taxpayer_number"],
                        taxpayer_name=row["taxpayer_name"],
                        location_city=row["location_city"],
                        location_address=row["location_address"],
                        naics_code=row["naics_code"],
                        naics_description=row["naics_description"],
                        responsibility_begin_date=row["responsibility_begin_date"],
                        days_since_permit=row["days_since_permit"],
                        existing_location_count=row["existing_location_count"],
                        lead_score=row["lead_score"],
                        lead_status=row["lead_status"],
                        google_url=row["google_url"],
                        linkedin_url=row["linkedin_url"],
                    )
                    for row in rows
                ]
                
                return LeadsResponse(
                    leads=leads,
                    total=len(leads),
                    generated_at=datetime.utcnow().isoformat() + "Z"
                )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching leads: {str(e)}")


@app.post("/api/call-log", response_model=CallLogResponse)
async def log_call(call_log: CallLogRequest):
    """
    Log a call outcome for learning loop
    """
    valid_outcomes = ['no_answer', 'voicemail', 'wrong_number', 'not_interested', 
                     'already_has_space', 'too_early', 'interested', 'meeting_scheduled', 'deal_closed']
    if call_log.outcome not in valid_outcomes:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid outcome. Must be one of: {', '.join(valid_outcomes)}"
        )
    
    insert_query = """
        INSERT INTO app.call_log (
            taxpayer_number,
            outcome,
            notes,
            decision_maker_name,
            decision_maker_title,
            phone_found,
            email_found,
            space_need_sf,
            target_submarket,
            timeline,
            objection,
            would_call_again,
            lead_quality_actual
        ) VALUES (
            %(taxpayer_number)s,
            %(outcome)s,
            %(notes)s,
            %(decision_maker_name)s,
            %(decision_maker_title)s,
            %(phone_found)s,
            %(email_found)s,
            %(space_need_sf)s,
            %(target_submarket)s,
            %(timeline)s,
            %(objection)s,
            %(would_call_again)s,
            %(lead_quality_actual)s
        )
        RETURNING id
    """
    
    params = call_log.dict()
    
    try:
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(insert_query, params)
                result = cur.fetchone()
                call_id = result["id"] if result else None
                
                if call_id is None:
                    raise HTTPException(status_code=500, detail="Failed to insert call log")
                
                return CallLogResponse(success=True, call_id=call_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error logging call: {str(e)}")


@app.get("/api/stats", response_model=StatsResponse)
async def get_stats():
    """
    Get learning dashboard statistics
    Returns conversion rates by lead status, NAICS, and timing
    """
    try:
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                # Activity stats
                activity_query = """
                    SELECT 
                        COUNT(*) AS total_calls,
                        COUNT(*) FILTER (WHERE outcome NOT IN ('no_answer', 'voicemail', 'wrong_number')) AS conversations,
                        COUNT(*) FILTER (WHERE outcome = 'meeting_scheduled') AS meetings
                    FROM app.call_log
                    WHERE called_at >= CURRENT_DATE - INTERVAL '30 days'
                """
                cur.execute(activity_query)
                activity_row = cur.fetchone()
                
                activity = {
                    "total_calls": activity_row["total_calls"] or 0,
                    "conversations": activity_row["conversations"] or 0,
                    "meetings": activity_row["meetings"] or 0
                }
                
                # By lead status
                status_query = """
                    SELECT 
                        l.lead_status AS status,
                        COUNT(*) AS total,
                        COUNT(*) FILTER (WHERE cl.outcome IN ('interested', 'meeting_scheduled')) AS converted
                    FROM app.call_log cl
                    JOIN app.daily_call_list l ON cl.taxpayer_number = l.taxpayer_number
                    WHERE cl.called_at >= CURRENT_DATE - INTERVAL '30 days'
                    GROUP BY l.lead_status
                    ORDER BY converted::numeric / NULLIF(total, 0) DESC
                """
                cur.execute(status_query)
                status_rows = cur.fetchall()
                
                by_lead_status = [
                    {
                        "status": row["status"],
                        "total": row["total"],
                        "converted": row["converted"],
                        "rate": round(row["converted"] / row["total"] if row["total"] > 0 else 0, 2)
                    }
                    for row in status_rows
                ]
                
                # By NAICS prefix
                naics_query = """
                    SELECT 
                        LEFT(l.naics_code, 4) AS naics_prefix,
                        COUNT(*) AS total,
                        COUNT(*) FILTER (WHERE cl.outcome IN ('interested', 'meeting_scheduled')) AS converted
                    FROM app.call_log cl
                    JOIN app.daily_call_list l ON cl.taxpayer_number = l.taxpayer_number
                    WHERE cl.called_at >= CURRENT_DATE - INTERVAL '30 days'
                      AND l.naics_code IS NOT NULL
                    GROUP BY LEFT(l.naics_code, 4)
                    HAVING COUNT(*) >= 3
                    ORDER BY converted::numeric / NULLIF(total, 0) DESC
                    LIMIT 10
                """
                cur.execute(naics_query)
                naics_rows = cur.fetchall()
                
                by_naics = [
                    {
                        "naics_prefix": row["naics_prefix"],
                        "total": row["total"],
                        "converted": row["converted"],
                        "rate": round(row["converted"] / row["total"] if row["total"] > 0 else 0, 2)
                    }
                    for row in naics_rows
                ]
                
                # By timing bucket
                timing_query = """
                    SELECT 
                        CASE 
                            WHEN l.days_since_permit < 14 THEN '0-14 days'
                            WHEN l.days_since_permit < 30 THEN '14-30 days'
                            WHEN l.days_since_permit < 60 THEN '30-60 days'
                            WHEN l.days_since_permit < 90 THEN '60-90 days'
                            ELSE '90+ days'
                        END AS timing_bucket,
                        COUNT(*) AS total,
                        COUNT(*) FILTER (WHERE cl.outcome IN ('interested', 'meeting_scheduled')) AS converted
                    FROM app.call_log cl
                    JOIN app.daily_call_list l ON cl.taxpayer_number = l.taxpayer_number
                    WHERE cl.called_at >= CURRENT_DATE - INTERVAL '30 days'
                    GROUP BY timing_bucket
                    ORDER BY timing_bucket
                """
                cur.execute(timing_query)
                timing_rows = cur.fetchall()
                
                by_timing = [
                    {
                        "bucket": row["timing_bucket"],
                        "total": row["total"],
                        "converted": row["converted"],
                        "rate": round(row["converted"] / row["total"] if row["total"] > 0 else 0, 2)
                    }
                    for row in timing_rows
                ]
                
                return StatsResponse(
                    period="last_30_days",
                    activity=activity,
                    by_lead_status=by_lead_status,
                    by_naics=by_naics,
                    by_timing=by_timing
                )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching stats: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
