# Apache Flink 1.20.5 + PyFlink 1.20.5 + Kafka SQL connector 3.4.0-1.20.
# The official flink:1.20.5-java17 image is not pullable here, so the same
# upstream distribution is installed on the shared JRE 17 base with an
# equivalent docker-entrypoint contract (jobmanager / taskmanager /
# FLINK_PROPERTIES).
FROM sctp/base-jre17:1.0

ARG FLINK_VERSION=1.20.5
ARG KAFKA_CONNECTOR_VERSION=3.4.0-1.20
ARG APACHE_MIRROR=https://mirrors.huaweicloud.com/apache

RUN groupadd --gid 9999 flink \
    && useradd --uid 9999 --gid 9999 --create-home --shell /bin/bash flink \
    && curl -fsSL --http1.1 --retry 5 --retry-delay 3 --retry-all-errors \
        --connect-timeout 20 --max-time 1800 \
        "${APACHE_MIRROR}/flink/flink-${FLINK_VERSION}/flink-${FLINK_VERSION}-bin-scala_2.12.tgz" \
        -o /tmp/flink.tgz \
    && tar -xzf /tmp/flink.tgz -C /opt \
    && mv "/opt/flink-${FLINK_VERSION}" /opt/flink \
    && rm -f /tmp/flink.tgz \
    && mkdir -p /opt/flink/checkpoints /opt/flink/savepoints \
    && chown -R flink:flink /opt/flink

# PyFlink runs inside the TaskManager, so the Python environment must live in
# the image. The Tsinghua index keeps the install fast and reproducible.
RUN python3 -m venv /opt/pyflink-venv \
    && /opt/pyflink-venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/pyflink-venv/bin/pip install --no-cache-dir \
        --index-url https://pypi.tuna.tsinghua.edu.cn/simple \
        apache-flink==${FLINK_VERSION} \
    && /opt/pyflink-venv/bin/python -c "import importlib.metadata as m; print('PyFlink', m.version('apache-flink'))"

RUN curl -fsSL --http1.1 --retry 5 --retry-delay 3 --retry-all-errors \
        --connect-timeout 20 \
        --output /opt/flink/lib/flink-sql-connector-kafka-${KAFKA_CONNECTOR_VERSION}.jar \
        "https://maven.aliyun.com/repository/public/org/apache/flink/flink-sql-connector-kafka/${KAFKA_CONNECTOR_VERSION}/flink-sql-connector-kafka-${KAFKA_CONNECTOR_VERSION}.jar" \
    && chown flink:flink /opt/flink/lib/flink-sql-connector-kafka-${KAFKA_CONNECTOR_VERSION}.jar \
    && ls -l /opt/flink/lib/flink-sql-connector-kafka-${KAFKA_CONNECTOR_VERSION}.jar

COPY entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

ENV FLINK_HOME=/opt/flink \
    PATH=/opt/pyflink-venv/bin:/opt/flink/bin:$PATH

WORKDIR /opt/flink
USER flink
ENTRYPOINT ["/usr/bin/tini", "--", "/docker-entrypoint.sh"]
