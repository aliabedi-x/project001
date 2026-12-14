# PROJECT WESTWORLD — PROJECT 001

# Observation Text Grammar `obs-text-v1`

**Status:** Draft for freezing (spec §12, "Observation serialization"). Not yet implemented.
**Scope:** How one `Observation` (`microworld/observation.py`) becomes one canonical text string.
**Out of scope:** Trajectory framing (how observations and actions interleave in an episode), action tokens, and dataset layout. Those belong to the dataset phase.

## 1. Required properties

Let `S` be the serializer.

1. **Function of the observation only.** `O(s_a) = O(s_b) ⇒ S(O(s_a)) = S(O(s_b))`. `S` reads only the `Observation`; it never sees `WorldState` or `WorldConfig`.
2. **Injective.** Distinct observations give distinct strings, so `S` has an exact inverse `S⁻¹` (a parser) on its image. This is stronger than property 1 and makes round-trip tests possible: `S⁻¹(S(o)) = o`. The parser is defined only on strings that are serializations of valid observations; every other string is rejected (§7).
3. **Order-free inputs, fixed output order.** The output never depends on `set`, `frozenset` or `dict` iteration order. Every ordering in this grammar is written down below.
4. **No leakage.** The vocabulary contains no token for a door or safe id, a room id, an absolute coordinate, `is_locked`, a pending event or countdown, or a closed safe's contents. Such a token cannot be produced, because it does not exist.
5. **Fixed length.** Every observation is exactly 26 **grammar symbols**: 25 cell symbols and 1 inventory symbol.
6. **Grammar symbols are not model token IDs.** This document defines grammar symbols, written as text strings such as `DOOR_GRAY_CLOSED`. The one-to-one mapping from each of the 37 symbols to a dedicated model token ID is defined in the later Tokenization stage. The atomic-tokenization property (§2) holds only if that mapping gives every symbol its own single ID. A generic subword tokenizer (for example BPE) applied to the text would split `DOOR_GRAY_CLOSED` into pieces and could share a `GRAY` piece with `FLOOR_GRAY`. That would silently turn this grammar into a compositional encoding and invalidate the atomic claim.

In the rest of this document "token" means grammar symbol unless stated otherwise.

## 2. Decisions

| Decision | Choice |
|---|---|
| Cell tokenization | **Atomic**: one token per complete cell state |
| Inventory tokenization | Atomic: one token per inventory subset |
| Canonical color order | **`black`, `white`, `gray`** |
| Window traversal | Row-major: offset row `-2 … +2`, and within a row offset column `-2 … +2` |
| Token separator | One ASCII space (U+0020) |
| Row separator | None (rows are implied by position) |
| Case | Uppercase ASCII letters and `_` only |

### Representation hypothesis RH-1 (to be tested, not a result)

**Fact about the format.** With atomic IDs (property 6), `DOOR_GRAY_CLOSED`, `SAFE_OPEN_GRAY` and `FLOOR_GRAY` share no sub-token. The input format does not directly expose that a gray key and a gray door have the same color; any such relation must be learned from co-occurrence and transition outcomes.

**Hypothesis RH-1.** Because the shared color feature is not given in the input, atomic tokenization makes the gray-key/gray-door compositional test (spec §11.1) harder than a compositional tokenization would, all else held fixed.

**Status.** RH-1 is a plausible expectation, not an empirical finding. It may fail: for example, the model may learn shared color embeddings from data, or the effect may depend on data volume or model size. It must not be stated as a conclusion.

**How it would be tested.** As a tokenization ablation (spec §11.3 item 5): a compositional variant would be a separate, named grammar (for example `obs-text-v1c`) and compared at matched model size, token budget, data and seeds, with the expected direction recorded in `preregistration.md` before the run. A variant is never a silent change to this grammar.

## 3. Vocabulary (37 tokens)

### 3.1 Cell tokens (29)

These enumerate exactly the 29 valid `CellObservation` values the data model accepts (checked by enumeration).

| Cell state | Token(s) | Count |
|---|---|---|
| Occluded in-bounds cell | `UNK` | 1 |
| Visible wall, or out-of-bounds slot | `WALL` | 1 |
| Floor, no player | `FLOOR`, `FLOOR_<colors>` | 8 |
| Floor with the player | `FLOOR_P`, `FLOOR_P_<colors>` | 8 |
| Door | `DOOR_<COLOR>_OPEN`, `DOOR_<COLOR>_CLOSED` | 6 |
| Closed safe | `SAFE_CLOSED` | 1 |
| Open safe | `SAFE_OPEN_EMPTY`, `SAFE_OPEN_<COLOR>` | 4 |

`<COLOR>` is one of `BLACK`, `WHITE`, `GRAY`.
`<colors>` is a non-empty subset of ground-key colors, written in canonical order and joined by `_`: `BLACK`, `WHITE`, `GRAY`, `BLACK_WHITE`, `BLACK_GRAY`, `WHITE_GRAY`, `BLACK_WHITE_GRAY`. For example, the player standing on the gray and black keys is `FLOOR_P_BLACK_GRAY`, never `FLOOR_P_GRAY_BLACK`.

The full list:

```
UNK  WALL
FLOOR  FLOOR_BLACK  FLOOR_WHITE  FLOOR_GRAY
FLOOR_BLACK_WHITE  FLOOR_BLACK_GRAY  FLOOR_WHITE_GRAY  FLOOR_BLACK_WHITE_GRAY
FLOOR_P  FLOOR_P_BLACK  FLOOR_P_WHITE  FLOOR_P_GRAY
FLOOR_P_BLACK_WHITE  FLOOR_P_BLACK_GRAY  FLOOR_P_WHITE_GRAY  FLOOR_P_BLACK_WHITE_GRAY
DOOR_BLACK_OPEN  DOOR_BLACK_CLOSED  DOOR_WHITE_OPEN  DOOR_WHITE_CLOSED
DOOR_GRAY_OPEN  DOOR_GRAY_CLOSED
SAFE_CLOSED  SAFE_OPEN_EMPTY  SAFE_OPEN_BLACK  SAFE_OPEN_WHITE  SAFE_OPEN_GRAY
```

Notes:

- **Door:** color and open/closed only. A locked closed door and an unlocked closed door of the same color are both `DOOR_<COLOR>_CLOSED`.
- **Closed safe:** always `SAFE_CLOSED`, whatever it holds. There is no closed-safe token that carries a color.
- **`UNK` vs `FLOOR`:** different tokens. `UNK` is never written for a visible empty cell, and `FLOOR` is never written for an occluded one.
- **`WALL` for out of bounds:** out-of-bounds slots and visible in-bounds walls use the same token, as spec §9.1 requires.

### 3.2 Inventory tokens (8)

One token per subset of carried keys, colors in canonical order:

```
INV_NONE  INV_BLACK  INV_WHITE  INV_GRAY
INV_BLACK_WHITE  INV_BLACK_GRAY  INV_WHITE_GRAY  INV_BLACK_WHITE_GRAY
```

The `INV_` prefix keeps inventory tokens disjoint from cell tokens, so a token's role never depends on its position alone.

## 4. Grammar (EBNF)

```ebnf
observation = cell , 24 * ( " " , cell ) , " " , inventory ;   (* 26 tokens *)

cell        = "UNK" | "WALL" | floor | door | safe ;
floor       = "FLOOR" , [ "_P" ] , [ "_" , colors ] ;
door        = "DOOR_" , COLOR , ( "_OPEN" | "_CLOSED" ) ;
safe        = "SAFE_CLOSED" | "SAFE_OPEN_EMPTY" | "SAFE_OPEN_" , COLOR ;
inventory   = "INV_NONE" | "INV_" , colors ;

colors      = "BLACK" , [ "_WHITE" ] , [ "_GRAY" ]
            | "WHITE" , [ "_GRAY" ]
            | "GRAY" ;
COLOR       = "BLACK" | "WHITE" | "GRAY" ;
```

The `colors` rule only allows canonical order, so a non-canonical string such as `FLOOR_GRAY_BLACK` is not in the language. The string has no leading or trailing whitespace and no newline.

### Position of each slot

Token index `i` (0-based) for `i < 25` is the window slot at offset

```
d_row = i // 5 - 2,   d_col = i % 5 - 2
```

relative to the player. Index 12 is always the player's cell, so token 12 always starts with `FLOOR_P`. Token 25 is the inventory.

## 5. Mapping from the data model

| `CellObservation` | Token |
|---|---|
| `kind="UNKNOWN"` | `UNK` |
| `kind="WALL"` | `WALL` |
| `kind="FLOOR"`, `has_player`, `ground_keys` | `FLOOR` + (`_P` if `has_player`) + (`_` + canonical colors if `ground_keys`) |
| `kind="DOOR"`, `door=DoorView(c, o)` | `DOOR_` + `c.upper()` + (`_OPEN` if `o` else `_CLOSED`) |
| `kind="SAFE"`, `safe=SafeView(False, None)` | `SAFE_CLOSED` |
| `kind="SAFE"`, `safe=SafeView(True, None)` | `SAFE_OPEN_EMPTY` |
| `kind="SAFE"`, `safe=SafeView(True, c)` | `SAFE_OPEN_` + `c.upper()` |

| `Observation.inventory` | Token |
|---|---|
| empty | `INV_NONE` |
| non-empty | `INV_` + canonical colors |

Canonical colors are produced by filtering the fixed tuple `("black", "white", "gray")` by membership, never by iterating the set.

## 6. Worked examples

### 6.1 Player near a corner

Player at room position `(0, 1)`, carrying the white key. A gray door endpoint at `(1, 0)` is closed (and possibly locked). The black and gray keys lie on the player's cell. A wall at `(1, 2)` hides `(2, 3)`. Everything else in range is floor.

Window (rows are offsets −2 … +2), produced by the real `observe()`:

```
WALL  WALL              WALL                WALL   WALL
WALL  WALL              WALL                WALL   WALL
WALL  FLOOR             FLOOR_P_BLACK_GRAY  FLOOR  FLOOR
WALL  DOOR_GRAY_CLOSED  FLOOR               WALL   UNK
WALL  FLOOR             FLOOR               UNK    UNK
```

Serialized (one line):

```
WALL WALL WALL WALL WALL WALL WALL WALL WALL WALL WALL FLOOR FLOOR_P_BLACK_GRAY FLOOR FLOOR WALL DOOR_GRAY_CLOSED FLOOR WALL UNK WALL FLOOR FLOOR UNK UNK INV_WHITE
```

Why the three `UNK` slots are hidden by wall `(1,2)` (open-slab intervals on `u`):

| Target | Ray `X(u)` from `(0,1)` | Row slab of `(1,2)` | Column slab of `(1,2)` | Overlap |
|---|---|---|---|---|
| `(1,3)` | `(u, 1+2u)` | `(1/2, 3/2)` | `(1/4, 3/4)` | `(1/2, 3/4)` → `UNK` |
| `(2,2)` | `(2u, 1+u)` | `(1/4, 3/4)` | `(1/2, 3/2)` | `(1/2, 3/4)` → `UNK` |
| `(2,3)` | `(2u, 1+2u)` | `(1/4, 3/4)` | `(1/4, 3/4)` | `(1/4, 3/4)` → `UNK` (through the center, like O7) |

The door endpoint does not hide `(2,0)` because only walls occlude (spec §9.2).

### 6.2 Hidden state does not change the string

The same position with the door unlocked, any pending countdown, a different key behind `(1,2)`, or a different key inside any closed safe gives exactly the same 26 tokens.

### 6.3 Open and closed safes

A visible open safe holding the black key is `SAFE_OPEN_BLACK`; after the key is picked up it becomes `SAFE_OPEN_EMPTY` and the inventory token gains `BLACK`. A visible closed safe is `SAFE_CLOSED` both before and after anything is stored in it.

## 7. Parsing: two-phase validation

The EBNF describes the *shape* of a string, not whether it is a valid observation. Strings like these match the EBNF but are semantically invalid:

- `FLOOR_P` at index 10 instead of the center index 12.
- Two cells containing `FLOOR_P`.
- The black key visible in two different cells (for example `FLOOR_BLACK` and `SAFE_OPEN_BLACK`).
- The white key both carried (`INV_WHITE`) and visible on the ground (`FLOOR_WHITE`).

The parser therefore runs two phases and raises an error at the first failure:

1. **Syntactic validation.** The string has no leading/trailing whitespace and no character other than `A–Z`, `_` and single spaces; it splits on single spaces into exactly 26 symbols; symbols 0–24 are in the cell vocabulary and symbol 25 is in the inventory vocabulary. Each symbol is looked up in a fixed symbol-to-value table (the inverse of §5); it is never parsed by splitting on `_`.
2. **Semantic validation.** Build `CellObservation` values and one `Observation` from the decoded values. The existing invariants in `CellObservation.__post_init__` and `Observation.__post_init__` decide validity; the parser does not duplicate them. They already reject all four examples above (player only at the center and exactly once; each key color visible at most once; no key both carried and visible).

**Scope of the guarantee.** A parsed string is a valid `Observation` under the data model. That is not the same as being *realizable* by some world state (for example, a 5×5 view of walls that no generated map could produce). Realizability is not checked by the parser.

## 8. Acceptance tests for the serializer

1. **Vocabulary closure.** All 29 valid cells map to 29 distinct cell tokens; all 8 inventories map to 8 distinct inventory tokens; cell and inventory vocabularies are disjoint.
2. **Grammar.** Every output has 26 space-separated tokens, token 12 starts with `FLOOR_P`, token 25 starts with `INV_`, and the string matches the EBNF.
3. **Round trip.** `parse(serialize(o)) == o` for the examples above and for observations from many random reachable states; `serialize(parse(t)) == t` for those strings.
4. **Order independence.** Building the same `Observation` from sets constructed in different insertion orders gives the same string.
5. **Non-leakage, end to end.** The paired hidden-state fixtures in `tests/test_observe.py` give identical strings, not only identical `Observation` objects. No token contains a digit.
6. **Frozen vocabulary.** A test pins the exact 37-token vocabulary, so any change to it fails loudly and requires a new grammar version.
7. **Golden example.** A test builds the world of §6.1 and asserts that `serialize(observe(config, state))` equals the documented string character for character, so the example and the implementation cannot silently drift apart.
8. **Parser rejection.** Syntactically invalid strings (wrong count, unknown symbol, non-canonical `FLOOR_GRAY_BLACK`, inventory symbol in a cell position, double spaces, trailing whitespace) and each semantically invalid example in §7 raise an error.

## 9. Versioning

This grammar is identified as `obs-text-v1`. The identifier is recorded with every generated dataset. Any change to tokens, order, separators or length is a new version; it must never be edited in place once a dataset has been generated with it.
