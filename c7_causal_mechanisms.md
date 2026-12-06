# C7 — Proposed Causal Mechanisms

**Project:** PROJECT WESTWORLD — PROJECT 001  
**Date:** December 5, 2026  
**Research Question:** How can data collection policies affect a Transformer's ability to learn the hidden states and rules of a world?

## M1 — State Diversity

**Cause:** The Explore policy may visit a wider variety of states, while the Goal policy focuses primarily on reaching a specific destination. Therefore, even with the same number of training tokens, Explore may produce more diverse training experiences.

**Effect on Learning:** By observing a greater variety of states, the Transformer may learn more about the possible states of the world. This could improve its ability to generalize to unfamiliar situations and produce more consistent predictions.

**Falsifying Evidence:** If the Explore-trained model receives more diverse training data but does not achieve higher World Consistency than the Goal-trained model, this would weaken the proposed mechanism because the expected improvement was not observed.

## M2 — Transition Information

**Cause:** The Explore policy may attempt actions that the Goal policy usually avoids. For example, an exploring agent might repeatedly attempt to move through a wall, while a goal-directed agent might follow a direct path and avoid such collisions.

**Effect on Learning:** By observing the outcomes of different actions, including unsuccessful ones, the Transformer may learn more about the rules governing state transitions. This could help it predict how the world responds to actions.

**Falsifying Evidence:** If the Explore-trained model experiences more wall collisions but does not perform better than the Goal-trained model at predicting the outcomes of those collisions, this would weaken the proposed mechanism because the expected improvement was not observed.

## M3 — Frequency Distribution

**Cause:** Even if two datasets contain the same types of states and transitions, the frequency of particular patterns may differ. Some patterns may appear much more frequently in one dataset than in the other.

**Effect on Learning:** Frequently repeated patterns may contribute more to the Transformer's training updates, allowing it to learn those patterns more quickly or accurately. However, this could also make the model more dependent on frequently observed patterns and less effective at generalizing to rare or unfamiliar situations.

This mechanism does not necessarily favor Explore. Depending on the frequency distribution, it may also benefit the Goal-trained model.

**Falsifying Evidence:** If frequently repeated patterns do not lead to better prediction performance on those patterns compared with less frequently observed patterns, this would weaken the proposed mechanism because the expected effect of repetition was not observed.

---

## Conclusion

I propose three possible mechanisms through which data collection policies may influence world-model learning:

1. **State Diversity:** Different policies may expose the Transformer to different numbers of distinct world states.
2. **Transition Information:** Different policies may expose the Transformer to different action outcomes and state-transition rules.
3. **Frequency Distribution:** Different policies may change how frequently particular patterns appear during training.

These mechanisms are hypotheses rather than established causal explanations. They may also overlap, since changing a data collection policy can simultaneously affect state diversity, transition information, and pattern frequencies.

Future experiments will investigate whether these differences are associated with changes in prediction performance and World Consistency.