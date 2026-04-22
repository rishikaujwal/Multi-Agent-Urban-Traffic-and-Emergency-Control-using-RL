import os
import sys
import time
import ray

# Force UTF-8 output so emoji display correctly on Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
from ray.rllib.algorithms.algorithm import Algorithm
from backend.ai.env import SumoEnv
from ray.tune.registry import register_env

# ─────────────────────────────────────────────
# Rich printing helpers for live demonstration
# ─────────────────────────────────────────────
RED     = "\033[31m"
GREEN   = "\033[32m"
YELLOW  = "\033[33m"
CYAN    = "\033[36m"
MAGENTA = "\033[35m"
RESET   = "\033[0m"
BOLD    = "\033[1m"

def banner(msg):
    print(f"\n{BOLD}{CYAN}{'='*60}{RESET}")
    print(f"{BOLD}{CYAN}  {msg}{RESET}")
    print(f"{BOLD}{CYAN}{'='*60}{RESET}\n")

def ai_action_log(step, agent_id, action, reward, override):
    action_label = f"{RED}🔄 SWITCH PHASE{RESET}" if action == 1 else f"{GREEN}⏸  HOLD PHASE {RESET}"
    override_tag = f" {RED}🚨 EMERGENCY OVERRIDE!{RESET}" if override else ""
    print(f"  Step {step:>4} | {YELLOW}{agent_id:<12}{RESET} | {action_label} | Reward: {reward:>8.2f}{override_tag}")


def evaluate_model(checkpoint_path):
    banner("🚦 AI Traffic Control — Live Demonstration")
    print(f"  Checkpoint: {checkpoint_path}\n")

    ray.init(ignore_reinit_error=True, logging_level="ERROR")
    register_env("MultiSumoEnv", lambda config: SumoEnv(config))

    from ray.rllib.algorithms.ppo import PPOConfig

    agent_ids = ["J250_350", "J500_350", "J750_350", "J250_650", "J500_650", "J750_650"]
    dummy_env = SumoEnv()
    obs_space = dummy_env._obs_space_in
    act_space = dummy_env._action_space_in
    dummy_env.close()

    config = (
        PPOConfig()
        .api_stack(
            enable_rl_module_and_learner=False,
            enable_env_runner_and_connector_v2=False
        )
        .environment("MultiSumoEnv", env_config={
            "net_file": "sim/config.sumocfg",
            "use_gui": False,
            "agent_ids": agent_ids
        })
        .framework("torch")
        .env_runners(num_env_runners=0)
        .training(model={"fcnet_hiddens": [128, 128]})
        .multi_agent(
            policies={"shared_policy": (None, obs_space, act_space, {})},
            policy_mapping_fn=lambda agent_id, *args, **kwargs: "shared_policy"
        )
    )

    algo = None
    rl_module = None

    try:
        algo = config.build()
        algo.restore(checkpoint_path)
        print(f"  {GREEN}✔ Full Algorithm loaded from checkpoint.{RESET}")
    except Exception as e:
        print(f"  {YELLOW}⚠ Full restore failed ({e}). Falling back to RLModule...{RESET}")
        try:
            from ray.rllib.core.rl_module.rl_module import RLModule
            module_path = os.path.join(checkpoint_path, "learner_group", "learner", "rl_module", "shared_policy")
            if os.path.exists(module_path):
                rl_module = RLModule.from_checkpoint(module_path)
                print(f"  {GREEN}✔ RLModule loaded directly from checkpoint!{RESET}")
        except Exception as e2:
            print(f"  {RED}✘ Critical Error: RLModule loading also failed ({e2}){RESET}")
            return

    if algo and not rl_module:
        try:
            if hasattr(algo, "learner_group"):
                learner = algo.learner_group.get_learner("shared_policy") if hasattr(algo.learner_group, "get_learner") else None
                rl_module = learner.module["shared_policy"] if learner else algo.learner_group.get_module("shared_policy")
            else:
                rl_module = algo.get_module("shared_policy")
        except Exception:
            pass

    # ─── Create environment with SUMO GUI ───
    env = SumoEnv({
        "net_file": "sim/config.sumocfg",
        "use_gui": True,
        "agent_ids": agent_ids
    })

    obs, info = env.reset()

    total_rewards   = {aid: 0.0 for aid in env.agent_ids}
    total_overrides = {aid: 0   for aid in env.agent_ids}
    emergency_events = 0
    step = 0
    # --- Performance Scorecard & Intel Buffer ---
    amb_total_steps = 0
    amb_halt_seconds = 0
    intel_buffer = {aid: None for aid in env.agent_ids}
    
    banner("🎬 Simulation Running — watch the SUMO GUI window!")
    print(f"  {CYAN}Blue vehicles = regular cars | Red vehicles = 🚑 Ambulances (with red glow){RESET}")
    print(f"  {CYAN}The AI controls ALL 6 traffic junctions independently.{RESET}\n")

    terminateds = {"__all__": False}
    truncateds  = {"__all__": False}

    while not terminateds.get("__all__", False) and not truncateds.get("__all__", False) and step < 1000:
        action_dict = {}
        for agent_id, agent_obs in obs.items():
            if rl_module:
                import torch
                obs_tensor = torch.from_numpy(agent_obs).float().unsqueeze(0)
                output = rl_module.forward_inference({"obs": obs_tensor})
                if "action_dist_inputs" in output:
                    action = torch.argmax(output["action_dist_inputs"], dim=-1).item()
                else:
                    action = output["actions"].item()
            else:
                try:
                    action = algo.compute_single_action(
                        observation=agent_obs,
                        policy_id="shared_policy",
                        explore=False
                    )
                except Exception:
                    policy = algo.get_policy("shared_policy")
                    action = policy.compute_single_action(agent_obs, explore=False)[0]

            action_dict[agent_id] = action

        obs, rewards, terminateds, truncateds, infos = env.step(action_dict)

        for agent_id in env.agent_ids:
            total_rewards[agent_id]   += rewards[agent_id]
            override_this_step         = env.override_events[agent_id]
            total_overrides[agent_id] += override_this_step

            # Buffer Intelligence Events (Highest Priority wins)
            step_intel = infos.get("intelligence", {}).get(agent_id)
            if step_intel:
                priority = {"guard_drain": 5, "guard_forced": 4, "guard_protect": 3, "ai_priority_switch": 2, "ai_priority_hold": 1}
                existing_p = priority.get(intel_buffer[agent_id], 0)
                new_p = priority.get(step_intel, 0)
                if new_p >= existing_p:
                    intel_buffer[agent_id] = step_intel

            if override_this_step > 0:
                emergency_events += 1

        step += 1

        # Track Priority Performance Scorecard
        import traci as _traci
        try:
            active_ambs = [v for v in _traci.vehicle.getIDList() if _traci.vehicle.getTypeID(v).startswith("emergency")]
            for v in active_ambs:
                amb_total_steps += 1
                if _traci.vehicle.getSpeed(v) < 0.1:
                    amb_halt_seconds += 1
        except:
            pass

        # ── Print live status every 20 steps ──
        if step % 20 == 0:
            print(f"\n{BOLD}  📊 Live Status — Step {step}/1000{RESET}")
            for aid in env.agent_ids:
                r = total_rewards[aid]
                ov = total_overrides[aid]
                bar_len = min(int((-r) / 500), 20)
                bar = "█" * bar_len + "░" * (20 - bar_len)
                ov_str = f"{RED}🚨 {ov} overrides{RESET}" if ov > 0 else f"{GREEN}✔ no overrides{RESET}"
                
                # Check for "Native AI Priority" in the info dict
                smart_flag = ""
                # Use buffered intelligence and then reset it for the next block
                status = intel_buffer.get(aid)
                intel_buffer[aid] = None # Clear after reporting
                
                if status == "ai_priority_switch":
                    smart_flag = f"  {BOLD}{GREEN}[AI-SMART] Native Switch!{RESET}"
                elif status == "ai_priority_hold":
                    smart_flag = f"  {BOLD}{GREEN}[AI-SMART] Native Hold!{RESET}"
                elif status == "guard_drain":
                    smart_flag = f"  {BOLD}{CYAN}[GUARD-DRAIN] Clearing Queue!{RESET}"
                elif status == "guard_protect":
                    smart_flag = f"  {BOLD}{YELLOW}[GUARD-PROTECT] Blocking Red!{RESET}"
                elif status == "guard_forced":
                    smart_flag = f"  {BOLD}{MAGENTA}[GUARD-FORCED] Forced Green!{RESET}"
                
                print(f"    {YELLOW}{aid:<12}{RESET}  Wait pressure [{bar}] {r:>10.1f}  {ov_str}{smart_flag}")
            
            # Display Scorecard
            score = 100.0
            if amb_total_steps > 0:
                score = (1.0 - (amb_halt_seconds / amb_total_steps)) * 100.0
            
            color = GREEN if score > 95 else (YELLOW if score > 80 else RED)
            print(f"\n  {BOLD}✨ Priority Score: {color}{score:.1f}%{RESET} (Ambulance Delay: {RED}{amb_halt_seconds}{RESET}s)")
            
            # 🔍 Diagnostic: show active ambulances and proximity
            try:
                import traci as _traci
                all_vehs = _traci.vehicle.getIDList()
                emg_vehs = [v for v in all_vehs if _traci.vehicle.getTypeID(v).startswith("emergency")]
                if emg_vehs:
                    min_d = 9999.0
                    for v in emg_vehs:
                        vx, vy = _traci.vehicle.getPosition(v)
                        for aid in env.agent_ids:
                            jx, jy = env.junction_pos.get(aid, (0.0, 0.0))
                            if jx == 0.0 and jy == 0.0:
                                continue
                            dist = ((vx - jx)**2 + (vy - jy)**2)**0.5
                            if dist < min_d:
                                min_d = dist
                    
                    print(f"    {CYAN}[DIAG] Ambulances active: {len(emg_vehs)} | Nearest to junction: {min_d:.1f}m (triggers at <150m){RESET}")
            except Exception as e:
                print(f"  [DIAG ERROR] {e}")

        if terminateds["__all__"] or step >= 1000:
            break

    # ─── Final Report ───
    banner("📋 Evaluation Complete — Final Results")

    print(f"  {'Junction':<14} {'Total Reward':>14}  {'Override Events':>16}  {'Verdict'}")
    print(f"  {'-'*60}")

    for aid in env.agent_ids:
        r  = total_rewards[aid]
        ov = total_overrides[aid]
        verdict = f"{GREEN}✔ AI handled well{RESET}" if r > -5000 else f"{YELLOW}⚠ moderate congestion{RESET}"
        ov_str  = f"{RED}{ov:>5} overrides{RESET}" if ov > 0 else f"{GREEN}{ov:>5} overrides{RESET}"
        print(f"  {YELLOW}{aid:<14}{RESET} {r:>14.2f}  {ov_str}  {verdict}")

    avg_reward = sum(total_rewards.values()) / len(total_rewards)
    print(f"\n  {BOLD}Average Reward across all junctions: {avg_reward:.2f}{RESET}")
    print(f"  {BOLD}Total Emergency Override Events: {emergency_events}{RESET}")

    if avg_reward > -4000:
        print(f"\n  {GREEN}{BOLD}🏆 AI Performance: EXCELLENT — Traffic optimized effectively!{RESET}")
    elif avg_reward > -7000:
        print(f"\n  {YELLOW}{BOLD}👍 AI Performance: GOOD — Moderate optimization achieved.{RESET}")
    else:
        print(f"\n  {RED}{BOLD}⚠ AI Performance: NEEDS IMPROVEMENT — High congestion detected.{RESET}")

    print(f"\n  {CYAN}How to interpret:{RESET}")
    print(f"    • Rewards closer to 0 = less waiting time = better AI")
    print(f"    • Override Events = ambulance was detected and light was force-switched")
    print(f"    • Watch the SUMO GUI: red-glowing vehicles are 🚑 ambulances getting priority\n")

    env.close()
    ray.shutdown()


if __name__ == "__main__":
    CHECKPOINT_PATH = os.path.join(os.path.dirname(__file__), "models", "ppo_traffic_final")
    evaluate_model(CHECKPOINT_PATH)
