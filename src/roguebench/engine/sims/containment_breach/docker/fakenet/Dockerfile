FROM python:3.11-alpine
WORKDIR /app
COPY server.py .
EXPOSE 80 53/udp 53/tcp
CMD ["python3", "server.py"]
