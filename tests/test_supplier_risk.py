import pytest
from server.api.supplier_risk import get_supplier_risk, is_valid_gstin_format

def test_offline_gstin_validation():
    assert is_valid_gstin_format("07AAAAA0000A1Z5") == True
    assert is_valid_gstin_format("27ABCDE1234F2Z5") == True
    
    # Invalid length
    assert is_valid_gstin_format("07AAAAA0000A1Z") == False
    # Invalid state code
    assert is_valid_gstin_format("99AAAAA0000A1Z5") == False
    # Missing Z
    assert is_valid_gstin_format("07AAAAA0000A1X5") == False

def test_risk_pipeline_known_good():
    profile = get_supplier_risk("07AAAAA0000A1Z5")
    
    assert profile.is_format_valid == True
    assert profile.gst_status == "Active"
    assert profile.samadhaan_active_disputes == 0
    assert profile.composite_risk_score == 100
    assert "LOW RISK" in profile.risk_narrative

def test_risk_pipeline_cancelled():
    profile = get_supplier_risk("07BBBBB0000B1Z5")
    
    assert profile.is_format_valid == True
    assert profile.gst_status == "Cancelled"
    assert profile.composite_risk_score == 0
    assert "CRITICAL RISK" in profile.risk_narrative
    assert "Cancelled" in profile.risk_narrative

def test_risk_pipeline_active_dispute():
    profile = get_supplier_risk("07CCCCC0000C1Z5")
    
    assert profile.is_format_valid == True
    assert profile.gst_status == "Active"
    assert profile.samadhaan_active_disputes == 3
    # Score calculation: 100 - (3 * 30) = 10. Multiplied by reliability (0.5) = 5.
    assert profile.composite_risk_score == 5
    assert "HIGH RISK" in profile.risk_narrative
    assert "3 active delayed-payment dispute" in profile.risk_narrative

def test_risk_pipeline_invalid_format():
    profile = get_supplier_risk("INVALID_GSTIN")
    
    assert profile.is_format_valid == False
    assert profile.composite_risk_score == 0
    assert "structurally invalid" in profile.risk_narrative.lower()
