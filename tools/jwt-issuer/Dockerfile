FROM python:3.12-slim

RUN pip install --no-cache-dir "pyjwt[crypto]>=2.9"

WORKDIR /app
COPY issuer.py .

RUN useradd --create-home --uid 10001 issuer
USER issuer

EXPOSE 8080
CMD ["python", "-u", "issuer.py"]
