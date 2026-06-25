import React, { useState, useEffect } from "react";
import "./OrphanedVideosCleanup.css";

export default function OrphanedVideosCleanup() {
  const [orphanedRecords, setOrphanedRecords] = useState([]);
  const [summary, setSummary] = useState({
    total_videos: 0,
    accessible_count: 0,
    orphaned_count: 0,
  });
  const [loading, setLoading] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [expandedView, setExpandedView] = useState(false);

  useEffect(() => {
    fetchOrphanedRecords();
  }, []);

  const fetchOrphanedRecords = async () => {
    setLoading(true);
    setError("");
    setMessage("");

    try {
      const token = localStorage.getItem("adminToken");
      const response = await fetch(
        "http://localhost:5000/api/admin/cleanup/orphaned-records",
        {
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
        }
      );

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.error || "Failed to fetch orphaned records");
      }

      const data = await response.json();
      setSummary({
        total_videos: data.total_videos || 0,
        accessible_count: data.accessible_count || 0,
        orphaned_count: data.orphaned_count || 0,
      });
      setOrphanedRecords(data.orphaned_records || []);
      setMessage(data.message);
    } catch (err) {
      console.error("[CLEANUP] Error fetching orphaned records:", err);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSelectAll = (e) => {
    if (e.target.checked) {
      setSelectedIds(new Set(orphanedRecords.map((r) => r.id)));
    } else {
      setSelectedIds(new Set());
    }
  };

  const handleSelectRecord = (id) => {
    const newSelected = new Set(selectedIds);
    if (newSelected.has(id)) {
      newSelected.delete(id);
    } else {
      newSelected.add(id);
    }
    setSelectedIds(newSelected);
  };

  const deleteSelectedRecords = async () => {
    if (selectedIds.size === 0) {
      setError("Please select records to delete");
      return;
    }

    if (
      !window.confirm(
        `Are you sure you want to delete ${selectedIds.size} orphaned record(s)? This cannot be undone.`
      )
    ) {
      return;
    }

    setDeleting(true);
    setError("");
    setMessage("");

    try {
      const token = localStorage.getItem("adminToken");
      const response = await fetch(
        "http://localhost:5000/api/admin/cleanup/orphaned-records/delete",
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            video_ids: Array.from(selectedIds),
            reason: "Cleanup via admin dashboard",
          }),
        }
      );

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.error || "Failed to delete records");
      }

      const data = await response.json();
      setMessage(
        `✓ Successfully deleted ${data.deleted_count} record(s). ${
          data.failed_count > 0 ? `${data.failed_count} failed.` : ""
        }`
      );
      setSelectedIds(new Set());

      // Refresh the list
      setTimeout(() => fetchOrphanedRecords(), 500);
    } catch (err) {
      console.error("[CLEANUP] Error deleting records:", err);
      setError(err.message);
    } finally {
      setDeleting(false);
    }
  };

  const deleteAllOrphaned = async () => {
    const confirmMsg = `⚠️ Delete ALL ${summary.orphaned_count} orphaned record(s)? This cannot be undone.`;

    if (!window.confirm(confirmMsg)) {
      return;
    }

    setDeleting(true);
    setError("");
    setMessage("");

    try {
      const token = localStorage.getItem("adminToken");
      const response = await fetch(
        "http://localhost:5000/api/admin/cleanup/orphaned-records/delete",
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            video_ids: "all",
            reason: "Cleanup all orphaned records via admin dashboard",
          }),
        }
      );

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.error || "Failed to delete all records");
      }

      const data = await response.json();
      setMessage(
        `✓ Successfully deleted ${data.deleted_count} record(s). ${
          data.failed_count > 0 ? `${data.failed_count} failed.` : ""
        }`
      );
      setSelectedIds(new Set());

      // Refresh the list
      setTimeout(() => fetchOrphanedRecords(), 500);
    } catch (err) {
      console.error("[CLEANUP] Error deleting all records:", err);
      setError(err.message);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="orphaned-cleanup">
      <div className="cleanup-header">
        <h2>🗑️ Database Cleanup</h2>
        <p>Manage orphaned video records (database entries with missing files)</p>
      </div>

      {message && <div className="cleanup-message success">{message}</div>}
      {error && <div className="cleanup-message error">{error}</div>}

      {/* Summary Stats */}
      <div className="cleanup-summary">
        <div className="stat">
          <span className="label">Total Videos</span>
          <span className="value">{summary.total_videos}</span>
        </div>
        <div className="stat">
          <span className="label">Accessible</span>
          <span className="value accessible">{summary.accessible_count}</span>
        </div>
        <div className="stat">
          <span className="label">Orphaned</span>
          <span className="value orphaned">{summary.orphaned_count}</span>
        </div>
      </div>

      {/* Action Buttons */}
      <div className="cleanup-actions">
        <button
          className="btn btn-refresh"
          onClick={fetchOrphanedRecords}
          disabled={loading}
        >
          {loading ? "Scanning..." : "🔄 Scan for Orphaned"}
        </button>

        {summary.orphaned_count > 0 && (
          <>
            {selectedIds.size > 0 && (
              <button
                className="btn btn-delete"
                onClick={deleteSelectedRecords}
                disabled={deleting}
              >
                {deleting
                  ? "Deleting..."
                  : `🗑️ Delete Selected (${selectedIds.size})`}
              </button>
            )}

            <button
              className="btn btn-delete-all"
              onClick={deleteAllOrphaned}
              disabled={deleting}
            >
              {deleting
                ? "Deleting..."
                : `⚠️ Delete All ${summary.orphaned_count} Orphaned`}
            </button>
          </>
        )}

        <button
          className="btn btn-toggle"
          onClick={() => setExpandedView(!expandedView)}
        >
          {expandedView ? "📱 Compact View" : "📋 Detailed View"}
        </button>
      </div>

      {/* Orphaned Records Table */}
      {summary.orphaned_count > 0 && (
        <div className="cleanup-records">
          <h3>Orphaned Records ({summary.orphaned_count})</h3>

          {expandedView ? (
            <div className="records-table">
              <table>
                <thead>
                  <tr>
                    <th>
                      <input
                        type="checkbox"
                        onChange={handleSelectAll}
                        checked={
                          selectedIds.size === orphanedRecords.length &&
                          orphanedRecords.length > 0
                        }
                      />
                    </th>
                    <th>ID</th>
                    <th>Video Filename</th>
                    <th>Created</th>
                    <th>Size (MB)</th>
                    <th>File Path</th>
                    <th>Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {orphanedRecords.map((record) => (
                    <tr key={record.id}>
                      <td>
                        <input
                          type="checkbox"
                          checked={selectedIds.has(record.id)}
                          onChange={() => handleSelectRecord(record.id)}
                        />
                      </td>
                      <td>{record.id}</td>
                      <td className="filename">
                        {record.video_filename || "(No filename)"}
                      </td>
                      <td className="date">
                        {new Date(record.created_at).toLocaleDateString()}
                      </td>
                      <td className="size">{record.file_size_mb}</td>
                      <td className="filepath" title={record.file_path}>
                        {record.file_path ? (
                          <code>{record.file_path.substring(0, 40)}...</code>
                        ) : (
                          "(No path)"
                        )}
                      </td>
                      <td className="reason">{record.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="records-compact">
              {orphanedRecords.map((record, index) => (
                <div key={record.id} className="record-item">
                  <input
                    type="checkbox"
                    checked={selectedIds.has(record.id)}
                    onChange={() => handleSelectRecord(record.id)}
                  />
                  <div className="record-info">
                    <strong>#{index + 1}</strong> - {record.video_filename}
                    <br />
                    <small>
                      {new Date(record.created_at).toLocaleString()} • {record.file_size_mb}
                      MB • {record.reason}
                    </small>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {!loading && summary.orphaned_count === 0 && (
        <div className="cleanup-empty">
          <p>✓ No orphaned records found. Your database is clean!</p>
        </div>
      )}
    </div>
  );
}
