import os


class Config:
    """Base configuration shared across all environments."""
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-key-change-in-production")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Matching thresholds — tuned on labeled dataset of ~2k claim-member pairs.
    # 0.85 gave us the best precision without dropping too many true matches.
    MATCH_THRESHOLD_AUTO = float(os.environ.get("MATCH_THRESHOLD_AUTO", 0.85))
    MATCH_THRESHOLD_REVIEW = float(os.environ.get("MATCH_THRESHOLD_REVIEW", 0.60))

    # Feature weights from logistic regression on the training set.
    # Name and DOB carry the most signal; member_id is surprisingly noisy
    # because payers re-use and recycle IDs across plan years.
    FEATURE_WEIGHTS = {
        "name": float(os.environ.get("WEIGHT_NAME", 0.30)),
        "dob": float(os.environ.get("WEIGHT_DOB", 0.25)),
        "address": float(os.environ.get("WEIGHT_ADDRESS", 0.20)),
        "member_id": float(os.environ.get("WEIGHT_MEMBER_ID", 0.15)),
        "ssn": float(os.environ.get("WEIGHT_SSN", 0.10)),
    }

    # Blocking reduces candidate set from thousands to a handful.
    # With DOB + soundex(last_name[:3]) + zip[:3], we cut candidates by ~95%.
    BLOCKING_ZIP_PREFIX_LEN = 3
    BLOCKING_NAME_PREFIX_LEN = 3

    API_VERSION = "1.2.0"


class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "postgresql://claims_user:claims_pass@localhost:5432/claims_matching",
    )


class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    MATCH_THRESHOLD_AUTO = 0.85
    MATCH_THRESHOLD_REVIEW = 0.60


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}
