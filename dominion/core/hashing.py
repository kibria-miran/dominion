"""Canonical deterministic state hashing for golden/determinism tests."""

from __future__ import annotations

import hashlib
import json


def canonical_payload(state) -> str:
    return json.dumps(state.to_dict(), sort_keys=True, separators=(",", ":"),
                      default=repr, ensure_ascii=True)


def hash_state(state) -> str:
    return hashlib.sha256(canonical_payload(state).encode("utf-8")).hexdigest()
