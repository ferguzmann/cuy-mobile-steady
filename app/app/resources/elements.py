"""API 1 - Listado de inventario (MongoDB + Redis).

GET /api/v1/elements: lista paginada y filtrable del inventario.
Demuestra: documentos (Mongo) + clave-valor (Redis: caché cache-aside + rate-limiting).
"""
from datetime import datetime, timezone

from flask.views import MethodView
from flask_smorest import Blueprint

from app.common.cache import get_cached, invalidate, make_key, set_cached
from app.common.pagination import paginate, skip_for
from app.common.ratelimit import rate_limited
from app.db import mongo
from app.schemas.elements import (
    ElementCreateResponseSchema,
    ElementCreateSchema,
    ElementListResponseSchema,
    ElementQueryArgsSchema,
)

blp = Blueprint(
    "elements", "elements", url_prefix="/api/v1/elements",
    description="inventario de los elementos de la red (servidores, switches, storage y funciones de red).",
)


def _mongo_filter(args: dict) -> dict:
    """Construye el filtro de MongoDB a partir de los parámetros comunes."""
    f = {}
    if args.get("site"):
        f["location.site"] = args["site"]
    if args.get("region"):
        f["location.region"] = args["region"]
    if args.get("status"):
        f["status.enabled"] = args["status"] == "enabled"
    return f


def _query_inventory(args: dict):
    """Decide qué colección(es) consultar y devuelve (items, total)."""
    base = _mongo_filter(args)
    page, page_size = args["page"], args["page_size"]
    skip = skip_for(page, page_size)

    kind = args.get("kind")
    nf_type = args.get("nf_type")

    # Caso 1: NFs (si piden nf_type o kind=network_function)
    if nf_type or kind == "network_function":
        flt = dict(base)
        if nf_type:
            flt["nf_type"] = nf_type
        col = mongo.network_functions()
        total = col.count_documents(flt)
        items = list(col.find(flt).sort("_id", 1).skip(skip).limit(page_size))
        return items, total

    # Caso 2: hardware específico (compute_server | switch | storage)
    if kind in ("compute_server", "switch", "storage"):
        flt = dict(base, kind=kind)
        col = mongo.network_elements()
        total = col.count_documents(flt)
        items = list(col.find(flt).sort("_id", 1).skip(skip).limit(page_size))
        return items, total

    # Caso 3: sin filtro de tipo, se une hardware y NFs (escala de validacion)
    elems = list(mongo.network_elements().find(base))
    nfs = list(mongo.network_functions().find(base))
    combined = sorted(elems + nfs, key=lambda d: d["_id"])
    total = len(combined)
    items = combined[skip: skip + page_size]
    return items, total


@blp.route("")
class Elements(MethodView):

    @rate_limited
    @blp.arguments(ElementQueryArgsSchema, location="query")
    @blp.response(200, ElementListResponseSchema)
    def get(self, args):
        """lista los elementos del inventario, con filtros y paginacion."""
        # 1) Cache-aside: intentar servir desde Redis
        cache_key = make_key("cache:elements", args)
        cached = get_cached(cache_key)
        if cached is not None:
            cached["cached"] = True
            return cached

        # 2) Miss: consultar MongoDB
        items, total = _query_inventory(args)
        result = {
            "data": items,
            **paginate(None, args["page"], args["page_size"], total),
            "cached": False,
        }

        # 3) Guardar en caché con TTL y responder
        set_cached(cache_key, result)
        return result

    @rate_limited
    @blp.arguments(ElementCreateSchema)
    @blp.response(201, ElementCreateResponseSchema)
    def post(self, body):
        """crea un elemento del inventario (si el id ya existe, lo actualiza sin duplicar)."""
        element_id = body["id"]
        is_nf = body["kind"] == "network_function"

        doc = {
            "_id": element_id,
            "kind": body["kind"],
            "name": body["name"],
            "location": {"site": body["site"], "region": body["region"]},
            "status": {"enabled": True, "maintenance_mode": False},
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if is_nf:
            doc["nf_type"] = body.get("nf_type")
            if body.get("hosted_on"):
                doc["hosted_on"] = body["hosted_on"]

        # 1) MongoDB: upsert idempotente. El cliente ya escribe con w='majority' (lado CP).
        collection = mongo.network_functions() if is_nf else mongo.network_elements()
        result = collection.replace_one({"_id": element_id}, doc, upsert=True)
        created = result.upserted_id is not None

        # 2) Redis: invalidar la cache de listados (los datos cambiaron).
        invalidate("cache:elements")

        return {"created": created, "element": doc}
