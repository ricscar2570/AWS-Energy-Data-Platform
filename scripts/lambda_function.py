"""Manual AWS adapter. No client creation during module import."""
import os
if __package__:
    from .energy_contract import decode, normalize
else:
    from energy_contract import decode, normalize


def lambda_handler(event, context, sns=None):
    records = [normalize(decode(record)) for record in event["Records"]]
    alerted = set()
    for row in records:
        if row["wh"] > 400000 and row["event_id"] not in alerted:
            if sns is None:
                import boto3
                sns = boto3.client("sns")
            sns.publish(TopicArn=os.environ["ENERGY_TOPIC_ARN"],
                        Message=f"High energy consumption detected: {row['wh']/1000} kWh",
                        Subject="Energy Alert")
            alerted.add(row["event_id"])
    return {"processed": len(records), "alerts": len(alerted)}
