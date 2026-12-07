1. Arch: There are 3 main parts, Variational autoencoder(V) learns to  encode the original observed frame into a latent vector z and decode it to a reconstructed frame, Mixture Density Network - Recurrent Neural Network (M) learns to predict the z_t+1 from z_t and h_t(which is the hidden state) and a_t(which is the action) and C use z_t and h_t to choose the best action.
2. Because original ref. frame is high dimensional, V tries to learn abstract and compressed rep. But it doesn't say how does the world change after an action, because of that we train M.
3. Because it tries to predict the next z_t as better as it's possible, so it creates a Dream environment, then we can ask to produce the prob. dist. of z_t+1, then we can put trained C, but the question is we can train C in it's own dream env. But first M trained of data collected from the ambient.
4. It may exploit the world model to maximize the benefits and find bugs.
5. In the World Models paper, the primary objective is to construct a representation and a dynamics model of the environment, serving as a foundation for training a controller to maximize rewards. In contrast, PROJECT WESTWORLD does not focus on rewards or controllers; rather, it investigates whether "next-token prediction" within a Transformer naturally leads to the emergence of representations capturing latent states and the underlying rules of the world. It further examines the evidence such as probing latent representations, testing for consistency with environmental rules, or analyzing model behavior under various conditions—that supports this claim.

## Additional Scientific Clarifications

### 1. Dream Environment

The Memory Model (M) is first trained on data collected from the actual environment. Once trained, it can generate simulated sequences of future latent states, creating a virtual environment referred to as a *dream*.

The Controller (C) can then be trained inside this simulated environment without directly interacting with the real environment during that training process.

Therefore, the dream environment is generated using the already-trained world model, rather than being independently created while M is learning.

### 2. Hidden-State Representations vs. Causal Use

In PROJECT WESTWORLD, we investigate whether training a Transformer solely for next-token prediction leads to internal representations of hidden world states and environmental rules.

However, the fact that hidden-state information can be decoded from the Transformer's activations does not necessarily mean that the Transformer causally relies on that information when making predictions.

Probing can provide evidence that information is represented, while stronger causal claims require additional evidence, such as controlled interventions.

This distinction is important when interpreting the results of our probing and world-consistency experiments.