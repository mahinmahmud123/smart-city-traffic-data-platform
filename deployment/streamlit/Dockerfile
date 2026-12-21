# Streamlit dashboard image, built on the shared Ubuntu 22.04 base because
# python:3.12-slim cannot be pulled from Docker Hub on this network. Python
# 3.10 is fully supported by Streamlit 1.41 / Plotly 5.24 / pandas 2.2.
FROM sctp/base-jre17:1.0

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN python3 -m venv /opt/dashboard-venv \
    && /opt/dashboard-venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/dashboard-venv/bin/pip install --no-cache-dir \
        --index-url https://pypi.tuna.tsinghua.edu.cn/simple \
        streamlit==1.41.1 plotly==5.24.1 pandas==2.2.3 pyarrow==18.1.0 PyYAML==6.0.2 \
    && /opt/dashboard-venv/bin/python -c "import streamlit, plotly, pandas; print('dashboard deps ok')"

ENV PATH=/opt/dashboard-venv/bin:$PATH

WORKDIR /opt/project
EXPOSE 8501
CMD ["streamlit", "run", "src/visualisation/app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
