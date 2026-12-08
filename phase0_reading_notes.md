# PROJECT WESTWORLD — Phase 0 Reading Notes

**Date:** December 8, 2026  
**Project:** PROJECT 001 — Does a Transformer Learn the World It Predicts?  
**Status:** Phase 0 — Reading and Conceptual Assessment

---

## E3 — Othello-GPT vs. MicroWorld

**Paper:** *Emergent World Representations: Exploring a Sequence Model Trained on a Synthetic Task* — Li et al. (2023)

### Difference 1 — State Identifiability and Partial Observability

In Othello, the complete board state can be reconstructed from the initial configuration and the full sequence of valid moves because the game's transition rules are deterministic.

In our proposed MicroWorld, reconstructing the exact underlying state from the agent's observation history may not always be possible.

Different initial states may produce identical observation histories, and important objects or events may remain outside the agent's field of view.

This ambiguity can exist even when the environment's transition rules are fully deterministic.

### Difference 2 — Delayed and Remote Causal Effects

In MicroWorld, an action may produce effects several steps later or change something outside the agent's current field of view.

To predict these consequences, the model may need to retain information about earlier actions, the time elapsed since those actions, and their delayed effects.

For example, if an action triggers an event three steps later, the model needs to track the earlier event and its timing to predict the subsequent state correctly.

### Difference 3 — Compositional Generalization

In MicroWorld, we can deliberately withhold certain combinations of objects, properties, and rules from the training data.

We can then evaluate whether the model applies previously learned rules to combinations it has never encountered during training.

Successful performance across multiple unseen combinations would provide evidence of generalization beyond memorizing specific examples.

However, this would not, by itself, prove that the model internally simulates the world or uses a coherent causal representation.

---

## E4 — Action-Driven and Environment-Driven Transitions

**Paper:** *Can Language Models Serve as Text-Based World Simulators?* — Wang et al. (2024)

### My Understanding

I distinguish between changes directly caused by an agent's current action and changes executed by the environment's dynamics.

An action may also initiate a chain of events whose consequences occur later through the environment's transition rules.

Therefore, the original cause of an event and the mechanism that executes its effect at a particular step are not necessarily the same.

### Event Classification

**Event 1 — Picking Up a Key**

An agent picks up a key, immediately changing its inventory.

**Classification:** Action-driven.

The inventory change directly results from the agent's action.

**Event 2 — Activating a Lever**

An agent activates a lever, and four steps later a door outside its field of view opens.

**Classification:**

- Initial trigger: Action-driven.
- Delayed door opening: Environment-driven.

The agent's action initiates the causal process, while the environment executes the delayed consequence.

**Event 3 — Counter Reaching Zero**

An existing counter reaches zero, causing an object's state to change.

**Classification:** Environment-driven.

The change follows from the environment's ongoing dynamics rather than a new, directly corresponding action at that step.

### Important Distinction

Environment-driven transitions do not necessarily involve randomness.

In the proposed MicroWorld, both action-driven and environment-driven transitions can be fully deterministic.

---

## R5 — Evaluating the World Model Implicit in a Generative Model

**Paper:** *Evaluating the World Model Implicit in a Generative Model* — Vafa et al. (2024)

**Reading scope:** Abstract and Introduction.

### 1. Research Question

My understanding is that the authors investigate whether a generative model trained on sequences actually recovers a coherent representation of the underlying world.

High next-token prediction accuracy may not be sufficient evidence.

A model may perform well on common or repetitive sequences while still maintaining an incomplete or inconsistent representation of the environment.

The Manhattan transportation example illustrates why successful local predictions do not necessarily imply an accurate representation of the broader system.

### 2. Predictive Performance vs. World Consistency

I distinguish a model that generates likely sequences from one that has learned a coherent representation of the world's structure.

A coherent world model should preserve relevant relationships between objects and states, track what remains unchanged, and predict how actions modify the environment.

I would also expect it to apply these relationships when encountering unfamiliar situations rather than relying only on previously observed patterns.

However, successful generalization alone would not prove the existence of a particular internal representation.

### 3. Connection to PROJECT WESTWORLD

The paper addresses a question closely related to our main research objective: whether predictive success implies that a model has learned the underlying world.

A question I want to investigate further is how different data-collection policies affect the development of coherent world representations.

In particular, I am interested in comparing Explore and Goal policies while controlling the training-token budget and model size.

I want to understand under what conditions these policies encourage or fail to encourage learning consistent world dynamics.

This is a research question to investigate, not an established novel contribution. The related literature must be reviewed before making any novelty claim.

---

## Phase 0 Reflection

My main takeaway from these readings is that next-token prediction accuracy, hidden-state decodability, compositional generalization, and world consistency measure different aspects of a learned model.

A model may perform well according to one measure while failing according to another.

In PROJECT 001, I want to examine these distinctions in a controlled environment where the underlying state and transition rules are known, while the learning model receives only partial observations.