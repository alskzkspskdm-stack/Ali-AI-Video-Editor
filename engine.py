import os
import secrets
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Ali AI Video Engine")

ENGINE_API_KEY = os.getenv("ENGINE_API_KEY")


class VideoRequest(BaseModel):
    prompt: str
    duration: int = 60
    style: str = "cinematic"


@app.get("/")
async def home():
    return {
        "status": "online",
        "engine": "Ali AI Video Engine"
    }


@app.post("/generate")
async def generate_video(
    request: VideoRequest,
    x_api_key: str = Header(default="")
):
    if not ENGINE_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Engine API key is not configured"
        )

    if not secrets.compare_digest(x_api_key, ENGINE_API_KEY):
        raise HTTPException(status_code=401, detail="Unauthorized")

    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt is required")

    return {
        "status": "waiting_for_provider",
        "message": "Video generation provider is not connected yet",
        "prompt": request.prompt,
        "duration": request.duration,
        "style": request.style
    }
