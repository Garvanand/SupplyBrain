"""
SupplyBrain: WhatsApp Interface
Handles conversational intake, Meta Cloud API interactive buttons, 
plain-language summaries, and ForgeSign handoff.
"""
from typing import Dict, Any, List
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
import os
import uuid
from datetime import datetime

router = APIRouter()

WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "mock-phone-id")
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "mock-token")

# --- MOCK SCHEMAS ---
class PurchaseRequest(BaseModel):
    request_id: str
    msme_phone: str
    material: str
    volume_kg: float
    target_date: str

# --- 1. CONVERSATIONAL INTAKE & PARSING ---

def parse_intake_message(text: str) -> Dict[str, Any]:
    """
    In production, this uses the local Llama-3.1-8B-Instant to parse free-text 
    ("I need 500kg of corrugated boxes by next week") into structured JSON.
    Mocked here for the MVP tests.
    """
    text_lower = text.lower()
    
    if "corrugated" in text_lower or "box" in text_lower:
        material = "corrugated_boxes"
    elif "yarn" in text_lower or "cotton" in text_lower:
        material = "cotton_yarn"
    else:
        material = "unknown_material"
        
    return {
        "material": material,
        "volume_kg": 500.0 if "500" in text else 1000.0, # Crude mock extraction
        "target_date": "2026-06-30" # Mock date
    }

# --- 2. WHATSAPP FORMATTING & INTERACTIVE MESSAGES ---

def format_whatsapp_reply(phone: str, text: str, buttons: List[str] = None) -> Dict:
    """
    Formats the payload for the Meta Cloud API.
    Includes Quick-Reply buttons if provided.
    """
    if not buttons:
        return {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "text",
            "text": {"body": text}
        }
    
    # Meta Interactive Message Format
    interactive = {
        "type": "button",
        "body": {"text": text},
        "action": {
            "buttons": [
                {
                    "type": "reply",
                    "reply": {"id": f"btn_{i}", "title": title[:20]} # Meta limit is 20 chars
                } for i, title in enumerate(buttons[:3]) # Meta limit is 3 buttons
            ]
        }
    }
    
    return {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "interactive",
        "interactive": interactive
    }

def generate_intake_response(phone: str, parsed_req: Dict[str, Any]) -> Dict:
    text = (
        f"Got it. You are looking to buy {parsed_req['volume_kg']}kg of {parsed_req['material']}. "
        "I can help you make sure you get a fair deal safely.\n\n"
        "What would you like to do next?"
    )
    buttons = [
        "Check Fair Price",
        "Check a Supplier",
        "Join a Buying Group"
    ]
    return format_whatsapp_reply(phone, text, buttons)

def format_plain_language_price_band(material: str, p25: float, p75: float, regional_lang: str = "english") -> str:
    """
    Translates complex stats into MSME-friendly text.
    """
    msg = f"Right now, the fair market price for {material} is between ₹{p25} and ₹{p75} per kg. Don't pay more than ₹{p75} without a good reason (like fast delivery)."
    if regional_lang.lower() == "hindi":
        msg += "\n\n[HINDI]: " + "अभी बाज़ार में इसका सही भाव ₹" + str(p25) + " से ₹" + str(p75) + " के बीच है।"
    return msg

# --- 3. FORGESIGN HANDOFF ---

def escalate_to_forgesign(msme_phone: str, supplier_id: str, agreed_price: float, volume: float) -> Dict:
    """
    Hands off the final parameters to ForgeSign (Day 06) to draft or redline the legal agreement.
    Writes to agentOS:memory:contracts:{user_id}.
    """
    payload = {
        "action": "forge_sign_handoff",
        "memory_key": f"agentOS:memory:contracts:{msme_phone}",
        "data": {
            "supplier_id": supplier_id,
            "agreed_price_inr": agreed_price,
            "volume_kg": volume,
            "contract_status": "draft_requested",
            "timestamp": datetime.now().isoformat()
        }
    }
    
    msg = (
        "Great! You've agreed on the terms. I am handing this off to ForgeSign to draft a secure, "
        "protect-your-rights contract. ForgeSign will message you shortly to review it."
    )
    
    return {
        "whatsapp_reply": format_whatsapp_reply(msme_phone, msg),
        "agentos_payload": payload
    }

# --- 4. FASTAPI WEBHOOK ---

@router.post("/webhook/whatsapp")
async def whatsapp_webhook(request: Request):
    """
    Receives incoming WhatsApp messages from the MSME.
    """
    data = await request.json()
    
    # Mock routing for testing
    msg_type = data.get("type", "text")
    phone = data.get("from", "919999999999")
    
    if msg_type == "text":
        text_body = data.get("text", "")
        parsed = parse_intake_message(text_body)
        reply = generate_intake_response(phone, parsed)
        return {"status": "success", "response": reply}
        
    elif msg_type == "interactive":
        button_reply = data.get("interactive", {}).get("button_reply", {}).get("title", "")
        if button_reply == "Check Fair Price":
            msg = format_plain_language_price_band("Corrugated Boxes", 40.0, 42.0)
            return {"status": "success", "response": format_whatsapp_reply(phone, msg)}
        elif button_reply == "Sign Agreement":
            handoff = escalate_to_forgesign(phone, "sup_123", 41.5, 500.0)
            return {"status": "success", "response": handoff["whatsapp_reply"], "agent_handoff": handoff["agentos_payload"]}
            
    return {"status": "ignored"}
