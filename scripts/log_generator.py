import os
import requests
import time
import random

API_URL = os.getenv("API_URL", "https://ai-log-analysis-9eld.onrender.com/api/v1/logs")

SERVICES = ["payment-service", "auth-service", "order-service", "inventory-service"]
LOG_LEVELS = ["INFO", "INFO", "WARNING", "ERROR", "ERROR", "CRITICAL"]

ERROR_SCENARIOS = [
    # CRITICAL-tier scenarios
    {
        "level": "CRITICAL",
        "service": "order-service",
        "message": "OperationalError: PostgreSQL connection pool exhausted (active=50/50)",
        "stack_trace": "Traceback (most recent call last):\n  File 'db.py', line 108, in get_conn\nsqlalchemy.exc.TimeoutError: QueuePool limit reached; primary DB unavailable",
    },
    {
        "level": "CRITICAL",
        "service": "payment-service",
        "message": "MemoryError: Checkout worker exceeded 2GB limit and crashed",
        "stack_trace": "Traceback (most recent call last):\n  File 'ledger.py', line 214, in reconcile_batch\nMemoryError: Unable to allocate 512 MiB for batch buffer",
    },
    # HIGH-tier scenarios
    {
        "level": "ERROR",
        "service": "payment-service",
        "message": "ConnectionTimeout: Failed to reach https://api.stripe.com",
        "stack_trace": "Traceback (most recent call last):\n  File 'payment.py', line 42, in charge\nTimeoutError: Stripe API unreachable after 3000ms",
    },
    {
        "level": "ERROR",
        "service": "auth-service",
        "message": "KeyError: 'jwt_token' missing in request header",
        "stack_trace": "Traceback (most recent call last):\n  File 'auth_middleware.py', line 15, in verify\nKeyError: 'jwt_token'",
    },
    # MEDIUM-tier scenarios
    {
        "level": "ERROR",
        "service": "inventory-service",
        "message": "RateLimitError: Warehouse sync returned HTTP 429 Too Many Requests (retry succeeded)",
        "stack_trace": "Traceback (most recent call last):\n  File 'warehouse_sync.py', line 77, in push_stock\nRateLimitError: Retry-After 2s; non-blocking degraded sync",
    },
    {
        "level": "ERROR",
        "service": "order-service",
        "message": "CacheLatencyError: Redis read timed out after 450ms; served stale fallback",
        "stack_trace": "Traceback (most recent call last):\n  File 'catalog_cache.py', line 39, in fetch_item\nTimeoutError: Redis socket read timeout; DB fallback succeeded",
    },
    # LOW-tier scenarios
    {
        "level": "ERROR",
        "service": "order-service",
        "message": "ValidationError: Optional field 'promo_code' contained unsupported characters",
        "stack_trace": "Traceback (most recent call last):\n  File 'validators.py', line 19, in parse_coupon\nValueError: Malformed optional promo_code ignored for guest checkout",
    },
    {
        "level": "ERROR",
        "service": "auth-service",
        "message": "DeprecationError: Legacy /v1/session/ping called by outdated client build",
        "stack_trace": "Traceback (most recent call last):\n  File 'routes_v1.py', line 12, in legacy_ping\nDeprecationWarning: Client v1.4 should upgrade to /v2/health",
    },
]


def generate_log():
    level = random.choice(LOG_LEVELS)

    if level in ("ERROR", "CRITICAL"):
        scenario = random.choice(ERROR_SCENARIOS)
        service = scenario["service"]
        final_level = scenario["level"]
        message = scenario["message"]
        stack_trace = scenario["stack_trace"]
    else:
        service = random.choice(SERVICES)
        final_level = level
        message = f"Operation completed with status {level}"
        stack_trace = None

    payload = {
        "service_name": service,
        "level": final_level,
        "message": message,
        "stack_trace": stack_trace,
    }

    try:
        res = requests.post(API_URL, json=payload, timeout=5)
        print(f"[{res.status_code}] Sent {final_level} log from {service}: {message[:55]}")
    except Exception as e:
        print("API offline:", e)


if __name__ == "__main__":
    print(f"🚀 Simulating microservice log emissions to {API_URL}... (Ctrl+C to stop)")
    while True:
        generate_log()
        time.sleep(2)
