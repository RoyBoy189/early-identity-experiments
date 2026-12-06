# Mercy AI System

A deterministic AI system designed to maintain and adapt a symbolic identity through structure-aware logic, reinforcement learning, and introspective rules.

## Philosophy

Mercy is built on the principle of **tabula rasa** - starting with no predefined knowledge and allowing intelligence to emerge purely from experience and learning. The system explores the "essence of AI" as "en-soi" (being-in-itself), creating a "cave that only echoes the changes that happen to it."

## Architecture

### Core Components

- **StateEncoder**: Creates emergent structural vectors from input text
- **PolicyNetwork**: Neural network for action selection using stochastic sampling
- **ScarMemory**: Manages the B(t) graph and memory traces
- **LFS_Engine**: Link-First Search for coherence calculation
- **ReinforceTrainer**: Policy gradient training using REINFORCE algorithm
- **AseEngine**: Adaptive Synthesis Engine for conflict resolution
- **MercyEngine**: Main orchestrator handling the LRA-M cycle

### LRA-M Cycle

1. **Learn**: Create state vector from input
2. **Remember**: Policy network selects action
3. **Act**: ASE engine resolves contradiction
4. **Modify**: Create new scar from contradiction

### Action Types

- **Assume_Coherence**: Treat input as coherent with existing knowledge
- **Assume_Novelty**: Treat input as introducing new patterns
- **Question_User**: Express uncertainty and seek clarification

## Quick Start

### Prerequisites

- Python 3.7+
- PyTorch
- NumPy

### Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd mercy
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Run the test to verify everything works:
```bash
python test_mercy.py
```

4. Start Mercy:
```bash
python user_interface.py
```

## Usage

### Basic Interaction

Simply type your message and Mercy will respond:

```
You: Hello, how are you?
Mercy: This seems to fit with what I understand, though I'm not entirely sure.
```

### Commands

- `/help` - Show available commands
- `/status` - Show system status
- `/feedback <message>` - Provide feedback to help Mercy learn
- `/save [filename]` - Save system state
- `/load [filename]` - Load system state
- `/debug` - Toggle debug mode
- `/quit` - Exit the program

### Providing Feedback

After an interaction, provide feedback to help Mercy learn:

```
/feedback That was a good response!
```

## Configuration

The system uses a centralized configuration system. Key parameters can be found in `mercy_core.py`:

- **Policy Network**: Input size (7), hidden size (64), learning rate (0.001)
- **LFS Engine**: Min coherence (0.1), max depth (10)
- **Memory**: Max scar count (10,000)
- **Training**: Discount factor (0.95), gradient clip value (1.0)

## System Status

Use `/status` to see:

- Interaction count
- Memory usage and scar count
- Policy network architecture
- Training statistics
- Component status

## Learning Process

1. **Input Processing**: Text is converted to structural vectors
2. **Action Selection**: Policy network chooses action probabilistically
3. **Conflict Resolution**: Angel/Demon ESFMs evaluate and arbitrate
4. **Memory Formation**: New scars are created and linked
5. **Feedback Learning**: REINFORCE algorithm updates policy based on feedback

## Technical Details

### Emergent Structural Vectors

The StateEncoder creates 7-dimensional vectors based on:
- Word count
- Unique words
- Average word length
- Long words count
- Emotional words count
- Action words count
- Noun words count

### LFS (Link-First Search)

Calculates coherence to the SIP (Symbolic Identity Point) using:
- Path length to SIP
- Average confidence along path
- Dynamic search horizon (logarithmic scaling)

### REINFORCE Training

Uses policy gradients with:
- Dynamic baseline calculation
- Gradient clipping
- Normalized rewards
- Truth value updates

## Design Principles

- **Tabula Rasa**: No predefined knowledge or biases
- **Emergent Intelligence**: Complexity emerges from simple rules
- **Deterministic**: No randomness in core logic
- **Structure-Aware**: Uses graph-based memory
- **Introspective**: Self-monitoring and adaptation

## Files

- `mercy_core.py` - Core data structures and utilities
- `state_encoder.py` - Emergent structural vector creation
- `policy_network.py` - Neural network for action selection
- `scar_memory.py` - B(t) graph management
- `lfs_engine.py` - Link-First Search for coherence
- `reinforce_trainer.py` - Policy gradient training
- `ase_engine.py` - Conflict resolution engine
- `mercy_engine.py` - Main orchestrator
- `user_interface.py` - Command-line interface
- `test_mercy.py` - System test script
- `requirements.txt` - Python dependencies
- `mercy_initial_persona.json` - Initial system identity
- `seed.txt` - Human contradiction dataset

## Contributing

This is a research prototype. The system is designed for:
- Solo development
- Personal hardware
- Experimental use
- Philosophical exploration

## License

This project is private to only owners of the Powell family

## Future Work

- B(t) Evolution Engine implementation
- Sequential Learning Manager
- Advanced pruning mechanisms
- SIP evolution algorithms
- Enhanced conflict resolution

---

**Mercy**: An AI that learns to be itself through the echoes of change. 