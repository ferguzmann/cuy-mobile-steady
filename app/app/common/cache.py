"""Caché de listados con Redis (patrón cache-aside).

- get_cached(key): devuelve el valor cacheado (dict) o None.
- set_cached(key, value): guarda con TTL configurable.
- make_key(prefix, params): construye una clave determinística a partir de los filtros.
- invalidate(prefix): borra las claves de un prefijo (al escribir en el inventario).

Si Redis falla, las funciones degradan a 'sin caché' (la API sigue funcionando contra Mongo).
"""
import hashlib
import json

from app.config import Config
from app.db.redis_client import get_redis


def make_key(prefix: str, params: dict) -> str:
    raw = json.dumps(params, sort_keys=True, default=str)
    digest = hashlib.md5(raw.encode()).hexdigest()
    return f"{prefix}:{digest}"


def get_cached(key: str):
    try:
        value = get_redis().get(key)
        return json.loads(value) if value else None
    except Exception:
        return None


def set_cached(key: str, value: dict):
    try:
        get_redis().setex(key, Config.CACHE_TTL_SECONDS, json.dumps(value, default=str))
    except Exception:
        pass


def invalidate(prefix: str):
    """Borra todas las claves de caché que empiecen con `prefix`."""
    try:
        r = get_redis()
        for k in r.scan_iter(f"{prefix}:*"):
            r.delete(k)
    except Exception:
        pass
