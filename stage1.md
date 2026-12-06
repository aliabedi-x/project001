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
