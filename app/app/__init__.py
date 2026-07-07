"""Application factory (flask-smorest).

Crea la app Flask, configura OpenAPI/Swagger y registra los blueprints de las APIs.
Ejecutar en desarrollo:  flask --app app run --debug  (con el venv activado)
Swagger UI:              http://localhost:5000/swagger-ui
"""
from flask import Flask
from flask_smorest import Api

from app.config import Config


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    api = Api(app)

    # Registro de los blueprints (cada uno = una API REST)
    from app.resources.elements import blp as elements_blp
    from app.resources.metrics import blp as metrics_blp

    api.register_blueprint(elements_blp)
    api.register_blueprint(metrics_blp)

    return app
