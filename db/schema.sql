-- ─── Relation Tables ──────────────────────────────────────────────────────────

-- Tenant organisations that users belong to (must precede users)
CREATE TABLE tenants (
    id         SERIAL PRIMARY KEY,
    name       VARCHAR(100) NOT NULL UNIQUE,
    plan       VARCHAR(20)  NOT NULL,           -- "free", "pro", "enterprise"
    created_at TIMESTAMPTZ  DEFAULT NOW()
);

-- The pool of fake services being monitored
CREATE TABLE servers (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    service_type    VARCHAR(50)  NOT NULL,      -- "web", "database", "auth", "cache", "worker"
    environment     VARCHAR(20)  NOT NULL,      -- "production", "staging"
    is_active       BOOLEAN      DEFAULT TRUE,
    created_at      TIMESTAMPTZ  DEFAULT NOW()
);

-- Dependency graph: upstream provides a service that downstream consumes.
-- Cascading failure rule: if upstream is critical, downstream degrades.
CREATE TABLE server_dependencies (
    upstream_id   INTEGER REFERENCES servers(id),
    downstream_id INTEGER REFERENCES servers(id),
    PRIMARY KEY (upstream_id, downstream_id)
);

-- The pool of fake enterprise users
CREATE TABLE users (
    id          SERIAL PRIMARY KEY,
    username    VARCHAR(100) NOT NULL UNIQUE,
    email       VARCHAR(150) NOT NULL UNIQUE,
    department  VARCHAR(100),                   -- "Engineering", "HR", "Finance", …
    tenant_id   INTEGER REFERENCES tenants(id),
    is_active   BOOLEAN     DEFAULT TRUE,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

-- Known normal locations per user — anomaly = not in this table
CREATE TABLE user_known_locations (
    id         SERIAL  PRIMARY KEY,
    user_id    INTEGER REFERENCES users(id) ON DELETE CASCADE,
    ip_address VARCHAR(45)  NOT NULL,           -- VARCHAR(45) covers IPv6
    region     VARCHAR(100),
    city       VARCHAR(100),
    is_primary BOOLEAN DEFAULT FALSE,
    UNIQUE (user_id, ip_address)
);

-- The pool of fake developers
CREATE TABLE developers (
    id         SERIAL PRIMARY KEY,
    name       VARCHAR(100) NOT NULL,
    username   VARCHAR(100) NOT NULL UNIQUE,
    team       VARCHAR(100),                    -- "backend", "frontend", "devops"
    created_at TIMESTAMPTZ DEFAULT NOW()
);


-- ─── Hyper Tables ─────────────────────────────────────────────────────────────

-- Server resource utilization readings
CREATE TABLE server_metrics (
    time            TIMESTAMPTZ NOT NULL,
    server_id       INTEGER REFERENCES servers(id),
    cpu_percent     NUMERIC(5,2),
    memory_percent  NUMERIC(5,2),
    disk_percent    NUMERIC(5,2),
    network_io_mbps NUMERIC(10,2),
    is_degraded     BOOLEAN DEFAULT FALSE
);
SELECT create_hypertable('server_metrics', 'time');

-- API gateway / load-balancer readings
CREATE TABLE gateway_metrics (
    time             TIMESTAMPTZ NOT NULL,
    server_id        INTEGER REFERENCES servers(id),
    requests_per_sec NUMERIC(10,2),
    error_rate       NUMERIC(5,2),
    latency_ms       NUMERIC(10,2)
);
SELECT create_hypertable('gateway_metrics', 'time');

-- Every login attempt, successful or not
CREATE TABLE login_events (
    time           TIMESTAMPTZ NOT NULL,
    user_id        INTEGER REFERENCES users(id),
    ip_address     VARCHAR(45) NOT NULL,
    region         VARCHAR(100),
    city           VARCHAR(100),
    success        BOOLEAN NOT NULL,
    failure_reason VARCHAR(100)
);
SELECT create_hypertable('login_events', 'time');

-- Developer activity — commits, deployments, config changes
CREATE TABLE developer_events (
    time           TIMESTAMPTZ NOT NULL,
    developer_id   INTEGER REFERENCES developers(id),
    event_type     VARCHAR(50) NOT NULL,        -- "commit", "deployment", "config_change"
    target_service VARCHAR(100),
    description    TEXT
);
SELECT create_hypertable('developer_events', 'time');

-- Service health status transitions
CREATE TABLE service_health_events (
    time        TIMESTAMPTZ NOT NULL,
    server_id   INTEGER REFERENCES servers(id),
    status      VARCHAR(20) NOT NULL,           -- "healthy", "warning", "critical", "recovered"
    triggered_by VARCHAR(50)
);
SELECT create_hypertable('service_health_events', 'time');

-- Active and historical user login sessions
CREATE TABLE user_sessions (
    id          SERIAL PRIMARY KEY,
    user_id     INTEGER REFERENCES users(id),
    login_time  TIMESTAMPTZ NOT NULL,
    logout_time TIMESTAMPTZ,
    ip_address  VARCHAR(45),
    region      VARCHAR(100),
    city        VARCHAR(100)
);

-- Active and historical developer login sessions
CREATE TABLE developer_sessions (
    id           SERIAL PRIMARY KEY,
    developer_id INTEGER REFERENCES developers(id),
    login_time   TIMESTAMPTZ NOT NULL,
    logout_time  TIMESTAMPTZ
);

-- User activity events generated while a session is active
CREATE TABLE user_events (
    time       TIMESTAMPTZ NOT NULL,
    user_id    INTEGER REFERENCES users(id),
    session_id INTEGER REFERENCES user_sessions(id),
    event_type VARCHAR(50) NOT NULL,
    resource   VARCHAR(200)
);
SELECT create_hypertable('user_events', 'time');

-- Open and resolved operational incidents (opened by health events, closed by recovery/deployment)
CREATE TABLE incidents (
    id           SERIAL PRIMARY KEY,
    opened_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at  TIMESTAMPTZ,
    server_id    INTEGER REFERENCES servers(id),
    severity     VARCHAR(20) NOT NULL,          -- "warning", "critical"
    triggered_by VARCHAR(50),
    status       VARCHAR(20) DEFAULT 'open'     -- "open", "resolved"
);

-- Persisted anomaly findings from the analytics engine
CREATE TABLE anomaly_findings (
    id           SERIAL PRIMARY KEY,
    detected_at  TIMESTAMPTZ DEFAULT NOW(),
    finding_type VARCHAR(50)  NOT NULL,
    severity     VARCHAR(20)  NOT NULL,         -- "low", "medium", "high", "critical"
    entity_type  VARCHAR(50),                   -- "user", "server", "developer", "network"
    entity_id    INTEGER,                       -- NULL for network-level findings
    description  TEXT NOT NULL,
    resolved     BOOLEAN DEFAULT FALSE,
    resolved_at  TIMESTAMPTZ
);

-- Simulator runtime controls (modified live by the API)
CREATE TABLE sim_control (
    key        VARCHAR(50) PRIMARY KEY,
    value      TEXT        NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

INSERT INTO sim_control (key, value) VALUES
    ('status',                    'running'),
    ('speed',                     '1.0'),
    ('offset_hours',              '0'),
    ('day_offset',                '0'),
    ('generation',                '1'),
    ('suspicious_login_chance',   '0.02'),
    ('brute_force_chance',        '0.005'),
    ('high_utilization_chance',   '0.05'),
    ('inactivity_threshold_hours','8'),
    ('exfil_chance',              '0.002'),
    ('privilege_escalation_chance','0.003'),
    ('lateral_movement_chance',   '0.002'),
    ('slow_brute_force_chance',   '0.03'),
    ('credential_stuffing_chance','0.002'),
    ('brute_force_window_minutes','5'),
    ('off_hours_start_utc',       '21'),
    ('off_hours_end_utc',         '7');

-- Named simulation scenarios that override rates for a fixed number of ticks
CREATE TABLE scenarios (
    id               SERIAL PRIMARY KEY,
    name             VARCHAR(100) NOT NULL UNIQUE,
    display_name     VARCHAR(100) NOT NULL,
    description      TEXT,
    status           VARCHAR(20)  DEFAULT 'inactive',  -- "inactive", "active", "completed"
    started_at       TIMESTAMPTZ,
    ticks_remaining  INTEGER,
    duration_ticks   INTEGER      NOT NULL,
    config_overrides JSONB        NOT NULL
);


-- ─── Data Retention ───────────────────────────────────────────────────────────
-- Drop hypertable chunks older than 30 days automatically.

SELECT add_retention_policy('server_metrics',        INTERVAL '30 days');
SELECT add_retention_policy('gateway_metrics',       INTERVAL '30 days');
SELECT add_retention_policy('login_events',          INTERVAL '30 days');
SELECT add_retention_policy('user_events',           INTERVAL '30 days');
SELECT add_retention_policy('developer_events',      INTERVAL '30 days');
SELECT add_retention_policy('service_health_events', INTERVAL '30 days');

-- Cleanup function for non-hypertable tables (called by the analytics engine daily)
CREATE OR REPLACE FUNCTION cleanup_old_data() RETURNS void AS $$
BEGIN
    DELETE FROM anomaly_findings
    WHERE resolved = TRUE AND resolved_at < NOW() - INTERVAL '30 days';

    DELETE FROM user_sessions
    WHERE logout_time IS NOT NULL AND logout_time < NOW() - INTERVAL '30 days';

    DELETE FROM developer_sessions
    WHERE logout_time IS NOT NULL AND logout_time < NOW() - INTERVAL '30 days';

    DELETE FROM incidents
    WHERE status = 'resolved' AND resolved_at < NOW() - INTERVAL '30 days';
END;
$$ LANGUAGE plpgsql;
