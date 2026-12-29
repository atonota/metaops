# TaskX kaynakları yalnız okur. Kendi ölçümlerini ayrı bir dizine yazar.
FROM python:3.13-slim
RUN pip install --no-cache-dir temporalio==1.38.0
COPY varliklar.py /tmp/varliklar.py
RUN python -I /tmp/varliklar.py /app && rm /tmp/varliklar.py
COPY --chmod=0644 taskx.py hiz.py /app/
USER 65534:65534
CMD ["python", "-I", "/app/taskx.py"]
