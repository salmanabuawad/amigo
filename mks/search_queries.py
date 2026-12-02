"""Bounded SQL query builders: batch keyword ranking and document frequencies."""
from sqlalchemy import func, literal, select, union_all

def batch_fts(base, chunk, terms, limit=40):
    """One query for the same per-term top-k results; stable ordering of tied ranks.

    terms: [(tsquery string, weight)]. Use subqueries so every term retains its own limit.
    """
    branches = []
    for i, (term, _weight) in enumerate(terms):
        tsq = func.to_tsquery("simple", term)
        rank = func.ts_rank_cd(chunk.tsv, tsq)
        part = (base.with_only_columns(chunk.id.label("chunk_id"), rank.label("rank"), literal(i).label("term_id"), maintain_column_froms=True)
                .where(chunk.tsv.op("@@")(tsq)).order_by(rank.desc(), chunk.id).limit(limit).subquery())
        branches.append(select(part))
    matches = (union_all(*branches) if len(branches) > 1 else branches[0]).subquery("fts_matches")
    return (base.join(matches, matches.c.chunk_id == chunk.id)
            .add_columns(matches.c.rank, matches.c.term_id)
            .order_by(matches.c.term_id, matches.c.rank.desc(), chunk.id))

def batch_frequencies(chunk, terms):
    """Keep index-eligible counts, but obtain them in one round trip."""
    total = select(func.count()).select_from(chunk).where(chunk.active).scalar_subquery()
    counts = [select(func.count()).select_from(chunk).where(
        chunk.active, chunk.tsv.op("@@")(func.to_tsquery("simple", term))).scalar_subquery() for term in terms]
    return select(total, *counts)
