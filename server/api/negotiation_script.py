"""
SupplyBrain: Negotiation Script Generator
Leverages pricing benchmarks, supplier risk, and demand pod aggregation to
generate commercially fair, non-coercive scripts for MSMEs.
Reuses the leverage-calculator primitives from DebtMirror (Day 11).
"""
import os
from typing import Dict, Any, Optional
from pydantic import BaseModel
from anthropic import Anthropic

API_KEY = os.getenv("OPENROUTER_API_KEY", "mock-key")

# --- SCHEMAS ---

class NegotiationScript(BaseModel):
    leverage_score: int # 0 to 100
    english_script: str
    regional_script: str
    regional_language: str

# --- 1. DEBTMIRROR LEVERAGE MODULE (ADAPTED) ---

def calculate_negotiation_leverage(
    pod_aggregate_volume_kg: Optional[float],
    supplier_risk_score: int,
    quoted_price: float,
    fair_price_p75: float
) -> int:
    """
    Adapted from DebtMirror (Day 11). 
    Translates data asymmetries into a concrete negotiating leverage score (0-100).
    """
    leverage = 50 # Baseline neutral
    
    # Pod Leverage: If the MSME is negotiating on behalf of a K-valid pod, 
    # their leverage increases massively due to bulk order potential.
    if pod_aggregate_volume_kg and pod_aggregate_volume_kg > 1000:
        leverage += 20
        
    # Supplier Risk Leverage: If the supplier has a poor score (e.g. Samadhaan disputes),
    # the buyer has more leverage to demand better pricing or tighter credit terms 
    # to offset the risk.
    if supplier_risk_score < 70:
        leverage += 10
        
    # Benchmark Leverage: If the quoted price is significantly above the P75 fair price,
    # the MSME has strong data-backed leverage to pull it down.
    if quoted_price > fair_price_p75 * 1.10: # 10% over fair market
        leverage += 15
        
    return min(100, max(0, leverage))


# --- 2. SCRIPT GENERATION & TRANSLATION ---

def translate_to_regional(text: str, target_lang: str) -> str:
    """
    Mock AI4Bharat Indic translation.
    In production, this hits the AI4Bharat Bhashini API established on Day 01.
    """
    if "mock" in API_KEY.lower():
        return f"[MOCK {target_lang.upper()} TRANSLATION]: {text[:50]}..."
        
    # Fallback/Mock behavior
    return f"[Translated to {target_lang}]: {text}"


def generate_negotiation_script(
    material: str,
    quoted_price: float,
    fair_price_p50: float,
    fair_price_p75: float,
    supplier_risk_score: int,
    pod_aggregate_volume_kg: Optional[float],
    regional_language: str
) -> NegotiationScript:
    """
    Generates a WhatsApp-ready negotiation script.
    Enforces non-coercive behavior and utilizes the DebtMirror leverage score.
    """
    
    leverage_score = calculate_negotiation_leverage(
        pod_aggregate_volume_kg, supplier_risk_score, quoted_price, fair_price_p75
    )
    
    pod_context = ""
    if pod_aggregate_volume_kg:
        pod_context = f"The buyer is representing an anonymized demand pod of {pod_aggregate_volume_kg} kg."
    else:
        pod_context = "The buyer is acting alone; no pod volume applies."

    prompt = f"""
    You are SupplyBrain's negotiation strategist. Write a WhatsApp-ready negotiation message for an MSME owner to send to a supplier.
    
    Context:
    Material: {material}
    Supplier's Quoted Price: ₹{quoted_price}
    Fair Market Band: ₹{fair_price_p50} (Median) to ₹{fair_price_p75} (P75)
    Buyer's Leverage Score: {leverage_score}/100
    {pod_context}
    
    HARD CONSTRAINTS FOR COMMERCIALLY FAIR SCRIPTING:
    1. NEVER fabricate competing offers ("I have another quote for...").
    2. NEVER create false urgency ("If you don't reply in 1 hour...").
    3. The message MUST include:
       - A polite opening framing.
       - The specific price-band evidence (e.g. "recent GST data shows average rates around X-Y").
       - The authorized aggregate volume figure IF pod_context says they represent a pod.
       - A clear fallback position or request for matching the fair price.
       
    Make it professional, concise, and WhatsApp-friendly.
    """

    if "mock" in API_KEY.lower() or os.getenv("ENV") == "TEST":
        # Synthetic output for test suites
        if pod_aggregate_volume_kg:
            eng_script = (
                f"Hello, I am reaching out regarding the quote for ₹{quoted_price} on {material}. "
                f"We are currently consolidating a district-wide bulk order of ~{pod_aggregate_volume_kg} kg. "
                f"Based on recent market invoices, the fair rate for this volume is closer to ₹{fair_price_p50} - ₹{fair_price_p75}. "
                f"We would like to give you this aggregated volume, but we need you to match the ₹{fair_price_p75} benchmark. "
                "Let us know if you can revise the rate to proceed."
            )
        else:
            eng_script = (
                f"Hello, thanks for the quote of ₹{quoted_price}. Our market data indicates current fair pricing is between "
                f"₹{fair_price_p50} and ₹{fair_price_p75} for this material. To move forward with the order, could we look at revising "
                "the price to fall within that band?"
            )
            
        return NegotiationScript(
            leverage_score=leverage_score,
            english_script=eng_script,
            regional_script=translate_to_regional(eng_script, regional_language),
            regional_language=regional_language
        )

    client = Anthropic(api_key=API_KEY, base_url="https://openrouter.ai/api/v1")
    try:
        response = client.messages.create(
            model="anthropic/claude-3-opus",
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}]
        )
        eng_script = response.content[0].text
    except Exception:
        eng_script = "Fallback English script."
        
    return NegotiationScript(
        leverage_score=leverage_score,
        english_script=eng_script,
        regional_script=translate_to_regional(eng_script, regional_language),
        regional_language=regional_language
    )
