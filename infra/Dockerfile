FROM public.ecr.aws/lambda/python:3.12
COPY packages/ /var/task/packages/
COPY config/ /var/task/config/
CMD ["prithvi_api.app.handler"]
