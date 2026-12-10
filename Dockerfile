FROM python:3.11-slim
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
COPY src /app/src
COPY data /app/data
EXPOSE 21540
CMD ["sh", "-c", "python3 -m gramlift --root /state load && exec python3 -m gramlift --root /state serve --host 0.0.0.0 --port 21540"]
