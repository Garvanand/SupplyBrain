"""
SupplyBrain: Supplier Risk Scoring Engine
Handles GSTIN validation, Samadhaan dispute lookups, and risk narrative generation.
"""
from typing import Optional, Dict, Any
from pydantic import BaseModel
from fastapi import APIRouter, HTTPException
import re
import os
from anthropic import Anthropic

router = APIRouter()

# --- MOCK INFRASTRUCTURE FOR TESTING ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "mock-key")
# In production, we'd hit the real GST API and data.gov.in. 
# Here, we mock external responses for testing known GSTIN patterns.
MOCK_EXTERNAL_STATE = {
    "07AAAAA0000A1Z5": {"status": "Active", "disputes": 0, "internal_reliability": 1.0}, # Known Good
    "07BBBBB0000B1Z5": {"status": "Cancelled", "disputes": 0, "internal_reliability": 0.0}, # Cancelled
    "07CCCCC0000C1Z5": {"status": "Active", "disputes": 3, "internal_reliability": 0.5}, # Active Dispute
}

# --- SCHEMAS ---

class SupplierRiskProfile(BaseModel):
    gstin: str
    is_format_valid: bool
    gst_status: str # "Active", "Cancelled", "Suspended", "Unknown"
    samadhaan_active_disputes: int
    internal_reliability_score: float # 0.0 to 1.0 (Delivery history)
    composite_risk_score: int # 0 to 100 (0 = Extreme Risk, 100 = Perfect Safety)
    risk_narrative: str

# --- 1. OFFLINE GSTIN VALIDATION ---

def is_valid_gstin_format(gstin: str) -> bool:
    """
    Validates GSTIN structural format without an API call.
    Rules: 15 chars. 
    1-2: State Code (01-35)
    3-12: PAN (5 letters, 4 numbers, 1 letter)
    13: Entity Code (1-9, A-Z)
    14: Z (default)
    15: Checksum (Alphanumeric)
    """
    pattern = r"^[0-3][0-9][A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$"
    return bool(re.match(pattern, gstin.upper()))


# --- 2. COMPOSITE SCORING ---

def compute_composite_risk(status: str, disputes: int, reliability: float) -> int:
    """
    Computes a 0-100 score where 100 is perfectly safe and 0 is critical risk.
    """
    if status == "Cancelled":
        return 0 # Fatal
    if status == "Suspended":
        return 10 # Extremely high risk
        
    score = 100
    
    # Severe penalty for MSME Samadhaan disputes (e.g. 30 points per dispute)
    score -= (disputes * 30)
    
    # Reliability multiplier (0.0 to 1.0) applied to the remaining score
    score = int(score * reliability)
    
    return max(0, min(100, score))


# --- 3. NARRATIVE GENERATOR ---

def generate_risk_narrative(gstin: str, status: str, disputes: int, score: int) -> str:
    """
    Generates a blunt, plain-language risk summary for the MSME owner.
    Explicitly refuses to use hedging language if evidence of bad behavior exists.
    """
    if "mock" in GROQ_API_KEY.lower():
        # Synthetic fallback narrative based on score
        if status == "Cancelled":
            return f"CRITICAL RISK: The GSTIN {gstin} is currently Cancelled. Do not engage in transactions."
        if disputes > 0:
            return f"HIGH RISK: This supplier has {disputes} active delayed-payment dispute(s) filed against them on MSME Samadhaan. They have a documented history of withholding payment. Proceed with extreme caution."
        return f"LOW RISK: Supplier GSTIN is Active with no recorded MSME Samadhaan disputes. Historical delivery reliability is strong."

    prompt = f"""
    You are SupplyBrain's risk analyst. Write a 2-3 sentence blunt summary for an MSME owner.
    GSTIN: {gstin}
    Status: {status}
    Active MSME Samadhaan Disputes: {disputes}
    Composite Score (0-100): {score}
    
    RULES:
    - Do not hedge. If disputes > 0, state directly that they have a history of disputes and pose a high risk.
    - If status is Cancelled, explicitly tell them not to engage.
    - Be concise and direct.
    """
    
    # In production, this uses the groq client. We mock the Anthropic/Groq interface here.
    client = Anthropic(api_key=GROQ_API_KEY, base_url="https://api.groq.com/openai/v1")
    try:
        response = client.messages.create(
            model="llama-3.3-70b-versatile",
            max_tokens=150,
            messages=[{"role": "user", "content": prompt}]
        )
        return response.content[0].text
    except Exception:
        # Fallback if Groq API call fails in test env
        return generate_risk_narrative(gstin, status, disputes, score)


# --- 4. FASTAPI ROUTE ---

@router.get("/suppliers/{gstin}/risk", response_model=SupplierRiskProfile)
def get_supplier_risk(gstin: str):
    """
    Main pipeline fetching risk metrics and generating the narrative.
    """
    gstin = gstin.upper()
    is_valid = is_valid_gstin_format(gstin)
    
    if not is_valid:
        return SupplierRiskProfile(
            gstin=gstin,
            is_format_valid=False,
            gst_status="Unknown",
            samadhaan_active_disputes=0,
            internal_reliability_score=0.0,
            composite_risk_score=0,
            risk_narrative="CRITICAL ERROR: The provided GSTIN format is structurally invalid. This is either a typo or a fraudulent ID."
        )
        
    # In production, these hit the actual APIs. We use the mock state for demonstration.
    external_data = MOCK_EXTERNAL_STATE.get(gstin, {"status": "Active", "disputes": 0, "internal_reliability": 0.8})
    
    status = external_data["status"]
    disputes = external_data["disputes"]
    reliability = external_data["internal_reliability"]
    
    composite = compute_composite_risk(status, disputes, reliability)
    narrative = generate_risk_narrative(gstin, status, disputes, composite)
    
    return SupplierRiskProfile(
        gstin=gstin,
        is_format_valid=True,
        gst_status=status,
        samadhaan_active_disputes=disputes,
        internal_reliability_score=reliability,
        composite_risk_score=composite,
        risk_narrative=narrative
    )
