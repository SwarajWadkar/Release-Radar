# Use official Python runtime as a parent image
FROM python:3.12-slim

# Set working directory inside the container
WORKDIR /app

# Copy requirements and install dependencies
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code
COPY . .

# Expose port 8888 to the outside world
EXPOSE 8888

# Command to run the app with Uvicorn on port 8888
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8888"]
