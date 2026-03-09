import re
import logging
from datetime import datetime

import jellyfish

logger = logging.getLogger(__name__)


class FeatureCalculator:
    """
    Computes pairwise similarity scores between a claim and a candidate member.

    Each method returns a float in [0, 1] where 1.0 means identical.
    The choice of algorithm per field matters a lot — we tested several and these
    gave the best F1 on our labeled dataset.
    """

    @staticmethod
    def name_similarity(name1: str, name2: str) -> float:
        """
        Jaro-Winkler works better than Levenshtein for names because it weights
        prefix matches higher — 'Smit' vs 'Smith' gets a higher score than
        'mith' vs 'Smith'. This matters in healthcare where truncation is common
        (EDI segments have fixed-width fields that chop long names).
        """
        if not name1 or not name2:
            return 0.0

        n1 = name1.strip().upper()
        n2 = name2.strip().upper()

        if n1 == n2:
            return 1.0

        jw_score = jellyfish.jaro_winkler_similarity(n1, n2)

        # Soundex as a fallback — catches phonetic equivalents like
        # "Gupta" vs "Goopta" that Jaro-Winkler might underrate
        soundex_match = jellyfish.soundex(n1) == jellyfish.soundex(n2)
        if soundex_match:
            jw_score = max(jw_score, 0.80)

        return round(jw_score, 4)

    @staticmethod
    def full_name_similarity(first1: str, last1: str, first2: str, last2: str) -> float:
        """
        Combined name score. Last name gets 60% weight because it's more
        discriminating — there are way more unique last names than first names
        in any member population.
        """
        first_score = FeatureCalculator.name_similarity(first1, first2)
        last_score = FeatureCalculator.name_similarity(last1, last2)
        return round(0.4 * first_score + 0.6 * last_score, 4)

    @staticmethod
    def dob_similarity(dob1: str, dob2: str) -> float:
        """
        DOB is the single strongest feature for matching. An exact DOB match
        between two records is strong evidence they're the same person.

        We also handle transposition (MM/DD vs DD/MM) which happens when claims
        come from international providers who use DD/MM/YYYY format.
        """
        if not dob1 or not dob2:
            return 0.0

        d1 = _parse_date(dob1)
        d2 = _parse_date(dob2)

        if d1 is None or d2 is None:
            return 0.0

        if d1 == d2:
            return 1.0

        # Transposition detection: month and day are swapped (e.g., 01/15 vs 15/01)
        if d1.year == d2.year and d1.month == d2.day and d1.day == d2.month:
            return 0.90

        # Off-by-one on any component — common data entry error
        day_diff = abs(d1.day - d2.day)
        month_diff = abs(d1.month - d2.month)
        year_diff = abs(d1.year - d2.year)

        if year_diff == 0 and month_diff == 0 and day_diff == 1:
            return 0.85
        if year_diff == 0 and month_diff == 1 and day_diff == 0:
            return 0.80
        if year_diff == 1 and month_diff == 0 and day_diff == 0:
            return 0.70

        return 0.0

    @staticmethod
    def address_similarity(addr1: str, addr2: str) -> float:
        """
        Addresses are noisy: "123 Main St" vs "123 Main Street" vs "123 MAIN ST APT 2B".
        Token-based Jaccard similarity handles this better than edit distance because
        word order doesn't matter and extra tokens (like apartment numbers) only reduce
        the score slightly instead of tanking it.
        """
        if not addr1 or not addr2:
            return 0.0

        tokens1 = set(_normalize_address(addr1).split())
        tokens2 = set(_normalize_address(addr2).split())

        if not tokens1 or not tokens2:
            return 0.0

        intersection = tokens1 & tokens2
        union = tokens1 | tokens2

        jaccard = len(intersection) / len(union)

        # Boost with Jaro-Winkler on the full string to catch partial matches
        jw = jellyfish.jaro_winkler_similarity(
            " ".join(sorted(tokens1)),
            " ".join(sorted(tokens2)),
        )

        return round(0.6 * jaccard + 0.4 * jw, 4)

    @staticmethod
    def phone_similarity(phone1: str, phone2: str) -> float:
        """
        Phones are either right or wrong — not much fuzzy middle ground.
        We strip to digits and compare. Partial credit for matching last 7
        digits (area code might differ if someone moved).
        """
        if not phone1 or not phone2:
            return 0.0

        p1 = re.sub(r"[^\d]", "", phone1)
        p2 = re.sub(r"[^\d]", "", phone2)

        if not p1 or not p2:
            return 0.0

        if p1 == p2:
            return 1.0

        # Last 7 digits match (different area code)
        if len(p1) >= 7 and len(p2) >= 7 and p1[-7:] == p2[-7:]:
            return 0.80

        return 0.0

    @staticmethod
    def ssn_similarity(ssn1: str, ssn2: str) -> float:
        """
        We only store last 4 of SSN for privacy (HIPAA). Exact match on last 4
        is decent signal but not conclusive — collisions happen with ~10k members.
        """
        if not ssn1 or not ssn2:
            return 0.0

        s1 = ssn1.strip()[-4:]
        s2 = ssn2.strip()[-4:]

        if not s1 or not s2:
            return 0.0

        if s1 == s2:
            return 1.0

        # One digit off — could be a typo
        mismatches = sum(1 for a, b in zip(s1, s2) if a != b)
        if mismatches == 1:
            return 0.60

        return 0.0

    @staticmethod
    def member_id_similarity(id1: str, id2: str) -> float:
        """
        Member IDs should be exact but often aren't — typos, old IDs from
        previous plan years, or straight-up wrong IDs from the provider.
        Levenshtein catches single-character typos.
        """
        if not id1 or not id2:
            return 0.0

        i1 = id1.strip().upper()
        i2 = id2.strip().upper()

        if i1 == i2:
            return 1.0

        distance = jellyfish.levenshtein_distance(i1, i2)
        max_len = max(len(i1), len(i2))

        if max_len == 0:
            return 0.0

        similarity = 1.0 - (distance / max_len)
        return round(max(similarity, 0.0), 4)


def _parse_date(date_str: str):
    """Try common date formats. Claims come in every format imaginable."""
    formats = ["%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y", "%Y%m%d", "%d/%m/%Y"]
    for fmt in formats:
        try:
            return datetime.strptime(date_str.strip(), fmt).date()
        except (ValueError, AttributeError):
            continue
    return None


def _normalize_address(addr: str) -> str:
    """
    Standardize address tokens. A real system would use a USPS address
    validation API, but this covers the most common abbreviations.
    """
    addr = addr.upper().strip()
    replacements = {
        "STREET": "ST",
        "AVENUE": "AVE",
        "BOULEVARD": "BLVD",
        "DRIVE": "DR",
        "LANE": "LN",
        "ROAD": "RD",
        "COURT": "CT",
        "CIRCLE": "CIR",
        "PLACE": "PL",
        "APARTMENT": "APT",
        "SUITE": "STE",
    }
    for full, abbr in replacements.items():
        addr = re.sub(rf"\b{full}\b", abbr, addr)
    addr = re.sub(r"[.,#]", "", addr)
    return addr
