import os
import pytest
from server.api.agentos_integration import (
    get_ghostcfo_cashflow, get_debtmirror_leverage, submit_to_forgesign
)

def setup_module(module):
    # Enable test mode to trigger mock responses
    os.environ["ENV"] = "TEST"

def test_ghostcfo_read():
    res_crunch = get_ghostcfo_cashflow("msme_cash_crunch")
    assert res_crunch["liquidity_status"] == "critical"
    
    # Graceful degradation
    res_none = get_ghostcfo_cashflow("unknown")
    assert res_none is None

def test_debtmirror_leverage():
    # Validates that the adaptation of borrower-vs-bank into buyer-vs-supplier works
    score = get_debtmirror_leverage(
        pod_volume=5000.0, # +20
        supplier_risk=50,  # +10
        price_premium=15.0 # +15
    )
    assert score == 95 # 50 + 45

def test_forgesign_handoff():
    res = submit_to_forgesign(
        supplier_id="sup_1", 
        agreed_price=40.0, 
        volume=100.0, 
        contract_text="Standard terms"
    )
    
    assert res["status"] == "submitted_to_forgesign"
    assert res["clause_risk"] == "pending"
