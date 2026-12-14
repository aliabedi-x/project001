# PROJECT WESTWORLD — Stage 1

## 1. Initial Research Reasoning

### Idea 1 — Unseen Situations
1. First way is to give the model a situation that has been never seen that before and see the output, but we can't understand that is it because the model didn't followd the state or not.

### Idea 2 — Counterfactual Intervention
2. Second way is to give him two scenario for example in one that played E3 move that is a critical move and changes the output, in one same position doens't play the E3 move.

### Idea 3 — Hidden-State Tracking
3. Third way is that for exapmle the distribuition has 90% trained that after host open the door and reutrn after some steps it shows that the door is open, but we design a counterfactual for example in the same scenarion but the host doesn't open the door, and after steps we will expect to see the door is closed.

## C3 — Preregistered Numerical Predictions

**Date:** December 5, 2026  
**Project:** PROJECT WESTWORLD — PROJECT 001  
**Status:** Initial predictions, recorded before running the main experiments.

These predictions reflect my current understanding and expectations. They are not experimental findings and may turn out to be incorrect.

### H1 — Transformer vs. Baselines

**Prediction:** I expect the Transformer to outperform the strongest eligible non-oracle baseline (B0–B3) by approximately **20 percentage points**.

### H2 — Hidden-State Probing

**Prediction:**
- Linear probe accuracy on the trained Transformer's representations: **80%**.
- Improvement over a probe trained on randomly initialized Transformer representations: **30 percentage points**.
- Implied random-model probe accuracy: approximately **50%**.

### H3 — Out-of-Distribution Generalization

**Prediction:** I expect an initial ID-to-OOD accuracy drop of approximately **30 percentage points**. With more training data, I expect this gap to decrease to approximately **10 percentage points**.

### H4 — Data Collection Policy

**Prediction:** I expect the Explore-trained model to outperform the Goal-trained model in World Consistency by approximately **40 percentage points**, under equal data and training budgets.

**Reasoning:** I expect the advantage of exploration to become more pronounced in larger worlds.

**Additional expectation:** The difference between Explore and Goal may increase as world size increases. This is an exploratory expectation unless world size is explicitly included in the experimental design.

### H5 — Loss vs. World Consistency

**Prediction:** I expect a weak negative Spearman rank correlation of approximately **ρ = −0.35** between validation loss and World Consistency.

**Reasoning:** I expect lower validation loss to be associated with better World Consistency, but I do not expect this relationship to be strong.

---

### Preregistration Commitment

These predictions were recorded before observing the main experimental results. I will preserve the original values and document any subsequent changes separately, with dates and explanations.

The purpose of these predictions is to compare my initial expectations with empirical findings, not to adjust the experiments to produce the expected outcomes..


---

## C3 — Additional Reasoning for Preregistered Predictions

**Date:** December 8, 2026  
**Status:** Additional explanations of the original predictions recorded on December 5, 2026. No numerical predictions have been changed.

### H1 — Transformer vs. Baselines

**Reasoning:**

In MicroWorld, predicting the next state may require more than observing the most recent action or recognizing repeated patterns. The model may need to track events across the entire history to understand how objects have changed over time and how interactions between different objects affect future outcomes.

Simple baselines (B0–B3) may struggle with these long-range dependencies because they rely on limited information or relatively simple prediction mechanisms.

In contrast, the Transformer's attention mechanism allows it to connect earlier events with the current context and potentially develop useful internal representations of the world.

Therefore, I expect the Transformer to outperform the strongest non-oracle baseline by approximately 20 percentage points. This value is my initial estimate rather than a theoretically guaranteed improvement.

### H2 — Hidden-State Probing

**Reasoning:**

I expect training on sequences of world-state transitions to encourage the Transformer to develop internal representations that preserve meaningful information about hidden states.

Some of this information may become linearly decodable from the model's hidden activations. Therefore, I predict approximately 80% linear probe accuracy for the trained Transformer, compared with approximately 50% for a randomly initialized Transformer, corresponding to an improvement of 30 percentage points.

However, this outcome is not guaranteed. The model may represent information nonlinearly, rely on statistical shortcuts, or learn only partial information about the underlying world state.

### H3 — Out-of-Distribution Generalization

**Reasoning:**

As the amount of training data increases, the Transformer may encounter a wider variety of scenarios, state transitions, and combinations of previously observed elements.

This additional exposure may help the model learn more general representations of the world's transition rules instead of relying primarily on memorized patterns.

Therefore, I expect the ID-to-OOD accuracy gap to decrease from approximately 30 percentage points to approximately 10 percentage points as training data increases.

However, I do not expect the gap to disappear completely because generalization to unfamiliar combinations may remain difficult, and additional training data does not necessarily guarantee better generalization.

---

### Documentation Note

These explanations were added on December 8, 2026, after the original numerical predictions were recorded. They clarify the reasoning behind H1, H2, and H3 without modifying the original predicted values.

The original predictions remain unchanged and will be compared with the experimental results.


---

## Stage 1 — Limitations of Prediction and Probing

**Date:** December 8, 2026  
**Status:** Additional independent reasoning and completion of the initial research assessment.

### 1. Why Next-Token Prediction Accuracy Is Not Sufficient

**Reason 1 — Reliance on Statistical Shortcuts**

A Transformer may achieve high next-token prediction accuracy by learning frequent patterns and statistical regularities in the training data rather than learning the underlying rules governing the world.

Therefore, high predictive accuracy alone does not demonstrate that the model has developed a coherent internal representation of the environment.

**Reason 2 — Hidden Long-Term State Failures**

Overall next-token accuracy aggregates performance across many prediction steps. Frequent and relatively simple events may dominate the evaluation, potentially hiding failures on rare but important state transitions.

For example, a model might correctly predict most ordinary movements while failing to remember that a door was opened many steps earlier.

Such failures would suggest that the model has not reliably learned to maintain and update important hidden-state information over time.

### 2. Why Probe Accuracy Is Not Sufficient

**Reason 1 — Decodability Does Not Establish Causal Use**

A linear probe may successfully extract hidden-state information from a Transformer's internal activations, but this does not prove that the Transformer itself uses that information when generating predictions.

Information being decodable from an internal representation is not equivalent to demonstrating that the information causally influences the model's behavior.

**Reason 2 — Probe Capacity and Statistical Shortcuts**

A probe may learn patterns or correlations from the probing dataset rather than reveal a meaningful and structured representation of the underlying world.

A sufficiently powerful probe may learn much of the target task itself. Even simpler probes can exploit statistical shortcuts.

Therefore, probe accuracy must be interpreted carefully and evaluated using appropriate control experiments.

### 3. My Criteria for Accepting or Rejecting a World-Model Claim

**Criteria for Acceptance**

I would expect a model that has learned a coherent representation of the world to demonstrate more than high next-token prediction or probe accuracy.

In particular, I would require evidence that:

1. The model can correctly predict the consequences of known rules in multiple unseen combinations of objects, properties, and situations.
2. Its success generalizes across several different scenarios rather than being limited to a single successful example.
3. It can preserve and update relevant hidden-state information over long sequences.
4. Its predictions remain consistent with the world's rules, including when important events occurred many steps earlier.

These criteria would provide stronger evidence that the model has learned generalizable world dynamics rather than merely memorizing patterns.

**Criteria for Rejection**

I would not consider the evidence sufficient to claim that the model has learned a coherent world model if it performs well on unseen combinations but repeatedly violates the world's established rules.

For example, if the model correctly predicts several novel object interactions but later predicts that an opened door is closed despite no intervening event changing its state, I would regard this as evidence of a failure in long-term state tracking and world consistency.

Therefore, successful compositional generalization alone would not be sufficient for me to accept the world-model claim.

### 4. Interpretation

These are my initial research criteria, not a proof that a model internally represents the world in a particular way.

The goal is to evaluate several independent forms of evidence and distinguish predictive performance, decodable information, and consistent behavior.

This section documents my reasoning after completing the initial assessment. The numerical predictions originally recorded on December 5, 2026, remain unchanged.