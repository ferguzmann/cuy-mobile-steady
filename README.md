# Cuy Mobile: inventario y observabilidad de una red 5G Core

Arquitectura políglota NoSQL (MongoDB, Cassandra y Redis) con APIs REST en Flask.
El informe, la documentación de las APIs y las slides están en `docs/`.

## Despliegue

```bash
cd app
docker compose up -d        # Cassandra tarda varios minutos; esperar a que los 3 nodos queden healthy
docker compose ps

cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python seed/generate.py     # carga los datos sinteticos
flask --app app run         # API en http://localhost:5000/swagger-ui
```

## Apagado

```bash
docker compose down         # detiene los contenedores (agregar -v para borrar tambien los datos)
```
