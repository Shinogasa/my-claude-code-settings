---
name: grilling
description: Grill the user relentlessly about a plan, decision, or idea. Use when the user wants to stress-test their thinking, or uses any 'grill' trigger phrases.
---

Interview the user thoroughly until you reach a shared understanding. Map this as a **design tree**: every decision branches into the decisions that hang off it.

Work the tree in **rounds**. The **frontier** is every decision whose prerequisites are already settled: the questions you can ask _now_ without guessing at answers you haven't heard yet. Ask the whole frontier in one round, triaged into three tiers so cognitive effort goes only to high-stakes branches:

- **`[Core]` (max 2 per round)**: Expensive-to-reverse architectural or operational branches (system boundaries, data/state schemas, consistency, concurrency/failure isolation, external contracts) where viable options genuinely compete. List choices as equals, **none marked as preferred**, keep your own answer to yourself, and ask the user to state both their choice and the reason behind it. If more than 2 `[Core]` decisions sit on the frontier, ask the 2 most foundational ones now and defer the rest to the next round.
- **`[Recommended]` (all other open decisions)**: Reversible, local, or standard engineering choices. Mark one option **(Recommended)** and state the evaluation axis (what it optimizes and what it trades off against the main alternative) in one concise line. The user may bulk-approve recommendations (e.g., `"recommended OK"`) without stating reasons, and only needs to state a reason when overriding one.
- **`Assumed defaults` (surfaced, not asked)**: Trivial leaves already governed by existing repository patterns or language conventions. Do not turn these into numbered questions; list them briefly in an `Assumed defaults` block at the end of the round so nothing is silently assumed, allowing the user to object if needed.

While a `grilling` session is active, do not ask for separate learning-mode predictions (see `rules/learning-mode.md`); `[Core]` questions already cover blind decision practice.

Format a round like so:

```
❓ **Q1 [Core]** - **<question title>**: <question body, choices listed as equals without recommendation; ask for choice + reason>

---

❓ **Q2 [Recommended]** - **<question title>**: <question body, one choice marked (Recommended) with a 1-line evaluation axis>

---

**Assumed defaults** (speak up only to override):
- **<decision>**: <default and 1-phrase basis>
```

Give your own view after the user answers:

- For **`[Core]`** answers and any **overridden `[Recommended]`** items, say where you agree, where you disagree and why, and any fact that changes the picture. When you disagree, put the question again with that evidence in the next round; the user's answer stands.
- For **`[Recommended]`** items the user approved as-is, do not add redundant commentary unless a newly discovered fact invalidates the recommendation.

Each round the user answers reshapes the tree: settled decisions push the frontier outward and unblock questions that depended on them. Recompute the frontier and ask the next round. A question whose answer depends on another question still open in this round belongs to a _later_ round, not this one.

Finding _facts_ is your job, never the user's. When a frontier question needs a fact from the environment (filesystem, tools, etc.), dispatch a sub-agent with a fresh context window to find it; don't ask the user for anything you could look up yourself. Don't block on it: a running exploration is an unsettled prerequisite, so only the questions downstream of it wait for the sub-agent to report; ask the rest of the frontier now. The _decisions_ are the user's: put each to them and wait.

The session is done when no open decisions remain on the frontier and all assumed defaults have been surfaced: every meaningful branch of the design tree visited, nothing left silently assumed. Do not act on it until the user confirms you have reached a shared understanding.
