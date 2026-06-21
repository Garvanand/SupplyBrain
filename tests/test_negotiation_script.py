import pytest
from server.api.negotiation_script import calculate_negotiation_leverage, generate_negotiation_script

def test_leverage_calculator():
    # Baseline neutral: 50
    neutral = calculate_negotiation_leverage(
        pod_aggregate_volume_kg=None,
        supplier_risk_score=90, # Good risk
        quoted_price=10.0,
        fair_price_p75=10.0 # Fair price
    )
    assert neutral == 50
    
    # High Leverage: Pod + Bad Risk + Bad Price
    high_leverage = calculate_negotiation_leverage(
        pod_aggregate_volume_kg=5000.0, # +20
        supplier_risk_score=50, # +10
        quoted_price=15.0, # +15 (15 > 10 * 1.1)
        fair_price_p75=10.0 
    )
    assert high_leverage == 95 # 50 + 20 + 10 + 15
    
def test_script_generation_with_pod():
    script = generate_negotiation_script(
        material="Corrugated Boxes",
        quoted_price=45.0,
        fair_price_p50=40.0,
        fair_price_p75=42.0,
        supplier_risk_score=80,
        pod_aggregate_volume_kg=5000.0,
        regional_language="hindi"
    )
    
    # 50 + 20 (pod) + 15 (price 45 > 42 * 1.1 = 46.2? Wait, 45 > 46.2 is false, so no price leverage)
    # Actually, 45 > 42 * 1.1 (46.2) is False. So leverage is 50 + 20 = 70.
    assert script.leverage_score == 70
    
    assert "5000.0 kg" in script.english_script
    assert "₹40 - ₹42" in script.english_script
    assert script.regional_language == "hindi"
    assert "MOCK HINDI TRANSLATION" in script.regional_script

def test_script_generation_without_pod():
    script = generate_negotiation_script(
        material="Corrugated Boxes",
        quoted_price=45.0,
        fair_price_p50=40.0,
        fair_price_p75=42.0,
        supplier_risk_score=80,
        pod_aggregate_volume_kg=None,
        regional_language="marathi"
    )
    
    assert "5000.0 kg" not in script.english_script
    assert "₹40" in script.english_script
    assert script.regional_language == "marathi"
