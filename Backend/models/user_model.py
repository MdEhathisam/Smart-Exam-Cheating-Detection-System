from database_improved import DatabaseConnection


def get_user_by_email(email):
    try:
        result = DatabaseConnection.execute_query(
            "SELECT id, name, email, password_hash, status FROM users WHERE email=%s",
            (email,),
            fetch_one=True
        )
        return result
    except Exception:
        return None


def create_user(name, email, password_hash):
    try:
        user_id = DatabaseConnection.execute_insert(
            "INSERT INTO users(name, email, password_hash, phone, status) VALUES(%s, %s, %s, %s, %s)",
            (name, email, password_hash, None, "active")
        )
        return user_id
    except Exception:
        return None


def list_users():
    try:
        users = DatabaseConnection.execute_query(
            "SELECT id, name, email, phone, status, created_at, updated_at FROM users ORDER BY created_at DESC"
        )
        return users if users else []
    except Exception:
        return []


def get_user_by_id(user_id):
    try:
        result = DatabaseConnection.execute_query(
            "SELECT id, name, email, phone, status, created_at, updated_at FROM users WHERE id=%s",
            (user_id,),
            fetch_one=True
        )
        return result
    except Exception:
        return None


def create_user_profile(name, email, password_hash, phone=None, status="active"):
    try:
        user_id = DatabaseConnection.execute_insert(
            "INSERT INTO users(name, email, password_hash, phone, status) VALUES(%s, %s, %s, %s, %s)",
            (name, email, password_hash, phone, status)
        )
        return user_id
    except Exception:
        return None


def update_user_profile(user_id, name, email, phone=None, status="active"):
    try:
        connection, temporary = _get_connection()
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE users SET name=%s, email=%s, phone=%s, status=%s WHERE id=%s",
            (name, email, phone, status, user_id)
        )
        connection.commit()
        rowcount = cursor.rowcount
        cursor.close()
        if temporary:
            connection.close()
        return rowcount
    except Exception:
        return 0


def delete_user_profile(user_id):
    try:
        connection, temporary = _get_connection()
        cursor = connection.cursor()
        cursor.execute("DELETE FROM users WHERE id=%s", (user_id,))
        connection.commit()
        rowcount = cursor.rowcount
        cursor.close()
        if temporary:
            connection.close()
        return rowcount
    except Exception:
        return 0


def _get_connection():
    """Helper function to get database connection"""
    from database_improved import _get_connection as get_conn
    return get_conn()
