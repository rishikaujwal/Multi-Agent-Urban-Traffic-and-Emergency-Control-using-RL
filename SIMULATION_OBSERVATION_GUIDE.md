# Observation Guide: Interpreting Simulation Results
**Focus:** Visual Verification & Dashboard Diagnostics  

---

## 1. What to Watch for in the SUMO GUI
The SUMO window provides the visual proof that the priority system is working.

### 1.1 The "Emergency Target" (The Ambulance)
- **Identification**: Ambulances flash bright **White** and have a pulsing **Red Halo** around them.
- **Behavior**: You will see ambulances approach a junction. Watch how the signal remains **Green** specifically for the ambulance's lane, even if other roads are packed with blue cars.

### 1.2 "Queue Draining" in Action
- **The Effect**: In heavy traffic, look at the cars **in front** of the ambulance. You will see them start moving out of the way (draining) while the ambulance is still 80m-100m away.
- **The Result**: By the time the ambulance reaches the intersection, the road is clear, allowing it to Maintain full speed.

---

## 2. What to Watch for in the Terminal Output
The terminal is the "Dashboard" for the AI's' decision-making process.

### 2.1 Wait Pressure Status
- **Format**: `Wait pressure [███░░░░░░░░░] -250.0`
- **Meaning**: This measures the "Congestion Stress" at each junction. The more negative the number, the more cars are waiting. The AI's' goal is to minimize this while never stopping an ambulance.

### 2.2 The Intelligence Tags (Proof of Logic)
These tags appear next to each junction name to tell you **why** a decision was made:

| Label | What it Means | Why it appeared |
| :--- | :--- | :--- |
| **`[AI-SMART]`** | **Native Success** | The neural network natively recognized the ambulance and chose to give it priority without help. |
| **`[GUARD-PROTECT]`**| **Safety Backup** | The AI tried to turn the light red, but the "Decision Guard" blocked it to protect the ambulance. |
| **`[GUARD-DRAIN]`** | **Gridlock Rescue**| An ambulance was stuck in traffic, and the system forced a green light specifically to clear the cars in front of it. |
| **`[GUARD-FORCED]`** | **Hard Priority** | The ambulance arrived at a red light, and the system forced an immediate switch to Green. |

---

## 3. The "Diagnostic" Line
Every 20 steps, you will see a summary line like this:
`[DIAG] Ambulances active: 1 | Nearest to junction: 56.6m`

- **Active**: Tells you how many emergencies are currently in the city.
- **Distance**: Helps you track exactly which junction the ambulance is approaching so you can zoom in and watch the **Guard** logic trigger.

---
**Tip:** When you see `[GUARD-DRAIN]`, zoom in on the SUMO GUI—you’ll see the traffic jam start to dissolve right before the ambulance arrives!
