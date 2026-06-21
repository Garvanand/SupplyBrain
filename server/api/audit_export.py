"""
SupplyBrain: Audit and Compliance Export
Generates defensible CSV reports of the mathematical noise added during collective bargaining.
"""
from fastapi import APIRouter
from fastapi.responses import PlainTextResponse
import io
import csv

router = APIRouter()

# Mocking the DB table for `audit_log`
MOCK_AUDIT_LOGS = [
    {"pod_id": "pod_123", "timestamp": "2026-06-21T10:00:00Z", "k_value": 5, "true_volume": 5200.0, "noise_added": 341.2, "reported_volume": 5500.0},
    {"pod_id": "pod_123", "timestamp": "2026-06-21T11:00:00Z", "k_value": 6, "true_volume": 6100.0, "noise_added": -120.4, "reported_volume": 6000.0},
]

@router.get("/pods/{pod_id}/audit.csv", response_class=PlainTextResponse)
def export_pod_audit(pod_id: str):
    """
    Exports the immutable audit records containing K-check timestamps and Laplace noise parameters.
    Allows administrators to defend against supplier disputes without exposing MSME identities.
    """
    logs = [log for log in MOCK_AUDIT_LOGS if log["pod_id"] == pod_id]
    
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["pod_id", "timestamp", "k_value", "true_volume", "noise_added", "reported_volume"])
    writer.writeheader()
    for log in logs:
        writer.writerow(log)
        
    return PlainTextResponse(output.getvalue(), media_type="text/csv")
