<!--
CARÁTULA (completar al exportar a Word/PDF)
================================================================
PONTIFICIA UNIVERSIDAD CATÓLICA DEL PERÚ
Escuela de Posgrado - Maestría en Informática

Curso: 1INF17 - Bases de Datos No Estructuradas (2026-1)
Profesor: Dr. José Luis Corcuera Bárcena

TRABAJO ACADÉMICO FINAL

"Arquitectura políglota de persistencia NoSQL para el inventario y la
observabilidad de una red núcleo 5G (5GC) - Caso Cuy Mobile"

Integrantes:
  - Milko Rodriguez - 19901833
  - Fernando Guzman - 20162001

Lima, junio de 2026
================================================================
-->

# Arquitectura políglota de persistencia NoSQL para el inventario y la observabilidad de una red núcleo 5G (5GC) - Caso *Cuy Mobile*

Milko Rodriguez (19901833) · Fernando Guzman (20162001)

---

## Resumen ejecutivo

Este trabajo analiza, modela y valida una solución de persistencia NoSQL para un caso del sector telecomunicaciones: el inventario y la observabilidad de una red núcleo 5G (5GC) del operador ficticio Cuy Mobile. El caso reúne cuatro necesidades de datos que se comportan de forma diferente (un inventario flexible, telemetría que llega en grandes volúmenes, un análisis de dependencias entre elementos y lecturas que deben responder en milisegundos) y esa mezcla es justamente la que un solo motor relacional no cubre bien.

Por eso optamos por una arquitectura políglota que a cada necesidad le asignamos el motor que mejor la resuelve usando clave-valor con Redis, documentos con MongoDB, columnar con Cassandra y grafos con Neo4j. Sobre esos motores construimos tres APIs REST en Python con Flask.

A lo largo del informe justificamos la elección de cada motor y dónde lo ubicamos en el teorema CAP, explicamos cómo mantenemos la consistencia entre los almacenes sin recurrir a un two-phase commit, y detallamos el diseño de llaves, documentos, esquemas columnares y grafos, junto con el particionamiento y la indexación. La última parte es una implementación de validación que lleva ese diseño distribuido a contenedores Docker (MongoDB como replica set de tres nodos y Cassandra como anillo de tres nodos). No es un despliegue para producción, la idea es solo mostrar que el diseño se sostiene cuando se ejecuta de verdad.

**Keywords:** NoSQL, persistencia políglota, CAP, BASE, MongoDB, Redis, Cassandra, Neo4j, 5G Core, modelamiento de datos, API REST.

---

## Índice

1. Introducción
2. Marco teórico
3. Descripción del caso de estudio
4. Requerimientos
5. Elección de las bases de datos no estructuradas (CAP y consistencia)
6. Diseño de cada base de datos
7. Particionamiento e indexación
8. Diseño de las APIs REST
9. Implementación de las APIs
10. Arquitectura de despliegue distribuido (diseño)
11. Datos sintéticos y validación
12. Conclusiones
13. Bibliografía
14. Glosario

---

## 1. Introducción

### 1.1 Contexto y motivación

La llegada de las redes móviles 5G cambió bastante la arquitectura de las redes núcleo de los operadores. A diferencia de generaciones anteriores, el 5G Core (5GC) se organiza como una arquitectura basada en servicios (SBA): las funciones de red ya no son cajas dedicadas sino software desacoplado (las *Network Functions*, NF) que corre sobre infraestructura de cómputo, almacenamiento y red repartida en varios centros de datos. El efecto práctico es que la cantidad y la variedad de elementos que hay que inventariar, monitorear y correlacionar crece mucho y se vuelve complejo.

Gestionar esa información empieza a incomodar al modelo relacional clásico por cuatro frentes a la vez: las configuraciones son heterogéneas entre tipos de elemento, la telemetría llega como series temporales de gran volumen, las dependencias entre elementos forman una maraña difícil de recorrer y las consultas operativas exigen latencias muy bajas. Esan son precisamente los problemas que dieron pie al paradigma NoSQL y a la persistencia políglota, que nuestro proyecto pretende atacar.

### 1.2 Objetivos

**Objetivo general.** Analizar, diseñar y validar una solución de bases de datos no estructuradas para el inventario y la observabilidad de una red 5GC.

**Objetivos específicos.**
1. Modelar el dominio (elementos de red y funciones de red 5G) sobre los cuatro motores NoSQL.
2. Justificar la elección de cada motor y su posición dentro del Teorema CAP.
3. Definir la estrategia de consistencia entre los distintos almacenes (eventual consistency).
4. Diseñar el particionamiento e indexación según los patrones de acceso.
5. Diseñar e implementar tres APIs REST documentadas que respondan a requerimientos de negocio.
6. Validar que el diseño es ejecutable mediante un entorno reproducible con datos sintéticos.

### 1.3 Alcance y limitaciones

Lo que nos interesa aquí es el modelamiento de bases de datos no estructuradas, no la ingeniería de redes 5G ni la operación de un sistema en producción. De ahí algunas decisiones de alcance:

- Usamos solo elementos de red estándar del 3GPP (AMF, SMF, UPF, NRF, etc.) y evitamos nombres o productos de fabricantes, para que el ejemplo sea genérico y se pueda reproducir.
- La arquitectura de despliegue distribuido (alta disponibilidad y escalado horizontal) la tratamos como diseño en la sección 10.
- La implementación de la sección 9 es una validación que sí materializa con Docker lo que el diseño promete en lo esencial: MongoDB como replica set de 3 nodos con `majority` y Cassandra como anillo de 3 nodos con `QUORUM`. Redis queda en un nodo, y la capa de grafos (Neo4j) se trata íntegramente como diseño: se modela y se justifica, pero no se despliega en la validación. La meta es demostrar que el diseño se puede ejecutar, no entregar un producto listo para producción.
- Los datos son sintéticos, consideramos que son los suficientes para ejercitar y validar las APIs.

La referencia canónica para el dominio 5G son los textos *5G & 5G-Advanced* y *The Core Network for 5G Advanced*, basados en las especificaciones del 3GPP.

---

## 2. Marco teórico

Antes de entrar al diseño, conviene repasar los conceptos en los que se apoya el resto del informe.

### 2.1 El paradigma NoSQL y Big Data

NoSQL es el nombre con el que se agrupa a las bases de datos que se alejan del modelo relacional estricto para lidiar con los problemas del Big Data. Esos problemas suelen resumirse en varias "V": volumen, por la escala de los datos; velocidad, por la rapidez con que entran y la baja latencia con que hay que consultarlos; variedad, porque conviven datos estructurados, semiestructurados y sin estructura; y, según el autor, también veracidad y valor. Ante ese panorama, las bases relacionales empiezan a quedarse cortas en dos frentes: cuesta escalarlas horizontalmente y su esquema rígido estorba más de lo que ayuda. Las NoSQL responden con esquemas flexibles, escalado horizontal (a base de particionamiento y replicación) y modelos de datos pensados para cada tipo de problema.

### 2.2 Consistencia: ACID vs BASE

Las bases relacionales transaccionales garantizan las propiedades ACID (atomicidad, consistencia, aislamiento y durabilidad), que apuntan a una consistencia fuerte. El problema es que, en un sistema distribuido grande, sostener ACID a nivel global es costoso y termina recortando la disponibilidad. Por eso buena parte de las NoSQL se mueve al modelo BASE, que afloja la consistencia a cambio de seguir respondiendo:

- *Basically available:* el sistema procura responder siempre, aunque la respuesta sea parcial o esté un poco desactualizada.
- *Soft state:* el estado puede cambiar por sí solo con el tiempo, a medida que las actualizaciones se propagan, incluso sin que llegue nada nuevo.
- *Eventually consistent:* si dejan de entrar escrituras, tarde o temprano todas las réplicas convergen al mismo valor.

ACID y BASE no son una decisión de todo o nada para el sistema entero. En una arquitectura políglota, cada motor puede ubicarse en un punto distinto de ese espectro según el papel que cumpla.

### 2.3 Teorema CAP

El teorema CAP dice que un sistema distribuido no puede ofrecer las tres garantías siguientes a la vez y que, cuando ocurre una partición de red (algo inevitable), tiene que resignar una de las otras dos:

- Consistencia (C): toda lectura devuelve la última escritura, o bien un error.
- Disponibilidad (A): toda petición recibe respuesta, aunque no sea necesariamente la más reciente.
- Tolerancia a particiones (P): el sistema sigue funcionando aunque se pierdan mensajes entre nodos.

Como en una red real las particiones van a ocurrir sí o sí, en la práctica la decisión se reduce a elegir entre CP (cuidar la consistencia y resignar disponibilidad mientras dura la partición) y AP (mantenerse disponible aceptando una inconsistencia pasajera). Y esa elección la hacemos motor por motor, según el caso de uso, como se desarrolla en la sección 5.

### 2.4 Two-Phase Commit y por qué se evita entre motores

El two-phase commit (2PC) es un protocolo para confirmar de forma atómica una transacción que toca varios sistemas a la vez. Funciona en dos rondas: primero un master les pregunta a todos los participantes si están en condiciones de confirmar y, solo si todos dicen que sí, en una segunda ronda les ordena hacerlo; si alguno se niega, todos abortan. Garantiza atomicidad, pero a gran escala arrastra problemas serios: es bloqueante (porque si el master se cae justo después de la primera ronda, los demás quedan en el aire sin saber qué hacer), baja la disponibilidad y deja a los servicios demasiado amarrados entre sí. Por eso, entre almacenes NoSQL distribuidos se evita el 2PC y se prefiere la consistencia eventual apoyada en idempotencia y reconciliación (sección 5.3).

### 2.5 Los cuatro paradigmas NoSQL

| Paradigma | Modelo de datos | Fortaleza principal | Motor del curso |
|---|---|---|---|
| **Clave-Valor** | Pares clave - valor | Latencia mínima, caché, contadores | **Redis** |
| **Documentos** | Documentos JSON anidados | Flexibilidad, polimorfismo, consultas ricas | **MongoDB** |
| **Columnar (wide-column)** | Filas dispersas con column families | Escritura masiva, series temporales | **Cassandra** |
| **Grafos** | Nodos y relaciones con propiedades | Recorridos de relaciones (multi-salto) | **Neo4j** |

### 2.6 Persistencia políglota

La persistencia políglota consiste en usar varios motores de datos dentro del mismo sistema, cada uno especializado en una parte de las necesidades. La utilidad es que se emplea la herramienta adecuada para cada problema. Pero el costo es que hay que integrar esos motores y encargarse de la consistencia entre ellos. Es un trade off.

### 2.7 Contexto 5G: 5GC y SBA (visión genérica 3GPP)

El 5G Core se organiza como un conjunto de funciones de red (NF) que se ofrecen y consumen servicios entre sí a través de una arquitectura basada en servicios (SBA) sobre HTTP. Las NF principales y su función son:

| NF | Nombre | Rol (resumen) |
|---|---|---|
| **AMF** | Access and Mobility Management Function | Gestión de acceso y movilidad del terminal |
| **SMF** | Session Management Function | Gestión de sesiones de datos (PDU) |
| **UPF** | User Plane Function | Reenvío del tráfico de usuario (plano de usuario) |
| **NRF** | NF Repository Function | Registro y descubrimiento de NFs |
| **AUSF** | Authentication Server Function | Autenticación del suscriptor |
| **UDM/UDR** | Unified Data Management/Repository | Datos del suscriptor |
| **PCF** | Policy Control Function | Políticas y reglas de cobro |
| **NSSF** | Network Slice Selection Function | Selección de *network slice* |

Las NF se comunican por interfaces de referencia (por ejemplo N2 entre la red de acceso y el AMF, N4 entre el SMF y el UPF, o N11 entre el AMF y el SMF) y se registran en el NRF para que las demás puedan descubrirlas. Para lo que nos ocupa aquí basta con ver cada NF como un elemento de software que se puede inventariar, con sus atributos, su ubicación, sus dependencias y su telemetría.

---

## 3. Descripción del caso de estudio

**Cuy Mobile** es un operador móvil que opera una red **5G Core** distribuida en **14 *sites*** organizados en **tres niveles (tiers)**, reflejando cómo una red 5G real centraliza el plano de control y distribuye el plano de usuario:

- **Tier 1 - Central DC** (Lima, Arequipa): plano de control completo (AMF, SMF, UPF, NRF, AUSF, UDM, PCF, NSSF) y más hardware.
- **Tier 2 - Regional** (Trujillo, Piura, Cusco): AMF/SMF regionales + UPF; dependen del NRF y el AUSF de su Central DC.
- **Tier 3 - Edge** (Huaraz, Puno, Puerto Maldonado, Tacna, Cerro de Pasco, Huánuco, Ayacucho, Pucallpa, Iquitos): solo UPF local; su plano de control vive en el Central DC.

Esta jerarquía hace que las dependencias dejen de ser planas y se vuelvan **cruzadas entre sites** (un UPF de un Edge controlado por un SMF del Central DC, un AMF Regional autenticado por el AUSF del Central DC), lo que da valor real al análisis de grafos de la sección 6.4. Su infraestructura se compone de dos capas:

1. **Fierro:** servidores de cómputo, nodos de almacenamiento y switches de red (leaf/spine), organizados en *racks* dentro de los *sites*.
2. **Funciones de red (NF) del 5GC:** AMF, SMF, UPF, NRF, AUSF, UDM/UDR, PCF, NSSF, etc., desplegadas sobre los servidores y comunicándose mediante la SBA.

El equipo de operaciones de red (NOC) de Cuy Mobile necesita una plataforma de datos capaz de atender cuatro necesidades:

1. **Inventario flexible y confiable.** Cada tipo de elemento tiene atributos distintos (un UPF expone interfaces N3/N4/N6; un switch expone puertos y *uplinks*). Se requiere un modelo **polimórfico** que evolucione sin migraciones rígidas de esquema.
2. **Observabilidad / telemetría.** Cada elemento emite KPIs (CPU, memoria, throughput, latencia) de forma continua, generando **series temporales** con alta tasa de escritura que deben consultarse por rangos de tiempo.
3. **Topología y análisis de impacto.** La red es un **grafo de dependencias**: qué NF corre en qué servidor, qué servidor se conecta a qué switch, qué NF depende de qué otra. Ante una falla, el NOC debe responder *"si cae este switch, ¿qué NFs e interfaces se ven afectadas?"*.
4. **Baja latencia y protección.** El dashboard del NOC requiere lecturas sub-segundo (caché) y las APIs deben protegerse de sobrecarga (*rate-limiting*).

¿Por qué un solo motor no alcanza? Para dimensionar el problema: una NF como un AMF puede atender cientos de miles de terminales y reportar métricas cada pocos segundos; si eso se multiplica por decenas de elementos repartidos en varios sites, la telemetría llega sin esfuerzo a millones de puntos por día. En paralelo, el inventario es heterogéneo (cada tipo de elemento guarda atributos propios) y las dependencias encadenan unos elementos con otros: un switch sostiene servidores, que alojan NFs, que a su vez dependen de otras NFs. Son cuatro maneras de tratar los datos demasiado distintas entre sí como para que un único motor las resuelva todas bien, y de ahí la decisión de usar persistencia políglota (la justificamos en detalle en la sección 5.1.1).

La solución es una **arquitectura políglota** que asigna cada necesidad al paradigma adecuado, expuesta mediante APIs REST:

```mermaid
flowchart TB
  NOC["Dashboard / NOC"] --> API["APIs REST<br/>(Flask)"]
  API --> M[("MongoDB<br/>Inventario (Documentos)<br/>FUENTE DE VERDAD del inventario - CP")]
  API --> R[("Redis<br/>Caché / Rate-limit / Estado<br/>Clave-Valor - AP")]
  API --> C[("Cassandra<br/>Telemetría (Columnar)<br/>Series temporales - AP")]
  API --> N[("Neo4j<br/>Topología (Grafos)<br/>Análisis de impacto - CP")]
  M -. "sync eventual (MERGE idempotente)" .-> N
  M -. "cache-aside + invalidación" .-> R
```
*Figura 1. Visión general de la arquitectura políglota. Cada dominio de datos tiene su propia fuente de verdad: MongoDB para el inventario y Cassandra para la telemetría, que se escribe directamente allí y no se sincroniza desde MongoDB. Neo4j y la caché de Redis, en cambio, no tienen datos propios: son almacenes derivados del inventario, sincronizados con consistencia eventual.*

---

## 4. Requerimientos

### 4.1 Requerimientos funcionales (RF)

| ID | Requerimiento |
|---|---|
| **RF1** | Registrar, actualizar, consultar y dar de baja elementos de red (servidores, switches, storage y NFs) - CRUD del inventario. |
| **RF2** | Listar y filtrar el inventario por tipo de elemento, tipo de NF, *site*, región y estado, con **paginación**. |
| **RF3** | Consultar el detalle de un elemento incluyendo su **estado operativo en vivo** (estado, último *heartbeat*). |
| **RF4** | Registrar y consultar **telemetría (KPIs)** por elemento en rangos de tiempo (cpu_pct, mem_pct, throughput_mbps, latency_ms). |
| **RF5** | Consultar la **topología** y ejecutar **análisis de impacto** ante la caída de un nodo (servidor o switch). |
| **RF6** | Exponer las funcionalidades anteriores mediante **APIs REST** documentadas. |

### 4.2 Requerimientos no funcionales (RNF)

| ID | Requerimiento | Cómo se atiende |
|---|---|---|
| **RNF1** | **Baja latencia** en lecturas de inventario y estado (objetivo p95 < 100 ms en lecturas cacheadas). | Caché Redis (cache-aside) + índices MongoDB. |
| **RNF2** | **Alta tasa de escritura** y disponibilidad para telemetría. | Cassandra |
| **RNF3** | **Escalabilidad horizontal**. | Multiples nodos en MongoDB y Cassandra |
| **RNF4** | **Protección de la API** ante sobrecarga. | *Rate-limiting* con Redis. |
| **RNF5** | **Consistencia** del inventario como fuente de verdad. | MongoDB con *write concern* `majority` (diseño CP). |
| **RNF6** | **Documentación** y mantenibilidad. | Documentación de las APIs. |
| **RNF7** | **Reproducibilidad** del entorno de validación. | Docker Compose + script de datos sintéticos. |

---

## 5. Elección de las bases de datos no estructuradas

### 5.1 Justificación de la arquitectura políglota

Ningún motor NoSQL es el mejor para las cuatro necesidades a la vez: cada una pide un patrón de acceso distinto. Por eso elegimos una arquitectura políglota que combina los cuatro paradigmas NoSQL (documentos, clave-valor, columnar y grafos):

| Base de datos | Paradigma | Rol en el sistema | Justificación |
|---|---|---|---|
| **MongoDB** | Documentos | **Fuente de verdad** del inventario. | Cada tipo de elemento guarda campos distintos; el modelo de documentos acepta esa variedad sin migraciones de esquema. |
| **Redis** | Clave-Valor | **Caché**, control de peticiones y estado en vivo. | Responde en fracciones de milisegundo y sus datos pueden expirar solos (TTL), justo lo que piden la caché y los heartbeats. |
| **Cassandra** | Columnar | **Telemetría** (series de tiempo). | Hecha para recibir escrituras masivas sin frenarse y leer por rangos de tiempo. |
| **Neo4j** | Grafos | **Topología y análisis de impacto**. | Las dependencias forman un grafo; recorrerlo varios saltos es natural aquí y costoso en los demás motores. |

#### 5.1.1 Consideraciones para elegir los motores

Una pregunta natural es por qué no resolver todo con un único motor ya sea relacional o un solo NoSQL. La siguiente tabla responde las objeciones que consideramos para el diseño:

| Pregunta / objeción | Respuesta |
|---|---|
| **¿Por qué no una sola base relacional (SQL)?** | El inventario es heterogéneo: cada tipo de elemento (servidor, switch, AMF, UPF, entre otros) tiene campos distintos. En una base relacional eso obliga a tablas llenas de columnas vacías o a esquemas genéricos difíciles de consultar y mantener, y cada tipo nuevo pide una migración. Además, las otras tres cargas (telemetría masiva, grafo de dependencias y caché de respuesta inmediata) no son el terreno del relacional, que brilla en transacciones con esquema fijo. |
| **¿Por qué no usar MongoDB también para las series temporales?** | MongoDB puede almacenar series de tiempo, pero la telemetría de una red 5G es otra escala: decenas de elementos reportando varias métricas con alta frecuencia suman millones de puntos por día. Cassandra está diseñada justo para eso: recibir escrituras de forma continua sin frenarse, repartirlas por tiempo y descartar sola la data vieja. Separar la telemetría en un motor columnar es la práctica recomendada a esa escala. |
| **¿Por qué no Cassandra o Redis para el inventario?** | El inventario pide consultas flexibles (filtrar por varios campos a la vez, agrupar, contar) y una fuente de verdad consistente. Cassandra obliga a decidir las consultas por adelantado y responde mal a las que no se previeron. Redis solo busca por clave exacta. MongoDB ofrece el balance: flexibilidad, consistencia e índices para buscar por cualquier campo. |
| **¿Por qué no modelar la topología en MongoDB o SQL en vez de Neo4j?** | El análisis de impacto encadena dependencias: qué depende de qué, y eso de qué más. En una base relacional habría que cruzar la misma tabla contra sí misma una vez por salto; en documentos, hacer varias lecturas y armar la cadena en la aplicación. En un grafo, esa pregunta es una sola consulta. |
| **¿Por qué no Redis para todo, ya que es rapidísimo?** | Redis vive en memoria y es volátil: ideal para caché y estado pasajero, pero no puede ser la fuente de verdad, ni busca por varios campos, ni guarda historia, ni recorre grafos. |

### 5.2 Posicionamiento en el Teorema CAP (por motor)

Dado que cada motor cumple un rol distinto, **cada uno se posiciona deliberadamente en un lado distinto del CAP**:

| Motor | Lado CAP | Justificación | Cómo se implementa el lado elegido |
|---|---|---|---|
| **MongoDB** | **CP** | Es la **fuente de verdad del inventario**; se prefiere rechazar una escritura antes que aceptar configuración inconsistente. | Tres nodos en réplica; una escritura solo se confirma cuando la mayoría (2 de 3) la tiene. Si el grupo se parte, el lado que quedó en minoría deja de aceptar escrituras: se sacrifica disponibilidad para no divergir. Materializado con Docker (ver sección 10). |
| **Cassandra** | **AP** | Es la **fuente de verdad de la telemetría** (no deriva del inventario), un dato que llega en volumen y tolera leerse con unos segundos de retraso; lo que no se tolera es dejar de recibir métricas. | Anillo de 3 nodos sin nodo principal: cada dato se copia en los tres y basta con que 2 confirmen una operación (nivel `QUORUM`). Si un nodo cae, los otros dos siguen atendiendo y el rezagado se pone al día al volver. Materializado con Docker (ver sección 10). |
| **Redis** | **AP** (efímero) | Guarda datos derivados o pasajeros (caché, estado en vivo). Si Redis no está disponible, el sistema sigue funcionando leyendo de MongoDB. | La aplicación consulta primero la caché y, si el dato no está, lo trae de MongoDB y lo deja cacheado por unos segundos. Nodo único, acorde con su rol pasajero. |
| **Neo4j** | **CP** | La topología debe ser consistente para que el análisis de impacto sea correcto; se escribe poco y se lee mucho. | El diseño CP contempla un nodo único con transacciones ACID, consistente por construcción (la versión en clúster es de pago, edición Enterprise, y queda fuera de alcance). Toda la capa de grafos queda como diseño: no se despliega en la validación (ver sección 10). |

**Posición global del sistema.** Visto en conjunto, el sistema es eventualmente consistente entre motores: MongoDB es la fuente de verdad del inventario (lado CP), Neo4j y la caché de Redis derivan de él, y la telemetría entra directo en Cassandra (lado AP), que es la fuente de verdad de ese dato. No se usan transacciones distribuidas entre motores (el llamado two-phase commit) y se acepta un desfase breve entre almacenes y se corrige con operaciones repetibles y reconciliación.

### 5.3 Manejo de la consistencia entre las bases de datos

**MongoDB es el *system of record* del inventario**: el grafo de Neo4j y la caché de Redis se sincronizan a partir de él, mientras que la telemetría vive aparte en Cassandra:

1. **Redis (caché).** Al leer, la aplicación consulta primero Redis; si el dato no está, lo lee de MongoDB y lo deja en la caché por unos segundos (el patrón cache-aside). Al modificar algo en MongoDB se borra la entrada de caché correspondiente y, si ese borrado llegara a perderse, la expiración automática corrige el desfase por sí sola.
2. **Neo4j (topología).** En cada alta o baja del inventario se actualiza el nodo o la relación del grafo con una operación que solo crea lo que no existe (`MERGE` en Cypher), de modo que repetirla no duplica nada. Además, un proceso por lotes reconstruye periódicamente el grafo desde MongoDB y corrige cualquier divergencia.
3. **Cassandra (telemetría).** Las métricas se insertan llevando el identificador del elemento como única referencia al inventario, sin ninguna transacción entre ambos motores; la reconciliación se limita a purgar métricas de elementos dados de baja.
4. **Frontera de atomicidad.** Dentro de MongoDB, un elemento es un documento, y actualizar un documento es una operación atómica. Entre motores no hay atomicidad: si MongoDB escribe pero la sincronización al grafo falla, el desajuste se corrige con la reconciliación, no con una transacción distribuida. Si el negocio exigiera coherencia inmediata, se usaría el patrón outbox: anotar el evento pendiente en la misma escritura de Mongo y procesarlo después.

---

## 6. Diseño de cada base de datos

### 6.1 MongoDB (documentos)

**Base de datos:** `core5g_inventory`. **Colecciones (3):**

| Colección | Contenido | Estrategia de modelado |
|---|---|---|
| `network_functions` | NFs del 5GC, polimórficas por `nf_type` | Documento polimórfico; embebido con referencias |
| `network_elements` | Hardware (servers, switches, storage), polimórfico por `kind` | Documento polimórfico |
| `sites` | Datos de referencia de *sites*/regiones | Referenciado (con resumen embebido) |

#### 6.1.1 Diseño de llaves (`_id` natural, legible y ordenable)

| Colección | Patrón de `_id` | Ejemplos |
|---|---|---|
| `network_functions` | `{site}-{nf_type}-{seq}` | `LIM-AMF-01`, `AQP-UPF-02` |
| `network_elements` | `{site}-{kind_code}-{seq}` | `LIM-SRV-01`, `LIM-SW-01`, `LIM-STG-01` |
| `sites` | código de *site* | `LIM`, `AQP`, `TRU`, `PIU`, `CUZ`, ... |

*Justificación:* claves descriptivas y ordenables (agrupan por *site*), que además servirían si algún día hubiera que repartir la colección por región; se evita el identificador opaco autogenerado (`ObjectId`) para entidades que el NOC nombra a diario.

#### 6.1.2 Diseño de documentos JSON

Todos los documentos comparten un tronco común: el `_id` natural, el campo que dice de qué tipo es el elemento (`nf_type` o `kind`), el nombre y los bloques embebidos `status` (habilitado, modo mantenimiento, estado administrativo) y `location` (site, región, tier y rack). A partir de ahí, cada tipo agrega únicamente sus campos propios, que es donde se aprecia el polimorfismo:

- Una **NF** lleva su `plmn`, su versión de software, sus `endpoints` con las interfaces de referencia que expone (un AMF declara N1, N2, N11 y N12; un UPF declara N3, N4, N6 y N9, con las IPs de sus interfaces), su `capacity` (throughput máximo y, en el caso del UPF, sesiones máximas) y dos referencias: `hosted_on` (el servidor que la aloja) y `nrf_registration` (el NRF donde está registrada).
- Un **servidor de cómputo** guarda su bloque `hardware` (cores, RAM, rol), su bloque `network` con la IP de gestión y el switch al que se conecta (`connected_switch`), y la lista `hosts_nf` con las NFs que aloja.
- Un **switch** guarda `switch_info` (rol leaf o spine, número de puertos y su *uplink*); un nodo de **storage**, su capacidad y tecnología.
- Un **site** es un documento de referencia pequeño: nombre, región, tier, geolocalización, sus racks y, si es Regional o Edge, el Central DC del que depende (`parent_central`).

Los documentos completos pueden examinarse en las colecciones tras ejecutar el generador de datos (`app/seed/generate.py`), que produce exactamente esta estructura.

#### 6.1.3 Decisiones de modelado (embebido vs referenciado)

| Dato | Decisión | Razón |
|---|---|---|
| `status`, `location`, `endpoints`, `capacity` | **Embebido** | Se leen siempre junto al elemento, así todo sale en una sola lectura. |
| `location.site` y `region` | **Denormalizado** (se repite fuera de `sites`) | Los filtros por site y región son constantes; tener el dato a la mano evita ir a otra colección en cada consulta. |
| `hosted_on`, `connected_switch`, `nrf_registration` | **Referenciado** (solo se guarda el `_id`) | Son relaciones, y las relaciones se navegan en el grafo (Neo4j); duplicar aquí su contenido invitaría a que se desincronicen. |

### 6.2 Redis (clave-valor)

**Convención de claves** (espacios de nombres con `:`):

| Patrón de clave | Estructura | Uso | TTL |
|---|---|---|---|
| `status:nf:{nf_id}` | Hash (estado y último aviso) | Estado en vivo de cada NF, alimentado por su latido (*heartbeat*) | 60 s en producción (cada latido renueva); en la demo se simula el latido manualmente |
| `cache:elements:{queryHash}` | String (JSON) | Caché de respuestas del listado | 30 s |
| `ratelimit:{apiKey}:{window}` | Contador | Control de exceso de peticiones a la API (*rate-limiting*) | ventana de 60 s |
| `zset:load:{region}` | Sorted Set (ordenado por uso de CPU) | Ranking de elementos por uso de CPU por región (solo diseño; no se carga en la validación) | no aplica |

*Diseño de llaves:* cada clave se arma con el tipo de dato, la entidad y el identificador, separados por dos puntos; eso evita colisiones, permite listar por prefijo y hace que la clave misma documente su propósito. Se aprovechan las estructuras propias de Redis (Hash, Sorted Set) y la expiración automática (TTL) para los datos pasajeros.

### 6.3 Cassandra (columnar, telemetría)

**Keyspace:** `core5g_metrics`. El diseño va guiado por las consultas: primero se definen las preguntas y las tablas se crean a su medida.

**Consultas objetivo.** *Q1:* la serie de valores de un KPI de un elemento en un rango de tiempo (la que usa la API 2). *Q2:* el último valor de cada KPI de un elemento (la que necesita un dashboard, con respuesta inmediata).

La consulta Q1 la resuelve la tabla `metrics_by_element`. Todos los puntos de un mismo elemento, una misma métrica y un mismo día se guardan juntos, en una sola partición, ordenados del más reciente al más antiguo; pedir un rango de tiempo es entonces leer un tramo contiguo de esa partición. El corte por día evita que una partición crezca sin límite, la compactación interna está afinada para series de tiempo (la estrategia TWCS, en ventanas de un día) y cada punto expira solo a los 30 días. La consulta Q2 la resuelve `latest_metrics`, una tabla pequeña que guarda únicamente el último valor de cada métrica de cada elemento y se sobreescribe con cada inserción. La definición de ambas tablas está en `app/cql/schema.cql`.

**Decisiones que este diseño evidencia:** los datos se reparten parejo entre los nodos, sin que ninguno concentre la carga; lo más reciente queda siempre a la mano, así que consultar los últimos puntos es barato; la tabla operativa y el histórico van separados, cada una afinada para su tipo de lectura; y la retención se administra sola, sin procesos de limpieza.

### 6.4 Neo4j (grafos, topología y análisis de dependencias)

Esta es la parte que el dominio aprovecha mejor: la red 5GC **es** un grafo de dependencias. El diseño sigue los pasos básicos del modelado de bases de grafos: (1) identificar las **consultas** que el sistema debe responder; (2) derivar de ellas las **entidades** (nodos) y **relaciones** (aristas); (3) **mapear** cada consulta de dominio a una consulta *graph-centric* canónica; y (4) **implementarla** con recorridos de relaciones en Cypher. La gestión de infraestructura de red y TI (modelar equipos, servicios y dependencias para entender cómo se propaga una falla) es uno de los casos de uso clásicos de las bases de grafos: es exactamente el nuestro.

#### 6.4.1 Paso 1: consultas que el grafo debe responder

El NOC necesita responder tres preguntas operativas sobre la topología:

- **Q1 (impacto):** si cae un elemento físico (switch o servidor), ¿qué NFs y qué servicios que dependen de ellas pierden servicio?
- **Q2 (cadena de dependencias):** ¿de qué hardware y de qué otras NFs (de su site o de otro) depende una NF dada?
- **Q3 (criticidad):** ¿qué elementos físicos, si fallan, afectan a más NFs? (un ranking para decidir dónde priorizar la redundancia).

#### 6.4.2 Paso 2: entidades y relaciones

**Nodos (labels):** `Site`, `Rack`, `Server`, `Switch`, `Storage`, `NetworkFunction` (con `nf_type`). Cada nodo lleva un `id` igual al `_id` de MongoDB, para poder cruzar el grafo con el inventario.

**Relaciones:**

| Relación | Conecta | Significado |
|---|---|---|
| `IN_RACK` | un Server, Switch o Storage con su Rack | Ubicación física del equipo |
| `AT_SITE` | un Rack con su Site | Jerarquía física del site |
| `CONNECTED_TO` | un Server con su Switch | Conectividad de red del servidor |
| `HOSTED_ON` | una NetworkFunction con su Server | En qué servidor corre cada NF |
| `REGISTERED_IN` | una NetworkFunction con su NRF | Registro en el NRF de su site o del Central DC padre |
| `USES_INTERFACE` (con la interfaz como propiedad) | una NetworkFunction con otra | Dependencia funcional entre NFs: por N11 el AMF depende del SMF, por N4 el UPF depende del SMF (local o del Central DC) y por N12 el AMF depende del AUSF |

**Convención de dirección (decisión de diseño clave).** Las flechas de dependencia van del que necesita al que provee: si A usa una interfaz de B, la relación se orienta de A hacia B y se lee "A depende de B". Gracias a ello las tres consultas quedan simétricas y eficientes: las dependencias de un nodo son sus flechas de salida y el impacto de su caída se lee por sus flechas de entrada. Las dependencias cruzadas entre *sites* (el UPF de un Edge que depende del SMF del Central DC, el AMF Regional que depende del AUSF del Central DC, y el registro de toda NF en el NRF del Central DC padre) son las que hacen que el grafo no sea trivial y que el NRF de Lima emerja como el nodo más crítico.

```mermaid
flowchart LR
  S["Site: LIM (Central, tier 1)"]
  R1["Rack: LIM-R01"]
  SRV["Server: LIM-SRV-01"]
  SW["Switch: LIM-SW-01"]
  AMF["NF: LIM-AMF-01 (AMF)"]
  SMF["NF: LIM-SMF-01 (SMF)"]
  UPF["NF: IQT-UPF-01 (UPF, Edge)"]
  AUSF["NF: LIM-AUSF-01 (AUSF)"]
  NRF["NF: LIM-NRF-01 (NRF)"]
  R1 -->|AT_SITE| S
  SRV -->|IN_RACK| R1
  SW -->|IN_RACK| R1
  SRV -->|CONNECTED_TO| SW
  AMF -->|HOSTED_ON| SRV
  AMF -->|"USES_INTERFACE (N11): depende de"| SMF
  UPF -->|"USES_INTERFACE (N4): depende de (cruzada)"| SMF
  AMF -->|"USES_INTERFACE (N12): depende de"| AUSF
  AMF -->|REGISTERED_IN| NRF
```
*Figura 2. Ejemplo de grafo de topología: la jerarquía física (site, rack y los equipos dentro del rack) y las dependencias lógicas entre NFs, incluida una dependencia cruzada de un Edge hacia el Central DC (IQT-UPF-01 controlado por un SMF de Lima).*

#### 6.4.3 Paso 3: mapeo de las consultas de dominio a consultas de grafo

Cada pregunta del NOC se traduce a una consulta canónica de grafos y se expone como un endpoint REST:

| Consulta de grafo canónica | Consulta de dominio (Cuy Mobile) | Endpoint REST |
|---|---|---|
| ¿Es este vértice un cuello de botella? Si se elimina, ¿qué queda desconectado? | Si cae el switch o servidor X, ¿qué NFs y servicios pierden servicio? | `GET /api/v1/topology/{id}/impact` |
| Recorrido en profundidad desde un vértice (¿a qué se llega desde A y en cuántos saltos?) | ¿De qué hardware y de qué NFs depende una NF, encadenando desde lo local hasta el Central DC? | `GET /api/v1/topology/{id}/dependencies` |
| Centralidad por grado (¿cuántas conexiones inciden en un vértice?) | ¿Qué elementos físicos, si fallan, afectan a más NFs (ranking de criticidad)? | `GET /api/v1/topology/critical-elements` |

#### 6.4.4 Paso 4: implementación en Cypher

Las tres se resuelven con Cypher estándar, sin librerías adicionales, aprovechando que el lenguaje permite recorrer las relaciones de dependencia encadenando hasta tres saltos:

- **Q1 (impacto).** A partir del elemento caído se obtienen las NFs directamente afectadas: las hospedadas en él y, si el caído es un switch, también las hospedadas en los servidores conectados a él. Luego se propaga la falla siguiendo las flechas de dependencia que entran a cada NF caída, hasta tres saltos, lo que responde quién depende de ellas. La respuesta ordena las NFs afectadas según cuántas dependientes arrastran.
- **Q2 (dependencias).** Desde una NF se recorre en el sentido contrario: primero su cadena física (servidor, rack, site) y luego las flechas de dependencia que salen de ella, hasta tres saltos, que devuelven las NFs de las que depende, sean de su propio site o del Central DC.
- **Q3 (criticidad).** Para cada servidor se cuentan las NFs que hospeda y las NFs externas que dependen de ellas (de nuevo hasta tres saltos); la suma de ambas es su puntaje de criticidad y el resultado se entrega como un ranking descendente.

Estas tres consultas completan el diseño de la capa de grafos, que se especifica junto con sus endpoints (sección 8) pero queda como diseño: no forma parte del entorno desplegado (sección 10).

---

## 7. Particionamiento e indexación

### 7.1 MongoDB

**Índices** (campos usados en los filtros y ordenamientos frecuentes; en los índices compuestos, el orden de los campos sigue al de las consultas):

| Colección | Índice | Consulta que acelera |
|---|---|---|
| `network_functions` | `{ nf_type: 1 }` | Filtrar por tipo de NF (RF2) |
| `network_functions` | `{ "location.site": 1, nf_type: 1 }` | Listar NFs de un *site* por tipo (consulta más común) |
| `network_functions` | `{ "status.enabled": 1 }` | Listar NFs activas o inactivas |
| `network_functions` | `{ hosted_on: 1 }` | "Qué corre en este servidor" |
| `network_elements` | `{ kind: 1, "location.site": 1 }` | Hardware por tipo y site |
| `network_elements` | `{ "network.connected_switch": 1 }` | Dependencias de un switch |

**Particionamiento (sharding), como diseño.** Si el inventario creciera hasta necesitar repartirse entre varios servidores, la clave de reparto sería la región (`location.region`). Las consultas del NOC casi siempre filtran por región o por site, así que con esa clave cada consulta cae en una sola parte del reparto, que además refleja la geografía de la red. Se evaluó la alternativa de repartir por un hash del identificador: distribuye más parejo, pero desparrama cada consulta regional por todas las partes, lo que es peor para nuestro patrón de uso. Si una región concentrara demasiada carga, se pasaría a una clave compuesta de región e identificador.

### 7.2 Cassandra

En Cassandra el reparto quedó resuelto en el propio diseño de la tabla: la clave de partición (elemento, métrica y día) distribuye los datos entre los nodos sin que ninguno concentre la carga, y dentro de cada partición los puntos ya están ordenados por tiempo, que es como se consultan. No se usan índices secundarios, que en Cassandra son una mala práctica: cada consulta tiene su tabla.

### 7.3 Redis

Las claves se organizan por prefijos, lo que da una partición lógica. Si hiciera falta escalar, Redis Cluster reparte las claves entre varios nodos de forma automática.

---

## 8. Diseño de las APIs REST

Se diseñan APIs REST agrupadas en cuatro familias (la especificación pide al menos tres), elegidas para que en conjunto se ejerciten los cuatro paradigmas y cada una responda a un requerimiento de negocio. La familia de topología aporta por sí sola tres consultas de grafo (impacto, dependencias y criticidad) y queda como diseño, igual que su motor (sección 10); las demás se implementan, incluido un `POST` que escribe en más de un almacén y materializa la consistencia entre ellos.

### API 1: listado de inventario (documentos y clave-valor)
- **Endpoint:** `GET /api/v1/elements` (requerimiento RF2).
- **Motores:** MongoDB para la consulta y Redis para la caché y el control de peticiones.
- **Parámetros:** `kind`, `nf_type`, `site`, `region`, `status`, `page`, `page_size`.
- **Respuesta:** los documentos que cumplen el filtro, un bloque de paginación y una bandera `cached` que indica si la respuesta salió de la caché de Redis o de MongoDB.

### API 2: telemetría (columnar)
- **Endpoint:** `GET /api/v1/elements/{id}/metrics` (requerimiento RF4).
- **Motores:** Cassandra, con el control de peticiones en Redis.
- **Parámetros:** `metric`, `from`, `to` (fechas en formato ISO-8601).
- **Respuesta:** la serie de puntos (instante y valor) del KPI pedido dentro del rango.

### API 3: topología y análisis de dependencias (grafos)
- **Endpoints:** las tres consultas de grafo de la sección 6.4, todas sobre Neo4j (requerimiento RF5).
  - `GET /api/v1/topology/{id}/impact`: qué se cae si cae este elemento.
  - `GET /api/v1/topology/{id}/dependencies`: de qué depende esta NF.
  - `GET /api/v1/topology/critical-elements`: ranking de criticidad.
- **Respuesta:** en `impact`, las NFs que pierden servicio y, por cada una, las NFs que dependen de ellas con su tipo y su site (incluidas las de otros *sites*, por las dependencias cruzadas); en `dependencies`, la cadena física y las NFs de las que depende la NF consultada; en `critical-elements`, el ranking de servidores por criticidad.

### API 4: alta de un elemento, con escritura en tres motores
- **Endpoint:** `POST /api/v1/elements` (requerimiento RF1).
- **Motores:** MongoDB (la escritura), Redis (la invalidación de caché) y, en el diseño, Neo4j (la actualización del grafo).
- Materializa en una sola operación la consistencia entre motores de la sección 5.3: escribe en la fuente de verdad del inventario y borra la entrada de caché; el diseño contempla además reflejar el cambio en el grafo con la operación que no duplica. Como el `id` lo pone el cliente, reintentar el mismo `POST` no crea el elemento dos veces; ese cuidado se aborda explícitamente porque, por definición, un POST repetido sí duplicaría.
- **Cuerpo y respuesta:** el cliente envía el `id`, el tipo y la ubicación del elemento; la API confirma con `201 Created` y devuelve el documento creado.

**Códigos HTTP.** Se cuidan los estados: `201 Created` en el alta; `404 Not Found` cuando el `id` no existe; `400 Bad Request` en parámetros inválidos; `429 Too Many Requests` al exceder el límite de peticiones. Las URIs usan sustantivos, la versión va en la ruta (`/api/v1/`) y las respuestas paginadas tienen valores por defecto.

**Documentación.** Las APIs se documentan en una referencia concisa (`docs/API_Documentation.md`) con los parámetros de petición y respuesta de cada endpoint y un ejemplo ejecutable. Complementariamente, la implementación genera de forma automática la especificación OpenAPI 3 a partir de los esquemas de entrada y salida declarados en el código, disponible como `openapi.json` y navegable en `/swagger-ui`.

---

## 9. Implementación de las APIs

### 9.1 Stack tecnológico

Las APIs están escritas en **Python 3.11** con **Flask** y **flask-smorest**, que genera automáticamente la documentación OpenAPI/Swagger que exige la especificación; **marshmallow** valida las entradas y salidas. La conexión a cada motor usa su driver oficial (pymongo, redis, cassandra-driver). Las dependencias se instalan en un entorno virtual estándar (`pip install -r requirements.txt`) y los motores desplegados (MongoDB, Cassandra y Redis) se levantan con Docker Compose.

### 9.2 Estructura del proyecto

```
app/
├── docker-compose.yml          # Mongo RS (3), anillo Cassandra (3) y Redis
├── requirements.txt            # dependencias (pip)
├── app/
│   ├── __init__.py             # create_app(), OpenAPI, blueprints
│   ├── config.py
│   ├── db/                     # mongo.py, redis_client.py, cassandra_client.py
│   ├── schemas/                # marshmallow (OpenAPI)
│   ├── resources/              # elements.py (GET+POST), metrics.py
│   └── common/                 # cache.py, ratelimit.py, pagination.py
├── seed/generate.py            # datos sintéticos (Mongo y Cassandra)
└── cql/                        # DDL de referencia
```

### 9.3 Validación

El entorno levanta los motores con `docker compose up`, materializando las decisiones distribuidas del diseño: MongoDB como *replica set* de 3 nodos y Cassandra como anillo de 3 nodos, mientras que Redis corre en un nodo; la capa de grafos queda declarada como diseño en la sección 10. Se cargan datos sintéticos con `seed/generate.py` y se prueban las APIs con `curl`. No es un entorno de producción: su fin es demostrar que el diseño es ejecutable y que la implementación no lo contradice. La evidencia de esta validación (las respuestas de cada API sobre el entorno levantado) se muestra en vivo durante la exposición del trabajo.

---

## 10. Arquitectura de despliegue distribuido

El principio que rige esta sección es que la **implementación debe materializar el diseño, no contradecirlo**: las decisiones del lado del CAP (sección 5.2) se llevan, donde corresponde, a contenedores Docker a escala mínima, sin pretender un despliegue de producción. La siguiente tabla distingue lo que se materializa de lo que queda como diseño y por qué.

| Motor | Lado CAP | Despliegue en este trabajo | Estado |
|---|---|---|---|
| **MongoDB** | **CP** | Replica set `rs0` de 3 nodos; las escrituras se confirman con la mayoría (2 de 3). Si el grupo se parte, la minoría deja de aceptar escrituras. | **Materializado** (Docker) |
| **Cassandra** | **AP** | Anillo de 3 nodos con cada dato copiado en los tres; las operaciones se confirman con 2 de 3 (`QUORUM`). Los nodos arrancan de uno en uno, como pide Cassandra. | **Materializado** (Docker) |
| **Neo4j** | **CP** | No se despliega en este entorno. El diseño contempla un nodo único con transacciones ACID, consistente por construcción; su versión en clúster es de pago (Enterprise). | Queda como diseño |
| **Redis** | **AP** (efímero) | Nodo único. Por su rol pasajero (caché, control de peticiones, heartbeats) el nodo único valida los patrones sin contradecir el diseño. | Materializado en 1 nodo; el clúster queda como diseño |

**Escalabilidad a producción (diseño).** Más allá de lo materializado, en producción MongoDB se repartiría por región entre varios grupos de réplicas (*sharded cluster*), Cassandra sumaría nodos al anillo por *datacenter*, Neo4j pasaría a su clúster causal (Enterprise) y Redis a Redis Cluster o Sentinel.

**Consistencia entre bases** (sección 5.3): la caché se invalida al escribir en el inventario, y el grafo se actualiza con operaciones repetibles más una reconciliación por lotes.

---

## 11. Datos sintéticos y validación

El script `seed/generate.py` genera siempre los mismos datos (usa una semilla fija): 14 *sites* en tres niveles (2 Central, 3 Regional y 9 Edge) con sus *racks*; 44 elementos de hardware (23 de ellos servidores, más switches y storage) y 40 NFs (plano de control completo en el nivel Central; AMF, SMF y UPF en el Regional; solo UPF en el Edge) con sus relaciones, incluidas las dependencias cruzadas entre *sites*; y la telemetría en Cassandra (4 KPIs por servidor, un punto por minuto durante el periodo configurado, con forma de onda más un ruido aleatorio para que parezca real).

Redis no se precarga porque su contenido es pasajero por diseño: la caché y los contadores de peticiones los genera la propia API al usarse, y los latidos de vida los emitiría cada equipo monitoreado, así que en la demostración se simulan a mano con un par de comandos de Redis. No se usa data real: la sintética basta para validar las APIs y demostrar el comportamiento del diseño. La carga del seed se deja lista antes de exponer (se puede volver a ejecutar sin duplicar nada, así que incluso puede correrse en vivo para mostrar sus conteos).

---

## 12. Conclusiones

1. El inventario y la observabilidad de un 5GC son un caso que pide persistencia políglota casi por sí solo: cuatro necesidades con patrones de acceso distintos que terminan calzando con los cuatro paradigmas NoSQL clásicos.
2. Decidir el lado del CAP motor por motor (CP para el inventario y la topología, AP para la telemetría y el caché) y sostener la consistencia entre almacenes con idempotencia y reconciliación, en lugar de un two-phase commit, nos sirvió para aterrizar la teoría de ACID frente a BASE y el teorema CAP en algo concreto.
3. El grueso del aporte está en el modelamiento: documentos polimórficos, el corte por tiempo en la tabla de telemetría, el grafo de dependencias y el diseño de llaves en Redis. La implementación viene a confirmar que ese diseño se puede ejecutar, sin pretender ser un sistema de producción.
4. Las APIs documentadas con OpenAPI/Swagger muestran cómo se integran los motores detrás de una interfaz común.

---

## 13. Bibliografía

- Harrison, G. (2015). *Next Generation Databases: NoSQL, NewSQL, and Big Data*. Apress.
- Sullivan, D. (2015). *NoSQL for Mere Mortals*. Addison-Wesley Professional.
- Meier, A., & Kaufmann, M. (2019). *SQL & NoSQL Databases: Models, Languages, Consistency Options and Architectures for Big Data Management*. Springer Vieweg.
- Mendes, F. C., Sarna, P., Emelyanov, P., & Dunlop, C. (2023). *Database Performance at Scale*. Apress Open.
- Brewer, E. (2000). *Towards Robust Distributed Systems* (CAP Theorem). PODC Keynote.
- 3GPP / Elsevier. *5G & 5G-Advanced*. (ISBN 978-0-443-13174-5).
- 3GPP / Elsevier. *The Core Network for 5G Advanced*. (ISBN 978-0-443-29189-0).
- Documentación oficial: MongoDB, Redis, Apache Cassandra, Neo4j, Flask, flask-smorest, OpenAPI.

---

## 14. Glosario

| Término | Definición |
|---|---|
| **NoSQL** | Familia de sistemas de datos no relacionales orientados a escalabilidad y flexibilidad de esquema. |
| **ACID** | Atomicidad, Consistencia, Aislamiento, Durabilidad (consistencia fuerte). |
| **BASE** | Basically Available, Soft state, Eventually consistent (consistencia eventual). |
| **CAP** | Teorema: ante partición, un sistema distribuido elige entre Consistencia y Disponibilidad. |
| **2PC** | Two-phase commit: protocolo de *commit* atómico distribuido (bloqueante). |
| **Persistencia políglota** | Uso de varios motores de datos especializados en un mismo sistema. |
| **Sharding** | Particionamiento horizontal de datos entre varios nodos. |
| **Cache-aside** | Patrón de caché: la aplicación consulta la caché y, ante *miss*, la fuente de verdad. |
| **TTL** | *Time To Live*: tiempo tras el cual un dato expira automáticamente. |
| **Wide-column** | Modelo columnar con filas dispersas agrupadas en *column families*. |
| **TWCS** | TimeWindowCompactionStrategy: compactación de Cassandra optimizada para series temporales. |
| **5GC** | 5G Core: red núcleo de 5G. |
| **SBA** | Service-Based Architecture: arquitectura de servicios del 5GC. |
| **NF** | Network Function: función de red (AMF, SMF, UPF, etc.). |
| **NRF** | NF Repository Function: registro/descubrimiento de NFs. |
| **PLMN** | Public Land Mobile Network (identificada por MCC+MNC). |
| **KPI** | Key Performance Indicator (métrica de desempeño). |
| **NOC** | Network Operations Center (centro de operaciones de red). |

---

*Fin del informe.*
