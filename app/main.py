import os
import time
import asyncio
from typing import List, Dict, Any
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import httpx
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

API_KEY = os.getenv("API_FOOTBALL_KEY", "")
APP_VERSION = os.getenv("APP_VERSION", "v1")

app = FastAPI(title="Release Radar — Football")

templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))

static_path = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=static_path), name="static")

# Prometheus metrics
REQ_COUNTER = Counter("release_radar_requests_total", "Total HTTP requests", ["method", "endpoint", "status"])
REQ_LATENCY = Histogram("release_radar_request_latency_seconds", "Request latency seconds", ["endpoint"])
VERSION_GAUGE = Gauge("release_radar_version", "App version gauge")
WS_CLIENTS = Gauge("release_radar_active_ws_clients", "Active websocket clients")
NEW_MATCHES = Counter("release_radar_new_matches_total", "New matches discovered")

# set version gauge
VERSION_GAUGE.set(1 if APP_VERSION == "v1" else 2)

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active_connections.append(ws)
        WS_CLIENTS.inc()

    def disconnect(self, ws: WebSocket):
        try:
            self.active_connections.remove(ws)
            WS_CLIENTS.dec()
        except ValueError:
            pass

    async def broadcast(self, message: Dict[str, Any]):
        living = []
        for conn in list(self.active_connections):
            try:
                await conn.send_json(message)
                living.append(conn)
            except Exception:
                pass
        self.active_connections = living

manager = ConnectionManager()

async def fetch_live_matches():
    """Fetch live or today's matches from API-Football"""
    if not API_KEY:
        return {"response": []}
    url = "https://v3.football.api-sports.io/fixtures"
    params = {"date": time.strftime("%Y-%m-%d"), "live": "all", "timezone": "UTC"}
    headers = {"x-apisports-key": API_KEY}
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(url, params=params, headers=headers)
        if r.status_code == 200:
            return r.json()
        return {"response": []}

# Routes
@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    start = time.time()
    REQ_COUNTER.labels(method="GET", endpoint="/", status="200").inc()
    REQ_LATENCY.labels(endpoint="/").observe(time.time() - start)
    return templates.TemplateResponse("index.html", {"request": request, "app_version": APP_VERSION})

@app.get("/matches", response_class=HTMLResponse)
async def matches_page(request: Request):
    start = time.time()
    data = await fetch_live_matches()
    matches = data.get("response", [])
    REQ_COUNTER.labels(method="GET", endpoint="/matches", status="200").inc()
    REQ_LATENCY.labels(endpoint="/matches").observe(time.time() - start)
    return templates.TemplateResponse("matches.html", {"request": request, "matches": matches, "app_version": APP_VERSION})

@app.get("/api/matches", response_class=JSONResponse)
async def api_matches():
    start = time.time()
    data = await fetch_live_matches()
    REQ_COUNTER.labels(method="GET", endpoint="/api/matches", status="200").inc()
    REQ_LATENCY.labels(endpoint="/api/matches").observe(time.time() - start)
    return JSONResponse(data)

@app.get("/health")
async def health():
    return JSONResponse({"status": "UP"})

@app.get("/version")
async def version():
    return JSONResponse({"version": APP_VERSION})

@app.get("/metrics")
async def metrics():
    resp = generate_latest()
    return PlainTextResponse(resp, media_type=CONTENT_TYPE_LATEST)

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            data = await ws.receive_text()
            # echo back for demo/control
            await ws.send_json({"echo": data})
    except WebSocketDisconnect:
        manager.disconnect(ws)

# Background poller: broadcast new matches around the day
@app.on_event("startup")
async def startup_poll():
    app.state.bg_task = asyncio.create_task(bg_worker())

async def bg_worker():
    seen = set()
    while True:
        try:
            data = await fetch_live_matches()
            for item in data.get("response", []):
                fixture = item.get("fixture") or {}
                fid = fixture.get("id")
                if fid and fid not in seen:
                    seen.add(fid)
                    NEW_MATCHES.inc()
                    # broadcast to connected clients
                    await manager.broadcast({
                        "type": "new_match",
                        "fixture": {
                            "id": fid,
                            "date": fixture.get("date"),
                            "status": fixture.get("status"),
                            "league": item.get("league"),
                            "teams": item.get("teams"),
                            "goals": item.get("goals")
                        }
                    })
            await asyncio.sleep(30)  # poll interval
        except Exception:
            await asyncio.sleep(10)
