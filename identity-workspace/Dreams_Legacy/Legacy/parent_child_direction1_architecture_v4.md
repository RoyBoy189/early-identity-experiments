# Parent-Child Runtime Architecture - v4
## Thin Hybrid: Mari Runtime + Parent Memory Spine

This version keeps the validated `Mari` runtime loop and adds only a thin
persistent parent-memory layer.

## Core change

The parent now owns durable memory across sessions.

The child remains ephemeral:

- open a fresh child session
- materialize a narrow memory slice into the child
- run generation and post-generation checks
- persist approved memory at the parent
- delete the child session

## What v4 adds

- `ParentMemorySpine`
  - durable bindings
  - session summaries
  - verification status
  - conflict status
  - privacy mode

- `ThinHybridRuntime`
  - opens disposable child sessions
  - turns parent memory into `pre_turn_memory_ops`
  - persists stable outputs back to the parent
  - closes the session while keeping parent memory

## What v4 does not add

- full Mercy inference cycles
- router / heartbeat / lifecycle machinery
- continuous background processes
- broad introspection beyond the existing Mari postgen loop

## Why this exists

The runtime constraint is real. Full Mercy-style orchestration is too heavy for
the current validated path.

v4 keeps the part that worked:

- memory
- clean child prompt
- postgen check
- targeted repair

and adds only the minimum needed for cross-session continuity.

## Intended usage pattern

1. Parent keeps persistent private memory.
2. Parent opens a fresh worker session for the task.
3. Parent exposes only the required memory keys.
4. Child completes the task.
5. Parent persists only approved memory and a summary.
6. Child session is closed and discarded.

This is the architecture for privacy-sensitive work where continuity should
survive across sessions but worker state should not.
