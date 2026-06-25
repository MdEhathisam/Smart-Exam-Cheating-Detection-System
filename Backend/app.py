import os

from app_improved import create_app
from realtime.socket_hub import socketio


app = create_app(os.getenv("FLASK_ENV", "development"))


if __name__ == "__main__":
    socketio.run(app, debug=app.config["DEBUG"], host="0.0.0.0", port=5000)
