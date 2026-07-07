"""Schemas (marshmallow) de la API de inventario; de aqui sale la documentacion OpenAPI."""
from marshmallow import Schema, fields, validate


class ElementQueryArgsSchema(Schema):
    """filtros del listado."""
    kind = fields.Str(required=False, metadata={"description": "tipo de elemento: compute_server | switch | storage | network_function"})
    nf_type = fields.Str(required=False, metadata={"description": "tipo de funcion de red: AMF | SMF | UPF | NRF | PCF | UDM | AUSF | NSSF"})
    site = fields.Str(required=False, metadata={"description": "codigo del site, ej. LIM, AQP, IQT"})
    region = fields.Str(required=False, metadata={"description": "ej. Lima, Arequipa, Loreto"})
    status = fields.Str(required=False, validate=validate.OneOf(["enabled", "disabled"]),
                        metadata={"description": "enabled | disabled"})
    page = fields.Int(load_default=1, validate=validate.Range(min=1),
                      metadata={"description": "numero de pagina"})
    page_size = fields.Int(load_default=20, validate=validate.Range(min=1, max=100),
                           metadata={"description": "resultados por pagina (maximo 100)"})


class PaginationSchema(Schema):
    page = fields.Int()
    page_size = fields.Int()
    total = fields.Int()
    pages = fields.Int()


class ElementListResponseSchema(Schema):
    """respuesta del listado."""
    data = fields.List(fields.Raw())
    pagination = fields.Nested(PaginationSchema)
    cached = fields.Bool()


class ElementCreateSchema(Schema):
    """datos para crear un elemento."""
    id = fields.Str(required=True, metadata={"description": "ej. LIM-SRV-99"})
    kind = fields.Str(required=True,
                      validate=validate.OneOf(["compute_server", "switch", "storage", "network_function"]),
                      metadata={"description": "compute_server | switch | storage | network_function"})
    name = fields.Str(required=True, metadata={"description": "ej. compute-lim-05"})
    site = fields.Str(required=True, metadata={"description": "ej. LIM"})
    region = fields.Str(required=True, metadata={"description": "ej. Lima"})
    nf_type = fields.Str(required=False, metadata={"description": "solo si kind=network_function, ej. AMF"})
    hosted_on = fields.Str(required=False, metadata={"description": "servidor donde corre (opcional), ej. LIM-SRV-01"})


class ElementCreateResponseSchema(Schema):
    """respuesta de la creacion."""
    created = fields.Bool(metadata={"description": "true si se creo; false si ya existia y se actualizo"})
    element = fields.Raw()
