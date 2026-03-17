"""
Generate realistic test data for the claims matching system.

Creates 1000 member records and 500 claim records with varying levels of
data quality: exact matches, typos, address changes, and wrong member IDs.
Output is JSON files that seed_data.py loads into the database.
"""

import json
import os
import random
import string
from datetime import date, timedelta

random.seed(42)

FIRST_NAMES = [
    "James", "Mary", "Robert", "Patricia", "John", "Jennifer", "Michael",
    "Linda", "David", "Elizabeth", "William", "Barbara", "Richard", "Susan",
    "Joseph", "Jessica", "Thomas", "Sarah", "Christopher", "Karen", "Daniel",
    "Lisa", "Matthew", "Nancy", "Anthony", "Betty", "Mark", "Margaret",
    "Ishaan", "Priya", "Raj", "Anita", "Sanjay", "Meera", "Vikram", "Neha",
    "Alejandro", "Maria", "Carlos", "Rosa", "Luis", "Ana", "Miguel", "Carmen",
    "Wei", "Yan", "Jin", "Mei", "Hiro", "Yuki", "Ahmed", "Fatima",
    "Emmanuel", "Grace", "Kwame", "Amara", "Oluwaseun", "Chioma",
]

LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez",
    "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin",
    "Gupta", "Patel", "Shah", "Kumar", "Singh", "Sharma", "Reddy", "Nair",
    "Chen", "Wang", "Li", "Zhang", "Liu", "Yang", "Kim", "Park",
    "Nguyen", "Tran", "Okafor", "Mensah", "Ibrahim", "Cohen", "Murphy",
]

STREETS = [
    "Main St", "Oak Ave", "Maple Dr", "Cedar Ln", "Elm St", "Pine Rd",
    "Washington Blvd", "Park Ave", "Lake Dr", "River Rd", "Highland Ave",
    "Sunset Blvd", "Broadway", "Market St", "Church St", "Mill Rd",
    "Spring St", "Valley Dr", "Forest Ave", "Meadow Ln",
]

CITIES_STATES_ZIPS = [
    ("Dallas", "TX", "75201"), ("Austin", "TX", "78701"),
    ("Houston", "TX", "77001"), ("San Antonio", "TX", "78201"),
    ("Phoenix", "AZ", "85001"), ("Tucson", "AZ", "85701"),
    ("Los Angeles", "CA", "90001"), ("San Francisco", "CA", "94101"),
    ("New York", "NY", "10001"), ("Brooklyn", "NY", "11201"),
    ("Chicago", "IL", "60601"), ("Miami", "FL", "33101"),
    ("Atlanta", "GA", "30301"), ("Denver", "CO", "80201"),
    ("Seattle", "WA", "98101"), ("Portland", "OR", "97201"),
    ("Boston", "MA", "02101"), ("Philadelphia", "PA", "19101"),
]

# Realistic name typos/variations
NAME_TYPOS = {
    "Michael": ["Micheal", "Michel", "Michale"],
    "Jennifer": ["Jenifer", "Jeniffer", "Jnnifer"],
    "Elizabeth": ["Elisabeth", "Elizbeth", "Elizabet"],
    "Christopher": ["Cristopher", "Christoper", "Christpher"],
    "Ishaan": ["Ishan", "Ishann", "Eshan"],
    "Gupta": ["Gupte", "Gopta", "Gpta"],
    "Smith": ["Smyth", "Smithe", "Smth"],
    "Johnson": ["Johnsen", "Jonson", "Jhonson"],
    "Williams": ["Willams", "Wiliams", "Willliams"],
    "Rodriguez": ["Rodrigues", "Rodriquez", "Rodrigez"],
    "Martinez": ["Martines", "Martnez", "Martinz"],
    "Hernandez": ["Hernadez", "Hernandes", "Hrenandez"],
}

NICKNAMES = {
    "James": "Jim", "Robert": "Bob", "William": "Bill",
    "Richard": "Rick", "Michael": "Mike", "Christopher": "Chris",
    "Joseph": "Joe", "Thomas": "Tom", "Daniel": "Dan",
    "Matthew": "Matt", "Anthony": "Tony", "Jennifer": "Jen",
    "Elizabeth": "Beth", "Patricia": "Pat", "Margaret": "Maggie",
}


def generate_member_id():
    return f"MBR{random.randint(100000, 999999)}"


def generate_phone():
    return f"{random.randint(200, 999)}{random.randint(1000000, 9999999)}"


def generate_ssn_last4():
    return f"{random.randint(1000, 9999)}"


def generate_npi():
    return f"{random.randint(1000000000, 1999999999)}"


def generate_dob():
    start = date(1940, 1, 1)
    end = date(2005, 12, 31)
    delta = end - start
    return start + timedelta(days=random.randint(0, delta.days))


def generate_members(n=1000):
    members = []
    for i in range(n):
        first = random.choice(FIRST_NAMES)
        last = random.choice(LAST_NAMES)
        city, state, zip_base = random.choice(CITIES_STATES_ZIPS)
        zip_code = f"{int(zip_base) + random.randint(0, 99):05d}"
        street_num = random.randint(100, 9999)
        street = random.choice(STREETS)

        members.append({
            "member_id": generate_member_id(),
            "first_name": first,
            "last_name": last,
            "date_of_birth": generate_dob().isoformat(),
            "address_line1": f"{street_num} {street}",
            "city": city,
            "state": state,
            "zip_code": zip_code,
            "phone": generate_phone(),
            "ssn_last4": generate_ssn_last4(),
            "provider_npi": generate_npi(),
            "plan_id": f"PLAN-{random.choice(['GOLD', 'SILVER', 'BRONZE', 'PLATINUM'])}-{random.randint(100, 999)}",
        })
    return members


def generate_claims(members, n=500):
    """
    Generate claims with varying data quality:
    - 300 exact matches (clean data from the member record)
    - 100 with typos/name variations
    - 50 with address changes (member moved)
    - 50 with wrong member IDs
    """
    claims = []

    # 300 exact matches
    for i in range(300):
        member = random.choice(members)
        claims.append(_exact_match_claim(member, f"CLM-EXACT-{i:04d}"))

    # 100 with typos/name variations
    for i in range(100):
        member = random.choice(members)
        claims.append(_typo_claim(member, f"CLM-TYPO-{i:04d}"))

    # 50 with address changes
    for i in range(50):
        member = random.choice(members)
        claims.append(_address_change_claim(member, f"CLM-ADDR-{i:04d}"))

    # 50 with wrong member IDs
    for i in range(50):
        member = random.choice(members)
        claims.append(_wrong_id_claim(member, f"CLM-WRONGID-{i:04d}"))

    random.shuffle(claims)
    return claims


def _exact_match_claim(member, claim_id):
    return {
        "claim_id": claim_id,
        "patient_first_name": member["first_name"],
        "patient_last_name": member["last_name"],
        "date_of_birth": member["date_of_birth"],
        "address_line1": member["address_line1"],
        "city": member["city"],
        "state": member["state"],
        "zip_code": member["zip_code"],
        "member_id": member["member_id"],
        "ssn_last4": member["ssn_last4"],
        "phone": member["phone"],
        "expected_member_id": member["member_id"],
        "variation_type": "exact",
    }


def _typo_claim(member, claim_id):
    claim = _exact_match_claim(member, claim_id)
    claim["variation_type"] = "typo"

    variation = random.choice(["first_name_typo", "last_name_typo", "nickname", "truncation"])

    if variation == "first_name_typo":
        first = member["first_name"]
        if first in NAME_TYPOS:
            claim["patient_first_name"] = random.choice(NAME_TYPOS[first])
        else:
            claim["patient_first_name"] = _introduce_typo(first)

    elif variation == "last_name_typo":
        last = member["last_name"]
        if last in NAME_TYPOS:
            claim["patient_last_name"] = random.choice(NAME_TYPOS[last])
        else:
            claim["patient_last_name"] = _introduce_typo(last)

    elif variation == "nickname":
        first = member["first_name"]
        if first in NICKNAMES:
            claim["patient_first_name"] = NICKNAMES[first]

    elif variation == "truncation":
        # EDI fixed-width fields sometimes truncate long names
        claim["patient_first_name"] = member["first_name"][:5]
        claim["patient_last_name"] = member["last_name"][:6]

    return claim


def _address_change_claim(member, claim_id):
    """Member moved — name and DOB match, but address is different."""
    claim = _exact_match_claim(member, claim_id)
    claim["variation_type"] = "address_change"

    city, state, zip_base = random.choice(CITIES_STATES_ZIPS)
    street_num = random.randint(100, 9999)
    street = random.choice(STREETS)

    claim["address_line1"] = f"{street_num} {street}"
    claim["city"] = city
    claim["state"] = state
    claim["zip_code"] = f"{int(zip_base) + random.randint(0, 99):05d}"

    return claim


def _wrong_id_claim(member, claim_id):
    """Provider submitted wrong member ID, but demographics are correct."""
    claim = _exact_match_claim(member, claim_id)
    claim["variation_type"] = "wrong_member_id"

    # Generate a plausible-but-wrong member ID
    wrong_id = generate_member_id()
    while wrong_id == member["member_id"]:
        wrong_id = generate_member_id()
    claim["member_id"] = wrong_id

    return claim


def _introduce_typo(name):
    """Introduce a realistic single-character typo."""
    if len(name) < 2:
        return name
    idx = random.randint(0, len(name) - 1)
    typo_type = random.choice(["swap", "delete", "substitute"])

    chars = list(name)
    if typo_type == "swap" and idx < len(chars) - 1:
        chars[idx], chars[idx + 1] = chars[idx + 1], chars[idx]
    elif typo_type == "delete":
        chars.pop(idx)
    elif typo_type == "substitute":
        chars[idx] = random.choice(string.ascii_lowercase)
    return "".join(chars)


def main():
    output_dir = os.path.dirname(os.path.abspath(__file__))

    print("Generating 1000 member records...")
    members = generate_members(1000)

    print("Generating 500 claim records...")
    claims = generate_claims(members, 500)

    members_path = os.path.join(output_dir, "members.json")
    claims_path = os.path.join(output_dir, "claims.json")

    with open(members_path, "w") as f:
        json.dump(members, f, indent=2)
    print(f"Wrote {len(members)} members to {members_path}")

    with open(claims_path, "w") as f:
        json.dump(claims, f, indent=2)
    print(f"Wrote {len(claims)} claims to {claims_path}")

    # Quick stats
    variation_counts = {}
    for c in claims:
        vtype = c.get("variation_type", "unknown")
        variation_counts[vtype] = variation_counts.get(vtype, 0) + 1
    print(f"\nClaim variations: {variation_counts}")


if __name__ == "__main__":
    main()
