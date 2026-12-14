# PROJECT WESTWORLD — Project 001

### Does a Transformer Learn the World It Predicts?

An independent research project investigating whether a Transformer trained on next-token prediction learns meaningful representations of the hidden states and dynamics of a partially observable world.

## Research Questions

- Can next-token prediction lead to representations of persistent hidden world states?
- How does the data-collection policy affect what the model learns?
- Do learned representations support behavioral consistency and compositional generalization?

## Approach

1. Build a deterministic, partially observable MicroWorld with persistent states, interacting rules, and procedural map generation.
2. Generate trajectories using random, exploratory, and goal-directed policies.
3. Train a decoder-only Transformer based on a from-scratch implementation from Stanford CS336 Assignment 1.
4. Compare data-collection policies under matched model sizes and training-token budgets.
5. Evaluate predictive performance, hidden-state decodability, behavioral consistency, and compositional generalization.

## Project Status

**Phase 1 — MicroWorld Simulator: Complete**

**Phase 2 — Dataset Generation: Next**

### Implemented

- World configuration, state representation, and invariant validation
- Deterministic environment transitions and state cloning
- Movement, collision detection, and inter-room traversal
- Key pickup, inventory, dropping, and safe interactions
- Door unlocking, direct and remote open/close interactions
- Delayed relocking and pending-event management
- Partially observable 5×5 agent observations with geometric occlusion
- Canonical observation serialization (`obs-text-v1`)
- Procedural world generation (`gen-v1`)
- World validation, reachability, and solvability verification
- Deterministic world hashing and reproducibility metadata
- Interactive Visual Debugger with state inspection and witness replay
- Automated tests and manual gameplay verification

### Upcoming

- Episode generation and trajectory serialization
- Random, exploratory, and goal-directed data-collection policies
- Dataset splits, validation, and reproducibility auditing
- Transformer training and research experiments

## Tech Stack

Python · NumPy · PyTorch · Pygame · pytest · uv

## Research Scope

This project investigates whether predictive performance is accompanied by learnable representations of hidden world structure.

Prediction accuracy and hidden-state decodability are evaluated separately. Neither alone is treated as proof of causal understanding or a coherent internal world model.
