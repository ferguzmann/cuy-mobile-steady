"""Rate-limiting con Redis (ventana fija) - patrón visto en el taller de la Unidad 2.

Implementa INCR + EXPIRE sobre una clave por cliente y ventana de tiempo:
    ratelimit:{apiKey}:{window}
Si Redis no está disponible, se permite la petición (fail-open) para no tumbar la API.
"""
import time
from functools import wraps

from flask import request
from flask_smorest import abort

from app.config import Config
from app.db.redis_client import get_redis


def rate_limited(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        # Identificamos al cliente por API key (cabecera) o, en su defecto, por IP.
        api_key = request.headers.get("X-API-Key", request.remote_addr or "anon")
        window = int(time.time()) // Config.RATELIMIT_WINDOW_SECONDS
        key = f"ratelimit:{api_key}:{window}"
        current = None
        try:
            r = get_redis()
            current = r.incr(key)
            if current == 1:
                r.expire(key, Config.RATELIMIT_WINDOW_SECONDS)
        except Exception:
            # fail-open: si Redis falla, no bloqueamos el servicio
            pass
        # el abort va FUERA del try: es una excepción HTTP y el except la silenciaría
        if current is not None and current > Config.RATELIMIT_MAX:
            abort(429, message="Rate limit excedido. Intente más tarde.")
        return fn(*args, **kwargs)

    return wrapper
