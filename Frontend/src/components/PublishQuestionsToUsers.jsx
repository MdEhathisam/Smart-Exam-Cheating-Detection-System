import { useState, useEffect } from "react";
import { FaCheckCircle, FaTimesCircle, FaSpinner, FaUsers } from "react-icons/fa";
import { publishQuestionsToUsers } from "../services/api_improved";
import "../styles/PublishQuestionsToUsers.css";

export default function PublishQuestionsToUsers({ questions, onClose, onSuccess }) {
  const [selectedUsers, setSelectedUsers] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [result, setResult] = useState(null);

  // Demo users - in production, fetch from backend
  const DEMO_USERS = [
    { email: "user@test.com", name: "Demo User" },
    { email: "student@secd.com", name: "Demo Student" },
  ];

  // Auto-select all users on component mount
  useEffect(() => {
    setSelectedUsers(DEMO_USERS.map((u) => u.email));
  }, []);

  const handleUserToggle = (email) => {
    setSelectedUsers((prev) =>
      prev.includes(email) ? prev.filter((e) => e !== email) : [...prev, email]
    );
    setError("");
  };

  const handleSelectAll = () => {
    if (selectedUsers.length === DEMO_USERS.length) {
      setSelectedUsers([]);
    } else {
      setSelectedUsers(DEMO_USERS.map((u) => u.email));
    }
  };

  const handlePublish = async (e) => {
    e.preventDefault();

    if (!selectedUsers.length) {
      setError("Please select at least one user");
      return;
    }

    if (!questions || questions.length === 0) {
      setError("No questions to publish");
      return;
    }

    setLoading(true);
    setError("");
    setSuccess(false);

    try {
      const res = await publishQuestionsToUsers(selectedUsers, questions);

      if (res.ok) {
        setSuccess(true);
        setResult(res.data);
        setTimeout(() => {
          if (onSuccess) {
            onSuccess(res.data);
          }
          resetForm();
        }, 2000);
      } else {
        setError(res.error || "Failed to publish questions");
      }
    } catch (err) {
      setError("Error: " + err.message);
    } finally {
      setLoading(false);
    }
  };

  const resetForm = () => {
    setSelectedUsers([]);
    setError("");
    setSuccess(false);
    setResult(null);
    if (onClose) {
      onClose();
    }
  };

  if (success && result) {
    return (
      <div className="publish-modal-overlay">
        <div className="publish-modal">
          <div className="success-message">
            <FaCheckCircle className="success-icon" />
            <h3>Questions Published Successfully!</h3>
            <p>
              Published {result.result?.published || 0} questions to {result.exams_count} exams
              across {result.users_count} users
            </p>
            <button onClick={resetForm} className="close-btn">
              Close
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="publish-modal-overlay">
      <div className="publish-modal">
        <div className="modal-header">
          <FaUsers />
          <h2>Publish Questions to Users</h2>
          <button onClick={onClose} className="close-btn-x">
            ×
          </button>
        </div>

        <form onSubmit={handlePublish} className="publish-form">
          <div className="questions-summary">
            <h4>Questions to Publish: {questions?.length || 0}</h4>
            {questions && questions.length > 0 && (
              <div className="questions-preview">
                {questions.slice(0, 3).map((q, idx) => (
                  <div key={idx} className="question-item">
                    <span className="question-number">{idx + 1}.</span>
                    <span className="question-text">
                      {q.length > 60 ? q.substring(0, 60) + "..." : q}
                    </span>
                  </div>
                ))}
                {questions.length > 3 && (
                  <div className="more-questions">+ {questions.length - 3} more questions</div>
                )}
              </div>
            )}
          </div>

          <div className="users-section">
            <div className="users-header">
              <h4>Select Users</h4>
              <button
                type="button"
                onClick={handleSelectAll}
                className="select-all-btn"
              >
                {selectedUsers.length === DEMO_USERS.length ? "Deselect All" : "Select All"}
              </button>
            </div>

            <div className="users-list">
              {DEMO_USERS.map((user) => (
                <label key={user.email} className="user-checkbox">
                  <input
                    type="checkbox"
                    checked={selectedUsers.includes(user.email)}
                    onChange={() => handleUserToggle(user.email)}
                  />
                  <span className="user-info">
                    <span className="user-name">{user.name}</span>
                    <span className="user-email">{user.email}</span>
                  </span>
                </label>
              ))}
            </div>
          </div>

          {error && (
            <div className="error-message">
              <FaTimesCircle /> {error}
            </div>
          )}

          <div className="modal-actions">
            <button type="button" onClick={onClose} className="cancel-btn">
              Cancel
            </button>
            <button
              type="submit"
              className="publish-btn"
              disabled={loading || selectedUsers.length === 0}
            >
              {loading ? (
                <>
                  <FaSpinner className="spinner" /> Publishing...
                </>
              ) : (
                `Publish to ${selectedUsers.length} user${selectedUsers.length !== 1 ? "s" : ""}`
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
