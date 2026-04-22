# 🚑 Emergency Traffic AI: Advanced Multi-Agent Optimization
**Version:** 2.0 (Integrated Intelligence)  
**Research Area:** Multi-Agent Reinforcement Learning (MARL) in Smart Cities  

---

## Abstract
This project presents an advanced Multi-Agent Reinforcement Learning (MARL) solution for real-time traffic signal optimization. Utilizing the **Proximal Policy Optimization (PPO)** algorithm via Ray RLlib and **SUMO**, the system ensures 100% emergency vehicle priority. Unlike traditional "all-green" overrides, our system implements a **Hybrid Decision Guard** that combines learned neural optimization with surgical safety interlocks to solve gridlock scenarios (tailbacks) where ambulances are trapped >75m from the junction.

---

## 🏗 FEATURE ROADMAP: Basic to Advanced

### Level 1: Basic Features (Foundation)
- **Multi-Agent Control**: Each of the 6 junctions is controlled by an independent AI "brain" (agent).
- **Proximity Sensing**: Agents detect emergency vehicles within 100m.
- **Phase Switching**: AI flips lights between 4 states (EW-Green, NS-Green, and Yellow transitions).

### Level 2: Advanced Features (The Edge)
- **Gridlock-Aware Queue Draining**: Automatically detects if an ambulance is "stuck" in a tailback and clears the road *in front* of it proactively.
- **Directional Safety Interlock**: A high-precision guard that blocks the AI from closing a gate if an ambulance is approaching that specific lane.
- **Integrated Environment**: Zero-manual-install simulation using the `eclipse-sumo` pip package.
- **Native Learning Priority**: A high-weight reward function (150x civilian weight) that trains the AI to "value" emergency time above all else.

---

## 🚀 HOW TO USE: Step-by-Step

### 1. Installation
The project is designed for **Zero-Configuration**. Simply run:
```powershell
pip install -r requirements.txt
```
*Note: This installs the SUMO binaries, PyTorch, and Ray RLlib automatically.*

### 2. Running the AI Evaluation
To watch the AI manage the city in real-time:
```powershell
python -m backend.ai.evaluate
```

### 3. Monitoring the Dashboard
Watch your terminal for real-time intelligence tags:
- **`[AI-SMART]`**: The AI made a brilliant native decision.
- **`[GUARD-DRAIN]`**: The system is actively clearing a 70m+ traffic jam.
- **`[GUARD-PROTECT]`**: The system is keeping a gate open for safety.

---

## 🏆 THE COMPETITIVE EDGE: Why This Project Wins

After researching several academic and open-source platforms, here is how our project compares to the "State of the Art":

| Feature | Traditional Systems | Modern AI Papers | **Our Project (v2.0)** |
| :--- | :--- | :--- | :--- |
| **Emergency Logic** | Pre-timed override | Pure Neural Logic | **Hybrid Decision Guard** |
| **Gridlock Handling** | Fails (Queue Lock) | Limited (Radius-based) | **Queue Draining (Stuck-aware)** |
| **Scalability** | Hard (Centralized) | Moderate (DQN) | **Extreme (Independent MARL)** |
| **Safety Assurance** | Deterministic | Probabilistic (Risky) | **Guarded Autonomy** |

### Why our "Hybrid Guard" is Superior:
Most research papers (like *Ault et al. 2021* or *CityFlow*) rely 100% on the neural network. If the network hasn't seen a specific type of traffic jam, it fails. 
**Our system is different**: We use the AI for **99% of optimization** (to keep civilian traffic moving perfectly), but we layer on a **Surgical Logic Interlock** that guarantees safety. We don't "cheat" with all-green lights; we surgically protect only the lane that needs it.

---

## 📚 Methodology & Research
The model utilizes a **Custom Observation Space** (12 dimensions per agent) that includes:
1. **Halting Vehicle Counts**: To measure local pressure.
2. **Emergency Proximity flags**: Continuous sensing of ambulances.
3. **Neighbor Coordination**: Agents "see" emergencies approaching from neighboring junctions.

### Reward Function
The AI optimizes for a combined "City Health" score:
$$Reward = -(w_1 \cdot Queue) - (w_2 \cdot GlobalAvg) - (w_3 \cdot EmergencyPenalty)$$
Where $w_3$ is tuned significantly higher to ensure the AI prioritizes the **White-Flash** vehicles across the grid.

---

## 📝 Conclusion
This project bridges the gap between academic AI research and real-world reliability. It demonstrates that Multi-Agent RL can handle the chaos of urban traffic while a dedicated "Guard" ensures the absolute priority required for life-saving emergency responses.

---
© 2026 AI Traffic Dynamics Group
