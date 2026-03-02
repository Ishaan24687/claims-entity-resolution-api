# Claims Entity Resolution API

At Lantern, one of the biggest headaches in claims processing was matching incoming provider claims to the right member record. Names are misspelled, addresses change, and sometimes the member ID is just wrong. I built a probabilistic matching system that handles all of this.

This is the Flask API that wraps the matching engine. A provider submits a claim with whatever demographics they have — patient name, DOB, address, member ID — and the API returns the best matching member record with a confidence score. If the confidence is high enough, it auto-matches. If it's in the gray zone, it flags the claim for manual review.

## The Problem

Claims come in with unreliable identifiers:
- **Name variations**: "Ishaan Gupta" vs "ISHAN GUPTE" vs "I. Gupta"
- **Address changes**: member moved since enrollment
- **Wrong member IDs**: provider has an old ID from a previous plan year, or a typo
- **DOB format issues**: MM/DD/YYYY vs DD/MM/YYYY from international providers
- **Missing fields**: SSN, phone, or address just isn't on the claim

Before this system, matching was manual. A team of 8 people would eyeball claims against member records. It took 3-5 minutes per claim. We were processing about 50k claims per month and the backlog kept growing.

## How the Matching Works

The pipeline has four steps:

### 1. Blocking

Before comparing a claim against every member in the database, I narrow the candidate set using blocking keys. This is critical for performance — without blocking, matching one claim against 500k members means 500k Jaro-Winkler calculations.

I use three blocking keys:
- **DOB**: exact date of birth match (cuts candidates by ~99.7%)
- **Name soundex**: first 3 characters of the Soundex code of the last name (catches phonetic variants)
- **ZIP prefix**: first 3 digits of the ZIP code (geographic region)

A candidate needs to match on at least 2 of these 3 blocks to proceed. This reduces the candidate set by about 95%.

### 2. Feature Comparison

For each candidate, I compute similarity scores for every available field:

| Feature | Algorithm | Why |
|---------|-----------|-----|
| Name | Jaro-Winkler + Soundex | Jaro-Winkler weights prefix matches higher, which works well for names where the first few characters are usually right |
| DOB | Exact match + transposition detection | Catches MM/DD vs DD/MM swaps from international providers |
| Address | Token Jaccard + Jaro-Winkler | Token-based because word order doesn't matter and extra tokens (apt numbers) only slightly reduce the score |
| Member ID | Levenshtein distance | Catches single-character typos in IDs |
| SSN (last 4) | Exact or 1-digit-off match | Partial credit for single digit typos |
| Phone | Digit normalization + last-7 match | Area codes change when people move |

### 3. Weighted Scoring

Each feature score is combined using weights from a logistic regression I trained on ~2k labeled claim-member pairs:

| Feature | Weight | Why |
|---------|--------|-----|
| Name | 0.30 | Most discriminating — catches the "right person, wrong everything else" case |
| DOB | 0.25 | Very strong signal, rarely wrong when it matches |
| Address | 0.20 | Good signal but degrades over time as people move |
| Member ID | 0.15 | Noisy — payers recycle IDs across plan years |
| SSN (last 4) | 0.10 | Only 4 digits so collisions happen with large member populations |

### 4. Decision

- **>= 0.85**: auto-match (high confidence)
- **0.60 - 0.85**: flag for manual review
- **< 0.60**: no match

## Results

On our labeled test set of 2,000 claim-member pairs:
- **Precision**: 90% (of claims we auto-matched, 90% were correct)
- **Recall**: 85% (we correctly matched 85% of true matches)
- **Review rate**: ~15% of claims flagged for manual review (down from 100%)
- **Adjudication time**: reduced by 60% overall

## API Documentation

### `POST /match`

Match a single claim to a member record.

**Request:**
```json
{
  "patient_first_name": "Ishaan",
  "patient_last_name": "Gupta",
  "date_of_birth": "1990-03-15",
  "address_line1": "1234 Main St",
  "city": "Dallas",
  "state": "TX",
  "zip_code": "75201",
  "member_id": "MBR100001",
  "ssn_last4": "5678",
  "phone": "214-555-1234"
}
```

**Response:**
```json
{
  "claim_id": "a1b2c3d4e5f6",
  "matched_member_id": "MBR100001",
  "matched_member": {
    "member_id": "MBR100001",
    "first_name": "ISHAAN",
    "last_name": "GUPTA",
    "date_of_birth": "1990-03-15",
    "address_line1": "1234 Main St",
    "city": "Dallas",
    "state": "TX",
    "zip_code": "75201"
  },
  "confidence": 0.9623,
  "match_status": "matched",
  "feature_scores": {
    "name": 1.0,
    "dob": 1.0,
    "address": 0.98,
    "member_id": 1.0,
    "ssn": 1.0,
    "phone": 1.0
  },
  "explanation": "Overall confidence: 0.96. Name is an exact or near-exact match. Date of birth matches exactly. Address matches well. Member ID matches exactly. SSN last 4 digits match.",
  "candidates_evaluated": 3
}
```

### `POST /batch`

Match multiple claims at once. Each claim is processed independently.

**Request:**
```json
{
  "claims": [
    {
      "patient_first_name": "Ishaan",
      "patient_last_name": "Gupta",
      "date_of_birth": "1990-03-15",
      "zip_code": "75201",
      "member_id": "MBR100001"
    },
    {
      "patient_first_name": "Priya",
      "patient_last_name": "Patel",
      "date_of_birth": "1985-07-22",
      "zip_code": "78701",
      "member_id": "MBR100002"
    }
  ]
}
```

**Response:**
```json
{
  "summary": {
    "total": 2,
    "matched": 2,
    "review": 0,
    "unmatched": 0,
    "errors": 0
  },
  "results": [...]
}
```

### `GET /match/<claim_id>/candidates`

Show all candidate members for a previously matched claim with individual feature scores.

### `GET /members`

List members (paginated). Query params: `page`, `per_page`.

### `POST /members`

Add a new member record. Precomputes blocking keys at insert time.

### `GET /members/<member_id>`

Get a single member record.

### `GET /health`

Health check: DB connection status, API version, matching engine type.

## Running Locally

```bash
# Clone and set up
git clone https://github.com/ishaangupta/claims-entity-resolution-api.git
cd claims-entity-resolution-api
cp .env.example .env
pip install -r requirements.txt

# Start PostgreSQL
docker-compose up db -d

# Generate test data and seed the database
make seed

# Run the API
make run
```

Or run everything in Docker:

```bash
docker-compose up --build
```

## Running Tests

```bash
make test
```

Tests use an in-memory SQLite database so no PostgreSQL needed.

## Project Structure

```
claims-entity-resolution-api/
├── app/
│   ├── __init__.py              # Flask app factory
│   ├── config.py                # Config classes (dev/prod/test)
│   ├── matching/
│   │   ├── engine.py            # Core matching pipeline
│   │   ├── blocking.py          # Blocking strategies
│   │   ├── features.py          # Fuzzy matching features
│   │   └── postprocess.py       # Post-processing and explanations
│   ├── models/
│   │   ├── database.py          # SQLAlchemy models
│   │   └── schemas.py           # Marshmallow schemas
│   └── routes/
│       ├── match.py             # /match, /batch, /candidates
│       ├── health.py            # /health
│       └── members.py           # /members CRUD
├── data/
│   └── generate_test_records.py # Test data generator
├── tests/
│   ├── test_api.py              # Route tests
│   ├── test_matching.py         # Engine tests
│   └── test_features.py         # Feature function tests
├── seed_data.py                 # DB seeder
├── Dockerfile
├── docker-compose.yml
├── Makefile
└── requirements.txt
```
