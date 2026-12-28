"""Prints the OpenAPI document that packages/api-client is generated from."""

import json

from howsure.main import app

if __name__ == "__main__":
    print(json.dumps(app.openapi(), indent=2))
