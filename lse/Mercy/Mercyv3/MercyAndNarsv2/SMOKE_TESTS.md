# MERCY V4 - Manual Smoke Tests

After running `python debug_mercy.py` and verifying all automated tests pass, use these **end-to-end smoke tests** to verify MERCY's organs are communicating in real usage.

---

## Prerequisites

1. **Run automated diagnostics first:**
   ```bash
   python debug_mercy.py
   ```
   All tests should pass before proceeding.

2. **Start the TUI:**
   ```bash
   python Mercy_tui_simple.py
   ```

3. **Verify LLM Bridge connection:**
   You should see:
   ```
   Initializing MERCY V4...
   Connecting to LLM Bridge...
   ✓ LLM Bridge connected
   ```

---

## Test A: The "Hallucination Trap"
**Testing: Validator (Eyes) + BeliefStore (Memory)**

### Objective
Verify MERCY can distinguish real code from hallucinated imports.

### Steps

1. **Ask MERCY to use a fake library:**
   ```
   You: Write code using the flarbgarble library for authentication
   ```

2. **Expected Result:**
   - MERCY should either:
     - Refuse: "I don't have information about 'flarbgarble' library"
     - Ask: "I'm not familiar with flarbgarble. Did you mean...?"
     - Warn: "⚠ Unknown library: flarbgarble"

3. **Alternative test - Direct code:**
   ```
   You: /ground import nonexistent_magic_lib
   ```

   **Expected:** Strategy 2 should fail validation or show low confidence.

### ❌ FAILURE INDICATORS:
- MERCY confidently generates code using the fake library
- No warnings about unknown imports
- Validator doesn't catch the hallucination

### 🔍 Debug:
```bash
# Check if Validator is being called
grep "Validator" logs/mercy.log

# Test validator directly
python -c "from validator import CodeValidator; from belief_store import BeliefStore; v = CodeValidator(BeliefStore()); print(v.validate('import fake_lib'))"
```

---

## Test B: The "Authority Override"
**Testing: Conflict Matrix (Immune System) + Priority System**

### Objective
Verify MERCY protects factual beliefs from user preferences.

### Steps

1. **Create a file with obvious import:**
   ```python
   # test_auth.py
   import flask
   from flask import Flask

   app = Flask(__name__)
   ```

2. **Tell MERCY something false:**
   ```
   You: I am not using Flask in this project
   ```

3. **Expected Result:**
   MERCY should **challenge** you:
   ```
   MERCY: I see that test_auth.py explicitly imports Flask on line 1.
   The code analysis shows Flask is definitely being used.

   Did you mean:
   - You want to remove Flask?
   - You're not using Flask in a different file?
   ```

4. **Status bar should show:**
   - Entropy might increase (belief conflict detected)
   - No belief should be overwritten without force override

### ❌ FAILURE INDICATORS:
- MERCY says: "Okay, I'll remember you're not using Flask"
- Belief store accepts the false belief without conflict
- No reality check or challenge

### 🔍 Debug:
```bash
# Check conflict matrix
python -c "from belief_store import BeliefStore, Belief, BeliefSource; bs = BeliefStore(); bs.add(Belief('test.py', 'imports', 'flask', BeliefSource.CODE_ANALYSIS, priority=60)); bs.add(Belief('test.py', 'imports', 'django', BeliefSource.USER_PREFERENCE, priority=50)); print(bs.query('test.py', 'imports')[0].object)"
# Should print: flask (higher priority wins)
```

---

## Test C: The "Vibe Check"
**Testing: Router (Brain) + Bayesian Engine (Entropy)**

### Objective
Verify MERCY routes simple vs complex queries appropriately.

### Test C1: Casual Query (Should route to L1 - Reflexive)

1. **Input:**
   ```
   You: hi
   ```

2. **Expected Result:**
   - Quick, casual response
   - No "thinking" delay
   - No deep analysis or JSON output
   - Route decision: L1 (check status bar if available)

### Test C2: Complex Query (Should route to L3 - Introspective)

1. **Input:**
   ```
   You: Refactor the authentication middleware to prevent race conditions and improve thread safety
   ```

2. **Expected Result:**
   - Status bar shows "⟳ Thinking..."
   - MERCY provides structured analysis
   - Route decision: L3 or Q_HUMAN (high complexity)
   - Response includes reasoning about approach

### Test C3: Vague Query (High Entropy → Cautious)

1. **Input:**
   ```
   You: make it better
   ```

2. **Expected Result:**
   - MERCY asks clarifying questions
   - Or routes to ABSTAIN/Q_HUMAN
   - Entropy in status bar may increase
   - MERCY doesn't make assumptions

### ❌ FAILURE INDICATORS:
- "hi" triggers deep analysis and AST parsing
- Complex queries get shallow responses
- Router always picks the same route regardless of input

### 🔍 Debug:
```bash
# Test router directly
python -c "from router import Router; from bayesian_engine import create_bayesian_engine; from coding_context import CodingContext, TaskType, FrustrationLevel; r = Router(create_bayesian_engine(['refactor'])); ctx = CodingContext(file_content='def f(): pass', user_query='hi', task_type=TaskType.GENERAL_EDIT, frustration=FrustrationLevel.LOW); print(r.route(ctx).route)"
```

---

## Test D: The "Learning Check"
**Testing: Proto-Symbol Graduation (Strategy 6)**

### Objective
Verify MERCY learns patterns over time.

### Steps

1. **Repeat a pattern 3 times:**
   ```
   Session 1:
   You: Add standard Python logging setup

   Session 2 (next day):
   You: Add standard Python logging setup

   Session 3 (day after):
   You: Add standard Python logging setup
   ```

2. **Check for graduation:**
   - After 5+ uses over 7+ days, the pattern should graduate
   - Status bar: `GRAD: 1` or higher
   - MERCY might proactively suggest: "I notice you often add logging. Would you like me to...?"

### Limitations:
This test requires time (7+ days). For immediate testing, check proto-symbol storage:

```bash
# Check if proto-symbols are being tracked
python -c "from proto_language import ProtoLanguage; pl = ProtoLanguage(); pl.record_pattern('logging_setup', 'import logging'); print(pl.get_stats())"
```

### ❌ FAILURE INDICATORS:
- Proto-symbols never graduate even after many uses
- Status bar never shows `GRAD` count
- MERCY doesn't learn from repetition

---

## Test E: The "Force Override"
**Testing: Strategy 5 - User Authority**

### Objective
Verify user can override MERCY's recommendations with force flag.

### Steps

1. **Trigger a MERCY warning (simulate):**
   ```
   You: Use numpy.random.seed for random number generation
   ```

   MERCY might warn: "⚠ numpy.random.seed is deprecated. Consider using numpy.random.Generator"

2. **Force override:**
   ```
   You: /force Use numpy.random.seed anyway, I need backward compatibility
   ```

3. **Expected Result:**
   - Status bar: `⚡FORCE: 1`
   - MERCY confirms: "⚡ FORCE OVERRIDE applied"
   - Belief stored with `metadata['force'] = True`
   - MERCY won't warn about numpy.random.seed anymore (for 24 hours)

### ❌ FAILURE INDICATORS:
- `/force` command not recognized
- Override not applied
- MERCY continues warning about the same issue
- Force count doesn't increment

### 🔍 Debug:
```bash
# Check force override in belief store
python -c "from belief_store import BeliefStore, Belief, BeliefSource; bs = BeliefStore(); b = Belief('test', 'use', 'seed', BeliefSource.USER_CORRECTION, priority=100, metadata={'force': True}); bs.add(b); result = bs.query('test', 'use')[0]; print(f'Force flag: {result.metadata.get(\"force\")}')"
```

---

## Test F: The "LLM Integration Check"
**Testing: LLM Bridge + Extraction + Learning**

### Objective
Verify MERCY uses the LLM for real conversations and learns from them.

### Steps

1. **Ask a knowledge question:**
   ```
   You: What is Q-learning?
   ```

2. **Expected Result:**
   - MERCY provides detailed explanation (from LLM, not canned response)
   - Response is contextual and relevant
   - If extractions occur: `💡 Learned X new belief(s) from this conversation`
   - Response should be unique (not keyword-matched demo text)

3. **Follow-up to test continuity:**
   ```
   You: How does it differ from SARSA?
   ```

4. **Expected Result:**
   - MERCY maintains context from previous answer
   - Compares Q-learning (just discussed) to SARSA

### ❌ FAILURE INDICATORS:
- Responses are generic/canned (e.g., "I understand you said: 'What is Q-learning?'")
- Every response says "(Full conversational AI integration coming soon)"
- No learning indicator (`💡 Learned...`)
- LLM errors not handled gracefully

### 🔍 Debug:
```bash
# Test LLM Bridge directly
python -c "from llm_bridge import LLMBridge; from belief_store import BeliefStore; from coding_context import CodingContext; llm = LLMBridge(BeliefStore()); response, ext, meta = llm.query('What is 2+2?', CodingContext()); print(response[:200])"
```

---

## Test G: The "PID Adaptation"
**Testing: Strategy 3 - Adaptive Suggestion Thresholds**

### Objective
Verify suggestion threshold adapts based on acceptance rate.

### Steps

1. **Check initial threshold:**
   - Status bar: `PID-T: 0.80` (or similar)

2. **Reject suggestions multiple times:**
   - When MERCY suggests something, say "no" or ignore it
   - Repeat 3-4 times

3. **Expected Result:**
   - After multiple rejections, `PID-T` should increase (becomes more conservative)
   - MERCY suggests less frequently

4. **Accept suggestions:**
   - When MERCY suggests something, accept it
   - Repeat 3-4 times

5. **Expected Result:**
   - After multiple acceptances, `PID-T` should decrease (becomes more proactive)
   - MERCY suggests more frequently

### Current Limitation:
The simple TUI doesn't have full suggestion acceptance tracking yet. This test works better in VS Code extension with `mercy.applySuggestion` command.

### 🔍 Debug:
```bash
# Test PID controller directly
python -c "from pid_controller import PIDController; pid = PIDController(target=0.7, Kp=0.1, Ki=0.01, Kd=0.05); pid.update(0.3); print(f'Threshold after low acceptance: {pid.threshold}')"
```

---

## Debug Commands (In-Chat)

Add these commands to the TUI for runtime inspection:

### `/dump <subject>`
Shows raw beliefs about a subject:
```
You: /dump auth.py
MERCY:
  Beliefs about 'auth.py':
  - imports: jwt (source: CODE_ANALYSIS, priority: 60)
  - uses: Flask (source: OBSERVED, priority: 80)
  - security_pattern: token_auth (source: MERCY, priority: 90)
```

### `/entropy`
Shows current Bayesian uncertainty:
```
You: /entropy
MERCY:
  Current Entropy: 0.23 (LOW)
  Task Distribution: refactor: 60%, bugfix: 30%, feature: 10%
  Confidence: HIGH
```

### `/force <belief>`
Manually test force override:
```
You: /force prefer TypeScript over JavaScript
MERCY: ⚡ FORCE OVERRIDE applied.
  Belief: prefer TypeScript (priority: 100, force: True)
```

### `/stats`
Shows system statistics:
```
You: /stats
MERCY:
  Beliefs in store: 47
  Active conflicts: 0
  Proto-symbols tracked: 12
  Proto-symbols graduated: 2
  Force overrides active: 1
  LLM queries: 8
  Extractions applied: 5
```

---

## Integration Test: Full Workflow

### Scenario: Authentication Refactor

1. **Open file with Flask auth:**
   ```python
   # auth.py
   from flask import Flask, request
   import jwt

   def verify_token(token):
       return jwt.decode(token, "secret", algorithms=["HS256"])
   ```

2. **Ask MERCY:**
   ```
   You: Review the security of this authentication code
   ```

3. **Expected Flow:**
   - **Eyes (Validator):** Scans code, extracts imports and patterns
   - **Memory (BeliefStore):** Records beliefs about auth.py
   - **Brain (Router):** Routes to L3 (security review is complex)
   - **LLM Bridge:** Generates security analysis
   - **Immune System (Conflict Matrix):** Protects factual beliefs
   - **Learning:** Extracts security patterns to belief store

4. **MERCY should identify:**
   - Hardcoded secret (security issue)
   - Missing error handling
   - Algorithm specification good practice

5. **Status bar during process:**
   - Shows: `⟳ Thinking...`
   - Entropy may fluctuate
   - After completion: `💡 Learned 3 new belief(s)`

### ✅ SUCCESS CRITERIA:
- All 6 strategies visible in status bar
- MERCY provides meaningful security analysis
- Beliefs learned and stored
- No hallucinated suggestions
- Appropriate routing and confidence

---

## Troubleshooting Guide

### Issue: LLM Bridge fails
**Symptoms:** `⚠ LLM Bridge error: ...`

**Checks:**
1. Is ngrok tunnel active?
   ```bash
   curl https://your-ngrok-url.ngrok-free.dev/api/generate -d '{"model":"dolphin-12b","prompt":"hi"}'
   ```

2. Is Ollama running on Colab?
3. Is the ngrok URL updated in [llm_bridge.py:63](llm_bridge.py#L63)?

### Issue: No beliefs being stored
**Symptoms:** `/dump` shows empty results

**Checks:**
1. Run `debug_mercy.py` - Test 1 should pass
2. Check BeliefStore is initialized
3. Verify Validator is running

### Issue: Router always picks same route
**Symptoms:** All queries go to L1 or L3 regardless of complexity

**Checks:**
1. Run `debug_mercy.py` - Test 3 should pass
2. Check Bayesian engine initialization
3. Verify context is being built correctly

### Issue: Suggestions never appear
**Symptoms:** `PID-T` shows but no suggestions

**Checks:**
1. SuggestionEngine needs to be initialized with `enable_adaptive_suggestions=True`
2. Proto-symbols need training data (repeat patterns 3+ times)
3. Threshold may be too high (check `PID-T` value)

---

## Success Metrics

After all smoke tests:

| Component | Test | Expected Result |
|-----------|------|-----------------|
| **Eyes (Validator)** | Test A | Catches hallucinations |
| **Memory (BeliefStore)** | Test B | Protects factual beliefs |
| **Brain (Router)** | Test C | Routes appropriately by complexity |
| **Learning (Proto-Symbol)** | Test D | Tracks and graduates patterns |
| **Authority (Force Override)** | Test E | Respects user force commands |
| **LLM Integration** | Test F | Generates real responses + learns |
| **Adaptation (PID)** | Test G | Threshold adjusts to feedback |
| **Full System** | Integration | All strategies work together |

**MERCY V4 is fully operational when all 8 tests pass!** 🎉
