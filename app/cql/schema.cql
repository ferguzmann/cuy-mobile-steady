-- Esquema de Cassandra (telemetría / series temporales) - keyspace core5g_metrics.
-- Se aplica automáticamente desde seed/generate.py, pero queda aquí como DDL de referencia.

-- Anillo de 3 nodos (datacenter logico "datacenter1") con factor de replicacion 3.
-- Con RF=3 y consistencia QUORUM (2 de 3) en el cliente, el lado AP queda materializado:
-- las lecturas y escrituras siguen funcionando aunque caiga 1 nodo del anillo.
CREATE KEYSPACE IF NOT EXISTS core5g_metrics
  WITH replication = { 'class': 'NetworkTopologyStrategy', 'datacenter1': 3 };

USE core5g_metrics;

-- Q1: series temporales. Particion por (elemento, metrica, dia): un bucket por dia.
CREATE TABLE IF NOT EXISTS metrics_by_element (
  element_id   text,
  metric_name  text,        -- cpu_pct | mem_pct | throughput_mbps | latency_ms
  bucket_date  date,
  ts           timestamp,
  value        double,
  PRIMARY KEY ((element_id, metric_name, bucket_date), ts)
) WITH CLUSTERING ORDER BY (ts DESC)
  AND compaction = {
        'class': 'TimeWindowCompactionStrategy',
        'compaction_window_size': 1,
        'compaction_window_unit': 'DAYS' }
  AND default_time_to_live = 2592000;   -- retención 30 días

-- Q2: último valor por elemento+métrica (lectura caliente).
CREATE TABLE IF NOT EXISTS latest_metrics (
  element_id   text,
  metric_name  text,
  ts           timestamp,
  value        double,
  PRIMARY KEY (element_id, metric_name)
);
