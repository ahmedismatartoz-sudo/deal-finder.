FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends libx11-6 libxrender1 libxfixes3 libxi6 libxkbcommon0 libsm6 libice6 libgl1 libglx0 libegl1 libxext6 libgomp1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir bpy==5.3.1 numpy==2.5.5 pillow==13.0.0
COPY servi.py /servi.py
CMD ["python","-u","/servi.py"]
