# Control service image. The base image and every package are pinned by digest.
FROM python:3.12-slim@sha256:32d89e53fae4fdd5b1dfc4d5b3bab30ddc63bc11828467ac89f80e4fcb9ae585
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
COPY kontrol ./kontrol
USER 10001
EXPOSE 8790
CMD ["python", "-m", "kontrol"]
