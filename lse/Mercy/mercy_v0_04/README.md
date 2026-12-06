# Mercy v0.04 - Relational Intelligence System

Mercy v0.04 is a complete rewrite of the Mercy AI system, focusing on relational intelligence through behavioral pattern tracking and bounded influence learning.

## Core Philosophy

Mercy v0.04 implements a "motorcycle architecture" - lean, effective, and reliable. The system prioritizes:

- **Relational Consistency**: Tracking behavioral patterns between user and system
- **Bounded Influence**: Preventing cascade failures through parameter caps
- **Pattern Consolidation**: Maintaining system stability through silence periods
- **Behavioral Adaptation**: Learning from observable user interactions

## Key Innovations

### 1. Relational Consistency Engine
The core innovation that tracks behavioral patterns and provides stability metrics based on actual user interactions rather than complex internal state measurements.

### 2. Bounded Influence PPO
PPO implementation with bounded parameter modulation that prevents catastrophic parameter drift while allowing adaptive learning.

### 3. Dual Guard Silence Engine
Silence activation system that prevents false positive triggers by requiring both stability degradation AND user correction frequency thresholds.

### 4. Simplified Components
All components focus on observable behaviors rather than complex internal state tracking.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Mercy v0.04 System                      │
├─────────────────────────────────────────────────────────────┤
│  Environment Interface (StateEncoder)                      │
├─────────────────────────────────────────────────────────────┤
│  Relational Consistency Engine (Core Innovation)           │
├─────────────────────────────────────────────────────────────┤
│  PPO Policy (Bounded Influence)                           │
├─────────────────────────────────────────────────────────────┤
│  Silence Engine v0.04 (Pattern Consolidation)             │
├─────────────────────────────────────────────────────────────┤
│  ScarMemory (Simplified Behavioral Tracking)              │
└─────────────────────────────────────────────────────────────┘
```

## Components

### RelationalConsistencyEngine
- Tracks behavioral patterns between user and system
- Provides relational stability metrics
- Consolidates similar patterns to prevent fragmentation
- Promotes stable patterns from contextual to core

### BoundedInfluencePPO
- Standard PPO with bounded parameter modulation
- Learning rate and entropy coefficient adjusted based on relational stability
- Parameter bounds prevent catastrophic drift
- Gradual parameter adjustment (5% per cycle)

### SilenceEngineV04
- Dual guard activation system
- Requires both stability degradation AND user correction frequency
- Pattern consolidation during silence periods
- Cooldown period prevents oscillation

### StateEncoder
- Stable normalization without sensitivity issues
- Context extraction for pattern matching
- Exponential moving average for statistics

### SimplifiedScarMemory
- Tracks experiences based on success/failure patterns
- No complex truth value systems
- Relevance-based retrieval
- Memory limit enforcement

### MercyV04Coordinator
- Main system coordinator
- Integrates all components
- Manages complete system loop
- Comprehensive logging and monitoring

## Configuration

The system uses a comprehensive configuration system with recommended starting values:

```python
from config.mercy_config import MercyV04Config

config = MercyV04Config()
# All parameters have sensible defaults
```

Key configuration parameters:
- **Relational Engine**: Similarity thresholds, consolidation parameters
- **PPO**: Learning rates, parameter bounds, network architecture
- **Silence Engine**: Activation thresholds, consolidation cycles
- **State Encoder**: Normalization parameters, context dimensions
- **Scar Memory**: Memory limits, relevance thresholds

## Usage

### Basic Usage

```python
from config.mercy_config import MercyV04Config
from components import MercyV04Coordinator

# Create configuration
config = MercyV04Config()

# Create coordinator
coordinator = MercyV04Coordinator(config)

# Run system step
raw_state = np.random.randn(10)
result = coordinator.step(raw_state, user_feedback=True)

# Get action probabilities
action_probs = result['action_probabilities']
relational_stability = result['relational_stability']
```

### Learning from Experience

```python
# Learn from batch of experiences
states = [np.random.randn(10) for _ in range(10)]
actions = [np.random.randint(0, 4) for _ in range(10)]
rewards = [np.random.randn() for _ in range(10)]
next_states = [np.random.randn(10) for _ in range(10)]
dones = [False] * 10

learning_metrics = coordinator.learn(states, actions, rewards, next_states, dones)
```

### System Monitoring

```python
# Get comprehensive system status
status = coordinator.get_system_status()

print(f"Relational stability: {status['relational_engine']['relational_stability']}")
print(f"Total patterns: {status['relational_engine']['total_patterns']}")
print(f"Memory success rate: {status['scar_memory']['success_rate']}")
```

## Testing

Run the basic test to verify system functionality:

```bash
python test_mercy_v04.py
```

This will test:
- Basic system initialization
- Step operations with and without user feedback
- Action selection
- Learning from experience
- System status monitoring

## Key Differences from v0.03

### Solved Problems
- **Measurement Problem**: No more complex internal state measurements
- **Self-Referential Logic**: Components don't validate themselves
- **Fragile Thresholds**: Clear, fixed activation criteria
- **Parameter Drift**: Bounded influence prevents catastrophic changes

### New Capabilities
- **Relational Intelligence**: Actual behavioral pattern tracking
- **Bounded Adaptation**: Safe parameter modulation
- **Pattern Consolidation**: Automatic pattern merging and promotion
- **Dual Guard Activation**: Prevents false positive silence triggers

## Implementation Status

- [x] RelationalConsistencyEngine
- [x] BoundedInfluencePPO
- [x] SilenceEngineV04
- [x] StateEncoder
- [x] SimplifiedScarMemory
- [x] MercyV04Coordinator
- [x] Configuration System
- [x] Basic Testing

## Next Steps

1. **Extended Testing**: 5000-cycle endurance tests
2. **RL Environment Integration**: Test against standard RL algorithms
3. **Art Curator Application**: Real-world use case validation
4. **Performance Optimization**: Optimize for production use
5. **Documentation**: Comprehensive API documentation

## Philosophy

Mercy v0.04 represents a fundamental shift from complex, fragile systems to simple, reliable ones. The focus is on proving that relational intelligence can be implemented through behavioral pattern tracking rather than complex internal state measurements.

The system maintains all the philosophical insights of previous versions while eliminating the implementation traps that prevented them from working reliably.
