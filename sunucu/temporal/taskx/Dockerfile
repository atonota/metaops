# TaskX kaynakları yalnız okur. Kendi ölçümlerini ayrı bir dizine yazar.
FROM python:3.13-slim
RUN pip install --no-cache-dir temporalio==1.38.0
COPY varliklar.py /tmp/varliklar.py
RUN python -I /tmp/varliklar.py /app && rm /tmp/varliklar.py
COPY taskx.py hiz.py hareket.py gorunum.css duzen.css genis.css gorunum.js urls.js takvim.js gorevler.js uyarlama.js gezinme.js pivot.js pivot.css /app/
RUN chmod 0644 /app/*.py /app/*.css /app/*.js
USER 65534:65534
CMD ["python", "-I", "/app/taskx.py"]
