import threading
import time
from datetime import datetime, timezone

import jwt
from flask import current_app, request
from flask_socketio import SocketIO, emit, join_room, leave_room

from models.exam_model import exam_state
from utils.video_recorder import recording_manager
from database_improved import DatabaseConnection


socketio = SocketIO(cors_allowed_origins="*", async_mode="threading")
_stream_lock = threading.Lock()
_active_streams = {}
_sid_context = {}
_admin_count_lock = threading.Lock()
_admin_exam_count = {}  # exam_id -> count of admins watching a given exam


def _utc_now():
    return datetime.now(timezone.utc).isoformat()


def _decode_token(token):
    secret = current_app.config.get("JWT_SECRET") or current_app.config.get("SECRET_KEY")
    return jwt.decode(token, secret, algorithms=["HS256"])


def _stream_key(exam_id, candidate_id):
    return f"{int(exam_id)}:{int(candidate_id)}"


def _public_stream(value):
    return {
        "stream_key": value.get("stream_key"),
        "exam_id": value.get("exam_id"),
        "candidate_id": value.get("candidate_id"),
        "candidate_email": value.get("candidate_email"),
        "captured_at": value.get("captured_at"),
        "last_seen_ts": value.get("last_seen_ts"),
    }


def _cleanup_streams(max_age_seconds=30):
    now = time.time()
    stale_keys = []
    with _stream_lock:
        for key, value in _active_streams.items():
            if now - float(value.get("last_seen_ts", now)) > max_age_seconds:
                stale_keys.append(key)
        for key in stale_keys:
            del _active_streams[key]
    return stale_keys


def _snapshot_streams(exam_id=None):
    _cleanup_streams()
    with _stream_lock:
        values = [_public_stream(value) for value in _active_streams.values()]
    if exam_id is None:
        return values
    return [item for item in values if int(item.get("exam_id", 0)) == int(exam_id)]


def _get_admin_watching_count(exam_id):
    """Get number of admins watching a specific exam"""
    with _admin_count_lock:
        return _admin_exam_count.get(int(exam_id), 0)


def _increment_admin_watch_count(exam_id):
    """Increment admin watch counter for exam"""
    with _admin_count_lock:
        exam_id = int(exam_id)
        _admin_exam_count[exam_id] = _admin_exam_count.get(exam_id, 0) + 1


def _decrement_admin_watch_count(exam_id):
    """Decrement admin watch counter for exam"""
    with _admin_count_lock:
        exam_id = int(exam_id)
        count = _admin_exam_count.get(exam_id, 1)
        if count > 1:
            _admin_exam_count[exam_id] = count - 1
        else:
            _admin_exam_count.pop(exam_id, None)


def _save_recorded_video_metadata(exam_id, candidate_id, candidate_email, metadata):
    """
    Save recorded video metadata to database
    
    Args:
        exam_id: Exam ID
        candidate_id: Candidate user ID
        candidate_email: Candidate email
        metadata: Video metadata from recorder
    """
    if not metadata:
        print(f"❌ [DB SAVE] Metadata is None/empty, skipping database save")
        return False
    
    try:
        print(f"📝 [DB SAVE] Attempting to save video metadata")
        print(f"   - Exam: {exam_id}, Candidate: {candidate_email}")
        print(f"   - File: {metadata.get('filename')}, Frames: {metadata.get('frame_count')}")
        
        query = """
        INSERT INTO recorded_videos 
        (exam_id, candidate_id, video_filename, file_path, file_size, duration_seconds, 
         frame_count, fps, width, height, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        
        params = (
            exam_id,
            candidate_id,
            metadata.get("filename"),
            metadata.get("file_path"),
            metadata.get("file_size", 0),
            int(round(metadata.get("duration_seconds", 0))),
            metadata.get("frame_count", 0),
            metadata.get("fps", 30),
            metadata.get("width", 640),
            metadata.get("height", 360),
            "completed"
        )
        
        result = DatabaseConnection.execute_update(query, params)
        print(f"✅ [DB SAVE] Video metadata saved successfully (rows_affected={result})")
        return True
        
    except Exception as e:
        print(f"❌ [DB SAVE] Error saving video metadata to database: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def init_socket(app):
    socketio.init_app(
        app,
        cors_allowed_origins="*",
        ping_timeout=60,                    # Keep connections alive
        ping_interval=25,                   # Frequent pings maintain connection stability
        max_http_buffer_size=1_500_000,    # 1.5MB buffer (sufficient for 15fps streaming at 640x360)
        async_handlers=True,                # Enable async handlers for better concurrency
        logger=False,
        engineio_logger=False,
        # ═══ ZERO-DELAY OPTIMIZATIONS ═══
        # serializer='json',                # JSON is slightly faster than pickle
        # packet_size_limit=10_000_000,     # Allow large packets for whole frames
    )

    @socketio.on("connect")
    def on_connect(auth=None):
        auth = auth or {}
        token = auth.get("token")
        if not token:
            print(f"❌ Connection rejected: No token provided from {request.remote_addr}")
            return False
        try:
            payload = _decode_token(token)
        except Exception as e:
            print(f"❌ Connection rejected: Invalid token - {str(e)}")
            return False

        role = payload.get("role")
        if role not in {"candidate", "admin", "auditor", "moderator"}:
            print(f"❌ Connection rejected: Invalid role '{role}'")
            return False
        if role == "candidate" and not bool(payload.get("mfa_verified")):
            print(f"❌ Connection rejected: Candidate {payload.get('email')} not MFA verified")
            return False

        _sid_context[request.sid] = {
            "user_id": payload.get("user_id"),
            "email": payload.get("email"),
            "role": role,
            "joined_exam_ids": set(),
            "watching_streams": set(),  # Tracks streams being watched by this admin
        }

        if role in {"admin", "auditor", "moderator"}:
            join_room("admins")
            print(f"✅ Admin {payload.get('email')} connected and joined 'admins' room (sid: {request.sid})")

        emit("socket_ready", {"role": role, "connected_at": _utc_now()})
        
        if role == "candidate":
            print(f"✅ Candidate {payload.get('email')} connected (sid: {request.sid})")

    @socketio.on("disconnect")
    def on_disconnect():
        context = _sid_context.pop(request.sid, None)
        if not context:
            print(f"📤 Disconnected (no context for sid {request.sid})")
            return

        print(f"📤 Disconnecting: {context.get('email')} (role: {context.get('role')})")
        
        # If admin is disconnecting, decrement watch counters
        if context["role"] in {"admin", "auditor", "moderator"}:
            for stream_key in context.get("watching_streams", set()):
                try:
                    exam_id = int(stream_key.split(":")[0])
                    _decrement_admin_watch_count(exam_id)
                    print(f"📉 Admin disconnected, watch count decremented for exam {exam_id}")
                except:
                    pass

        if context["role"] == "candidate":
            print(f"🎥 Processing candidate disconnect: {context.get('email')}")
            with _stream_lock:
                removed_keys = [
                    key
                    for key, value in _active_streams.items()
                    if int(value.get("candidate_id", 0)) == int(context["user_id"])
                ]
                print(f"   Found {len(removed_keys)} active stream(s): {removed_keys}")
                for key in removed_keys:
                    # Stop recording if active
                    print(f"   - Stopping recording for {key}")
                    metadata = recording_manager.stop_recording(key)
                    if metadata:
                        stream_data = _active_streams.get(key, {})
                        print(f"   - Saving metadata to database...")
                        _save_recorded_video_metadata(
                            stream_data.get("exam_id"),
                            stream_data.get("candidate_id"),
                            stream_data.get("candidate_email"),
                            metadata
                        )
                    else:
                        print(f"   - No recording metadata returned")
                    del _active_streams[key]
            for key in removed_keys:
                emit("proctor_stream_ended", {"stream_key": key}, room="admins")

    @socketio.on("candidate_join_exam")
    def on_candidate_join_exam(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] != "candidate":
            emit("stream_error", {"error": "Candidate role required"})
            print(f"❌ Join exam rejected: Invalid role or context for sid {request.sid}")
            return

        requested_exam_id = int((payload or {}).get("exam_id", 0))
        exam_id = requested_exam_id if requested_exam_id > 0 else 0

        try:
            if exam_id > 0:
                exam_state.ensure_candidate_exam_access(exam_id, context["user_id"])
            else:
                current_exam = exam_state.get_candidate_current_exam(context["user_id"])
                if not current_exam:
                    raise ValueError("No exam assigned to this candidate")
                exam_id = int(current_exam["id"])
        except Exception as error:
            if requested_exam_id > 0:
                try:
                    current_exam = exam_state.get_candidate_current_exam(context["user_id"])
                    if current_exam:
                        exam_id = int(current_exam["id"])
                    else:
                        raise ValueError("No exam assigned to this candidate")
                except Exception:
                    emit("stream_error", {"error": str(error)})
                    print(f"❌ Join exam rejected: {str(error)}")
                    return
            else:
                emit("stream_error", {"error": str(error)})
                print(f"❌ Join exam rejected: {str(error)}")
                return

        room_name = f"exam_{exam_id}"
        join_room(room_name)
        context["joined_exam_ids"].add(exam_id)
        sk = _stream_key(exam_id, context["user_id"])
        stream_data = {
            "stream_key": sk,
            "exam_id": exam_id,
            "candidate_id": context["user_id"],
            "candidate_email": context["email"],
            "candidate_sid": request.sid,
            "captured_at": _utc_now(),
            "last_seen_ts": time.time(),
        }
        with _stream_lock:
            existing = _active_streams.get(sk, {})
            existing.update(stream_data)
            _active_streams[sk] = existing
        print(f"✅ {context['email']} joined exam {exam_id} (room: {room_name})")
        emit("candidate_joined_exam", {"exam_id": exam_id, "joined_at": _utc_now()})
        emit("proctor_stream_available", _public_stream(_active_streams[sk]), room="admins", include_self=False)

    @socketio.on("candidate_stream_heartbeat")
    def on_candidate_stream_heartbeat(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] != "candidate":
            return

        exam_id = int((payload or {}).get("exam_id", 0))
        if exam_id <= 0 or exam_id not in context["joined_exam_ids"]:
            if len(context["joined_exam_ids"]) == 1:
                exam_id = next(iter(context["joined_exam_ids"]))
            else:
                return

        sk = _stream_key(exam_id, context["user_id"])
        with _stream_lock:
            existing = _active_streams.get(sk)
            if not existing:
                _active_streams[sk] = {
                    "stream_key": sk,
                    "exam_id": exam_id,
                    "candidate_id": context["user_id"],
                    "candidate_email": context["email"],
                    "candidate_sid": request.sid,
                    "captured_at": _utc_now(),
                    "last_seen_ts": time.time(),
                }
            else:
                existing["candidate_sid"] = request.sid
                existing["captured_at"] = _utc_now()
                existing["last_seen_ts"] = time.time()

    @socketio.on("candidate_proctor_frame")
    def on_candidate_proctor_frame(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] != "candidate":
            return

        payload = payload or {}
        exam_id = int(payload.get("exam_id", 0))
        frame = payload.get("frame")
        metrics = payload.get("metrics") or {}
        capture_ms = metrics.get("timestamp")
        
        if exam_id <= 0 or not isinstance(frame, str):
            return
        
        if exam_id not in context["joined_exam_ids"]:
            if len(context["joined_exam_ids"]) == 1:
                exam_id = next(iter(context["joined_exam_ids"]))
            else:
                return
        
        # Reject excessively large frames (>800KB base64 ≈ ~120KB JPEG at 640x360)
        if len(frame) > 800_000:
            print(f"⚠️ Frame too large ({len(frame)} bytes) from {context['email']}")
            return

        sk = _stream_key(exam_id, context["user_id"])

        # Debug: check frame format
        if frame.startswith("data:image"):
            print(f"⚠️ Frame has data: prefix (length={len(frame)}), stripping...")
            frame = frame.split(",")[1]

        # ═══ VIDEO RECORDING LOGIC ═══
        # Recording continues regardless of admin presence
        recorder = recording_manager.recordings.get(sk)
        if not recorder:
            # Start new recording
            recorder = recording_manager.start_recording(
                sk, 
                exam_id, 
                context["user_id"], 
                context["email"]
            )
            print(f"🎥 Recording started for {context['email']} (exam {exam_id})")
        
        # Add frame to recording (for every frame, not just first one)
        if recorder:
            frame_ok = recorder.add_frame(frame, capture_ms=capture_ms)
            if not frame_ok:
                print(f"⚠️ Failed to add frame for {sk}")

        # INSTANT BROADCAST — emit to admins immediately, minimal payload build
        emit("proctor_frame", {
            "stream_key": sk,
            "exam_id": exam_id,
            "candidate_id": context["user_id"],
            "candidate_email": context["email"],
            "frame": frame,
            "metrics": metrics,
            "captured_at": _utc_now(),
            "recording_status": "recording",
        }, room="admins", include_self=False)
        
        # Lightweight cache update (no lock needed — dict assignment is atomic in CPython)
        _active_streams[sk] = {
            "stream_key": sk,
            "exam_id": exam_id,
            "candidate_id": context["user_id"],
            "candidate_email": context["email"],
            "candidate_sid": request.sid,
            "frame": frame,
            "metrics": metrics,
            "captured_at": _utc_now(),
            "last_seen_ts": time.time(),
            "is_recording": True,
        }

    @socketio.on("candidate_audio_chunk")
    def on_candidate_audio_chunk(payload):
        """Handle audio chunk from candidate during exam recording"""
        try:
            context = _sid_context.get(request.sid)
            if not context or context["role"] != "candidate":
                return False

            payload = payload or {}
            exam_id = int(payload.get("exam_id", 0))
            audio_data = payload.get("audio_data")  # Base64-encoded audio data
            audio_format = payload.get("format", "webm")
            is_final = payload.get("is_final", False)
            
            if exam_id <= 0 or not audio_data:
                print(f"⚠️ Invalid audio payload: exam_id={exam_id}, has_audio={bool(audio_data)}")
                return False
            
            if exam_id not in context["joined_exam_ids"]:
                if len(context["joined_exam_ids"]) == 1:
                    exam_id = next(iter(context["joined_exam_ids"]))
                else:
                    return False
            
            sk = _stream_key(exam_id, context["user_id"])
            
            # Decode base64 audio data
            try:
                import base64
                if isinstance(audio_data, str):
                    audio_bytes = base64.b64decode(audio_data)
                else:
                    audio_bytes = audio_data
            except Exception as e:
                print(f"⚠️ Failed to decode audio data: {str(e)}")
                return False
            
            if not audio_bytes or len(audio_bytes) == 0:
                print(f"⚠️ Audio bytes empty after decode")
                return False
            
            # Add audio to recording (regardless of admin presence)
            success = recording_manager.add_audio_to_recording(sk, audio_bytes)
            if success:
                msg_type = "final audio" if is_final else "audio chunk"
                print(f"✅ {msg_type.capitalize()} added: {context['email']}, exam={exam_id}, bytes={len(audio_bytes)}, format={audio_format}")
                return True  # Send acknowledgment back to client
            else:
                print(f"⚠️ {('Final ' if is_final else '')}audio chunk rejected for: {context['email']}, exam={exam_id} (no active recording?)")
                return False
        except Exception as e:
            print(f"❌ Error in on_candidate_audio_chunk: {str(e)}")
            import traceback
            traceback.print_exc()
            return False

    @socketio.on("admin_watch_stream")
    def on_admin_watch_stream(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] not in {"admin", "auditor", "moderator"}:
            emit("stream_error", {"error": "Admin role required"})
            return

        stream_key = str((payload or {}).get("stream_key") or "").strip()
        if not stream_key:
            emit("stream_error", {"error": "stream_key is required"})
            return

        with _stream_lock:
            stream = _active_streams.get(stream_key)

        if not stream or not stream.get("candidate_sid"):
            emit("stream_error", {"error": "Candidate stream is unavailable"})
            return

        # Track this stream in admin's watching list
        context["watching_streams"].add(stream_key)
        
        # ═══ RECORDING MANAGEMENT ═══
        # Recording continues while admin watches (no interruption)
        exam_id = stream.get("exam_id")
        _increment_admin_watch_count(exam_id)
        
        # NOTE: Recording is NOT stopped when admin starts watching
        # Recording continues uninterrupted to capture complete exam evidence
        
        print(f"👁️ Admin {context['email']} started watching exam {exam_id} (recording continues)")

        emit("admin_webrtc_watch", {
            "stream_key": stream_key,
            "admin_sid": request.sid,
        }, room=stream.get("candidate_sid"))

    @socketio.on("admin_stop_watch_stream")
    def on_admin_stop_watch_stream(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] not in {"admin", "auditor", "moderator"}:
            return

        stream_key = str((payload or {}).get("stream_key") or "").strip()
        source_sid = str((payload or {}).get("source_sid") or "").strip()
        if not stream_key:
            return

        # ═══ RECORDING MANAGEMENT ═══
        # Decrement watch count when admin stops watching
        if stream_key in context.get("watching_streams", set()):
            context["watching_streams"].discard(stream_key)
            try:
                exam_id = int(stream_key.split(":")[0])
                _decrement_admin_watch_count(exam_id)
                print(f"👁️ Admin {context['email']} stopped watching exam {exam_id}")
            except:
                pass

        target_sid = source_sid
        if not target_sid:
            with _stream_lock:
                stream = _active_streams.get(stream_key)
            target_sid = (stream or {}).get("candidate_sid")

        if target_sid:
            emit("admin_webrtc_stop", {
                "stream_key": stream_key,
                "admin_sid": request.sid,
            }, room=target_sid)

    @socketio.on("candidate_webrtc_offer")
    def on_candidate_webrtc_offer(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] != "candidate":
            return

        admin_sid = str((payload or {}).get("admin_sid") or "").strip()
        stream_key = str((payload or {}).get("stream_key") or "").strip()
        sdp = (payload or {}).get("sdp")
        if not admin_sid or not stream_key or not sdp:
            return

        emit("candidate_webrtc_offer", {
            "stream_key": stream_key,
            "source_sid": request.sid,
            "candidate_id": context["user_id"],
            "candidate_email": context["email"],
            "sdp": sdp,
        }, room=admin_sid)

    @socketio.on("admin_webrtc_answer")
    def on_admin_webrtc_answer(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] not in {"admin", "auditor", "moderator"}:
            return

        source_sid = str((payload or {}).get("source_sid") or "").strip()
        stream_key = str((payload or {}).get("stream_key") or "").strip()
        sdp = (payload or {}).get("sdp")
        if not source_sid or not stream_key or not sdp:
            return

        emit("admin_webrtc_answer", {
            "stream_key": stream_key,
            "admin_sid": request.sid,
            "sdp": sdp,
        }, room=source_sid)

    @socketio.on("candidate_webrtc_ice")
    def on_candidate_webrtc_ice(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] != "candidate":
            return

        admin_sid = str((payload or {}).get("admin_sid") or "").strip()
        stream_key = str((payload or {}).get("stream_key") or "").strip()
        candidate = (payload or {}).get("candidate")
        if not admin_sid or not stream_key or not candidate:
            return

        emit("candidate_webrtc_ice", {
            "stream_key": stream_key,
            "source_sid": request.sid,
            "candidate": candidate,
        }, room=admin_sid)

    @socketio.on("admin_webrtc_ice")
    def on_admin_webrtc_ice(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] not in {"admin", "auditor", "moderator"}:
            return

        source_sid = str((payload or {}).get("source_sid") or "").strip()
        stream_key = str((payload or {}).get("stream_key") or "").strip()
        candidate = (payload or {}).get("candidate")
        if not source_sid or not stream_key or not candidate:
            return

        emit("admin_webrtc_ice", {
            "stream_key": stream_key,
            "admin_sid": request.sid,
            "candidate": candidate,
        }, room=source_sid)

    @socketio.on("admin_subscribe")
    def on_admin_subscribe(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] not in {"admin", "auditor", "moderator"}:
            emit("stream_error", {"error": "Admin role required"})
            print(f"❌ Subscribe rejected: Invalid role for sid {request.sid}")
            return

        exam_id = (payload or {}).get("exam_id")
        if exam_id is not None:
            exam_id = int(exam_id)
            join_room(f"admin_exam_{exam_id}")
            streams = _snapshot_streams(exam_id=exam_id)
            print(f"✅ {context['email']} subscribed to exam {exam_id} ({len(streams)} active streams)")
        else:
            streams = _snapshot_streams()
            print(f"✅ {context['email']} subscribed to all exams ({len(streams)} active streams)")
        
        emit("proctor_snapshot", {"streams": streams})
        
        # Also notify about available streams
        if len(streams) > 0:
            print(f"📸 Sending snapshot with {len(streams)} streams to {context['email']}")

    @socketio.on("admin_unsubscribe")
    def on_admin_unsubscribe(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] not in {"admin", "auditor", "moderator"}:
            return
        exam_id = (payload or {}).get("exam_id")
        if exam_id is not None:
            leave_room(f"admin_exam_{int(exam_id)}")

    @socketio.on("admin_request_snapshot")
    def on_admin_request_snapshot(payload):
        context = _sid_context.get(request.sid)
        if not context or context["role"] not in {"admin", "auditor", "moderator"}:
            emit("stream_error", {"error": "Admin role required"})
            return
        exam_id = (payload or {}).get("exam_id")
        if exam_id is None:
            emit("proctor_snapshot", {"streams": _snapshot_streams()})
        else:
            emit("proctor_snapshot", {"streams": _snapshot_streams(exam_id=int(exam_id))})
