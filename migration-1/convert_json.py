
import json
import sys
from pathlib import Path


def transform_life_insurance_answers(data):
    """Coerce InsuranceQuestion.answer from Boolean to String.

    The schema for InsuranceQuestionInput.answer was changed from Boolean to String
    (commit 27606a098). Old migrated data stored answers as bare booleans, e.g.:

        lifeInsuranceDetails: {
            questions: {
                question1:  { answer: false },
                question2:  { answer: false },
                ...
                question12: { answer: false }
            }
        }

    The updated schema expects strings instead:

        lifeInsuranceDetails: {
            questions: {
                question1:  { answer: "No" },
                question2:  { answer: "No" },
                ...
                question12: { answer: "No" }
            }
        }

    This function walks applicationDecisioningData.{applicant}.insurances.lifeInsuranceDetails.questions
    for student and coApplicant1-4 and converts every bare true → "Yes" / false → "No" in-place.

    Handles both top-level applicationDecisioningData and nested variants
    (e.g. data.applicationDecisioningData, sourceApplicationData.applicationDecisioningData).
    """
    if not isinstance(data, dict):
        return

    add_root = _find_application_decisioning_data(data)
    if add_root is None:
        return

    for applicant_key in ["student", "coApplicant1", "coApplicant2", "coApplicant3", "coApplicant4"]:
        applicant = add_root.get(applicant_key)
        if not isinstance(applicant, dict):
            continue
        insurances = applicant.get("insurances")
        if not isinstance(insurances, dict):
            continue
        life_insurance = insurances.get("lifeInsuranceDetails")
        if not isinstance(life_insurance, dict):
            continue
        questions = life_insurance.get("questions")
        if not isinstance(questions, dict):
            continue
        for question in questions.values():
            if not isinstance(question, dict):
                continue
            answer = question.get("answer")
            if isinstance(answer, bool):
                question["answer"] = "Yes" if answer else "No"


def parse_portal_users_comments(data):
    """Parse migrationData.portalUsersComments from a JSON string into a list.

    Walks every applicationDecisioningData found in the document and, when
    migrationData.portalUsersComments is a plain string, JSON-decodes it in-place
    so the field becomes a proper array instead of an escaped string literal.
    """
    if not isinstance(data, dict):
        return

    add_root = _find_application_decisioning_data(data)
    if not isinstance(add_root, dict):
        return

    migration_data = add_root.get("migrationData")
    if not isinstance(migration_data, dict):
        return

    comments = migration_data.get("portalUsersComments")
    if not isinstance(comments, str):
        return

    try:
        parsed = json.loads(comments)
        if isinstance(parsed, list):
            migration_data["portalUsersComments"] = parsed
    except json.JSONDecodeError:
        pass


def extract_data_value(raw_content):
    """Extract the JSON value from a {data=<json>, key=val, ...} wrapper.

    Migration export files arrive in a non-JSON envelope like:
        {data={"sourceApplicationData":{...}}, appId=E104462, error=, status=..., leadId=...}

    This function locates the JSON object that starts right after 'data=' by walking
    the string and tracking brace depth, then returns that JSON substring.
    If the content does not start with '{data=', it is returned unchanged.
    """
    stripped = raw_content.strip()
    if not stripped.startswith("{data="):
        return stripped

    # The JSON value starts at index 6 (after '{data=') and must begin with '{'
    start = 6
    if start >= len(stripped) or stripped[start] != "{":
        return stripped

    depth = 0
    in_string = False
    escape_next = False
    end = start

    for i in range(start, len(stripped)):
        ch = stripped[i]
        if escape_next:
            escape_next = False
            continue
        if ch == "\\" and in_string:
            escape_next = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i
                break

    return stripped[start:end + 1]



def _find_application_decisioning_data(node, depth=0):
    """Recursively locate the first applicationDecisioningData dict in the tree."""
    if depth > 5 or not isinstance(node, dict):
        return None
    if "applicationDecisioningData" in node and isinstance(node["applicationDecisioningData"], dict):
        return node["applicationDecisioningData"]
    for value in node.values():
        found = _find_application_decisioning_data(value, depth + 1)
        if found is not None:
            return found
    return None


VALID_PERMANENT_ADDRESS_PROOF = {
    "Aadhaar",
    "Passport",
    "Voter",
    "Driving Licence",
    "Latest Utility bill",
    "Latest Tax paid receipt",
    "Corporate LL And Allotment",
    "Self Declaration",
}

VALID_CURRENT_ADDRESS_PROOF = {
    "Aadhaar",
    "Passport",
    "Voter",
    "Driving Licence",
    "Latest Utility Bill (Current)",
    "Latest Tax Paid Receipt (Current)",
    "Corporate LL And Allotment (Current)",
    "None of the above (Current)",
    "Overseas Driving Licence",
    "Overseas Bank Statement",
    "Overseas Utility Bill",
    "Overseas Rental Agreement",
    "Overseas Latest Tax paid receipt",
    "Passport with Overseas Address",
    "None of the above (Overseas)",
}

APPLICANT_KEYS = ["student", "coApplicant1", "coApplicant2", "coApplicant3", "coApplicant4"]


def validate_address_proofs(data):
    """
    Walk customerApplicationData.{applicant}.basicDetails for student and
    coApplicant1-4 and verify permanentAddressProof / currentAddressProof
    values are in their allowed sets.

    Raises ValueError listing every violation found.
    """
    if not isinstance(data, dict):
        return

    # customerApplicationData lives at sourceApplicationData.customerApplicationData
    source = data.get("sourceApplicationData", {})
    cad = source.get("customerApplicationData") if isinstance(source, dict) else None
    if not isinstance(cad, dict):
        return

    errors = []

    for applicant_key in APPLICANT_KEYS:
        applicant = cad.get(applicant_key)
        if not isinstance(applicant, dict):
            continue

        basic = applicant.get("basicDetails")
        if not isinstance(basic, dict):
            continue

        path_prefix = f"customerApplicationData.{applicant_key}.basicDetails"

        perm = basic.get("permanentAddressProof")
        if perm is not None and perm not in VALID_PERMANENT_ADDRESS_PROOF:
            errors.append(
                f"  [{path_prefix}.permanentAddressProof] "
                f"Invalid value '{perm}'. "
                f"Allowed: {sorted(VALID_PERMANENT_ADDRESS_PROOF)}"
            )

        curr = basic.get("currentAddressProof")
        if curr is not None and curr not in VALID_CURRENT_ADDRESS_PROOF:
            errors.append(
                f"  [{path_prefix}.currentAddressProof] "
                f"Invalid value '{curr}'. "
                f"Allowed: {sorted(VALID_CURRENT_ADDRESS_PROOF)}"
            )

    if errors:
        raise ValueError(
            "Address proof validation failed:\n" + "\n".join(errors)
        )


def parse_change_request_document(data):
    """Reshape sanctionTermChanges.changeRequestDocument into a folderId wrapper.

    The field arrives as a raw JSON string, e.g.:
        changeRequestDocument: "[{\"description\":\"\",\"language\":\"eng\",
            \"id\":\"1744107949381-Cibiloverdueclearanceproof.pdf\", ...}]"

    It needs to become:
        changeRequestDocument: {
            "folderId": "[{\"description\":\"\",\"language\":\"eng\",
                \"id\":\"1744107949381-Cibiloverdueclearanceproof.pdf\", ...}]"
        }

    The string value is copied as-is into folderId — no parsing or serialisation.

    Path: sourceApplicationData.applicationDecisioningData
              .migrationData.changeRequest.sanctionTermChanges.changeRequestDocument
    """
    if not isinstance(data, dict):
        return

    try:
        stc = (data["sourceApplicationData"]
                   ["applicationDecisioningData"]
                   ["migrationData"]
                   ["changeRequest"]
                   ["sanctionTermChanges"])
    except (KeyError, TypeError):
        return

    if not isinstance(stc, dict):
        return

    doc = stc.get("changeRequestDocument")
    if not isinstance(doc, str):
        return

    stc["changeRequestDocument"] = {"folderId": doc}



def convert_invalid_json(input_file, output_file):
    try:
        input_path = Path(input_file)
        output_path = Path(output_file)

        # Read the input file
        raw_content = input_path.read_text(encoding="utf-8").strip()

        # Unwrap .json envelope: {"data": "{data={...}}", "message": ..., "status": ...}
        # Some files arrive as a valid JSON object whose "data" key holds the raw
        # {data=...} string. Pull that string out before the normal extraction step.
        try:
            outer = json.loads(raw_content)
            if isinstance(outer, dict) and "data" in outer and isinstance(outer["data"], str):
                raw_content = outer["data"].strip()
        except json.JSONDecodeError:
            pass  # not a JSON envelope — continue with raw content as-is

        # Strip outer wrapper if present: {data=<json>, appId=..., ...} → <json>
        # Migration export files arrive wrapped in a non-JSON envelope with multiple
        # key=value pairs. Extract only the JSON object that is the value of 'data='.
        raw_content = extract_data_value(raw_content)

        # Parse the JSON.  The input may be either:
        #   (a) a plain JSON object/document, or
        #   (b) an escaped JSON string (a JSON string literal containing JSON).
        # Try (a) first — the common case — and fall back to (b) for escaped strings.
        json_data = None
        try:
            json_data = json.loads(raw_content)
        except json.JSONDecodeError:
            unescaped_content = json.loads('"' + raw_content + '"')
            json_data = json.loads(unescaped_content)

        if not isinstance(json_data, dict):
            print(f"Error: parsed JSON is not an object: {type(json_data).__name__}")
            return

        # transform_life_insurance_answers(json_data)
        # Not required anymore — schema no longer needs Boolean→String coercion for
        # lifeInsuranceDetails.questions answers.

        # Parse migrationData.portalUsersComments from an escaped JSON string into a list.
        parse_portal_users_comments(json_data)

        # Parse sanctionTermChanges.changeRequestDocument from an escaped JSON string into a list.
        parse_change_request_document(json_data)

        # Validate permanentAddressProof and currentAddressProof for all applicants.
        # Raises ValueError immediately if any value is outside the allowed set.
        validate_address_proofs(json_data)

        # Write valid, pretty-printed JSON
        with output_path.open("w", encoding="utf-8") as file:
            json.dump(
                json_data,
                file,
                indent=4,
                ensure_ascii=False
            )

        # Verify generated JSON
        with output_path.open("r", encoding="utf-8") as file:
            json.load(file)

        print(f"Successfully converted JSON: {output_path}")

    except ValueError:
        # Validation errors (address proof, etc.) must propagate so callers can halt.
        raise
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON format: {e}") from e


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python convert_json.py <input_file> <output_file>")
        sys.exit(1)

    convert_invalid_json(sys.argv[1], sys.argv[2])
