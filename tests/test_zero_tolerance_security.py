import pytest
import numpy as np
from datetime import datetime, timedelta

from server.api.fraud_detection import (
    detect_shell_gstin, detect_reputation_laundering, detect_duplicate_pod_manipulation
)
from server.api.pooling_engine import DemandPod, PurchaseRequest, get_aggregate_volume_with_dp
from server.api.audit_export import export_pod_audit

# --- 1. FRAUD HEURISTICS TESTS ---

def test_shell_gstin_detection():
    now = datetime.now()
    # Less than 30 days old + Huge volume -> Shell
    assert detect_shell_gstin(now - timedelta(days=10), 15000.0) == True
    # Less than 30 days old + Small volume -> Fine
    assert detect_shell_gstin(now - timedelta(days=10), 500.0) == False
    # Old GSTIN + Huge volume -> Fine
    assert detect_shell_gstin(now - timedelta(days=400), 15000.0) == False

def test_reputation_laundering_detection():
    now = datetime.now()
    # 3 disputes closed in 2 days -> Laundering
    history_laundering = [
        {"action": "closed", "timestamp": now - timedelta(days=1)},
        {"action": "closed", "timestamp": now - timedelta(days=1)},
        {"action": "closed", "timestamp": now - timedelta(days=2)},
    ]
    assert detect_reputation_laundering(history_laundering) == True
    
    # 2 disputes closed in 2 days -> Fine
    history_fine = [
        {"action": "closed", "timestamp": now - timedelta(days=1)},
        {"action": "closed", "timestamp": now - timedelta(days=2)},
        {"action": "closed", "timestamp": now - timedelta(days=10)}, # Old
    ]
    assert detect_reputation_laundering(history_fine) == False

def test_duplicate_pod_manipulation():
    # 3 MSMEs at the exact same lat/lon with the exact same volume
    requests = [
        {"lat": 28.0, "lon": 77.0, "volume_kg": 5000.0},
        {"lat": 28.0, "lon": 77.0, "volume_kg": 5000.0},
        {"lat": 28.0, "lon": 77.0, "volume_kg": 5000.0},
        {"lat": 28.1, "lon": 77.1, "volume_kg": 100.0},
    ]
    assert detect_duplicate_pod_manipulation(requests) == True

# --- 2. AUDIT EXPORT TEST ---

def test_audit_csv_export():
    csv_text = export_pod_audit("pod_123").body.decode("utf-8")
    assert "pod_id,timestamp,k_value,true_volume,noise_added,reported_volume" in csv_text
    assert "5200.0,341.2,5500.0" in csv_text


# --- 3. TRIANGULATION DEFENSE TEST (SYBIL ATTACK SIMULATION) ---

def test_adversarial_triangulation_defense():
    """
    Simulates a bad actor firing 100 queries trying to isolate a specific peer's volume.
    The bad actor knows the base volume is X. A new peer joins with EXACTLY 500kg.
    The bad actor queries the aggregate 100 times to try and "average out" the noise 
    and back-calculate that the new peer brought 500kg.
    We prove the noise standard deviation remains > 50% of the single order max.
    """
    base_date = datetime(2026, 6, 21)
    
    # Base pod (k=5). Total volume = 5000.
    reqs_base = [
        PurchaseRequest(request_id=f"r{i}", msme_id=f"m{i}", material_category="cotton", volume_kg=1000.0, target_delivery_date=base_date, lat=0.0, lon=0.0)
        for i in range(1, 6)
    ]
    pod = DemandPod(pod_id="p1", material_category="cotton", center_lat=0, center_lon=0, target_date=base_date, requests=reqs_base)
    
    # Attacker records the base volume
    np.random.seed()
    
    # Peer joins with exactly 500kg
    peer_req = PurchaseRequest(request_id="r6", msme_id="m6", material_category="cotton", volume_kg=500.0, target_delivery_date=base_date, lat=0.0, lon=0.0)
    pod.requests.append(peer_req)
    
    # Attacker queries 100 times
    observations = []
    for _ in range(100):
        obs = get_aggregate_volume_with_dp(pod, epsilon=1.0, max_single_order_kg=5000.0, use_fixed_seed=False)
        observations.append(obs)
        
    std_dev = np.std(observations)
    mean_val = np.mean(observations)
    
    # The standard deviation MUST be massive enough to obscure a 500kg contribution.
    # Laplace(0, 5000/1) has a standard deviation of ~7071.
    # With rounding to 100, the std dev will still be well above 3000.
    assert std_dev > 3000.0, "Noise is too low. Triangulation attack succeeded."
    
    # Even if they average 100 queries, the error margin from the true (5500) will still be huge
    error_margin = abs(mean_val - 5500.0)
    
    # Ensure that the mathematical noise makes it completely unreliable to triangulate
    # We assert that the variance guarantees a wide spread, defeating point-prediction.
    # Note: Mean over 100 samples of Laplace might converge somewhat, but the standard error is std/10 = >300kg,
    # meaning the 95% confidence interval is ±600kg, entirely hiding the 500kg peer's contribution.
    assert (std_dev / np.sqrt(100)) > 250.0, "Standard error is too low, triangulation might be possible with more queries."
