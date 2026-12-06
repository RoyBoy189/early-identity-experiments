# PyBullet Robot Integration for Enhanced Mercy Architecture

This module provides a complete PyBullet physics simulation integration for the Enhanced Mercy Architecture (patch.py), enabling realistic robot embodiment for testing research-backed learning algorithms.

## Features

### 🤖 Realistic Robot Simulation
- **Differential drive mobile robot** with physics-based dynamics
- **Sensor noise modeling** for realistic perception
- **Battery/energy management** with action-dependent drain
- **Collision detection** and obstacle avoidance
- **Multi-task scenarios**: navigate, fetch, clean

### 🧠 Mercy System Integration
- **UCB Exploration**: Upper Confidence Bound action selection
- **Uncertainty Decomposition**: Epistemic vs aleatoric uncertainty
- **Transfer Learning**: Domain-adaptive similarity metrics
- **Power-Law Memory**: Realistic memory decay
- **Narrative Identity**: Causal story construction
- **Counterfactual Reasoning**: Learning from alternatives

### 📊 Research-Backed Components
All components are based on peer-reviewed research:
- Auer et al. (2002): UCB exploration
- Kendall & Gal (2017): Uncertainty decomposition
- Wixted & Ebbesen (1991): Power-law forgetting
- Ben-David et al. (2010): Domain adaptation
- Guo et al. (2017): Calibration (ECE)

## Installation

### Prerequisites
```bash
pip install numpy pybullet
```

### Verify Installation
```bash
python -c "import pybullet; print('PyBullet installed successfully')"
```

## Quick Start

### Basic Usage

```python
from mercy_v1_01.patch.patch import EnhancedMercySystem
from mercy_v1_01.robot.pybullet_robot import MercyRobotIntegration

# Initialize Mercy system
mercy = EnhancedMercySystem()

# Create robot integration
integration = MercyRobotIntegration(mercy, gui=True)

# Run single episode
episode = integration.run_episode(task='navigate', max_steps=200)

print(f"Success: {episode['success']}")
print(f"Steps: {episode['total_steps']}")
print(f"Distance: {episode['distance_traveled']:.2f}m")

integration.close()
```

### Curriculum Learning

```python
# Run multiple episodes with curriculum
results = integration.run_curriculum(num_episodes=10, visualize=True)

# Get statistics
stats = integration.get_statistics()
print(f"Success rate: {stats['success_rate']*100:.1f}%")
```

### Custom Robot Configuration

```python
from mercy_v1_01.robot.pybullet_robot import RobotConfig

# Create custom config
config = RobotConfig(
    battery_capacity=150.0,
    energy_drain_fast=1.0,
    sensor_range=8.0,
    max_wheel_velocity=12.0
)

integration = MercyRobotIntegration(mercy, gui=True, robot_config=config)
```

## Architecture

### Components

```
robot/
├── pybullet_robot.py          # Main integration module
├── test_pybullet_integration.py  # Comprehensive test suite
├── README.md                   # This file
└── __init__.py                 # Package initialization
```

### Class Hierarchy

```
MercyRobotIntegration
├── PyBulletRobot
│   ├── Physical simulation
│   ├── Energy management
│   └── Sensor noise
├── PyBulletEnvironment
│   ├── Obstacle management
│   ├── Goal markers
│   └── Task definitions
└── EnhancedMercySystem (from patch.py)
    ├── UCBExploration
    ├── EnhancedSelfModel
    ├── LearnedTransferMetrics
    ├── PowerLawMemory
    ├── NarrativeIdentity
    └── CounterfactualReasoner
```

## Testing

### Run All Tests
```bash
cd mercy_v1_01/robot
python test_pybullet_integration.py --test all
```

### Run Specific Tests
```bash
# Test basic navigation
python test_pybullet_integration.py --test navigation

# Test multi-task learning
python test_pybullet_integration.py --test multitask

# Test transfer learning
python test_pybullet_integration.py --test transfer

# Test energy management
python test_pybullet_integration.py --test energy

# Test uncertainty decomposition
python test_pybullet_integration.py --test uncertainty

# Test narrative identity
python test_pybullet_integration.py --test narrative
```

### Test Coverage

1. **Basic Navigation**: UCB exploration and goal-directed behavior
2. **Multi-Task Learning**: Shared representations across tasks
3. **Transfer Learning**: Knowledge transfer between similar contexts
4. **Energy Management**: Action selection based on battery level
5. **Uncertainty Decomposition**: Epistemic vs aleatoric uncertainty
6. **Narrative Identity**: Causal story construction from experience

## API Reference

### MercyRobotIntegration

Main integration class connecting Mercy to PyBullet.

```python
integration = MercyRobotIntegration(
    mercy_system,      # EnhancedMercySystem or FullEnhancedMercySystem
    gui=True,          # Use GUI visualization
    robot_config=None  # Optional RobotConfig
)
```

#### Methods

- `run_episode(task, max_steps, visualize)`: Run single episode
- `run_curriculum(num_episodes, visualize)`: Run curriculum learning
- `get_statistics()`: Get overall statistics
- `close()`: Clean up PyBullet

### PyBulletRobot

Robot simulation with physics.

```python
robot = PyBulletRobot(client, start_pos, config)
```

#### Methods

- `apply_action(action, dt)`: Apply Mercy action (0=slow, 1=medium, 2=fast)
- `get_position()`: Get 2D position with sensor noise
- `get_energy_level()`: Get discrete energy level ('low', 'medium', 'high')
- `reset(position)`: Reset robot state

### PyBulletEnvironment

Environment with obstacles and goals.

```python
env = PyBulletEnvironment(client, arena_size)
```

#### Methods

- `setup_arena(num_obstacles)`: Create obstacles
- `setup_goal_markers()`: Create visual goal markers
- `set_task(task_name)`: Set current task
- `check_goal_reached(robot_pos)`: Check if goal reached

### RobotConfig

Configuration dataclass for robot parameters.

```python
config = RobotConfig(
    wheel_radius=0.05,
    battery_capacity=100.0,
    sensor_range=5.0,
    # ... more parameters
)
```

## Examples

### Example 1: Basic Navigation with Visualization

```python
from mercy_v1_01.patch.patch import EnhancedMercySystem
from mercy_v1_01.robot.pybullet_robot import MercyRobotIntegration

mercy = EnhancedMercySystem()
integration = MercyRobotIntegration(mercy, gui=True)

try:
    episode = integration.run_episode(
        task='navigate',
        max_steps=200,
        visualize=True
    )
    
    print(f"\nResults:")
    print(f"  Success: {episode['success']}")
    print(f"  Steps: {episode['total_steps']}")
    print(f"  Collisions: {episode['collisions']}")
    
finally:
    integration.close()
```

### Example 2: Multi-Task Curriculum

```python
from mercy_v1_01.patch.patch import FullEnhancedMercySystem
from mercy_v1_01.robot.pybullet_robot import MercyRobotIntegration

# Define all contexts
all_contexts = [
    {'location': loc, 'energy_level': energy, 'task': task}
    for loc in range(5)
    for energy in ['low', 'medium', 'high']
    for task in ['navigate', 'fetch', 'clean']
]

# Initialize full system
mercy = FullEnhancedMercySystem(all_contexts, ['navigate', 'fetch', 'clean'])
integration = MercyRobotIntegration(mercy, gui=True)

try:
    # Run curriculum
    results = integration.run_curriculum(num_episodes=15, visualize=True)
    
    # Analyze results
    stats = integration.get_statistics()
    print(f"\nSuccess rate: {stats['success_rate']*100:.1f}%")
    print(f"Average steps: {stats['avg_steps']:.1f}")
    
    # Get narrative
    if hasattr(mercy, 'identity'):
        print("\n" + mercy.identity.get_self_report())
    
finally:
    integration.close()
```

### Example 3: Analyzing Uncertainty

```python
mercy = EnhancedMercySystem()
integration = MercyRobotIntegration(mercy, gui=False)

try:
    # Run episodes to build beliefs
    for i in range(10):
        integration.run_episode(task='navigate', max_steps=100, visualize=False)
    
    # Analyze capabilities
    for name, belief in mercy.self_model.capabilities.items():
        print(f"\n{name}:")
        print(f"  Success rate: {belief.success_rate:.3f}")
        print(f"  Epistemic uncertainty: {belief.epistemic_uncertainty:.3f}")
        print(f"  Aleatoric uncertainty: {belief.aleatoric_uncertainty:.3f}")
        print(f"  Confidence: {belief.confidence:.3f}")
    
    # Check calibration
    ece = mercy.self_model.compute_ece()
    print(f"\nExpected Calibration Error: {ece:.3f}")
    
finally:
    integration.close()
```

## Performance Tips

### Faster Simulation
```python
# Disable GUI for faster execution
integration = MercyRobotIntegration(mercy, gui=False)

# Reduce visualization delay
episode = integration.run_episode(task='navigate', visualize=False)
```

### Memory Management
```python
# Close integration when done
integration.close()

# Or use context manager pattern
with MercyRobotIntegration(mercy, gui=True) as integration:
    results = integration.run_curriculum(num_episodes=10)
# Automatically closes
```

## Troubleshooting

### PyBullet Not Found
```bash
pip install pybullet
```

### Import Errors
Make sure patch.py is in the correct location:
```
mercy_v1_01/
├── patch/
│   └── patch.py
└── robot/
    └── pybullet_robot.py
```

### Slow Simulation
- Use `gui=False` for faster execution
- Reduce `max_steps` per episode
- Set `visualize=False` in run_episode

### Robot Not Moving
- Check energy level (may be depleted)
- Verify action mapping in RobotConfig
- Check for collisions blocking movement

## Research Citations

This implementation is based on the following research:

1. **UCB Exploration**: Auer, P., Cesa-Bianchi, N., & Fischer, P. (2002). Finite-time analysis of the multiarmed bandit problem. *Machine Learning*, 47(2-3), 235-256.

2. **Uncertainty Decomposition**: Kendall, A., & Gal, Y. (2017). What uncertainties do we need in bayesian deep learning for computer vision? *NeurIPS*.

3. **Power-Law Forgetting**: Wixted, J. T., & Ebbesen, E. B. (1991). On the form of forgetting. *Psychological Science*, 2(6), 409-415.

4. **Domain Adaptation**: Ben-David, S., Blitzer, J., Crammer, K., Kulesza, A., Pereira, F., & Vaughan, J. W. (2010). A theory of learning from different domains. *Machine Learning*, 79(1-2), 151-175.

5. **Calibration**: Guo, C., Pleiss, G., Sun, Y., & Weinberger, K. Q. (2017). On calibration of modern neural networks. *ICML*.

## License

Part of the Mercy Architecture project. See main project LICENSE.

## Contributing

Contributions welcome! Please ensure:
- Code follows existing style
- Tests pass: `python test_pybullet_integration.py --test all`
- Documentation is updated
- Research citations are included for new algorithms

## Contact

For questions or issues, please refer to the main Mercy project documentation.
