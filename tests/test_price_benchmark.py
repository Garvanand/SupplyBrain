import pytest
from server.api.price_benchmark import (
    MockChromaDB, ingest_historical_invoices, compute_fair_price_band,
    fetch_ghostcfo_context, generate_purchase_recommendation, db
)

def setup_module(module):
    # Setup some dummy data in our mock ChromaDB
    invoices = [
        {"invoice_id": "inv1", "material": "fertilizer_DAP", "quantity": 100, "unit_price": 40.0, "region": "Punjab", "date": "2026-06-01"},
        {"invoice_id": "inv2", "material": "fertilizer_DAP", "quantity": 200, "unit_price": 42.0, "region": "Punjab", "date": "2026-06-05"},
        {"invoice_id": "inv3", "material": "fertilizer_DAP", "quantity": 150, "unit_price": 45.0, "region": "Punjab", "date": "2026-06-10"},
        {"invoice_id": "inv4", "material": "fertilizer_DAP", "quantity": 500, "unit_price": 38.0, "region": "Punjab", "date": "2026-06-15"},
    ]
    db.collection = [] # Clear state
    ingest_historical_invoices(invoices)

def test_privacy_enforcement_on_ingestion():
    db_test = MockChromaDB()
    bad_invoice = {"invoice_id": "bad1", "material": "steel", "quantity": 10, "unit_price": 10, "region": "Delhi", "date": "2026-06-01"}
    
    # Normally this would be stripped by `ingest_historical_invoices`. 
    # But if someone manually bypasses and calls db.add with PII, it should structurally fail.
    with pytest.raises(ValueError, match="CRITICAL PRIVACY VIOLATION"):
        db_test.add(["test doc"], [{"buyer_gstin": "12345", "unit_price": 10}], ["bad1"])

def test_fair_price_band_computation():
    # Prices: 38.0, 40.0, 42.0, 45.0
    band = compute_fair_price_band("fertilizer_DAP", "Punjab")
    
    assert band.confidence_samples == 4
    # Median of [38, 40, 42, 45] = 41.0
    assert band.median_price == 41.0
    # P25 is around 39.5, P75 is around 42.75
    assert band.p25_price < 40.0
    assert band.p75_price > 42.0

def test_ghostcfo_context_integration():
    cfo_bad = fetch_ghostcfo_context("msme_cash_crunch")
    assert cfo_bad["liquidity_status"] == "critical"
    
    cfo_none = fetch_ghostcfo_context("unknown_user")
    assert cfo_none is None

def test_purchase_recommendation_disclaimers():
    # Test cash crunch scenario
    rec_crunch = generate_purchase_recommendation("msme_cash_crunch", "fertilizer_DAP", 44.0, "Punjab")
    
    assert rec_crunch.ghostcfo_context_applied == True
    # Verify the explicit disclaimer is included
    assert "DISCLAIMER:" in rec_crunch.final_recommendation_narrative
    assert "heuristic signal" in rec_crunch.final_recommendation_narrative
    # Verify cash crunch tension is surfaced
    assert "liquidity crunch" in rec_crunch.final_recommendation_narrative

    # Test healthy scenario
    rec_healthy = generate_purchase_recommendation("msme_healthy", "fertilizer_DAP", 40.0, "Punjab")
    assert rec_healthy.ghostcfo_context_applied == True
    assert "healthy liquidity" in rec_healthy.final_recommendation_narrative
    # Disclaimer still required
    assert "DISCLAIMER:" in rec_healthy.final_recommendation_narrative
