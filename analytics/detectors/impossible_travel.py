# analytics/detectors/impossible_travel.py
"""
Detects impossible travel — two successful logins for the same user from
geographically different regions within a time gap too short to physically
travel between them.

The simulation stores region and city on every login event.  When the anomaly
injector creates a suspicious login from e.g. "Shanghai, China" for a user whose
primary IP is in "California, US", the two consecutive logins are separated by
only seconds — physically impossible travel.

Detection window: the last 2 sim-hours (wide enough to catch pairs where the
legitimate login happened before the latest analytics pass).

A pair is flagged when:
  - Both logins are successful
  - The two events come from different geographic regions
  - The time gap between them is less than 30 sim-minutes
  - The IPs are different (rules out a NAT re-assignment for the same device)

Severity by gap size (shorter = more obviously impossible):
  critical   gap < 5 minutes
  high       gap < 15 minutes
  medium     gap < 30 minutes
"""
from datetime import timedelta

# Use a window function to pair each login with the preceding one for the
# same user, then filter to pairs that differ by region within 30 minutes.
_QUERY = """
    WITH ordered_logins AS (
        SELECT
            user_id,
            time,
            ip_address,
            region,
            city,
            LAG(time)       OVER (PARTITION BY user_id ORDER BY time) AS prev_time,
            LAG(region)     OVER (PARTITION BY user_id ORDER BY time) AS prev_region,
            LAG(city)       OVER (PARTITION BY user_id ORDER BY time) AS prev_city,
            LAG(ip_address) OVER (PARTITION BY user_id ORDER BY time) AS prev_ip
        FROM login_events
        WHERE success = TRUE
          AND time    > %s
    )
    SELECT
        user_id,
        time,
        ip_address,
        region,
        city,
        prev_time,
        prev_region,
        prev_city,
        EXTRACT(EPOCH FROM (time - prev_time)) / 60.0 AS gap_minutes
    FROM ordered_logins
    WHERE prev_time   IS NOT NULL
      AND region      != prev_region
      AND ip_address  != prev_ip
      AND time         > %s
      AND EXTRACT(EPOCH FROM (time - prev_time)) / 60.0 < 30
    ORDER BY gap_minutes ASC
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Returns one finding per impossible-travel login pair observed in the
    last 1 sim-hour.  The 2-hour history window ensures we find the
    preceding login even if it fell before the 1-hour detection window.
    """
    history_cutoff   = sim_now - timedelta(hours=2)
    detection_cutoff = sim_now - timedelta(hours=1)

    with conn.cursor() as cur:
        cur.execute(_QUERY, (history_cutoff, detection_cutoff))
        rows = cur.fetchall()

    findings = []
    for (user_id, time, ip, region, city,
         prev_time, prev_region, prev_city, gap_minutes) in rows:

        gap_minutes = float(gap_minutes)

        if gap_minutes < 5:
            severity = "critical"
        elif gap_minutes < 15:
            severity = "high"
        else:
            severity = "medium"

        from_loc = f"{prev_city}, {prev_region}" if prev_city else prev_region
        to_loc   = f"{city}, {region}"           if city       else region

        findings.append({
            "finding_type": "impossible_travel",
            "severity":     severity,
            "entity_type":  "user",
            "entity_id":    user_id,
            "description":  (
                f"Impossible travel detected: login from {from_loc} then "
                f"{to_loc} only {gap_minutes:.1f} minute(s) later "
                f"({ip}). Physically impossible — likely credential theft or "
                f"account sharing."
            ),
        })

    return findings
