import os
import ray
from ray import tune
from ray.rllib.algorithms.ppo import PPOConfig
from backend.ai.env import SumoEnv

def train_multi_agent():
    # Initialize Ray
    ray.init(ignore_reinit_error=True)
    
    # Configure Agent IDs
    agent_ids = ["J250_350", "J500_350", "J750_350", "J250_650", "J500_650", "J750_650"]
    
    # Register the custom SumoEnv
    from ray.tune.registry import register_env
    register_env("MultiSumoEnv", lambda config: SumoEnv(config))
    
    # Define Multi-Agent Policy Mapping
    # All agents share the same policy ("shared_policy") since they are structurally identical
    # We use the same observation and action space defined in SumoEnv
    # Actually, we define the policy by providing a dummy environment instance or its spaces
    env = SumoEnv()
    obs_space = env._obs_space_in
    act_space = env._action_space_in
    env.close()

    config = (
        PPOConfig()
        .environment("MultiSumoEnv", env_config={
            "net_file": "sim/config.sumocfg", 
            "use_gui": False,
            "agent_ids": agent_ids
        })
        .framework("torch")
        .env_runners(num_env_runners=1)
        .resources(num_gpus=0)
        .training(
            lr=0.0001,
            gamma=0.99,
            model={"fcnet_hiddens": [128, 128]} # Slightly larger model for coordination
        )
        .multi_agent(
            policies={
                "shared_policy": (None, obs_space, act_space, {})
            },
            policy_mapping_fn=lambda agent_id, *args, **kwargs: "shared_policy"
        )
    )
    
    # Run training with Tune
    tuner = tune.Tuner(
        "PPO",
        run_config=tune.RunConfig(
            stop={"training_iteration": 200},  # Increase for the more complex priority task
            checkpoint_config=tune.CheckpointConfig(checkpoint_frequency=25)
        ),
        param_space=config.to_dict()
    )
    
    results = tuner.fit()
    print("Multi-Agent Training finished.")

if __name__ == "__main__":
    train_multi_agent()
