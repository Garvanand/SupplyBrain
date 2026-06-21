"""
SupplyBrain: Fraud Detection Engine
Implements zero-tolerance heuristics to catch Shell GSTINs, Reputation Laundering, 
and Duplicate-Pod manipulation.
"""
from typing import Dict, List, Any
from datetime import datetime, timedelta

def detect_shell_gstin(gstin_registration_date: datetime, pod_rfq_volume: float) -> bool:
    """
    Flags GSTINs registered < 30 days ago that immediately attempt to bid on high-volume pods.
    """
    days_since_reg = (datetime.now() - gstin_registration_date).days
    
    # Heuristic: Registered < 30 days ago AND bidding on > 10,000kg
    if days_since_reg < 30 and pod_rfq_volume > 10000.0:
        return True
    return False

def detect_reputation_laundering(dispute_history: List[Dict[str, Any]]) -> bool:
    """
    Monitors the velocity of MSME Samadhaan dispute closures.
    Flags if a supplier moves from "Critical Risk" (3+ disputes) to "Low Risk" (0) within 72 hours.
    """
    if not dispute_history:
        return False
        
    recent_closures = 0
    now = datetime.now()
    
    for event in dispute_history:
        if event["action"] == "closed" and (now - event["timestamp"]).days <= 3:
            recent_closures += 1
            
    # Heuristic: Closing 3+ disputes in under 72 hours is highly suspicious "settlement" laundering.
    if recent_closures >= 3:
        return True
    return False

def detect_duplicate_pod_manipulation(incoming_requests: List[Dict[str, Any]]) -> bool:
    """
    Detects MSMEs originating from the same physical subnet or identical lat/lon coordinates
    attempting to inject massive, identical purchase volumes to skew the RFQ benchmark.
    """
    coord_map = {}
    
    for req in incoming_requests:
        key = f"{req['lat']}_{req['lon']}_{req['volume_kg']}"
        if key in coord_map:
            coord_map[key] += 1
        else:
            coord_map[key] = 1
            
    # Heuristic: If 3+ requests from the exact same coordinate have the exact same volume, flag it.
    for count in coord_map.values():
        if count >= 3:
            return True
            
    return False
