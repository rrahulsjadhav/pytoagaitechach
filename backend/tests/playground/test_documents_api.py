import unittest

from documents_api import create_app
from fastapi.testclient import TestClient


class DocumentsAPITests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(create_app(), base_url="http://localhost:8000")
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_list_documents_returns_200_and_honors_limit(self) -> None:
        self.client.post(
            "/documents",
            json={"title": "First", "content": "First document"},
        )
        self.client.post(
            "/documents",
            json={"title": "Second", "content": "Second document"},
        )

        response = self.client.get("/documents?limit=1")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([document["title"] for document in response.json()], ["First"])

    def test_create_document_returns_201(self) -> None:
        response = self.client.post(
            "/documents",
            json={"title": "Guide", "content": "Getting started"},
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.json(),
            {
                "id": 1,
                "title": "Guide",
                "content": "Getting started",
            },
        )

    def test_get_missing_document_returns_404(self) -> None:
        response = self.client.get("/documents/999")

        self.assertEqual(response.status_code, 404)

    def test_invalid_limits_return_422(self) -> None:
        for limit in (0, 101):
            with self.subTest(limit=limit):
                response = self.client.get(f"/documents?limit={limit}")
                self.assertEqual(response.status_code, 422)

    def test_swagger_ui_and_openapi_schema_are_available(self) -> None:
        docs_response = self.client.get("/docs")
        schema_response = self.client.get("/openapi.json")

        self.assertEqual(docs_response.status_code, 200)
        self.assertIn("swagger-ui", docs_response.text)
        self.assertEqual(schema_response.status_code, 200)
        schema = schema_response.json()
        self.assertEqual(schema["info"]["title"], "Playground Documents API")
        self.assertEqual(
            schema["paths"]["/documents"]["get"]["summary"], "List documents"
        )

    def test_duplicate_title_returns_409(self) -> None:
        payload = {"title": "Guide", "content": "Getting started"}
        self.client.post("/documents", json=payload)

        response = self.client.post("/documents", json=payload)

        self.assertEqual(response.status_code, 409)

    def test_mcp_tools_are_available_and_share_the_document_store(self) -> None:
        headers = {"Accept": "application/json, text/event-stream"}
        initialize_response = self.client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "playground-test", "version": "1.0"},
                },
            },
        )
        self.assertEqual(initialize_response.status_code, 200)

        tools_response = self.client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        self.assertEqual(tools_response.status_code, 200)
        tool_names = {tool["name"] for tool in tools_response.json()["result"]["tools"]}
        self.assertEqual(
            tool_names,
            {"list_documents", "get_document", "create_document"},
        )

        create_response = self.client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "create_document",
                    "arguments": {
                        "title": "Created through MCP",
                        "content": "Shared with REST",
                    },
                },
            },
        )
        self.assertEqual(create_response.status_code, 200)
        self.assertFalse(create_response.json()["result"]["isError"])
        self.assertEqual(
            self.client.get("/documents/1").json()["title"],
            "Created through MCP",
        )

        for request_id, tool_name, arguments in (
            (4, "get_document", {"document_id": 1}),
            (5, "list_documents", {"limit": 1}),
        ):
            with self.subTest(tool=tool_name):
                tool_response = self.client.post(
                    "/mcp",
                    headers=headers,
                    json={
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "method": "tools/call",
                        "params": {"name": tool_name, "arguments": arguments},
                    },
                )
                self.assertEqual(tool_response.status_code, 200)
                self.assertFalse(tool_response.json()["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
