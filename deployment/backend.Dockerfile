FROM python:3.11-slim

WORKDIR /app

COPY Backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY Backend /app

EXPOSE 5000

CMD ["python", "app.py"]
