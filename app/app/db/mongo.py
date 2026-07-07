"""Cliente MongoDB (singleton perezoso).

MongoDB es la FUENTE DE VERDAD del inventario (lado CP del CAP). En este entorno de
validacion corre como un replica set rs0 de 3 nodos (ver docker-compose.yml). El cliente
se conecta al unico nodo expuesto (mongo1) con directConnection=true y aplica write concern
'majority': cada escritura solo confirma cuando la mayoria del replica set la reconocio.
Asi materializamos el diseno CP descrito en el informe, no solo en el papel.
"""
from pymongo import MongoClient
from app.config import Config

_client = None


def get_client():
    global _client
    if _client is None:
        # w='majority' a nivel de cliente: toda escritura espera el ack de la mayoria.
        _client = MongoClient(Config.MONGO_URI, w=Config.MONGO_WRITE_CONCERN)
    return _client


def get_db():
    return get_client()[Config.MONGO_DB]


def network_functions():
    return get_db()["network_functions"]


def network_elements():
    return get_db()["network_elements"]


def sites():
    return get_db()["sites"]


def ensure_indexes():
    """Crea los índices descritos en la sección f del informe."""
    nf = network_functions()
    nf.create_index("nf_type")
    nf.create_index([("location.site", 1), ("nf_type", 1)])
    nf.create_index("status.enabled")
    nf.create_index("hosted_on")

    ne = network_elements()
    ne.create_index([("kind", 1), ("location.site", 1)])
    ne.create_index("network.connected_switch")
