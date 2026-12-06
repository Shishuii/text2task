# Worker image: the vtf factory plus headless Blender 4.2 LTS for the 3D tier.
FROM docker.io/library/python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      libx11-6 libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 libsm6 libice6 \
      libgl1 libegl1 libglu1-mesa libgomp1 curl xz-utils rsync \
    && rm -rf /var/lib/apt/lists/*
RUN curl -sSL https://download.blender.org/release/Blender4.2/blender-4.2.12-linux-x64.tar.xz \
      | tar -xJ -C /opt && mv /opt/blender-4.2.12-linux-x64 /opt/blender
ENV BLENDER=/opt/blender/blender PYTHONUNBUFFERED=1 HOME=/tmp
RUN pip install --no-cache-dir "pillow>=10.1" numpy opencv-python-headless "pydantic>=2" httpx \
      python-dotenv pytest pyyaml
WORKDIR /data/code
