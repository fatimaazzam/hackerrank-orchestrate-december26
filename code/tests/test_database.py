
from code.data.database import Database


database = Database("dataset/case_scopes.sqlite")

scopes = database.fetch_all(
    "SELECT * FROM case_scopes WHERE case_id = ?",
    ("case_36",)
)

for scope in scopes:
    print(scope)

database = Database("dataset/ab_tests.sqlite")

tests = database.fetch_all(
    "SELECT * FROM ab_tests LIMIT 10"
)

for test in tests:
    print(test)