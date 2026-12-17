"""Las consultas del ORM deben ser válidas también en SQL Server.

Los tests corren sobre SQLite, que acepta cosas que SQL Server rechaza (p. ej.
"is_open IS 0"). Aquí se capturan las consultas reales del flujo y se compilan
con el dialecto de SQL Server.
"""
import re

import pytest
from sqlalchemy import event
from sqlalchemy.dialects import mssql
from sqlalchemy.orm import Session

from app.extensions import db

# SQL Server no acepta "IS 0", "IS 1", "IS true"... con columnas BIT (IS NULL sí es válido).
BOOLEAN_IS = re.compile(r"\bIS\s+(NOT\s+)?(0|1|true|false)\b", re.IGNORECASE)


@pytest.fixture
def captured_statements(app):
    statements = []

    def capture(orm_execute_state):
        statements.append(orm_execute_state.statement)

    event.listen(Session, "do_orm_execute", capture)
    yield statements
    event.remove(Session, "do_orm_execute", capture)


def test_queries_compile_for_sql_server(client, captured_statements):
    dialect = mssql.dialect()
    # Flujo que ejercita listados públicos y del panel (activas, cerradas hoy, transferencias).
    client.post("/checkin", data={"plate": "BBCD12", "rut": "11.111.111-1"})
    client.post("/checkout", data={"plate": "BBCD12"})
    client.post("/admin/login", data={"password": "secreto"})
    assert client.get("/admin").status_code == 200
    assert client.get("/admin/api/activas").status_code == 200

    assert captured_statements, "no se capturaron consultas"
    for stmt in captured_statements:
        sql = str(stmt.compile(dialect=dialect))
        assert not BOOLEAN_IS.search(sql), f"SQL no válido en SQL Server:\n{sql}"
    db.session.rollback()
