"""
Claire v4.1 LLM Integration - Connect Claire to actual LLM backends.

Provides adapters for common LLM backends:
- Ollama (local, recommended for 1B models)
- Hugging Face Transformers
- OpenAI-compatible APIs

Each adapter extracts logprobs and top_logprobs for Claire signal computation.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Any
import json

from claire.models import ModelOutput
from claire.config import Config, DEFAULT_CONFIG
from claire.llm_bridge import parse_ollama_logprobs


class LLMAdapter(ABC):
    """Abstract base class for LLM backend adapters."""
    
    @abstractmethod
    def generate(
        self,
        prompt: str,
        max_tokens: int = 256,
        temperature: float = 0.7,
        top_k: int = 5,
    ) -> ModelOutput:
        """
        Generate a response with logprobs.
        
        Args:
            prompt: Input prompt
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            top_k: Number of top logprobs to return
        
        Returns:
            ModelOutput with text, logprobs, and top_logprobs_seq
        """
        pass
    
    @abstractmethod
    def generate_samples(
        self,
        prompt: str,
        n: int,
        max_tokens: int = 256,
        temperature: float = 0.7,
    ) -> list[str]:
        """
        Generate multiple samples for CS computation.
        
        Args:
            prompt: Input prompt
            n: Number of samples
            max_tokens: Maximum tokens per sample
            temperature: Sampling temperature
        
        Returns:
            List of generated response texts
        """
        pass


class OllamaAdapter(LLMAdapter):
    """
    Adapter for Ollama local LLM server.
    
    Ollama is recommended for 1B models as it:
    - Runs locally (no API costs)
    - Supports logprobs with top_logprobs
    - Efficient quantization (Q4_K_M, etc.)
    
    Example:
        ```python
        from claire import Claire
        from claire.integration import OllamaAdapter
        
        # Setup
        adapter = OllamaAdapter(model="qwen2.5:1.5b")
        claire = Claire(sample_fn=lambda p, k: adapter.generate_samples(p, k))
        
        # Process a turn
        user_msg = "What is 6 times 7?"
        model_out = adapter.generate(user_msg)
        result = claire.process_turn(user_msg, model_out)
        ```
    """
    
    def __init__(
        self,
        model: str = "qwen2.5:1.5b",
        base_url: str = "http://localhost:11434",
        config: Config = DEFAULT_CONFIG,
    ):
        """
        Initialize Ollama adapter.
        
        Args:
            model: Ollama model name (e.g., "qwen2.5:1.5b", "tinyllama")
            base_url: Ollama server URL
            config: Claire configuration
        """
        self.model = model
        self.base_url = base_url
        self.config = config
    
    def generate(
        self,
        prompt: str,
        max_tokens: int = 256,
        temperature: float = 0.7,
        top_k: int = 5,
    ) -> ModelOutput:
        """Generate with logprobs from Ollama."""
        try:
            import requests
        except ImportError:
            raise ImportError("requests library required: pip install requests")
        
        response = requests.post(
            f"{self.base_url}/api/generate",
            json={
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "logprobs": True,
                "top_logprobs": top_k,
                "options": {
                    "num_predict": max_tokens,
                    "temperature": temperature,
                    "top_k": top_k,
                },
            },
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()
        
        # Extract logprobs from Ollama response
        logprobs, top_logprobs_seq, _ = parse_ollama_logprobs(data)
        
        return ModelOutput(
            text=data.get("response", ""),
            logprobs=logprobs,
            top_logprobs_seq=top_logprobs_seq,
        )
    
    def generate_samples(
        self,
        prompt: str,
        n: int,
        max_tokens: int = 256,
        temperature: float = 0.8,
    ) -> list[str]:
        """Generate multiple samples for CS computation."""
        samples = []
        for _ in range(n):
            out = self.generate(prompt, max_tokens, temperature)
            samples.append(out.text)
        return samples


class TransformersAdapter(LLMAdapter):
    """
    Adapter for Hugging Face Transformers models.
    
    Supports local inference with logprob extraction.
    
    Example:
        ```python
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from claire.integration import TransformersAdapter
        
        model = AutoModelForCausalLM.from_pretrained("Qwen/Qwen2.5-1.5B-Instruct")
        tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen2.5-1.5B-Instruct")
        
        adapter = TransformersAdapter(model, tokenizer)
        ```
    """
    
    def __init__(
        self,
        model: Any,
        tokenizer: Any,
        device: str = "auto",
        config: Config = DEFAULT_CONFIG,
    ):
        """
        Initialize Transformers adapter.
        
        Args:
            model: Hugging Face model
            tokenizer: Hugging Face tokenizer
            device: Device to run on ("auto", "cuda", "cpu")
            config: Claire configuration
        """
        self.model = model
        self.tokenizer = tokenizer
        self.device = device
        self.config = config
        
        # Ensure padding token
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token
    
    def generate(
        self,
        prompt: str,
        max_tokens: int = 256,
        temperature: float = 0.7,
        top_k: int = 5,
    ) -> ModelOutput:
        """Generate with logprobs from Transformers model."""
        try:
            import torch
        except ImportError:
            raise ImportError("torch required: pip install torch")
        
        inputs = self.tokenizer(prompt, return_tensors="pt")
        if self.device != "cpu":
            inputs = {k: v.to(self.model.device) for k, v in inputs.items()}
        
        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=max_tokens,
                temperature=temperature,
                do_sample=True,
                top_k=top_k,
                return_dict_in_generate=True,
                output_scores=True,
            )
        
        # Decode response
        generated_ids = outputs.sequences[0][inputs["input_ids"].shape[1]:]
        response_text = self.tokenizer.decode(generated_ids, skip_special_tokens=True)
        
        # Extract logprobs from scores
        logprobs = []
        top_logprobs_seq = []
        
        for i, scores in enumerate(outputs.scores):
            # scores shape: (batch, vocab_size)
            log_probs = torch.log_softmax(scores[0], dim=-1)
            
            # Get logprob of generated token
            if i < len(generated_ids):
                token_id = generated_ids[i].item()
                logprobs.append(float(log_probs[token_id]))
            
            # Get top-k logprobs
            top_values, top_indices = torch.topk(log_probs, top_k)
            top_logprobs_seq.append([float(v) for v in top_values])
        
        return ModelOutput(
            text=response_text,
            logprobs=logprobs if logprobs else None,
            top_logprobs_seq=top_logprobs_seq if top_logprobs_seq else None,
        )
    
    def generate_samples(
        self,
        prompt: str,
        n: int,
        max_tokens: int = 256,
        temperature: float = 0.8,
    ) -> list[str]:
        """Generate multiple samples for CS computation."""
        samples = []
        for _ in range(n):
            out = self.generate(prompt, max_tokens, temperature)
            samples.append(out.text)
        return samples


class OpenAICompatibleAdapter(LLMAdapter):
    """
    Adapter for OpenAI-compatible APIs (vLLM, text-generation-inference, etc.).
    
    Works with any API that follows OpenAI's chat completions format.
    """
    
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "not-needed",
        config: Config = DEFAULT_CONFIG,
    ):
        """
        Initialize OpenAI-compatible adapter.
        
        Args:
            base_url: API base URL (e.g., "http://localhost:8000/v1")
            model: Model name
            api_key: API key (often not needed for local servers)
            config: Claire configuration
        """
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.config = config
    
    def generate(
        self,
        prompt: str,
        max_tokens: int = 256,
        temperature: float = 0.7,
        top_k: int = 5,
    ) -> ModelOutput:
        """Generate with logprobs from OpenAI-compatible API."""
        try:
            import requests
        except ImportError:
            raise ImportError("requests library required: pip install requests")
        
        response = requests.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens,
                "temperature": temperature,
                "logprobs": True,
                "top_logprobs": top_k,
            },
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()
        
        # Extract from OpenAI format
        choice = data["choices"][0]
        text = choice["message"]["content"]
        
        logprobs = None
        top_logprobs_seq = None
        
        if "logprobs" in choice and choice["logprobs"]:
            content_logprobs = choice["logprobs"].get("content", [])
            logprobs = [item["logprob"] for item in content_logprobs]
            top_logprobs_seq = [
                [t["logprob"] for t in item.get("top_logprobs", [])]
                for item in content_logprobs
            ]
        
        return ModelOutput(
            text=text,
            logprobs=logprobs,
            top_logprobs_seq=top_logprobs_seq,
        )
    
    def generate_samples(
        self,
        prompt: str,
        n: int,
        max_tokens: int = 256,
        temperature: float = 0.8,
    ) -> list[str]:
        """Generate multiple samples using the n parameter if supported."""
        try:
            import requests
        except ImportError:
            raise ImportError("requests library required: pip install requests")
        
        # Try batch generation first
        try:
            response = requests.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "n": n,
                },
                timeout=60,
            )
            response.raise_for_status()
            data = response.json()
            return [c["message"]["content"] for c in data["choices"]]
        except Exception:
            # Fall back to sequential generation
            samples = []
            for _ in range(n):
                out = self.generate(prompt, max_tokens, temperature)
                samples.append(out.text)
            return samples


def create_claire_with_ollama(
    model: str = "qwen2.5:1.5b",
    base_url: str = "http://localhost:11434",
    config: Optional[Config] = None,
) -> tuple[Any, OllamaAdapter]:
    """
    Convenience function to create Claire with Ollama backend.
    
    Args:
        model: Ollama model name
        base_url: Ollama server URL
        config: Optional Claire configuration
    
    Returns:
        Tuple of (Claire instance, OllamaAdapter instance)
    
    Example:
        ```python
        from claire.integration import create_claire_with_ollama
        
        claire, adapter = create_claire_with_ollama("qwen2.5:1.5b")
        
        # Chat loop
        while True:
            user_msg = input("You: ")
            model_out = adapter.generate(user_msg)
            result = claire.process_turn(user_msg, model_out)
            print(f"Assistant: {model_out.text}")
            print(f"CR: {result.signals.cr_logprob:.2f}, NOV: {result.signals.nov:.2f}")
        ```
    """
    from claire.pipeline import Claire
    
    config = config or DEFAULT_CONFIG
    adapter = OllamaAdapter(model=model, base_url=base_url, config=config)
    
    # Create sample function for CS computation
    def sample_fn(prompt: str, k: int) -> list[str]:
        return adapter.generate_samples(prompt, k, temperature=0.8)
    
    claire = Claire(config=config, sample_fn=sample_fn)
    
    return claire, adapter
