from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import json
from typing import List

app = FastAPI(title="Smart Traffic Pro API")

# Shared state for simulation frames and commands
class SimulationManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self.latest_frame = {"vehicles": [], "tlc": {}}
        self.command_queue = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except:
                self.disconnect(connection)

    def update_frame(self, frame_data: dict):
        self.latest_frame = frame_data

    def add_command(self, command: dict):
        self.command_queue.append(command)

    def get_commands(self):
        cmds = list(self.command_queue)
        self.command_queue = []
        return cmds

manager = SimulationManager()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    return {"message": "Smart Traffic AI Backend is running"}

@app.get("/health")
async def health():
    return {"status": "healthy", "sim_active": len(manager.active_connections) > 0}

@app.websocket("/ws/traffic")
async def traffic_websocket(websocket: WebSocket):
    print("New WS Connection attempt...")
    await manager.connect(websocket)
    print(f"WS Client connected. Total: {len(manager.active_connections)}")
    try:
        while True:
            # Send the latest frame every 100ms
            await websocket.send_json(manager.latest_frame)
            await asyncio.sleep(0.1)
    except WebSocketDisconnect:
        print("WS Client disconnected normally")
        manager.disconnect(websocket)
    except Exception as e:
        print(f"WS Error: {str(e)}")
        manager.disconnect(websocket)

# Internal endpoint for simulation script to push data
@app.post("/update_simulation")
async def update_simulation(frame: dict):
    manager.update_frame(frame)
    return {"status": "ok"}

# Frontend sends commands here
@app.post("/command")
async def post_command(command: dict):
    manager.add_command(command)
    return {"status": "command_queued"}

# Simulation script polls commands here
@app.get("/get_commands")
async def get_commands():
    return {"commands": manager.get_commands()}
