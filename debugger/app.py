"""Pygame event loop: keys -> commands -> DebugSession. No world logic here."""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass, field

import pygame

from debugger.render import HEIGHT, WIDTH, Renderer
from debugger.session import DebugSession
from microworld.generator import GenerationError
from microworld.rules import Action, DropAction, PickUpAction

_MOVE_KEYS: dict[int, Action] = {
    pygame.K_UP: "move_up",
    pygame.K_DOWN: "move_down",
    pygame.K_LEFT: "move_left",
    pygame.K_RIGHT: "move_right",
}
_COLOR_KEYS = {pygame.K_1: "black", pygame.K_2: "white", pygame.K_3: "gray"}


# Physical key positions (US layout names) -> the key constants used below.
# pygame's event.key follows the active keyboard layout: in a Persian layout
# the O key arrives as the keycode of "خ" and would never match K_o. The
# scancode identifies the physical key, so mapping it first makes every
# command work regardless of the selected input language.
_SCANCODE_TO_KEY: dict[int, int] = {
    getattr(pygame, f"KSCAN_{name}"): getattr(pygame, f"K_{name.lower()}")
    for name in ("O", "C", "U", "R", "G", "T", "B", "E")
}
_SCANCODE_TO_KEY.update({getattr(pygame, f"KSCAN_{d}"): getattr(pygame, f"K_{d}") for d in "0123456789"})
_SCANCODE_TO_KEY.update({
    pygame.KSCAN_LEFTBRACKET: pygame.K_LEFTBRACKET,
    pygame.KSCAN_RIGHTBRACKET: pygame.K_RIGHTBRACKET,
})


def normalize_key(key: int, scancode: int | None) -> int:
    """Layout-independent key: the physical key's US meaning when known."""
    if scancode is not None and scancode in _SCANCODE_TO_KEY:
        return _SCANCODE_TO_KEY[scancode]
    return key


def action_for_key(key: int, mods: int = 0) -> Action | None:
    """Map a key press to a simulator action (None if the key is not an action)."""
    if key in _MOVE_KEYS:
        return _MOVE_KEYS[key]
    if key == pygame.K_o:
        return "open"
    if key == pygame.K_c:
        return "close"
    if key == pygame.K_u:
        return "unlock"
    if key in _COLOR_KEYS:
        color = _COLOR_KEYS[key]
        return DropAction(color) if mods & pygame.KMOD_SHIFT else PickUpAction(color)  # type: ignore[arg-type]
    return None


@dataclass
class App:
    session: DebugSession
    status: str = ""
    seed_buffer: str | None = None  # digits typed after G
    running: bool = True
    screenshots: list[str] = field(default_factory=list)

    def load(self, seed: int) -> None:
        try:
            self.session = DebugSession.load(seed)
            self.status = f"loaded seed {seed}"
        except (GenerationError, ValueError) as exc:
            self.status = f"cannot load seed {seed}: {exc}"

    def handle_key(self, key: int, mods: int = 0) -> None:
        s = self.session
        if self.seed_buffer is not None:  # seed entry mode
            if pygame.K_0 <= key <= pygame.K_9:
                self.seed_buffer += chr(key)
            elif key == pygame.K_BACKSPACE:
                self.seed_buffer = self.seed_buffer[:-1]
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                buf, self.seed_buffer = self.seed_buffer, None
                if buf:
                    self.load(int(buf))
            elif key == pygame.K_ESCAPE:
                self.seed_buffer = None
            if self.seed_buffer is not None:
                self.status = f"seed: {self.seed_buffer}_"
            return

        action = action_for_key(key, mods)
        if action is not None:
            s.act(action)
            self.status = ""
        elif key == pygame.K_BACKSPACE:
            s.undo()
        elif key == pygame.K_r:
            s.reset()
        elif key == pygame.K_RIGHTBRACKET:
            self.load(s.seed + 1)
        elif key == pygame.K_LEFTBRACKET:
            self.load(max(0, s.seed - 1))
        elif key == pygame.K_g:
            self.seed_buffer = ""
            self.status = "seed: _"
        elif key == pygame.K_t:
            s.start_replay()
        elif key == pygame.K_SPACE:
            if s.mode != "replay":
                self.status = "press T to start the witness replay"
            elif not s.replay_forward():
                self.status = "replay finished"
        elif key == pygame.K_b:
            s.replay_back()
        elif key == pygame.K_e:
            if s.mode == "replay":
                s.replay_to_end()
        elif key == pygame.K_ESCAPE:
            self.running = False


def save_screenshot(surface: pygame.Surface, path: str) -> None:
    pygame.image.save(surface, path)


def render_to_file(session: DebugSession, path: str, status: str = "") -> None:
    """Headless render of one frame (used by tests and --screenshot)."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    surface = pygame.Surface((WIDTH, HEIGHT))
    Renderer().draw(surface, session, status)
    save_screenshot(surface, path)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="MicroWorld visual debugger")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--replay-steps", type=int, default=None,
                        help="start the witness replay and advance this many steps")
    parser.add_argument("--screenshot", default=None, help="render one frame to this PNG and exit")
    args = parser.parse_args(argv)

    session = DebugSession.load(args.seed)
    if args.replay_steps is not None:
        session.start_replay()
        for _ in range(args.replay_steps):
            session.replay_forward()
    if args.screenshot:
        render_to_file(session, args.screenshot)
        print(f"wrote {args.screenshot}")
        return

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("MicroWorld debugger")
    pygame.key.stop_text_input()  # no IME composition: we only need raw key presses
    renderer = Renderer()
    app = App(session)
    clock = pygame.time.Clock()
    while app.running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                app.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F12:
                    path = f"debugger_seed{app.session.seed}_t{app.session.state.time}.png"
                    save_screenshot(screen, path)
                    app.status = f"saved {path}"
                else:
                    app.handle_key(normalize_key(event.key, getattr(event, "scancode", None)), event.mod)
        renderer.draw(screen, app.session, app.status)
        pygame.display.flip()
        clock.tick(30)
    pygame.quit()
