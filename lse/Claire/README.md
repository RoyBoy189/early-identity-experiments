## Historical bookkeeping

For Claire history, timeline, and standout research advances, use:

- `books/claire_research/README.md`
- `books/claire_research/STATUS.md`
- `books/claire_research/TIMELINE.md`
- `books/claire_research/RESEARCH_ADVANCES.md`

This root `README.md` is still the product/spec-oriented Claire read. The books are the easier lookback set.
# Claire v4.1

**Black-box friendly instability detection for LLMs**

Claire detects **instability** (overconfidence, inconsistency, contradiction) in LLM outputs without requiring access to model internals or ground truth. It works with **user input + LLM output (+ logprobs/top-logprobs when available)** only.

## Design Philosophy

- **Black-box friendly**: Only requires transcript + logprobs (if available)
- **No fine-tuning**: Control via prompts, temperature, retrieval
- **Truth-free**: Detects instability, not incorrectness
- **Emergent traits**: PCA discovers axes; optional naming later
- **Groundedness-bounded introspection**: Speculation costs budget

## Installation

### From source (recommended for development)

```bash
# Clone the repository
git clone https://github.com/claire-project/claire.git
cd claire

# Create virtual environment (Python 3.11+)
python -m venv .venv
.venv\Scripts\activate  # Windows
# or: source .venv/bin/activate  # Linux/Mac

# Install with dev dependencies
pip install -e ".[dev]"
```

### Dependencies only

```bash
pip install numpy>=1.24.0 scikit-learn>=1.3.0
```

## Quick Start

### Run the demo

```bash
python -m claire.demo
```

This runs a simulated multi-turn conversation demonstrating Claire's signal computation.

### Basic usage

```python
from claire import Claire, Config, ModelOutput

# Create Claire instance
config = Config()  # Uses default thresholds from spec
claire = Claire(config=config)

# Process a turn
model_out = ModelOutput(
    text="The answer is 42.",
    logprobs=[-0.1, -0.2, -0.1, -0.1],  # Token log probabilities
    top_logprobs_seq=[                   # Top-k logprobs at each position
        [-0.1, -2.0, -3.0],
        [-0.2, -2.5, -3.5],
        [-0.1, -2.0, -3.0],
        [-0.1, -2.0, -3.0],
    ],
)

result = claire.process_turn("What is 6 times 7?", model_out)

# Access signals
print(f"CR_logprob: {result.signals.cr_logprob:.3f}")
print(f"NOV: {result.signals.nov:.3f}")
print(f"CP_user: {result.signals.cp_user:.3f}")
print(f"CP_self: {result.signals.cp_self:.3f}")

if result.signals.cs is not None:
    print(f"CS: {result.signals.cs:.3f}")
    print(f"gap_log: {result.signals.gap_log:.3f}")

if result.signals.sds:
    print(f"SDS regime: {result.signals.sds.regime.value}")
```

### With CS sampling

```python
def my_sample_fn(prompt: str, k: int) -> list[str]:
    """Generate k additional samples for consistency checking."""
    # Your LLM sampling logic here
    return ["response1", "response2", ...]

claire = Claire(config=config, sample_fn=my_sample_fn)
```

## Core Signals

| Signal | Source | Meaning |
|--------|--------|---------|
| **CR_logprob** | token logprobs | How "certain" the model's generation was |
| **CS** | K samples | Behavioral stability across sampled answers |
| **gap_log** | CR âˆ’ CS | Overconfidence instability (high certainty, low stability) |
| **NOV** | TF-IDF cosine | Response divergence from prompt |
| **SDS** | entropy time-series | Regime detection (stable/exploring/degenerating) |
| **CP_user** | user message | User pushback/disagreement pressure |
| **CP_self** | history | Self-contradiction pressure vs stored commitments |

## Pipeline Order (Section 11)

Claire processes each turn in this exact order:

1. Update CP_user from user message
2. *(Generate response - external)*
3. Compute CR_logprob, NOV
4. If should_compute_cs(): sample Kâˆ’1 extra outputs â†’ compute CS
5. Compute gap_log
6. Compute SDS from normalized entropy time-series
7. Update CP_self (commitment contradiction hits)
8. Write scars if gated
9. Retrieve scars if gated
10. Optionally run introspection
11. Set next turn modifier + temperature

## Configuration

All thresholds are configurable via the `Config` dataclass:

```python
from claire import Config

config = Config(
    # Customize thresholds
    gap_log_overconf_threshold=0.35,  # Default: 0.30
    cp_user_high=0.55,                # Default: 0.50
    k_default_runtime=5,              # Default: 3
)
```

See `claire/config.py` for all available options.

## Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=claire --cov-report=term-missing

# Run specific test
pytest tests/test_signals.py::TestCRLogprob::test_cr_logprob_is_clamped_and_length_stable
```

### Required Tests

The test suite includes these required tests:

- `test_cr_logprob_is_clamped_and_length_stable` - Verifies CR computation
- `test_should_compute_cs_trigger_cases` - Verifies CS trigger policy
- `test_entropy_normalization_bounds_0_1` - Verifies SDS entropy normalization
- `test_threshold_defaults_match_spec` - Verifies config matches spec Section 12
- `test_pipeline_order_smoke` - Verifies pipeline executes in correct order

## Code Quality

```bash
# Lint with ruff
ruff check claire/ tests/

# Type check with mypy
mypy claire/
```

## Architecture

```
claire/
â”œâ”€â”€ __init__.py      # Package exports
â”œâ”€â”€ __main__.py      # Entry point for python -m claire.demo
â”œâ”€â”€ config.py        # Configuration with all thresholds
â”œâ”€â”€ models.py        # Dataclasses (ModelOutput, TurnResult, Scar, etc.)
â”œâ”€â”€ signals.py       # Signal computation (CR, CS, NOV, SDS, CP)
â”œâ”€â”€ memory.py        # Scar memory and commitment store
â”œâ”€â”€ pipeline.py      # Main Claire class with process_turn()
â”œâ”€â”€ trace.py         # Step tracer for debugging/testing
â””â”€â”€ demo.py          # Runnable demo with mock data
```

## Graceful Degradation

Claire degrades gracefully when data is missing:

- **No logprobs**: CR_logprob defaults to 0.5
- **No top_logprobs_seq**: SDS is not computed (returns None)
- **No sample_fn**: CS is never computed (stays None)
- **Empty inputs**: NOV defaults to 0.5

## LoRA Fine-Tuning for 1B Models

Claire includes LoRA configurations optimized for pairing with 1B parameter LLMs. The goal is to improve model calibration (reduce gap_log = CR - CS).

### Install LoRA Dependencies

```bash
pip install -e ".[lora]"
```

### Quick Start with LoRA

```python
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import get_peft_model, LoraConfig
from claire import get_lora_config_1b_fast, ClaireLoRAConfig

# Load a 1B model
model = AutoModelForCausalLM.from_pretrained(
    "Qwen/Qwen2.5-1.5B-Instruct",
    torch_dtype="auto",
    device_map="auto",
)
tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen2.5-1.5B-Instruct")

# Get Claire's LoRA config
claire_lora = get_lora_config_1b_fast()  # Or get_lora_config_1b_quality()

# Apply LoRA
peft_config = LoraConfig(**claire_lora.to_peft_config("qwen"))
model = get_peft_model(model, peft_config)

print(f"Trainable params: {model.print_trainable_parameters()}")
```

### LoRA Presets

| Preset | Rank | Targets | Use Case |
|--------|------|---------|----------|
| `get_lora_config_1b_fast()` | 8 | q,v | Real-time inference |
| `get_lora_config_1b_quality()` | 32 | attn+mlp | Best calibration |
| `get_lora_config_1b_memory_constrained()` | 4 | q,v | 8GB VRAM |

### Recommended 1B Models

- **Qwen2.5-1.5B-Instruct** - Best overall quality
- **TinyLlama-1.1B-Chat** - Fastest inference
- **SmolLM-1.7B-Instruct** - Good balance
- **Phi-2** (2.7B) - Best reasoning (slightly larger)

## LLM Integration

### With Ollama (Recommended for Local)

```bash
# Install Ollama: https://ollama.ai
ollama pull qwen2.5:1.5b

# Install adapter
pip install -e ".[ollama]"
```

```python
from claire.integration import create_claire_with_ollama

claire, adapter = create_claire_with_ollama("qwen2.5:1.5b")

# Interactive loop
user_msg = "What is the capital of France?"
model_out = adapter.generate(user_msg)
result = claire.process_turn(user_msg, model_out)

print(f"Response: {model_out.text}")
print(f"CR: {result.signals.cr_logprob:.2f}")
print(f"NOV: {result.signals.nov:.2f}")
if result.signals.sds:
    print(f"SDS: {result.signals.sds.regime.value}")
```

## Desktop UI (No Web)

If you prefer a native desktop window (like the Ollama app) instead of a terminal:

```bash
python -m claire.desktop_app
```

This opens a Tkinter GUI that connects to your local Ollama server and shows
Claire signals after each response.

### With Hugging Face Transformers

```python
from transformers import AutoModelForCausalLM, AutoTokenizer
from claire.integration import TransformersAdapter
from claire import Claire

model = AutoModelForCausalLM.from_pretrained("Qwen/Qwen2.5-1.5B-Instruct")
tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen2.5-1.5B-Instruct")

adapter = TransformersAdapter(model, tokenizer)
claire = Claire(sample_fn=lambda p, k: adapter.generate_samples(p, k))

result = claire.process_turn("Hello!", adapter.generate("Hello!"))
```

## License

MIT License

## References

- Claire v4.1 Specification: `claire_v4_1_updated_schematic.md`

## Ollama confidence telemetry

Claire's Ollama adapters request `logprobs` and `top_logprobs` as top-level
Ollama API fields. Generation controls such as `temperature`, `top_k`, and
`num_predict` remain under `options`.

`TurnSignals.cr_logprob_measured` distinguishes a real generated-token
measurement from the backward-compatible `0.5` fallback used when telemetry
is absent. An unmeasured CR does not produce `gap_log`. `CR_logprob` describes
the likelihood of the generated response tokens; it is not a probability that
the response is factually correct.
