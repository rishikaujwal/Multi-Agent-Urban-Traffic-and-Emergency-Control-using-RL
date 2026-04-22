import traci
import requests
import time
import os
import random

# Configuration
API_URL = os.getenv("API_URL", "http://localhost:8000/update_simulation")
CMD_URL = os.getenv("CMD_URL", "http://localhost:8000/get_commands")
SUMO_CMD = ["sumo", "-c", "sim/config.sumocfg", "--no-step-log", "true"]

class SmartTrafficManager:
    def __init__(self, junction_ids):
        self.junction_ids = junction_ids
        self.last_switch = {jid: 0 for jid in junction_ids}
        self.min_green = 50 
        self.manual_override = {jid: 0 for jid in junction_ids}

    def _init_vtypes(self):
        """Register special vehicle types if missing."""
        try:
            if "emergency" not in traci.vehicletype.getIDList():
                traci.vehicletype.add("emergency")
                traci.vehicletype.setColor("emergency", (255, 0, 0)) # Red
                traci.vehicletype.setSpeedFactor("emergency", 1.5)
                traci.vehicletype.setAccel("emergency", 5.0)
                traci.vehicletype.setShapeClass("emergency", "emergency")
                print("AI: Registered 'emergency' vehicle type.")
        except: pass

    def _check_spillback(self, jid, phase):
        try:
            links = traci.trafficlight.getControlledLinks(jid)
            is_ns_target = (phase == 0)
            
            for link in links:
                if not link: continue
                from_lane = link[0][0]
                to_lane = link[0][1]
                
                is_vertical = "v" in from_lane.split("_")[0]
                
                if is_vertical == is_ns_target:
                    if traci.lane.getOccupancy(to_lane) > 0.85:
                        return True
            return False
        except:
            return False

    def update(self, jid, step):
        if self.manual_override[jid] > 0:
            self.manual_override[jid] -= 1
            return

        if step - self.last_switch[jid] < self.min_green:
            return

        try:
            lanes = traci.trafficlight.getControlledLanes(jid)
            emergency_dir = None
            
            for lane in lanes:
                for vid in traci.lane.getLastStepVehicleIDs(lane):
                    if traci.vehicle.getTypeID(vid) == "emergency":
                        pos = traci.vehicle.getLanePosition(vid)
                        dist = traci.lane.getLength(lane) - pos
                        if dist < 150: # Trigger earlier for ambulances
                            emergency_dir = lane
                            break
                if emergency_dir: break

            if emergency_dir:
                curr_phase = traci.trafficlight.getPhase(jid)
                is_vertical = "v" in emergency_dir.split("_")[0]
                target_phase = 0 if is_vertical else 3
                
                if curr_phase != target_phase:
                    traci.trafficlight.setPhase(jid, target_phase)
                    self.last_switch[jid] = step
                    print(f"AI: EMERGENCY PRIORITY for {jid}")
                return

            ns_lanes = [l for l in lanes if "v" in l.split("_")[0]]
            ew_lanes = [l for l in lanes if "h" in l.split("_")[0]]
            
            ns_pressure = sum([traci.lane.getLastStepHaltingNumber(l) for l in ns_lanes])
            ew_pressure = sum([traci.lane.getLastStepHaltingNumber(l) for l in ew_lanes])
            
            curr_phase = traci.trafficlight.getPhase(jid)
            
            if curr_phase == 0 and ew_pressure > ns_pressure + 5:
                if not self._check_spillback(jid, 3):
                    traci.trafficlight.setPhase(jid, 3) 
                    self.last_switch[jid] = step
                
            elif curr_phase == 3 and ns_pressure > ew_pressure + 5:
                if not self._check_spillback(jid, 0):
                    traci.trafficlight.setPhase(jid, 0)
                    self.last_switch[jid] = step
                
        except Exception as e:
            pass

def handle_commands(manager):
    try:
        response = requests.get(CMD_URL, timeout=0.1)
        if response.status_code == 200:
            cmds = response.json().get("commands", [])
            for cmd in cmds:
                action = cmd.get("action")
                print(f"DEBUG: Processing AI Command => {action}")
                
                if action == "reset":
                    return True
                
                elif action == "inject_ambulance":
                    x = cmd.get("x")
                    y = cmd.get("y")
                    veh_id = f"emergency_{int(time.time() * 1000)}"
                    try:
                        if x is not None and y is not None:
                            sumo_y = 1000 - y
                            # Robust search using convertRoad
                            res = traci.simulation.convertRoad(x, sumo_y)
                            edge_id = res[0]
                            
                            if edge_id.startswith(":"):
                                # Find nearest normal edge if result was internal
                                # We'll examine the junction the click is near
                                junction_id = edge_id.split("_")[1]
                                incoming = [e for e in traci.edge.getIDList() if not e.startswith(":") and e.endswith(f"_{junction_id}")]
                                if incoming:
                                    edge_id = random.choice(incoming)
                                else:
                                    edge_id = "h1_0"
                            
                            destinations = ["h1_3", "h2_3", "v1_2", "v2_2", "v3_2", "h1_0_rev", "h2_0_rev", "v1_0_rev"]
                            target = random.choice([d for d in destinations if d != edge_id])
                            
                            route_id = f"route_{veh_id}"
                            route = traci.simulation.findRoute(edge_id, target)
                            if route.edges:
                                traci.route.add(route_id, route.edges)
                                traci.vehicle.add(veh_id, route_id, typeID="emergency")
                                # Force speed and routing behavior
                                traci.vehicle.setSpeedMode(veh_id, 0) # Ignore safety checks
                                traci.vehicle.setSpeed(veh_id, 13.89) # Full speed
                                print(f"DEBUG: Ambulance Injected: {veh_id} at {edge_id} -> {target}")
                            else:
                                print(f"ERROR: No route from {edge_id} to {target}")
                        else:
                            traci.vehicle.add(veh_id, "h1_0", typeID="emergency")
                    except Exception as e:
                        print(f"ERROR: Injection Failure: {e}")
                
                elif action == "force_green":
                    jid = cmd.get("junction")
                    if jid:
                        phase = cmd.get("phase", 0) 
                        try:
                            traci.trafficlight.setPhase(jid, phase)
                            manager.manual_override[jid] = 150
                        except: pass
    except: pass
    return False

def run_collector():
    print("🏙️ SMART TRAFFIC SIMULATION COLLECTOR V7 - ONLINE")
    traci.start(SUMO_CMD)
    
    junction_ids = ["J250_350", "J500_350", "J750_350", "J250_650", "J500_650", "J750_650"]
    manager = SmartTrafficManager(junction_ids)
    manager._init_vtypes()
    
    step = 0
    try:
        while True:
            if handle_commands(manager):
                print("AI: ⚠️ RESET SIGNAL RECEIVED - RELOADING WORLD...")
                traci.load(SUMO_CMD[1:])
                manager = SmartTrafficManager(junction_ids)
                manager._init_vtypes()
                step = 0
                
                clear_payload = {
                    "vehicles": [],
                    "tlc": {jid: {"n":"r","s":"r","e":"r","w":"r","priority":False} for jid in junction_ids},
                    "metrics": {"avgWait":0, "throughput":0, "congestion":0, "fluidity":100}
                }
                try: requests.post(API_URL, json=clear_payload, timeout=0.1)
                except: pass
                print("AI: ✅ SIMULATION RE-INITIALIZED SUCCESSFUL")
                continue

            traci.simulationStep()
            for jid in junction_ids:
                manager.update(jid, step)

            vehicles = []
            total_wait = 0
            for vid in traci.vehicle.getIDList():
                pos = traci.vehicle.getPosition(vid)
                vtype = traci.vehicle.getTypeID(vid)
                total_wait += traci.vehicle.getWaitingTime(vid)
                
                speed = traci.vehicle.getSpeed(vid)
                accel = traci.vehicle.getAcceleration(vid)
                status = "moving"
                if speed < 0.1: status = "stopped"
                elif accel < -1.0: status = "braking"
                
                route_coords = []
                target_coords = None
                if vtype == "emergency":
                    try:
                        route_edges = traci.vehicle.getRoute(vid)
                        curr_edge_idx = traci.vehicle.getRouteIndex(vid)
                        # Only show remaining route for clarity
                        for eid in route_edges[max(0, curr_edge_idx):]:
                            if not eid.startswith(":"):
                                shape = traci.lane.getShape(f"{eid}_0")
                                for p in shape:
                                    route_coords.append({"x": p[0], "y": p[1]}) # Raw coords, frontend flips them
                        
                        if route_edges:
                            last_edge = route_edges[-1]
                            l_shape = traci.lane.getShape(f"{last_edge}_0")
                            target_coords = {"x": l_shape[-1][0], "y": l_shape[-1][1]}
                    except: pass

                vehicles.append({
                    "id": vid,
                    "x": pos[0], "y": pos[1], # Raw Y, frontend does 1000 - y
                    "angle": traci.vehicle.getAngle(vid),
                    "speed": speed,
                    "status": status,
                    "type": "emergency" if vtype == "emergency" else "civilian",
                    "route": route_coords if vtype == "emergency" else [],
                    "target": target_coords if vtype == "emergency" else None
                })
            
            tlc_status = {}
            for tid in junction_ids:
                try:
                    state = traci.trafficlight.getRedYellowGreenState(tid)
                    links = traci.trafficlight.getControlledLinks(tid)
                    center = traci.junction.getPosition(tid)
                    lanes = list(dict.fromkeys(traci.trafficlight.getControlledLanes(tid)))
                    
                    is_emergency = False
                    for lane in lanes:
                        for vid in traci.lane.getLastStepVehicleIDs(lane):
                            if traci.vehicle.getTypeID(vid) == "emergency":
                                dist = traci.lane.getLength(lane) - traci.vehicle.getLanePosition(vid)
                                if dist < 150:
                                    is_emergency = True
                                    break
                        if is_emergency: break
                    
                    dir_status = {
                        "n": "r", "s": "r", "e": "r", "w": "r", 
                        "priority": is_emergency, "mode": "SMART" if manager.manual_override[tid] == 0 else "MANUAL"
                    }
                    
                    for i, link in enumerate(links):
                        if i >= len(state) or not link: continue
                        lane = link[0][0]
                        shape = traci.lane.getShape(lane)
                        pos = shape[-1] 
                        dx, dy = pos[0]-center[0], pos[1]-center[1]
                        char = state[i].lower()
                        direction = None
                        if abs(dy) > abs(dx): direction = "n" if dy > 0 else "s"
                        else: direction = "e" if dx > 0 else "w"
                        
                        if direction:
                            if char == "g": dir_status[direction] = "g"
                            elif char == "y" and dir_status[direction] == "r": dir_status[direction] = "y"
                    tlc_status[tid] = dir_status
                except: continue
            
            avg_wait = total_wait / max(1, len(vehicles))
            metrics = {
                "avgWait": round(avg_wait, 1),
                "throughput": len(vehicles) * 1.8,
                "congestion": min(100, (total_wait / 10) if vehicles else 0),
                "fluidity": max(0, 100 - (total_wait / 5 if vehicles else 0))
            }

            payload = {"vehicles": vehicles, "tlc": tlc_status, "metrics": metrics}
            try: requests.post(API_URL, json=payload, timeout=0.1)
            except: pass
            
            step += 1
            time.sleep(0.05)
            if step % 100 == 0:
                print(f"Step {step}: Syncing {len(vehicles)} vehicles | AI Active")

    finally:
        traci.close()

if __name__ == "__main__":
    time.sleep(5)
    run_collector()
