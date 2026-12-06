"""Fail-closed constrained decoding for the learned parser's op surface.

Adapted from `mercy_model_v3/src/mercy_model_v3/arm_b_decode.py` (the Arm-B
envelope decoder): a character-level FSM compiled from a grammar, crossed with
a token trie over the vocabulary, so every emission step masks exactly the
tokens that cannot continue a valid op. There is NO unconstrained fallback —
any inconsistency raises :class:`OpDecodeError` (fail-closed). This is the
honesty guarantee the preregistration's Gate G3 rests on: the parser
structurally cannot emit a malformed op.

What was kept from Arm-B: the literal-chain / options-trie FSM core, the
compile-time dead-end validation, the byte-vocab token trie, and the
``allowed_token_ids`` / ``advance`` discipline. What was stripped: the
envelope/utf8-span machinery, the Qwen BPE vocab loader (this model is
byte-level, one token per byte plus EOS), and the numeric node (the op
surface has no numeric fields — frequency is an enum).

Differences forced by this grammar: free-text fields (key/value/surface) need
arbitrary characters up to a cap, which Arm-B never had, so :class:`_TextNode`
is new. It stays a finite DAG by carrying its emitted-length in the state, so
the Arm-B cycle/dead-end validator runs unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple


class OpDecodeError(RuntimeError):
    """Constrained decoding could not continue; never falls back to free sampling."""


#: The canonical op surface is ASCII-only; multi-byte tokens can never
#: continue it (same invariant as Arm-B's canonical text).
_TEXT_ALPHABET = "".join(chr(c) for c in range(0x20, 0x7F) if chr(c) not in "\t")


# ---------------------------------------------------------------------------
# Character-level FSM
# ---------------------------------------------------------------------------


class _Node:
    """One character-level FSM state; transitions map a character to a state."""

    __slots__ = ()

    def transitions(self) -> Mapping[str, "_Node"]:
        raise NotImplementedError


@dataclass(frozen=True, slots=True, eq=False)
class _LiteralNode(_Node):
    edges: Mapping[str, _Node]

    def transitions(self) -> Mapping[str, _Node]:
        return self.edges


#: The single accepting state.
_TERMINAL = _LiteralNode({})


def _chain(text: str, rest: _Node) -> _Node:
    node = rest
    for char in reversed(text):
        node = _LiteralNode({char: node})
    return node


def _options_trie(options: Sequence[Tuple[str, _Node]]) -> _Node:
    """Merge literal options (enum domains) into one character trie."""

    groups: Dict[str, List[Tuple[str, _Node]]] = {}
    for text, node in options:
        if not text:
            raise OpDecodeError("grammar literals must be non-empty")
        groups.setdefault(text[0], []).append((text[1:], node))
    return _LiteralNode({char: _options_trie_rest(group) for char, group in groups.items()})


def _options_trie_rest(group: Sequence[Tuple[str, _Node]]) -> _Node:
    edges: Dict[str, _Node] = {}
    longer: Dict[str, List[Tuple[str, _Node]]] = {}
    for rest, node in group:
        if rest == "":
            for char, child in node.transitions().items():
                if char in edges:
                    raise OpDecodeError("ambiguous grammar continuation")
                edges[char] = child
        else:
            longer.setdefault(rest[0], []).append((rest[1:], node))
    for char, sub_group in longer.items():
        if char in edges:
            raise OpDecodeError("ambiguous grammar continuation")
        edges[char] = _options_trie_rest(sub_group)
    return _LiteralNode(edges)


def _union(nodes: Sequence[_Node]) -> _Node:
    edges: Dict[str, _Node] = {}
    for node in nodes:
        for char, child in node.transitions().items():
            if char in edges:
                raise OpDecodeError("ambiguous grammar branch")
            edges[char] = child
    return _LiteralNode(edges)


class _TextNode(_Node):
    """A free-text run of ``[min_len, max_len]`` alphabet chars, then a
    terminator. The emitted length is part of the state, so the graph stays a
    finite DAG and the standard validator applies. Terminator transitions are
    only offered once ``min_len`` is satisfied."""

    __slots__ = ("_length", "_min_len", "_max_len", "_on_terminator", "_cached_child")

    def __init__(self, length: int, min_len: int, max_len: int, on_terminator: Mapping[str, _Node]):
        self._length = length
        self._min_len = min_len
        self._max_len = max_len
        self._on_terminator = on_terminator
        self._cached_child: Optional[_Node] = None

    def transitions(self) -> Mapping[str, _Node]:
        edges: Dict[str, _Node] = {}
        if self._length >= self._min_len:
            edges.update(self._on_terminator)
        if self._length < self._max_len:
            if self._cached_child is None:
                self._cached_child = _TextNode(
                    self._length + 1, self._min_len, self._max_len, self._on_terminator
                )
            for char in _TEXT_ALPHABET:
                edges[char] = self._cached_child
        return edges


def _text_field(min_len: int, max_len: int, terminators: Mapping[str, _Node]) -> _Node:
    if not terminators:
        raise OpDecodeError("a text field needs at least one terminator")
    return _TextNode(0, min_len, max_len, terminators)


# ---------------------------------------------------------------------------
# Compile-time validation (unchanged from Arm-B: no cycles, no dead ends)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FSMValidation:
    """Compile-time dead-end assertion report."""

    states_enumerated: int
    truncated: bool


def _validate_fsm(start: _Node, max_states: int) -> FSMValidation:
    color: Dict[int, int] = {}  # 1 = on stack, 2 = done
    stack: List[Tuple[_Node, bool]] = [(start, False)]
    enumerated = 0
    truncated = False
    while stack:
        node, processed = stack.pop()
        node_id = id(node)
        if processed:
            color[node_id] = 2
            continue
        state = color.get(node_id, 0)
        if state == 2:
            continue
        if state == 1:
            raise OpDecodeError("compiled FSM contains a cycle")
        color[node_id] = 1
        enumerated += 1
        if enumerated > max_states:
            truncated = True
            break
        edges = node.transitions()
        if node is not _TERMINAL and not edges:
            raise OpDecodeError("compiled FSM contains a dead-end state")
        stack.append((node, True))
        for child in edges.values():
            child_color = color.get(id(child), 0)
            if child_color == 1:
                raise OpDecodeError("compiled FSM contains a cycle")
            if child_color == 0:
                stack.append((child, False))
    return FSMValidation(states_enumerated=enumerated, truncated=truncated)


# ---------------------------------------------------------------------------
# Byte vocabulary and token trie
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ByteVocab:
    """Byte-level vocabulary: token ids 0..255 are the single bytes, plus one
    EOS id. This is the whole tokenizer — the narrow domain buys us freedom
    from BPE (preregistration §6)."""

    eos_token_id: int = 256

    @property
    def vocab_size(self) -> int:
        return 257

    def token_bytes(self, token_id: int) -> bytes:
        if 0 <= token_id < 256:
            return bytes((token_id,))
        if token_id == self.eos_token_id:
            return b""
        raise OpDecodeError(f"unknown token id: {token_id}")

    def encode_text(self, text: str) -> List[int]:
        """UTF-8 bytes. The vocabulary is byte-level 0..255, so every UTF-8 byte
        is already representable — an ASCII restriction here bought nothing and
        cost real rows: 11 frozen B2 utterances and 15 corpus rows carry U+2019
        or U+2014 (ordinary LLM output), and they crashed training at step 0 and
        the first neural eval. See the 2026-08-11 note in `serialize.py`.

        The CANONICAL OP SURFACE stays ASCII — `ops_grammar._clean_text` enforces
        it on every field and `serialize.render_target` asserts it — so the
        decoder's FSM and its `bytes.decode("ascii")` are unaffected. Only the
        conditioning side (someone's actual words) may now be non-ASCII."""
        return list(text.encode("utf-8"))


class _TrieNode:
    __slots__ = ("children", "token_id")

    def __init__(self) -> None:
        self.children: Dict[int, "_TrieNode"] = {}
        self.token_id: Optional[int] = None


def _build_trie(vocab: ByteVocab) -> _TrieNode:
    root = _TrieNode()
    for token_id in range(256):
        node = root
        for byte in vocab.token_bytes(token_id):
            node = node.children.setdefault(byte, _TrieNode())
        node.token_id = token_id
    return root


# ---------------------------------------------------------------------------
# Compiled decoder
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class CompiledOpsDecoder:
    """The compiled op-grammar FSM plus the byte-token trie."""

    vocab: ByteVocab
    initial_state: _Node
    trie_root: _TrieNode
    validation: FSMValidation

    @property
    def terminal_state(self) -> _Node:
        return _TERMINAL

    def is_terminal(self, state: _Node) -> bool:
        return state is _TERMINAL

    def allowed_token_ids(self, state: _Node) -> frozenset:
        """Tokens whose byte text is a valid FSM continuation from ``state``."""

        if state is _TERMINAL:
            return frozenset({self.vocab.eos_token_id})
        allowed: set = set()
        stack: List[Tuple[_TrieNode, _Node]] = [(self.trie_root, state)]
        while stack:
            trie_node, fsm_node = stack.pop()
            if trie_node.token_id is not None:
                allowed.add(trie_node.token_id)
            edges = fsm_node.transitions()
            for byte, child in trie_node.children.items():
                if byte >= 128:
                    continue
                next_state = edges.get(chr(byte))
                if next_state is not None:
                    stack.append((child, next_state))
        return frozenset(allowed)

    def advance(self, state: _Node, token_id: int) -> _Node:
        """Consume one token, raising :class:`OpDecodeError` if it is not a continuation."""

        if token_id == self.vocab.eos_token_id:
            if state is _TERMINAL:
                return _TERMINAL
            raise OpDecodeError("end-of-sequence is only valid at a completed op")
        data = self.vocab.token_bytes(token_id)
        if not data:
            raise OpDecodeError(f"unknown token id: {token_id}")
        node = state
        for byte in data:
            if byte >= 128:
                raise OpDecodeError(f"token {token_id} leaves the canonical ASCII surface")
            next_node = node.transitions().get(chr(byte))
            if next_node is None:
                raise OpDecodeError(f"token {token_id} is not a valid FSM continuation")
            node = next_node
        return node


def compile_ops_decoder(start: _Node, *, max_validation_states: int = 1_000_000) -> CompiledOpsDecoder:
    """Compile the op-grammar FSM and assert dead-end freedom."""

    validation = _validate_fsm(start, max_states=max_validation_states)
    if validation.truncated:
        raise OpDecodeError("op grammar exceeded the validation budget — it should be small")
    vocab = ByteVocab()
    return CompiledOpsDecoder(
        vocab=vocab,
        initial_state=start,
        trie_root=_build_trie(vocab),
        validation=validation,
    )


def greedy_decode(
    decoder: CompiledOpsDecoder,
    logits_fn: Callable[[List[int]], Sequence[float]],
    *,
    max_tokens: int = 512,
) -> str:
    """Greedy constrained decode. ``logits_fn`` maps the emitted prefix (token
    ids, not including any BOS) to a score vector of ``vocab_size`` floats.
    Returns the canonical op text. Fail-closed: any inconsistency raises
    :class:`OpDecodeError`; there is no free-sampling fallback."""

    state = decoder.initial_state
    prefix: List[int] = []
    for _ in range(max_tokens):
        allowed = decoder.allowed_token_ids(state)
        if not allowed:
            raise OpDecodeError("constrained decode reached a state with no valid continuation")
        logits = logits_fn(prefix)
        if len(logits) != decoder.vocab.vocab_size:
            raise OpDecodeError(
                f"logits vector has size {len(logits)}, expected {decoder.vocab.vocab_size}"
            )
        token_id = max(allowed, key=lambda t: logits[t])
        state = decoder.advance(state, token_id)
        if token_id == decoder.vocab.eos_token_id:
            text = bytes(prefix).decode("ascii")
            # the grammar's terminating newline is framing, not content
            return text[:-1] if text.endswith("\n") else text
        prefix.append(token_id)
    raise OpDecodeError(f"constrained decode exceeded {max_tokens} tokens")
