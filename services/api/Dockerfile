FROM python:3.12-slim
WORKDIR /opt/mandi
COPY services/api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY services services
USER 65534
CMD ["uvicorn","services.api.app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
