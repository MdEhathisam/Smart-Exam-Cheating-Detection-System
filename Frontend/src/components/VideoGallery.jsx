/**
 * VideoGallery Component
 * Display, manage, and download recorded candidate videos
 */

import { useState, useEffect } from 'react';
import { FaDownload, FaTrash, FaPlay, FaSync, FaInfoCircle } from 'react-icons/fa';
import '../styles/VideoGallery.css';

export default function VideoGallery({ adminToken }) {
  const [videos, setVideos] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [filterStatus, setFilterStatus] = useState('completed');
  const [selectedExam, setSelectedExam] = useState('');
  const [stats, setStats] = useState(null);
  const [showStats, setShowStats] = useState(false);
  const [downloadingVideoId, setDownloadingVideoId] = useState(null);
  const [exams, setExams] = useState([]);

  // Fetch videos list
  const fetchVideos = async () => {
    setLoading(true);
    setError('');
    try {
      let url = 'http://localhost:5000/api/admin/videos/list';
      const params = new URLSearchParams();

      if (filterStatus && filterStatus !== '') {
        params.append('status', filterStatus);
      }
      if (selectedExam && selectedExam !== '') {
        params.append('exam_id', selectedExam);
      }

      if (params.toString()) {
        url += '?' + params.toString();
      }

      const response = await fetch(url, {
        headers: { Authorization: `Bearer ${adminToken}` }
      });

      if (!response.ok) {
        throw new Error(`Failed to fetch videos (${response.status})`);
      }

      const data = await response.json();
      setVideos(data.videos || []);
    } catch (err) {
      setError(`Error fetching videos: ${err.message}`);
      console.error('Video fetch error:', err);
    } finally {
      setLoading(false);
    }
  };

  // Fetch statistics
  const fetchStats = async () => {
    try {
      const response = await fetch('http://localhost:5000/api/admin/videos/stats', {
        headers: { Authorization: `Bearer ${adminToken}` }
      });

      if (!response.ok) throw new Error('Failed to fetch stats');

      const data = await response.json();
      setStats(data.statistics);
    } catch (err) {
      console.error('Stats fetch error:', err);
    }
  };

  // Load initial data
  useEffect(() => {
    if (adminToken) {
      fetchVideos();
      fetchStats();
    }
  }, [adminToken]);

  // Refetch when filters change
  useEffect(() => {
    if (adminToken) {
      fetchVideos();
    }
  }, [filterStatus, selectedExam, adminToken]);

  // Download video
  const handleDownload = async (videoId, filename) => {
    setDownloadingVideoId(videoId);
    try {
      console.log(`[DOWNLOAD] Starting download for video ${videoId} (${filename})`);
      
      const response = await fetch(`http://localhost:5000/api/admin/videos/download/${videoId}`, {
        headers: { Authorization: `Bearer ${adminToken}` }
      });

      console.log(`[DOWNLOAD] Response status: ${response.status}`);
      
      if (!response.ok) {
        // Try to get error message from response
        let errorMsg = 'Download failed';
        try {
          const errorData = await response.json();
          errorMsg = errorData.error || errorMsg;
        } catch (e) {
          // Response might not be JSON if it's a server error
          errorMsg = `HTTP ${response.status}: ${response.statusText}`;
        }
        console.error(`[DOWNLOAD] Error: ${errorMsg}`);
        throw new Error(errorMsg);
      }

      // Check if response has content
      const contentType = response.headers.get('content-type');
      const contentLength = response.headers.get('content-length');
      console.log(`[DOWNLOAD] Content-Type: ${contentType}, Content-Length: ${contentLength}`);

      const blob = await response.blob();
      console.log(`[DOWNLOAD] Received blob: ${blob.size} bytes`);
      
      if (blob.size === 0) {
        throw new Error('Received empty file');
      }

      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename || `video_${videoId}.mp4`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
      
      console.log(`[DOWNLOAD] Download completed successfully`);
    } catch (err) {
      console.error(`[DOWNLOAD] Fatal error: ${err.message}`);
      setError(`Download failed: ${err.message}`);
    } finally {
      setDownloadingVideoId(null);
    }
  };

  // Delete video
  const handleDelete = async (videoId) => {
    if (!window.confirm('Are you sure you want to archive this video?')) return;

    try {
      const response = await fetch(`http://localhost:5000/api/admin/videos/${videoId}/delete?delete_file=true`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${adminToken}` }
      });

      if (!response.ok) throw new Error('Delete failed');

      setVideos(videos.filter(v => v.id !== videoId));
      alert('Video archived successfully');
    } catch (err) {
      setError(`Delete failed: ${err.message}`);
    }
  };

  // Format file size
  const formatFileSize = (bytes) => {
    if (!bytes) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB'];
    let size = bytes;
    let unitIndex = 0;
    while (size >= 1024 && unitIndex < units.length - 1) {
      size /= 1024;
      unitIndex++;
    }
    return `${size.toFixed(2)} ${units[unitIndex]}`;
  };

  // Format duration
  const formatDuration = (seconds) => {
    if (!seconds) return '0s';
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const secs = seconds % 60;

    if (hours > 0) return `${hours}h ${minutes}m ${secs}s`;
    if (minutes > 0) return `${minutes}m ${secs}s`;
    return `${secs}s`;
  };

  // Format date
  const formatDate = (dateString) => {
    try {
      return new Date(dateString).toLocaleString();
    } catch {
      return dateString;
    }
  };

  return (
    <div className="video-gallery">
      <div className="gallery-header">
        <h2>📹 Recorded Videos</h2>
        <div className="header-actions">
          <button
            className="refresh-btn"
            onClick={() => {
              fetchVideos();
              fetchStats();
            }}
            disabled={loading}
          >
            <FaSync /> {loading ? 'Refreshing...' : 'Refresh'}
          </button>
          <button
            className="stats-toggle-btn"
            onClick={() => setShowStats(!showStats)}
          >
            <FaInfoCircle /> {showStats ? 'Hide Stats' : 'Show Stats'}
          </button>
        </div>
      </div>

      {/* Statistics Panel */}
      {showStats && stats && (
        <div className="stats-panel">
          <div className="stat-card">
            <h4>Total Videos</h4>
            <p className="stat-value">{stats.overall?.total_videos || 0}</p>
          </div>
          <div className="stat-card">
            <h4>Total Storage</h4>
            <p className="stat-value">{stats.overall?.total_size_mb?.toFixed(2) || 0} MB</p>
          </div>
          <div className="stat-card">
            <h4>Downloaded</h4>
            <p className="stat-value">{stats.downloads?.downloaded_count || 0}</p>
          </div>
          <div className="stat-card">
            <h4>Avg Duration</h4>
            <p className="stat-value">{formatDuration(stats.overall?.average_duration_seconds || 0)}</p>
          </div>
          <div className="stat-card">
            <h4>Storage Downloaded</h4>
            <p className="stat-value">{stats.downloads?.downloaded_size_mb?.toFixed(2) || 0} MB</p>
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="gallery-filters">
        <div className="filter-group">
          <label>Status:</label>
          <select value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)}>
            <option value="">All</option>
            <option value="completed">Completed</option>
            <option value="recording">Recording</option>
            <option value="processing">Processing</option>
            <option value="archived">Archived</option>
            <option value="failed">Failed</option>
          </select>
        </div>
      </div>

      {/* Error Message */}
      {error && <div className="error-message">{error}</div>}

      {/* Videos List */}
      <div className="videos-container">
        {loading ? (
          <div className="loading-state">Loading videos...</div>
        ) : videos.length === 0 ? (
          <div className="empty-state">
            <FaPlay size={48} />
            <p>No videos recorded yet</p>
            <small>Videos will appear here when candidates take exams without admin supervision</small>
          </div>
        ) : (
          <div className="videos-table">
            <div className="table-header">
              <div className="col-id">ID</div>
              <div className="col-exam">Exam</div>
              <div className="col-candidate">Candidate</div>
              <div className="col-duration">Duration</div>
              <div className="col-size">Size</div>
              <div className="col-status">Status</div>
              <div className="col-recorded">Recorded</div>
              <div className="col-downloaded">Downloaded</div>
              <div className="col-actions">Actions</div>
            </div>

            {videos.map((video) => (
              <div key={video.id} className={`table-row status-${video.status || 'unknown'}`}>
                <div className="col-id">{video.id}</div>
                <div className="col-exam">Exam {video.exam_id}</div>
                <div className="col-candidate">
                  <span className="candidate-email">{video.candidate_email || `#${video.candidate_id}`}</span>
                </div>
                <div className="col-duration">{formatDuration(video.duration_seconds)}</div>
                <div className="col-size">{formatFileSize(video.file_size)}</div>
                <div className="col-status">
                  <span className={`status-badge ${video.status}`}>
                    {(video.status || 'unknown').toUpperCase()}
                  </span>
                </div>
                <div className="col-recorded">{formatDate(video.created_at)}</div>
                <div className="col-downloaded">
                  {video.admin_downloaded ? (
                    <span className="downloaded-info">
                      ✓ {formatDate(video.downloaded_at)}
                    </span>
                  ) : (
                    <span className="not-downloaded">Not downloaded</span>
                  )}
                </div>
                <div className="col-actions">
                  {video.status === 'completed' && (
                    <>
                      <button
                        className="btn-download"
                        onClick={() => handleDownload(video.id, video.video_filename)}
                        disabled={downloadingVideoId === video.id}
                        title="Download video"
                      >
                        {downloadingVideoId === video.id ? (
                          '⏳'
                        ) : (
                          <>
                            <FaDownload /> Download
                          </>
                        )}
                      </button>
                      <button
                        className="btn-delete"
                        onClick={() => handleDelete(video.id)}
                        title="Archive video"
                      >
                        <FaTrash /> Delete
                      </button>
                    </>
                  )}
                  {video.status === 'recording' && (
                    <span className="status-text">Recording in progress...</span>
                  )}
                  {video.status !== 'completed' && video.status !== 'recording' && (
                    <span className="status-text">{video.status}</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Summary */}
      {videos.length > 0 && (
        <div className="gallery-footer">
          <p>Total videos: <strong>{videos.length}</strong> | Total size: <strong>{formatFileSize(videos.reduce((sum, v) => sum + (v.file_size || 0), 0))}</strong></p>
        </div>
      )}
    </div>
  );
}
