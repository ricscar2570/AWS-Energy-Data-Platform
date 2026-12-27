"""Finite local demo by default. AWS IoT requires deliberate opt-in."""
import argparse
import json
import random
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--sensors", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--aws-endpoint", help="Opt into billable AWS IoT with local certificates")
    parser.add_argument("--mqtt", action="store_true", help="Publish to local Compose instead of stdout")
    args = parser.parse_args()
    if args.count < 1 or args.sensors < 1 or (args.mqtt and args.aws_endpoint):
        parser.error("Choose one destination and positive counts")
    rng = random.Random(args.seed)
    start = int(time.time()) if args.mqtt or args.aws_endpoint else 1704067200
    if args.aws_endpoint:
        from AWSIoTPythonSDK.MQTTLib import AWSIoTMQTTClient
        client = AWSIoTMQTTClient("EnergySensor01")
        client.configureEndpoint(args.aws_endpoint, 8883)
        client.configureCredentials("root-ca.pem", "private.pem.key", "certificate.pem.crt")
        client.connect()
    elif args.mqtt:
        import paho.mqtt.client as mqtt
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        client.connect("127.0.0.1")
        client.loop_start()
    for i in range(args.count):
        data = json.dumps(dict(sensor_id=f"Sensor{i%args.sensors+1:02}",
                               timestamp=start+5*(i//args.sensors),
                               energy_consumption=rng.randint(10000,50000)/100,status="active"))
        if args.mqtt:
            client.publish("energy/data", data, 1).wait_for_publish(10)
        elif args.aws_endpoint:
            client.publish("energy/data", data, 1)
            time.sleep(5)
        else:
            print(data)
    if args.mqtt or args.aws_endpoint:
        client.disconnect()
    if args.mqtt:
        client.loop_stop()


if __name__ == "__main__":
    main()
