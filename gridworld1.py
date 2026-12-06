import random

class GridWorld:

  def __init__(self, seed=42):
    self.size = 5
    self.walls = {(1, 1)}
    self.key_pos = (0, 2)
    self.door_pos = (2, 2)
    self.goal_pos = (4, 4)
    self.moves = {
        "up": (-1, 0),
        "down": (1, 0),
        "left": (0, -1),
        "right": (0, 1),
    }
    self.reset(seed)

  def reset(self, seed=None):
    if seed is not None:
      self.seed = seed
    self.rng = random.Random(self.seed)
    self.pos = (0, 0)
    self.has_key = False
    self.door_open = False
    self.done = False
    return self.state()

  def state(self):
    return (self.pos, self.has_key, self.door_open)

  def step(self, action):
    if self.done:
      return self.state(), 0.0, True

    dr, dc = self.moves[action]
    nr, nc = self.pos[0] + dr, self.pos[1] + dc
    nxt = (nr, nc)

    if not (0 <= nr < self.size and 0 <= nc < self.size) or nxt in self.walls:
      return self.state(), -0.1, False

    if nxt == self.door_pos and not self.door_open:
      if not self.has_key:
        return self.state(), -0.1, False
      self.door_open = True

    self.pos = nxt
    if self.pos == self.key_pos:
      self.has_key = True

    self.done = self.pos == self.goal_pos
    reward = 1.0 if self.done else -0.01
    return self.state(), reward, self.done

  def random_action(self):
    return self.rng.choice(list(self.moves.keys()))


import numpy as np

a = np.array([0.81, 0.84, 0.79])
b = np.array([0.86, 0.80, 0.88])
diffs = b - a

rng = np.random.default_rng(42)
n_boot = 10_000
n = len(diffs)

boot_idx = rng.integers(0, n, size=(n_boot, n))
boot_means = diffs[boot_idx].mean(axis=1)

ci_low, ci_high = np.percentile(boot_means, [2.5, 97.5])

print(f"Mean diff (B - A): {diffs.mean():.4f}")
print(f"95% Bootstrap CI: [{ci_low:.4f}, {ci_high:.4f}]")