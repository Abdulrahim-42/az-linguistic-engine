FROM python:3.11-slim
WORKDIR /app
COPY ./requirements.txt ./requirements.txt
RUN pip install -r requirements.txt
COPY ./api ./api
EXPOSE 5000
CMD ["python","-m","uvicorn","api.server:app","--host","0.0.0.0","--port","5000"]
