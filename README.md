# PROJECT WESTWORLD — Project 001

### Does a Transformer Learn the World It Predicts?

An independent research project investigating whether a Transformer trained on next-token prediction develops internal representations of the hidden states and dynamics of a partially observable world.

## Research Question

Does accurate next-token prediction imply that a model has learned a coherent representation of the underlying world?

How does the data-collection policy affect what the model learns?

## Approach

- Build a deterministic, partially observable MicroWorld with persistent hidden states and interacting rules.
- Generate trajectories using random, exploratory, and goal-directed policies.
- Compare these policies at equal training-token budgets and model sizes.
- Train a decoder-only Transformer implemented from scratch as part of Stanford CS336 Assignment 1.
- Evaluate hidden-state decodability, behavioral consistency, and compositional generalization.

## Current Status

**Phase 1 — MicroWorld Simulator (In Progress)**

Implemented:
- World configuration and state representation
- State validation and cloning
- Environment reset
- Movement, collision, and door traversal
- Initial delayed-event mechanics

The full simulator, data generation, model training, and research experiments are not yet complete.

## Tech Stack

Python · PyTorch · pytest · uv

