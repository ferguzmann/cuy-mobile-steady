---
marp: true
theme: default
paginate: true
backgroundColor: #ffffff
color: #1a1a1a
style: |
  section { font-size: 26px; }
  h1 { color: #E20074; }
  h2 { color: #E20074; }
  strong { color: #E20074; }
  a { color: #E20074; }
  table { font-size: 24px; }
  section.lead { text-align: center; }
  section.lead h1 { font-size: 56px; }
---

<!-- _class: lead -->
<!-- _paginate: false -->

# CUY MOBILE

## Arquitectura políglota NoSQL para una red 5G Core

![w:170](img/cuy.jpg)

Milko Rodriguez (19901833) · Fernando Guzman (20162001)

<!-- Nota (0:30): Abrir con energía. "Hoy les voy a hablar de la red que hace funcionar el celular que tienen en el bolsillo ahora mismo, y de cómo se modelan sus datos." Dejar la frase y pasar. -->

---

# ¿Qué es una red 5G Core?

<style scoped>h1 { font-size: 34px; white-space: nowrap; }</style>

![bg right:52% fit](img/arquitectura-5g.svg)

- Las **funciones de red (NF)** son **software**: programas como AMF, SMF, UPF o NRF, que antes eran equipos físicos dedicados
- Corren sobre servidores y switches, dentro de racks, repartidos en varios *sites*
- **14 sites en 3 niveles**: Central (Lima y Arequipa), Regional y Edge
- Control centralizado; plano de usuario distribuido

<!-- Nota (2:00): Explicarlo en cristiano, sin jerga 3GPP. La idea clave: es un montón de software con dependencias entre sí, repartido geográficamente. Apoyarse en el diagrama de la derecha: en magenta, las dependencias que el proyecto modela en el grafo (N11, N4, N12 y el registro en el NRF); en gris, el acceso y el plano de usuario como contexto. Fuente editable en docs/img/arquitectura-5g.drawio. -->

---

# El problema: una red gigante, operada a mano

- Un solo **AMF** atiende **cientos de miles** de terminales y reporta métricas cada pocos segundos: **millones de puntos al día**
- Hoy mucho operador lleva su red en **Excel y manuales**: un *upgrade* o un *provisioning* se hace leyendo el manual y aplicando los pasos a mano
- Eso es frágil, lento y no escala
- Y la pregunta que importa, a las 3 de la mañana: *"si cae este switch, ¿qué se cae con él?"*

<!-- Nota (2:00): Vender el problema antes que la solución. Recalcar la escala (millones de puntos) y el dolor real (Excel + manuales). Plantar la pregunta del NOC, que volverá en la demo. -->

---

# Cuatro necesidades, cuatro comportamientos

| Necesidad | Cómo se comporta el dato |
|---|---|
| Inventario de la red | flexible, heterogéneo |
| Telemetría (KPIs) | escritura masiva, series de tiempo |
| Dependencias | grafo, recorridos de varios saltos |
| Estado y caché | lecturas en milisegundos |

<!-- Nota (1:00): Tabla rápida. El punto es sembrar que son cuatro patrones de acceso distintos. Remata de viva voz: "y ningún motor hace las cuatro cosas bien". No detenerse mucho: es la antesala de la lámina defensiva. -->

---

# Motivos para no usar solo MongoDB

- **Telemetría masiva**: Cassandra, escritura *append-only*, partición por tiempo, TTL
- **Grafo de dependencias**: Neo4j; en Mongo serían muchas lecturas y armar la cadena con código
- **Caché y estado efímero**: Redis, latencia sub-milisegundo y TTL nativo
- **MongoDB se queda con lo suyo**: inventario polimórfico y fuente de verdad

<!-- Nota (2:00): LÁMINA CLAVE - es la defensa. Alguien va a pensar "esto cabía todo en Mongo". Responderlo de frente, motor por motor, con seguridad, y cerrar de viva voz: "no es acumular tecnologías, es la herramienta correcta para cada carga". Si esto se justifica bien, el resto del proyecto se sostiene. No saltarla aunque ande corto de tiempo. -->

---

# Estructura de los elementos

Misma colección, documentos distintos: cada elemento guarda **solo los campos de su tipo**

```json
{ "_id": "LIM-SRV-01", "kind": "compute_server",
  "hardware": { "cpu_cores": 64, "ram_gb": 512 },
  "hosts_nf": ["LIM-AMF-01", "LIM-UPF-01", "LIM-UDM-01"] }

{ "_id": "LIM-AMF-01", "kind": "network_function", "nf_type": "AMF",
  "hosted_on": "LIM-SRV-01", "plmn": { "mcc": "716", "mnc": "06" },
  "endpoints": { "reference_interfaces": ["N1", "N2", "N11", "N12"] } }

{ "_id": "LIM-SW-01",  "kind": "switch",  "switch_info": { "role": "leaf", "ports": 48 } }
{ "_id": "LIM-STG-01", "kind": "storage", "storage_info": { "capacity_tb": 200, "type": "NVMe" } }
```

<!-- Nota (1:30): El argumento visual de lo "no estructurado". Protagonistas: el servidor (specs físicas: cores, RAM) y la función de red (atributos lógicos: tipo, PLMN, interfaces 5G): atributos completamente distintos conviviendo en el inventario. En SQL serían tablas separadas o una tabla llena de columnas NULL; cada tipo nuevo obligaría a migrar el esquema. Señalar además la referencia cruzada hosts_nf / hosted_on: el servidor sabe qué hospeda y la función dónde corre; esa relación es la que después explota el grafo. Son documentos reales recortados; en la demo se ven completos. No leer los JSON: señalar las diferencias. -->

---

# Los motores de la solución

![bg right:47% fit](img/figura1-arquitectura.svg)

- **MongoDB**: inventario, la *fuente de verdad* de la configuración (CP)
- **Cassandra**: telemetría, series de tiempo (AP)
- **Neo4j**: topología y dependencias (CP)
- **Redis**: caché, rate-limiting y heartbeats (AP)

*MongoDB es la fuente de verdad del inventario: Neo4j y la caché de Redis se sincronizan desde ella. La telemetría nace directamente en Cassandra.*

<!-- Nota (2:00): Apoyarse en el diagrama de la derecha (es la Figura 1 del informe). Leerlo de arriba hacia abajo: el NOC consume las APIs y estas hablan con los cuatro motores. Recalcar que cada dato tiene un solo dueño: el inventario vive en Mongo (las flechas punteadas muestran que el grafo y la caché cuelgan de él), y la telemetría nace y vive en Cassandra, que es su propia fuente de verdad. Eso prepara la lámina de consistencia. -->

---

# El teorema CAP en el proyecto

- **CP** (prioriza consistencia): MongoDB y Neo4j, para rechazar antes que entregar algo inconsistente
- **AP** (prioriza disponibilidad): Cassandra y Redis, para nunca dejar de responder

<!-- Nota (1:30): Teoría al mínimo, siempre con ejemplo del caso. No recitar la definición de CAP; usarla. Mencionar de viva voz que la decisión se toma motor por motor, no para el sistema entero. Adelantar: "el lado AP de Cassandra lo van a VER en vivo en un momento". -->

---

# La red es un grafo

- Una NF corre en un **Server**, conectado a un **Switch**, dentro de un **Rack**, en un **Site**
- Una NF depende de otra NF (interfaces N11, N4, N12, etc.) **incluso cruzando de Edge a Central**
- En SQL serían *joins* recursivos costosos; en un grafo es un query sencillo y sin costo significativo

<!-- Nota (1:30): Entrada a la joya. Mostrar la cadena de dependencias y destacar las dependencias CRUZADAS entre sites (un UPF de Iquitos controlado por un SMF de Lima). Eso es lo que hace al grafo interesante. -->

---

# Utilidad del grafo

| Pregunta del NOC | Consulta de grafo | Endpoint |
|---|---|---|
| Si cae X, ¿qué elemento se ve afectado por depender de X? | cuello de botella | `/impact` |
| ¿De qué NFs depende la NF Y? | recorrido | `/dependencies` |
| ¿Qué elementos son los más críticos? | centralidad | `/critical-elements` |

<!-- Nota (3:00): EL NÚCLEO de la charla, lo que más valora el profesor. Explicar el mapeo de pregunta de dominio a consulta de grafo; el Cypher y las respuestas reales se ven en la demo, no aquí. Conectar con la pregunta de las 3am de la lámina del problema. -->

---

# Cuatro motores, sin two-phase commit

- **Redis con Mongo: cache-aside.** Se lee primero la caché; si el dato no está, se lee Mongo y se cachea por 30 s. Toda escritura borra lo cacheado (y la expiración corrige si algo se pierde)
- **Mongo con Neo4j: MERGE idempotente.** Cada alta escribe primero en Mongo (la fuente de verdad) y refleja el cambio en el grafo; repetir la operación **no duplica**
- **Red de seguridad: reconciliación.** El grafo se puede reconstruir por lotes desde Mongo en cualquier momento
- Sin *two-phase commit*: se acepta un desfase breve entre almacenes y se corrige solo

<!-- Nota (1:00): Responde al punto (d-iii) del trabajo: consistencia entre BD. Mensaje: coordinar 4 motores no necesita transacciones distribuidas; bastan dos patrones estándar. Si preguntan de dónde salen: cache-aside está documentado por Redis y Microsoft (Azure Architecture Center); el MERGE idempotente, en el manual de Cypher de Neo4j. El cache-aside está implementado (app/app/resources/elements.py y common/cache.py); el MERGE hacia el grafo es parte del diseño, igual que Neo4j. El detalle del código no se recorre en la exposición, está en el repo. -->

---

# Implementación con Docker

- MongoDB corre como **replica set de 3 nodos**
- Cassandra corre como **anillo de 3 nodos**
- APIs REST en **Flask**

<!-- Nota (1:30): Este es el puente con la regla del profesor: la implementación materializa el diseño. No es una sola instancia de juguete; los clusters existen de verdad en contenedores. Aclarar que Neo4j queda como diseño (se modela y justifica, pero no se despliega). -->

---

# Demo en vivo

1. **Inventario**: `GET /elements` con filtros y paginación; al repetir, `cached: true` (Redis)
2. **Alta de un elemento**: un `POST` escribe en Mongo e invalida la caché de Redis
3. **CAP en acción**: se apaga un nodo de Cassandra y la telemetría **sigue respondiendo**
4. **Redis en vivo**: un heartbeat late y muere (TTL); insistir hasta el **429** del rate-limit

<!-- Nota: EL CLÍMAX. Con el slot de 25 min, la demo dispone de ~8: pasos 1, 2 y 3 completos; heartbeat/429 solo si sobra. Prerrequisitos: contenedores arriba, seed cargado, RATELIMIT_MAX=15 en .env, RedisInsight abierto. El paso 3 es el momento "wow": docker stop cuy5gc-cassandra3, repetir la consulta de métricas, mostrar que responde; reconectar al final. PLAN B: si algo falla en vivo, contar la demo con capturas tomadas durante el ensayo y seguir. -->

---

# De Excel a la automatización

*Hacia dónde apunta el trabajo a futuro (no implementado aún)*

Con el **inventario** (Mongo), la **topología** (Neo4j) y la **telemetría** (Cassandra) como fuente de datos confiable, herramientas como **Ansible o Terraform** pueden *ejecutar* lo que hoy se hace a mano:

- **Upgrades** de NFs, en un orden seguro según las dependencias del grafo
- **Provisioning / delivery** de servicios, sin seguir un manual
- **Recuperación ante desastres**, guiada por el análisis de impacto
- **Autoescalado** ante demanda crítica, alimentado por la telemetría

*Menos tiempo manual, menos errores.*

<!-- Nota (2:00): El "para qué sirve de verdad". Cierra el arco que abrió la lámina 2 (Excel). Mensaje: las bases no son solo dónde guardar datos; son lo que habilita automatizar la operación. -->

---

# Conclusiones

- Un 5G Core es un caso **naturalmente políglota**: cuatro cargas, cuatro motores
- CAP decidido **motor por motor**; consistencia entre BD sin two-phase commit
- El **grafo** es el mayor aporte: impacto, dependencias y criticidad en una consulta
- La data estructurada **habilita automatizar** la operación de la red

<!-- Nota (1:00): Recapitular sin leer. Si tuvieran que recordar una sola cosa: la red es un grafo y eso abre puertas que un motor único no daría. -->

---

<!-- _class: lead -->
<!-- _paginate: false -->

# Gracias

![w:170](img/cuy.jpg)

<!-- Nota (0:30): Dejar abierto para preguntas. Tener a mano: por qué no SQL, el detalle de las consultas Cypher, y la lámina de respaldo que sigue (llaves, índices y particionamiento) por si preguntan por el sharding o los índices. -->

---

# Respaldo: llaves, índices y particionamiento

- **MongoDB**: índices en los campos por los que se filtra (tipo, site, estado, servidor); los 3 nodos son **réplicas** (copias del todo); el reparto de datos entre servidores (*sharding* por región) queda declarado como diseño
- **Cassandra**: sin índices aparte; la llave de la tabla ya agrupa los datos por elemento, métrica y día, y con esa misma llave los reparte por el anillo
- **Redis**: las llaves se arman por prefijos (`cache:`, `status:nf:`, `ratelimit:`), una partición lógica; repartirlas entre nodos sería Redis Cluster (diseño)
- **Neo4j**: sin particionamiento (grafo completo en un nodo); solo restricciones de unicidad sobre el id

<!-- Nota (respaldo, no se presenta): Usar solo si preguntan por sharding, índices o "cómo escala esto". Idea fuerza: replicar es copiar lo mismo en varios nodos (tolerancia a fallas); particionar es dividir los datos entre nodos (escala). En el proyecto se materializa la replicación (Mongo 3 copias, Cassandra RF=3) y el particionamiento real solo está activo en Cassandra por su clave de partición; en Mongo y Redis queda como diseño. No confundir con la "partición de red" del CAP, que es una falla, no una técnica. -->
