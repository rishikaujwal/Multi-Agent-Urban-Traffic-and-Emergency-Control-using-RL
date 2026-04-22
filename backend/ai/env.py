import os
import sys
import math
import gymnasium as gym
from gymnasium import spaces
import numpy as np
import traci
from ray.rllib.env.multi_agent_env import MultiAgentEnv

class SumoEnv(MultiAgentEnv):
    """
    A Multi-Agent environment that wraps a SUMO simulation for coordinated 
    traffic light control with Hybrid Emergency Priority.
    """
    def __init__(self, config=None):
        super(SumoEnv, self).__init__()
        
        # 1. Configuration
        self.config = config or {}
        self.sumo_cfg = self.config.get("net_file", "sim/config.sumocfg")
        self.use_gui = self.config.get("use_gui", False)
        self.agent_ids = self.config.get("agent_ids", ["J250_350", "J500_350", "J750_350", "J250_650", "J500_650", "J750_650"])
        self._agent_ids = set(self.agent_ids)
        self.agents = self.agent_ids[:] # Required for New API Stack
        self.possible_agents = self.agent_ids[:] # Required for New API Stack
        
        # 2. Spaces (All agents share identical structure)
        # Action: 0 = Keep current phase, 1 = Switch to next phase
        self._action_space_in = spaces.Discrete(2)
        
        # Coordinated Observation Space (12-dim)
        # [0-3]: Queue lengths (halting vehicles)
        # [4-7]: Local emergency proximity flags (1.0 if <100m)
        # [8-11]: Neighbor emergency status (1.0 if neighbor sees incoming ambulance)
        self._obs_space_in = spaces.Box(
            low=0, high=100, shape=(12,), dtype=np.float32
        )
        
        self.observation_space = spaces.Dict({aid: self._obs_space_in for aid in self.agent_ids})
        self.action_space = spaces.Dict({aid: self._action_space_in for aid in self.agent_ids})
        
        self.sumo_started = False
        self.lane_map = {} 
        self.junction_pos = {}  # Cached junction XY positions (set during reset)
        self.override_events = {aid: 0 for aid in self.agent_ids}
        
        # 3. Neighborhood Topology (Coordination Mapping)
        # A0 <-> A1 <-> B1 <-> B0 <-> A0
        # In a 2x2 grid:
        # A0(0,0) - A1(1,0)
        #   |         |
        # B0(0,1) - B1(1,1)
        self.neighborhood = {
            "J250_350": ["J500_350", "J250_650"],
            "J500_350": ["J250_350", "J750_350", "J500_650"],
            "J750_350": ["J500_350", "J750_650"],
            "J250_650": ["J250_350", "J500_650"],
            "J500_650": ["J500_350", "J250_650", "J750_650"],
            "J750_650": ["J750_350", "J500_650"]
        }
        
        # Track phase rotation for conflict resolution
        self.phase_timer = {aid: 0 for aid in self.agent_ids}
        self.active_priority_phase = {aid: 0 for aid in self.agent_ids}
        self.link_to_phase_map = {} # Initialized during first step
        self.tls_maps_built = False
        
    def _build_link_to_phase_maps(self):
        """Programmatically discover which phases are green for each link index."""
        for aid in self.agent_ids:
            try:
                logics = traci.trafficlight.getAllProgramLogics(aid)
                if not logics: continue
                logic = logics[0]
                mapping = {}
                for pIdx, phase in enumerate(logic.phases):
                    for lIdx, char in enumerate(phase.state):
                        if char.lower() == 'g':
                            if lIdx not in mapping: mapping[lIdx] = []
                            mapping[lIdx].append(pIdx)
                self.link_to_phase_map[aid] = mapping
            except Exception:
                pass
        self.tls_maps_built = True

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        if self.sumo_started:
            traci.close()
            
        if "SUMO_HOME" in os.environ:
            sumo_binary = os.path.join(os.environ["SUMO_HOME"], "bin", "sumo-gui" if self.use_gui else "sumo")
            # In Windows, append .exe
            if os.name == 'nt' and not sumo_binary.endswith('.exe'):
                sumo_binary += '.exe'
        else:
            sumo_binary = "sumo-gui" if self.use_gui else "sumo"
            
        sumo_cmd = [
            sumo_binary, "-c", self.sumo_cfg, 
            "--no-step-log", "true", 
            "--waiting-time-memory", "1000",
            "--delay", "100"            # 100ms delay per step (observe real-time)
        ]
        
        # Ensure we don't start a duplicate connection
        try:
            traci.start(sumo_cmd)
        except traci.exceptions.TraCIException:
            # If already active, we just continue with the existing connection
            pass
            
        self.sumo_started = True
        
        obs_dict = {}
        for agent_id in self.agent_ids:
            controlled_lanes = traci.trafficlight.getControlledLanes(agent_id)
            self.lane_map[agent_id] = list(set(controlled_lanes))[:4]
            obs_dict[agent_id] = self._get_obs(agent_id)
        
        # Cache junction center positions from lane endpoints
        # Using the end-point of each controlled lane (= junction entry point)
        self.junction_pos = {}
        for agent_id in self.agent_ids:
            xs, ys = [], []
            for lane in self.lane_map[agent_id]:
                try:
                    shape = traci.lane.getShape(lane)
                    if shape:
                        xs.append(shape[-1][0])
                        ys.append(shape[-1][1])
                except Exception:
                    pass
            if xs:
                self.junction_pos[agent_id] = (sum(xs)/len(xs), sum(ys)/len(ys))
            else:
                # Fallback: try SUMO junction API
                try:
                    self.junction_pos[agent_id] = traci.junction.getPosition(agent_id)
                except Exception:
                    self.junction_pos[agent_id] = (0.0, 0.0)
            
        return obs_dict, {}

    def step(self, action_dict):
        # 0. Reset override events for this new step call
        for agent_id in self.agent_ids:
            self.override_events[agent_id] = 0

        if not self.tls_maps_built:
            self._build_link_to_phase_maps()

        # 0.5 Collect Global Emergency Data (Look-ahead)
        tls_emergency_data = {} # {agent_id: [(linkIndex, distance, is_stuck), ...]}
        try:
            for vid in traci.vehicle.getIDList():
                if traci.vehicle.getTypeID(vid).startswith("emergency"):
                    next_tls = traci.vehicle.getNextTLS(vid)
                    if next_tls:
                        tlsID, lIdx, dist, state = next_tls[0]
                        if tlsID in self.agent_ids:
                            if tlsID not in tls_emergency_data:
                                tls_emergency_data[tlsID] = []
                            is_stuck = traci.vehicle.getSpeed(vid) < 1.0
                            tls_emergency_data[tlsID].append((lIdx, dist, is_stuck))
        except Exception:
            pass

        # 1. Apply Actions with Smart Decision Guard
        actual_actions = {}
        intelligence_info = {}
        
        for agent_id in self.agent_ids:
            action = action_dict.get(agent_id, 0)
            actual_action = action
            
            # --- Smart Decision Guard (Global Vision & Conflict Resolver) ---
            approaches = tls_emergency_data.get(agent_id, [])
            requested_phases = set()
            drain_needed = False
            protect_needed = False
            near_enough_for_ai_tracking = False
            
            # 1. Identify all requested phases and critical needs
            for lIdx, dist, stuck in approaches:
                if dist < 150:
                    near_enough_for_ai_tracking = True
                
                # Determine target phase for this specific link (DYNAMIC LOOKUP)
                t_phases = self.link_to_phase_map.get(agent_id, {}).get(lIdx, [0 if lIdx in [0, 2] else 2])
                t_phase = t_phases[0] # Pick primary green
                
                if dist < 150 and stuck:
                    requested_phases.add(t_phase)
                    drain_needed = True
                elif dist < 120:
                    requested_phases.add(t_phase)
                    protect_needed = True

            # 2. Conflict Resolution (NS vs EW)
            final_target_phase = None
            if len(requested_phases) > 1:
                # Multiple directions want priority! Rotate every 15 steps (~7.5s)
                self.phase_timer[agent_id] += 1
                if self.phase_timer[agent_id] > 15:
                    self.phase_timer[agent_id] = 0
                    # Switch to the other requested phase
                    current = self.active_priority_phase[agent_id]
                    # Find any phase in requested_phases that isn't 'current'
                    for p in requested_phases:
                        if p != current:
                            self.active_priority_phase[agent_id] = p
                            break
                final_target_phase = self.active_priority_phase[agent_id]
            elif len(requested_phases) == 1:
                final_target_phase = list(requested_phases)[0]
                self.active_priority_phase[agent_id] = final_target_phase
            
            # 3. Pressure Valve: If gridlock is extreme and ambulance is not too close
            # We allow the AI to handle it for one cycle to clear the jam
            wait_p = self._get_reward(agent_id) # Using reward as pressure proxy
            nearest_amb_dist = min([a[1] for a in approaches]) if approaches else 999
            if wait_p < -800 and nearest_amb_dist > 60:
                # Letting AI (action) through temporarily
                final_target_phase = None 

            if final_target_phase is not None or near_enough_for_ai_tracking:
                idx = 0 # Default for label mapping
                # If we have a specific target, check if we are ALREADY in it
                curr_p = traci.trafficlight.getPhase(agent_id)
                is_green = (curr_p == final_target_phase) if final_target_phase is not None else False
                
                if final_target_phase is not None and not is_green:
                    actual_action = ("force", final_target_phase)
                    intelligence_info[agent_id] = "guard_drain" if drain_needed else "guard_forced"
                elif final_target_phase is not None and is_green and action == 1:
                    actual_action = 0
                    intelligence_info[agent_id] = "guard_protect"
                elif is_green:
                    intelligence_info[agent_id] = "ai_priority_hold"
                elif action == 1:
                    intelligence_info[agent_id] = "ai_priority_switch"
            
            actual_actions[agent_id] = actual_action

        # 2. Execute Actions
        for agent_id, action in actual_actions.items():
            if isinstance(action, tuple) and action[0] == "force":
                # Explicit Phase Targeting (Zero-delay Green)
                traci.trafficlight.setPhase(agent_id, action[1])
            elif action == 1:
                curr_phase = traci.trafficlight.getPhase(agent_id)
                traci.trafficlight.setPhase(agent_id, (curr_phase + 1) % 4)
            
        for _ in range(5):
            try:
                traci.simulationStep()
            except Exception:
                # Handle termination
                terminated_dict = {"__all__": True}
                for agent_id in self.agent_ids:
                    terminated_dict[agent_id] = True
                return ({aid: np.zeros(12, dtype=np.float32) for aid in self.agent_ids},
                        {aid: 0.0 for aid in self.agent_ids},
                        terminated_dict,
                        {"__all__": False},
                        {})
        
        # Visual feedback only (No hardcoded priority)
        try:
            for veh_id in traci.vehicle.getIDList():
                if traci.vehicle.getTypeID(veh_id) == "emergency":
                    # Flash white to show "I am an ambulance"
                    traci.vehicle.setColor(veh_id, (255, 255, 255, 255))
                    # Pulse red halo for visibility
                    traci.vehicle.highlight(veh_id, color=(255, 0, 0, 255), size=12, alphaMax=255, duration=1.0, type=0)
        except Exception:
            pass
            
        # 3. Collect Results
        obs_dict = {}
        reward_dict = {}
        # Let evaluate.py control loop termination via its step >= 1000 guard
        terminated_dict = {"__all__": False}
        truncated_dict = {"__all__": False}
        
        for agent_id in self.agent_ids:
            obs_dict[agent_id] = self._get_obs(agent_id)
            reward_dict[agent_id] = self._get_reward(agent_id)
            terminated_dict[agent_id] = terminated_dict["__all__"]
            truncated_dict[agent_id] = False
            
        # 4. Intelligence Diagnostics
        intelligence_info = {}
        for agent_id, action in actual_actions.items():
            # Check if an ambulance is approaching any lane at this junction
            nearest_dist = self._get_emergency_dist_for_junction(agent_id)
            if nearest_dist < 100:
                # Find if the lanes with ambulances are currently GREEN
                is_currently_green_for_ambulance = False
                for i, lane in enumerate(self.lane_map[agent_id]):
                    if self._get_emergency_dist(lane) < 100:
                        # Check if this lane's signal is currently green
                        # (This is a simplification, but works for standard TLS)
                        state = traci.trafficlight.getRedYellowGreenState(agent_id)
                        # Usually, index maps to lane order
                        if i < len(state) and state[i].lower() == 'g':
                            is_currently_green_for_ambulance = True
                
                if action == 1:
                    # AI changed phase while ambulance is near
                    intelligence_info[agent_id] = "ai_priority_switch"
                elif action == 0 and is_currently_green_for_ambulance:
                    # AI HELD the green light while ambulance is near (Smart!)
                    intelligence_info[agent_id] = "ai_priority_hold"

        return obs_dict, reward_dict, terminated_dict, truncated_dict, {"intelligence": intelligence_info}

    def _get_emergency_dist_for_junction(self, agent_id):
        jx, jy = self.junction_pos.get(agent_id, (0, 0))
        min_dist = 1000.0
        for vid in traci.vehicle.getIDList():
            if traci.vehicle.getTypeID(vid).startswith("emergency"):
                vx, vy = traci.vehicle.getPosition(vid)
                dist = ((vx - jx)**2 + (vy - jy)**2)**0.5
                if dist < min_dist: min_dist = dist
        return min_dist

    def _get_obs(self, agent_id):
        obs = np.zeros(12, dtype=np.float32)
        # [0-3]: Local Queues
        for i, lane in enumerate(self.lane_map[agent_id]):
            obs[i] = traci.lane.getLastStepHaltingNumber(lane)
        # [4-7]: Local Emergency Proximity Flags (1 if within 100m)
        for i, lane in enumerate(self.lane_map[agent_id]):
            dist = self._get_emergency_dist(lane)
            obs[i+4] = 1.0 if dist < 100.0 else 0.0 
        
        # [8-11]: Neighbor Coordination Flags
        # If any direct neighbor has an approaching emergency vehicle, 
        # the corresponding flag for their direction will be set.
        for i, neighbor_id in enumerate(self.neighborhood.get(agent_id, [])):
            if i >= 4: break # Max 4 neighbors in a 2D grid
            neighbor_is_emergency = False
            for n_lane in self.lane_map.get(neighbor_id, []):
                n_dist = self._get_emergency_dist(n_lane)
                if n_dist < 200.0: # Detect neighbor emergency earlier (200m)
                    neighbor_is_emergency = True
                    break
            obs[i+8] = 1.0 if neighbor_is_emergency else 0.0
            
        return obs

    def _is_emergency_near_junction(self, agent_id, radius=80):
        """Returns True if ANY emergency vehicle is within `radius` metres of this junction.
        
        Uses cached junction positions computed from lane endpoints during reset().
        Scans the ENTIRE vehicle list so fast-moving ambulances are never missed.
        """
        jx, jy = self.junction_pos.get(agent_id, (0.0, 0.0))
        if jx == 0.0 and jy == 0.0:
            return False

        for vid in traci.vehicle.getIDList():
            try:
                if not traci.vehicle.getTypeID(vid).startswith("emergency"):
                    continue
                vx, vy = traci.vehicle.getPosition(vid)
                dist = ((vx - jx) ** 2 + (vy - jy) ** 2) ** 0.5
                if dist < radius:
                    return True
            except Exception:
                continue
        return False

    def _get_emergency_dist(self, lane):
        """Returns distance to nearest emergency vehicle on a lane (used for obs)."""
        min_dist = 1000.0
        try:
            jx, jy = traci.lane.getShape(lane)[-1]  # lane end = junction entry
        except Exception:
            return min_dist
        for vid in traci.vehicle.getIDList():
            try:
                if not traci.vehicle.getTypeID(vid).startswith("emergency"):
                    continue
                vx, vy = traci.vehicle.getPosition(vid)
                dist = ((vx - jx) ** 2 + (vy - jy) ** 2) ** 0.5
                if dist < min_dist:
                    min_dist = dist
            except Exception:
                continue
        return min_dist

    def _get_emergency_status_on_lane(self, lane):
        """Returns (min_dist, is_stuck) for the nearest ambulance on a lane."""
        min_dist = 1000.0
        is_stuck = False
        try:
            # lane end = junction entry point
            jx, jy = traci.lane.getShape(lane)[-1]
        except Exception:
            return min_dist, is_stuck

        for vid in traci.vehicle.getIDList():
            if traci.vehicle.getTypeID(vid).startswith("emergency"):
                vx, vy = traci.vehicle.getPosition(vid)
                dist = ((vx - jx)**2 + (vy - jy)**2)**0.5
                if dist < min_dist:
                    min_dist = dist
                    is_stuck = (traci.vehicle.getSpeed(vid) < 0.1)
        return min_dist, is_stuck
        
    def _get_reward(self, agent_id):
        # 1. Base Congestion Penalty (Queue length)
        local_queue = sum([traci.lane.getLastStepHaltingNumber(lane) for lane in self.lane_map[agent_id]])
        
        # 2. Emergency Penalty (Ambliance time loss)
        emergency_penalty = 0
        for lane in self.lane_map[agent_id]:
            veh_ids = traci.lane.getLastStepVehicleIDs(lane)
            for vid in veh_ids:
                if traci.vehicle.getTypeID(vid).startswith("emergency"):
                    # Stricter speed check (< 0.1 m/s) and 50x priority scaling
                    # Weight 0.2 * 150 = 30, which is exactly 50x the weight of 1 car (0.6)
                    if traci.vehicle.getSpeed(vid) < 0.1:
                        emergency_penalty += 150

        # 3. Override Penalty (Encourage RL to solve it without the Hard Rule)
        override_penalty = self.override_events[agent_id] * 50
        
        total_global_queue = 0
        for other_id in self.agent_ids:
             total_global_queue += sum([traci.lane.getLastStepHaltingNumber(lane) for lane in self.lane_map[other_id]])
        avg_global_queue = total_global_queue / len(self.agent_ids)
        
        reward = -(0.6 * local_queue + 0.2 * avg_global_queue + 0.2 * emergency_penalty + override_penalty)
        return float(reward)

    def close(self):
        if self.sumo_started:
            traci.close()
            self.sumo_started = False
