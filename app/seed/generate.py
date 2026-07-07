"""Generador de datos sinteticos para los motores (entorno de validacion).

Modela una red Core 5G (5GC) del operador ficticio Cuy Mobile, con 14 sites en Peru
organizados en TRES NIVELES (tiers), igual que una red 5G real:

  - Tier 1 (Central DC): Lima y Arequipa. Plano de control completo (AMF, SMF, UPF, NRF,
    AUSF, UDM, PCF, NSSF) y mas hardware.
  - Tier 2 (Regional): Trujillo, Piura, Cusco. AMF y SMF regionales mas UPF; dependen del
    NRF y el AUSF de su Central DC.
  - Tier 3 (Edge): el resto. Solo UPF local; su plano de control vive en el Central DC.

Carga:
  - MongoDB : sites, network_elements (servers/switches/storage), network_functions
  - Cassandra: telemetria (4 KPIs por servidor, escrituras con QUORUM)

Redis no se precarga: su contenido es efimero y lo generan la API (cache, rate-limit) y
los equipos monitoreados (heartbeats status:nf:*, simulados a mano en la demo).

Ejecutar (desde la carpeta app/, con los contenedores arriba y el venv activado):
    python seed/generate.py
"""
import math
import os
import random
import sys
from datetime import datetime, timedelta, timezone

# Permite ejecutar el script directamente (agrega la raiz del proyecto al path)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cassandra import ConsistencyLevel  # noqa: E402
from cassandra.cluster import Cluster  # noqa: E402
from cassandra.policies import WhiteListRoundRobinPolicy  # noqa: E402

from app.config import Config  # noqa: E402
from app.db import mongo  # noqa: E402

random.seed(42)
TELEMETRY_HOURS = int(os.getenv("TELEMETRY_HOURS", "2"))
CREATED_AT = datetime(2026, 6, 1, tzinfo=timezone.utc).isoformat()

# --- Definicion de sites (14, en tres niveles) -------------------------------
# tier: 1=Central DC, 2=Regional, 3=Edge.  parent_central: Central DC del que dependen (None si es Central).
SITES = [
    # Tier 1 - Central DC (plano de control completo)
    {"_id": "LIM", "name": "Lima Central DC", "region": "Lima", "tier": 1, "parent_central": None,
     "geo": {"lat": -12.0464, "lon": -77.0428}, "racks": ["LIM-R01", "LIM-R02"]},
    {"_id": "AQP", "name": "Arequipa Central DC", "region": "Arequipa", "tier": 1, "parent_central": None,
     "geo": {"lat": -16.4090, "lon": -71.5375}, "racks": ["AQP-R01", "AQP-R02"]},
    # Tier 2 - Regional (AMF/SMF regional + UPF)
    {"_id": "TRU", "name": "Trujillo Regional", "region": "La Libertad", "tier": 2, "parent_central": "LIM",
     "geo": {"lat": -8.1159, "lon": -79.0299}, "racks": ["TRU-R01"]},
    {"_id": "PIU", "name": "Piura Regional", "region": "Piura", "tier": 2, "parent_central": "LIM",
     "geo": {"lat": -5.1945, "lon": -80.6328}, "racks": ["PIU-R01"]},
    {"_id": "CUZ", "name": "Cusco Regional", "region": "Cusco", "tier": 2, "parent_central": "AQP",
     "geo": {"lat": -13.5319, "lon": -71.9675}, "racks": ["CUZ-R01"]},
    # Tier 3 - Edge (solo UPF local)
    {"_id": "HUR", "name": "Huaraz Edge", "region": "Ancash", "tier": 3, "parent_central": "LIM",
     "geo": {"lat": -9.5278, "lon": -77.5278}, "racks": ["HUR-R01"]},
    {"_id": "PUN", "name": "Puno Edge", "region": "Puno", "tier": 3, "parent_central": "AQP",
     "geo": {"lat": -15.8402, "lon": -70.0219}, "racks": ["PUN-R01"]},
    {"_id": "PEM", "name": "Puerto Maldonado Edge", "region": "Madre de Dios", "tier": 3, "parent_central": "AQP",
     "geo": {"lat": -12.5933, "lon": -69.1891}, "racks": ["PEM-R01"]},
    {"_id": "TAC", "name": "Tacna Edge", "region": "Tacna", "tier": 3, "parent_central": "AQP",
     "geo": {"lat": -18.0066, "lon": -70.2463}, "racks": ["TAC-R01"]},
    {"_id": "CPP", "name": "Cerro de Pasco Edge", "region": "Pasco", "tier": 3, "parent_central": "LIM",
     "geo": {"lat": -10.6828, "lon": -76.2561}, "racks": ["CPP-R01"]},
    {"_id": "HUA", "name": "Huanuco Edge", "region": "Huanuco", "tier": 3, "parent_central": "LIM",
     "geo": {"lat": -9.9306, "lon": -76.2422}, "racks": ["HUA-R01"]},
    {"_id": "AYA", "name": "Ayacucho Edge", "region": "Ayacucho", "tier": 3, "parent_central": "LIM",
     "geo": {"lat": -13.1588, "lon": -74.2232}, "racks": ["AYA-R01"]},
    {"_id": "PCL", "name": "Pucallpa Edge", "region": "Ucayali", "tier": 3, "parent_central": "LIM",
     "geo": {"lat": -8.3791, "lon": -74.5539}, "racks": ["PCL-R01"]},
    {"_id": "IQT", "name": "Iquitos Edge", "region": "Loreto", "tier": 3, "parent_central": "LIM",
     "geo": {"lat": -3.7491, "lon": -73.2538}, "racks": ["IQT-R01"]},
]

# NFs por tier: (tipo, cantidad).  Solo nombres estandar 3GPP (libro de Rommer).
NF_PLAN_BY_TIER = {
    1: [("AMF", 2), ("SMF", 2), ("UPF", 2), ("NRF", 1),
        ("AUSF", 1), ("UDM", 1), ("PCF", 1), ("NSSF", 1)],
    2: [("AMF", 1), ("SMF", 1), ("UPF", 1)],
    3: [("UPF", 1)],
}

# Hardware por tier: (servidores, switches, storage).
HW_BY_TIER = {
    1: {"servers": 4, "switches": 2, "storage": 1},
    2: {"servers": 2, "switches": 1, "storage": 1},
    3: {"servers": 1, "switches": 1, "storage": 0},
}


def _site_index(site_id):
    """Indice del site en la lista (para construir IPs deterministas)."""
    return next(i for i, s in enumerate(SITES) if s["_id"] == site_id)


def _parent_central(site_id):
    return next(s["parent_central"] for s in SITES if s["_id"] == site_id)


def _nfs_in_site(nfs, site_id, nf_type):
    return sorted(n["_id"] for n in nfs if n["location"]["site"] == site_id and n["nf_type"] == nf_type)


def build_inventory():
    """Devuelve (sites, elements, nfs) como listas de documentos."""
    elements, nfs = [], []

    for site in SITES:
        s = site["_id"]
        region, tier, racks = site["region"], site["tier"], site["racks"]
        oct3 = 10 + _site_index(s)            # tercer octeto de IP, unico por site
        hw = HW_BY_TIER[tier]

        # Switches (leaf)
        switches = []
        for i in range(1, hw["switches"] + 1):
            sw_id = f"{s}-SW-{i:02d}"
            switches.append(sw_id)
            elements.append({
                "_id": sw_id, "kind": "switch", "name": f"leaf-sw-{s.lower()}-{i:02d}",
                "status": {"enabled": True, "maintenance_mode": False},
                "location": {"site": s, "region": region, "tier": tier, "rack": racks[(i - 1) % len(racks)]},
                "switch_info": {"role": "leaf", "ports": 48, "uplink_to": f"{s}-SPINE-01"},
                "network": {"mgmt_ip": f"10.250.{oct3}.{i}"},
                "created_at": CREATED_AT,
            })

        # Storage (los edge no llevan)
        for i in range(1, hw["storage"] + 1):
            elements.append({
                "_id": f"{s}-STG-{i:02d}", "kind": "storage", "name": f"storage-{s.lower()}-{i:02d}",
                "status": {"enabled": True, "maintenance_mode": False},
                "location": {"site": s, "region": region, "tier": tier, "rack": racks[0]},
                "storage_info": {"capacity_tb": 200, "type": "NVMe"},
                "network": {"mgmt_ip": f"10.250.{oct3}.{200 + i}"},
                "created_at": CREATED_AT,
            })

        # Servers
        servers = []
        for i in range(1, hw["servers"] + 1):
            srv_id = f"{s}-SRV-{i:02d}"
            servers.append(srv_id)
            elements.append({
                "_id": srv_id, "kind": "compute_server", "name": f"compute-{s.lower()}-{i:02d}",
                "status": {"enabled": True, "maintenance_mode": False},
                "location": {"site": s, "region": region, "tier": tier, "rack": racks[(i - 1) % len(racks)]},
                "hardware": {"cpu_cores": 64, "ram_gb": 512, "role": "compute"},
                "network": {
                    "mgmt_ip": f"10.250.{oct3}.{10 + i}",
                    "connected_switch": switches[(i - 1) % len(switches)],
                },
                "hosts_nf": [],
                "created_at": CREATED_AT,
            })

        # Network Functions (segun el tier)
        nf_counter = 0
        for nf_type, count in NF_PLAN_BY_TIER[tier]:
            for j in range(1, count + 1):
                nf_id = f"{s}-{nf_type}-{j:02d}"
                host = servers[nf_counter % len(servers)]
                nf_counter += 1
                doc = {
                    "_id": nf_id, "kind": "network_function", "nf_type": nf_type,
                    "name": f"{nf_type.lower()}-{s.lower()}-{j:02d}",
                    "status": {"enabled": True, "maintenance_mode": False, "admin_state": "UNLOCKED"},
                    "location": {"site": s, "region": region, "tier": tier},
                    "software": {"version": "1.0.0", "vendor_neutral": True},
                    "hosted_on": host,
                    "created_at": CREATED_AT,
                }
                if nf_type == "AMF":
                    doc["plmn"] = {"mcc": "716", "mnc": "06"}   # MCC 716 = Peru
                    doc["endpoints"] = {"sbi_ip": f"10.20.{oct3}.{j}",
                                        "reference_interfaces": ["N1", "N2", "N11", "N12"]}
                    doc["capacity"] = {"max_throughput_mbps": 20000}
                elif nf_type == "UPF":
                    doc["endpoints"] = {"n3_ip": f"10.20.{oct3}.{30 + j}", "n4_ip": f"10.20.{oct3}.{40 + j}",
                                        "reference_interfaces": ["N3", "N4", "N6", "N9"]}
                    doc["capacity"] = {"max_throughput_mbps": 100000, "max_sessions": 2000000}
                else:
                    doc["endpoints"] = {"sbi_ip": f"10.20.{oct3}.{100 + j}",
                                        "reference_interfaces": ["SBI"]}
                nfs.append(doc)

    # --- Registro en NRF (puede ser cruzado entre sites) ---------------------
    # Tier 1: cada NF (salvo el propio NRF) se registra en el NRF de su site.
    # Tier 2/3: las NF se registran en el NRF del Central DC padre.
    nrf_by_site = {site["_id"]: f"{site['_id']}-NRF-01" for site in SITES if site["tier"] == 1}
    for nf in nfs:
        site_id = nf["location"]["site"]
        tier = nf["location"]["tier"]
        if nf["nf_type"] == "NRF":
            continue
        target_nrf = nrf_by_site[site_id] if tier == 1 else nrf_by_site[_parent_central(site_id)]
        nf["nrf_registration"] = {"registered_in": target_nrf}

    # registrar hosts_nf en los servidores
    host_map = {}
    for nf in nfs:
        host_map.setdefault(nf["hosted_on"], []).append(nf["_id"])
    for e in elements:
        if e["_id"] in host_map:
            e["hosts_nf"] = host_map[e["_id"]]

    return SITES, elements, nfs


# --- MongoDB -----------------------------------------------------------------
def load_mongo(sites, elements, nfs):
    db = mongo.get_db()
    db["sites"].delete_many({})
    db["network_elements"].delete_many({})
    db["network_functions"].delete_many({})
    db["sites"].insert_many(sites)
    if elements:
        db["network_elements"].insert_many(elements)
    if nfs:
        db["network_functions"].insert_many(nfs)
    mongo.ensure_indexes()
    print(f"[Mongo] sites={len(sites)} elements={len(elements)} nfs={len(nfs)} (+ indices, w=majority)")


# --- Cassandra ---------------------------------------------------------------
def load_cassandra(elements):
    contact = Config.CASSANDRA_HOSTS[0]
    cluster = Cluster([contact], port=Config.CASSANDRA_PORT,
                      load_balancing_policy=WhiteListRoundRobinPolicy([contact]))
    session = cluster.connect()
    # Keyspace del anillo: NetworkTopologyStrategy con RF=3 (materializa el lado AP).
    session.execute(
        "CREATE KEYSPACE IF NOT EXISTS %s WITH replication = "
        "{'class':'NetworkTopologyStrategy','%s':%d}"
        % (Config.CASSANDRA_KEYSPACE, Config.CASSANDRA_DC, Config.CASSANDRA_REPLICATION_FACTOR)
    )
    session.set_keyspace(Config.CASSANDRA_KEYSPACE)
    session.execute("""
        CREATE TABLE IF NOT EXISTS metrics_by_element (
          element_id text, metric_name text, bucket_date date, ts timestamp, value double,
          PRIMARY KEY ((element_id, metric_name, bucket_date), ts)
        ) WITH CLUSTERING ORDER BY (ts DESC)
          AND compaction = {'class':'TimeWindowCompactionStrategy',
                            'compaction_window_size':1, 'compaction_window_unit':'DAYS'}
          AND default_time_to_live = 2592000
    """)
    session.execute("""
        CREATE TABLE IF NOT EXISTS latest_metrics (
          element_id text, metric_name text, ts timestamp, value double,
          PRIMARY KEY (element_id, metric_name)
        )
    """)

    ins = session.prepare(
        "INSERT INTO metrics_by_element (element_id, metric_name, bucket_date, ts, value) "
        "VALUES (?,?,?,?,?)"
    )
    ins_latest = session.prepare(
        "INSERT INTO latest_metrics (element_id, metric_name, ts, value) VALUES (?,?,?,?)"
    )
    # Escritura con QUORUM (lado AP tunable: confirma con 2 de 3 nodos del anillo).
    ins.consistency_level = ConsistencyLevel.QUORUM
    ins_latest.consistency_level = ConsistencyLevel.QUORUM

    metrics = {  # (baseline, amplitud, ruido)
        "cpu_pct": (45, 25, 8),
        "mem_pct": (60, 15, 5),
        "throughput_mbps": (4000, 3000, 500),
        "latency_ms": (12, 6, 3),
    }
    servers = [e["_id"] for e in elements if e["kind"] == "compute_server"]
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    points = TELEMETRY_HOURS * 60

    count = 0
    for srv in servers:
        for metric, (base, amp, noise) in metrics.items():
            last_val = None
            for k in range(points):
                ts = now - timedelta(minutes=(points - k))
                val = base + amp * math.sin(k / 30.0) + random.uniform(-noise, noise)
                val = max(0.0, round(val, 2))
                session.execute(ins, (srv, metric, ts.date(), ts, val))
                last_val = (ts, val)
                count += 1
            if last_val:
                session.execute(ins_latest, (srv, metric, last_val[0], last_val[1]))
    cluster.shutdown()
    print(f"[Cassandra] telemetria: {count} puntos ({len(servers)} servers x 4 KPIs x {points} min, QUORUM)")


def main():
    sites, elements, nfs = build_inventory()
    load_mongo(sites, elements, nfs)
    load_cassandra(elements)
    print("\nSeed completo. API en http://localhost:5000/api/v1")


if __name__ == "__main__":
    main()
