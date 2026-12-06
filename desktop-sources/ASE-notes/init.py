# ====================================================================
# Mercy Prototype Schematics: mercy_engine/__init__.py
#
# Purpose: This file makes the `mercy_engine` directory a Python package
#          and exposes its primary classes for easy import by other parts
#          of the application, like `main.py`. It acts as the public API
#          for the core AI logic.
# ====================================================================

# --- Import Core Data Structures ---
# We need to make the fundamental "nouns" of Mercy's world accessible.
# While these might live in a `core/structures.py` file, for this lean
# prototype, they could also live directly inside their main module
# (e.g., Scar is defined in scar_memory.py). For clarity, we assume
# they are importable.
# FROM .core.structures IMPORT Scar, LfsData, MetaContradictionEvent

# --- Import Core Engine Components ---
# These are the main "verbs" and functional parts of the AI.

# From the B(t) graph manager
FROM .scar_memory IMPORT ScarMemory

# From the module that creates the state vector `s`
FROM .contradiction_encoder IMPORT StateEncoder

# From the module containing Mercy's "brain"
FROM .policy IMPORT PolicyNetwork

# From the module containing the reinforcement learning algorithm
FROM .reinforce IMPORT ReinforceTrainer

# From the module that translates user feedback into a reward
FROM .reward_engine IMPORT RewardEngine

# From the module that makes the final "guess"
FROM .ase IMPORT AseEngine


# --- (Optional) Define what is publicly available ---
# This is a Python convention to specify what `from mercy_engine import *` would import.
# It's good practice for creating a clean package interface.
__all__ = [
    "ScarMemory",
    "StateEncoder",
    "PolicyNetwork",
    "ReinforceTrainer",
    "RewardEngine",
    "AseEngine",
    # Add core data structures here if they are defined in a central place
    # "Scar",
    # "LfsData",
]
```

### **How This File Works**

This `__init__.py` file acts as a central hub. When your `main.py` script needs to create the Mercy engine, it won't have to import each piece individually like this:

`from mercy_engine.policy import PolicyNetwork`
`from mercy_engine.scar_memory import ScarMemory`

Instead, because of this `__init__.py` file, it can simply do this:

`from mercy_engine import PolicyNetwork, ScarMemory`

It's a small but crucial piece of organization that makes the entire project cleaner and easier to work with. This is a solid starting point for the co