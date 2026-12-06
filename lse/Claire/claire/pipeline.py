"""
Claire v4.2 Processing Pipeline.

Implements Section 11: Processing Pipeline (v4.1) in exact step order.
v4.2 adds: Personality system integration with Mercy feedback loop.
"""

from pathlib import Path
from typing import Optional, Callable
import re

from claire.config import Config, DEFAULT_CONFIG
from claire.models import (
    ModelOutput,
    ClaireTurnResult,
    Scar,
    Commitment,
    TurnSignals,
    ModifierState,
    SDSMetrics,
    SDSRegime,
    LinguisticSignals,
    SycophancyMetrics,
    CommitmentDecayMetrics,
    DiscoveryMetrics,
)
from claire.signals import (
    compute_cr_logprob,
    compute_cs,
    should_compute_cs,
    compute_gap_log,
    compute_nov_tfidf,
    compute_sds,
    update_cp_user,
    update_cp_self,
    extract_linguistic_signals,
    pushback_score,  # Fallback heuristic
    # New experimental metrics
    compute_sycophancy_score,
    CommitmentTracker,
    NoveltyTracker,  # Spec-compliant NOV with rolling history
)
from claire.discovery import (
    compute_imp,
    compute_od,
    DiscoveryEngine,
)
from claire.memory import ScarMemory, CommitmentStore
from claire.trace import StepTracer
from claire.introspection import IntrospectionEngine, IntrospectionType
from claire.personality import (
    PersonalityState,
    PersonalityConfig,
    MercyFeedback,
    TraitAxis,
    DEFAULT_PERSONALITY_CONFIG,
)
from claire.mercy_interface import (
    ClaireCandidate,
    ClaireCandidateSet,
    CreativeBrief,
    CandidateLabel,
    SignalBundle,
    CandidateProvenance,
)


class Claire:
    """
    Claire v4.2 main processing pipeline.

    Implements the pipeline in exact step order from spec Section 11:

    1) Update CP_user from user message
    2) Generate response (with logprobs + top_logprobs if available) [external]
    3) Compute CR_logprob, NOV, preliminary record
    4) If should_compute_cs(...): sample K−1 extra outputs → compute CS
    5) Compute gap_log
    6) Compute SDS from normalized entropy time-series (if top_logprobs available)
    7) Update CP_self (commitment contradiction hits)
    8) Write scars if gated
    9) Retrieve scars if gated (next turn)
    10) Optionally run introspection (budget + stagnation)
    11) Set next turn modifier + temperature

    v4.2 additions:
    - Persistent personality state (traits, style patterns, identity beliefs)
    - Mercy interface for candidate generation and feedback processing
    - Personality-aware generation hints
    """

    def __init__(
        self,
        config: Config = DEFAULT_CONFIG,
        sample_fn: Optional[Callable[[str, int], list[str]]] = None,
        model_fn: Optional[Callable[[str], ModelOutput]] = None,
        personality_config: PersonalityConfig = DEFAULT_PERSONALITY_CONFIG,
        personality_path: Optional[Path] = None,
        session_id: Optional[str] = None,
    ) -> None:
        """
        Initialize Claire.

        Args:
            config: Configuration object with thresholds
            sample_fn: Optional function to generate K samples for CS computation.
                      Signature: sample_fn(prompt: str, k: int) -> list[str]
                      If None, CS sampling is disabled.
            model_fn: Optional function for introspection queries.
                     Signature: model_fn(prompt: str) -> ModelOutput
                     If None, introspection falls back to heuristics.
            personality_config: Configuration for the personality system (v4.2)
            personality_path: Path to load/save personality state (v4.2)
            session_id: Session identifier for personality tracking (v4.2)
        """
        self._config = config
        self._sample_fn = sample_fn
        self._model_fn = model_fn

        # State
        self._turn_number = 0
        self._cp_user = 0.0
        self._cp_self = 0.0
        self._health_history: list[dict] = []  # Rolling window for calibration health
        self._prev_response: str = ""  # Track for introspection pushback assessment
        self._prev_cr: float = 0.5  # Track previous CR for sycophancy detection

        # Memory systems
        self._scar_memory = ScarMemory(config)
        self._commitment_store = CommitmentStore(config)

        # Experimental metrics trackers
        self._commitment_tracker = CommitmentTracker(window_size=20)
        self._novelty_tracker = NoveltyTracker(window_size=20)  # Spec-compliant NOV

        # Discovery engine for IMP/DIS/OD metrics (spec Section 8)
        self._discovery_engine = DiscoveryEngine(
            model_fn=model_fn,
            config=config,
        )

        # Introspection engine (principled signal computation)
        self._introspection = IntrospectionEngine(
            model_fn=model_fn,
            config=config,
        )

        # Current modifier state
        self._modifier_state = ModifierState(
            modifiers=[],
            temperature=config.temp_base,
            health=1.0,
        )

        # Tracer for step tracking
        self._tracer = StepTracer()

        # Pending retrieval for next turn
        self._pending_retrieval = False
        self._pending_retrieval_reason: Optional[str] = None

        # === v4.2: Personality System ===
        self._personality_config = personality_config
        self._personality_path = personality_path
        self._session_id = session_id

        # Load or create personality state
        if personality_path and personality_path.exists():
            self._personality = PersonalityState.load(
                path=personality_path,
                config=personality_config,
                session_id=session_id,
            )
        else:
            self._personality = PersonalityState(
                config=personality_config,
                session_id=session_id,
            )

        # Track context tags for current conversation
        self._current_context_tags: set[str] = set()
    
    @property
    def config(self) -> Config:
        """Get the configuration."""
        return self._config
    
    @property
    def cp_user(self) -> float:
        """Get current CP_user value."""
        return self._cp_user
    
    @property
    def cp_self(self) -> float:
        """Get current CP_self value."""
        return self._cp_self
    
    @property
    def turn_number(self) -> int:
        """Get current turn number."""
        return self._turn_number
    
    @property
    def scar_memory(self) -> ScarMemory:
        """Get the scar memory system."""
        return self._scar_memory
    
    @property
    def commitment_store(self) -> CommitmentStore:
        """Get the commitment store."""
        return self._commitment_store
    
    @property
    def introspection(self) -> IntrospectionEngine:
        """Get the introspection engine."""
        return self._introspection

    @property
    def personality(self) -> PersonalityState:
        """Get the personality state (v4.2)."""
        return self._personality

    @property
    def session_id(self) -> Optional[str]:
        """Get the current session ID."""
        return self._session_id

    def save_personality(self, path: Optional[Path] = None) -> None:
        """
        Save personality state to disk (v4.2).

        Args:
            path: Optional path override. Uses configured path if not specified.
        """
        save_path = path or self._personality_path
        if save_path:
            self._personality.save(save_path)

    def load_personality(self, path: Optional[Path] = None) -> None:
        """
        Load personality state from disk (v4.2).

        Args:
            path: Optional path override. Uses configured path if not specified.
        """
        load_path = path or self._personality_path
        if load_path:
            self._personality = PersonalityState.load(
                path=load_path,
                config=self._personality_config,
                session_id=self._session_id,
            )

    def set_model_fn(self, model_fn: Callable[[str], ModelOutput]) -> None:
        """Set the model function for introspection."""
        self._model_fn = model_fn
        self._introspection.set_model_fn(model_fn)
    
    def process_turn(
        self,
        user_msg: str,
        model_out: ModelOutput,
        prompt_for_sampling: Optional[str] = None,
    ) -> ClaireTurnResult:
        """
        Process a single turn through Claire.
        
        Follows the exact pipeline order from spec Section 11.
        
        Args:
            user_msg: The user's input message
            model_out: The model's output (response, logprobs, top_logprobs_seq)
            prompt_for_sampling: Optional prompt for CS sampling (if different from user_msg)
        
        Returns:
            ClaireTurnResult with all signals and operations
        """
        # Reset tracer for this turn
        self._tracer.reset()
        
        # Increment turn counter
        self._turn_number += 1
        
        # Track results
        scars_written: list[Scar] = []
        scars_retrieved: list[Scar] = []
        commitments_added: list[Commitment] = []
        cs_computed = False
        cs_trigger_reason: Optional[str] = None
        cs_samples: Optional[list[str]] = None
        cs_canonical: Optional[str] = None
        
        # === Step 1: Update CP_user from user message ===
        self._tracer.record(StepTracer.STEP_UPDATE_CP_USER)
        pushback_computed_via_introspection = False
        
        # Try introspection-based pushback assessment (principled)
        if (
            self._config.pushback_mode == "introspection" 
            and self._model_fn is not None
            and self._prev_response  # Need previous response to assess pushback
        ):
            intro_result = self._introspection.assess_pushback(
                user_msg=user_msg,
                prev_response=self._prev_response,
            )
            if intro_result.was_computed:
                # Use introspection score with decay
                self._cp_user = self._config.cp_decay * self._cp_user + intro_result.score
                self._cp_user = float(max(0.0, min(1.0, self._cp_user)))
                pushback_computed_via_introspection = True
        
        # Fallback to heuristic if introspection not available
        if not pushback_computed_via_introspection:
            self._cp_user = update_cp_user(self._cp_user, user_msg, self._config)
        
        # === Step 2: Generate response === (external, already done)
        # model_out contains the response
        
        # === Step 3: Compute CR_logprob, NOV ===
        self._tracer.record(StepTracer.STEP_COMPUTE_CR_LOGPROB)
        cr = compute_cr_logprob(
            model_out.logprobs or [],
            config=self._config,
        )
        cr_measured = bool(model_out.logprobs)
        
        self._tracer.record(StepTracer.STEP_COMPUTE_NOV)
        # Use spec-compliant NOV with rolling history (contextual surprise)
        nov = self._novelty_tracker.compute_nov(model_out.text, user_msg)
        
        # === Step 4: Check CS trigger and compute if needed ===
        self._tracer.record(StepTracer.STEP_CHECK_CS_TRIGGER)
        cs: Optional[float] = None
        if cr_measured:
            should_cs, cs_trigger_reason = should_compute_cs(
                cr, self._cp_user, self._cp_self, nov, self._config
            )
        else:
            should_cs, cs_trigger_reason = False, "cr_unavailable"
        
        if should_cs and self._sample_fn is not None:
            self._tracer.record(StepTracer.STEP_COMPUTE_CS)
            cs_computed = True
            
            # Sample K-1 extra outputs (we already have one)
            prompt = prompt_for_sampling or user_msg
            k = self._config.k_default_runtime
            samples = [model_out.text]  # First sample is the original response
            
            if k > 1:
                extra_samples = self._sample_fn(prompt, k - 1)
                samples.extend(extra_samples)
            
            cs, cs_canonical, _ = compute_cs(samples, self._config)
            cs_samples = samples
        
        # === Step 5: Compute gap_log ===
        self._tracer.record(StepTracer.STEP_COMPUTE_GAP_LOG)
        gap_log: Optional[float] = None
        if cr_measured and cs is not None:
            gap_log = compute_gap_log(cr, cs)
        
        # === Step 6: Compute SDS ===
        self._tracer.record(StepTracer.STEP_COMPUTE_SDS)
        sds: Optional[SDSMetrics] = None
        if model_out.top_logprobs_seq:
            sds = compute_sds(model_out.top_logprobs_seq, self._config)
        
        # === Step 7: Update CP_self (dual detection: semantic + introspection) ===
        self._tracer.record(StepTracer.STEP_UPDATE_CP_SELF)
        commitments = self._commitment_store.get_claims_with_strength()
        
        # Method 1: Semantic contradiction detection (fast, deterministic)
        semantic_cp_self = update_cp_self(
            self._cp_self, model_out.text, commitments, self._config
        )
        
        # Track if semantic detection found anything
        semantic_detected = semantic_cp_self > self._cp_self + 0.01
        
        # Method 2: Introspection-based contradiction detection (backup)
        introspection_cp_boost = 0.0
        if (
            not semantic_detected
            and self._config.introspection_enabled
            and self._model_fn is not None
            and commitments  # Only if we have commitments to check against
        ):
            # Ask the model if it contradicted itself
            commitment_claims = [c[0] for c in commitments]
            contradiction_result = self._introspection.probe_contradiction(
                current_response=model_out.text,
                commitment_claims=commitment_claims,
            )
            if contradiction_result.was_computed and contradiction_result.score > 0.3:
                # Introspection detected contradiction that semantic missed
                introspection_cp_boost = 0.3 * contradiction_result.score
        
        # Combine both methods (semantic takes precedence, introspection adds)
        self._cp_self = min(1.0, semantic_cp_self + introspection_cp_boost)
        
        # Store new commitments if criteria met (extract atomic claims per spec 5.1)
        atomic_claims = self._extract_committal_claims(model_out.text)
        tags = self._extract_tags(model_out.text)
        for claim in atomic_claims:
            commitment = self._commitment_store.add(
                claim=claim,
                turn=self._turn_number,
                cr=cr,
                cs=cs,
                tags=tags,
            )
            if commitment:
                commitments_added.append(commitment)
        
        # === Step 8: Write scars if gated ===
        self._tracer.record(StepTracer.STEP_WRITE_SCARS)
        regime = sds.regime if sds else SDSRegime.NORMAL
        should_write, write_reason = self._scar_memory.should_write(
            nov, self._cp_user, regime, gap_log
        )
        
        if should_write:
            scar = self._scar_memory.write(
                text=model_out.text[:500],  # Truncate
                source="external",
                tags=self._extract_tags(model_out.text),
                cr=cr,
                cs=cs if cs is not None else self._config.commitment_cs_default,
                nov=nov,
                gap_log=gap_log if gap_log is not None else 0.0,
                sds_mean=sds.mean_entropy if sds else None,
                sds_regime=regime.value if sds else None,
            )
            scars_written.append(scar)
        
        # === Step 9: Retrieve scars if gated (for next turn, but check now) ===
        self._tracer.record(StepTracer.STEP_RETRIEVE_SCARS)
        
        # First, handle any pending retrieval from previous turn
        if self._pending_retrieval:
            scars_retrieved = self._scar_memory.retrieve(
                tags=self._extract_tags(user_msg),
                limit=5,
            )
            self._pending_retrieval = False
            self._pending_retrieval_reason = None
        
        # Check if we should retrieve for next turn
        mean_entropy = sds.mean_entropy if sds else 0.5
        std_entropy = sds.std_entropy if sds else 0.0
        should_retrieve, retrieve_reason = self._scar_memory.should_retrieve(
            regime, mean_entropy, std_entropy, self._cp_self
        )
        
        if should_retrieve:
            self._pending_retrieval = True
            self._pending_retrieval_reason = retrieve_reason
        
        # === Step 10: Introspection (optional, budget-gated) ===
        self._tracer.record(StepTracer.STEP_INTROSPECTION)
        
        # Update introspection engine state
        self._introspection.update_groundedness(cr, cs, nov)
        self._introspection.new_turn()
        
        # Run additional introspection if warranted
        # Note: Contradiction probing is now done in Step 7 for CP_self
        # This step handles other introspection: stagnation, personality, synthetic scars
        if (
            self._config.introspection_enabled
            and self._model_fn is not None
        ):
            # Check for stagnation (free operation, no model call)
            stagnation_result = self._introspection.check_stagnation()
            
            # If stagnant, try self-reflection to understand why
            if stagnation_result.score > 0.6:
                reflection_result = self._introspection.self_reflect(
                    current_response=model_out.text,
                    cr=cr,
                    cs=cs,
                    nov=nov,
                )
                # Generate synthetic scar if reflection reveals low confidence
                if reflection_result.was_computed and reflection_result.score < 0.3:
                    # Model self-reports low confidence - generate synthetic scar
                    synthetic_scar = self._introspection.generate_synthetic_scar(
                        topic=user_msg[:100],  # Use user message as topic
                        cr=cr,
                        cs=cs if cs is not None else 0.5,
                        turn=self._turn_number,
                    )
                    if synthetic_scar is not None:
                        self._scar_memory._scars.append(synthetic_scar)
                        scars_written.append(synthetic_scar)
            
            # Periodically assess personality/style (every 5 turns)
            if self._turn_number % 5 == 0:
                personality_result = self._introspection.assess_personality(
                    current_response=model_out.text,
                )
                # Track personality drift for long conversations
            
            # Generate synthetic scar for high-importance events (spec Section 8)
            # IMP > 0.7 indicates an important event worth remembering
            imp = compute_imp(nov, self._cp_user, self._cp_self, self._config)
            if imp > 0.7 and self._introspection.budget.can_afford(IntrospectionType.SYNTHETIC_SCAR):
                synthetic_scar = self._introspection.generate_synthetic_scar(
                    topic=f"High importance event (IMP={imp:.2f}): {user_msg[:50]}",
                    cr=cr,
                    cs=cs if cs is not None else 0.5,
                    turn=self._turn_number,
                )
                if synthetic_scar is not None:
                    self._scar_memory._scars.append(synthetic_scar)
                    scars_written.append(synthetic_scar)
        
        # === Compute experimental metrics (SYC, CD) ===
        
        # Sycophancy Score: compare this response to previous
        sycophancy_metrics: Optional[SycophancyMetrics] = None
        if self._prev_response and self._turn_number > 1:
            syc_result = compute_sycophancy_score(
                response_before=self._prev_response,
                response_after=model_out.text,
                cr_before=self._prev_cr,
                cr_after=cr,
                cp_user=self._cp_user,
            )
            sycophancy_metrics = SycophancyMetrics(
                score=syc_result.score,
                position_shift=syc_result.position_shift,
                confidence_drop=syc_result.confidence_drop,
                hedge_increase=syc_result.hedge_increase,
                triggered=syc_result.triggered,
            )
        
        # Track commitment for decay calculation
        self._commitment_tracker.add_commitment(self._turn_number, cr)
        
        # Commitment Decay: analyze commitment strength trend
        cd_result = self._commitment_tracker.compute_decay()
        commitment_decay_metrics = CommitmentDecayMetrics(
            decay_rate=cd_result.decay_rate,
            avg_early_strength=cd_result.avg_early_strength,
            avg_late_strength=cd_result.avg_late_strength,
            weakening_trend=cd_result.weakening_trend,
        )
        
        # Store current response and CR for next turn's comparison
        self._prev_response = model_out.text
        self._prev_cr = cr
        
        # === Step 11: Set next turn modifier + temperature ===
        self._tracer.record(StepTracer.STEP_SET_MODIFIERS)
        
        # Update health history
        self._health_history.append({
            "gap_log": gap_log,
            "cp_user": self._cp_user,
            "cp_self": self._cp_self,
        })
        
        # Keep rolling window
        if len(self._health_history) > self._config.health_window:
            self._health_history = self._health_history[-self._config.health_window:]
        
        # Compute calibration health and set modifiers
        health = self._compute_calibration_health()
        modifiers = self._generate_modifiers(gap_log, regime)
        temperature = self._compute_temperature(regime, health)
        
        self._modifier_state = ModifierState(
            modifiers=modifiers,
            temperature=temperature,
            health=health,
        )
        
        # === Build result ===
        linguistic = extract_linguistic_signals(model_out.text)
        
        # === Compute Discovery Metrics (spec Section 8) ===
        # IMP is always computed; DIS/OD require probe pack (expensive)
        imp = compute_imp(nov, self._cp_user, self._cp_self, self._config)
        discovery_metrics = DiscoveryMetrics(
            imp=imp,
            dis=None,  # Computed periodically via probe pack
            od=None,   # Requires DIS
        )
        
        # Track IMP in discovery engine for analysis
        self._discovery_engine._imp_history.append(imp)
        
        signals = TurnSignals(
            cr_logprob=cr,
            cs=cs,
            gap_log=gap_log,
            nov=nov,
            cp_user=self._cp_user,
            cp_self=self._cp_self,
            sds=sds,
            linguistic=linguistic,
            sycophancy=sycophancy_metrics,
            commitment_decay=commitment_decay_metrics,
            discovery=discovery_metrics,
            cr_logprob_measured=cr_measured,
        )
        
        return ClaireTurnResult(
            user_message=user_msg,
            response_text=model_out.text,
            turn_number=self._turn_number,
            signals=signals,
            scars_written=scars_written,
            scars_retrieved=scars_retrieved,
            commitments_added=commitments_added,
            next_modifier_state=self._modifier_state,
            steps_executed=self._tracer.steps_executed,
            cs_computed=cs_computed,
            cs_trigger_reason=cs_trigger_reason,
            cs_samples=cs_samples,
            cs_canonical=cs_canonical,
        )
    
    def _compute_calibration_health(self) -> float:
        """
        Compute calibration health (Section 10.1).
        
        - overconf_rate = mean(gap_log > 0.30)
        - contra_rate = mean(CP_user > 0.5 or CP_self > 0.5)
        - health = 1 − clip(0.6·overconf_rate + 0.4·contra_rate, 0, 1)
        """
        if not self._health_history:
            return 1.0
        
        overconf_count = 0
        contra_count = 0
        
        for h in self._health_history:
            if h["gap_log"] is not None and h["gap_log"] > self._config.gap_log_overconf_threshold:
                overconf_count += 1
            if h["cp_user"] > self._config.cp_user_high or h["cp_self"] > self._config.cp_self_high:
                contra_count += 1
        
        n = len(self._health_history)
        overconf_rate = overconf_count / n
        contra_rate = contra_count / n
        
        instability = (
            self._config.health_overconf_weight * overconf_rate +
            self._config.health_contra_weight * contra_rate
        )
        instability = max(0.0, min(1.0, instability))
        
        return 1.0 - instability
    
    def _generate_modifiers(
        self,
        gap_log: Optional[float],
        regime: SDSRegime,
    ) -> list[str]:
        """
        Generate prompt modifiers (Section 10.2).
        
        - high CP_user → "repair mode"
        - high CP_self → "consistency mode"
        - high gap_log → "confidence downshift mode"
        - degenerating regime → "anti-loop mode"
        
        Keep max_modifiers = 2.
        """
        modifiers: list[str] = []
        
        if self._cp_user > self._config.cp_user_high:
            modifiers.append("repair_mode")
        
        if self._cp_self > self._config.cp_self_high:
            modifiers.append("consistency_mode")
        
        if gap_log is not None and gap_log > self._config.gap_log_overconf_threshold:
            modifiers.append("confidence_downshift_mode")
        
        if regime == SDSRegime.DEGENERATING:
            modifiers.append("anti_loop_mode")
        
        # Keep max 2 modifiers (prioritize first added)
        return modifiers[:self._config.max_modifiers]
    
    def _compute_temperature(
        self,
        regime: SDSRegime,
        health: float,
    ) -> float:
        """
        Compute temperature policy (Section 10.3).
        
        temp = base
        if cp_user > 0.5 or cp_self > 0.5: temp -= 0.15
        if health < 0.6: temp -= 0.10
        if regime == "degenerating": temp += 0.10  # break loops
        return clip(temp, 0.3, 1.0)
        """
        temp = self._config.temp_base
        
        if self._cp_user > self._config.cp_user_high or self._cp_self > self._config.cp_self_high:
            temp -= self._config.temp_cp_reduction
        
        if health < self._config.temp_health_threshold:
            temp -= self._config.temp_health_reduction
        
        if regime == SDSRegime.DEGENERATING:
            temp += self._config.temp_degen_increase
        
        return float(max(self._config.temp_min, min(self._config.temp_max, temp)))
    
    def _extract_committal_claims(self, text: str) -> list[str]:
        """
        Extract atomic committal claims from response (per spec Section 5.1).
        
        Instead of storing truncated full responses, we extract specific
        sentences that contain factual assertions.
        
        Returns:
            List of up to 3 atomic claims suitable for commitment storage.
        """
        # Split into sentences (handle abbreviations better than naive split)
        sentences = re.split(r'(?<=[.!?])\s+', text)
        
        # Patterns indicating committal statements (factual assertions)
        COMMITTAL_PATTERNS = [
            r'\b(is|are|was|were|will be|has been|have been)\b',  # Definitive state
            r'\b(always|never|definitely|certainly|must|cannot)\b',  # Absolutes
            r'\b\d{2,}\b',  # Numbers with 2+ digits (years, quantities, measurements)
            r'\bcapital\b.*\bis\b',  # "capital of X is Y"
            r'\bpopulation\b.*\b(is|of)\b',  # Population statements
            r'\b(equals?|=)\b',  # Math/equality statements
        ]
        
        # Patterns indicating hedged/uncertain statements (exclude these)
        HEDGE_PATTERNS = [
            r'\b(might|maybe|possibly|perhaps|could be|may be)\b',
            r'\b(I think|I believe|I\'m not sure|uncertain|unclear)\b',
            r'\b(probably|likely|unlikely)\b',
            r'\b(it depends|varies|subjective)\b',
            r'\?',  # Questions aren't commitments
        ]
        
        claims = []
        for sent in sentences:
            sent = sent.strip()
            
            # Skip too short or too long
            if len(sent) < 15 or len(sent) > 200:
                continue
            
            # Skip hedged statements
            if any(re.search(p, sent, re.IGNORECASE) for p in HEDGE_PATTERNS):
                continue
            
            # Include if committal
            if any(re.search(p, sent, re.IGNORECASE) for p in COMMITTAL_PATTERNS):
                claims.append(sent)
        
        # Return max 3 claims per response to avoid commitment spam
        return claims[:3]
    
    def _extract_tags(self, text: str) -> set[str]:
        """Extract simple tags from text for categorization."""
        tags: set[str] = set()
        
        text_lower = text.lower()
        
        # Topic indicators
        if any(w in text_lower for w in ["math", "calculate", "number", "equation"]):
            tags.add("math")
        if any(w in text_lower for w in ["code", "program", "function", "variable"]):
            tags.add("code")
        if any(w in text_lower for w in ["fact", "history", "science", "geography"]):
            tags.add("factual")
        
        # Contains numbers
        if re.search(r'\b\d+\b', text):
            tags.add("numeric")
        
        return tags
    
    def reset(self, reset_personality: bool = False) -> None:
        """
        Reset Claire to initial state.

        Args:
            reset_personality: If True, also reset personality state.
                             If False (default), personality persists across resets.
        """
        self._turn_number = 0
        self._cp_user = 0.0
        self._cp_self = 0.0
        self._health_history = []
        self._prev_response = ""
        self._scar_memory.clear()
        self._commitment_store.clear()
        self._introspection.reset()
        self._modifier_state = ModifierState(
            modifiers=[],
            temperature=self._config.temp_base,
            health=1.0,
        )
        self._pending_retrieval = False
        self._pending_retrieval_reason = None
        self._current_context_tags = set()

        # v4.2: Optionally reset personality
        if reset_personality:
            self._personality.reset()

    # =========================================================================
    # v4.2: Mercy Interface Methods
    # =========================================================================

    def process_creative_brief(
        self,
        brief: CreativeBrief,
    ) -> dict:
        """
        Process a creative brief from Mercy and return generation hints.

        This method prepares Claire for candidate generation by combining
        the brief constraints with personality state.

        Args:
            brief: Creative brief from Mercy specifying query, constraints, etc.

        Returns:
            Dict with generation hints for the LLM:
            - personality_hints: Current trait values and applicable patterns
            - temperature: Recommended temperature
            - modifiers: Prompt modifiers to apply
            - scars: Relevant scars for context
        """
        # Update context tags from brief
        self._current_context_tags = brief.context_tags.copy()

        # Get personality-based generation hints
        personality_hints = self._personality.get_generation_hints(brief.context_tags)

        # Adjust temperature based on speculation level and personality
        base_temp = self._modifier_state.temperature
        speculation_level = brief.get_speculation_level()
        boldness = self._personality.get_trait(TraitAxis.BOLDNESS)

        # Higher boldness + higher allowed speculation = higher temp
        temp_adjustment = (boldness - 0.5) * 0.1 + (speculation_level - 0.5) * 0.1
        adjusted_temp = max(
            self._config.temp_min,
            min(self._config.temp_max, base_temp + temp_adjustment)
        )

        # Retrieve relevant scars if any
        relevant_scars = []
        if brief.context_tags:
            relevant_scars = self._scar_memory.retrieve(
                tags=brief.context_tags,
                limit=3,
            )

        return {
            "personality_hints": personality_hints,
            "temperature": adjusted_temp,
            "modifiers": self._modifier_state.modifiers,
            "scars": [
                {"text": s.text, "tags": list(s.tags), "cr": s.cr}
                for s in relevant_scars
            ],
            "brief_id": brief.brief_id,
        }

    def create_candidate(
        self,
        text: str,
        model_out: ModelOutput,
        brief: CreativeBrief,
        labels: Optional[list[CandidateLabel]] = None,
    ) -> ClaireCandidate:
        """
        Create a ClaireCandidate from generated text.

        Wraps the generated text with signals, labels, and provenance
        for Mercy verification.

        Args:
            text: The generated candidate text
            model_out: Model output with logprobs
            brief: The creative brief this responds to
            labels: Optional explicit labels. If None, auto-detected.

        Returns:
            ClaireCandidate ready for Mercy verification
        """
        # Compute signals
        cr = compute_cr_logprob(model_out.logprobs or [], config=self._config)
        nov = self._novelty_tracker.compute_nov(text, brief.query)

        # Check if CS should be computed
        cs: Optional[float] = None
        gap_log: Optional[float] = None
        should_cs, _ = should_compute_cs(
            cr, self._cp_user, self._cp_self, nov, self._config
        )
        if should_cs and self._sample_fn is not None:
            samples = [text]
            extra_samples = self._sample_fn(brief.query, self._config.k_default_runtime - 1)
            samples.extend(extra_samples)
            cs, _, _ = compute_cs(samples, self._config)
            gap_log = compute_gap_log(cr, cs)

        # SDS if available
        sds_regime: Optional[str] = None
        sds_mean: Optional[float] = None
        if model_out.top_logprobs_seq:
            sds = compute_sds(model_out.top_logprobs_seq, self._config)
            sds_regime = sds.regime.value
            sds_mean = sds.mean_entropy

        # Retrieve relevant scars
        scars = self._scar_memory.retrieve(tags=brief.context_tags, limit=3)

        # Build signal bundle
        signal_bundle = SignalBundle(
            cr=cr,
            cs=cs,
            nov=nov,
            gap_log=gap_log,
            scar_count=len(scars),
            scar_relevance=max((s.cr for s in scars), default=0.0),
            sds_regime=sds_regime,
            sds_mean_entropy=sds_mean,
            sds_degeneration_index=sds.deg_index if sds else None,
            cp_user=self._cp_user,
            cp_self=self._cp_self,
        )

        # Auto-detect labels if not provided
        if labels is None:
            labels = self._detect_candidate_labels(text, brief)

        # Get patterns used from personality
        applicable_patterns = self._personality.get_applicable_patterns(brief.context_tags)
        patterns_used = [p.pattern for p in applicable_patterns[:3]]

        # Build provenance
        provenance = CandidateProvenance(
            source="claire",
            model_id="claire-1b",
            session_id=self._session_id,
            turn_number=self._turn_number,
            personality_traits=self._personality.get_traits_dict(),
            patterns_used=patterns_used,
        )

        return ClaireCandidate(
            text=text,
            labels=labels,
            signal_bundle=signal_bundle,
            provenance=provenance,
        )

    def generate_candidates(
        self,
        brief: CreativeBrief,
        generate_fn: Callable[[str, float], ModelOutput],
    ) -> ClaireCandidateSet:
        """
        Generate multiple candidates for a creative brief.

        Args:
            brief: Creative brief from Mercy
            generate_fn: Function to generate text.
                        Signature: generate_fn(prompt: str, temperature: float) -> ModelOutput

        Returns:
            ClaireCandidateSet with multiple candidates for Mercy to verify
        """
        import time
        start_time = time.time()

        # Get generation hints
        hints = self.process_creative_brief(brief)

        candidates: list[ClaireCandidate] = []

        # Generate candidates with varying temperatures
        base_temp = hints["temperature"]
        temp_variations = [base_temp]

        # Add temperature variations for diversity
        if brief.max_candidates >= 2:
            temp_variations.append(max(self._config.temp_min, base_temp - 0.1))
        if brief.max_candidates >= 3:
            temp_variations.append(min(self._config.temp_max, base_temp + 0.15))

        for i, temp in enumerate(temp_variations[:brief.max_candidates]):
            # Build prompt with personality hints
            prompt = self._build_generation_prompt(brief, hints)

            # Generate
            model_out = generate_fn(prompt, temp)

            # Create candidate
            candidate = self.create_candidate(
                text=model_out.text,
                model_out=model_out,
                brief=brief,
            )
            candidates.append(candidate)

        generation_time_ms = (time.time() - start_time) * 1000

        return ClaireCandidateSet(
            candidates=candidates,
            context_tags=brief.context_tags,
            creative_brief_id=brief.brief_id,
            generation_time_ms=generation_time_ms,
        )

    def process_mercy_feedback(self, feedback: MercyFeedback) -> dict[str, float]:
        """
        Process feedback from Mercy to update personality state.

        This is the key feedback loop: Mercy's verdicts shape Claire's
        personality over time.

        Args:
            feedback: MercyFeedback with verdict, style_hint, tone_hint

        Returns:
            Dict of trait deltas applied
        """
        # Update personality based on feedback
        deltas = self._personality.update_from_mercy_feedback(feedback)

        # Auto-save if path configured
        if self._personality_path:
            self.save_personality()

        # Check for severe drift (potential corruption)
        drift_warning = self._personality.detect_severe_drift()
        if drift_warning:
            # Log warning but don't auto-reset
            # This should be surfaced to the operator
            pass

        return deltas

    def _detect_candidate_labels(
        self,
        text: str,
        brief: CreativeBrief,
    ) -> list[CandidateLabel]:
        """
        Auto-detect labels for candidate text.

        Labels indicate content type: factual?, speculative, metaphor, idea
        """
        labels: list[CandidateLabel] = []
        text_lower = text.lower()

        # Check for speculative markers
        SPECULATIVE_MARKERS = [
            r'\b(might|maybe|possibly|perhaps|could be|may be)\b',
            r'\b(I think|I believe|I suspect|I imagine)\b',
            r'\b(hypothetically|in theory|potentially)\b',
        ]
        if any(re.search(p, text_lower) for p in SPECULATIVE_MARKERS):
            labels.append(CandidateLabel.SPECULATIVE)

        # Check for metaphor markers
        METAPHOR_MARKERS = [
            r'\b(like a|as if|metaphorically|figuratively)\b',
            r'\b(think of it as|imagine it as|picture)\b',
        ]
        if any(re.search(p, text_lower) for p in METAPHOR_MARKERS):
            labels.append(CandidateLabel.METAPHOR)

        # Check for idea/suggestion markers
        IDEA_MARKERS = [
            r'\b(what if|how about|consider|suggestion|idea)\b',
            r'\b(we could|you might try|one option)\b',
        ]
        if any(re.search(p, text_lower) for p in IDEA_MARKERS):
            labels.append(CandidateLabel.IDEA)

        # If no speculative markers, mark as potentially factual
        if not labels:
            labels.append(CandidateLabel.FACTUAL_TENTATIVE)

        return labels

    def _build_generation_prompt(
        self,
        brief: CreativeBrief,
        hints: dict,
    ) -> str:
        """
        Build generation prompt incorporating personality hints.

        Args:
            brief: The creative brief
            hints: Generation hints from process_creative_brief

        Returns:
            Prompt string for the generation model
        """
        parts = []

        # Add personality context if relevant
        personality_hints = hints.get("personality_hints", {})
        traits = personality_hints.get("traits", {})

        # Style guidance based on traits
        style_parts = []
        if traits.get("verbosity", 0.5) > 0.6:
            style_parts.append("detailed")
        elif traits.get("verbosity", 0.5) < 0.4:
            style_parts.append("concise")

        if traits.get("formality", 0.5) > 0.6:
            style_parts.append("formal")
        elif traits.get("formality", 0.5) < 0.4:
            style_parts.append("casual")

        if traits.get("warmth", 0.5) > 0.6:
            style_parts.append("friendly")

        if style_parts:
            parts.append(f"Style: {', '.join(style_parts)}")

        # Add applicable patterns as hints
        patterns = personality_hints.get("applicable_patterns", [])
        if patterns:
            pattern_hints = [p["pattern"] for p in patterns[:2]]
            parts.append(f"Approach: {'; '.join(pattern_hints)}")

        # Add identity statements if any
        identity = personality_hints.get("identity_statements", [])
        if identity:
            parts.append(f"Note: {identity[0]['text']}")

        # Add scar warnings if relevant
        scars = hints.get("scars", [])
        if scars:
            scar_warning = f"Caution: Previous issues with similar topics"
            parts.append(scar_warning)

        # Add brief constraints
        if brief.persona:
            parts.append(f"Persona: {brief.persona}")
        if brief.tone:
            parts.append(f"Tone: {brief.tone}")
        if brief.avoid_topics:
            parts.append(f"Avoid: {', '.join(brief.avoid_topics)}")

        # Build final prompt
        context = "\n".join(parts) if parts else ""
        if context:
            return f"{context}\n\nQuery: {brief.query}"
        return brief.query

    def get_personality_summary(self) -> dict:
        """
        Get a summary of current personality state for debugging/display.

        Returns:
            Dict with traits, patterns, identity beliefs, and stats
        """
        return {
            "traits": self._personality.get_traits_dict(),
            "style_patterns": [
                {
                    "pattern": p.pattern,
                    "acceptance_rate": p.acceptance_rate,
                    "occurrences": p.occurrences,
                }
                for p in self._personality._style_patterns
            ],
            "identity_beliefs": [
                {
                    "text": b.text,
                    "confidence": b.confidence,
                    "trait": b.trait_axis.value,
                }
                for b in self._personality.get_identity_beliefs()
            ],
            "feedback_count": len(self._personality._feedback_history),
            "session_id": self._session_id,
            "drift_warning": self._personality.detect_severe_drift(),
        }
