# analytics/detectors/high_utilization.py
"""
Detects servers with sustained high resource utilisation.

Averages each metric over the last 5 sim-minutes.  If the average crosses the
warning or critical threshold the server gets a finding.  Using an average
(rather than the instantaneous peak) avoids noise from single-tick spikes
that resolve immediately.

Each metric produces its own distinct finding_type so the dedup logic in
the engine treats them independently.  Previously all four metrics shared
"high_utilization" which caused disk pressure on a server to suppress a
concurrent CPU alert for the same server.

  high_cpu      — CPU utilisation %
  high_memory   — memory utilisation %
  high_disk     — disk utilisation %
  high_network  — network I/O Mbps
"""
from datetime import timedelta
from config import UTILIZATION_WARNING_THRESHOLD, UTILIZATION_CRITICAL_THRESHOLD

_NETWORK_WARNING_MBPS  = 200.0
_NETWORK_CRITICAL_MBPS = 350.0

_QUERY = """
    SELECT
        server_id,
        ROUND(AVG(cpu_percent)::NUMERIC,     2) AS avg_cpu,
        ROUND(AVG(memory_percent)::NUMERIC,  2) AS avg_mem,
        ROUND(AVG(disk_percent)::NUMERIC,    2) AS avg_disk,
        ROUND(AVG(network_io_mbps)::NUMERIC, 2) AS avg_net
    FROM server_metrics
    WHERE time > %s
    GROUP BY server_id
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Returns one finding per (server, metric) pair whose 5-minute sim-time
    average exceeds a threshold.  A single server can produce up to four
    concurrent findings (one per metric), each deduplicated independently.
    """
    cutoff = sim_now - timedelta(minutes=5)

    with conn.cursor() as cur:
        cur.execute(_QUERY, (cutoff,))
        rows = cur.fetchall()

    findings = []
    for server_id, avg_cpu, avg_mem, avg_disk, avg_net in rows:
        checks = [
            ("high_cpu",     "cpu",     float(avg_cpu),  UTILIZATION_WARNING_THRESHOLD,  UTILIZATION_CRITICAL_THRESHOLD, "%"),
            ("high_memory",  "memory",  float(avg_mem),  UTILIZATION_WARNING_THRESHOLD,  UTILIZATION_CRITICAL_THRESHOLD, "%"),
            ("high_disk",    "disk",    float(avg_disk), UTILIZATION_WARNING_THRESHOLD,  UTILIZATION_CRITICAL_THRESHOLD, "%"),
            ("high_network", "network", float(avg_net),  _NETWORK_WARNING_MBPS,          _NETWORK_CRITICAL_MBPS,         " Mbps"),
        ]

        for finding_type, metric, value, warn, crit, unit in checks:
            if value >= crit:
                severity = "critical"
            elif value >= warn:
                severity = "warning"
            else:
                continue

            findings.append({
                "finding_type": finding_type,
                "severity":     severity,
                "entity_type":  "server",
                "entity_id":    server_id,
                "description":  (
                    f"High {metric} utilization: {value}{unit} average "
                    f"over the last 5 minutes (threshold: {crit}{unit})."
                ),
            })

    return findings
