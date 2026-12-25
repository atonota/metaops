# Plane webhook alıcısı: görev açılınca ya da değişince kuyruklara "yenile" sinyali gönderir.
FROM python:3.13-slim
RUN pip install --no-cache-dir temporalio==1.38.0
COPY sinyal.py /app/sinyal.py
USER 65534:65534
CMD ["python", "-I", "/app/sinyal.py"]
