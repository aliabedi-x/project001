from gridworld1 import GridWorld


def test_determinism():
  actions = ["right", "right", "down", "down", "left", "right"]

  e1 = GridWorld(seed=7)
  e2 = GridWorld(seed=7)

  p1 = [e1.reset()]
  p2 = [e2.reset()]

  for a in actions:
    s1, _, d1 = e1.step(a)
    s2, _, d2 = e2.step(a)
    p1.append(s1)
    p2.append(s2)
    if d1 or d2:
      break

  assert p1 == p2


def test_wall_collision():
  env = GridWorld(seed=1)
  env.pos = (1, 0)
  state, _, _ = env.step("right")
  assert state[0] == (1, 0)


def test_door_rule():
  env = GridWorld(seed=1)

  # بدون کلید، از (1, 2) به (2, 2) که در است نمی‌رود
  env.pos = (1, 2)
  state, _, _ = env.step("down")
  assert state[0] == (1, 2)
  assert state[2] is False

  # رفتن به خانه کلید (0, 2) و برداشتنش
  env.pos = (1, 2)
  state, _, _ = env.step("up")
  assert state[0] == (0, 2)
  assert state[1] is True

  # برگشتن و باز کردن در با کلید
  env.step("down")
  state, _, _ = env.step("down")
  assert state[2] is True
  assert state[0] == (2, 2)