"""Pygame drawing of a DebugSession. Draws only; never changes the session.

Three columns:
  1. TRUE WORLD: the four rooms as cards, including hidden information
     (lock state, closed-safe contents). The 5×5 observation window is framed
     and the slots that observe() reports as UNKNOWN are hatched.
  2. AGENT OBSERVATION: what the agent receives, drawn from CellObservation
     values alone: the 5×5 view, the inventory, and the obs-text-v1 symbols.
  3. INSPECTOR: run info, player state, true door and safe states, event log.
A footer holds the controls, a compact legend and the status line.

Colour language (one meaning per colour):
  gold = focus/current   green = open/success/valid   red = locked/blocked
  cyan = observation     slate + hatch = UNKNOWN       magenta = access side
"""

from __future__ import annotations

import pygame

from debugger.session import DebugSession, LogEntry, action_label
from microworld.config import Coord, KeyColor, RoomId
from microworld.observation import CellObservation

# --- spacing system ----------------------------------------------------------------
M = 20  # outer margin
G = 16  # gap between panels
P = 14  # inner padding of a panel
HEAD = 30  # panel title bar
RADIUS = 8
COL_TITLE = 26  # column caption above the panels

CELL = 24
ROOM_PX = 10 * CELL
CARD_PAD = 10
CARD_W = ROOM_PX + 2 * CARD_PAD
CARD_H = HEAD + ROOM_PX + CARD_PAD

COL1_X, COL1_W = M, 2 * CARD_W + G
COL2_X, COL2_W = COL1_X + COL1_W + G, 398
COL3_X, COL3_W = COL2_X + COL2_W + G, 350
BODY_Y = M + COL_TITLE
BODY_H = 2 * CARD_H + G
FOOTER_Y, FOOTER_H = BODY_Y + BODY_H + G, 84
WIDTH = COL3_X + COL3_W + M
HEIGHT = FOOTER_Y + FOOTER_H + M

OBS_CELL = 48

ROOM_GRID: dict[RoomId, tuple[int, int]] = {
    "BASE": (0, 0),
    "WHITE_ROOM": (0, 1),
    "BLACK_ROOM": (1, 0),
    "GRAY_ROOM": (1, 1),
}
KEY_ORDER: tuple[KeyColor, ...] = ("black", "white", "gray")

# --- palette ------------------------------------------------------------------------
BG = (16, 18, 22)
PANEL = (28, 32, 40)
PANEL_HEAD = (35, 40, 50)
PANEL_HI = (42, 48, 60)
BORDER = (50, 56, 68)
TEXT = (226, 229, 236)
MUTED = (146, 153, 167)
FAINT = (98, 105, 119)

GOLD = (233, 186, 74)  # focus / current / selected
GREEN = (112, 182, 132)  # open / success / valid
RED = (214, 98, 92)  # locked / blocked / alert
AMBER = (222, 150, 84)  # other state change (event log)
CYAN = (108, 192, 218)  # observation / info
MAGENTA = (196, 112, 206)  # access markers only
SLATE = (44, 49, 60)  # UNKNOWN

FLOOR_A = (224, 218, 203)
FLOOR_B = (218, 212, 196)
GRID_LINE = (203, 196, 180)
WALL = (56, 60, 71)
WALL_EDGE = (74, 79, 92)
SAFE_BODY = (92, 102, 122)
SAFE_EDGE = (58, 65, 80)
SAFE_INNER = (40, 45, 56)
PLAYER = (226, 74, 66)

KEY_RGB: dict[KeyColor, tuple[int, int, int]] = {"black": (22, 22, 24), "white": (248, 248, 246), "gray": (140, 142, 146)}
KEY_EDGE: dict[KeyColor, tuple[int, int, int]] = {"black": (175, 175, 180), "white": (70, 70, 74), "gray": (40, 40, 44)}

_SANS = "helveticaneue,helvetica,arial,dejavusans,sans"
_MONO = "menlo,sfnsmono,dejavusansmono,couriernew,monospace"

_KIND_COLOR = {"success": GREEN, "state": AMBER, "move": MUTED, "blocked": RED}
_SIDE_DELTA = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


def mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t), round(a[2] + (b[2] - a[2]) * t))


def card_rect(room: RoomId) -> pygame.Rect:
    gr, gc = ROOM_GRID[room]
    return pygame.Rect(COL1_X + gc * (CARD_W + G), BODY_Y + gr * (CARD_H + G), CARD_W, CARD_H)


def room_origin(room: RoomId) -> tuple[int, int]:
    card = card_rect(room)
    return (card.x + CARD_PAD, card.y + HEAD)


def cell_rect(room: RoomId, pos: Coord) -> pygame.Rect:
    x0, y0 = room_origin(room)
    return pygame.Rect(x0 + pos[1] * CELL, y0 + pos[0] * CELL, CELL, CELL)


def hatch(size: tuple[int, int], bg: tuple[int, ...], line: tuple[int, ...], step: int = 6) -> pygame.Surface:
    surf = pygame.Surface(size, pygame.SRCALPHA)
    surf.fill(bg)
    w, h = size
    for k in range(-h, w, step):
        pygame.draw.line(surf, line, (k, h), (k + h, 0), 1)
    return surf


class Renderer:
    def __init__(self) -> None:
        pygame.font.init()
        self.sans = pygame.font.SysFont(_SANS, 13)
        self.sans_b = pygame.font.SysFont(_SANS, 13, bold=True)
        self.small = pygame.font.SysFont(_SANS, 11)
        self.small_b = pygame.font.SysFont(_SANS, 11, bold=True)
        self.h1 = pygame.font.SysFont(_SANS, 17, bold=True)
        self.caption = pygame.font.SysFont(_SANS, 12, bold=True)
        self.mono = pygame.font.SysFont(_MONO, 12)
        self.mono_b = pygame.font.SysFont(_MONO, 12, bold=True)
        self.mono_s = pygame.font.SysFont(_MONO, 10)
        self._unknown_world = hatch((CELL, CELL), (24, 27, 35, 150), (120, 130, 150, 90))
        self._unknown_obs = hatch((OBS_CELL, OBS_CELL), (*SLATE, 255), (60, 66, 80, 255))

    # --- text and chrome primitives ------------------------------------------------

    def text(self, surf: pygame.Surface, s: str, pos: tuple[int, int], color=TEXT, font=None) -> pygame.Rect:  # type: ignore[no-untyped-def]
        img = (font or self.sans).render(s, True, color)
        return surf.blit(img, pos)

    def fit(self, s: str, font: pygame.font.Font, width: int) -> str:
        if font.size(s)[0] <= width:
            return s
        while s and font.size(s + "…")[0] > width:
            s = s[:-1]
        return s + "…"

    def panel(self, surf: pygame.Surface, rect: pygame.Rect, title: str, accent=None,  # type: ignore[no-untyped-def]
              border=BORDER, border_w: int = 1, title_font=None, title_color=TEXT) -> int:
        """Card with a title bar; returns the y where content starts."""
        pygame.draw.rect(surf, PANEL, rect, border_radius=RADIUS)
        head = pygame.Rect(rect.x, rect.y, rect.w, HEAD)
        pygame.draw.rect(surf, PANEL_HEAD, head, border_top_left_radius=RADIUS, border_top_right_radius=RADIUS)
        pygame.draw.line(surf, BORDER, (rect.x, rect.y + HEAD - 1), (rect.right - 1, rect.y + HEAD - 1))
        x = rect.x + P
        if accent is not None:
            pygame.draw.rect(surf, accent, pygame.Rect(rect.x + P, rect.y + 9, 3, HEAD - 18), border_radius=1)
            x += 10
        font = title_font or self.caption
        self.text(surf, title, (x, rect.y + (HEAD - font.get_height()) // 2), title_color, font)
        pygame.draw.rect(surf, border, rect, border_w, border_radius=RADIUS)
        return rect.y + HEAD + 10

    def chip(self, surf: pygame.Surface, x: int, y: int, label: str, color, filled: bool = False,  # type: ignore[no-untyped-def]
             icon: str | None = None, right: bool = False) -> int:
        """Rounded status badge. Returns its width. With right=True, x is the right edge."""
        font = self.small_b
        tw, th = font.size(label)
        iw = 10 if icon else 0
        w, h = tw + iw + 14, 18
        if right:
            x -= w
        rect = pygame.Rect(x, y, w, h)
        if filled:
            pygame.draw.rect(surf, color, rect, border_radius=9)
            fg = BG
        else:
            pygame.draw.rect(surf, mix(PANEL, color, 0.16), rect, border_radius=9)
            pygame.draw.rect(surf, mix(PANEL, color, 0.55), rect, 1, border_radius=9)
            fg = color
        cx = x + 7
        if icon == "dot":
            pygame.draw.circle(surf, fg, (cx + 3, y + h // 2), 3)
        elif icon == "check":
            pygame.draw.lines(surf, fg, False, [(cx, y + 9), (cx + 2, y + 12), (cx + 7, y + 6)], 2)
        self.text(surf, label, (cx + iw, y + (h - th) // 2), fg, font)
        return w

    def keycap(self, surf: pygame.Surface, x: int, y: int, label: str) -> int:
        tw, th = self.mono_s.size(label)
        rect = pygame.Rect(x, y, tw + 10, 18)
        pygame.draw.rect(surf, PANEL_HI, rect, border_radius=4)
        pygame.draw.line(surf, BORDER, (rect.x + 2, rect.bottom - 1), (rect.right - 3, rect.bottom - 1))
        self.text(surf, label, (x + 5, y + (18 - th) // 2), TEXT, self.mono_s)
        return rect.w

    # --- world glyphs -------------------------------------------------------------------

    @staticmethod
    def floor(surf: pygame.Surface, rect: pygame.Rect, r: int, c: int) -> None:
        pygame.draw.rect(surf, FLOOR_A if (r + c) % 2 == 0 else FLOOR_B, rect)

    @staticmethod
    def wall(surf: pygame.Surface, rect: pygame.Rect) -> None:
        pygame.draw.rect(surf, WALL, rect)
        pygame.draw.line(surf, WALL_EDGE, rect.topleft, (rect.right - 1, rect.y))

    @staticmethod
    def key_diamond(surf: pygame.Surface, color: KeyColor, center: tuple[int, int], r: int) -> None:
        cx, cy = center
        pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
        pygame.draw.polygon(surf, KEY_RGB[color], pts)
        pygame.draw.polygon(surf, KEY_EDGE[color], pts, 1)

    @staticmethod
    def key_icon(surf: pygame.Surface, color: KeyColor, center: tuple[int, int], size: int, ghost: bool = False) -> None:
        """A key: round bow, shaft and two teeth."""
        cx, cy = center
        fill = mix(PANEL_HI, FAINT, 0.35) if ghost else KEY_RGB[color]
        edge = FAINT if ghost else KEY_EDGE[color]
        bow = (cx - size, cy)
        shaft = pygame.Rect(cx - size // 2, cy - 2, int(size * 1.9), 4)
        teeth = [pygame.Rect(shaft.right - 5, cy + 1, 3, 5), pygame.Rect(shaft.right - 10, cy + 1, 3, 4)]
        for rect in [shaft, *teeth]:
            pygame.draw.rect(surf, edge, rect.inflate(2, 2))
        pygame.draw.circle(surf, edge, bow, size // 2 + 4)
        for rect in [shaft, *teeth]:
            pygame.draw.rect(surf, fill, rect)
        pygame.draw.circle(surf, fill, bow, size // 2 + 3)
        pygame.draw.circle(surf, edge, bow, max(2, size // 4))

    def keys_in(self, surf: pygame.Surface, rect: pygame.Rect, colors: list[KeyColor], r: int) -> None:
        for i, color in enumerate(colors):
            self.key_diamond(surf, color, (rect.x + r + 2 + i * (2 * r + 1), rect.bottom - r - 3), r)

    @staticmethod
    def door(surf: pygame.Surface, rect: pygame.Rect, color: KeyColor, is_open: bool, orientation: str | None,
             ticks: bool) -> None:
        """Closed: solid leaf. Open: only the two jambs remain (a gap you can pass)."""
        rgb, edge = KEY_RGB[color], KEY_EDGE[color]
        horizontal = orientation == "horizontal"
        if not is_open:
            leaf = rect.inflate(-4, -4)
            pygame.draw.rect(surf, rgb, leaf, border_radius=3)
            pygame.draw.rect(surf, edge, leaf, 1, border_radius=3)
            if horizontal:  # travel is left/right: the seam runs vertically
                pygame.draw.line(surf, edge, (leaf.centerx, leaf.y + 3), (leaf.centerx, leaf.bottom - 4))
            elif orientation == "vertical":
                pygame.draw.line(surf, edge, (leaf.x + 3, leaf.centery), (leaf.right - 4, leaf.centery))
        else:
            t = max(3, rect.w // 7)
            if horizontal:
                jambs = [pygame.Rect(rect.x + 2, rect.y + 2, rect.w - 4, t), pygame.Rect(rect.x + 2, rect.bottom - 2 - t, rect.w - 4, t)]
            elif orientation == "vertical":
                jambs = [pygame.Rect(rect.x + 2, rect.y + 2, t, rect.h - 4), pygame.Rect(rect.right - 2 - t, rect.y + 2, t, rect.h - 4)]
            else:  # orientation unknown to the agent: four corner brackets
                L = rect.w // 3
                jambs = []
                for (x, y, dx, dy) in ((rect.x + 3, rect.y + 3, 1, 1), (rect.right - 4, rect.y + 3, -1, 1),
                                       (rect.x + 3, rect.bottom - 4, 1, -1), (rect.right - 4, rect.bottom - 4, -1, -1)):
                    pygame.draw.line(surf, edge, (x, y), (x + dx * L, y), t + 2)
                    pygame.draw.line(surf, edge, (x, y), (x, y + dy * L), t + 2)
                    pygame.draw.line(surf, rgb, (x, y), (x + dx * L, y), t)
                    pygame.draw.line(surf, rgb, (x, y), (x, y + dy * L), t)
            for j in jambs:
                pygame.draw.rect(surf, rgb, j, border_radius=1)
                pygame.draw.rect(surf, edge, j, 1, border_radius=1)
        if ticks and orientation is not None:  # magenta bars on the two axial (access) sides
            if horizontal:
                for x in (rect.x, rect.right - 2):
                    pygame.draw.rect(surf, MAGENTA, pygame.Rect(x, rect.centery - 5, 2, 10))
            else:
                for y in (rect.y, rect.bottom - 2):
                    pygame.draw.rect(surf, MAGENTA, pygame.Rect(rect.centerx - 5, y, 10, 2))

    @staticmethod
    def padlock(surf: pygame.Surface, center: tuple[int, int]) -> None:
        cx, cy = center
        pygame.draw.circle(surf, BG, (cx, cy), 6)
        pygame.draw.arc(surf, RED, pygame.Rect(cx - 3, cy - 5, 6, 6), 0, 3.1416, 2)
        pygame.draw.rect(surf, RED, pygame.Rect(cx - 4, cy - 1, 8, 5), border_radius=1)

    def safe(self, surf: pygame.Surface, rect: pygame.Rect, is_open: bool, key: KeyColor | None, hidden_key: bool) -> None:
        """Closed: solid box with latch and dial. Open: hollow box with a raised lid."""
        body = pygame.Rect(rect.x + 3, rect.y + rect.h // 4, rect.w - 6, rect.h - rect.h // 4 - 3)
        if not is_open:
            pygame.draw.rect(surf, SAFE_BODY, body, border_radius=3)
            pygame.draw.rect(surf, SAFE_EDGE, body, 1, border_radius=3)
            latch = pygame.Rect(body.centerx - body.w // 6, body.y - 3, body.w // 3, 4)
            pygame.draw.rect(surf, SAFE_EDGE, latch, border_radius=1)
            pygame.draw.circle(surf, SAFE_EDGE, (body.right - body.w // 4, body.centery), max(2, body.w // 8), 1)
        else:
            pygame.draw.rect(surf, SAFE_INNER, body, border_radius=3)
            pygame.draw.rect(surf, SAFE_BODY, body, 2, border_radius=3)
            lid_y = body.y - max(3, rect.h // 7)
            pygame.draw.line(surf, SAFE_BODY, (body.x + 1, body.y), (body.right - 3, lid_y), 2)
        if key is not None:
            r = max(3, rect.w // 7)
            center = (body.centerx - (body.w // 8 if not is_open else 0), body.centery)
            self.key_diamond(surf, key, center, r)
            if hidden_key:  # true content of a CLOSED safe: debug-only knowledge
                pygame.draw.circle(surf, (225, 225, 230), center, r + 3, 1)

    @staticmethod
    def player(surf: pygame.Surface, center: tuple[int, int], r: int) -> None:
        halo = pygame.Surface((4 * r, 4 * r), pygame.SRCALPHA)
        pygame.draw.circle(halo, (*PLAYER, 60), (2 * r, 2 * r), r + 5)
        surf.blit(halo, (center[0] - 2 * r, center[1] - 2 * r))
        pygame.draw.circle(surf, (250, 250, 250), center, r + 2)
        pygame.draw.circle(surf, PLAYER, center, r)

    # --- column 1: true world -----------------------------------------------------------

    def world(self, surf: pygame.Surface, s: DebugSession) -> None:
        cfg, st = s.config, s.state
        self.text(surf, "TRUE WORLD", (COL1_X, M), MUTED, self.caption)
        self.text(surf, "debug view · includes hidden state", (COL1_X + 92, M + 1), FAINT, self.small)
        for room in ROOM_GRID:
            card = card_rect(room)
            here = room == st.player_room
            self.panel(surf, card, room, border=GOLD if here else BORDER, border_w=2 if here else 1,
                       title_font=self.sans_b, title_color=TEXT if here else MUTED)
            cy = card.y + (HEAD - 18) // 2
            if here:
                self.chip(surf, card.right - CARD_PAD, cy, "PLAYER", GOLD, icon="dot", right=True)
            elif room in s.visited:
                self.chip(surf, card.right - CARD_PAD, cy, "VISITED", GREEN, icon="check", right=True)
            else:
                self.chip(surf, card.right - CARD_PAD, cy, "UNVISITED", FAINT, right=True)
            walls = cfg.walls_by_room.get(room, frozenset())
            for r in range(10):
                for c in range(10):
                    rect = cell_rect(room, (r, c))
                    if (r, c) in walls:
                        self.wall(surf, rect)
                    else:
                        self.floor(surf, rect, r, c)
                        pygame.draw.rect(surf, GRID_LINE, rect, 1)
            x0, y0 = room_origin(room)
            pygame.draw.rect(surf, BORDER, pygame.Rect(x0 - 1, y0 - 1, ROOM_PX + 2, ROOM_PX + 2), 1)

        for door_id, d in cfg.doors.items():
            ds = st.door_states[door_id]
            for ep in (d.endpoint_a, d.endpoint_b):
                rect = cell_rect(ep.room_id, ep.pos)
                self.floor(surf, rect, *ep.pos)
                self.door(surf, rect, d.color, ds.is_open, ep.orientation, ticks=True)
                if ds.is_locked:
                    self.padlock(surf, (rect.right - 5, rect.y + 6))
                ev = st.pending_events.get(door_id)
                if ev is not None:
                    badge = pygame.Rect(rect.x - 2, rect.y - 2, 12, 12)
                    pygame.draw.rect(surf, RED, badge, border_radius=6)
                    self.text(surf, str(ev.countdown), (badge.x + 3, badge.y), BG, self.mono_s)

        for safe_id, sc in cfg.safes.items():
            is_open = st.safe_states[safe_id].is_open
            rect = cell_rect(sc.room_id, sc.pos)
            self.floor(surf, rect, *sc.pos)
            self.safe(surf, rect, is_open, st.stored_key_in_safe(safe_id), not is_open)
            ax, ay = _SIDE_DELTA[sc.access_side]
            if ax:
                bar = pygame.Rect(rect.x if ax < 0 else rect.right - 2, rect.centery - 5, 2, 10)
            else:
                bar = pygame.Rect(rect.centerx - 5, rect.y if ay < 0 else rect.bottom - 2, 10, 2)
            pygame.draw.rect(surf, MAGENTA, bar)

        ground: dict[tuple[RoomId, Coord], list[KeyColor]] = {}
        for color in KEY_ORDER:
            loc = st.key_locations[color]
            if loc.category == "on_ground":
                ground.setdefault((loc.room_id, loc.pos), []).append(color)  # type: ignore[arg-type]
        for (room, pos), colors in ground.items():
            self.keys_in(surf, cell_rect(room, pos), colors, 4)

        # UNKNOWN slots, mapped from the real observe() output, then the window frame.
        obs = s.observation
        pr, pc = st.player_pos
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                pos = (pr + dr, pc + dc)
                if 0 <= pos[0] < 10 and 0 <= pos[1] < 10 and obs.cell(dr, dc).kind == "UNKNOWN":
                    surf.blit(self._unknown_world, cell_rect(st.player_room, pos))
        x0, y0 = room_origin(st.player_room)
        win = pygame.Rect(x0 + (pc - 2) * CELL, y0 + (pr - 2) * CELL, 5 * CELL, 5 * CELL)
        pygame.draw.rect(surf, CYAN, win.clip(pygame.Rect(x0, y0, ROOM_PX, ROOM_PX)), 2, border_radius=3)

        self.player(surf, cell_rect(st.player_room, st.player_pos).center, CELL // 3)

    # --- column 2: agent observation --------------------------------------------------

    def obs_cell(self, surf: pygame.Surface, rect: pygame.Rect, cell: CellObservation) -> None:
        kind = cell.kind
        if kind == "UNKNOWN":
            surf.blit(self._unknown_obs, rect)
        elif kind == "WALL":
            self.wall(surf, rect)
        else:
            pygame.draw.rect(surf, FLOOR_A, rect)
            if kind == "DOOR":
                self.door(surf, rect, cell.door.color, cell.door.is_open, None, ticks=False)  # type: ignore[union-attr]
            elif kind == "SAFE":
                self.safe(surf, rect, cell.safe.is_open, cell.safe.stored_key, False)  # type: ignore[union-attr]
            if cell.has_player:
                self.player(surf, rect.center, OBS_CELL // 5)
            if cell.ground_keys:
                self.keys_in(surf, rect, [c for c in KEY_ORDER if c in cell.ground_keys], 6)
        pygame.draw.rect(surf, GRID_LINE if kind not in ("UNKNOWN", "WALL") else SLATE, rect, 1)

    def observation_panel(self, surf: pygame.Surface, s: DebugSession) -> int:
        self.text(surf, "AGENT OBSERVATION", (COL2_X, M), CYAN, self.caption)
        self.text(surf, "what the agent receives · o_t", (COL2_X + 132, M + 1), FAINT, self.small)
        grid_w = 5 * OBS_CELL
        inv_h = 62
        h = HEAD + 16 + grid_w + P + inv_h + P
        rect = pygame.Rect(COL2_X, BODY_Y, COL2_W, h)
        y = self.panel(surf, rect, "o_t  ·  5×5 local view", accent=CYAN, border=mix(BORDER, CYAN, 0.45))
        obs = s.observation
        ok = s.obs_roundtrip_ok()
        self.chip(surf, rect.right - P, rect.y + 6, "PARSE OK" if ok else "PARSE FAILED", GREEN if ok else RED,
                  icon="check" if ok else None, right=True)

        gx = rect.x + (COL2_W - grid_w) // 2
        gy = y + 6
        for k, d in enumerate(range(-2, 3)):  # offsets relative to the agent
            lab = f"{d:+d}" if d else "0"
            w = self.mono_s.size(lab)[0]
            self.text(surf, lab, (gx + k * OBS_CELL + (OBS_CELL - w) // 2, gy - 13), FAINT, self.mono_s)
            self.text(surf, lab, (gx - w - 8, gy + k * OBS_CELL + OBS_CELL // 2 - 6), FAINT, self.mono_s)
        for i in range(5):
            for j in range(5):
                self.obs_cell(surf, pygame.Rect(gx + j * OBS_CELL, gy + i * OBS_CELL, OBS_CELL, OBS_CELL), obs.local_view[i][j])
        frame = pygame.Rect(gx - 3, gy - 3, grid_w + 6, grid_w + 6)
        pygame.draw.rect(surf, mix(PANEL, CYAN, 0.6), frame, 2, border_radius=4)
        pygame.draw.rect(surf, GOLD, pygame.Rect(gx + 2 * OBS_CELL, gy + 2 * OBS_CELL, OBS_CELL, OBS_CELL), 2)

        # Inventory: three fixed slots.
        inv = pygame.Rect(rect.x + P, gy + grid_w + P, COL2_W - 2 * P, inv_h)
        pygame.draw.rect(surf, PANEL_HEAD, inv, border_radius=6)
        self.text(surf, "Inventory", (inv.x + 10, inv.y + 6), MUTED, self.small_b)
        slot_w = (inv.w - 20 - 2 * 8) // 3
        for k, color in enumerate(KEY_ORDER):
            slot = pygame.Rect(inv.x + 10 + k * (slot_w + 8), inv.y + 24, slot_w, 30)
            have = color in obs.inventory
            if have:
                pygame.draw.rect(surf, PANEL_HI, slot, border_radius=6)
                pygame.draw.rect(surf, mix(PANEL, GREEN, 0.6), slot, 1, border_radius=6)
            else:
                pygame.draw.rect(surf, mix(PANEL, BG, 0.5), slot, border_radius=6)
                pygame.draw.rect(surf, BORDER, slot, 1, border_radius=6)
            self.key_icon(surf, color, (slot.x + 20, slot.centery), 10, ghost=not have)
            self.text(surf, color, (slot.x + 46, slot.centery - 7), TEXT if have else FAINT, self.sans_b if have else self.sans)
        return rect.bottom

    def symbol_lines(self, sym: str, width: int) -> list[str]:
        """Wrap an obs-text symbol at '_' boundaries to fit a tile (the trailing '_' marks continuation)."""
        parts = sym.split("_")
        lines, cur = [], parts[0]
        for part in parts[1:]:
            if self.mono_s.size(cur + "_" + part)[0] <= width:
                cur += "_" + part
            else:
                lines.append(cur + "_")
                cur = part
        return lines + [cur]

    def obs_text_panel(self, surf: pygame.Surface, s: DebugSession, top: int) -> None:
        rect = pygame.Rect(COL2_X, top, COL2_W, BODY_Y + BODY_H - top)
        y = self.panel(surf, rect, "obs-text-v1", accent=CYAN, title_font=self.caption)
        symbols = s.obs_text.split(" ")
        self.chip(surf, rect.right - P, rect.y + 6, f"{len(symbols)} SYMBOLS", CYAN, right=True)
        tile_w = (COL2_W - 2 * P) // 5
        tile_h = (rect.bottom - y - 10 - 24) // 5
        for i in range(5):
            for j in range(5):
                sym = symbols[i * 5 + j]
                t = pygame.Rect(rect.x + P + j * tile_w, y + i * tile_h, tile_w - 3, tile_h - 3)
                bg = SLATE if sym == "UNK" else (WALL if sym == "WALL" else PANEL_HI)
                pygame.draw.rect(surf, bg, t, border_radius=4)
                if i == 2 and j == 2:
                    pygame.draw.rect(surf, GOLD, t, 1, border_radius=4)
                lines = self.symbol_lines(sym, t.w - 6)
                lh = self.mono_s.get_linesize() - 1
                ty = t.y + (t.h - lh * len(lines)) // 2
                color = FAINT if sym in ("UNK", "WALL") else TEXT
                for line in lines:
                    self.text(surf, line, (t.x + 4, ty), color, self.mono_s)
                    ty += lh
        iy = y + 5 * tile_h + 2
        self.text(surf, "#26", (rect.x + P, iy + 3), FAINT, self.mono_s)
        self.text(surf, symbols[25], (rect.x + P + 30, iy + 1), CYAN, self.mono_b)

    # --- column 3: inspector --------------------------------------------------------------

    def kv(self, surf: pygame.Surface, x: int, y: int, key: str, value: str, color=TEXT) -> None:  # type: ignore[no-untyped-def]
        self.text(surf, key, (x, y + 1), FAINT, self.small)
        self.text(surf, value, (x + 62, y), color, self.mono)

    def inspector(self, surf: pygame.Surface, s: DebugSession) -> None:
        st, g, cfg = s.state, s.generation, s.config
        x, w = COL3_X, COL3_W
        self.text(surf, "INSPECTOR", (x, M), MUTED, self.caption)

        # A + B: run info and player state
        run = pygame.Rect(x, BODY_Y, w, HEAD + 10 + 4 * 19 + 30)
        y = self.panel(surf, run, "RUN · PLAYER", accent=GOLD)
        if s.mode == "replay":
            self.chip(surf, run.right - P, run.y + 6, "REPLAY solv-witness-v1", CYAN, right=True)
        else:
            self.chip(surf, run.right - P, run.y + 6, "PLAY", MUTED, right=True)
        lx, rx = x + P, x + w // 2 + 4
        self.kv(surf, lx, y, "seed", str(s.seed))
        self.kv(surf, lx, y + 19, "attempt", str(g.attempt))
        self.kv(surf, lx, y + 38, "walls", " ".join(str(n) for n in g.wall_targets))
        self.kv(surf, lx, y + 57, "time", f"t = {st.time}")
        self.kv(surf, rx, y, "room", st.player_room.replace("_ROOM", ""), GOLD)
        self.kv(surf, rx, y + 19, "position", f"({st.player_pos[0]}, {st.player_pos[1]})", GOLD)
        self.text(surf, "visited", (rx, y + 39), FAINT, self.small)
        for k, room in enumerate(ROOM_GRID):
            box = pygame.Rect(rx + 62 + k * 15, y + 41, 11, 11)
            pygame.draw.rect(surf, GREEN if room in s.visited else PANEL_HI, box, border_radius=2)
        self.text(surf, f"{len(s.visited)}/4", (rx + 62 + 4 * 15 + 4, y + 38), MUTED, self.mono)
        self.kv(surf, rx, y + 57, "actions", str(len(s.actions)))
        by = y + 80
        if s.mode == "replay":
            n = len(s.certificate.actions)
            bar = pygame.Rect(lx, by + 4, 120, 6)
            pygame.draw.rect(surf, PANEL_HI, bar, border_radius=3)
            pygame.draw.rect(surf, CYAN, pygame.Rect(bar.x, bar.y, max(3, bar.w * s.replay_index // max(1, n)), 6), border_radius=3)
            nxt = s.next_replay_action
            self.text(surf, f"{s.replay_index}/{n}   next: {action_label(nxt) if nxt else 'end'}", (bar.right + 10, by), MUTED, self.mono_s)
        else:
            self.text(surf, "manual control · T starts the witness replay", (lx, by), FAINT, self.small)

        # C: doors (true state)
        doors = pygame.Rect(x, run.bottom + 12, w, HEAD + 10 + 5 * 21 + 4)
        y = self.panel(surf, doors, "DOORS · TRUE STATE")
        for door_id in sorted(st.door_states):
            ds, color = st.door_states[door_id], cfg.doors[door_id].color
            pygame.draw.rect(surf, KEY_RGB[color], pygame.Rect(x + P, y + 4, 10, 10), border_radius=2)
            pygame.draw.rect(surf, KEY_EDGE[color], pygame.Rect(x + P, y + 4, 10, 10), 1, border_radius=2)
            self.text(surf, door_id, (x + P + 18, y + 1), TEXT, self.mono)
            cx = x + P + 136
            cx += self.chip(surf, cx, y, "OPEN" if ds.is_open else "CLOSED", GREEN if ds.is_open else MUTED) + 5
            cx += self.chip(surf, cx, y, "LOCKED" if ds.is_locked else "UNLOCKED", RED if ds.is_locked else FAINT) + 5
            ev = st.pending_events.get(door_id)
            if ev is not None:
                self.chip(surf, cx, y, f"relock {ev.countdown}", RED, filled=True)
            y += 21

        # D: safes as three mini cards
        safes = pygame.Rect(x, doors.bottom + 12, w, HEAD + 10 + 44 + 8)
        y = self.panel(surf, safes, "SAFES")
        sw = (w - 2 * P - 2 * 8) // 3
        for k, sid in enumerate(sorted(st.safe_states)):
            card = pygame.Rect(x + P + k * (sw + 8), y, sw, 44)
            pygame.draw.rect(surf, PANEL_HEAD, card, border_radius=6)
            is_open, key = st.safe_states[sid].is_open, st.stored_key_in_safe(sid)
            self.text(surf, sid, (card.x + 8, card.y + 5), TEXT, self.mono_b)
            self.chip(surf, card.right - 6, card.y + 4, "OPEN" if is_open else "CLOSED", GREEN if is_open else MUTED, right=True)
            if key is None:
                self.text(surf, "EMPTY", (card.x + 8, card.y + 26), FAINT, self.small_b)
            else:
                self.key_diamond(surf, key, (card.x + 13, card.y + 32), 5)
                self.text(surf, key.upper() + ("  hidden" if not is_open else ""), (card.x + 24, card.y + 26),
                          TEXT, self.small_b)

        # E: event log
        log = pygame.Rect(x, safes.bottom + 12, w, BODY_Y + BODY_H - safes.bottom - 12)
        y = self.panel(surf, log, "EVENT LOG")
        self.event_log(surf, s, pygame.Rect(x + P, y, w - 2 * P, log.bottom - y - 8))

    def event_log(self, surf: pygame.Surface, s: DebugSession, area: pygame.Rect) -> None:
        y = area.y
        if s.notice:
            self.text(surf, self.fit(f"· {s.notice}", self.small, area.w), (area.x, y), CYAN, self.small)
            y += 18
        entries: list[LogEntry] = s.log[::-1]
        if not entries:
            self.text(surf, "no actions yet", (area.x, y), FAINT, self.small)
            return
        last, older = entries[0], entries[1:]
        color = _KIND_COLOR[last.kind]
        block = pygame.Rect(area.x, y, area.w, 38)
        pygame.draw.rect(surf, PANEL_HI, block, border_radius=6)
        pygame.draw.rect(surf, color, pygame.Rect(block.x, block.y, 3, block.h), border_top_left_radius=6, border_bottom_left_radius=6)
        self.text(surf, f"#{last.step}", (block.x + 10, block.y + 4), FAINT, self.mono_s)
        self.text(surf, last.action, (block.x + 46, block.y + 2), TEXT, self.mono_b)
        self.text(surf, f"t={last.time}", (block.right - 50, block.y + 4), FAINT, self.mono_s)
        self.text(surf, self.fit(" · ".join(last.changes), self.small, block.w - 20), (block.x + 10, block.y + 20), color, self.small)
        y = block.bottom + 6
        for k, e in enumerate(older):
            if y + 15 > area.bottom:
                break
            fade = 0.25 + 0.12 * k
            col = mix(_KIND_COLOR[e.kind], PANEL, min(fade, 0.7))
            pygame.draw.circle(surf, col, (area.x + 4, y + 7), 3)
            self.text(surf, f"#{e.step}", (area.x + 12, y + 1), mix(FAINT, PANEL, min(fade, 0.6)), self.mono_s)
            line = self.fit(f"{e.action}  {' · '.join(e.changes)}", self.small, area.w - 48)
            self.text(surf, line, (area.x + 46, y), col, self.small)
            y += 16

    # --- footer ----------------------------------------------------------------------------

    def footer(self, surf: pygame.Surface, status: str) -> None:
        rect = pygame.Rect(M, FOOTER_Y, WIDTH - 2 * M, FOOTER_H)
        pygame.draw.rect(surf, PANEL, rect, border_radius=RADIUS)
        pygame.draw.rect(surf, BORDER, rect, 1, border_radius=RADIUS)
        rows = [
            [("Arrows", "Move"), ("O", "Open"), ("C", "Close"), ("U", "Unlock"), ("1 2 3", "Pick up"),
             ("Shift+1 2 3", "Drop"), ("Bksp", "Undo"), ("R", "Reset")],
            [("T", "Witness replay"), ("Space", "Step"), ("B", "Back"), ("E", "To end"), ("[ ]", "Prev/next seed"),
             ("G", "Go to seed"), ("F12", "Screenshot"), ("Esc", "Quit")],
        ]
        y = rect.y + 10
        for row in rows:
            x = rect.x + P
            for key, label in row:
                x += self.keycap(surf, x, y, key) + 6
                x += self.text(surf, label, (x, y + 2), MUTED, self.small).w + 16
            y += 23
        legend = ("legend:  red dot = player   ·   magenta bar = access side   ·   padlock = locked (hidden from agent)"
                  "   ·   white ring = closed-safe content (hidden)   ·   hatched = UNKNOWN in o_t   ·   cyan frame = observation window")
        self.text(surf, self.fit(legend, self.small, rect.w - 2 * P), (rect.x + P, y + 2), FAINT, self.small)
        if status:
            img = self.sans_b.render(self.fit(status, self.sans_b, 380), True, GOLD)
            surf.blit(img, (rect.right - P - img.get_width(), rect.y + 12))

    def draw(self, surf: pygame.Surface, s: DebugSession, status: str = "") -> None:
        surf.fill(BG)
        self.world(surf, s)
        bottom = self.observation_panel(surf, s)
        self.obs_text_panel(surf, s, bottom + G)
        self.inspector(surf, s)
        self.footer(surf, status)
