# Project Workflow: Building the Smart Priority AI
**Subject:** Software Development Life Cycle (SDLC) for AI Traffic Management  

---

## Phase 1: Technical Foundation
The project began by establishing a high-fidelity bridge between Python and the SUMO simulator using **TraCI**.
- **Environment Setup**: Integrated `eclipse-sumo` for a portable simulation engine.
- **Multi-Agent Mapping**: Divided the grid into 6 independent agents, each controlling a unique road junction.

## Phase 2: Emergency Vehicle Integration
To distinguish emergency vehicles from civilian traffic, we modified the simulation's "Vehicle Type" (`vType`) definitions.
- **Visual Highlighting**: Implemented a real-time visual system where ambulances flash bright white and pulse with a red halo for easier debugging and demonstration.
- **Sensor Deployment**: Equipped each agent with a 100m "Emergency Sensor" in its observation vector.

## Phase 3: The "Brain" (RL Training)
We utilized **Ray RLlib** to train a multi-agent model.
- **Algorithm**: Proximal Policy Optimization (PPO).
- **Incentive Design**: Overhauled the reward function to penalize the AI heavily (150 penalty weight) if an ambulance was stopped at a red light.

## Phase 4: Transition to Hybrid Intelligence
When the pure AI occasionally failed during extreme gridlock, we developed the **Decision Guard** layer. 
- **The Shift**: Moving from "Hard-Coded Brute Force" to "Surgical Decision Interception."
- **Gridlock Awareness**: Added logic to detect "Stuck" vehicles and proactively clear traffic queues (Draining).

## Phase 5: Dashboarding & Distribution
The final stage was making the project shareable and accessible. 
- **Live Status LCD**: Developed a terminal dashboard to show "AI thoughts" and status labels (`[AI-SMART]`, `[GUARD-PROTECT]`).
- **Packaging**: Zero-install ZIP package creation with pre-trained model weights.

---
**Workflows Completed:** 100%  
**Architecture:** Hybrid (Learned Optimization + Deterministic Safety)
