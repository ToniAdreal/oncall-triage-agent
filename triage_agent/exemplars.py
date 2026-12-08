"""Severity exemplars shared by both backends."""

SERVICE_WEIGHT = 0.5

# Two exemplars per severity level; short, realistic incident blurbs.
SEVERITY_EXEMPLARS: list[dict] = [
    {
        "id": "sev1-login-outage",
        "severity": "SEV1",
        "text": "Login success rate collapsed after a deploy; token validation "
        "errors everywhere and all users are being signed out.",
    },
    {
        "id": "sev1-checkout-down",
        "severity": "SEV1",
        "text": "Checkout is failing for every customer; payment authorisation "
        "errors on all orders and revenue has stopped.",
    },
    {
        "id": "sev2-cache-pressure",
        "severity": "SEV2",
        "text": "The production cache is at 98 percent of maxmemory and evicting "
        "live keys; cache hit ratio is collapsing and database load is rising.",
    },
    {
        "id": "sev2-queue-delay",
        "severity": "SEV2",
        "text": "Queue depth is growing steadily and background jobs are delayed "
        "by minutes, but the site is still serving traffic.",
    },
    {
        "id": "sev3-stale-reads",
        "severity": "SEV3",
        "text": "Customers see yesterday's stock levels; the read replica is a "
        "few minutes behind while writes succeed normally.",
    },
    {
        "id": "sev3-index-lag",
        "severity": "SEV3",
        "text": "Search results are stale for some queries; the index is lagging "
        "behind writes by a few minutes.",
    },
    {
        "id": "sev4-doc-typo",
        "severity": "SEV4",
        "text": "A typo in the help-centre documentation; no functional impact.",
    },
    {
        "id": "sev4-cosmetic",
        "severity": "SEV4",
        "text": "The footer logo looks slightly off-centre on one marketing page; "
        "cosmetic only.",
    },
]
