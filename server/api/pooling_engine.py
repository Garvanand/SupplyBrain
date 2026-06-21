"""
SupplyBrain: Demand Pooling Engine
Handles clustering, K-anonymity (k>=5) gates, and Differential Privacy (Laplace noise) 
to enable MSME collective bargaining without leaking competitive purchase volumes.
"""
from typing import List, Dict, Tuple, Optional
from pydantic import BaseModel
from datetime import datetime, timedelta
import math
import numpy as np

# --- MOCK SCHEMAS ---

class PurchaseRequest(BaseModel):
    request_id: str
    msme_id: str
    material_category: str
    volume_kg: float
    target_delivery_date: datetime
    lat: float # Mock PostGIS coordinate
    lon: float

class DemandPod(BaseModel):
    pod_id: str
    material_category: str
    center_lat: float
    center_lon: float
    target_date: datetime
    requests: List[PurchaseRequest]

class KAnonymityViolation(Exception):
    pass

# --- 1. CLUSTERING LOGIC ---

def calculate_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine formula approximation for mock PostGIS distance"""
    R = 6371.0 # Earth radius km
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

def cluster_requests_into_pods(requests: List[PurchaseRequest], max_distance_km: float = 40.0, max_days_delta: int = 10) -> List[DemandPod]:
    """
    Groups requests into candidate pods. 
    In the real MVP, this uses pgvector on material category embeddings and PostGIS ST_Distance.
    """
    pods: List[DemandPod] = []
    
    for req in requests:
        matched = False
        for pod in pods:
            if pod.material_category == req.material_category:
                dist = calculate_distance_km(pod.center_lat, pod.center_lon, req.lat, req.lon)
                days_delta = abs((pod.target_date - req.target_delivery_date).days)
                
                if dist <= max_distance_km and days_delta <= max_days_delta:
                    # Found a matching cluster
                    pod.requests.append(req)
                    # Recompute center
                    pod.center_lat = sum(r.lat for r in pod.requests) / len(pod.requests)
                    pod.center_lon = sum(r.lon for r in pod.requests) / len(pod.requests)
                    # Target date becomes earliest request
                    pod.target_date = min(r.target_delivery_date for r in pod.requests)
                    matched = True
                    break
        
        if not matched:
            pods.append(DemandPod(
                pod_id=f"pod_{req.request_id}",
                material_category=req.material_category,
                center_lat=req.lat,
                center_lon=req.lon,
                target_date=req.target_delivery_date,
                requests=[req]
            ))
            
    return pods


# --- 2. K-ANONYMITY & DIFFERENTIAL PRIVACY ---

K_THRESHOLD = 5

def check_k_anonymity(pod: DemandPod) -> int:
    """Returns number of unique MSMEs. Throws if accessed illegally below K_THRESHOLD."""
    unique_msmes = len(set(r.msme_id for r in pod.requests))
    return unique_msmes

def get_aggregate_volume_with_dp(pod: DemandPod, epsilon: float = 1.0, max_single_order_kg: float = 5000.0, use_fixed_seed: bool = False) -> float:
    """
    K-ANONYMITY GATE: Throws if k < 5.
    DIFFERENTIAL PRIVACY: Adds Laplace noise to the aggregate. 
    Sensitivity is the maximum possible single order size to obscure any one member's contribution.
    """
    k = check_k_anonymity(pod)
    if k < K_THRESHOLD:
        needed = K_THRESHOLD - k
        raise KAnonymityViolation(f"Pod is forming, {needed} more MSMEs needed. Aggregate volume locked.")
    
    true_aggregate = sum(r.volume_kg for r in pod.requests)
    
    # Add Laplace noise
    # Sensitivity = max_single_order_kg (the maximum amount one MSME could change the total)
    # Scale (b) = Sensitivity / Epsilon
    scale = max_single_order_kg / epsilon
    
    if use_fixed_seed:
        np.random.seed(hash(pod.pod_id) % 2**32) # Stable noise for the same pod ID during tests
        
    noise = np.random.laplace(0, scale)
    
    # We round to nearest 100kg to provide a "volume range" and prevent precise float reconstruction
    noisy_aggregate = max(0.0, true_aggregate + noise)
    rounded_aggregate = round(noisy_aggregate / 100) * 100
    
    return rounded_aggregate


# --- 3. RFQ GENERATION ---

def generate_supplier_rfq(pod: DemandPod) -> str:
    """
    Generates an anonymized Request For Quote to send to candidate suppliers.
    Requires k >= 5. Contains no MSME identities.
    """
    try:
        agg_vol = get_aggregate_volume_with_dp(pod, use_fixed_seed=True)
    except KAnonymityViolation as e:
        return f"Cannot generate RFQ: {str(e)}"
        
    rfq = (
        f"--- ANONYMIZED AGGREGATE RFQ ---\n"
        f"Pod Ref: {pod.pod_id}\n"
        f"Material Required: {pod.material_category}\n"
        f"Estimated Volume Range: ~{agg_vol} kg\n"
        f"Delivery Window Starts: {pod.target_date.strftime('%Y-%m-%d')}\n"
        f"Delivery Zone Radius: 40km from Regional Hub (Coordinates Withheld)\n"
        f"Participating MSMEs: {check_k_anonymity(pod)} (Identities Protected)\n"
        f"Please provide your best bulk per-kg rate and credit terms for this volume."
    )
    return rfq

# --- 4. POD MANAGEMENT ---

def add_request_to_pod(pod: DemandPod, req: PurchaseRequest):
    pod.requests.append(req)

def remove_request_from_pod(pod: DemandPod, request_id: str):
    """
    If a user leaves, K-anonymity may break. 
    If it drops below 5, the pod reverts to "forming" state automatically 
    because `get_aggregate_volume_with_dp` evaluates lazily.
    """
    pod.requests = [r for r in pod.requests if r.request_id != request_id]
