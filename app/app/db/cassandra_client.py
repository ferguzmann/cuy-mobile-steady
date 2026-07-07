"""Cliente Cassandra (singleton perezoso).

Cassandra almacena la telemetria (series temporales). Lado AP del CAP: optimizada para
escrituras masivas y consultas por rango de tiempo (modelo query-driven).

En este entorno de validacion corre como un anillo de 3 nodos con RF=3 (ver docker-compose).
La app y el seed corren en el host y solo alcanzan al nodo de contacto expuesto (cassandra1),
por eso usamos WhiteListRoundRobinPolicy: el cliente habla solo con ese nodo, que actua de
coordinador y reenvia internamente al resto del anillo segun el nivel de consistencia.

Nivel de consistencia por defecto: QUORUM (2 de 3 nodos). Materializa el lado AP tunable:
las operaciones siguen funcionando aunque caiga 1 nodo del anillo.
"""
from cassandra import ConsistencyLevel
from cassandra.cluster import Cluster
from cassandra.policies import WhiteListRoundRobinPolicy
from cassandra.query import SimpleStatement
from app.config import Config

_session = None


def get_session():
    global _session
    if _session is None:
        # Solo contactamos al nodo expuesto; el coordinador se encarga del resto del anillo.
        contact_point = Config.CASSANDRA_HOSTS[0]
        cluster = Cluster(
            [contact_point],
            port=Config.CASSANDRA_PORT,
            load_balancing_policy=WhiteListRoundRobinPolicy([contact_point]),
        )
        session = cluster.connect()
        session.set_keyspace(Config.CASSANDRA_KEYSPACE)
        # Nivel de consistencia por defecto para todas las queries de esta sesion.
        session.default_consistency_level = ConsistencyLevel.QUORUM
        _session = session
    return _session


def quorum_statement(query: str) -> SimpleStatement:
    """Crea un SimpleStatement con consistencia QUORUM explicita.

    Lo usamos en las lecturas de telemetria para dejar la intencion visible: el lado AP del
    diseno se materializa exigiendo el acuerdo de la mayoria del anillo (2 de 3 nodos).
    """
    return SimpleStatement(query, consistency_level=ConsistencyLevel.QUORUM)
