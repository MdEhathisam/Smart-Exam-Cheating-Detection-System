def _threshold_exceeded(actual, limit, comparison="gte"):
    if comparison == "gt":
        return actual > limit
    return actual >= limit


def _build_result(triggered, severity, description, score, recommended_action="review"):
    return {
        "triggered": triggered,
        "severity": severity,
        "description": description,
        "score": score,
        "recommended_action": recommended_action,
    }


def evaluate_event(rules, event_type, metrics=None):
    metrics = metrics or {}
    event_type = (event_type or "MANUAL_FLAG").upper()

    if event_type == "TAB_SWITCH":
        count = int(metrics.get("count", 1))
        limit = int(rules.get("tab_switch_limit", 3))
        triggered = _threshold_exceeded(count, limit)
        severity = "high" if triggered else "medium"
        description = f"Tab switch count reached {count} of {limit}."
        return _build_result(triggered, severity, description, min(100, count * 20), "pause_exam")

    if event_type == "FULLSCREEN_EXIT":
        count = int(metrics.get("count", 1))
        limit = int(rules.get("fullscreen_exit_limit", 2))
        triggered = _threshold_exceeded(count, limit)
        severity = "high" if triggered else "medium"
        description = f"Fullscreen exited {count} time(s)."
        return _build_result(triggered, severity, description, min(100, 30 + count * 15), "warn_candidate")

    if event_type == "COPY_PASTE":
        count = int(metrics.get("count", 1))
        limit = int(rules.get("clipboard_events_limit", 2))
        triggered = _threshold_exceeded(count, limit)
        severity = "medium" if triggered else "low"
        description = f"Clipboard interaction detected {count} time(s)."
        return _build_result(triggered, severity, description, min(100, count * 18), "warn_candidate")

    if event_type == "KEYSTROKE_ANOMALY":
        wpm = float(metrics.get("wpm", 0))
        limit = float(rules.get("typing_speed_wpm", 150))
        triggered = _threshold_exceeded(wpm, limit, "gt")
        severity = "medium" if triggered else "low"
        description = f"Typing speed measured at {wpm:.1f} WPM against limit {limit:.0f}."
        return _build_result(triggered, severity, description, min(100, int((wpm / max(limit, 1)) * 45)), "review")

    if event_type == "MOUSE_ANOMALY":
        movement = float(metrics.get("movement_rate", 0))
        limit = float(rules.get("movement_threshold", 5))
        triggered = _threshold_exceeded(movement, limit, "gt")
        severity = "medium" if triggered else "low"
        description = f"Mouse movement burst recorded at {movement:.2f} against limit {limit:.2f}."
        return _build_result(triggered, severity, description, min(100, int(movement * 12)), "review")

    if event_type == "AUDIO_ALERT":
        level = float(metrics.get("level", 0))
        limit = float(rules.get("audio_threshold", 7))
        triggered = _threshold_exceeded(level, limit, "gt")
        severity = "high" if triggered else "low"
        description = f"Audio level reached {level:.2f} with threshold {limit:.2f}."
        return _build_result(triggered, severity, description, min(100, int(level * 10)), "review")

    if event_type == "MULTI_FACE":
        faces = int(metrics.get("faces", 0))
        limit = int(rules.get("multiple_faces_threshold", 1))
        triggered = _threshold_exceeded(faces, limit + 1, "gte")
        severity = "critical" if triggered else "low"
        description = f"Detected {faces} face(s) in camera frame."
        return _build_result(triggered, severity, description, min(100, faces * 30), "pause_exam")

    if event_type == "GAZE_AWAY":
        seconds = float(metrics.get("duration_seconds", 0))
        limit = float(rules.get("gaze_away_seconds", 8))
        triggered = _threshold_exceeded(seconds, limit, "gt")
        severity = "medium" if triggered else "low"
        description = f"Candidate gaze left screen for {seconds:.1f} seconds."
        return _build_result(triggered, severity, description, min(100, int(seconds * 8)), "warn_candidate")

    if event_type == "EYE_CLOSURE":
        seconds = float(metrics.get("duration_seconds", 0))
        limit = float(rules.get("eye_closure_seconds", 5))
        triggered = _threshold_exceeded(seconds, limit, "gt")
        severity = "medium" if triggered else "low"
        description = f"Eyes remained closed for {seconds:.1f} seconds."
        return _build_result(triggered, severity, description, min(100, int(seconds * 10)), "review")

    if event_type == "POSTURE_ALERT":
        movement = float(metrics.get("movement_score", 0))
        limit = float(rules.get("movement_threshold", 5))
        triggered = _threshold_exceeded(movement, limit, "gt")
        severity = "medium" if triggered else "low"
        description = f"Posture movement score reached {movement:.1f}."
        return _build_result(triggered, severity, description, min(100, int(movement * 10)), "review")

    if event_type == "DISTANCE_ANOMALY":
        ratio = float(metrics.get("face_ratio", 0))
        minimum = float(rules.get("distance_ratio_min", 0.05))
        maximum = float(rules.get("distance_ratio_max", 0.45))
        triggered = ratio < minimum or ratio > maximum
        severity = "medium" if triggered else "low"
        description = (
            f"Face distance ratio measured at {ratio:.3f}; allowed range is {minimum:.3f} to {maximum:.3f}."
        )
        return _build_result(triggered, severity, description, min(100, int(abs(ratio - ((minimum + maximum) / 2)) * 220)), "warn_candidate")

    if event_type == "NETWORK_CHANGE":
        count = int(metrics.get("count", 1))
        limit = int(rules.get("network_change_limit", 2))
        triggered = _threshold_exceeded(count, limit)
        severity = "high" if triggered else "medium"
        description = f"Network state changed {count} time(s) during the exam."
        return _build_result(triggered, severity, description, min(100, 20 + count * 20), "review")

    if event_type == "DEVICE_CHANGE":
        count = int(metrics.get("count", 1))
        limit = int(rules.get("device_change_limit", 1))
        triggered = _threshold_exceeded(count, limit)
        severity = "high" if triggered else "medium"
        description = f"Input or media device changed {count} time(s)."
        return _build_result(triggered, severity, description, min(100, 25 + count * 25), "review")

    if event_type == "USB_DEVICE_CHANGE":
        count = int(metrics.get("count", 1))
        limit = int(rules.get("device_change_limit", 1))
        triggered = _threshold_exceeded(count, limit)
        severity = "high" if triggered else "medium"
        description = f"USB device list changed {count} time(s)."
        return _build_result(triggered, severity, description, min(100, 20 + count * 20), "review")

    if event_type == "VPN_SUSPECT":
        indicator = float(metrics.get("indicator", 0))
        triggered = indicator >= 0.75
        severity = "high" if triggered else "low"
        description = "Network characteristics indicate potential VPN/proxy usage."
        return _build_result(triggered, severity, description, 85 if triggered else 10, "review")

    if event_type == "CAMERA_HEARTBEAT":
        description = "Camera monitoring heartbeat received."
        return _build_result(False, "low", description, 0, "none")

    if event_type == "CAMERA_BLOCKED":
        description = "Camera permission blocked or unavailable during a strict proctored exam."
        return _build_result(True, "high", description, 88, "pause_exam")

    if event_type == "QUESTION_BANK_ACCESS":
        triggered = bool(metrics.get("outside_window", False))
        severity = "critical" if triggered else "low"
        description = "Question bank access outside approved exam window detected." if triggered else "Question bank access recorded within approved window."
        return _build_result(triggered, severity, description, 95 if triggered else 0, "lock_content")

    if event_type == "SCREEN_SHARE_ATTEMPT":
        triggered = True
        description = "Potential screen sharing shortcut or display capture attempt detected."
        return _build_result(triggered, "high", description, 90, "pause_exam")

    return _build_result(True, "medium", f"Manual review requested for {event_type}.", 50, "review")


def check_tab_switch(count=1, rules=None):
    return evaluate_event(rules or {}, "TAB_SWITCH", {"count": count})


def check_multiple_faces(faces=2, rules=None):
    return evaluate_event(rules or {}, "MULTI_FACE", {"faces": faces})
