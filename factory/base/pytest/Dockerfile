# Small image for pure-Python unit tests (labkit, validators) on the cluster.
# Same Python minor version as the ubuntu:24.04 base image.
FROM docker.io/library/python:3.12-slim
RUN pip install --no-cache-dir pytest==8.3.4 pyyaml==6.0.2
WORKDIR /work
