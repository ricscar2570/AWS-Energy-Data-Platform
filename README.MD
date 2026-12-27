# EnergyStream · Event-time processing for energy telemetry

A reproducible local reference implementation with synthetic IoT events. The [companion serverless adapter](https://github.com/ricscar2570/Serverless-Data-Engineering-Pipeline/pull/1) shares the v1 validator and schema. The original CloudFormation and historical notes are preserved separately from the verified local paths. No cloud account is required.

## Try it in Python 3.12

Run commands from the repository root in a fresh directory. Reusing the same source name requires an immutable prefix. Use a new source ID when replacing a file.

```sh
python scripts/iot_data_simulation.py --count 10000 > readings.jsonl
python -m scripts.ledger demo.sqlite readings.jsonl --source synthetic-1
python -m scripts.ledger demo.sqlite readings.jsonl --source synthetic-1
python -m unittest discover -s tests -v
python -m bench.durable
```

Both imports report 10,000 accepted readings, 840 windows and 3,013,876,570 Wh. The SQLite WAL transaction commits event identity, totals, source positions and quarantine together. Crash tests terminate a writer mid-transaction. Counters and watt-hours are reconciled on read. Each partition is contiguous starting at zero. Retain the immutable source for reprocessing since quarantine stores only a reason, position and fingerprint. Use a new database to deliberately recompute a corrected source.

## Live local stack

Use Docker Compose v2 on a trusted development host, Python 3.12, curl and a Bash shell with sha256sum. The initial setup downloads packages, images and verified connector jars. No AWS credentials belong in this environment.

```sh
python -m pip install paho-mqtt==2.1.0 dbt-clickhouse==1.9.2 dbt-core==1.9.8
bash ops/stack.sh --keep
python scripts/iot_data_simulation.py --mqtt --count 1000
```

Without --keep the smoke test removes its own randomized Compose project and volumes on exit. With --keep it prints the exact cleanup command. Do not remove the volume to restart an existing bridge. The default local Grafana login is admin / local-demo on http://127.0.0.1:3000/d/energy. Prometheus runs at http://127.0.0.1:9090. Loopback-only ports and public demo credentials are for isolated test machines.

```mermaid
flowchart TD
  A[MQTT QoS 1] --> B[SQLite ledger and outbox]
  B --> C[Kafka readings]
  B --> D[Quarantine]
  C --> E[Flink event-time windows]
  E --> F[Kafka totals]
  F --> G[ClickHouse]
  G --> H[dbt meters]
  G --> I[Prometheus]
  B --> I
  I --> J[Grafana]
```

The check sends three unique readings, a duplicate, a later event to advance the watermark, a late record and malformed JSON. The first closed minute must total 13,000 Wh. A bounded MQTT queue limits pending work. The outbox retries unsent reads. A crash between a Kafka acknowledgement and SQLite marking the message sent can replay it. No distributed exactly-once guarantee is claimed. Flink checkpoints in the demo are ephemeral. ClickHouse uses ReplacingMergeTree keyed by sensor and minute with FINAL reads. A single Kafka partition and a single worker are intentional. The last window stays open until later telemetry arrives. Set retention and disk limits before long-running use.

## Contract and failure boundaries

[energy.v1](energy.v1.schema.json) uses integer Wh per interval, never cumulative meter values. The aliases energy_consumption and value accept kWh in 0.001 increments. The numeric timestamp fallback interprets 100000000000 and above as milliseconds. Use ts_ms explicitly for older dates. ISO dates require a timezone except legacy device_id payloads, interpreted as UTC. Supply a globally unique event_id or emit at most one reading per meter per millisecond. Incompatible reuse of an ID enters quarantine. Late events are excluded when a minute closes at the per-meter high-water mark minus ten seconds. Flink uses a stream watermark, so sparse sensors can diverge from the local per-meter ledger. Reconcile such sources before publishing. Contract changes must update both repositories and pinned fingerprints.

## Reproducible measurements

- [Durable ingestion](bench/durable.json) measures 200,000 inputs in batches of 1,000 on local SQLite, including parsing and commit, excluding generation. The run accepted 190,000 unique readings, identified 10,000 duplicates and verified 1,900,000 Wh. Reopen time includes replay of the last committed batch. This is separate from the interrupted-writer test.
- [Native computation](bench/kernel.jsonl) is a separate synthetic stress test, **not pipeline throughput**. Compile with `g++ -O2 -std=c++17 bench/kernel.cpp -o /tmp/kernel && /tmp/kernel`. Each run checks 100 million in-memory arrivals from 10,000 virtual meters, including 5 million duplicates and 10 million out-of-order events. The test checks every one of 1,590,000 time buckets against an independent formula. It uses dense integer IDs and a bitmap. Timings exclude transport, serialization, persistence and final assertions.
- [Spark and Iceberg](ops/lake.py) are an independent local backfill test. With Java 17 and PySpark 3.5.4 run `bash ops/jar.sh iceberg/iceberg-spark-runtime-3.5_2.12/1.7.1/iceberg-spark-runtime-3.5_2.12-1.7.1.jar /tmp/energy-iceberg.jar` then `ICEBERG_JAR=/tmp/energy-iceberg.jar python -m ops.lake`. The catalog is temporary. Two merges with repeated rows must preserve 1,000 IDs and 499,500,000 Wh after an additive schema change.
- CI measures statement coverage for the Python scripts exercised by unit tests. Docker services, dbt, Terraform and Spark have separate integration or validation checks. Timings vary with machine and load. Sustained end-to-end throughput and disaster recovery across hosts remain unmeasured.

## Optional cloud boundary

CI only validates Terraform with backend initialization disabled. The optional profile defaults to zero resources. Never apply it for this demo. A real deployment requires an external Lambda ARN, execution role, stream and topic permissions and ENERGY_TOPIC_ARN. Alert deduplication is scoped to one invocation. AWS publishing requires explicit --aws-endpoint and certificates and may incur charges. The original cloud design below describes goals and external steps outside local validation.

## Historical AWS proposal

# AWS Energy Data Platform

## Overview
The **AWS Energy Data Platform** is a robust, scalable solution for monitoring, analyzing, and optimizing energy data in real time. Built entirely on AWS services, it leverages IoT, big data, and machine learning to help industrial facilities optimize energy usage, predict anomalies, and visualize critical metrics. The platform is designed to seamlessly integrate with modern industrial setups, ensuring flexibility and scalability.

AWS Energy Data Platform Architecture]

## Features
- **Real-Time Data Collection**: Leverages AWS IoT Core and Amazon Kinesis for seamless streaming of energy data from industrial sensors. This ensures immediate availability of data for analysis and decision-making.
- **ETL Pipeline**: Processes and transforms raw data using AWS Glue, enabling efficient preparation of datasets for analytics and machine learning.
- **Big Data Analytics**: Executes efficient queries with Amazon Athena and supports scalable analysis for both historical and live data.
- **Predictive Maintenance**: Uses Amazon SageMaker to identify patterns in energy consumption and predict potential system failures or inefficiencies, reducing downtime and maintenance costs.
- **Interactive Dashboard**: Amazon QuickSight provides dynamic visualization of energy KPIs, anomaly detection, and performance trends.
- **Alerting System**: AWS Lambda and SNS send real-time alerts for critical events, empowering swift corrective actions.

---

## Potential Use Cases
1. **Industrial Energy Optimization**:
   - Monitor and analyze energy consumption patterns to identify cost-saving opportunities.
   - Reduce operational inefficiencies by detecting and addressing anomalies in real-time.

2. **Predictive Maintenance**:
   - Leverage predictive analytics to schedule maintenance before system failures occur.
   - Prolong the life of machinery by avoiding overuse and ensuring optimal conditions.

3. **Compliance and Reporting**:
   - Generate automated reports to meet regulatory requirements.
   - Maintain an audit trail of energy consumption and system performance.

4. **Scalability for Multi-Plant Operations**:
   - Extend the platform across multiple facilities, aggregating data for centralized analysis and reporting.

---

## Architecture

```plaintext
IoT Sensors  -->  AWS IoT Core  -->  Amazon Kinesis  -->  S3 (Raw Data)
                                           |
                                        AWS Glue
                                           |
S3 (Processed Data)  -->  Amazon Redshift/Athena  -->  Amazon QuickSight
                                           |
                                        SageMaker
                                           |
                                       Lambda + SNS
```

The architecture ensures that data flows seamlessly from collection to visualization, enabling real-time insights and data-driven decision-making.

---

## Getting Started
### Prerequisites
Ensure you have:
- An active AWS account.
- AWS CLI installed and configured.
- Python 3.8 or higher.

### Installation Steps
1. **Clone the Repository**:
   ```bash
   git clone https://github.com/ricscar2570/aws-energy-data-platform.git
   cd aws-energy-data-platform
   ```
2. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
3. **Deploy AWS Resources**:
   Use the provided CloudFormation template to set up AWS services:
   ```bash
   aws cloudformation deploy --template-file template.yaml --stack-name energy-data-platform
   ```

---

## Functional Components

### 1. Real-Time Data Collection
**AWS IoT Core** and **Amazon Kinesis** ensure seamless ingestion of data from IoT sensors. Data is continuously streamed into the system, allowing for immediate processing and storage.

#### Example Data:
```json
{
  "sensor_id": "Sensor01",
  "timestamp": 1672531200,
  "energy_consumption": 320.5,
  "status": "active"
}
```
#### Data Flow:
![Data Flow]

---

### 2. ETL Pipeline
Data is processed using **AWS Glue** to clean and transform raw sensor data into a structured format for analysis. The pipeline ensures high-quality data preparation, ready for downstream analytics.

#### Key Benefits:
- Automates data cleaning and transformation tasks.
- Scales effortlessly with growing data volumes.

#### Script Highlights:
```python
mapped_frame = ApplyMapping.apply(
    frame=datasource,
    mappings=[
        ("sensor_id", "string", "sensor_id", "string"),
        ("timestamp", "double", "event_time", "timestamp"),
        ("energy_consumption", "double", "consumption", "double"),
        ("status", "string", "status", "string")
    ]
)
```
---

### 3. Data Storage and Analytics
- **Amazon S3**: Acts as a data lake for raw and processed data, supporting flexible data storage and retrieval.
- **Amazon Redshift**: Serves as the data warehouse for efficient querying and large-scale analytics.
- **Amazon Athena**: Provides SQL-based queries directly on S3 data, enabling fast insights without setting up additional infrastructure.

#### Example Query (Athena):
```sql
SELECT sensor_id, AVG(energy_consumption) AS avg_consumption
FROM energy_data
GROUP BY sensor_id;
```
---

### 4. Machine Learning
**Amazon SageMaker** trains a predictive model to identify anomalies in energy usage. This allows the platform to proactively address inefficiencies and potential issues.

#### Key Features:
- Supports end-to-end machine learning workflows.
- Integrates seamlessly with other AWS services for data access and model deployment.

#### Model Training Script:
```python
from sklearn.ensemble import RandomForestRegressor
model = RandomForestRegressor()
model.fit(X_train, y_train)
```
---

### 5. Visualization
Create interactive dashboards using **Amazon QuickSight** to monitor KPIs such as:
- Average energy consumption.
- Anomaly trends.
- Status of sensors.

#### Customizable Dashboards:
Dashboards can be tailored to display specific metrics for different stakeholders, such as operational teams, managers, or compliance officers.

![Dashboard Example]

---

### 6. Alerting System
**AWS Lambda** triggers alerts for anomalies detected in real time, sending notifications via **Amazon SNS**. This ensures critical events are immediately brought to attention.

#### Example Use Case:
- Notify maintenance teams when energy consumption exceeds a threshold.
- Send weekly summary reports to managers.

#### Lambda Function:
```python
sns.publish(
    TopicArn="arn:aws:sns:region:account-id:EnergyAlerts",
    Message=f"High energy consumption detected: {consumption} kWh",
    Subject="Energy Alert"
)
```
---

## How to Contribute
1. Fork the repository.
2. Create a feature branch:
   ```bash
   git checkout -b feature-name
   ```
3. Commit your changes:
   ```bash
   git commit -m "Add new feature"
   ```
4. Push to the branch and open a pull request.

---

## License
This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

---
