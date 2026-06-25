from flask_mysqldb import MySQL
import MySQLdb.cursors
from flask import current_app

mysql = MySQL()


def _get_connection():
    """
    Returns (connection, is_temporary).
    - Uses flask_mysqldb request-local connection when available.
    - Falls back to direct MySQLdb connection for startup/bootstrap flows.
    """
    try:
        connection = getattr(mysql, "connection", None)
        if connection is not None:
            return connection, False
    except Exception:
        pass

    try:
        connection = MySQLdb.connect(
            host=current_app.config.get("MYSQL_HOST", "localhost"),
            user=current_app.config.get("MYSQL_USER", "root"),
            passwd=current_app.config.get("MYSQL_PASSWORD", ""),
            db=current_app.config.get("MYSQL_DB", "secd_db"),
            port=int(current_app.config.get("MYSQL_PORT", 3306)),
            charset="utf8mb4",
            autocommit=False,
        )
        return connection, True
    except Exception:
        raise Exception("Database connection is not available. Ensure MySQL is configured and reachable.")


def init_db(app):
    """Initialize database connection with Flask app"""
    mysql.init_app(app)
    return mysql


class DatabaseConnection:
    """Context manager for database connections"""
    
    @staticmethod
    def execute_query(query, args=None, fetch_one=False):
        """Execute a query and return results"""
        cursor = None
        connection = None
        temporary = False
        try:
            connection, temporary = _get_connection()
            cursor = connection.cursor(MySQLdb.cursors.DictCursor)
            cursor.execute(query, args)
            
            if fetch_one:
                result = cursor.fetchone()
            else:
                result = cursor.fetchall()
            
            cursor.close()
            return result
        except Exception as e:
            raise Exception(f"Database error: {str(e)}")
        finally:
            if cursor:
                cursor.close()
            if temporary and connection:
                connection.close()

    @staticmethod
    def execute_insert(query, args=None):
        """Execute an insert query and return the inserted row id"""
        cursor = None
        connection = None
        temporary = False
        try:
            connection, temporary = _get_connection()
            cursor = connection.cursor()
            cursor.execute(query, args)
            inserted_id = cursor.lastrowid
            connection.commit()
            return inserted_id
        except Exception as e:
            if connection is not None:
                connection.rollback()
            raise Exception(f"Database error: {str(e)}")
        finally:
            if cursor:
                cursor.close()
            if temporary and connection:
                connection.close()

    @staticmethod
    def execute_many(query, args_list):
        """Execute many statements in a single transaction"""
        cursor = None
        connection = None
        temporary = False
        try:
            connection, temporary = _get_connection()
            cursor = connection.cursor()
            cursor.executemany(query, args_list)
            affected = cursor.rowcount
            connection.commit()
            return affected
        except Exception as e:
            if connection is not None:
                connection.rollback()
            raise Exception(f"Database error: {str(e)}")
        finally:
            if cursor:
                cursor.close()
            if temporary and connection:
                connection.close()

    @staticmethod
    def execute_script(statements):
        """Execute a sequence of SQL statements"""
        cursor = None
        connection = None
        temporary = False
        try:
            connection, temporary = _get_connection()
            cursor = connection.cursor()
            for statement in statements:
                cursor.execute(statement)
            connection.commit()
        except Exception as e:
            if connection is not None:
                connection.rollback()
            raise Exception(f"Database error: {str(e)}")
        finally:
            if cursor:
                cursor.close()
            if temporary and connection:
                connection.close()
    
    @staticmethod
    def execute_update(query, args=None):
        """Execute an update/insert/delete query"""
        cursor = None
        connection = None
        temporary = False
        try:
            connection, temporary = _get_connection()
            cursor = connection.cursor()
            cursor.execute(query, args)
            connection.commit()
            return cursor.rowcount
        except Exception as e:
            if connection is not None:
                connection.rollback()
            raise Exception(f"Database error: {str(e)}")
        finally:
            if cursor:
                cursor.close()
            if temporary and connection:
                connection.close()
