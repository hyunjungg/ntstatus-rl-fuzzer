"""NTSTATUS helpers: human reference classes (rule baseline / potential Phi only)
and the status vocabulary used as policy input (research.md §4.2 2-1).

The policy never sees the human classes; it only sees vocab token ids.
"""
import json

# ---------------------------------------------------------------------------
# Human reference classification (research.md §4.2 2-2). NOT a policy input.
# ---------------------------------------------------------------------------
VAL_HANDLE = "VAL_HANDLE"
VAL_POINTER = "VAL_POINTER"
VAL_LENGTH = "VAL_LENGTH"
VAL_PARAM = "VAL_PARAM"
VAL_INFOCLASS = "VAL_INFOCLASS"
SUCCESS = "SUCCESS"
OTHER = "OTHER"

HUMAN_CLASS_CODES = {
    VAL_HANDLE: {0xC0000008, 0xC0000024},
    VAL_POINTER: {0xC0000005, 0x80000002},
    VAL_LENGTH: {0xC0000004, 0xC0000023, 0x80000005},
    VAL_PARAM: {0xC000000D} | set(range(0xC00000EF, 0xC00000FA + 1)),
    VAL_INFOCLASS: {0xC0000003},
}
_CODE_TO_CLASS = {c: k for k, codes in HUMAN_CLASS_CODES.items() for c in codes}
VAL_CLASSES = (VAL_HANDLE, VAL_POINTER, VAL_LENGTH, VAL_PARAM, VAL_INFOCLASS)

STATUS_INVALID_PARAMETER_1 = 0xC00000EF
STATUS_INVALID_PARAMETER_12 = 0xC00000FA


def nt_success(value):
    return value is not None and (value & 0xC0000000) in (0x00000000, 0x40000000)


def human_class(value):
    """Human reference class of a raw 32-bit NTSTATUS (None = no return)."""
    if value is None:
        return None
    if nt_success(value):
        return SUCCESS
    return _CODE_TO_CLASS.get(value, OTHER)


def is_val_failure(value):
    return human_class(value) in VAL_CLASSES


def invalid_parameter_index(value):
    """N for STATUS_INVALID_PARAMETER_N (1..12), else 0."""
    if value is not None and STATUS_INVALID_PARAMETER_1 <= value <= STATUS_INVALID_PARAMETER_12:
        return value - STATUS_INVALID_PARAMETER_1 + 1
    return 0


# ---------------------------------------------------------------------------
# Vocabulary (policy input)
# ---------------------------------------------------------------------------
PAD = "PAD"              # call never executed in this episode / unknown
NO_RETURN = "NO_RETURN"  # crash / exception inside the syscall
WIN32K_RAW = "WIN32K_RAW"
UNSEEN = "UNSEEN"        # placeholder token when no bucket fits (should not happen)

SPECIAL_TOKENS = [PAD, NO_RETURN, WIN32K_RAW, UNSEEN]


def bucket_name(value):
    sev = (value >> 30) & 0x3
    fac = (value >> 16) & 0xFFF
    return "BKT_%d_%03x" % (sev, fac)


class StatusVocab:
    """Maps (table, raw value) -> token id.

    Built once from pilot data (status_vocab.json) and never rebuilt; codes not in
    the vocab map to their severity x facility bucket token. Buckets are created
    for all 4 severities x observed facilities at build time; an unseen facility at
    run time maps to the severity-only bucket BKT_<sev>_***.
    """

    def __init__(self, codes, buckets, meta=None):
        self.tokens = list(SPECIAL_TOKENS)
        self.codes = [int(c) for c in codes]
        self.tokens += ["0x%08X" % c for c in self.codes]
        bset = list(dict.fromkeys(list(buckets) + ["BKT_%d_***" % s for s in range(4)]))
        self.tokens += bset
        self.index = {t: i for i, t in enumerate(self.tokens)}
        self._code_idx = {c: self.index["0x%08X" % c] for c in self.codes}
        self.meta = meta or {}

    def __len__(self):
        return len(self.tokens)

    def token(self, table, value, returned=True):
        """table: 'nt'|'win32k' or 0|1; value: int or None (no return); returned unused if value None."""
        if value is None:
            return self.index[NO_RETURN]
        if table in ("win32k", 1):
            return self.index[WIN32K_RAW]
        i = self._code_idx.get(value)
        if i is not None:
            return i
        b = self.index.get(bucket_name(value))
        if b is not None:
            return b
        return self.index["BKT_%d_***" % ((value >> 30) & 0x3)]

    @property
    def pad(self):
        return self.index[PAD]

    def to_json(self):
        return {"codes": ["0x%08X" % c for c in self.codes],
                "buckets": [t for t in self.tokens if t.startswith("BKT_") and not t.endswith("***")],
                "meta": self.meta}

    def save(self, path):
        with open(path, "w") as f:
            json.dump(self.to_json(), f, indent=1)

    @staticmethod
    def load(path):
        with open(path) as f:
            d = json.load(f)
        return StatusVocab([int(c, 16) for c in d["codes"]], d.get("buckets", []), d.get("meta"))

    @staticmethod
    def build(code_counts, coverage=0.95, max_codes=64, forced_codes=(), meta=None):
        """code_counts: {raw_value: count} over NT (non-win32k) returned calls."""
        total = sum(code_counts.values()) or 1
        ranked = sorted(code_counts.items(), key=lambda kv: -kv[1])
        chosen, acc = [], 0
        for code, cnt in ranked:
            if acc / total >= coverage or len(chosen) >= max_codes:
                break
            chosen.append(code)
            acc += cnt
        covered = acc / total
        truncated = len(chosen) >= max_codes and covered < coverage
        for c in forced_codes:
            if c not in chosen:
                chosen.append(c)
        rest = [c for c, _ in ranked if c not in set(chosen)]
        buckets = sorted({bucket_name(c) for c in rest})
        m = dict(meta or {})
        m.update(total_calls=total, distinct_codes=len(code_counts), individual_codes=len(chosen),
                 covered_by_topk=covered, truncated_at_max=truncated, coverage_target=coverage)
        return StatusVocab(chosen, buckets, m)


def default_bootstrap_vocab():
    """Placeholder vocab used before the pilot (smoke tests only): rule codes + buckets only."""
    forced = sorted({c for codes in HUMAN_CLASS_CODES.values() for c in codes} | {0x00000000})
    return StatusVocab(forced, [], {"note": "bootstrap vocab (pre-pilot) — not for experiments"})


def rule_forced_codes():
    """Codes the rule baseline uses; always individual tokens (research.md §4.2 2-1)."""
    return sorted({c for codes in HUMAN_CLASS_CODES.values() for c in codes})
