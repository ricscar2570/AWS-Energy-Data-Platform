FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir paho-mqtt==2.1.0 confluent-kafka==2.8.2 prometheus-client==0.21.1
COPY scripts/energy_contract.py scripts/ledger.py scripts/
COPY ops/bridge.py ops/
CMD ["python", "-u", "-m", "ops.bridge"]
