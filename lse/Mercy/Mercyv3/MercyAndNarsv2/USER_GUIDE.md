# MERCY V4 User Guide

Welcome to MERCY V4! This guide shows you how to use MERCY's 6 logic strategies in your workflow.

## Quick Start

MERCY V4 can be used in three ways:
1. **VS Code Extension** - IDE integration with live validation
2. **Terminal UI (TUI)** - Standalone chat interface
3. **Python API** - Direct integration into your code

### Testing Your Installation

Before using MERCY, verify all components are working:

```bash
# Run automated diagnostics (all 6 strategies)
python run_tests.py

# Or run quick tests only (skip LLM bridge)
python run_tests.py --quick

# Run specific test
python run_tests.py memory
```

**Expected output:**
```
✅ PASS: Memory System (BeliefStore + Conflict Matrix)
✅ PASS: Immune System (Validator)
✅ PASS: Brain (Router + Bayesian)
✅ PASS: Correction Handler
✅ PASS: Force Override (Strategy 5)
✅ PASS: LLM Bridge (Integration)

Overall: 6/6 tests passed
🎉 ALL TESTS PASSED
```

See [SMOKE_TESTS.md](SMOKE_TESTS.md) for manual end-to-end testing.

---

## 1. Using the Terminal UI (Easiest Way to Start)

### Prerequisites

Before running the TUI, ensure your LLM backend is ready:

1. **ngrok tunnel active** - MERCY uses ngrok to connect to Ollama on Colab
2. **Ollama running** - Your dolphin-12b model should be running on Colab
3. **Update ngrok URL** - Edit [llm_bridge.py:59](llm_bridge.py#L59) with your current ngrok URL:
   ```python
   base_url: str = "https://your-ngrok-url.ngrok-free.dev"
   ```

### Launch the TUI

```bash
cd MercyAndNarsv2
python Mercy_tui_simple.py
```

You'll see:
```
Initializing MERCY V4...
Connecting to LLM Bridge...
✓ LLM Bridge connected
```

If the LLM Bridge fails to connect, the TUI will continue in demo mode with helpful fallback responses.

### What You'll See

```
┌─ Stream ─────────────────────────────────────────────────────────────┐
│ # Welcome to MERCY V4                                                │
│                                                                       │
│ All 6 Logic Strategies Active:                                       │
│ ✓ Strategy 1: Trust but Verify (LSP Fallback)                       │
│ ✓ Strategy 2: Executable Verification                               │
│ ✓ Strategy 3: PID Control                                           │
│ ✓ Strategy 4: Dual-Brain Sync                                       │
│ ✓ Strategy 5: Force Override                                        │
│ ✓ Strategy 6: Proto-Symbol Graduation                               │
│                                                                       │
│ Type your message or use commands:                                   │
│ - /ground <spec> - Ground mathematical spec                          │
│ - /force <correction> - Force override a belief                      │
│ - /exit - Exit TUI                                                   │
└──────────────────────────────────────────────────────────────────────┘

┌─ Status ─────────────────────────────────────────────────────────────┐
│ [ STABLE ] [ ENTROPY: 0.23 ] [ PID-T: 0.82 ] [ GRAD: 0 ] [ ⚡FORCE: 0 ]│
└──────────────────────────────────────────────────────────────────────┘

You: _
```

### Status Bar Explained

| Indicator | Meaning | Example |
|-----------|---------|---------|
| `STABLE` | No belief conflicts | Green background |
| `CONFLICTS (3)` | 3 active conflicts | Red background |
| `ENTROPY: 0.23` | Bayesian uncertainty (Strategy 4) | Lower is better |
| `PID-T: 0.82` | Auto-suggestion threshold (Strategy 3) | Adapts based on your acceptance |
| `GRAD: 3` | Proto-symbols graduated (Strategy 6) | Learned patterns promoted |
| `⚡FORCE: 1` | Active force overrides (Strategy 5) | User overrides active |

### Example: LLM-Powered Chat

MERCY V4 now connects to your LLM backend via the LLM Bridge for real conversational AI:

```
You: How do I implement Q-learning?

MERCY: Q-learning is a model-free reinforcement learning algorithm. Here's a basic implementation:

1. Initialize Q-table: Q(s,a) = 0 for all state-action pairs
2. For each episode:
   - Observe current state s
   - Choose action a using ε-greedy policy
   - Take action a, observe reward r and next state s'
   - Update: Q(s,a) ← Q(s,a) + α[r + γ max Q(s',a') - Q(s,a)]
   - s ← s'

The key parameters are:
- α (learning rate): typically 0.1-0.5
- γ (discount factor): typically 0.9-0.99
- ε (exploration): start at 1.0, decay to 0.01

Would you like me to show you a complete Python implementation?

💡 Learned 3 new belief(s) from this conversation
```

**What just happened?**
- MERCY called the LLM Bridge with your query
- The LLM (dolphin-12b on Colab) generated the response
- MERCY extracted structured knowledge (Q-learning concepts) and added them to the belief store
- All 6 strategies remain active during LLM calls

If the LLM Bridge connection fails, MERCY will gracefully fall back to demo mode and show helpful error messages.

### Example: Ground a Mathematical Spec (Strategy 2)

```
You: /ground λ ∈ [0,1], λ controls decay rate

MERCY: ✅ Grounding Complete. Mapped 4 symbols.
Strategy 2: 3/3 property tests passed (confidence: 1.0)

Mappings:
- λ → lambda_decay (verified: 0 <= lambda_decay <= 1)
- decay rate → decay_rate (verified: float)
```

**What just happened?**
- MERCY mapped mathematical symbol `λ` to code variable `lambda_decay`
- **Strategy 2** generated executable property tests from constraint `λ ∈ [0,1]`
- All tests passed → confidence = 1.0 (full trust)

### Example: Force Override (Strategy 5)

Let's say MERCY warns you about something you know is correct:

```
You: /force Use numpy.random.seed anyway, I know it's deprecated

MERCY: ⚡ FORCE OVERRIDE applied.
Strategy 5: User correction flagged with metadata['force'] = True

- Override will appear in status bar
- System will track age (warns after 24h)
- You can review force overrides later
```

**What just happened?**
- MERCY detected keyword "force" in your message
- Created a USER_CORRECTION belief with `metadata["force"] = True`
- This overrides MERCY's warning **without changing priority system**
- Force timestamp tracked for audit trail

---

## 2. Using the VS Code Extension

### Installation

```bash
cd mercy_vscode
npm install
vsce package
code --install-extension mercy-v4-*.vsix
```

### Configure the LSP Server Path

Edit `mercy_vscode/extension.js` line 9:

```javascript
args: ['/absolute/path/to/mercy_lsp.py']
```

Or create a VS Code setting:

```json
{
  "mercy.lspPath": "e:/LSE/Mercy/Mercyv3/MercyAndNarsv2/mercy_lsp.py"
}
```

### What You'll See in VS Code

#### 1. Status Bar (Bottom Right)

```
$(shield) STABLE 🟢 | LSP:2 | T:0.85 | GRAD:1
```

Hover over it to see:
```
MERCY V4 Active Strategies:
✓ Strategy 1: Trust but Verify (LSP Fallback)
✓ Strategy 2: Executable Verification
✓ Strategy 3: PID Control
✓ Strategy 4: Dual-Brain Sync
✓ Strategy 5: Force Override
✓ Strategy 6: Proto-Symbol Graduation

Current Status: STABLE 🟢 | LSP:2 | T:0.85 | GRAD:1
```

**Indicators**:
- `LSP:2` - Strategy 1 verified 2 unknown functions via LSP
- `WC:1` - Strategy 1 detected 1 wildcard import (dampened errors)
- `T:0.85` - Strategy 3 current auto-threshold (0.7-0.95)
- `GRAD:1` - Strategy 6 graduated 1 proto-symbol

#### 2. Purple Squiggles (Validation)

```python
def train_agent(learning_rate, unknown_param):
    #                    ~~~~~~~~~~~~~ [MERCY] 'train_agent' does not accept argument 'unknown_param'
    #                                  Suggestion: Did you mean 'discount_factor'?
```

**Strategy 1 in action**:
- If MERCY doesn't know `train_agent` signature, it queries LSP
- If you have `from utils import *`, errors become warnings
- LSP-verified functions shown in status bar

#### 3. Code Lens (Ghost Hints)

Above your code, you might see:

```python
👻 Hint: Consider adding epsilon-greedy exploration

def choose_action(state, q_values):
    return np.argmax(q_values[state])
```

**Strategy 3 in action**:
- PID controller adapts threshold based on your acceptance
- If you keep rejecting, threshold increases → fewer suggestions
- If you keep accepting, threshold decreases → more suggestions

#### 4. Hover Tooltips (Conflicts)

Hover over a conflict:

```
### [!] Reality Check
**Immutable belief conflict**

* **Why:** CODE_ANALYSIS (priority 60) conflicts with OBSERVED (priority 80)
* **Priority:** OBSERVED wins (user saw this work)
* **Suggestion:** `Use discount_factor instead of gamma`

⚡ **FORCE OVERRIDE** (age: 2.3h)
```

**Strategy 5 indicator**: Lightning bolt shows you forced this override 2.3 hours ago.

---

## 3. Using the Python API

### Basic Setup

```python
from belief_store import BeliefStore
from ux_integration import create_mercy_ux

# Initialize MERCY
belief_store = BeliefStore()

# Enable all 6 strategies
ux = create_mercy_ux(
    belief_store,
    enable_adaptive_suggestions=True  # Strategy 3: PID control
)

# Chat with MERCY
response = ux.chat("How do I implement temporal difference learning?")
print(response.text)
```

### Strategy 1: Trust but Verify Validator

```python
from validator import CodeValidator

# Create validator with LSP fallback
validator = CodeValidator(
    belief_store=belief_store,
    lsp_client=None  # Or pass your LSP client
)

# Validate code
code = """
def train_agent(learning_rate, discount_factor):
    agent.update(learning_rate=0.1, unknown_arg=42)
"""

result = validator.validate(code, context_file="agent.py")

# Check results
print(f"Valid: {result.is_valid}")
print(f"Errors: {result.error_count}")
print(f"Warnings: {result.warning_count}")
print(f"LSP verified: {result.functions_lsp_verified}")  # Strategy 1
print(f"Wildcard imports: {result.wildcard_imports}")    # Strategy 1

if not result.is_valid:
    print(result.to_feedback())
```

**Output**:
```
Valid: False
Errors: 1
Warnings: 0
LSP verified: 1
Wildcard imports: 0

VALIDATION ERRORS:
  [ERROR] Line 2: 'agent.update' does not accept argument 'unknown_arg'
           Suggestion: Valid args: learning_rate, discount_factor, epsilon
```

### Strategy 2: Executable Verification (Grounding)

```python
from schematic_grounder import SchematicGrounder
from llm_bridge import LLMBridge

# Create grounder with executable verification
grounder = SchematicGrounder(
    llm_bridge=LLMBridge(),
    use_llm=True,
    enable_executable_verification=True  # Strategy 2
)

# Define your implementation
def eligibility_trace(lambda_decay: float, n_states: int):
    """Compute eligibility traces."""
    trace = np.zeros(n_states)
    # ... implementation
    return trace

# Ground mathematical spec
result = grounder.ground_and_verify(
    schematic="λ ∈ [0,1], n ∈ ℕ, 0 ≤ λ ≤ 1",
    code=open('trace.py').read(),
    filename='trace.py',
    test_function=eligibility_trace,  # Strategy 2: Behavioral testing
    test_inputs=[
        {'lambda_decay': 0.9, 'n_states': 10},
        {'lambda_decay': 0.5, 'n_states': 5},
        {'lambda_decay': 0.0, 'n_states': 20},
    ]
)

# Check verification
print(f"Verification confidence: {result.verification_confidence}")
print(f"Property tests: {result.property_tests_passed}/{result.property_tests_total}")

if result.verification_confidence == 1.0:
    print("✓ All property tests passed!")
    for mapping in result.mappings:
        print(f"  {mapping.math_symbol} → {mapping.code_symbol}")
else:
    print("✗ Some property tests failed")
```

**Output**:
```
Verification confidence: 1.0
Property tests: 3/3

✓ All property tests passed!
  λ → lambda_decay
  n → n_states
```

### Strategy 3: PID-Controlled Suggestions

```python
from suggestion_engine import AdaptiveSuggestionEngine, SuggestionMode

# Create PID-controlled engine
engine = AdaptiveSuggestionEngine(
    auto_threshold=0.8,      # Initial AUTO threshold
    passive_threshold=0.3,   # PASSIVE threshold
    target_acceptance=0.7,   # Target 70% acceptance
    use_pid=True             # Strategy 3: Enable PID
)

# Generate suggestions
coding_context = ux.get_coding_context()
suggestions = engine.generate_suggestions(coding_context)

for suggestion in suggestions:
    if suggestion.mode == SuggestionMode.AUTO:
        print(f"⚡ AUTO: {suggestion.action}")
        # Execute automatically

    elif suggestion.mode == SuggestionMode.PASSIVE:
        print(f"👻 HINT: {suggestion.action}")
        # Show as ghost text

    elif suggestion.mode == SuggestionMode.SILENT:
        # Don't show (confidence too low)
        pass

# User accepts/rejects
user_accepted = True  # User clicked "accept"
engine.record_feedback(suggestions[0], accepted=user_accepted)

# PID adapts threshold
print(f"New threshold: {engine.auto_threshold:.2f}")
```

**PID Behavior**:
- User keeps **rejecting** → threshold increases (0.80 → 0.85 → 0.90)
- User keeps **accepting** → threshold decreases (0.80 → 0.75 → 0.70)
- Smooth adaptation, no oscillation

### Strategy 4: Dual-Brain Synchronization

```python
from intrinsic_motivation import IntrinsicMotivation, DualBrainCoordinator

# Initialize dual-brain system
coordinator = DualBrainCoordinator(
    belief_store=belief_store,
    bayesian_engine=ux.bayesian_engine,
    alpha=0.3,  # Entropy penalty weight
    entropy_threshold=0.5
)

# RL agent takes action
action = "add_epsilon_greedy_exploration"
external_feedback = 1.0  # User said "yes, do that"

# Compute intrinsic reward
reward_components = coordinator.compute_coordinated_reward(
    action=action,
    external_feedback=external_feedback
)

print(f"External reward: {reward_components.external_reward}")
print(f"Entropy penalty: {reward_components.entropy_penalty}")
print(f"Total reward: {reward_components.total_reward}")
print(f"Bayesian entropy: {reward_components.bayesian_entropy:.3f}")

# Update Q-values
rl_agent.update_q(action, reward_components.total_reward)
```

**Output**:
```
External reward: 1.0
Entropy penalty: -0.12  (high uncertainty about this action)
Total reward: 0.88
Bayesian entropy: 0.642
```

**What's happening?**:
- High Bayesian entropy (0.642) → system uncertain about this action
- Entropy penalty (0.12) reduces reward → RL agent less likely to repeat
- System synchronizes: "User likes it, but I'm uncertain → be cautious"

### Strategy 5: Force Override

```python
from correction_handler import CorrectionHandler

handler = CorrectionHandler(belief_store)

# User says: "force use numpy.random.seed anyway"
user_correction = "force use numpy.random.seed anyway, I need reproducibility"

# Apply correction
changes = handler.apply_correction(user_correction)

print(changes)
# Output: ['[FORCE OVERRIDE] user rejects function:numpy.random.seed:deprecated']

# Check if belief has force override
for belief in belief_store.query(subject="function:numpy.random.seed"):
    if belief.is_force_override():
        print(f"Force override age: {belief.get_force_age_hours():.1f} hours")
        print(f"Timestamp: {belief.metadata['force_timestamp']}")
```

**Force detection patterns**:
- `"force use X"`
- `"ignore the error"`
- `"override the warning"`
- `"use X anyway"`

### Strategy 6: Proto-Symbol Graduation

```python
from heartbeat import Heartbeat, HeartbeatConfig
from proto_language import ProtoLanguageManager

# Initialize proto-symbol manager
proto_manager = ProtoLanguageManager(belief_store)

# Add a proto-symbol (low priority: 10)
proto_manager.add_proto_symbol(
    symbol="user_prefers_numpy_over_tf",
    description="User consistently chooses NumPy over TensorFlow",
    evidence=["Rejected TF 3 times", "Used NumPy 5 times"]
)

# Initialize heartbeat with graduation config
heartbeat = Heartbeat(
    belief_store=belief_store,
    proto_manager=proto_manager,
    config=HeartbeatConfig(
        proto_graduation_min_reinforcements=5,  # Need 5 reinforcements
        proto_graduation_min_age_days=7         # Need 7 days old
    )
)

# Run heartbeat (happens automatically every 60s)
heartbeat.tick()

# Check graduations
for event in heartbeat.get_recent_events():
    if event.event_type == "PROTO_GRADUATED":
        print(f"✓ Graduated: {event.data['symbol']}")
        print(f"  Age: {event.data['age_days']:.1f} days")
        print(f"  Reinforcements: {event.data['reinforcement_count']}")
        print(f"  Priority: 10 → 80")
```

**Graduation criteria**:
1. `reinforcement_count >= 5` (pattern reinforced 5+ times)
2. `age >= 7 days` (pattern survived 7+ days)
3. No contradictions during lifetime
4. **Result**: PROTO_SYMBOL (priority 10) → OBSERVED (priority 80)

---

## Common Workflows

### Workflow 1: Mathematical Spec → Code (Strategy 2)

```bash
# 1. Start TUI
python Mercy_tui.py

# 2. Ground your spec
You: /ground Q(s,a) ← Q(s,a) + α[r + γ max Q(s',a') - Q(s,a)], α ∈ [0,1], γ ∈ [0,1]

MERCY: ✅ Grounding Complete. Mapped 6 symbols.
Strategy 2: 5/5 property tests passed (confidence: 1.0)

Mappings:
- Q(s,a) → q_values[state][action]
- α → learning_rate (verified: 0 <= learning_rate <= 1)
- γ → discount_factor (verified: 0 <= discount_factor <= 1)
- r → reward (verified: float)
- s' → next_state (verified: int)
- a' → next_action (verified: int)
```

### Workflow 2: Fix Validation Errors (Strategy 1)

```python
# Your code with wildcard import
from utils import *

def train(learning_rate, unknown_param):
    agent.update(learning_rate=0.1)
```

**MERCY validation**:
```
[WARNING] Line 3: 'train' does not accept argument 'unknown_param'
          (dampened to WARNING due to wildcard import)
          Suggestion: Did you mean 'discount_factor'?
```

**Why WARNING not ERROR?**:
- Strategy 1 detected `from utils import *`
- Wildcard imports introduce unknown symbols
- MERCY dampens severity: ERROR → WARNING

### Workflow 3: Tune Suggestion Aggressiveness (Strategy 3)

```python
# Too many suggestions?
# Strategy 3 PID will adapt automatically based on your rejections

engine = AdaptiveSuggestionEngine(use_pid=True)

for i in range(10):
    suggestions = engine.generate_suggestions(context)

    # User keeps rejecting
    engine.record_feedback(suggestions[0], accepted=False)

    print(f"Iteration {i}: threshold = {engine.auto_threshold:.2f}")

# Output:
# Iteration 0: threshold = 0.80
# Iteration 1: threshold = 0.82
# Iteration 2: threshold = 0.84
# ...
# Iteration 9: threshold = 0.95  (very conservative now)
```

### Workflow 4: Override MERCY's Warnings (Strategy 5)

```bash
You: I want to use numpy.random.seed for reproducibility

MERCY: ⚠️ numpy.random.seed is deprecated, use numpy.random.Generator instead

You: force use numpy.random.seed anyway, I need backwards compatibility

MERCY: ⚡ FORCE OVERRIDE applied.
Strategy 5: User correction flagged with metadata['force'] = True

[Status bar now shows: ⚡FORCE: 1]
```

---

## Tips & Best Practices

### 1. **Let Strategy 3 (PID) Adapt**
- Don't manually tune thresholds
- Just accept/reject suggestions naturally
- PID will find your sweet spot in ~20 interactions

### 2. **Use Strategy 2 for Mathematical Code**
- Always `/ground` your mathematical specs
- Property tests catch implementation bugs early
- Confidence 1.0 = all tests passed

### 3. **Review Force Overrides Weekly** (Strategy 5)
- Force overrides tracked with timestamps
- System warns after 24 hours
- Review with: `/list-forces` (if implemented)

### 4. **Trust Graduated Proto-Symbols** (Strategy 6)
- Graduated symbols earned priority 80
- Required 5+ reinforcements + 7+ days survival
- These are your learned preferences

### 5. **Monitor Entropy** (Strategy 4)
- High entropy (>0.5) = system uncertain
- Low entropy (<0.2) = system confident
- Entropy penalty prevents overconfident actions

---

## Troubleshooting

### Problem: Status bar shows `CONFLICTS (10) 🔴`

**Solution**: High conflict rate means beliefs are clashing.

```bash
# Check what's conflicting
You: /conflicts

MERCY: Active conflicts:
1. CODE_ANALYSIS vs OBSERVED: function signature mismatch
2. MERCY vs USER_CORRECTION: discount_factor value
3. ...

# Resolve with force override if needed
You: /force use the OBSERVED version for #1
```

### Problem: Too many/few suggestions

**Solution**: Strategy 3 PID is adapting. Give it time.

- **Too many?** Reject them → threshold increases
- **Too few?** Accept them → threshold decreases
- Takes ~10-20 interactions to stabilize

### Problem: LSP verification not working (Strategy 1)

**Check**:
```python
# Is LSP client configured?
validator = CodeValidator(belief_store, lsp_client=None)  # ❌ No LSP
validator = CodeValidator(belief_store, lsp_client=eyes.lsp_client)  # ✓ Has LSP

# Check validation result
result = validator.validate(code, context_file="agent.py")
print(f"LSP verified: {result.functions_lsp_verified}")  # Should be > 0
```

### Problem: Property tests failing (Strategy 2)

**Debug**:
```python
result = grounder.ground_and_verify(schematic, code, test_function, test_inputs)

if result.verification_confidence < 1.0:
    print(f"Failed tests: {result.property_tests_total - result.property_tests_passed}")

    # Check which constraint failed
    for test in result.property_tests:
        if not test.passed:
            print(f"Failed: {test.test_name}")
            print(f"Constraint: {test.constraint_source}")
            print(f"Error: {test.error_message}")
```

---

## Keyboard Shortcuts (VS Code)

| Shortcut | Action |
|----------|--------|
| `Ctrl+Shift+M` | Apply MERCY suggestion |
| Hover over squiggle | See conflict details + force override status |
| Click code lens | Apply ghost hint |

---

## Summary

**MERCY V4 gives you**:
1. ✓ **Smart validation** that uses LSP fallback (Strategy 1)
2. ✓ **Executable verification** for math specs (Strategy 2)
3. ✓ **Adaptive suggestions** that learn your preferences (Strategy 3)
4. ✓ **Uncertainty-aware decisions** via entropy (Strategy 4)
5. ✓ **Explicit force overrides** when you need them (Strategy 5)
6. ✓ **Learning that graduates** to trusted knowledge (Strategy 6)

Start with the TUI, then graduate to VS Code integration when ready!

```bash
# Let's go!
python Mercy_tui.py
```
