# Documentación

La URL base es `http://localhost:5000/api/v1`.
Todas las respuestas son JSON. No se requiere autenticación.

**Errores comunes** (aplican a todos los endpoints):

| Código | Cuándo ocurre |
|---|---|
| `400 Bad Request` | Un parámetro no pasa la validación (suele deberse a un valor fuera de la lista permitida, fecha mal formada, etc). |
| `404 Not Found` | El `element_id` de la ruta no existe en el inventario. |
| `429 Too Many Requests` | Se superó el límite permitido de peticiones por minuto. |

---

## API 1. Inventario

### Listar elementos

Lista los elementos de la red (servidores de cómputo, switches, storage y Network Functions), con filtros y paginación.

```
GET /api/v1/elements
```

**Parámetros de la petición**

| Nombre | Ubicación | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `kind` | query | string | No | Tipo de elemento: `compute_server`, `switch`, `storage`, `network_function`. |
| `nf_type` | query | string | No | Tipo de función de red: `AMF`, `SMF`, `UPF`, `NRF`, `PCF`, `UDM`, `AUSF`, `NSSF`. |
| `site` | query | string | No | Código del site, ej. `LIM`, `AQP`, `IQT`. |
| `region` | query | string | No | Región, ej. `Lima`, `Arequipa`. |
| `status` | query | string | No | `enabled` o `disabled`. |
| `page` | query | integer | No | Número de página (por defecto `1`). |
| `page_size` | query | integer | No | Resultados por página (por defecto `20`, máximo `100`). |

**Parámetros de la respuesta**

| Nombre | Tipo | Descripción |
|---|---|---|
| `data` | array | Elementos encontrados. |
| `pagination` | object | `page`, `page_size`, `total` (de elementos encontrados) y `pages` (páginas). |
| `cached` | boolean | `true` si la respuesta salió de la caché (ie. del Redis) y `false` si vino de MongoDB. |

**Ejemplo**

```bash
curl "http://localhost:5000/api/v1/elements?nf_type=AMF&page_size=1"
```

### Crear un elemento

Crea un elemento del inventario. Si el `id` ya existe, lo actualiza en lugar de duplicarlo (eso es **idempotencia**).

```
POST /api/v1/elements
```

**Parámetros de la petición** (cuerpo JSON)

| Nombre | Ubicación | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `id` | body | string | Sí | Identificador del elemento, por ej. `LIM-SRV-99`. |
| `kind` | body | string | Sí | `compute_server`, `switch`, `storage` o `network_function`. |
| `name` | body | string | Sí | Nombre descriptivo por ej. `compute-lim-99`. |
| `site` | body | string | Sí | Código del site por ej. `LIM`. |
| `region` | body | string | Sí | Región por ej. `Lima`. |
| `nf_type` | body | string | No | Solo aplica si `kind=network_function`, por ej. `UPF`. |
| `hosted_on` | body | string | No | Servidor donde corre la función de red, por ej. `LIM-SRV-01`. |

**Parámetros de la respuesta** (`201 Created`)

| Nombre | Tipo | Descripción |
|---|---|---|
| `created` | boolean | `true` si se creó y `false` si ya existía y se actualizó. |
| `element` | object | Estructura del elemento tal como quedó guardado. |

**Ejemplo**

```bash
curl -X POST "http://localhost:5000/api/v1/elements" -H "Content-Type: application/json" \
  -d '{"id":"LIM-SRV-99","kind":"compute_server","name":"compute-lim-99","site":"LIM","region":"Lima"}'
```

---

## API 2. Métricas

### Consultar la serie de una métrica

Devuelve los valores de una métrica de un elemento en un rango de fechas.

```
GET /api/v1/elements/{element_id}/metrics
```

**Parámetros de la petición**

| Nombre | Ubicación | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `element_id` | ruta | string | Sí | ID del elemento cuya telemetría se va a consultar por ej. `LIM-SRV-01`. |
| `metric` | query | string | Sí | Recurso que se va a consulta por ej. `cpu_pct`, `mem_pct`, `throughput_mbps` o `latency_ms`. |
| `from` | query | string | No | Inicio del rango, por ej. `2026-07-04T00:00:00`. |
| `to` | query | string | No | Fin del rango, por ej. `2026-07-05T00:00:00`. |

**Parámetros de la respuesta**

| Nombre | Tipo | Descripción |
|---|---|---|
| `element_id` | string | El elemento consultado. |
| `metric` | string | La métrica consultada. |
| `points` | array | Puntos `{timestamp, value}` ordenados por tiempo ascendente (se guarda/tiene 1 valor/muestra por minuto). |

**Ejemplo**

```bash
curl "http://localhost:5000/api/v1/elements/LIM-SRV-01/metrics?metric=cpu_pct"
```
