from pathlib import Path
from aws_cdk import Duration, Stack
from aws_cdk import aws_apigatewayv2 as apigwv2
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_lambda as _lambda
from constructs import Construct


class ApiStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        api_src = str(Path(__file__).resolve().parents[2] / "packages" / "api" / "src")
        self.fn = _lambda.Function(
            self,
            "PrithviApiFunction",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="prithvi_api.app.handler",
            code=_lambda.Code.from_asset(api_src),
            memory_size=1024,
            timeout=Duration.seconds(30),
        )
        self.http_api = apigwv2.HttpApi(
            self,
            "PrithviHttpApi",
            default_integration=integrations.HttpLambdaIntegration("LambdaInt", self.fn),
        )
