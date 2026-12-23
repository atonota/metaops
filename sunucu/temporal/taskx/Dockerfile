# TaskX: görev kuyruğunun Türkçe ilerleme uygulaması. TaskX yalnız okur.
FROM python:3.13-slim
RUN pip install --no-cache-dir temporalio==1.38.0
COPY varliklar.py /tmp/varliklar.py
RUN python -I /tmp/varliklar.py /app && rm /tmp/varliklar.py
COPY taskx.py /app/taskx.py
USER 65534:65534
CMD ["python", "-I", "/app/taskx.py"]
