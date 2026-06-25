from flask import Flask, jsonify, request
from flask_cors import CORS
from config_improved import config
from database_improved import init_db, DatabaseConnection
from realtime.socket_hub import init_socket, socketio
import logging
import os
import sys

def create_app(config_name="default"):
    """Application factory"""
    app = Flask(__name__)

    # Ensure logs are visible in the terminal.
    if not app.logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(logging.INFO)
        formatter = logging.Formatter("[%(asctime)s] %(levelname)s in %(module)s: %(message)s")
        handler.setFormatter(formatter)
        app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)
    
    # Load configuration
    app.config.from_object(config[config_name])
    
    # Initialize database
    init_db(app)
    
    # Configure CORS
    CORS(app, resources={
        r"/api/*": {
            "origins": app.config.get("CORS_ORIGINS", ["http://localhost:3000"]),
            "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            "allow_headers": ["Content-Type", "Authorization"],
            "max_age": 3600
        }
    })
    
    # Create upload directory
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(os.path.join(app.config["UPLOAD_FOLDER"], "ids"), exist_ok=True)
    
    # Register blueprints
    from models.admin_model import ensure_admin_setup
    from models.exam_model import exam_state
    from routes.auth_routes import auth_bp
    from routes.exam_routes import exam_bp
    from routes.admin_routes import admin_bp

    try:
        # Flask-MySQLdb expects an active request context for connection access.
        with app.test_request_context():
            DatabaseConnection.execute_query("SELECT 1", fetch_one=True)
            app.logger.info("MySQL Database connected.")
            exam_state.initialize_storage()
            ensure_admin_setup()
    except Exception as error:
        app.logger.warning("MySQL Database bootstrap skipped: %s", error)
    
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(exam_bp, url_prefix="/api/exam")
    app.register_blueprint(admin_bp, url_prefix="/api/admin")
    init_socket(app)
    
    # Error handlers
    @app.before_request
    def _log_request_start():
        if request.path.startswith("/api/") and request.method != "OPTIONS":
            print(f"[HTTP] {request.method} {request.path}", flush=True)

    @app.after_request
    def _log_request_end(response):
        if request.path.startswith("/api/") and request.method != "OPTIONS":
            print(f"[HTTP] {request.method} {request.path} -> {response.status_code}", flush=True)
        return response

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Resource not found"}), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({"error": "Internal server error"}), 500
    
    @app.errorhandler(Exception)
    def handle_exception(error):
        """Global exception handler to prevent 'write() before start_response' errors"""
        import traceback
        error_msg = str(error)
        print(f"\u274c Unhandled exception: {error_msg}")
        traceback.print_exc()
        
        try:
            # Try to return JSON error response
            return jsonify({"error": error_msg}), 500
        except Exception as response_error:
            # If response is already started, just log and return
            print(f"\u26a0\ufe0f Response already started, cannot send error: {str(response_error)}")
            return None
    
    return app


if __name__ == "__main__":
    app = create_app(os.getenv("FLASK_ENV", "development"))
    socketio.run(
        app,
        debug=app.config["DEBUG"],
        host="0.0.0.0",
        port=5000,
        use_reloader=False,
    )
