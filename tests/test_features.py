"""
Test individual similarity functions with known inputs and expected outputs.
These are pure functions — no DB or Flask context needed.
"""

import pytest

from app.matching.features import FeatureCalculator


fc = FeatureCalculator()


class TestNameSimilarity:
    def test_exact_match(self):
        assert fc.name_similarity("Smith", "Smith") == 1.0

    def test_case_insensitive(self):
        assert fc.name_similarity("GUPTA", "gupta") == 1.0

    def test_minor_typo(self):
        # Jaro-Winkler should score this high — only one char difference at the end
        score = fc.name_similarity("Gupta", "Gupte")
        assert score >= 0.85

    def test_phonetic_match(self):
        # Soundex catches phonetic equivalents
        score = fc.name_similarity("Smith", "Smyth")
        assert score >= 0.80

    def test_truncation(self):
        # Common in EDI — names get chopped at fixed-width field boundaries
        score = fc.name_similarity("Christopher", "Chris")
        assert score >= 0.60

    def test_completely_different(self):
        score = fc.name_similarity("Gupta", "Williams")
        assert score < 0.60

    def test_empty_input(self):
        assert fc.name_similarity("", "Smith") == 0.0
        assert fc.name_similarity("Smith", "") == 0.0


class TestFullNameSimilarity:
    def test_exact_match(self):
        score = fc.full_name_similarity("Ishaan", "Gupta", "Ishaan", "Gupta")
        assert score == 1.0

    def test_first_name_typo(self):
        score = fc.full_name_similarity("Ishan", "Gupta", "Ishaan", "Gupta")
        assert score >= 0.85

    def test_last_name_typo(self):
        score = fc.full_name_similarity("Ishaan", "Gupte", "Ishaan", "Gupta")
        assert score >= 0.85

    def test_both_different(self):
        score = fc.full_name_similarity("John", "Williams", "Ishaan", "Gupta")
        assert score < 0.50


class TestDobSimilarity:
    def test_exact_match(self):
        assert fc.dob_similarity("1990-03-15", "1990-03-15") == 1.0

    def test_transposition(self):
        # Month/day swap — common with international providers
        score = fc.dob_similarity("1992-01-15", "1992-15-01")
        assert score == 0.90

    def test_off_by_one_day(self):
        score = fc.dob_similarity("1990-03-15", "1990-03-16")
        assert score == 0.85

    def test_off_by_one_month(self):
        score = fc.dob_similarity("1990-03-15", "1990-04-15")
        assert score == 0.80

    def test_different_year(self):
        score = fc.dob_similarity("1990-03-15", "1991-03-15")
        assert score == 0.70

    def test_completely_different(self):
        score = fc.dob_similarity("1990-03-15", "1950-11-22")
        assert score == 0.0

    def test_empty_input(self):
        assert fc.dob_similarity("", "1990-03-15") == 0.0

    def test_different_formats(self):
        score = fc.dob_similarity("1990-03-15", "03/15/1990")
        assert score == 1.0


class TestAddressSimilarity:
    def test_exact_match(self):
        score = fc.address_similarity("1234 Main St", "1234 Main St")
        assert score >= 0.95

    def test_abbreviation_normalization(self):
        # "Street" vs "St" should normalize to the same thing
        score = fc.address_similarity("1234 Main Street", "1234 Main St")
        assert score >= 0.90

    def test_partial_match(self):
        # Same street, different apartment
        score = fc.address_similarity("1234 Main St Apt 2B", "1234 Main St")
        assert score >= 0.60

    def test_completely_different(self):
        score = fc.address_similarity("1234 Main St", "5678 Oak Ave")
        assert score < 0.50

    def test_empty_input(self):
        assert fc.address_similarity("", "1234 Main St") == 0.0


class TestPhoneSimilarity:
    def test_exact_match(self):
        assert fc.phone_similarity("2145551234", "2145551234") == 1.0

    def test_formatted_vs_raw(self):
        assert fc.phone_similarity("(214) 555-1234", "2145551234") == 1.0

    def test_different_area_code(self):
        score = fc.phone_similarity("2145551234", "4695551234")
        assert score == 0.80

    def test_completely_different(self):
        assert fc.phone_similarity("2145551234", "7135559876") == 0.0

    def test_empty_input(self):
        assert fc.phone_similarity("", "2145551234") == 0.0


class TestSsnSimilarity:
    def test_exact_match(self):
        assert fc.ssn_similarity("5678", "5678") == 1.0

    def test_one_digit_off(self):
        score = fc.ssn_similarity("5678", "5679")
        assert score == 0.60

    def test_completely_different(self):
        assert fc.ssn_similarity("5678", "1234") == 0.0

    def test_empty_input(self):
        assert fc.ssn_similarity("", "5678") == 0.0


class TestMemberIdSimilarity:
    def test_exact_match(self):
        assert fc.member_id_similarity("MBR100001", "MBR100001") == 1.0

    def test_single_typo(self):
        # One character different — should be high similarity
        score = fc.member_id_similarity("MBR100001", "MBR100002")
        assert score >= 0.85

    def test_completely_different(self):
        score = fc.member_id_similarity("MBR100001", "XYZ999999")
        assert score < 0.50

    def test_empty_input(self):
        assert fc.member_id_similarity("", "MBR100001") == 0.0
