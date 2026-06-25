"""
Video Recording Utility - Converts base64 frames to H.264 video files
Handles frame buffering, encoding, and metadata management
"""

import base64
import os
import threading
from datetime import datetime
import cv2
import numpy as np
import logging
import shutil
import subprocess

logger = logging.getLogger(__name__)

# Define video storage directory
VIDEO_SAVE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads", "videos")
os.makedirs(VIDEO_SAVE_DIR, exist_ok=True)


class VideoRecorder:
    """
    Records candidate camera frames to video file.
    Buffers frames in memory and writes periodically for optimal performance.
    """
    
    def __init__(self, exam_id, candidate_id, candidate_email, fps=10, width=640, height=360, db_video_id=None):
        """
        Initialize video recorder
        
        Args:
            exam_id: Exam ID
            candidate_id: Candidate user ID
            candidate_email: Candidate email for logging
            fps: Frames per second (default 30)
            width: Frame width (default 640)
            height: Frame height (default 360)
            db_video_id: Optional database video record ID for updates
        """
        self.exam_id = exam_id
        self.candidate_id = candidate_id
        self.candidate_email = candidate_email
        self.fps = float(fps)
        self.width = width
        self.height = height
        self.db_video_id = db_video_id  # Track database record for updates
        
        # Generate unique filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.filename = f"video_exam{exam_id}_candidate{candidate_id}_{timestamp}.mp4"
        self.file_path = os.path.join(VIDEO_SAVE_DIR, self.filename)
        
        # Audio support - save as webm to match frontend format
        self.audio_path = os.path.join(VIDEO_SAVE_DIR, self.filename.replace(".mp4", ".webm"))
        self.audio_data = b''
        self.has_audio = False
        
        # Writer initialization (lazy loaded on first frame)
        self.writer = None
        self.frame_count = 0  # captured frames count
        self._written_frames = 0  # encoded frames count
        self._last_frame = None
        self._first_capture_ms = None
        self._last_capture_ms = None
        self._max_tail_compensation_ms = 2000
        self.start_time = datetime.now()
        self.last_frame_time = None
        
        # Threading and buffering
        self.frame_buffer = []
        self.buffer_lock = threading.Lock()
        self.is_recording = True
        self.write_thread = None
        self._flush_after_frames = 30  # Flush buffer every 30 frames
        self.last_flush_time = datetime.now()  # Track last flush for time-based flushing
        
        logger.info(f"🎥 VideoRecorder initialized: exam={exam_id}, candidate={candidate_email}, db_id={db_video_id}")
    
    def _get_writer(self):
        """Lazily initialize VideoWriter on first frame"""
        if self.writer is None:
            # Try multiple codecs - mp4v first, fallback to other options
            codecs = [
                ('mp4v', 'MP4V'),
                (cv2.VideoWriter_fourcc(*'avc1'), 'AVC1'),
                (cv2.VideoWriter_fourcc(*'MJPG'), 'MJPG'),
                (-1, 'AUTO')  # Auto-select codec
            ]
            
            for codec_value, codec_name in codecs:
                try:
                    if isinstance(codec_value, str):
                        fourcc = cv2.VideoWriter_fourcc(*codec_value)
                    else:
                        fourcc = codec_value
                    
                    writer = cv2.VideoWriter(
                        self.file_path, 
                        fourcc, 
                        self.fps, 
                        (self.width, self.height),
                        isColor=True
                    )
                    if writer.isOpened():
                        self.writer = writer
                        logger.info(f"✅ VideoWriter opened with {codec_name} codec: {self.file_path}")
                        return self.writer
                    else:
                        logger.debug(f"⚠️ {codec_name} codec failed to open, trying next...")
                except Exception as e:
                    logger.debug(f"⚠️ {codec_name} codec error: {str(e)}, trying next...")
            
            logger.error(f"❌ Failed to open VideoWriter with any codec for {self.file_path}")
            self.writer = None
        
        return self.writer

    def _write_frame_for_capture_time(self, frame, capture_ms):
        """Write enough output frames so encoded timeline matches client capture time."""
        writer = self._get_writer()
        if not writer:
            return
        if self._first_capture_ms is None:
            self._first_capture_ms = int(capture_ms)

        elapsed_s = max(0.0, (int(capture_ms) - self._first_capture_ms) / 1000.0)
        target_frames = max(1, int(round(elapsed_s * self.fps)) + 1)
        frames_to_write = target_frames - self._written_frames
        if frames_to_write <= 0:
            frames_to_write = 1

        for _ in range(frames_to_write):
            writer.write(frame)
        self._written_frames += frames_to_write
        self.last_frame_time = datetime.now()
    
    def add_frame(self, base64_frame, capture_ms=None):
        """
        Add a base64-encoded JPEG frame to the recording buffer
        
        Args:
            base64_frame: Base64-encoded JPEG frame string (NO data URL prefix)
            
        Returns:
            bool: True if frame added successfully, False otherwise
        """
        if not self.is_recording or not base64_frame:
            logger.warning(f"⚠️ Not recording or no frame data: is_recording={self.is_recording}, has_frame={bool(base64_frame)}")
            return False
        
        try:
            # Debug: check frame format
            if base64_frame.startswith("data:image"):
                logger.warning(f"⚠️ Frame still has data URL prefix! Stripping it...")
                base64_frame = base64_frame.split(",")[1]
            
            # Decode base64 to bytes
            frame_data = base64.b64decode(base64_frame)
            frame_array = np.frombuffer(frame_data, dtype=np.uint8)
            frame = cv2.imdecode(frame_array, cv2.IMREAD_COLOR)
            
            if frame is None:
                logger.warning(f"⚠️ Failed to decode frame for exam {self.exam_id} (frame_size={len(frame_data)} bytes)")
                return False
            
            # Resize if needed to match expected dimensions
            if frame.shape[:2] != (self.height, self.width):
                # Use high-quality interpolation to preserve detail
                frame = cv2.resize(frame, (self.width, self.height), interpolation=cv2.INTER_LANCZOS4)
            
            # Add to buffer
            with self.buffer_lock:
                now = datetime.now()
                self._last_frame = frame
                self.frame_count += 1

                if capture_ms is None:
                    capture_ms = int(now.timestamp() * 1000)
                else:
                    try:
                        capture_ms = int(capture_ms)
                    except Exception:
                        capture_ms = int(now.timestamp() * 1000)

                # For first frame, use frontend capture time (actual moment recording started on candidate side)
                if self._first_capture_ms is None:
                    self._first_capture_ms = capture_ms  # Use frontend timestamp for first frame
                    self.start_time = now
                self._last_capture_ms = capture_ms  # Respect frontend timestamps for all frames
                
                # Debug logging every 10 frames
                if self.frame_count % 10 == 0:
                    logger.info(
                        f"✅ Recording: captured={self.frame_count}, encoded={self._written_frames}, frame_shape={frame.shape}"
                    )

                self._write_frame_for_capture_time(frame, capture_ms)
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Error adding frame: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
    
    def add_audio_chunk(self, audio_data):
        """
        Add audio data chunk to recording buffer
        
        Args:
            audio_data: Binary audio data (WebM format)
            
        Returns:
            bool: True if audio chunk added successfully
        """
        if not audio_data:
            logger.warning("⚠️ Empty audio data received")
            return False
        
        try:
            with self.buffer_lock:
                prev_size = len(self.audio_data)
                self.audio_data += audio_data
                new_size = len(self.audio_data)
                self.has_audio = True
                
                logger.info(f"📥 Audio chunk added: {len(audio_data)} bytes (buffer: {prev_size}→{new_size} bytes)")
            return True
        except Exception as e:
            logger.error(f"❌ Error adding audio chunk: {str(e)}")
            return False
    
    def save_audio_file(self):
        """Save audio data to file with validation"""
        audio_buffer_size = len(self.audio_data)
        
        if audio_buffer_size == 0:
            logger.warning(f"⚠️ Audio data buffer is empty - no audio recorded")
            self.has_audio = False
            return False
        
        logger.info(f"💾 Saving audio file from buffer ({audio_buffer_size} bytes)...")
        
        try:
            # Ensure directory exists
            audio_dir = os.path.dirname(self.audio_path)
            os.makedirs(audio_dir, exist_ok=True)
            
            # Write audio data to file
            with open(self.audio_path, 'wb') as f:
                bytes_written = f.write(self.audio_data)
            
            logger.info(f"✏️ Wrote {bytes_written} bytes to {self.audio_path}")
            
            # Verify file was written
            if not os.path.exists(self.audio_path):
                logger.error(f"❌ Audio file not created at {self.audio_path}")
                self.has_audio = False
                return False
            
            actual_size = os.path.getsize(self.audio_path)
            logger.info(f"📊 Audio file size on disk: {actual_size} bytes")
            
            if actual_size == 0:
                logger.error(f"❌ Audio file is empty: {self.audio_path}")
                self.has_audio = False
                return False
            
            if actual_size != bytes_written:
                logger.warning(f"⚠️ Size mismatch: wrote {bytes_written} bytes but file size is {actual_size} bytes")
            
            # Validate audio file header (WebM starts with 0x1A45 or similar)
            with open(self.audio_path, 'rb') as f:
                header = f.read(4)
                logger.info(f"📋 Audio file header: {header.hex()}")
            
            logger.info(f"✅ Audio file validated: {self.audio_path} ({actual_size} bytes)")
            return True
            
        except Exception as e:
            logger.error(f"❌ Error saving audio file: {str(e)}")
            import traceback
            traceback.print_exc()
            self.has_audio = False
            return False
    
    def _merge_audio_video(self):
        """Merge audio and video files using ffmpeg"""
        if not self.has_audio or not os.path.exists(self.audio_path):
            logger.warning(f"⚠️ Audio merge skipped: has_audio={self.has_audio}, audio_path_exists={os.path.exists(self.audio_path) if self.audio_path else False}")
            return False
        
        if not os.path.exists(self.file_path):
            logger.error(f"❌ Video file not found: {self.file_path}")
            return False
        
        ffmpeg_path = self._get_ffmpeg_path()
        if not ffmpeg_path:
            logger.error("❌ ffmpeg not found in system PATH or common locations")
            return False
        
        try:
            # Verify files have data
            video_size = os.path.getsize(self.file_path)
            audio_size = os.path.getsize(self.audio_path)
            
            if video_size == 0:
                logger.error(f"❌ Video file is empty")
                return False
            if audio_size == 0:
                logger.error(f"❌ Audio file is empty")
                return False
            
            logger.info(f"📹 Merging: video={video_size}B, audio={audio_size}B")
            
            # Create temporary output file
            temp_output = self.file_path + ".tmp.mp4"
            
            # Remove temp file if it exists from previous failure
            if os.path.exists(temp_output):
                try:
                    os.remove(temp_output)
                except:
                    pass
            
            # ffmpeg command: merge audio and video
            # Use libmp3lame (MP3) as primary audio codec (more compatible than AAC)
            # Falls back to AAC if mp3lame not available
            cmd = [
                ffmpeg_path,
                "-y",  # overwrite without asking
                "-i", self.file_path,  # video file (MP4)
                "-i", self.audio_path,  # audio file (WebM Opus)
                "-map", "0:v:0",  # explicitly map video stream
                "-map", "1:a:0",  # explicitly map audio stream
                "-c:v", "copy",  # copy video codec (preserve quality)
                "-c:a", "libmp3lame",  # use MP3 codec (more compatible than AAC)
                "-b:a", "192k",  # audio bitrate
                "-q:a", "4",  # MP3 quality (0-9, lower is better)
                "-shortest",  # use shortest stream (match video length)
                temp_output
            ]
            
            logger.info(f"🔧 Executing ffmpeg merge command...")
            logger.info(f"💿 Input video: {self.file_path} ({video_size} bytes)")
            logger.info(f"🔊 Input audio: {self.audio_path} ({audio_size} bytes)")
            
            result = subprocess.run(cmd, capture_output=True, timeout=120, text=True)
            
            logger.info(f"📋 ffmpeg stdout: {result.stdout[:300] if result.stdout else '(empty)'}")
            logger.info(f"📋 ffmpeg stderr: {result.stderr[:500] if result.stderr else '(empty)'}")
            logger.info(f"📋 ffmpeg return code: {result.returncode}")
            
            if result.returncode != 0:
                error_msg = result.stderr if result.stderr else f"Return code: {result.returncode}"
                logger.warning(f"⚠️ MP3 merge attempt failed, trying AAC fallback: {error_msg[:200]}")
                
                # Fallback to AAC if MP3 encoder not available
                cmd_fallback = [
                    ffmpeg_path,
                    "-y",
                    "-i", self.file_path,
                    "-i", self.audio_path,
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                    "-c:v", "copy",
                    "-c:a", "aac",  # Try AAC as fallback
                    "-b:a", "192k",
                    "-shortest",
                    temp_output
                ]
                logger.info("🔄 Attempting AAC fallback...")
                result = subprocess.run(cmd_fallback, capture_output=True, timeout=120, text=True)
                logger.info(f"📋 ffmpeg fallback return code: {result.returncode}")
                
                if result.returncode != 0:
                    error_msg = result.stderr if result.stderr else f"Return code: {result.returncode}"
                    logger.error(f"❌ ffmpeg merge failed (both MP3 and AAC): {error_msg[:300]}")
                if os.path.exists(temp_output):
                    try:
                        os.remove(temp_output)
                    except:
                        pass
                return False
            
            # Verify merge output exists and has data
            if not os.path.exists(temp_output):
                logger.error(f"❌ ffmpeg merge produced no output file at {temp_output}")
                return False
            
            merged_size = os.path.getsize(temp_output)
            logger.info(f"📦 Merged file size: {merged_size} bytes")
            
            if merged_size == 0:
                logger.error(f"❌ Merged file is empty at {temp_output}")
                try:
                    os.remove(temp_output)
                except:
                    pass
                return False
            
            # Check if merged file is larger than original (indicates audio was added)
            size_increase = merged_size - video_size
            if size_increase > 0:
                logger.info(f"✅ Merged file is larger (increase: {size_increase} bytes)")
            else:
                logger.warning(f"⚠️ Merged file not larger than original (increase: {size_increase} bytes)")
            
            # Replace original with merged file
            try:
                os.remove(self.file_path)
                os.rename(temp_output, self.file_path)
                logger.info(f"✅ Audio merge completed: {self.filename} ({merged_size} bytes)")
                return True
            except Exception as e:
                logger.error(f"❌ Failed to replace video file: {str(e)}")
                if os.path.exists(temp_output):
                    try:
                        os.remove(temp_output)
                    except:
                        pass
                return False
                
        except Exception as e:
            logger.error(f"❌ Error merging audio/video: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            # Clean up audio file
            if os.path.exists(self.audio_path):
                try:
                    os.remove(self.audio_path)
                except Exception as e:
                    logger.warning(f"⚠️ Could not delete audio file: {str(e)}")
                    pass
    
    def _write_buffered_frames(self):
        """Legacy no-op: timeline writing is handled in add_frame."""
        return
    
    def stop(self):
        """
        Stop recording and finalize video file
        
        Returns:
            dict: Recording metadata
        """
        self.is_recording = False
        
        end_time = datetime.now()
        end_capture_ms = int(end_time.timestamp() * 1000)
        
        # Calculate duration from actual frame timestamps WITHOUT any padding
        if self._first_capture_ms is not None and self._last_capture_ms is not None:
            # Pure duration = last frame timestamp - first frame timestamp (no compensation)
            duration = max(0.0, (self._last_capture_ms - self._first_capture_ms) / 1000.0)
            effective_last_capture_ms = self._last_capture_ms
            logger.info(f"📊 Duration calculation: first={self._first_capture_ms}ms, last={self._last_capture_ms}ms, duration={duration:.2f}s, frames_captured={self.frame_count}")
        elif self._first_capture_ms is not None:
            effective_last_capture_ms = end_capture_ms
            duration = max(0.0, (effective_last_capture_ms - self._first_capture_ms) / 1000.0)
            logger.warning(f"⚠️ Duration calculation: first={self._first_capture_ms}ms, end={end_capture_ms}ms, duration={duration:.2f}s, frames_captured={self.frame_count}")
        else:
            effective_last_capture_ms = end_capture_ms
            duration = 0.0
            logger.error(f"❌ No timestamps captured! _first_capture_ms={self._first_capture_ms}, _last_capture_ms={self._last_capture_ms}, frames_captured={self.frame_count}")
        
        with self.buffer_lock:
            if self.writer is None and self._last_frame is not None:
                # Ensure tiny recordings still produce a playable file.
                self._write_frame_for_capture_time(self._last_frame, effective_last_capture_ms)
            elif self.writer is not None and self._last_frame is not None:
                # Pad final timeline slightly to absorb network/frame jitter at stop time.
                self._write_frame_for_capture_time(self._last_frame, effective_last_capture_ms)
        
        # Release writer
        if self.writer:
            self.writer.release()
            self.writer = None
        
        # Save and merge audio if available
        if self.has_audio:
            self.save_audio_file()
            merge_success = self._merge_audio_video()
            if not merge_success:
                logger.warning(f"⚠️ Audio merge failed, video saved without audio: {self.filename}")
        
        # Get file size
        file_size = 0
        if os.path.exists(self.file_path):
            file_size = os.path.getsize(self.file_path)
        
        # Use timestamp-based duration calculation for accuracy
        # This reflects the actual span of capture times from frontend
        
        metadata = {
            "filename": self.filename,
            "file_path": self.file_path,
            "frame_count": self._written_frames,
            "duration": duration,  # Backward compatibility
            "duration_seconds": duration,
            "fps": self.fps,
            "width": self.width,
            "height": self.height,
            "file_size": file_size,
            "start_time": self.start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "has_audio": self.has_audio,
        }
        
        logger.info(
            f"✅ Video recording stopped: {self.filename}, captured={self.frame_count}, encoded={self._written_frames}, "
            f"duration={duration:.2f}s, fps={self.fps}, has_audio={self.has_audio}"
        )
        
        return metadata
    
    def _fix_mp4_metadata(self, metadata):
        """
        Fix MP4 metadata to ensure correct playback speed in VLC/Media players
        Uses ffmpeg if available to rewrite duration metadata
        
        Args:
            metadata: Video metadata dict
        """
        if not os.path.exists(self.file_path):
            return
        
        try:
            import subprocess
            import shutil
            
            # Check if ffmpeg is available
            if shutil.which("ffmpeg") is None:
                logger.debug("ℹ️ ffmpeg not available, skipping MP4 metadata fix")
                return
            
            # Create temporary fixed file
            temp_path = self.file_path + ".tmp.mp4"
            
            # Use ffmpeg to re-encode metadata without re-encoding video
            # -c copy preserves original codec and quality
            # -y overwrites output
            cmd = [
                "ffmpeg",
                "-i", self.file_path,
                "-c", "copy",  # Copy all streams without re-encoding
                "-metadata", f"duration={metadata.get('duration_seconds', 0)}",
                "-y",  # Overwrite without asking
                temp_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, timeout=30, text=True)
            
            if result.returncode == 0:
                # Replace original with fixed version
                os.remove(self.file_path)
                os.rename(temp_path, self.file_path)
                logger.info(f"✅ MP4 metadata fixed using ffmpeg: {self.filename}")
            else:
                logger.warning(f"⚠️ ffmpeg metadata fix failed: {result.stderr[:200]}")
                # Clean up temp file if it exists
                if os.path.exists(temp_path):
                    os.remove(temp_path)
                    
        except Exception as e:
            logger.debug(f"ℹ️ Could not fix MP4 metadata with ffmpeg: {str(e)}")

    def _get_ffmpeg_path(self):
        candidates = [
            shutil.which("ffmpeg"),
            "C:\\Users\\acer\\Downloads\\ffmpeg\\bin\\ffmpeg.exe",
            "C:\\ffmpeg\\bin\\ffmpeg.exe",
        ]
        for path in candidates:
            if not path:
                continue
            if os.path.exists(path):
                return path
        return None

    def _get_ffprobe_path(self):
        ffmpeg_path = self._get_ffmpeg_path()
        if not ffmpeg_path:
            return None
        base_dir = os.path.dirname(ffmpeg_path)
        if os.name == "nt":
            return os.path.join(base_dir, "ffprobe.exe")
        return os.path.join(base_dir, "ffprobe")

    def _get_video_duration_seconds(self):
        if not os.path.exists(self.file_path):
            return None
        ffprobe_path = self._get_ffprobe_path()
        if not ffprobe_path or not os.path.exists(ffprobe_path):
            return None
        try:
            probe_cmd = [
                ffprobe_path,
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                self.file_path,
            ]
            probe_result = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=10)
            if probe_result.returncode == 0:
                duration_str = probe_result.stdout.strip()
                if duration_str:
                    return float(duration_str)
        except Exception:
            return None
        return None

    def _normalize_video_timing(self, target_duration):
        if not target_duration or target_duration <= 0:
            return
        ffmpeg_path = self._get_ffmpeg_path()
        if not ffmpeg_path:
            return
        ffprobe_path = self._get_ffprobe_path()
        if not ffprobe_path or not os.path.exists(ffprobe_path):
            return
        try:
            actual_duration = self._get_video_duration_seconds()
            if not actual_duration or actual_duration <= 0:
                return
            ratio = target_duration / actual_duration
            if abs(ratio - 1.0) < 0.01:
                return

            temp_path = self.file_path + ".tmp.mp4"
            cmd = [
                ffmpeg_path,
                "-i", self.file_path,
                "-vf", f"setpts=PTS*{ratio}",
                "-r", "30",
                "-vsync", "cfr",
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "23",
                "-c:a", "aac",
                "-b:a", "128k",
                "-y",
                temp_path,
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            if result.returncode != 0:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
                return
            if os.path.exists(temp_path):
                os.remove(self.file_path)
                os.rename(temp_path, self.file_path)
        except Exception:
            return
    
    def get_status(self):
        """Get current recording status"""
        if not self.is_recording:
            return {"status": "stopped", "frame_count": self.frame_count}
        
        duration = (datetime.now() - self.start_time).total_seconds()
        buffer_size = len(self.frame_buffer)
        
        return {
            "status": "recording",
            "frame_count": self.frame_count,
            "duration_seconds": duration,
            "buffered_frames": buffer_size,
            "file_path": self.file_path if os.path.exists(self.file_path) else None,
        }


class RecordingManager:
    """
    Manages video recordings for multiple candidates.
    Tracks recording sessions and provides persistence.
    """
    
    def __init__(self):
        """Initialize recording manager"""
        self.recordings = {}  # stream_key -> VideoRecorder
        self.lock = threading.Lock()
        logger.info("🎬 RecordingManager initialized")
    
    def start_recording(self, stream_key, exam_id, candidate_id, candidate_email):
        """
        Start recording for a candidate
        
        Args:
            stream_key: Stream identifier (exam_id:candidate_id)
            exam_id: Exam ID
            candidate_id: Candidate user ID
            candidate_email: Candidate email
            
        Returns:
            VideoRecorder: Recorder instance
        """
        with self.lock:
            if stream_key in self.recordings:
                logger.warning(f"⚠️ Recording already exists for {stream_key}")
                return self.recordings[stream_key]
            
            recorder = VideoRecorder(exam_id, candidate_id, candidate_email)
            self.recordings[stream_key] = recorder
            logger.info(f"🎯 Recording started: {stream_key}")
            return recorder
    
    def add_frame_to_recording(self, stream_key, base64_frame):
        """
        Add frame to active recording
        
        Args:
            stream_key: Stream identifier
            base64_frame: Base64-encoded frame
            
        Returns:
            bool: True if frame added successfully
        """
        with self.lock:
            recorder = self.recordings.get(stream_key)
            if not recorder:
                return False
            
            return recorder.add_frame(base64_frame)
    
    def add_audio_to_recording(self, stream_key, audio_data):
        """
        Add audio chunk to active recording
        
        Args:
            stream_key: Stream identifier
            audio_data: Binary audio data
            
        Returns:
            bool: True if audio added successfully
        """
        with self.lock:
            recorder = self.recordings.get(stream_key)
            if not recorder:
                return False
            
            return recorder.add_audio_chunk(audio_data)
    
    def stop_recording(self, stream_key):
        """
        Stop recording and get metadata
        
        Args:
            stream_key: Stream identifier
            
        Returns:
            dict: Recording metadata or None
        """
        with self.lock:
            recorder = self.recordings.pop(stream_key, None)
            if not recorder:
                logger.warning(f"⚠️ No recording found for {stream_key}")
                return None
            
            metadata = recorder.stop()
            logger.info(f"✅ Recording stopped: {stream_key}, metadata: {metadata}")
            return metadata
    
    def get_recording_status(self, stream_key):
        """Get status of active recording"""
        with self.lock:
            recorder = self.recordings.get(stream_key)
            if not recorder:
                return None
            
            return recorder.get_status()
    
    def list_active_recordings(self):
        """List all active recordings"""
        with self.lock:
            return list(self.recordings.keys())


# Global recording manager instance
recording_manager = RecordingManager()
