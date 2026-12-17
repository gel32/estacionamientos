import pytest

from app import create_app
from app.extensions import db


@pytest.fixture
def app():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test",
        "ADMIN_PASSWORD": "secreto",
        "PAYMENT_MODE": "simulated",
        "RATE_PER_MINUTE": 30,
        "BASE_URL": "",
        # Independiente del .env local: cada test activa la verificación si la necesita.
        "IDENTITY_MODE": "off",
        "VEHICLE_LOOKUP_MODE": "off",
    })
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()
