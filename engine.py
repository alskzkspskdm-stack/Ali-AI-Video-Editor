
import os
import secrets
import logging

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

# إعداد التطبيق
app = FastAPI(title="Ali AI Video Engine")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ali_ai")

MAGIC_HOUR_API_KEY = os.getenv("MAGIC_HOUR_API_KEY")
ENGINE_API_KEY = os.getenv("ENGINE_API_KEY")

API_URL = "https://api.magichour.ai"


# بيانات طلب الفيديو
class VideoRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    duration: int = Field(default=5, ge=1, le=60)


# التحقق من مفتاح حماية المحرك
def verify_engine_key(key: str):
    if not ENGINE_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="ENGINE_API_KEY is not configured"
        )

    if not secrets.compare_digest(key, ENGINE_API_KEY):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized"
        )


# تجهيز الاتصال بـ Magic Hour
def get_magic_headers():
    if not MAGIC_HOUR_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="MAGIC_HOUR_API_KEY is not configured"
        )

    return {
        "Authorization": f"Bearer {MAGIC_HOUR_API_KEY}",
        "Content-Type": "application/json"
    }


# الصفحة الرئيسية
@app.get("/")
async def home():
    return {
        "status": "online",
        "engine": "Ali AI Video Engine",
        "provider": "Magic Hour"
    }


# إنشاء فيديو
@app.post("/generate")
async def generate_video(
    request: VideoRequest,
    x_api_key: str = Header(default="")
):
    verify_engine_key(x_api_key)

    headers = get_magic_headers()

    payload = {
        "end_seconds": float(request.duration),
        "style": {
            "prompt": request.prompt
        },
        "aspect_ratio": "16:9",
        "audio": False,
        "model": "ltx-2.5",
        "resolution": "480p",
        "name": "Ali AI Video"
    }

    try:
        async with httpx.AsyncClient(timeout=90) as client:
            response = await client.post(
                f"{API_URL}/v1/text-to-video",
                headers=headers,
                json=payload
            )

        if response.status_code >= 400:
            logger.error(
                "Magic Hour error: %s",
                response.status_code
            )

            raise HTTPException(
                status_code=response.status_code,
                detail=response.text[:1000]
            )

        result = response.json()

        return {
            "status": "submitted",
            "message": "Video generation request submitted",
            "project": result
        }

    except httpx.RequestError:
        logger.exception("Magic Hour connection error")

        raise HTTPException(
            status_code=502,
            detail="Could not connect to Magic Hour"
        )

    except ValueError:
        raise HTTPException(
            status_code=502,
            detail="Invalid response from Magic Hour"
        )


# متابعة حالة الفيديو
@app.get("/status/{project_id}")
async def video_status(
    project_id: str,
    x_api_key: str = Header(default="")
):
    verify_engine_key(x_api_key)

    headers = get_magic_headers()

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.get(
                f"{API_URL}/v1/video-projects/{project_id}",
                headers=headers
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=response.status_code,
                detail=response.text[:1000]
            )

        return response.json()

    except httpx.RequestError:
        logger.exception("Status connection error")

        raise HTTPException(
            status_code=502,
            detail="Could not check video status"
        )

    except ValueError:
        raise HTTPException(
            status_code=502,
            detail="Invalid status response"
        )
