import base64
import uuid
import os

def save_id_image(base64_image):
    image_data = base64.b64decode(base64_image.split(",")[1])
    filename = f"ids/{uuid.uuid4()}.png"
    os.makedirs("ids", exist_ok=True)
    with open(filename, "wb") as f:
        f.write(image_data)
    return filename
