"""Configuración central de la aplicación, leída de variables de entorno (.env)."""
import os
from dotenv import load_dotenv

load_dotenv()  # carga .env si existe


class Config:
    # --- MongoDB (inventario, fuente de verdad) ---
    # Replica set rs0 de 3 nodos. La app y el seed corren en el host y se conectan al
    # unico nodo expuesto (mongo1, en localhost:27017). Usamos directConnection=true para
    # NO disparar el descubrimiento de topologia (que devolveria nombres internos de Docker
    # inalcanzables desde el host); el write concern majority se aplica del lado servidor
    # sobre el replica set. Ver docker-compose.yml y la seccion de despliegue del informe.
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/?directConnection=true")
    MONGO_DB = os.getenv("MONGO_DB", "core5g_inventory")
    # Write concern del lado CP: la escritura solo confirma cuando la mayoria del replica
    # set la reconocio (2 de 3 nodos). Materializa la consistencia de la fuente de verdad.
    MONGO_WRITE_CONCERN = os.getenv("MONGO_WRITE_CONCERN", "majority")

    # --- Redis (caché, rate-limiting, estado en caliente) ---
    REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

    # --- Cassandra (telemetría) ---
    CASSANDRA_HOSTS = os.getenv("CASSANDRA_HOSTS", "localhost").split(",")
    CASSANDRA_PORT = int(os.getenv("CASSANDRA_PORT", "9042"))
    CASSANDRA_KEYSPACE = os.getenv("CASSANDRA_KEYSPACE", "core5g_metrics")
    # Anillo de 3 nodos con RF=3. La consistencia QUORUM (2 de 3) materializa el lado AP
    # tunable: las operaciones siguen aunque caiga 1 nodo. El datacenter logico debe
    # coincidir con CASSANDRA_DC del docker-compose.
    CASSANDRA_DC = os.getenv("CASSANDRA_DC", "datacenter1")
    CASSANDRA_REPLICATION_FACTOR = int(os.getenv("CASSANDRA_REPLICATION_FACTOR", "3"))

    # --- Parámetros de comportamiento ---
    RATELIMIT_MAX = int(os.getenv("RATELIMIT_MAX", "100"))
    RATELIMIT_WINDOW_SECONDS = int(os.getenv("RATELIMIT_WINDOW_SECONDS", "60"))
    CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "30"))

    # --- OpenAPI / Swagger (flask-smorest) ---
    API_TITLE = "cuy mobile - inventario y monitoreo de la red"
    API_VERSION = "v1"
    OPENAPI_VERSION = "3.0.3"
    OPENAPI_URL_PREFIX = "/"
    OPENAPI_SWAGGER_UI_PATH = "/swagger-ui"
    OPENAPI_SWAGGER_UI_URL = "https://cdn.jsdelivr.net/npm/swagger-ui-dist/"
    OPENAPI_JSON_PATH = "openapi.json"
