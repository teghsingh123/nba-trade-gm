"""Print the Postgres SQL your models would create. Doesn't touch the database.

Run from the backend folder:  uv run python -m scripts.show_ddl
"""

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from app import models  # noqa: F401  (importing registers the tables on Base)
from app.db import Base

dialect = postgresql.dialect()

for table in Base.metadata.sorted_tables:  # sorted so FKs come after their targets
    print(str(CreateTable(table).compile(dialect=dialect)).strip() + ";")
    for index in table.indexes:
        print(str(CreateIndex(index).compile(dialect=dialect)) + ";")
    print()
