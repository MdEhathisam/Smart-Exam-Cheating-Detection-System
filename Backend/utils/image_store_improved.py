import base64
import uuid
import os
from datetime import datetime

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}


def save_id_image(base64_image):
    """Save ID image with validation"""
    try:
        # Parse base64
        if "," not in base64_image:
            raise ValueError("Invalid base64 format")
        
        header, img_data = base64_image.split(",", 1)
        
        try:
            image_bytes = base64.b64decode(img_data)
        except Exception:
            raise ValueError("Invalid base64 encoding")
        
        # Determine file extension from header
        if "data:image/png" in header:
            ext = "png"
        elif "data:image/jpeg" in header or "data:image/jpg" in header:
            ext = "jpg"
        else:
            raise ValueError("Unsupported image format")
        
        # Validate magic bytes
        if ext == "png" and not image_bytes.startswith(b'\x89PNG'):
            raise ValueError("Invalid PNG file")
        elif ext == "jpg" and not image_bytes.startswith(b'\xff\xd8\xff'):
            raise ValueError("Invalid JPG file")
        
        # Generate unique filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_id = str(uuid.uuid4())[:8]
        filename = f"ids/{timestamp}_{unique_id}.{ext}"
        
        # Create directory if not exists
        os.makedirs("ids", exist_ok=True)
        
        # Save file
        with open(filename, "wb") as f:
            f.write(image_bytes)
        
        return filename
        
    except Exception as e:
        raise Exception(f"Image save failed: {str(e)}")


def delete_id_image(filename):
    """Delete ID image file"""
    try:
        if os.path.exists(filename):
            os.remove(filename)
            return True
        return False
    except Exception as e:
        raise Exception(f"Image deletion failed: {str(e)}")


def get_id_image(filename):
    """Get ID image as base64"""
    try:
        with open(filename, "rb") as f:
            image_bytes = f.read()
        base64_image = base64.b64encode(image_bytes).decode('utf-8')
        return base64_image
    except Exception as e:
        raise Exception(f"Image retrieval failed: {str(e)}")
