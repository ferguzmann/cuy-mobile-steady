"""API 2 - Telemetría / series temporales (Cassandra).

GET /api/v1/elements/<id>/metrics?metric=cpu_pct&from=...&to=...
Demuestra: modelo columnar query-driven, partición por (elemento, métrica, día),
clustering por tiempo. (+ Redis rate-limiting)
"""
from datetime import datetime, timedelta, timezone

from cassandra.query import ValueSequence
from flask.views import MethodView
from flask_smorest import Blueprint, abort

from app.common.ratelimit import rate_limited
from app.db import mongo
from app.db.cassandra_client import get_session, quorum_statement
from app.schemas.metrics import MetricsQueryArgsSchema, MetricsResponseSchema

blp = Blueprint(
    "metrics", "metrics", url_prefix="/api/v1/elements",
    description="metricas de los elementos a lo largo del tiempo.",
)

_QUERY = (
    "SELECT ts, value FROM metrics_by_element "
    "WHERE element_id=%s AND metric_name=%s AND bucket_date IN %s "
    "AND ts >= %s AND ts <= %s"
)


def _day_buckets(dt_from: datetime, dt_to: datetime):
    """Fechas (cubos de partición) cubiertas por el rango, listas para un `IN`.

    Debe ser un ValueSequence: el driver lo codifica como `(v1, v2, ...)` (válido para
    `IN`), mientras que una lista o tupla se codifica como `[...]` (inválido para IN).
    """
    days, d = [], dt_from.date()
    while d <= dt_to.date():
        days.append(d)
        d += timedelta(days=1)
    return ValueSequence(days)


@blp.route("/<string:element_id>/metrics")
class Metrics(MethodView):

    @rate_limited
    @blp.arguments(MetricsQueryArgsSchema, location="query")
    @blp.response(200, MetricsResponseSchema)
    def get(self, args, element_id):
        """valores de una metrica de un elemento en un rango de fechas."""
        # 404 si el elemento no existe en el inventario (fuente de verdad en Mongo).
        exists = (mongo.network_elements().count_documents({"_id": element_id}, limit=1)
                  or mongo.network_functions().count_documents({"_id": element_id}, limit=1))
        if not exists:
            abort(404, message=f"No existe el elemento '{element_id}' en el inventario.")

        now = datetime.now(timezone.utc)
        dt_to = args.get("date_to") or now
        dt_from = args.get("date_from") or (dt_to - timedelta(days=1))

        session = get_session()
        # Consistencia QUORUM explicita (lado AP tunable del anillo de 3 nodos).
        rows = session.execute(
            quorum_statement(_QUERY),
            (element_id, args["metric"], _day_buckets(dt_from, dt_to), dt_from, dt_to),
        )
        points = [{"ts": r.ts, "value": r.value} for r in rows]
        points.sort(key=lambda p: p["ts"])  # de la consulta vienen DESC; ordenamos ascendente

        return {"element_id": element_id, "metric": args["metric"], "points": points}
