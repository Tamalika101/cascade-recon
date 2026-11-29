"""The matching funnel: four pluggable layers, strongest evidence first.

Each layer only sees transactions earlier layers left unmatched. A layer can
match, suggest (for a person to confirm), or mark items ambiguous so later
layers won't auto-match them. Ambiguity is never guessed away.

To add a layer (the future plugin slot), subclass Layer, give it a unique
`name`, decorate it with @register_layer and add its name to MatchConfig.layers.
"""
from __future__ import annotations

from collections import defaultdict
from math import comb
from typing import Iterable

from .models import (LAYER_COMBINATION, LAYER_EXACT, LAYER_FUZZY, LAYER_REFERENCE,
                     Match, MatchConfig, Suggestion, Transaction)
from .text import clean, similarity

LAYER_REGISTRY: dict[str, type["Layer"]] = {}


def register_layer(cls: type["Layer"]) -> type["Layer"]:
    if not cls.name:
        raise ValueError("a layer needs a name")
    LAYER_REGISTRY[cls.name] = cls
    return cls


# ---------------------------------------------------------------------------
# Shared state passed through the funnel
# ---------------------------------------------------------------------------


class MatchState:
    def __init__(self, bank: list[Transaction], ledger: list[Transaction], cfg: MatchConfig):
        self.cfg = cfg
        self.bank = sorted(bank, key=lambda t: t.source_row)
        self.ledger = sorted(ledger, key=lambda t: t.source_row)
        self.by_id = {t.id: t for t in self.bank + self.ledger}
        self.unmatched: set[str] = set(self.by_id)
        self.matches: list[Match] = []
        self.suggestions: list[Suggestion] = []
        self.ambiguous: set[str] = set()
        self._suggested_pairs: set[tuple] = set()
        self.usage: list[dict] = []                 # one entry per model call (tokens, latency, cost)
        self.stage_seconds: dict[str, float] = {}   # wall time per stage
        self.remaining_after: dict[str, int] = {}   # unmatched lines left after each stage

    def open_bank(self) -> list[Transaction]:
        return [t for t in self.bank if t.id in self.unmatched]

    def open_ledger(self) -> list[Transaction]:
        return [t for t in self.ledger if t.id in self.unmatched]

    def add_match(self, bank: list[Transaction], ledger: list[Transaction], layer: str,
                  confidence: float, reason: str) -> Match:
        ids = [t.id for t in bank + ledger]
        assert all(i in self.unmatched for i in ids), "transaction matched twice"
        match_type = ("one_to_one" if len(bank) == 1 and len(ledger) == 1
                      else "one_to_many" if len(bank) == 1 else "many_to_one")
        m = Match(match_id=f"M{len(self.matches) + 1:05d}", layer=layer, match_type=match_type,
                  confidence=round(confidence, 1), reason=reason, transaction_ids=ids)
        self.matches.append(m)
        self.unmatched.difference_update(ids)
        return m

    def suggest(self, bank: list[Transaction], ledger: list[Transaction], layer: str,
                confidence: float, reason: str, transposition: bool = False) -> None:
        key = (tuple(t.id for t in bank), tuple(t.id for t in ledger))
        if key in self._suggested_pairs:
            return
        self._suggested_pairs.add(key)
        self.suggestions.append(Suggestion([t.id for t in bank], [t.id for t in ledger],
                                           layer, round(confidence, 1), reason, transposition))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def lag_days(bank: Transaction, ledger: Transaction) -> int:
    """How many days after the ledger date the bank posted (negative = before)."""
    return (bank.txn_date - ledger.txn_date).days


def in_window(bank: Transaction, ledger: Transaction, days: int, cfg: MatchConfig) -> bool:
    return -cfg.bank_lead_days <= lag_days(bank, ledger) <= days


def same_sign(a: int, b: int) -> bool:
    return (a > 0) == (b > 0)


def is_transposition(a: int, b: int) -> bool:
    """Two digits swapped: same digits in a different order (difference is a multiple of 9)."""
    if a == b or not same_sign(a, b):
        return False
    da, db = str(abs(a)), str(abs(b))
    return len(da) == len(db) and sorted(da) == sorted(db)


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def describe_lag(days: int) -> str:
    if days == 0:
        return "same day"
    if days > 0:
        return f"bank posted {plural(days, 'day')} later"
    return f"bank posted {plural(-days, 'day')} earlier"


class Layer:
    name = ""

    def run(self, state: MatchState) -> None:  # pragma: no cover - interface
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Layer 1: shared reference ID
# ---------------------------------------------------------------------------


@register_layer
class ReferenceLayer(Layer):
    """A bank line and a ledger line carrying the same reference are the same money.

    If several ledger lines share the reference and amount (an integration retry
    posting twice), the closest-dated one is matched and the rest are left for
    exception handling, where they're flagged as likely duplicates.
    """
    name = LAYER_REFERENCE

    def run(self, state: MatchState) -> None:
        cfg = state.cfg
        index: dict[str, list[Transaction]] = defaultdict(list)
        for led in state.open_ledger():
            if led.reference_id:
                index[led.reference_id].append(led)

        for b in state.open_bank():
            if not b.reference_id or b.reference_id not in index:
                continue
            cands = [l for l in index[b.reference_id] if l.id in state.unmatched
                     and same_sign(l.amount_cents, b.amount_cents)]
            equal = [l for l in cands
                     if abs(l.amount_cents - b.amount_cents) <= cfg.amount_tolerance_cents]
            if equal:
                chosen = min(equal, key=lambda l: (abs(lag_days(b, l)), l.source_row))
                extra = f"; {plural(len(equal) - 1, 'other ledger line')} share it" if len(equal) > 1 else ""
                state.add_match([b], [chosen], self.name, 100,
                                f"Shared reference {b.reference_id}, same amount{extra}")
            elif cands:
                for l in cands:
                    state.suggest([b], [l], self.name, 70,
                                  f"Shared reference {b.reference_id} but amounts differ "
                                  f"({b.amount:.2f} vs {l.amount:.2f})",
                                  transposition=is_transposition(b.amount_cents, l.amount_cents))


# ---------------------------------------------------------------------------
# Layer 2: exact amount within the date window
# ---------------------------------------------------------------------------


@register_layer
class ExactLayer(Layer):
    """Same amount, bank date inside the window, and exactly one candidate both ways."""
    name = LAYER_EXACT

    def run(self, state: MatchState) -> None:
        cfg = state.cfg
        tol = cfg.amount_tolerance_cents
        by_amount: dict[int, list[Transaction]] = defaultdict(list)
        for l in state.open_ledger():
            by_amount[l.amount_cents].append(l)

        def candidates(b: Transaction) -> list[Transaction]:
            pool: Iterable[Transaction]
            if tol == 0:
                pool = by_amount.get(b.amount_cents, [])
            else:
                pool = [l for amt, ls in by_amount.items() if abs(amt - b.amount_cents) <= tol for l in ls]
            return [l for l in pool if in_window(b, l, cfg.exact_window_days, cfg)]

        forward = {b.id: candidates(b) for b in state.open_bank()}
        reverse: dict[str, list[str]] = defaultdict(list)
        for bid, ls in forward.items():
            for l in ls:
                reverse[l.id].append(bid)

        for bid, ls in forward.items():
            b = state.by_id[bid]
            if len(ls) == 1 and len(reverse[ls[0].id]) == 1:
                l = ls[0]
                state.add_match([b], [l], self.name, 95,
                                f"Same amount, {describe_lag(lag_days(b, l))}, only candidate")
            elif ls:
                rivals = {bid, *(x for l in ls for x in reverse[l.id])}
                state.ambiguous.update(rivals)
                state.ambiguous.update(l.id for l in ls)
                for l in ls:
                    state.suggest([b], [l], self.name, 70,
                                  f"Same amount, {describe_lag(lag_days(b, l))}, but "
                                  f"{plural(len(rivals) - 1 + len(ls) - 1, 'rival')} fit equally well")


# ---------------------------------------------------------------------------
# Layer 3: scored fuzzy match
# ---------------------------------------------------------------------------


GENERIC_WORDS = {"ZELLE", "FROM", "TO", "REMOTE", "PLAN", "MEMBERSHIP", "CONTRACTOR", "FEE",
                 "SVC", "SERVICE", "MONTHLY", "PURCHASE", "CARD", "VISA", "BANK", "ACCOUNT"}


def shared_words(a: str, b: str) -> int:
    """Distinctive words (3+ letters, not banking boilerplate) that appear in both texts."""
    def words(text: str) -> set[str]:
        return {w for w in clean(text).split() if len(w) >= 3 and w not in GENERIC_WORDS}
    return len(words(a) & words(b))


@register_layer
class FuzzyLayer(Layer):
    """Score pairs on amount closeness, date distance and description similarity.

    Auto-accepts only when the score clears `auto_accept`, the pair is each
    other's clear best (by `ambiguity_margin`), and neither side was marked
    ambiguous upstream. Otherwise good-enough pairs become suggestions.

    Before scoring, `settle_ties` gives same-amount ties one chance: if the
    description clearly points to one candidate (the bank text names the payee,
    the rivals' text doesn't), that pair is matched.
    """
    name = LAYER_FUZZY
    AMOUNT_BAND = 0.02  # relative difference at which amount closeness reaches 0

    def amount_score(self, a: int, b: int, cfg: MatchConfig) -> tuple[float, bool]:
        if abs(a - b) <= cfg.amount_tolerance_cents:
            return 1.0, False
        if is_transposition(a, b):
            return 0.6, True
        rel = abs(a - b) / max(abs(a), abs(b))
        return max(0.0, 1 - rel / self.AMOUNT_BAND), False

    def date_score(self, days: int, cfg: MatchConfig) -> float:
        days = abs(days)
        if days <= cfg.exact_window_days:
            return 1.0
        span = max(1, cfg.fuzzy_window_days - cfg.exact_window_days)
        return max(0.0, 1 - 0.6 * (days - cfg.exact_window_days) / span)

    def settle_ties(self, state: MatchState) -> None:
        """Same amount, several candidates in the window: let clear text evidence decide.

        Matched only if, in both directions, the best description similarity is at least
        `strong_description` and beats every rival by `description_lead`. Same-amount
        twins from one payer have equal text, so they stay with a person.
        """
        cfg = state.cfg

        def window_ok(b: Transaction, l: Transaction) -> bool:
            return -cfg.bank_lead_days <= lag_days(b, l) <= cfg.fuzzy_window_days

        def clear_best(x: Transaction, rivals: list[Transaction], bank_side: bool):
            # Evidence = distinctive words both texts contain (a payee's name), plus the
            # overall similarity. The winner must lead on both, against every rival.
            sims = []
            for r in rivals:
                sim = (similarity(x.description, r.description) if bank_side
                       else similarity(r.description, x.description))
                sims.append((shared_words(x.description, r.description), sim, r.id))
            sims.sort(reverse=True)
            if not sims:
                return None
            if len(sims) == 1:      # its rivals were settled already: now the only candidate
                return sims[0][2], sims[0][1], 0.0
            (w1, top, tid), (w2, second, _) = sims[0], sims[1]
            if w1 >= 1 and w1 > w2 and top >= cfg.strong_description \
                    and top - second >= cfg.description_lead:
                return tid, top, second
            return None

        progress = True
        while progress:
            progress = self._settle_pass(state, window_ok, clear_best)

    def _settle_pass(self, state: MatchState, window_ok, clear_best) -> bool:
        cfg = state.cfg
        progress = False
        for b in sorted(state.open_bank(), key=lambda t: t.source_row):
            if b.id not in state.ambiguous or b.id not in state.unmatched:
                continue
            ls = [l for l in state.open_ledger() if abs(l.amount_cents - b.amount_cents)
                  <= cfg.amount_tolerance_cents and window_ok(b, l)]
            pick = clear_best(b, ls, True)
            if not pick:
                continue
            l = state.by_id[pick[0]]
            bs = [x for x in state.open_bank() if abs(x.amount_cents - l.amount_cents)
                  <= cfg.amount_tolerance_cents and window_ok(x, l)]
            back = clear_best(l, bs, False)
            if not back or back[0] != b.id:
                continue
            if len(ls) == 1 and len(bs) == 1:
                reason = (f"Same amount, {describe_lag(lag_days(b, l))}; the only candidate left "
                          f"once its look-alikes were settled by description")
            else:
                reason = (f"Same amount as {len(ls) - 1} other candidate(s), {describe_lag(lag_days(b, l))}; "
                          f"description {pick[1]:.0%} similar vs {pick[2]:.0%} for the next best")
            state.add_match([b], [l], self.name, 85 if len(ls) > 1 else 80, reason)
            progress = True
        return progress

    def run(self, state: MatchState) -> None:
        cfg = state.cfg
        w = cfg.weights
        self.settle_ties(state)
        ledger = state.open_ledger()
        scored: list[tuple[float, Transaction, Transaction, str, bool]] = []

        for b in state.open_bank():
            for l in ledger:
                if not same_sign(b.amount_cents, l.amount_cents):
                    continue
                days = lag_days(b, l)
                if not -cfg.bank_lead_days <= days <= cfg.fuzzy_window_days:
                    continue
                a, transposed = self.amount_score(b.amount_cents, l.amount_cents, cfg)
                d = self.date_score(days, cfg)
                ceiling = 100 * (w["amount"] * a + w["date"] * d + w["description"])
                if ceiling < cfg.suggest and not transposed:
                    continue
                s = similarity(b.description, l.description)
                score = 100 * (w["amount"] * a + w["date"] * d + w["description"] * s)
                if score < cfg.suggest and not transposed:
                    continue
                amount_txt = ("amount digits transposed" if transposed
                              else "same amount" if a == 1.0
                              else f"amount differs by {abs(b.amount - l.amount):.2f}")
                reason = (f"Score {score:.0f}: {amount_txt}, {describe_lag(days)}, "
                          f"description {s:.0%} similar")
                scored.append((score, b, l, reason, transposed))

        scored.sort(key=lambda x: -x[0])
        assigned: set[str] = set()

        def runner_up(tid: str, exclude: str) -> float:
            best = 0.0
            for score, b, l, _, _ in scored:
                if tid not in (b.id, l.id):
                    continue
                other = l.id if b.id == tid else b.id
                if other == exclude or other in assigned:
                    continue
                best = max(best, score)
            return best

        for score, b, l, reason, transposed in scored:
            if b.id in assigned or l.id in assigned:
                continue
            if score < cfg.auto_accept or transposed:
                continue
            # Different amounts are never matched automatically, however alike the text:
            # in a busy month the same vendor bills $412.10 and $412.62. A person decides.
            if abs(b.amount_cents - l.amount_cents) > cfg.amount_tolerance_cents:
                continue
            if b.id in state.ambiguous or l.id in state.ambiguous:
                continue
            margin = score - max(runner_up(b.id, l.id), runner_up(l.id, b.id))
            if margin < cfg.ambiguity_margin:
                state.ambiguous.update({b.id, l.id})
                continue
            state.add_match([b], [l], self.name, score, reason)
            assigned.update({b.id, l.id})

        per_bank: dict[str, int] = defaultdict(int)
        for score, b, l, reason, transposed in scored:
            if b.id in state.unmatched and l.id in state.unmatched and per_bank[b.id] < 3:
                state.suggest([b], [l], self.name, score, reason, transposition=transposed)
                per_bank[b.id] += 1
        self.suggest_amount_differs(state, per_bank)

    PAYEE_TEXT = 0.5          # text similarity that counts as "same payee"
    AMOUNT_RATIO = (0.25, 1.2)  # bank / book: partial payments up to small overcharges

    def suggest_amount_differs(self, state: MatchState, per_bank: dict[str, int]) -> None:
        """Same payee, nearby date, different amount: a partial payment, a processor fee
        taken out of a deposit, or an overcharge. Never matched, only suggested, so the
        reviewer sees the likely partner instead of searching for it."""
        cfg = state.cfg
        ledger = state.open_ledger()
        for b in state.open_bank():
            if per_bank.get(b.id):
                continue
            found = []
            for l in ledger:
                if not same_sign(b.amount_cents, l.amount_cents) or l.amount_cents == b.amount_cents:
                    continue
                days = lag_days(b, l)
                if not -cfg.bank_lead_days <= days <= cfg.fuzzy_window_days:
                    continue
                ratio = b.amount_cents / l.amount_cents
                if not self.AMOUNT_RATIO[0] <= ratio <= self.AMOUNT_RATIO[1]:
                    continue
                sim = similarity(b.description, l.description)
                if sim >= self.PAYEE_TEXT and shared_words(b.description, l.description) >= 1:
                    found.append((sim, -abs(days), l, days, ratio))
            found.sort(key=lambda x: (x[0], x[1]), reverse=True)
            for sim, _, l, days, ratio in found[:3]:
                diff = abs(b.amount - l.amount)
                kind = ("partial payment?" if ratio < 0.9 else
                        "fee taken out?" if ratio < 1 else "charged more than booked?")
                state.suggest([b], [l], self.name, 50,
                              f"Same payee text ({sim:.0%} similar), {describe_lag(days)}, but the amount "
                              f"differs by {diff:.2f} ({ratio:.0%} of the book amount): {kind}")


# ---------------------------------------------------------------------------
# Layer 4: combinations (one-to-many and many-to-one)
# ---------------------------------------------------------------------------


def find_subsets(target: int, pool: list[Transaction], max_size: int, tol: int,
                 limit: int = 2) -> list[list[Transaction]]:
    """Groups of 2..max_size items whose amounts sum to target. Stops after `limit`."""
    items = sorted(pool, key=lambda t: -abs(t.amount_cents))
    vals = [abs(t.amount_cents) for t in items]
    suffix = [0] * (len(vals) + 1)
    for i in range(len(vals) - 1, -1, -1):
        suffix[i] = suffix[i + 1] + vals[i]
    goal = abs(target)
    found: list[list[Transaction]] = []
    chosen: list[Transaction] = []

    def dfs(start: int, remaining: int) -> None:
        if len(found) >= limit:
            return
        if abs(remaining) <= tol and len(chosen) >= 2:
            found.append(list(chosen))
            return
        if len(chosen) == max_size or suffix[start] < remaining - tol:
            return
        for j in range(start, len(vals)):
            if vals[j] > remaining + tol:
                continue
            chosen.append(items[j])
            dfs(j + 1, remaining - vals[j])
            chosen.pop()
            if len(found) >= limit:
                return

    dfs(0, goal)
    return found


@register_layer
class CombinationLayer(Layer):
    """One bank line equal to several ledger lines (lump deposit), or the reverse.

    A lump deposit batches payments received around the same time, so the search
    slides a narrow date band (combo_band_days) across the window instead of
    searching every line in it at once. That matters: with many candidates, some
    other set of 4-5 amounts will sum to the same total by coincidence. The group
    is matched only if it is the single combination found across all bands.
    """
    name = LAYER_COMBINATION
    BAND_DAYS = 3

    def _candidates(self, one: Transaction, many: list[Transaction], one_is_bank: bool,
                    state: MatchState) -> list[tuple[int, Transaction]]:
        cfg = state.cfg
        out = []
        for t in many:
            if t.id not in state.unmatched or not same_sign(t.amount_cents, one.amount_cents):
                continue
            if abs(t.amount_cents) >= abs(one.amount_cents):
                continue
            days = lag_days(one, t) if one_is_bank else lag_days(t, one)
            if -cfg.bank_lead_days <= days <= cfg.combo_window_days:
                out.append((days, t))
        return out

    @staticmethod
    def coincidence(pool: list[Transaction], max_size: int, tol: int) -> float:
        """Rough chance that *some* group from this pool hits a given total by accident.

        (number of groups of 2..max_size) x (2*tol+1) / (spread of possible totals, in cents).
        With few candidates this is tiny; when a busy month puts hundreds of open lines in
        a few days, it grows quickly, and a "unique" group stops being convincing.
        """
        n = len(pool)
        groups = sum(comb(n, k) for k in range(2, min(max_size, n) + 1))
        biggest = sorted((abs(t.amount_cents) for t in pool), reverse=True)[:max_size]
        spread = max(1, sum(biggest))
        return min(1.0, groups * (2 * tol + 1) / spread)

    @staticmethod
    def low_information(group: list[Transaction], side: list[Transaction]) -> bool:
        """True if a group leans on amounts that carry little evidence.

        An amount that appears more than once on that side this period (members on the same
        $99 plan, several $600 contractor payments) can be swapped or combined in many ways,
        and a group made only of whole-dollar amounts ($600.00 + $35.00 + $3.00) adds up far
        too easily. A sum built from either is weak proof, so such groups are suggested, never
        auto-matched. One round invoice among odd-cent amounts is fine.
        """
        counts: dict[int, int] = {}
        for t in side:
            counts[t.amount_cents] = counts.get(t.amount_cents, 0) + 1
        repeated = any(counts.get(t.amount_cents, 0) > 1 for t in group)
        all_round = all(abs(t.amount_cents) % 100 == 0 for t in group)
        return repeated or all_round

    def _solutions(self, one: Transaction, cands: list[tuple[int, Transaction]],
                   cfg: MatchConfig) -> tuple[list[list[Transaction]], float]:
        distinct: dict[frozenset, list[Transaction]] = {}
        worst = 0.0
        lo = -cfg.bank_lead_days
        for start in range(lo, cfg.combo_window_days - self.BAND_DAYS + 2):
            band = [t for d, t in cands if start <= d < start + self.BAND_DAYS]
            band = band[: cfg.combo_pool_size]
            if len(band) < 2:
                continue
            found = find_subsets(one.amount_cents, band, cfg.max_group_size, cfg.amount_tolerance_cents)
            if found:
                worst = max(worst, self.coincidence(band, cfg.max_group_size, cfg.amount_tolerance_cents))
            for sol in found:
                distinct.setdefault(frozenset(t.id for t in sol), sol)
            if len(distinct) >= 3:
                break
        return list(distinct.values()), worst

    def _pass(self, ones: list[Transaction], many: list[Transaction], one_is_bank: bool,
              state: MatchState) -> None:
        cfg = state.cfg
        for one in sorted(ones, key=lambda t: -abs(t.amount_cents)):
            if one.id not in state.unmatched:
                continue
            cands = self._candidates(one, many, one_is_bank, state)
            if len(cands) < 2:
                continue
            sols, chance = self._solutions(one, cands, cfg)
            if not sols:
                continue
            side = "ledger" if one_is_bank else "bank"
            if len(sols) == 1 and chance > cfg.combo_max_coincidence:
                group = sorted(sols[0], key=lambda t: t.source_row)
                bank, ledger = ([one], group) if one_is_bank else (group, [one])
                state.suggest(bank, ledger, self.name, 55,
                              f"{len(group)} {side} lines sum exactly to {one.amount:.2f}, but with "
                              f"this many open lines a chance match is about {chance:.0%} likely")
                state.ambiguous.add(one.id)
                continue
            if len(sols) == 1 and self.low_information(sols[0], many):
                group = sorted(sols[0], key=lambda t: t.source_row)
                bank, ledger = ([one], group) if one_is_bank else (group, [one])
                state.suggest(bank, ledger, self.name, 55,
                              f"{len(group)} {side} lines sum exactly to {one.amount:.2f}, but the group "
                              f"leans on repeated or round amounts, which often add up by coincidence")
                state.ambiguous.add(one.id)
                continue
            if len(sols) == 1:
                group = sorted(sols[0], key=lambda t: t.source_row)
                bank, ledger = ([one], group) if one_is_bank else (group, [one])
                state.add_match(bank, ledger, self.name, 90,
                                f"{len(group)} {side} lines sum exactly to {one.amount:.2f}; "
                                f"no other combination fits")
                continue
            state.ambiguous.add(one.id)
            # Smaller, tighter groups first: coincidental combinations tend to be larger.
            def spread(sol: list[Transaction]) -> int:
                days = [t.txn_date.toordinal() for t in sol]
                return max(days) - min(days)
            sols.sort(key=lambda sol: (len(sol), spread(sol)))
            for rank, sol in enumerate(sols):
                group = sorted(sol, key=lambda t: t.source_row)
                bank, ledger = ([one], group) if one_is_bank else (group, [one])
                state.suggest(bank, ledger, self.name, 60 - 5 * rank,
                              f"{len(group)} {side} lines sum to {one.amount:.2f}, "
                              f"but {len(sols) - 1} other combination(s) also fit")

    def run(self, state: MatchState) -> None:
        self._pass(state.open_bank(), state.ledger, True, state)
        self._pass(state.open_ledger(), state.bank, False, state)
