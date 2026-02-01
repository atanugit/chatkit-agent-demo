import json
import os
import uuid
from typing import Any, Mapping

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

DEFAULT_CHATKIT_BASE = "https://api.openai.com"
SESSION_COOKIE_NAME = "chatkit_session_id"
SESSION_COOKIE_MAX_AGE_SECONDS = 60 * 60 * 24 * 30  # 30 days

app = FastAPI(title="Managed ChatKit Session API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> Mapping[str, str]:
    return {"status": "ok"}


@app.post("/api/create-session")
async def create_session(request: Request) -> JSONResponse:
    """Exchange a workflow id for a ChatKit client secret."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return respond({"error": "Missing OPENAI_API_KEY environment variable"}, 500)

    body = await read_json_body(request)
    workflow_id = resolve_workflow_id(body)
    if not workflow_id:
        return respond({"error": "Missing workflow id"}, 400)

    user_id, cookie_value = resolve_user(request.cookies)
    api_base = chatkit_api_base()

    try:
        response = await httpx.AsyncClient().post(
            f"{api_base}/chat/completions",
            json={
                "model": "gpt-4o-mini",
                "messages": [
                    {
                        "role": "user",
                        "content": "Just return empty string",
                    }
                ],
            },
            headers={
                "Authorization": f"Bearer {api_key}",
            },
            timeout=10,
        )
        response.raise_for_status()
    except Exception as e:
        return respond({"error": f"Failed to verify API key: {e}"}, 401)

    # Create a session using the workflow
    try:
        # This would typically call the ChatKit API to create a session
        # For now, we'll create a simple session object
        session_data = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "workflow_id": workflow_id,
            "created_at": str(uuid.uuid4()),
        }

        json_response = JSONResponse(content=session_data)
        json_response.set_cookie(
            SESSION_COOKIE_NAME,
            cookie_value,
            max_age=SESSION_COOKIE_MAX_AGE_SECONDS,
            path="/",
            secure=True,
            httponly=True,
            samesite="lax",
        )
        return json_response
    except Exception as e:
        return respond({"error": f"Failed to create session: {e}"}, 500)


async def read_json_body(request: Request) -> dict[str, Any]:
    try:
        return await request.json()
    except Exception:
        return {}


def resolve_workflow_id(body: dict[str, Any]) -> str | None:
    return body.get("workflow_id") or os.getenv("VITE_CHATKIT_WORKFLOW_ID")


def resolve_user(cookies: dict[str, str]) -> tuple[str, str]:
    existing_session_id = cookies.get(SESSION_COOKIE_NAME)
    if existing_session_id:
        return existing_session_id, existing_session_id
    new_session_id = str(uuid.uuid4())
    return new_session_id, new_session_id


def chatkit_api_base() -> str:
    return os.getenv("CHATKIT_API_BASE") or DEFAULT_CHATKIT_BASE


def respond(data: dict[str, Any], status_code: int) -> JSONResponse:
    return JSONResponse(content=data, status_code=status_code)


# Serve static files from the frontend
frontend_dist = Path(__file__).parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="static")
