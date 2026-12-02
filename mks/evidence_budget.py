"""Keep evidence within a configurable budget without truncating conditions or exceptions."""

def select_evidence(hits, budget: int):
    budget = max(1000, int(budget))
    chosen, used = [], 0
    for h in hits:
        cost = len(h.text) + len(h.title or "") + 160  # source wrapper and metadata
        if used + cost <= budget:
            chosen.append(h)
            used += cost
        elif not chosen:
            # Fail closed when the top record cannot fit, rather than silently truncating it.
            return []
    return chosen
