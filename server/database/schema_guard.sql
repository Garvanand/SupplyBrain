-- SupplyBrain Zero-Tolerance SQL Guard
-- Makes it structurally impossible for the application layer to bypass K-Anonymity.

CREATE TABLE msme_profile (
    user_id UUID PRIMARY KEY,
    encrypted_gstin VARCHAR(255),
    business_category VARCHAR(100),
    pincode VARCHAR(20)
);

CREATE TABLE purchase_request (
    request_id UUID PRIMARY KEY,
    user_id UUID REFERENCES msme_profile,
    raw_material_category VARCHAR(100),
    decrypted_volume FLOAT, -- Decrypted internally by PostgREST/pgcrypto for aggregation
    requested_at TIMESTAMP
);

CREATE TABLE demand_pod (
    pod_id UUID PRIMARY KEY,
    status VARCHAR(50)
);

CREATE TABLE pod_membership (
    pod_id UUID REFERENCES demand_pod,
    request_id UUID REFERENCES purchase_request,
    PRIMARY KEY(pod_id, request_id)
);

-- ==========================================
-- 1. THE STRUCTURAL K-ANONYMITY GUARD VIEW
-- ==========================================

CREATE VIEW safe_pod_aggregate AS
SELECT 
    pm.pod_id,
    COUNT(DISTINCT pr.user_id) as k_value,
    -- PostgreSQL structural guarantee: returns NULL if k < 5
    CASE 
        WHEN COUNT(DISTINCT pr.user_id) >= 5 THEN SUM(pr.decrypted_volume) 
        ELSE NULL 
    END as aggregate_volume
FROM pod_membership pm
JOIN purchase_request pr ON pm.request_id = pr.request_id
GROUP BY pm.pod_id;

-- ==========================================
-- 2. ROLE RESTRICTIONS
-- ==========================================

-- The backend application connects using this role.
CREATE ROLE supplybrain_app_user;

-- The app user CANNOT read raw membership or requests.
REVOKE SELECT ON pod_membership FROM supplybrain_app_user;
REVOKE SELECT ON purchase_request FROM supplybrain_app_user;

-- The app user CAN ONLY read the safe aggregated view.
GRANT SELECT ON safe_pod_aggregate TO supplybrain_app_user;

-- ==========================================
-- 3. AUDIT LOG TABLE
-- ==========================================

CREATE TABLE audit_log (
    audit_id UUID PRIMARY KEY,
    pod_id UUID,
    timestamp TIMESTAMP,
    k_value INT,
    true_volume FLOAT,
    noise_added FLOAT,
    reported_volume FLOAT
);
