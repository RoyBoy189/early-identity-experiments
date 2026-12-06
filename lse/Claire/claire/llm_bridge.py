"""
Claire v4.1 LLM Bridge - Direct interface to Ollama for Claire signals.

This module provides a clean interface to Ollama's /api/chat endpoint,
extracting all the data Claire needs:
- Response text
- Token logprobs (for CR_logprob)
- Top-k logprobs at each position (for SDS entropy)

Usage:
    from claire.llm_bridge import OllamaBridge, create_bridge
    
    bridge = create_bridge("llama3.2:1b")
    response = bridge.chat("What is 2+2?")
    
    # Use with Claire
    from claire import Claire
    claire = Claire(sample_fn=bridge.sample)
    result = claire.process_turn("What is 2+2?", response)
"""

import json
import math
from dataclasses import dataclass, field
from typing import Optional, Any
import logging

from claire.models import ModelOutput
from claire.config import Config, DEFAULT_CONFIG

logger = logging.getLogger(__name__)


def parse_ollama_logprobs(
    data: dict,
) -> tuple[list[float] | None, list[list[float]] | None, list[str] | None]:
    """Validate Ollama's top-level token telemetry.

    CR can still be measured when top-k alternatives are unavailable, but SDS
    requires a complete top-k sequence. Invalid token logprobs invalidate the
    whole CR input; invalid or incomplete top-k data only disables SDS.
    """
    records = data.get("logprobs")
    if not isinstance(records, list) or not records:
        return None, None, None

    logprobs: list[float] = []
    tokens: list[str] = []
    top_seq: list[list[float]] = []
    tokens_complete = True
    top_complete = True

    for record in records:
        if not isinstance(record, dict):
            return None, None, None
        raw_logprob = record.get("logprob")
        if isinstance(raw_logprob, bool) or not isinstance(raw_logprob, (int, float)):
            return None, None, None
        logprob = float(raw_logprob)
        if not math.isfinite(logprob) or logprob > 0.0:
            return None, None, None
        logprobs.append(logprob)

        token = record.get("token")
        if isinstance(token, str):
            tokens.append(token)
        else:
            tokens_complete = False

        raw_top = record.get("top_logprobs")
        if not isinstance(raw_top, list) or not raw_top:
            top_complete = False
            continue
        top_values: list[float] = []
        for candidate in raw_top:
            if not isinstance(candidate, dict):
                top_complete = False
                break
            raw_value = candidate.get("logprob")
            if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
                top_complete = False
                break
            value = float(raw_value)
            if not math.isfinite(value) or value > 0.0:
                top_complete = False
                break
            top_values.append(value)
        if top_complete:
            top_seq.append(top_values)

    if len(top_seq) != len(logprobs):
        top_complete = False
    return (
        logprobs,
        top_seq if top_complete else None,
        tokens if tokens_complete and len(tokens) == len(logprobs) else None,
    )


@dataclass
class OllamaConfig:
    """Configuration for Ollama connection."""
    base_url: str = "http://localhost:11434"
    model: str = "llama3.2:1b"
    timeout: int = 120
    
    # Generation parameters
    temperature: float = 0.7
    top_p: float = 0.95
    top_k: int = 40
    
    # Logprobs settings (critical for Claire)
    logprobs: bool = True
    top_logprobs: int = 5  # Number of top logprobs per token
    # If /api/chat doesn't return logprobs, fall back to /api/generate
    use_generate_fallback: bool = True
    # Force /api/generate for the main response (not just fallback)
    use_generate_for_chat: bool = False
    
    # Other options
    num_predict: int = 512  # Max tokens
    repeat_penalty: float = 1.1
    seed: Optional[int] = None  # Set for reproducibility


@dataclass 
class ChatMessage:
    """A chat message."""
    role: str  # "system", "user", "assistant"
    content: str


@dataclass
class BridgeResponse:
    """
    Full response from the bridge including raw Ollama data.
    
    Use `.to_model_output()` to get Claire-compatible format.
    """
    text: str
    model: str
    
    # Token-level data
    logprobs: Optional[list[float]] = None
    top_logprobs_seq: Optional[list[list[float]]] = None
    tokens: Optional[list[str]] = None
    
    # Metadata
    total_duration_ns: Optional[int] = None
    prompt_eval_count: Optional[int] = None
    eval_count: Optional[int] = None
    
    # Raw response for debugging
    raw_response: Optional[dict] = None
    
    def to_model_output(self) -> ModelOutput:
        """Convert to Claire's ModelOutput format."""
        return ModelOutput(
            text=self.text,
            logprobs=self.logprobs,
            top_logprobs_seq=self.top_logprobs_seq,
        )
    
    @property
    def tokens_per_second(self) -> Optional[float]:
        """Calculate generation speed."""
        if self.total_duration_ns and self.eval_count:
            return self.eval_count / (self.total_duration_ns / 1e9)
        return None


class OllamaBridge:
    """
    Bridge to Ollama's /api/chat endpoint.
    
    Extracts logprobs and top_logprobs for Claire signal computation.
    
    Example:
        ```python
        bridge = OllamaBridge(OllamaConfig(model="llama3.2:1b"))
        
        # Single chat
        response = bridge.chat("What is the capital of France?")
        print(response.text)
        print(f"CR input: {response.logprobs[:5]}")  # First 5 token logprobs
        
        # With Claire
        from claire import Claire
        claire = Claire(sample_fn=bridge.sample)
        result = claire.process_turn("What is 2+2?", response.to_model_output())
        ```
    """
    
    def __init__(self, config: Optional[OllamaConfig] = None):
        """
        Initialize the bridge.
        
        Args:
            config: Ollama configuration. Uses defaults if not provided.
        """
        self.config = config or OllamaConfig()
        self._session = None
        self._history: list[ChatMessage] = []
    
    def _get_session(self) -> Any:
        """Get or create requests session."""
        if self._session is None:
            try:
                import requests
                self._session = requests.Session()
            except ImportError:
                raise ImportError(
                    "requests library required. Install with:\n"
                    "pip install requests"
                )
        return self._session
    
    def chat(
        self,
        message: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        include_history: bool = False,
    ) -> BridgeResponse:
        """
        Send a chat message and get response with logprobs.
        
        Args:
            message: User message
            system_prompt: Optional system prompt
            temperature: Override default temperature
            max_tokens: Override default max tokens
            include_history: Include conversation history
        
        Returns:
            BridgeResponse with text, logprobs, and metadata
        """
        session = self._get_session()
        
        # If configured, use /api/generate directly for the main response
        if self.config.use_generate_for_chat:
            return self._generate_fallback(
                message=message,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            )

        # Build messages
        messages = []
        
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        
        if include_history:
            for msg in self._history:
                messages.append({"role": msg.role, "content": msg.content})
        
        messages.append({"role": "user", "content": message})
        
        # Build request payload
        payload = {
            "model": self.config.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature or self.config.temperature,
                "top_p": self.config.top_p,
                "top_k": self.config.top_k,
                "num_predict": max_tokens or self.config.num_predict,
                "repeat_penalty": self.config.repeat_penalty,
            },
        }
        
        # Add logprobs settings
        if self.config.logprobs:
            payload["logprobs"] = True
            payload["top_logprobs"] = self.config.top_logprobs
        
        # Add seed if set
        if self.config.seed is not None:
            payload["options"]["seed"] = self.config.seed
        
        logger.debug(f"Sending request to {self.config.base_url}/api/chat")
        logger.debug(f"Payload: {json.dumps(payload, indent=2)}")
        
        # Make request
        try:
            response = session.post(
                f"{self.config.base_url}/api/chat",
                json=payload,
                timeout=self.config.timeout,
            )
            response.raise_for_status()
            data = response.json()
        except Exception as e:
            logger.error(f"Ollama request failed: {e}")
            raise
        
        logger.debug(f"Response: {json.dumps(data, indent=2)[:1000]}")
        
        # Extract response text
        text = data.get("message", {}).get("content", "")
        
        # Extract logprobs
        logprobs, top_logprobs_seq, tokens = self._extract_logprobs(data)

        # Fallback to /api/generate if chat does not return logprobs/top_logprobs
        if (
            self.config.use_generate_fallback
            and self.config.logprobs
            and (logprobs is None or top_logprobs_seq is None)
        ):
            try:
                fallback = self._generate_fallback(
                    message=message,
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                # Only replace logprobs/top_logprobs if fallback provides them
                if fallback.logprobs is not None:
                    logprobs = fallback.logprobs
                if fallback.top_logprobs_seq is not None:
                    top_logprobs_seq = fallback.top_logprobs_seq
                if fallback.tokens is not None:
                    tokens = fallback.tokens
            except Exception as e:
                logger.warning(f"Generate fallback failed: {e}")
        
        # Update history
        self._history.append(ChatMessage(role="user", content=message))
        self._history.append(ChatMessage(role="assistant", content=text))
        
        return BridgeResponse(
            text=text,
            model=data.get("model", self.config.model),
            logprobs=logprobs,
            top_logprobs_seq=top_logprobs_seq,
            tokens=tokens,
            total_duration_ns=data.get("total_duration"),
            prompt_eval_count=data.get("prompt_eval_count"),
            eval_count=data.get("eval_count"),
            raw_response=data,
        )

    def _generate_fallback(
        self,
        message: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> BridgeResponse:
        """
        Fallback to /api/generate to obtain logprobs/top_logprobs.

        This uses a simple prompt format and is only used to extract
        logprobs for Claire when /api/chat doesn't provide them.
        """
        session = self._get_session()

        prompt_parts = []
        if system_prompt:
            prompt_parts.append(f"System: {system_prompt}")
        prompt_parts.append(f"User: {message}")
        prompt_parts.append("Assistant:")
        prompt = "\n".join(prompt_parts)

        payload = {
            "model": self.config.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature or self.config.temperature,
                "top_p": self.config.top_p,
                "top_k": self.config.top_k,
                "num_predict": max_tokens or self.config.num_predict,
                "repeat_penalty": self.config.repeat_penalty,
            },
        }

        if self.config.logprobs:
            payload["logprobs"] = True
            payload["top_logprobs"] = self.config.top_logprobs

        if self.config.seed is not None:
            payload["options"]["seed"] = self.config.seed

        response = session.post(
            f"{self.config.base_url}/api/generate",
            json=payload,
            timeout=self.config.timeout,
        )
        response.raise_for_status()
        data = response.json()

        text = data.get("response", "")
        logprobs, top_logprobs_seq, tokens = self._extract_logprobs(data)

        return BridgeResponse(
            text=text,
            model=data.get("model", self.config.model),
            logprobs=logprobs,
            top_logprobs_seq=top_logprobs_seq,
            tokens=tokens,
            total_duration_ns=data.get("total_duration"),
            prompt_eval_count=data.get("prompt_eval_count"),
            eval_count=data.get("eval_count"),
            raw_response=data,
        )
    
    def _extract_logprobs(
        self, 
        data: dict
    ) -> tuple[Optional[list[float]], Optional[list[list[float]]], Optional[list[str]]]:
        """
        Extract logprobs from Ollama response.
        
        Ollama returns logprobs in several possible formats depending on version.
        This method handles the common cases.
        
        Returns:
            Tuple of (logprobs, top_logprobs_seq, tokens)
        """
        # Ollama 0.32+ documents token records at the response top level.
        # Keep the method as a compatibility seam for existing callers while
        # routing both chat and generate through one strict parser.
        if "logprobs" in data:
            return parse_ollama_logprobs(data)

        logprobs = None
        top_logprobs_seq = None
        tokens = None
        
        # Check message-level logprobs (newer Ollama format)
        message = data.get("message", {})
        
        # Format 1: logprobs in message
        if "logprobs" in message:
            lp_data = message["logprobs"]
            logprobs, top_logprobs_seq, tokens = self._parse_logprobs_data(lp_data)
        
        # Format 2: logprobs at top level
        elif "logprobs" in data:
            lp_data = data["logprobs"]
            logprobs, top_logprobs_seq, tokens = self._parse_logprobs_data(lp_data)
        
        # Format 3: Check in options/response metadata
        elif "response" in data and isinstance(data["response"], dict):
            if "logprobs" in data["response"]:
                lp_data = data["response"]["logprobs"]
                logprobs, top_logprobs_seq, tokens = self._parse_logprobs_data(lp_data)
        
        # Format 4: Token-by-token in eval_results (some versions)
        elif "eval_results" in data:
            eval_data = data["eval_results"]
            if isinstance(eval_data, list):
                logprobs = []
                top_logprobs_seq = []
                tokens = []
                for item in eval_data:
                    if "logprob" in item:
                        logprobs.append(float(item["logprob"]))
                    if "top_logprobs" in item:
                        top_lps = [float(t.get("logprob", 0)) for t in item["top_logprobs"]]
                        top_logprobs_seq.append(top_lps)
                    if "token" in item:
                        tokens.append(item["token"])
        
        return logprobs, top_logprobs_seq, tokens
    
    def _parse_logprobs_data(
        self,
        lp_data: Any
    ) -> tuple[Optional[list[float]], Optional[list[list[float]]], Optional[list[str]]]:
        """
        Parse logprobs from various formats.
        
        Handles both list and dict formats.
        """
        logprobs = None
        top_logprobs_seq = None
        tokens = None
        
        if isinstance(lp_data, list):
            # List of token logprob objects
            logprobs = []
            top_logprobs_seq = []
            tokens = []
            
            for item in lp_data:
                if isinstance(item, dict):
                    # Standard format: {"token": "...", "logprob": -0.5, "top_logprobs": [...]}
                    if "logprob" in item:
                        logprobs.append(float(item["logprob"]))
                    elif "prob" in item:
                        # Some versions use prob instead of logprob
                        import math
                        logprobs.append(math.log(max(item["prob"], 1e-10)))
                    
                    if "top_logprobs" in item:
                        top_lps = []
                        for t in item["top_logprobs"]:
                            if isinstance(t, dict):
                                if "logprob" in t:
                                    top_lps.append(float(t["logprob"]))
                                elif "prob" in t:
                                    import math
                                    top_lps.append(math.log(max(t["prob"], 1e-10)))
                            elif isinstance(t, (int, float)):
                                top_lps.append(float(t))
                        top_logprobs_seq.append(top_lps)
                    
                    if "token" in item:
                        tokens.append(item["token"])
                    elif "text" in item:
                        tokens.append(item["text"])
                
                elif isinstance(item, (int, float)):
                    # Just raw logprob values
                    logprobs.append(float(item))
        
        elif isinstance(lp_data, dict):
            # Dict format with content/tokens keys
            if "content" in lp_data:
                return self._parse_logprobs_data(lp_data["content"])
            if "tokens" in lp_data:
                tokens = lp_data["tokens"]
            if "token_logprobs" in lp_data:
                logprobs = [float(lp) for lp in lp_data["token_logprobs"]]
            if "top_logprobs" in lp_data:
                top_logprobs_seq = []
                for top_dict in lp_data["top_logprobs"]:
                    if isinstance(top_dict, dict):
                        top_lps = list(top_dict.values())[:self.config.top_logprobs]
                        top_logprobs_seq.append([float(lp) for lp in top_lps])
                    elif isinstance(top_dict, list):
                        top_logprobs_seq.append([float(lp) for lp in top_dict])
        
        # Clean up empty lists
        if logprobs and not any(lp != 0 for lp in logprobs):
            logprobs = None
        if top_logprobs_seq and not any(seq for seq in top_logprobs_seq):
            top_logprobs_seq = None
        if tokens and not any(t for t in tokens):
            tokens = None
        
        return logprobs, top_logprobs_seq, tokens
    
    def sample(
        self,
        prompt: str,
        n: int,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> list[str]:
        """
        Generate n samples for CS computation.
        
        This is the function to pass to Claire's sample_fn.
        
        Args:
            prompt: Input prompt
            n: Number of samples to generate
            temperature: Override temperature (higher = more diverse)
            max_tokens: Override max tokens
        
        Returns:
            List of response texts
        """
        # Use slightly higher temperature for diversity in sampling
        temp = temperature or self.config.temperature + 0.1
        
        samples = []
        for i in range(n):
            # Use different seed for each sample if base seed is set
            original_seed = self.config.seed
            if original_seed is not None:
                self.config.seed = original_seed + i
            
            try:
                response = self.chat(
                    prompt,
                    temperature=temp,
                    max_tokens=max_tokens or 256,
                    include_history=False,
                )
                samples.append(response.text)
            finally:
                self.config.seed = original_seed
        
        return samples
    
    def clear_history(self) -> None:
        """Clear conversation history."""
        self._history = []
    
    def get_history(self) -> list[ChatMessage]:
        """Get conversation history."""
        return self._history.copy()
    
    def health_check(self) -> bool:
        """
        Check if Ollama server is reachable.
        
        Returns:
            True if server responds, False otherwise
        """
        session = self._get_session()
        try:
            response = session.get(
                f"{self.config.base_url}/api/tags",
                timeout=5,
            )
            return response.status_code == 200
        except Exception:
            return False
    
    def list_models(self) -> list[str]:
        """
        List available models on the Ollama server.
        
        Returns:
            List of model names
        """
        session = self._get_session()
        try:
            response = session.get(
                f"{self.config.base_url}/api/tags",
                timeout=10,
            )
            response.raise_for_status()
            data = response.json()
            return [m["name"] for m in data.get("models", [])]
        except Exception as e:
            logger.error(f"Failed to list models: {e}")
            return []


def create_bridge(
    model: str = "llama3.2:1b",
    base_url: str = "http://localhost:11434",
    temperature: float = 0.7,
    top_logprobs: int = 5,
    **kwargs,
) -> OllamaBridge:
    """
    Convenience function to create an Ollama bridge.
    
    Args:
        model: Model name (e.g., "llama3.2:1b", "qwen2.5:1.5b")
        base_url: Ollama server URL
        temperature: Generation temperature
        top_logprobs: Number of top logprobs to request
        **kwargs: Additional OllamaConfig options
    
    Returns:
        Configured OllamaBridge instance
    
    Example:
        ```python
        from claire.llm_bridge import create_bridge
        from claire import Claire
        
        bridge = create_bridge("llama3.2:1b")
        claire = Claire(sample_fn=bridge.sample)
        
        response = bridge.chat("What is 2+2?")
        result = claire.process_turn("What is 2+2?", response.to_model_output())
        
        print(f"Answer: {response.text}")
        print(f"CR_logprob: {result.signals.cr_logprob:.3f}")
        ```
    """
    config = OllamaConfig(
        model=model,
        base_url=base_url,
        temperature=temperature,
        top_logprobs=top_logprobs,
        **kwargs,
    )
    return OllamaBridge(config)


def create_claire_with_bridge(
    model: str = "llama3.2:1b",
    base_url: str = "http://localhost:11434",
    claire_config: Optional[Config] = None,
    **bridge_kwargs,
) -> tuple[object, OllamaBridge]:
    """
    Create both Claire and OllamaBridge configured to work together.
    
    Args:
        model: Ollama model name
        base_url: Ollama server URL
        claire_config: Optional Claire configuration
        **bridge_kwargs: Additional bridge configuration
    
    Returns:
        Tuple of (Claire instance, OllamaBridge instance)
    
    Example:
        ```python
        from claire.llm_bridge import create_claire_with_bridge
        
        claire, bridge = create_claire_with_bridge("llama3.2:1b")
        
        # Chat loop
        while True:
            user_input = input("You: ")
            if user_input.lower() == "quit":
                break
            
            response = bridge.chat(user_input, include_history=True)
            result = claire.process_turn(user_input, response.to_model_output())
            
            print(f"Assistant: {response.text}")
            print(f"[CR={result.signals.cr_logprob:.2f} NOV={result.signals.nov:.2f}]")
        ```
    """
    from claire.pipeline import Claire
    
    bridge = create_bridge(model=model, base_url=base_url, **bridge_kwargs)
    claire = Claire(
        config=claire_config or DEFAULT_CONFIG,
        sample_fn=bridge.sample,
    )
    
    return claire, bridge


# === Diagnostic utilities ===

def test_logprobs_extraction(
    model: str = "llama3.2:1b",
    base_url: str = "http://localhost:11434",
) -> dict:
    """
    Test logprobs extraction from Ollama.
    
    Useful for debugging logprobs issues with different Ollama versions.
    
    Returns:
        Dict with extraction results and raw response
    """
    bridge = create_bridge(model=model, base_url=base_url)
    
    response = bridge.chat("Say exactly: Hello World")
    
    return {
        "text": response.text,
        "logprobs_extracted": response.logprobs is not None,
        "logprobs_count": len(response.logprobs) if response.logprobs else 0,
        "top_logprobs_extracted": response.top_logprobs_seq is not None,
        "top_logprobs_count": len(response.top_logprobs_seq) if response.top_logprobs_seq else 0,
        "tokens": response.tokens,
        "sample_logprobs": response.logprobs[:5] if response.logprobs else None,
        "sample_top_logprobs": response.top_logprobs_seq[:2] if response.top_logprobs_seq else None,
        "raw_response_keys": list(response.raw_response.keys()) if response.raw_response else None,
    }
