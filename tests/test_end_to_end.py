import pytest
import os
from datetime import datetime

# Import modules to test end-to-end integration
from server.api.pooling_engine import PurchaseRequest, DemandPod, check_k_anonymity, get_aggregate_volume_with_dp, generate_supplier_rfq, KAnonymityViolation
from server.api.price_benchmark import MockChromaDB, ingest_historical_invoices, compute_fair_price_band
from server.api.supplier_risk import get_supplier_risk
from server.api.negotiation_script import generate_negotiation_script
from server.api.agentos_integration import get_ghostcfo_cashflow, get_debtmirror_leverage
from server.api.whatsapp_webhook import escalate_to_forgesign

def setup_module(module):
    os.environ["ENV"] = "TEST"
    
def test_end_to_end_milestone():
    base_date = datetime(2026, 6, 21)
    
    # Seed historical price data for the benchmark engine
    ingest_historical_invoices([
        {"invoice_id": "inv1", "material": "cotton_yarn", "quantity": 1000, "unit_price": 200.0, "region": "Surat", "date": "2026-06-01"},
        {"invoice_id": "inv2", "material": "cotton_yarn", "quantity": 1000, "unit_price": 210.0, "region": "Surat", "date": "2026-06-05"},
        {"invoice_id": "inv3", "material": "cotton_yarn", "quantity": 1000, "unit_price": 220.0, "region": "Surat", "date": "2026-06-10"},
    ])
    
    band = compute_fair_price_band("cotton_yarn", "Surat")
    assert band.p25_price == 205.0 # Check Hour 2 Requirement
    
    # Check Hour 3 Requirement (Supplier Risk)
    risk_profile = get_supplier_risk("07CCCCC0000C1Z5") # Mocked Active Dispute
    assert risk_profile.composite_risk_score == 5
    assert "HIGH RISK" in risk_profile.risk_narrative
    
    # Milestone Execution: Seed 6 fake MSME purchase requests
    requests = [
        PurchaseRequest(request_id=f"req_{i}", msme_id=f"msme_{i}", material_category="cotton_yarn", volume_kg=1000.0, target_delivery_date=base_date, lat=21.1702, lon=72.8311)
        for i in range(1, 7)
    ]
    
    # 1. Pod forms and stays in forming state at member count 4
    pod = DemandPod(pod_id="pod_surat_yarn", material_category="cotton_yarn", center_lat=21.17, center_lon=72.83, target_date=base_date, requests=requests[:4])
    assert check_k_anonymity(pod) == 4
    with pytest.raises(KAnonymityViolation):
        get_aggregate_volume_with_dp(pod)
        
    # 2. Transitions to k_satisfied at member count 5
    pod.requests.append(requests[4])
    assert check_k_anonymity(pod) == 5
    vol_at_5 = get_aggregate_volume_with_dp(pod, use_fixed_seed=True)
    assert vol_at_5 > 0.0 # Proves transition successful
    
    # Add 6th member
    pod.requests.append(requests[5])
    
    # 3. Aggregate RFQ contains noised volume with NO identities
    rfq = generate_supplier_rfq(pod)
    assert "ANONYMIZED AGGREGATE RFQ" in rfq
    for i in range(1, 7):
        assert f"msme_{i}" not in rfq # Proves identity isolation
    
    # 4. Negotiation script generated citing price band and anonymized volume
    script = generate_negotiation_script(
        material="cotton_yarn",
        quoted_price=225.0,
        fair_price_p50=band.median_price,
        fair_price_p75=band.p75_price,
        supplier_risk_score=90,
        pod_aggregate_volume_kg=get_aggregate_volume_with_dp(pod, use_fixed_seed=True),
        regional_language="gujarati"
    )
    assert str(band.p75_price) in script.english_script
    assert "kg" in script.english_script
    assert "MOCK GUJARATI" in script.regional_script
    
    # 5. AgentOS Integration: GhostCFO graceful degradation
    cfo_crunch = get_ghostcfo_cashflow("msme_cash_crunch")
    assert cfo_crunch["liquidity_status"] == "critical"
    
    cfo_unknown = get_ghostcfo_cashflow("msme_4") # No profile
    assert cfo_unknown is None # Proves graceful degradation
    
    # Hour 4 check: ForgeSign payload validated against schema
    handoff = escalate_to_forgesign("919999999999", "sup_1", 215.0, 6000.0)
    assert handoff["agentos_payload"]["action"] == "forge_sign_handoff"
