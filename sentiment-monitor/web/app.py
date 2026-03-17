"""FastAPI Web仪表盘"""

import json
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from storage.database import (
    get_all_monitored_items, get_recent_snapshots, get_item_comments,
    get_recent_notifications, get_snapshots_for_chart,
)

app = FastAPI(title="B站舆情监控")

BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

static_dir = BASE_DIR / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    items = get_all_monitored_items()
    notifications = get_recent_notifications(limit=10)
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "items": items,
        "notifications": notifications,
    })


@app.get("/api/items")
async def api_items():
    items = get_all_monitored_items()
    for item in items:
        snapshots = get_recent_snapshots(item["id"], limit=1)
        if snapshots:
            item["latest_snapshot"] = snapshots[0]
    return {"items": items}


@app.get("/api/sentiment/{item_id}")
async def api_sentiment(item_id: str):
    snapshots = get_snapshots_for_chart(item_id, limit=50)
    return {"item_id": item_id, "snapshots": snapshots}


@app.get("/api/comments/{item_id}")
async def api_comments(item_id: str, limit: int = 50):
    comments = get_item_comments(item_id, limit=limit)
    return {"item_id": item_id, "comments": comments}


@app.get("/api/notifications")
async def api_notifications(limit: int = 20):
    notifications = get_recent_notifications(limit=limit)
    return {"notifications": notifications}
