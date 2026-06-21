import pytest
from datetime import datetime, timedelta
import numpy as np

from server.api.pooling_engine import (
    PurchaseRequest, DemandPod, cluster_requests_into_pods, 
    get_aggregate_volume_with_dp, check_k_anonymity, 
    KAnonymityViolation, generate_supplier_rfq,
    add_request_to_pod, remove_request_from_pod
)

@pytest.fixture
def base_date():
    return datetime(2026, 6, 21)

def test_pod_clustering(base_date):
    """(c) pod matching correctly clusters by material category and geography"""
    requests = [
        # Group 1: Corrugated Box, close together, same day
        PurchaseRequest(request_id="1", msme_id="m1", material_category="corrugated_3ply", volume_kg=100, target_delivery_date=base_date, lat=28.7041, lon=77.1025),
        PurchaseRequest(request_id="2", msme_id="m2", material_category="corrugated_3ply", volume_kg=200, target_delivery_date=base_date, lat=28.7100, lon=77.1100),
        
        # Group 2: Same material, but very far away (Mumbai vs Delhi) -> Should not cluster
        PurchaseRequest(request_id="3", msme_id="m3", material_category="corrugated_3ply", volume_kg=150, target_delivery_date=base_date, lat=19.0760, lon=72.8777),
        
        # Group 3: Different material, same location as Group 1 -> Should not cluster
        PurchaseRequest(request_id="4", msme_id="m4", material_category="cotton_yarn", volume_kg=500, target_delivery_date=base_date, lat=28.7041, lon=77.1025)
    ]
    
    pods = cluster_requests_into_pods(requests, max_distance_km=40.0)
    
    # Expect 3 pods: (req1, req2), (req3), (req4)
    assert len(pods) == 3
    
    # Check the Delhi corrugated pod
    delhi_pod = next(p for p in pods if len(p.requests) == 2)
    assert delhi_pod.material_category == "corrugated_3ply"
    assert {r.request_id for r in delhi_pod.requests} == {"1", "2"}

def test_k_anonymity_gate(base_date):
    """(a) no aggregate is ever returned below k=5"""
    reqs = [
        PurchaseRequest(request_id=f"r{i}", msme_id=f"m{i}", material_category="cotton", volume_kg=100.0, target_delivery_date=base_date, lat=0.0, lon=0.0)
        for i in range(1, 5) # Only 4 unique MSMEs
    ]
    pod = DemandPod(pod_id="p1", material_category="cotton", center_lat=0, center_lon=0, target_date=base_date, requests=reqs)
    
    assert check_k_anonymity(pod) == 4
    
    with pytest.raises(KAnonymityViolation, match="1 more MSMEs needed"):
        get_aggregate_volume_with_dp(pod)
        
    # Test adding a duplicate MSME (doesn't increase k)
    add_request_to_pod(pod, PurchaseRequest(request_id="r5", msme_id="m4", material_category="cotton", volume_kg=100.0, target_delivery_date=base_date, lat=0, lon=0))
    assert check_k_anonymity(pod) == 4
    
    with pytest.raises(KAnonymityViolation):
        get_aggregate_volume_with_dp(pod)
        
    # Add a 5th distinct MSME
    add_request_to_pod(pod, PurchaseRequest(request_id="r6", msme_id="m5", material_category="cotton", volume_kg=100.0, target_delivery_date=base_date, lat=0, lon=0))
    assert check_k_anonymity(pod) == 5
    
    # Should now succeed without throwing
    val = get_aggregate_volume_with_dp(pod)
    assert isinstance(val, (float, int))
    
    # Test removal drops it back below threshold
    remove_request_from_pod(pod, "r6")
    with pytest.raises(KAnonymityViolation):
        get_aggregate_volume_with_dp(pod)

def test_differential_privacy_noise(base_date):
    """(b) noise injection keeps individual volume reconstruction error above a stated threshold across repeated queries"""
    # Create a k=5 pod where everyone orders exactly 1000kg. True aggregate = 5000kg.
    reqs = [
        PurchaseRequest(request_id=f"r{i}", msme_id=f"m{i}", material_category="steel", volume_kg=1000.0, target_delivery_date=base_date, lat=0.0, lon=0.0)
        for i in range(1, 6)
    ]
    pod = DemandPod(pod_id="p1", material_category="steel", center_lat=0, center_lon=0, target_date=base_date, requests=reqs)
    
    true_agg = 5000.0
    
    # If we run this multiple times without fixed seeds, we should see significant variance
    np.random.seed() # ensure random
    results = [get_aggregate_volume_with_dp(pod, epsilon=1.0, max_single_order_kg=1000.0, use_fixed_seed=False) for _ in range(50)]
    
    # The standard deviation of Laplace(0, 1000) is ~1414.
    # Therefore the aggregate reported should vary widely, ensuring we cannot reliably reconstruct
    # if one 500kg user drops out.
    variance = np.std(results)
    
    # We round to the nearest 100kg in the function, so variance should be robust
    assert variance > 500.0, "Noise is too low; individual reconstruction is possible!"
    
    # With a fixed seed (simulating the stable return to a supplier), it should return the exact same number
    fixed_1 = get_aggregate_volume_with_dp(pod, use_fixed_seed=True)
    fixed_2 = get_aggregate_volume_with_dp(pod, use_fixed_seed=True)
    assert fixed_1 == fixed_2

def test_generate_rfq(base_date):
    # k=4 should fail
    reqs = [
        PurchaseRequest(request_id=f"r{i}", msme_id=f"m{i}", material_category="steel", volume_kg=1000.0, target_delivery_date=base_date, lat=0.0, lon=0.0)
        for i in range(1, 5)
    ]
    pod = DemandPod(pod_id="p1", material_category="steel", center_lat=0, center_lon=0, target_date=base_date, requests=reqs)
    
    rfq_fail = generate_supplier_rfq(pod)
    assert "Cannot generate RFQ" in rfq_fail
    
    # k=5 should succeed
    add_request_to_pod(pod, PurchaseRequest(request_id="r5", msme_id="m5", material_category="steel", volume_kg=1000.0, target_delivery_date=base_date, lat=0, lon=0))
    rfq_success = generate_supplier_rfq(pod)
    assert "ANONYMIZED AGGREGATE RFQ" in rfq_success
    assert "Identities Protected" in rfq_success
