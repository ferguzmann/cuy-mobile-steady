"""Schemas de la API de telemetría (series temporales)."""
from marshmallow import Schema, fields, validate

VALID_METRICS = ["cpu_pct", "mem_pct", "throughput_mbps", "latency_ms"]


class MetricsQueryArgsSchema(Schema):
    metric = fields.Str(
        required=True,
        validate=validate.OneOf(VALID_METRICS),
        metadata={"description": "que metrica consultar: cpu_pct | mem_pct | throughput_mbps | latency_ms"},
    )
    date_from = fields.DateTime(
        required=False, data_key="from", metadata={"description": "inicio del rango, ej. 2026-07-04T00:00:00"}
    )
    date_to = fields.DateTime(
        required=False, data_key="to", metadata={"description": "fin del rango, ej. 2026-07-05T00:00:00"}
    )


class PointSchema(Schema):
    ts = fields.DateTime()
    value = fields.Float()


class MetricsResponseSchema(Schema):
    element_id = fields.Str()
    metric = fields.Str()
    points = fields.List(fields.Nested(PointSchema))
