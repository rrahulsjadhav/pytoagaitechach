"""Standalone in-memory document API for the playground."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, status
from mcp.server import MCPServer
from pydantic import BaseModel, Field


class DocumentCreate(BaseModel):
    title: str = Field(
        min_length=1,
        description="Unique document title.",
        examples=["Getting started"],
    )
    content: str = Field(
        min_length=1,
        description="Document text.",
        examples=["Welcome to the documents API."],
    )


class Document(DocumentCreate):
    id: int


class DuplicateDocumentTitleError(ValueError):
    """Raised when a document title already exists."""


class InMemoryDocumentStore:
    """Store documents in a process-local dictionary."""

    def __init__(self) -> None:
        self._documents: dict[int, Document] = {}
        self._next_id = 1

    def list_documents(self, limit: int) -> list[Document]:
        return list(self._documents.values())[:limit]

    def get_document(self, document_id: int) -> Document | None:
        return self._documents.get(document_id)

    def create_document(self, document: DocumentCreate) -> Document:
        if any(
            existing.title == document.title for existing in self._documents.values()
        ):
            raise DuplicateDocumentTitleError(document.title)

        created = Document(
            id=self._next_id,
            title=document.title,
            content=document.content,
        )
        self._documents[created.id] = created
        self._next_id += 1
        return created


def create_app(store: InMemoryDocumentStore | None = None) -> FastAPI:
    """Create an API instance with its own in-memory store by default."""
    document_store = store if store is not None else InMemoryDocumentStore()

    mcp_server = MCPServer(
        name="playground-documents",
        instructions="Use these tools to list, retrieve, and create documents.",
        version="1.0.0",
    )

    @mcp_server.tool(name="list_documents")
    def mcp_list_documents(limit: int = 10) -> list[dict[str, int | str]]:
        """List up to 100 documents. The limit must be between 1 and 100."""
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        return [
            document.model_dump() for document in document_store.list_documents(limit)
        ]

    @mcp_server.tool(name="get_document")
    def mcp_get_document(document_id: int) -> dict[str, int | str]:
        """Get a document by ID."""
        document = document_store.get_document(document_id)
        if document is None:
            raise ValueError(f"Document {document_id} was not found")
        return document.model_dump()

    @mcp_server.tool(name="create_document")
    def mcp_create_document(title: str, content: str) -> dict[str, int | str]:
        """Create a document with a unique title."""
        try:
            document = document_store.create_document(
                DocumentCreate(title=title, content=content)
            )
        except DuplicateDocumentTitleError as error:
            raise ValueError(
                "A document with this title already exists (409 Conflict)"
            ) from error
        return document.model_dump()

    mcp_app = mcp_server.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=True,
        stateless_http=True,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(
        title="Playground Documents API",
        description=(
            "Create and retrieve documents stored in memory. "
            "Document data is reset when the application restarts."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    @app.get(
        "/documents",
        response_model=list[Document],
        summary="List documents",
        description="Return up to `limit` documents from the in-memory store.",
        tags=["Documents"],
    )
    def list_documents(
        limit: int = Query(default=10, ge=1, le=100),
    ) -> list[Document]:
        return document_store.list_documents(limit)

    @app.get(
        "/documents/{document_id}",
        response_model=Document,
        summary="Get a document",
        description="Retrieve one document by its ID.",
        responses={404: {"description": "Document not found"}},
        tags=["Documents"],
    )
    def get_document(document_id: int) -> Document:
        document = document_store.get_document(document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found",
            )
        return document

    @app.post(
        "/documents",
        response_model=Document,
        status_code=status.HTTP_201_CREATED,
        summary="Create a document",
        description="Create a document. Titles must be unique.",
        responses={409: {"description": "A document with this title already exists"}},
        tags=["Documents"],
    )
    def create_document(document: DocumentCreate) -> Document:
        try:
            return document_store.create_document(document)
        except DuplicateDocumentTitleError as error:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A document with this title already exists",
            ) from error

    app.mount("/", app=mcp_app)
    return app


app = create_app()
