FROM python:3.12-slim
WORKDIR /app
COPY . .
ENV HOST=0.0.0.0 PORT=8099
EXPOSE 8099
CMD ["python3", "app.py"]
