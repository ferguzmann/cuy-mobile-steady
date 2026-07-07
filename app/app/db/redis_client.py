"""Cliente Redis (singleton perezoso).

Redis cumple tres roles: caché de listados (cache-aside), rate-limiting de la API,
y estado en caliente (heartbeats). Lado AP/efímero del CAP: si no está disponible,
el sistema degrada leyendo de MongoDB.
"""
import redis
from app.config import Config

_client = None


def get_redis():
    global _client
    if _client is None:
        _client = redis.Redis(
            host=Config.REDIS_HOST,
            port=Config.REDIS_PORT,
            decode_responses=True,  # devuelve str en vez de bytes
        )
    return _client
