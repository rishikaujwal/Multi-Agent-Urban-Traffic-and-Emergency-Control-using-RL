import os
import sys
import traci

if 'SUMO_HOME' in os.environ:
    tools = os.path.join(os.environ['SUMO_HOME'], 'tools')
    sys.path.append(tools)
else:
    sys.exit("please declare environment variable 'SUMO_HOME'")

def run_simulation():
    # Start the simulation with the configuration file
    # "-c" refers to the configuration file path
    # "--start" starts the simulation immediately
    # "--quit-on-end" closes the GUI when the simulation ends
    sumo_cmd = ["sumo", "-c", "sim/config.sumocfg"]
    
    # Connect TraCI
    traci.start(sumo_cmd)
    
    step = 0
    while traci.simulation.getMinExpectedNumber() > 0:
        traci.simulationStep()
        
        # Phase 2: Manual Signal Control Demo
        # Control 'A0' junction specifically
        if step % 50 == 0:
            # Get current phase
            curr_phase = traci.trafficlight.getPhase("A0")
            # Switch to a different phase (toggle between 0 and 2 for example)
            next_phase = (curr_phase + 1) % 4 
            traci.trafficlight.setPhase("A0", next_phase)
            print(f"Step {step}: Switching A0 to Phase {next_phase}")

        # Every 100 steps, print the number of vehicles
        if step % 100 == 0:
            count = traci.vehicle.getIDCount()
            print(f"Step {step}: {count} vehicles in simulation")
            
        step += 1
        # Stop after 1000 steps for this test
        if step > 1000:
            break
            
    traci.close()
    print("Simulation finished.")

if __name__ == "__main__":
    run_simulation()
