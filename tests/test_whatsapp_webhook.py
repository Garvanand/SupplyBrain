import pytest
from server.api.whatsapp_webhook import (
    parse_intake_message, format_whatsapp_reply, generate_intake_response,
    format_plain_language_price_band, escalate_to_forgesign
)

def test_intake_parsing():
    parsed = parse_intake_message("I need 500kg of corrugated boxes by next week")
    assert parsed["material"] == "corrugated_boxes"
    assert parsed["volume_kg"] == 500.0

def test_whatsapp_button_formatting():
    reply = generate_intake_response("919999999999", {"material": "cotton_yarn", "volume_kg": 1000.0})
    
    assert reply["messaging_product"] == "whatsapp"
    assert reply["type"] == "interactive"
    
    buttons = reply["interactive"]["action"]["buttons"]
    assert len(buttons) == 3
    # Ensure Meta's 20-char limit wouldn't be theoretically exceeded by our titles
    assert len(buttons[0]["reply"]["title"]) <= 20
    assert buttons[2]["reply"]["title"] == "Join a Buying Group"

def test_plain_language_formatting():
    msg = format_plain_language_price_band("Steel", 45.0, 50.0, regional_lang="hindi")
    assert "between ₹45.0 and ₹50.0 per kg" in msg
    assert "Don't pay more than ₹50.0" in msg
    assert "[HINDI]:" in msg

def test_forgesign_handoff():
    handoff = escalate_to_forgesign("919999999999", "sup_123", 41.5, 500.0)
    
    wa_msg = handoff["whatsapp_reply"]
    payload = handoff["agentos_payload"]
    
    assert "ForgeSign will message you shortly" in wa_msg["text"]["body"]
    assert payload["action"] == "forge_sign_handoff"
    assert payload["memory_key"] == "agentOS:memory:contracts:919999999999"
    assert payload["data"]["supplier_id"] == "sup_123"
    assert payload["data"]["agreed_price_inr"] == 41.5
