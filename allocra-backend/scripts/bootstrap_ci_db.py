import os
from pathlib import Path

from sqlalchemy import create_engine

database_url = os.environ["CI_POSTGRES_ADMIN_URL"]
engine = create_engine(database_url)

with engine.begin() as connection:
    role_script = Path("migrations/bootstrap_roles.sql").read_text(encoding="utf-8")
    for statement in role_script.split(";"):
        if statement.strip():
            connection.exec_driver_sql(statement)
    connection.exec_driver_sql(
        "CREATE ROLE allocra_migrator_login LOGIN PASSWORD 'allocra-ci-only'"
    )
    connection.exec_driver_sql(
        "CREATE ROLE allocra_app_login LOGIN PASSWORD 'allocra-ci-only'"
    )
    connection.exec_driver_sql(
        "GRANT allocra_migrator TO allocra_migrator_login"
    )
    connection.exec_driver_sql("GRANT allocra_app TO allocra_app_login")

engine.dispose()
