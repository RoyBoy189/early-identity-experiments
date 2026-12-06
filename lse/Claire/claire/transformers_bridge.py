"""
Claire v4.1 Transformers Bridge - Local inference with guaranteed logprobs.

This backend runs a HuggingFace model locally with full logprobs extraction.
No external server needed - just Python + GPU/CPU.

Recommended models (1-2B params):
- Qwen/Qwen2.5-1.5B-Instruct (best quality)
- TinyLlama/TinyLlama-1.1B-Chat-v1.0 (fastest)
- microsoft/phi-2 (good reasoning, 2.7B)

Usage:
    from claire.transformers_bridge import create_transformers_bridge
    
    bridge = create_transformers_bridge()  # Downloads model on first run
    response = bridge.chat("Hello!")
    print(response.logprobs)  # Always available!
"""

import logging
from dataclasses import dataclass
from typing import Optional, Any, List
import os

from claire.models import ModelOutput
from claire.config import DEFAULT_CONFIG

logger = logging.getLogger(__name__)


@dataclass
class TransformersConfig:
    """Configuration for Transformers backend."""
    
    # Model settings
    # Uncensored Llama 3.2 1B (abliterated version, no safety filters)
    model_name: str = "huihui-ai/Llama-3.2-1B-Instruct-abliterated"
    
    # Device settings
    device: str = "auto"  # "auto", "cuda", "cpu"
    torch_dtype: str = "auto"  # "auto", "float16", "bfloat16", "float32"
    
    # Quantization (for low VRAM)
    load_in_4bit: bool = False
    load_in_8bit: bool = False
    
    # Generation settings
    temperature: float = 0.7
    top_p: float = 0.95
    top_k: int = 50
    max_new_tokens: int = 512
    
    # Logprobs
    top_logprobs: int = 5
    
    # Cache
    cache_dir: Optional[str] = None  # Where to store downloaded models


@dataclass
class TransformersResponse:
    """Response from Transformers bridge."""
    text: str
    logprobs: List[float]
    top_logprobs_seq: List[List[float]]
    tokens: List[str]
    
    # Metadata
    model_name: str
    device: str
    generation_time_ms: float = 0.0
    
    def to_model_output(self) -> ModelOutput:
        """Convert to Claire's ModelOutput format."""
        return ModelOutput(
            text=self.text,
            logprobs=self.logprobs,
            top_logprobs_seq=self.top_logprobs_seq,
        )


class TransformersBridge:
    """
    Bridge to HuggingFace Transformers for local inference with logprobs.
    
    This guarantees logprobs are always available, unlike Ollama.
    """
    
    def __init__(self, config: Optional[TransformersConfig] = None):
        """
        Initialize the bridge.
        
        Args:
            config: Configuration. Uses defaults if not provided.
        """
        self.config = config or TransformersConfig()
        self._model = None
        self._tokenizer = None
        self._device = None
        self._loaded = False
        self._history: List[dict] = []
    
    def _ensure_loaded(self) -> None:
        """Load model and tokenizer if not already loaded."""
        if self._loaded:
            return
        
        print(f"Loading model: {self.config.model_name}")
        print("This may take a minute on first run (downloading ~3GB)...")
        
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
        except ImportError:
            raise ImportError(
                "Transformers backend requires additional packages. Install with:\n"
                "pip install torch transformers accelerate\n"
                "For 4-bit quantization: pip install bitsandbytes"
            )
        
        # Determine device
        if self.config.device == "auto":
            if torch.cuda.is_available():
                self._device = "cuda"
            elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                self._device = "mps"
            else:
                self._device = "cpu"
        else:
            self._device = self.config.device
        
        print(f"Using device: {self._device}")
        
        # Determine dtype
        if self.config.torch_dtype == "auto":
            if self._device == "cuda":
                dtype = torch.float16
            else:
                dtype = torch.float32
        else:
            dtype_map = {
                "float16": torch.float16,
                "bfloat16": torch.bfloat16,
                "float32": torch.float32,
            }
            dtype = dtype_map.get(self.config.torch_dtype, torch.float32)
        
        # Quantization config
        quantization_config = None
        if self.config.load_in_4bit or self.config.load_in_8bit:
            try:
                quantization_config = BitsAndBytesConfig(
                    load_in_4bit=self.config.load_in_4bit,
                    load_in_8bit=self.config.load_in_8bit,
                    bnb_4bit_compute_dtype=dtype,
                )
            except Exception as e:
                logger.warning(f"Quantization not available: {e}")
        
        # Load tokenizer
        self._tokenizer = AutoTokenizer.from_pretrained(
            self.config.model_name,
            cache_dir=self.config.cache_dir,
            trust_remote_code=True,
        )
        
        if self._tokenizer.pad_token is None:
            self._tokenizer.pad_token = self._tokenizer.eos_token
        
        # Load model
        load_kwargs = {
            "cache_dir": self.config.cache_dir,
            "trust_remote_code": True,
            "torch_dtype": dtype,
        }
        
        if quantization_config:
            load_kwargs["quantization_config"] = quantization_config
            load_kwargs["device_map"] = "auto"
        elif self._device != "cpu":
            load_kwargs["device_map"] = "auto"
        
        self._model = AutoModelForCausalLM.from_pretrained(
            self.config.model_name,
            **load_kwargs,
        )
        
        if self._device == "cpu" and not quantization_config:
            self._model = self._model.to(self._device)
        
        self._model.eval()
        self._loaded = True
        print(f"✅ Model loaded on {self._device}")
    
    def chat(
        self,
        message: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        include_history: bool = False,
    ) -> TransformersResponse:
        """
        Send a chat message and get response with logprobs.
        
        Args:
            message: User message
            system_prompt: Optional system prompt
            temperature: Override default temperature
            max_tokens: Override default max tokens
            include_history: Include conversation history
        
        Returns:
            TransformersResponse with text, logprobs, and metadata
        """
        import time
        import torch
        
        self._ensure_loaded()
        
        # Build messages for chat template
        messages = []
        
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        
        if include_history:
            messages.extend(self._history)
        
        messages.append({"role": "user", "content": message})
        
        # Apply chat template
        try:
            prompt = self._tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )
        except Exception:
            # Fallback for models without chat template
            prompt = f"User: {message}\nAssistant:"
        
        # Tokenize
        inputs = self._tokenizer(prompt, return_tensors="pt")
        inputs = {k: v.to(self._model.device) for k, v in inputs.items()}
        input_length = inputs["input_ids"].shape[1]
        
        # Generate
        temp = temperature or self.config.temperature
        max_new = max_tokens or self.config.max_new_tokens
        
        start_time = time.time()
        
        with torch.no_grad():
            outputs = self._model.generate(
                **inputs,
                max_new_tokens=max_new,
                temperature=temp if temp > 0 else 1.0,
                top_p=self.config.top_p,
                top_k=self.config.top_k,
                do_sample=temp > 0,
                return_dict_in_generate=True,
                output_scores=True,
                pad_token_id=self._tokenizer.pad_token_id,
            )
        
        generation_time = (time.time() - start_time) * 1000
        
        # Extract generated tokens (excluding prompt)
        generated_ids = outputs.sequences[0][input_length:]
        response_text = self._tokenizer.decode(generated_ids, skip_special_tokens=True)
        
        # Extract logprobs and top_logprobs
        logprobs = []
        top_logprobs_seq = []
        tokens = []
        
        for i, scores in enumerate(outputs.scores):
            if i >= len(generated_ids):
                break
            
            # scores shape: (1, vocab_size)
            log_probs = torch.log_softmax(scores[0], dim=-1)
            
            # Logprob of generated token
            token_id = generated_ids[i].item()
            logprobs.append(float(log_probs[token_id].cpu()))
            tokens.append(self._tokenizer.decode([token_id]))
            
            # Top-k logprobs
            top_values, _ = torch.topk(log_probs, self.config.top_logprobs)
            top_logprobs_seq.append([float(v.cpu()) for v in top_values])
        
        # Update history
        self._history.append({"role": "user", "content": message})
        self._history.append({"role": "assistant", "content": response_text})
        
        return TransformersResponse(
            text=response_text,
            logprobs=logprobs,
            top_logprobs_seq=top_logprobs_seq,
            tokens=tokens,
            model_name=self.config.model_name,
            device=str(self._device),
            generation_time_ms=generation_time,
        )
    
    def sample(
        self,
        prompt: str,
        n: int,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> List[str]:
        """
        Generate n samples for CS computation.
        
        Args:
            prompt: Input prompt
            n: Number of samples
            temperature: Override temperature (higher = more diverse)
            max_tokens: Override max tokens
        
        Returns:
            List of response texts
        """
        temp = temperature or self.config.temperature + 0.1
        samples = []
        
        for _ in range(n):
            response = self.chat(
                prompt,
                temperature=temp,
                max_tokens=max_tokens or 256,
                include_history=False,
            )
            samples.append(response.text)
            # Clear history between samples
            self._history = self._history[:-2] if len(self._history) >= 2 else []
        
        return samples
    
    def clear_history(self) -> None:
        """Clear conversation history."""
        self._history = []
    
    def unload(self) -> None:
        """Unload model to free memory."""
        if self._model is not None:
            del self._model
            self._model = None
        if self._tokenizer is not None:
            del self._tokenizer
            self._tokenizer = None
        self._loaded = False
        
        # Clear CUDA cache
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass


def create_transformers_bridge(
    model_name: str = "Qwen/Qwen2.5-1.5B-Instruct",
    device: str = "auto",
    load_in_4bit: bool = False,
    **kwargs,
) -> TransformersBridge:
    """
    Convenience function to create a Transformers bridge.
    
    Args:
        model_name: HuggingFace model name
        device: "auto", "cuda", "cpu"
        load_in_4bit: Use 4-bit quantization (saves VRAM)
        **kwargs: Additional TransformersConfig options
    
    Returns:
        Configured TransformersBridge instance
    """
    config = TransformersConfig(
        model_name=model_name,
        device=device,
        load_in_4bit=load_in_4bit,
        **kwargs,
    )
    return TransformersBridge(config)


def create_claire_with_transformers(
    model_name: str = "Qwen/Qwen2.5-1.5B-Instruct",
    device: str = "auto",
    load_in_4bit: bool = False,
    claire_config=None,
    **bridge_kwargs,
):
    """
    Create both Claire and TransformersBridge configured to work together.
    
    Args:
        model_name: HuggingFace model name
        device: "auto", "cuda", "cpu"
        load_in_4bit: Use 4-bit quantization
        claire_config: Optional Claire configuration
        **bridge_kwargs: Additional bridge configuration
    
    Returns:
        Tuple of (Claire instance, TransformersBridge instance)
    """
    from claire.pipeline import Claire
    
    bridge = create_transformers_bridge(
        model_name=model_name,
        device=device,
        load_in_4bit=load_in_4bit,
        **bridge_kwargs,
    )
    
    claire = Claire(
        config=claire_config or DEFAULT_CONFIG,
        sample_fn=bridge.sample,
    )
    
    return claire, bridge
