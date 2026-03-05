from marshmallow import Schema, fields, validate, pre_load
import re


class ClaimInputSchema(Schema):
    """
    Incoming claim from a provider or clearinghouse. Fields are messy by nature —
    names come in ALL CAPS, DOBs in random formats, member_id might be from a
    previous plan year. The schema normalizes what it can before matching.
    """

    claim_id = fields.String(required=False, load_default=None)
    patient_first_name = fields.String(required=True, validate=validate.Length(min=1, max=100))
    patient_last_name = fields.String(required=True, validate=validate.Length(min=1, max=100))
    date_of_birth = fields.String(required=True)
    address_line1 = fields.String(required=False, load_default="")
    city = fields.String(required=False, load_default="")
    state = fields.String(required=False, load_default="")
    zip_code = fields.String(required=False, load_default="")
    member_id = fields.String(required=False, load_default="")
    ssn_last4 = fields.String(required=False, load_default="", validate=validate.Length(max=4))
    phone = fields.String(required=False, load_default="")
    provider_npi = fields.String(required=False, load_default="")

    @pre_load
    def normalize_fields(self, data, **kwargs):
        if "patient_first_name" in data:
            data["patient_first_name"] = data["patient_first_name"].strip().upper()
        if "patient_last_name" in data:
            data["patient_last_name"] = data["patient_last_name"].strip().upper()
        if "phone" in data and data["phone"]:
            data["phone"] = re.sub(r"[^\d]", "", data["phone"])
        return data


class MemberSchema(Schema):
    member_id = fields.String(required=True)
    first_name = fields.String(required=True)
    last_name = fields.String(required=True)
    date_of_birth = fields.String(required=True)
    address_line1 = fields.String(required=False, load_default="")
    city = fields.String(required=False, load_default="")
    state = fields.String(required=False, load_default="")
    zip_code = fields.String(required=False, load_default="")
    phone = fields.String(required=False, load_default="")
    ssn_last4 = fields.String(required=False, load_default="")
    provider_npi = fields.String(required=False, load_default="")
    plan_id = fields.String(required=False, load_default="")


class FeatureScoresSchema(Schema):
    name = fields.Float()
    dob = fields.Float()
    address = fields.Float()
    member_id = fields.Float()
    ssn = fields.Float()
    phone = fields.Float()


class MatchResultSchema(Schema):
    claim_id = fields.String()
    matched_member_id = fields.String(allow_none=True)
    matched_member = fields.Dict(allow_none=True)
    confidence = fields.Float()
    match_status = fields.String(validate=validate.OneOf(["matched", "review", "unmatched"]))
    feature_scores = fields.Nested(FeatureScoresSchema)
    explanation = fields.String()
    candidates_evaluated = fields.Integer()


class BatchClaimInputSchema(Schema):
    claims = fields.List(fields.Nested(ClaimInputSchema), required=True, validate=validate.Length(min=1, max=500))
