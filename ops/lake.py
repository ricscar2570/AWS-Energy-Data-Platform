"""Spark local Iceberg integration with a temporary filesystem catalog."""
import os
from tempfile import TemporaryDirectory
from pyspark.sql import SparkSession
from scripts.energy_contract import normalize


def check():
    with TemporaryDirectory() as warehouse:
        spark = (SparkSession.builder.master("local[2]").appName("EnergyStream")
                 .config("spark.ui.enabled", "false")
                 .config("spark.sql.shuffle.partitions", "2")
                 .config("spark.jars", os.environ["ICEBERG_JAR"])
                 .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
                 .config("spark.sql.catalog.lake", "org.apache.iceberg.spark.SparkCatalog")
                 .config("spark.sql.catalog.lake.type", "hadoop")
                 .config("spark.sql.catalog.lake.warehouse", warehouse).getOrCreate())
        try:
            spark.sparkContext.setLogLevel("ERROR")
            sql = spark.sql
            sql("CREATE NAMESPACE lake.energy")
            sql("CREATE TABLE lake.energy.events (event_id STRING, sensor_id STRING, ts_ms BIGINT, wh BIGINT) USING iceberg")
            rows = [normalize(dict(device_id=str(i%10), timestamp=1704067200+i, value=i))
                    for i in range(1000)]
            spark.createDataFrame(rows+rows[:50]).dropDuplicates().createOrReplaceTempView("incoming")
            for _ in range(2):
                sql("""MERGE INTO lake.energy.events t USING incoming s ON t.event_id=s.event_id
                       WHEN NOT MATCHED THEN INSERT (event_id,sensor_id,ts_ms,wh)
                       VALUES (s.event_id,s.sensor_id,s.ts_ms,s.wh)""")
                result = sql("SELECT count(*), count(distinct event_id), sum(wh) FROM lake.energy.events").first()
                assert tuple(result) == (1000, 1000, 499500000), result
            sql("ALTER TABLE lake.energy.events ADD COLUMNS (site STRING)")
            assert sql("SELECT count(*) FROM lake.energy.events WHERE site IS NULL").first()[0] == 1000
            print("Iceberg replay + additive evolution PASS", tuple(result))
        finally:
            spark.stop()


if __name__ == "__main__":
    check()
