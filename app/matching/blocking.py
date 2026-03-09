import logging

import jellyfish

from app.models.database import db, Member

logger = logging.getLogger(__name__)


class BlockingStrategy:
    """
    Blocking narrows the candidate set before we run expensive pairwise comparisons.

    Without blocking, matching one claim against 500k members means 500k
    Jaro-Winkler calculations. With DOB + soundex(last_name[:3]) + zip[:3]
    blocking, we typically get the candidate set down to 5-50 records.
    That's a ~95% reduction, which is the difference between sub-second
    and 30-second response times.

    # TODO: add Splink probabilistic model as an alternative to the rule-based scoring
    """

    @staticmethod
    def dob_block(dob_str: str):
        """Exact DOB match. DOB alone cuts candidates by ~99.7% (1/365 * age_range)."""
        candidates = Member.query.filter(Member._dob_str == dob_str).all()
        logger.info("DOB block on %s returned %d candidates", dob_str, len(candidates))
        return candidates

    @staticmethod
    def name_block(last_name: str):
        """
        First 3 characters of soundex(last_name). Soundex groups phonetically
        similar names: Gupta/Goopta/Gopta all map to the same code.
        We only use the first 3 chars to keep the blocks large enough
        to not miss true matches.
        """
        if not last_name:
            return []

        soundex_code = jellyfish.soundex(last_name.strip().upper())
        prefix = soundex_code[:3]

        candidates = Member.query.filter(
            Member._soundex_last_name.like(f"{prefix}%")
        ).all()
        logger.info(
            "Name block on '%s' (soundex prefix=%s) returned %d candidates",
            last_name, prefix, len(candidates),
        )
        return candidates

    @staticmethod
    def zip_block(zip_code: str, prefix_len: int = 3):
        """
        First 3 digits of ZIP. This groups by geographic region — people move
        within the same metro area more often than across the country, so a
        3-digit ZIP prefix catches most address changes.
        """
        if not zip_code:
            return []

        prefix = zip_code.strip()[:prefix_len]
        candidates = Member.query.filter(
            Member._zip_prefix == prefix
        ).all()
        logger.info("ZIP block on prefix=%s returned %d candidates", prefix, len(candidates))
        return candidates

    @staticmethod
    def combined_block(last_name: str, dob_str: str, zip_code: str) -> list:
        """
        Intersect DOB + name + zip blocks. The intersection is key — any single
        block might return hundreds of candidates, but the overlap is usually <20.

        We use a union-first, then rank approach: if a candidate appears in all 3
        blocks that's strongest, 2 of 3 is acceptable, 1 of 3 we skip.
        """
        dob_candidates = set(m.id for m in BlockingStrategy.dob_block(dob_str))
        name_candidates = set(m.id for m in BlockingStrategy.name_block(last_name))
        zip_candidates = set(m.id for m in BlockingStrategy.zip_block(zip_code))

        # Require at least 2 of 3 blocks to match
        candidate_counts = {}
        for cid in dob_candidates | name_candidates | zip_candidates:
            candidate_counts[cid] = (
                (1 if cid in dob_candidates else 0)
                + (1 if cid in name_candidates else 0)
                + (1 if cid in zip_candidates else 0)
            )

        qualifying_ids = [cid for cid, count in candidate_counts.items() if count >= 2]

        candidates = Member.query.filter(Member.id.in_(qualifying_ids)).all() if qualifying_ids else []

        logger.info(
            "Combined blocking: DOB=%d, name=%d, zip=%d -> qualified=%d candidates",
            len(dob_candidates), len(name_candidates), len(zip_candidates), len(candidates),
        )
        return candidates
