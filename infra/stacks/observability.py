from aws_cdk import Duration, Stack
from aws_cdk import aws_cloudwatch as cw
from constructs import Construct


class ObservabilityStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        cw.Alarm(
            self,
            "PrithviApi5xxAlarm",
            metric=cw.Metric(
                namespace="AWS/ApiGateway",
                metric_name="5XXError",
                period=Duration.minutes(5),
                statistic="Sum",
            ),
            threshold=5,
            evaluation_periods=1,
        )
