"""
Seed the database with generated test records.

Run after generate_test_records.py:
    python data/generate_test_records.py
    python seed_data.py
"""

import json
import os
import sys
from datetime import datetime

import jellyfish

from app import create_app
from app.models.database import db, Member


def load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def parse_dob(dob_str):
    formats = ["%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y"]
    for fmt in formats:
        try:
            return datetime.strptime(dob_str.strip(), fmt).date()
        except (ValueError, AttributeError):
            continue
    return None


def seed_members(members_data):
    created = 0
    skipped = 0

    for m in members_data:
        existing = Member.query.filter_by(member_id=m["member_id"]).first()
        if existing:
            skipped += 1
            continue

        dob = parse_dob(m["date_of_birth"])
        last_name_upper = m["last_name"].strip().upper()

        member = Member(
            member_id=m["member_id"],
            first_name=m["first_name"].strip().upper(),
            last_name=last_name_upper,
            date_of_birth=dob,
            address_line1=m.get("address_line1", ""),
            city=m.get("city", ""),
            state=m.get("state", ""),
            zip_code=m.get("zip_code", ""),
            phone=m.get("phone", ""),
            ssn_last4=m.get("ssn_last4", ""),
            provider_npi=m.get("provider_npi", ""),
            plan_id=m.get("plan_id", ""),
            _soundex_last_name=jellyfish.soundex(last_name_upper),
            _zip_prefix=m.get("zip_code", "")[:3],
            _dob_str=m.get("date_of_birth", ""),
        )
        db.session.add(member)
        created += 1

        if created % 100 == 0:
            db.session.commit()
            print(f"  ... inserted {created} members")

    db.session.commit()
    print(f"Seeding complete: {created} created, {skipped} skipped (already exist)")


def main():
    data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    members_path = os.path.join(data_dir, "members.json")

    if not os.path.exists(members_path):
        print(f"Error: {members_path} not found. Run 'python data/generate_test_records.py' first.")
        sys.exit(1)

    members_data = load_json(members_path)
    print(f"Loaded {len(members_data)} member records from {members_path}")

    app = create_app("development")
    with app.app_context():
        db.create_all()
        seed_members(members_data)


if __name__ == "__main__":
    main()
