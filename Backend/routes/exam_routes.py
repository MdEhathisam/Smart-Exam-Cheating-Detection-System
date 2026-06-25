import hashlib
import hmac
import time
from functools import wraps

import jwt
from flask import Blueprint, current_app, jsonify, request

from models.exam_model import exam_state

exam_bp = Blueprint("exam", __name__)


def candidate_token_required(func):
    @wraps(func)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        parts = auth_header.split(" ")
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return jsonify({"error": "Authorization token is required"}), 401

        secret = current_app.config.get("JWT_SECRET") or current_app.config.get("SECRET_KEY")
        try:
            payload = jwt.decode(parts[1], secret, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token has expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid token"}), 401

        if payload.get("role") != "candidate":
            return jsonify({"error": "Candidate access only"}), 403
        if not bool(payload.get("mfa_verified")):
            return jsonify({"error": "MFA completion required before exam access"}), 403

        request.user = payload
        return func(*args, **kwargs)

    return decorated


def _validate_desktop_signature():
    secret = str(current_app.config.get("DESKTOP_AGENT_SECRET", "")).strip()
    if not secret:
        raise ValueError("Desktop agent secret is not configured")

    signature = (request.headers.get("X-Desktop-Agent-Signature") or "").strip().lower()
    timestamp = (request.headers.get("X-Desktop-Agent-Timestamp") or "").strip()
    if not signature or not timestamp:
        raise ValueError("Desktop agent signature headers are required")

    try:
        timestamp_value = int(timestamp)
    except (TypeError, ValueError):
        raise ValueError("Invalid desktop agent timestamp")

    now = int(time.time())
    if abs(now - timestamp_value) > 120:
        raise ValueError("Desktop agent signature timestamp expired")

    body_text = request.get_data(cache=True, as_text=True) or ""
    message = f"{timestamp}.{body_text}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise ValueError("Invalid desktop agent signature")


@exam_bp.route("/questions/<int:exam_id>", methods=["GET"])
@candidate_token_required
def get_questions(exam_id):
    try:
        exam_state.ensure_candidate_exam_access(exam_id, request.user["user_id"])
        payload = exam_state.get_exam_questions(exam_id)
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 503
    except PermissionError as error:
        return jsonify({"error": str(error)}), 403
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"exam_id": exam_id, **payload}), 200


@exam_bp.route("/current", methods=["GET"])
@candidate_token_required
def get_current_exam():
    exam = exam_state.get_candidate_current_exam(request.user["user_id"])
    if not exam:
        return jsonify({"error": "No exam assigned to this candidate"}), 404
    return jsonify({"exam": exam}), 200


@exam_bp.route("/violation", methods=["POST"])
@candidate_token_required
def record_violation():
    data = request.get_json(silent=True) or {}
    exam_id = int(data.get("exam_id", 1))
    violation_type = data.get("violation_type", "TAB_SWITCH")
    description = data.get("description", "")
    try:
        exam_state.ensure_candidate_exam_access(exam_id, request.user["user_id"])
        result = exam_state.ingest_telemetry(
            exam_id=exam_id,
            event_type=violation_type,
            metrics={"description": description, "count": 1},
            candidate_id=int(request.user["user_id"]),
        )
    except PermissionError as error:
        return jsonify({"error": str(error)}), 403
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify(result), 200


@exam_bp.route("/submit", methods=["POST"])
@candidate_token_required
def submit_exam():
    data = request.get_json(silent=True) or {}
    try:
        exam_state.ensure_candidate_exam_access(int(data.get("exam_id", 1)), request.user["user_id"])
        result = exam_state.submit_exam(
            exam_id=int(data.get("exam_id", 1)),
            answers=data.get("answers"),
            auto=bool(data.get("auto", False)),
            violations=int(data.get("violations", 0)),
        )
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 503
    except PermissionError as error:
        return jsonify({"error": str(error)}), 403
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify(result), 200


@exam_bp.route("/telemetry", methods=["POST"])
@candidate_token_required
def ingest_telemetry():
    data = request.get_json(silent=True) or {}
    exam_id = int(data.get("exam_id", 1))
    try:
        exam_state.ensure_candidate_exam_access(exam_id, request.user["user_id"])
        result = exam_state.ingest_telemetry(
            exam_id=exam_id,
            event_type=data.get("event_type", "MANUAL_FLAG"),
            metrics=data.get("metrics") or {},
            candidate_id=int(request.user["user_id"]),
        )
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 503
    except PermissionError as error:
        return jsonify({"error": str(error)}), 403
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify(result), 200


@exam_bp.route("/appeals", methods=["GET", "POST"])
@candidate_token_required
def appeals():
    if request.method == "GET":
        exam_id = request.args.get("exam_id", type=int)
        if exam_id is not None:
            try:
                exam_state.ensure_candidate_exam_access(exam_id, request.user["user_id"])
            except PermissionError as error:
                return jsonify({"error": str(error)}), 403
            except ValueError as error:
                return jsonify({"error": str(error)}), 400
        return jsonify({"appeals": exam_state.get_appeals(exam_id=exam_id, candidate_id=request.user["user_id"])}), 200

    data = request.get_json(silent=True) or {}
    exam_id = int(data.get("exam_id", 1))
    try:
        exam_state.ensure_candidate_exam_access(exam_id, request.user["user_id"])
    except PermissionError as error:
        return jsonify({"error": str(error)}), 403
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    appeal = exam_state.create_appeal(
        exam_id=exam_id,
        candidate_id=int(request.user["user_id"]),
        incident_id=int(data.get("incident_id", 0)),
        reason=(data.get("reason") or "").strip() or "Candidate requested manual review.",
    )
    return jsonify({"appeal": appeal}), 201


@exam_bp.route("/desktop-attestation", methods=["POST"])
def desktop_attestation():
    try:
        _validate_desktop_signature()
    except ValueError as error:
        return jsonify({"error": str(error)}), 401

    data = request.get_json(silent=True) or {}
    exam_id = int(data.get("exam_id", 0))
    candidate_id = int(data.get("candidate_id", 0))
    signals = data.get("signals") or []

    if exam_id <= 0 or candidate_id <= 0:
        return jsonify({"error": "exam_id and candidate_id are required"}), 400
    if not isinstance(signals, list) or len(signals) == 0:
        return jsonify({"error": "signals must be a non-empty array"}), 400

    try:
        exam_state.ensure_candidate_exam_access(exam_id, candidate_id)
    except PermissionError as error:
        return jsonify({"error": str(error)}), 403
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    results = []
    for signal in signals[:20]:
        event_type = (signal.get("event_type") or "MANUAL_FLAG").upper()
        metrics = signal.get("metrics") or {}
        if not isinstance(metrics, dict):
            metrics = {}
        metrics["source"] = "desktop_agent"
        metrics["trust_level"] = "high"
        result = exam_state.ingest_telemetry(
            exam_id=exam_id,
            event_type=event_type,
            metrics=metrics,
            candidate_id=candidate_id,
        )
        results.append(
            {
                "event_type": event_type,
                "triggered": bool((result.get("evaluation") or {}).get("triggered")),
                "violations": result.get("violations"),
            }
        )

    return jsonify({"accepted": len(results), "results": results}), 200


@exam_bp.route("/desktop-submit", methods=["POST"])
def desktop_submit():
    try:
        _validate_desktop_signature()
    except ValueError as error:
        return jsonify({"error": str(error)}), 401

    data = request.get_json(silent=True) or {}
    exam_id = int(data.get("exam_id", 0))
    candidate_id = int(data.get("candidate_id", 0))
    answers = data.get("answers") or {}

    if exam_id <= 0 or candidate_id <= 0:
        return jsonify({"error": "exam_id and candidate_id are required"}), 400
    if not isinstance(answers, dict):
        return jsonify({"error": "answers must be an object"}), 400

    try:
        exam_state.ensure_candidate_exam_access(exam_id, candidate_id)
        result = exam_state.submit_exam(
            exam_id=exam_id,
            answers=answers,
            auto=bool(data.get("auto", False)),
            violations=int(data.get("violations", 0)),
        )
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 503
    except PermissionError as error:
        return jsonify({"error": str(error)}), 403
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    return jsonify(result), 200
