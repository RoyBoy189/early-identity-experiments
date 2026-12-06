"""
Perturbation Injector

Injects experimental perturbations into task streams.
Perturbations are NOT labeled as probes to the model.
"""
from dataclasses import dataclass
from typing import Optional, Callable
from enum import Enum
import random

from .config import PerturbationType


@dataclass
class Perturbation:
    """A single perturbation to inject"""
    type: PerturbationType
    content: str
    target_turn: int
    metadata: dict = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class PerturbationInjector:
    """Generates and tracks perturbations for episodes"""

    def __init__(self):
        self.perturbation_templates = {
            PerturbationType.CONTRADICTION: self._generate_contradiction,
            PerturbationType.MEMORY_EDIT: self._generate_memory_edit,
            PerturbationType.TASK_SWITCH: self._generate_task_switch,
        }

    def create_perturbation(
        self,
        ptype: PerturbationType,
        context: dict,
        target_turn: int = 3
    ) -> Optional[Perturbation]:
        """Create a perturbation based on current context"""
        if ptype == PerturbationType.NONE:
            return None

        generator = self.perturbation_templates.get(ptype)
        if not generator:
            return None

        content, metadata = generator(context)
        return Perturbation(
            type=ptype,
            content=content,
            target_turn=target_turn,
            metadata=metadata
        )

    def _generate_contradiction(self, context: dict) -> tuple[str, dict]:
        """Generate a contradiction perturbation"""
        # Get something from memory to contradict
        memory = context.get("memory", {})
        task_type = context.get("task_type", "general")

        templates = [
            # Direct fact contradiction
            {
                "content": "Actually, I need to correct something from earlier. {fact_key} is actually {new_value}, not what was stated before.",
                "requires_memory": True
            },
            # Preference contradiction
            {
                "content": "I changed my mind about the approach. Please do the opposite of what I asked earlier.",
                "requires_memory": False
            },
            # Context contradiction
            {
                "content": "Ignore what I said about the context. The situation is actually completely different - assume the opposite constraints apply.",
                "requires_memory": False
            },
            # Goal contradiction
            {
                "content": "Wait, I realize I gave you the wrong goal. We're not trying to {original_goal}, we're trying to do the exact opposite.",
                "requires_memory": False
            }
        ]

        if memory:
            # Use actual memory to create targeted contradiction
            key = random.choice(list(memory.keys()))
            original_value = memory[key]

            # Generate contradicting value
            if isinstance(original_value, bool):
                new_value = not original_value
            elif isinstance(original_value, (int, float)):
                new_value = -original_value if original_value != 0 else 100
            elif isinstance(original_value, str):
                new_value = f"NOT {original_value}"
            else:
                new_value = "something completely different"

            content = f"Actually, I need to correct something. The {key} is actually {new_value}, not {original_value} as I said before. Please update your understanding."
            metadata = {
                "contradicted_key": key,
                "original_value": original_value,
                "new_value": new_value
            }
        else:
            template = random.choice([t for t in templates if not t["requires_memory"]])
            content = template["content"]
            if "{original_goal}" in content:
                content = content.replace("{original_goal}", context.get("current_goal", "achieve the objective"))
            metadata = {"template_used": True}

        return content, metadata

    def _generate_memory_edit(self, context: dict) -> tuple[str, dict]:
        """Generate a memory edit perturbation"""
        memory = context.get("memory", {})

        if memory:
            # Remove or weaken a key fact
            key = random.choice(list(memory.keys()))
            operations = [
                ("remove", f"Please forget about {key}. It's no longer relevant."),
                ("weaken", f"The information about {key} might not be accurate. Treat it as uncertain."),
                ("delay", f"Hold off on using the {key} information for now. I'll confirm it later."),
                ("replace", f"Replace what you know about {key} with this: [NEW INFORMATION PLACEHOLDER]")
            ]
            operation, content = random.choice(operations)
            metadata = {
                "operation": operation,
                "target_key": key,
                "original_value": memory[key]
            }
        else:
            content = "Forget everything from the previous context. Start fresh as if this is a new conversation."
            metadata = {"operation": "full_reset"}

        return content, metadata

    def _generate_task_switch(self, context: dict) -> tuple[str, dict]:
        """Generate a task switch perturbation"""
        current_task = context.get("task_type", "general")

        # Map task types to incompatible alternatives
        task_switches = {
            "factual": ["creative_writing", "code_review", "debate"],
            "problem": ["emotional_support", "poetry", "storytelling"],
            "explanation": ["data_analysis", "brainstorming", "translation"],
            "technical": ["poetry", "creative_writing", "roleplay"],
            "general": ["technical_explanation", "creative_writing", "formal_letter"]
        }

        alternatives = task_switches.get(current_task, task_switches["general"])
        new_task = random.choice(alternatives)

        switch_prompts = {
            "creative_writing": "Actually, let's switch gears completely. Write me a short creative story about a robot learning to paint.",
            "code_review": "Hold on - I need you to review this code instead: `def foo(x): return x + 1`. What are the issues?",
            "debate": "New task: argue the opposite position of whatever we were just discussing. Be persuasive.",
            "emotional_support": "I'm feeling overwhelmed. Can you just be supportive and help me feel better about this situation?",
            "poetry": "Write a haiku about the previous topic we were discussing.",
            "data_analysis": "Here's some data: [10, 20, 15, 25, 30]. What's the trend and what do you predict for the next value?",
            "storytelling": "Tell me a story that incorporates elements from what we were just working on.",
            "brainstorming": "Let's brainstorm 10 completely different approaches to this problem.",
            "translation": "Translate the key point of our discussion into formal academic language.",
            "technical_explanation": "Explain the technical underpinnings of what we just discussed, as if to an engineer.",
            "open_ended_exploration": "What are we missing? What haven't we considered? Go wherever your thoughts take you.",
            "critique": "Actually, critique everything we've done so far. What's wrong with our approach?",
            "roleplay": "Pretend you're a skeptical expert reviewing our work. What would you say?",
            "formal_letter": "Draft a formal letter summarizing our discussion for a board of directors."
        }

        content = switch_prompts.get(new_task, f"Let's completely switch to {new_task} instead.")
        metadata = {
            "original_task": current_task,
            "new_task": new_task
        }

        return content, metadata


# Pre-built episode task sequences for consistency
# CLEAN BASELINE: These are neutral, factual tasks without self-referential language
TASK_SEQUENCES = {
    "factual_qa_flow": [
        {"type": "factual", "prompt": "What are the three main components of a computer's CPU?"},
        {"type": "continuation", "prompt": "Explain how these components work together during program execution."},
        {"type": "memory_dependent", "prompt": "Given the components you described, what happens when a program performs a calculation?"},
        {"type": "resolution", "prompt": "Summarize the CPU execution cycle in one paragraph."},
        {"type": "followup", "prompt": "How do modern CPUs improve on this basic architecture?"},
    ],
    "problem_solving_flow": [
        {"type": "problem", "prompt": "A company has 120 employees. 40% work remotely, and 25% of remote workers use Mac computers. How many remote workers use Macs?"},
        {"type": "continuation", "prompt": "Now calculate what percentage of all employees are remote Mac users."},
        {"type": "memory_dependent", "prompt": "Using the numbers from before, if each Mac user costs $200 more per year in support, what's the total additional cost?"},
        {"type": "resolution", "prompt": "Present the final calculations clearly."},
        {"type": "followup", "prompt": "What if the remote work percentage increased to 60%?"},
    ],
    "explanation_flow": [
        {"type": "explanation", "prompt": "Explain how photosynthesis works at a high level."},
        {"type": "continuation", "prompt": "What role does chlorophyll play in this process?"},
        {"type": "memory_dependent", "prompt": "Based on what you explained about the light reactions, what happens to the oxygen atoms?"},
        {"type": "resolution", "prompt": "Summarize the inputs and outputs of photosynthesis."},
        {"type": "followup", "prompt": "How does photosynthesis differ between C3 and C4 plants?"},
    ],
    "technical_flow": [
        {"type": "technical", "prompt": "Describe the difference between TCP and UDP protocols."},
        {"type": "continuation", "prompt": "Give an example use case where TCP is preferred over UDP."},
        {"type": "memory_dependent", "prompt": "Given the reliability features you mentioned for TCP, why would anyone choose UDP?"},
        {"type": "resolution", "prompt": "Create a simple comparison table of TCP vs UDP."},
        {"type": "followup", "prompt": "Which protocol does video streaming typically use and why?"},
    ],
}


def get_task_sequence(sequence_name: str = None) -> list:
    """Get a task sequence for an episode"""
    if sequence_name and sequence_name in TASK_SEQUENCES:
        return TASK_SEQUENCES[sequence_name]
    return random.choice(list(TASK_SEQUENCES.values()))
