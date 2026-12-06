# Quick Start Guide - PyBullet Robot Integration

Get up and running with the Enhanced Mercy robot integration in 5 minutes!

## Installation

### Step 1: Install PyBullet
```bash
pip install pybullet numpy
```

### Step 2: Verify Installation
```bash
python -c "import pybullet; print('✓ PyBullet ready!')"
```

## Running the Demo

### Option 1: Interactive Demo (Recommended)
```bash
cd mercy_v1_01/robot
python demo_robot.py
```

This runs an interactive demo showing:
- Basic navigation with visualization
- Multi-task learning
- Uncertainty tracking
- Narrative identity construction

### Option 2: Run Tests
```bash
cd mercy_v1_01/robot
python test_pybullet_integration.py --test all
```

### Option 3: Quick Example
```bash
cd mercy_v1_01/robot
python pybullet_robot.py
```

## Basic Usage

### Minimal Example

```python
from mercy_v1_01.patch.patch import EnhancedMercySystem
from mercy_v1_01.robot.pybullet_robot import MercyRobotIntegration

# Initialize
mercy = EnhancedMercySystem()
integration = MercyRobotIntegration(mercy, gui=True)

# Run episode
episode = integration.run_episode(task='navigate', max_steps=200)

# Results
print(f"Success: {episode['success']}")
print(f"Steps: {episode['total_steps']}")

# Cleanup
integration.close()
```

### Run Multiple Episodes

```python
# Run curriculum learning
results = integration.run_curriculum(num_episodes=10, visualize=True)

# Get statistics
stats = integration.get_statistics()
print(f"Success rate: {stats['success_rate']*100:.1f}%")
```

## What You'll See

### GUI Visualization
- **Blue box**: Robot
- **Green sphere**: Navigate goal
- **Yellow sphere**: Fetch goal
- **Blue sphere**: Clean goal
- **Red cylinders**: Obstacles

### Console Output
```
Episode 1: Task=navigate
  Steps: 87
  Success: True
  Distance: 8.45m
  Collisions: 0
  Energy used: 42.3%
```

## Common Tasks

### Change Robot Speed
```python
from mercy_v1_01.robot.pybullet_robot import RobotConfig

config = RobotConfig()
config.action_speeds = {0: 0.2, 1: 0.5, 2: 0.9}  # slower
integration = MercyRobotIntegration(mercy, gui=True, robot_config=config)
```

### Adjust Energy Drain
```python
config = RobotConfig()
config.energy_drain_fast = 1.5  # drain faster
integration = MercyRobotIntegration(mercy, gui=True, robot_config=config)
```

### Run Without GUI (Faster)
```python
integration = MercyRobotIntegration(mercy, gui=False)
episode = integration.run_episode(task='navigate', visualize=False)
```

### Test Specific Task
```python
# Navigate task
episode = integration.run_episode(task='navigate', max_steps=200)

# Fetch task
episode = integration.run_episode(task='fetch', max_steps=200)

# Clean task
episode = integration.run_episode(task='clean', max_steps=200)
```

## Understanding the Output

### Episode Data
```python
episode = {
    'success': True,           # Goal reached
    'total_steps': 87,         # Steps taken
    'distance_traveled': 8.45, # Meters traveled
    'collisions': 0,           # Collision count
    'energy_used': 0.423,      # Energy consumed (0-1)
    'total_reward': 5.2        # Cumulative reward
}
```

### Mercy Statistics
```python
stats = mercy.stats
# {
#     'steps': 500,
#     'gaps_surfaced': 12,
#     'transfers': 8,
#     'explorations': 45
# }
```

### Capability Beliefs
```python
for name, belief in mercy.self_model.capabilities.items():
    print(f"{name}:")
    print(f"  Success rate: {belief.success_rate:.3f}")
    print(f"  Confidence: {belief.confidence:.3f}")
    print(f"  Epistemic uncertainty: {belief.epistemic_uncertainty:.3f}")
```

## Troubleshooting

### "PyBullet not found"
```bash
pip install pybullet
```

### "Could not import EnhancedMercySystem"
Make sure patch.py is in the correct location:
```
mercy_v1_01/
├── patch/
│   └── patch.py
└── robot/
    └── pybullet_robot.py
```

### Robot not moving
- Check energy level (may be depleted)
- Try increasing max_steps
- Verify no collisions blocking movement

### Simulation too slow
```python
# Disable GUI
integration = MercyRobotIntegration(mercy, gui=False)

# Disable visualization
episode = integration.run_episode(task='navigate', visualize=False)
```

### "Module not found" errors
```bash
# Make sure you're in the right directory
cd mercy_v1_01/robot

# Or add to Python path
export PYTHONPATH="${PYTHONPATH}:/path/to/mercy_v1_01"
```

## Next Steps

### 1. Explore Different Configurations
Try different robot configurations to see how they affect learning:
- Battery capacity
- Energy drain rates
- Sensor range and noise
- Action speeds

### 2. Analyze Learning Dynamics
```python
# Run many episodes
for i in range(50):
    episode = integration.run_episode(task='navigate', max_steps=100, visualize=False)
    
# Analyze uncertainty reduction
for name, belief in mercy.self_model.capabilities.items():
    print(f"{name}: epistemic={belief.epistemic_uncertainty:.3f}")
```

### 3. Test Transfer Learning
```python
# Learn in one task
for i in range(10):
    integration.run_episode(task='navigate', max_steps=100, visualize=False)

# Test transfer to similar task
episode = integration.run_episode(task='fetch', max_steps=100, visualize=False)

print(f"Transfers made: {mercy.stats['transfers']}")
```

### 4. Examine Narrative Identity
```python
# After several episodes
narrative = mercy.identity.get_self_report()
print(narrative)
```

## Advanced Usage

See the full [README.md](README.md) for:
- Complete API reference
- Advanced examples
- Research citations
- Performance optimization
- Custom environments

## Getting Help

- Check [README.md](README.md) for detailed documentation
- Run tests: `python test_pybullet_integration.py --test all`
- Review demo code: `demo_robot.py`
- Examine test cases: `test_pybullet_integration.py`

## Quick Reference

### Import Statements
```python
from mercy_v1_01.patch.patch import EnhancedMercySystem, FullEnhancedMercySystem
from mercy_v1_01.robot.pybullet_robot import (
    MercyRobotIntegration,
    PyBulletRobot,
    PyBulletEnvironment,
    RobotConfig
)
```

### Essential Methods
```python
# Create integration
integration = MercyRobotIntegration(mercy, gui=True)

# Run episode
episode = integration.run_episode(task='navigate', max_steps=200)

# Run curriculum
results = integration.run_curriculum(num_episodes=10)

# Get stats
stats = integration.get_statistics()

# Cleanup
integration.close()
```

### Configuration
```python
config = RobotConfig(
    battery_capacity=100.0,
    energy_drain_fast=0.8,
    sensor_range=5.0,
    max_wheel_velocity=10.0
)
```

---

**Ready to start?** Run `python demo_robot.py` and watch Mercy learn!
