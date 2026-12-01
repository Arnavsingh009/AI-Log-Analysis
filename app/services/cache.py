import os
import hashlib
import json
from typing import Optional, Dict, Any
from dotenv import load_dotenv

load_dotenv()

try:
    import redis
except ImportError:
    redis = None

# In-memory fallback dictionary
_MEMORY_CACHE: Dict[str, Dict[str, Any]] = {}
_CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "86400"))

_redis_client = None
_redis_checked = False


def _get_redis_client():
    """Lazily initialize Redis client when REDIS_URL is configured."""
    global _redis_client, _redis_checked
    if _redis_checked:
        return _redis_client

    _redis_checked = True
    redis_url = os.getenv("REDIS_URL", "").strip()
    if not redis_url or redis is None:
        return None

    try:
        client = redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
        )
        client.ping()
        _redis_client = client
    except Exception:
        _redis_client = None
    return _redis_client


def is_redis_connected() -> bool:
    """Return True if Redis is actively reachable."""
    client = _get_redis_client()
    if client is None:
        return False
    try:
        return bool(client.ping())
    except Exception:
        return False


def generate_signature(service_name: str, message: str, stack_trace: str) -> str:
    """Generate deterministic SHA-256 hash from error details."""
    norm_trace = "\n".join(line.strip() for line in (stack_trace or "").splitlines() if line.strip())
    raw = f"{service_name}:{message}:{norm_trace}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_cached_rca(signature_hash: str) -> Optional[Dict[str, Any]]:
    """Retrieve RCA payload from in-memory cache or Redis."""
    if signature_hash in _MEMORY_CACHE:
        return _MEMORY_CACHE[signature_hash]

    client = _get_redis_client()
    if client is not None:
        try:
            raw = client.get(f"rca:{signature_hash}")
            if raw:
                parsed = json.loads(raw)
                _MEMORY_CACHE[signature_hash] = parsed
                return parsed
        except Exception:
            pass
    return None


def set_cached_rca(signature_hash: str, rca_data: Dict[str, Any]) -> None:
    """Store RCA payload in memory and Redis (if available)."""
    _MEMORY_CACHE[signature_hash] = rca_data

    client = _get_redis_client()
    if client is not None:
        try:
            client.setex(f"rca:{signature_hash}", _CACHE_TTL_SECONDS, json.dumps(rca_data))
        except Exception:
            pass
