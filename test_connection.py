import os
from neo4j import GraphDatabase
from dotenv import load_dotenv

load_dotenv()

URI = os.getenv("COGNODB_URI")
USERNAME = os.getenv("COGNODB_USERNAME")
PASSWORD = os.getenv("COGNODB_PASSWORD")

print("URI:", repr(URI))
print("USERNAME:", repr(USERNAME))
driver = GraphDatabase.driver(
    URI,
    auth=(USERNAME, PASSWORD)
)

try:
    driver.verify_connectivity()
    print("✅ Connected to CognoDB successfully!")

    result = driver.execute_query(
        "RETURN 'Hello from CognoDB!' AS message"
    )

    print(result.records[0]["message"])

finally:
    driver.close()