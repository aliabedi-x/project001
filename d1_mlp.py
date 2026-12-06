import sys
import torch
sys.path.append("/Users/hooshbang/Personal-Projects/assignment1/assignment1-basics")
import cs336_basics.model as model

x_batch = torch.randn(8, 5)
y_batch = torch.randint(0, 2, (8,)).long()

w1 = model.Linear(5, 32)
w2 = model.Linear(32, 2)
optimizer = model.AdamW(list(w1.parameters()) + list(w2.parameters()),lr=0.001,betas=(0.9, 0.95),eps=1e-8,weight_decay=0.0)

for step in range(1000):
  optimizer.zero_grad()

  h = model.SiLU(w1(x_batch))
  out = w2(h)

  loss = model.cross_entropy(out, y_batch)
  loss.backward()
  optimizer.step()

  if (step + 1) % 100 == 0:
    print(f"Step {step+1} | Loss: {loss.item():.6f}")

