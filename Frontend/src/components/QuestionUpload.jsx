import { useState, useRef } from "react";
import { FaUpload, FaFile, FaCheck, FaTimes, FaSpinner, FaUsers } from "react-icons/fa";
import { uploadQuestionBank } from "../services/api_improved";
import PublishQuestionsToUsers from "./PublishQuestionsToUsers";
import "../styles/QuestionUpload.css";

export default function QuestionUpload({ onClose, onSuccess }) {
  const [selectedFile, setSelectedFile] = useState(null);
  const [fileName, setFileName] = useState("");
  const [description, setDescription] = useState("");
  const [examId, setExamId] = useState("1");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [filePreview, setFilePreview] = useState(null);
  const [showPublishModal, setShowPublishModal] = useState(false);
  const [parsedQuestions, setParsedQuestions] = useState([]);
  const fileInputRef = useRef(null);

  // Allowed file types
  const ALLOWED_TYPES = [
    "application/json",
    "text/csv",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", // .xlsx
    "application/vnd.ms-excel", // .xls
    "application/pdf", // .pdf
  ];
  const ALLOWED_EXTENSIONS = [".json", ".csv", ".xlsx", ".xls", ".txt", ".pdf"];
  const MAX_FILE_SIZE = 50 * 1024 * 1024; // 50MB

  // Handle file selection
  const handleFileSelect = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setError("");
    setSuccess(false);

    // Validate file type
    const extension = file.name.substring(file.name.lastIndexOf("."));
    if (
      !ALLOWED_TYPES.includes(file.type) &&
      !ALLOWED_EXTENSIONS.includes(extension.toLowerCase())
    ) {
      setError(
        `Invalid file type. Allowed types: ${ALLOWED_EXTENSIONS.join(", ")}`
      );
      return;
    }

    // Validate file size
    if (file.size > MAX_FILE_SIZE) {
      setError("File size exceeds 50MB limit");
      return;
    }

    setSelectedFile(file);
    setFileName(file.name);
    setUploadProgress(0);
    handleFilePreview(file);
  };

  // Preview file contents
  const handleFilePreview = (file) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const content = e.target.result;
        if (file.name.endsWith(".json")) {
          const parsed = JSON.parse(content);
          const preview = `JSON file with ${
            Array.isArray(parsed) ? parsed.length : Object.keys(parsed).length
          } entries`;
          setFilePreview(preview);
        } else if (file.name.endsWith(".csv")) {
          const lines = content.split("\n").length;
          const preview = `CSV file with ${Math.max(0, lines - 1)} rows`;
          setFilePreview(preview);
        } else if (file.name.endsWith(".pdf")) {
          setFilePreview(`PDF file - ${(file.size / 1024).toFixed(2)} KB`);
        } else {
          setFilePreview(`${file.type || "Text"} file - ${file.size} bytes`);
        }
      } catch (err) {
        setFilePreview(`File size: ${file.size} bytes`);
      }
    };
    reader.readAsText(file);
  };

  // Validate form
  const validateForm = () => {
    if (!selectedFile) {
      setError("Please select a file to upload");
      return false;
    }

    if (!fileName.trim()) {
      setError("Please enter a question bank name");
      return false;
    }

    if (description && description.length > 500) {
      setError("Description must be less than 500 characters");
      return false;
    }

    return true;
  };

  // Handle upload
  const handleUpload = async (e) => {
    e.preventDefault();

    if (!validateForm()) return;

    setLoading(true);
    setError("");
    setSuccess(false);

    try {
      // Simulate progress
      const progressInterval = setInterval(() => {
        setUploadProgress((prev) => {
          const newProgress = prev + Math.random() * 30;
          return newProgress > 90 ? 90 : newProgress;
        });
      }, 300);

      // Upload file
      console.log("📤 Uploading question file...");
      const result = await uploadQuestionBank(selectedFile, {
        name: fileName,
        description,
        exam_id: examId,
      });

      clearInterval(progressInterval);
      setUploadProgress(100);

      if (result.ok) {
        // Parse questions from the uploaded file for UI feedback
        let questions = [];
        try {
          const ext = selectedFile.name.split('.').pop().toLowerCase();
          const content = await selectedFile.text();
          
          if (ext === 'json') {
            const parsed = JSON.parse(content);
            if (Array.isArray(parsed)) {
              questions = parsed.map(q => typeof q === 'string' ? q : (q.question_text || q.question || '')).filter(q => q);
            } else if (parsed.questions && Array.isArray(parsed.questions)) {
              questions = parsed.questions.map(q => typeof q === 'string' ? q : (q.question_text || q.question || '')).filter(q => q);
            }
          } else if (ext === 'csv') {
            const lines = content.split('\n');
            questions = lines.map(line => line.trim()).filter((line, idx) => line && idx > 0);
          } else if (ext === 'txt') {
            questions = content.split('\n').map(line => line.trim()).filter(line => line);
          }
        } catch (parseErr) {
          console.error('Failed to parse questions for UI:', parseErr);
        }

        // Set success
        setParsedQuestions(questions);
        setSuccess(true);
        
        // Check if backend published questions
        const publishedCount = result.data?.questions_published || 0;
        const publishedExams = result.data?.published_to_exams || [];
        
        if (publishedCount > 0) {
          console.log(`✅ Questions auto-published! ${publishedCount} questions published to ${publishedExams.length} exams`);
          setError("");
        } else if (result.data?.publish_warning) {
          console.warn(`⚠️ ${result.data.publish_warning}`);
          setError(result.data.publish_warning);
        }
        
        // Close after delay
        setTimeout(() => {
          setLoading(false);
          resetForm();
          if (onSuccess) {
            onSuccess(result.data);
          }
          onClose();
        }, 2000);
        return;
        
      } else {
        setError(result.error || "Upload failed. Please try again.");
        setUploadProgress(0);
        setLoading(false);
      }
    } catch (err) {
      setError("Upload error: " + err.message);
      setUploadProgress(0);
      setLoading(false);
    }
  };

  // Reset form
  const resetForm = () => {
    setSelectedFile(null);
    setFileName("");
    setDescription("");
    setExamId("1");
    setFilePreview(null);
    setUploadProgress(0);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  return (
    <div className="question-upload-container">
      <div className="question-upload-modal">
        {/* Header */}
        <div className="upload-header">
          <h2>Upload Question Bank</h2>
          <button
            className="close-btn"
            onClick={onClose}
            disabled={loading}
            title="Close"
          >
            ✕
          </button>
        </div>

        <form onSubmit={handleUpload}>
          {/* File Drop Zone */}
          <div className="upload-section">
            <label className="section-title">Select Question File</label>

            <div
              className={`file-dropzone ${selectedFile ? "has-file" : ""}`}
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                e.currentTarget.classList.add("drag-over");
              }}
              onDragLeave={(e) => {
                e.currentTarget.classList.remove("drag-over");
              }}
              onDrop={(e) => {
                e.preventDefault();
                e.currentTarget.classList.remove("drag-over");
                const files = e.dataTransfer.files;
                if (files.length > 0) {
                  fileInputRef.current.files = files;
                  handleFileSelect({ target: { files } });
                }
              }}
            >
              <input
                ref={fileInputRef}
                type="file"
                onChange={handleFileSelect}
                accept={ALLOWED_EXTENSIONS.join(",")}
                disabled={loading}
                hidden
              />

              {selectedFile ? (
                <div className="file-info">
                  <FaFile className="file-icon" />
                  <p className="file-name">{selectedFile.name}</p>
                  {filePreview && <p className="file-preview">{filePreview}</p>}
                  <small className="file-size">
                    Size: {(selectedFile.size / 1024).toFixed(2)} KB
                  </small>
                </div>
              ) : (
                <>
                  <FaUpload className="upload-icon" />
                  <p className="upload-text">
                    Click to upload or drag and drop
                  </p>
                  <small className="upload-hint">
                    Supported formats: JSON, CSV, XLSX, XLS, PDF (Max 50MB)
                  </small>
                </>
              )}
            </div>

            {selectedFile && (
              <button
                type="button"
                className="change-file-btn"
                onClick={() => {
                  resetForm();
                  fileInputRef.current?.click();
                }}
                disabled={loading}
              >
                Change File
              </button>
            )}
          </div>

          {/* Question Bank Name */}
          <div className="upload-section">
            <label htmlFor="bankName" className="section-title">
              Question Bank Name *
            </label>
            <input
              id="bankName"
              type="text"
              className="form-input"
              placeholder="e.g., Java Programming Q1 2024"
              value={fileName}
              onChange={(e) => setFileName(e.target.value)}
              disabled={loading}
              required
            />
            <small className="input-helper">
              Give your question bank a descriptive name
            </small>
          </div>

          {/* Description */}
          <div className="upload-section">
            <label htmlFor="description" className="section-title">
              Description (Optional)
            </label>
            <textarea
              id="description"
              className="form-textarea"
              placeholder="Add notes about this question bank (topics, difficulty level, etc.)"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              disabled={loading}
              rows="3"
            />
            <small className="input-helper">
              {description.length}/500 characters
            </small>
          </div>

          <div className="upload-section">
            <label htmlFor="examId" className="section-title">
              Publish To Exam ID
            </label>
            <input
              id="examId"
              type="number"
              className="form-input"
              value={examId}
              onChange={(e) => setExamId(e.target.value.replace(/[^\d]/g, ""))}
              disabled={loading}
              min="1"
            />
            <small className="input-helper">
              Uploaded questions will replace current questions in this exam.
            </small>
          </div>

          {/* Error Message */}
          {error && (
            <div className="alert alert-error">
              <FaTimes /> {error}
            </div>
          )}

          {/* Success Message */}
          {success && (
            <div className="alert alert-success">
              <FaCheck /> Question bank uploaded successfully!
              {parsedQuestions.length > 0 && (
                <div style={{ fontSize: '12px', marginTop: '8px', opacity: 0.8 }}>
                  Found {parsedQuestions.length} questions
                  <br />
                  {loading ? (
                    <span style={{color: '#4CAF50', fontWeight: 'bold'}}>✓ Publishing to users...</span>
                  ) : (
                    <span>Ready to publish to users</span>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Upload Progress */}
          {loading && uploadProgress > 0 && (
            <div className="upload-progress">
              <div className="progress-bar">
                <div
                  className="progress-fill"
                  style={{ width: `${uploadProgress}%` }}
                ></div>
              </div>
              <div className="progress-text">
                <span>{Math.round(uploadProgress)}%</span>
                <span>{uploadProgress === 100 ? "Finalizing..." : "Uploading..."}</span>
              </div>
            </div>
          )}

          {/* Action Buttons */}
          <div className="button-group">
            {success && parsedQuestions.length > 0 ? (
              <>
                <button
                  type="button"
                  className="cancel-btn"
                  onClick={() => {
                    resetForm();
                    onClose();
                  }}
                >
                  Done
                </button>
                <button
                  type="button"
                  className="publish-users-btn"
                  onClick={() => setShowPublishModal(true)}
                >
                  <FaUsers style={{ marginRight: '8px' }} /> 
                  Publish to Users
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  className="cancel-btn"
                  onClick={onClose}
                  disabled={loading}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="upload-btn"
                  disabled={!selectedFile || loading || success}
                >
                  {loading ? (
                    <>
                      <FaSpinner className="spinner" /> Uploading...
                    </>
                  ) : success ? (
                    <>
                      <FaCheck /> Uploaded
                    </>
                  ) : (
                    <>
                      <FaUpload /> Upload
                    </>
                  )}
                </button>
              </>
            )}
          </div>

          {/* File Format Guide */}
          <div className="format-guide">
            <p className="guide-title">📋 File Format Guide</p>
            <div className="format-examples">
              <div className="format-item">
                <strong>JSON Format:</strong>
                <code className="code-example">
                  {`[
  {
    "id": 1,
    "question": "What is...",
    "options": ["A", "B", "C", "D"],
    "answer": "A",
    "difficulty": "easy"
  }
]`}
                </code>
              </div>
              <div className="format-item">
                <strong>CSV Format:</strong>
                <code className="code-example">
                  Question,OptionA,OptionB,OptionC,OptionD,Answer,Difficulty
                </code>
              </div>
            </div>
          </div>
        </form>
      </div>

      {/* Publish to Users Modal */}
      {showPublishModal && (
        <PublishQuestionsToUsers
          questions={parsedQuestions}
          onClose={() => {
            setShowPublishModal(false);
            resetForm();
            onClose();
          }}
          onSuccess={(result) => {
            setShowPublishModal(false);
            resetForm();
            if (onSuccess) {
              onSuccess({
                name: fileName,
                description,
                fileName: selectedFile.name,
                size: selectedFile.size,
                publishedToUsers: result.users,
                totalPublished: result.result?.published,
              });
            }
            onClose();
          }}
        />
      )}

      {/* Overlay */}
      <div className="upload-overlay" onClick={onClose}></div>
    </div>
  );
}
