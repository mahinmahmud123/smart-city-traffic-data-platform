# Apache Kafka 4.4.0 (KRaft, single broker) runtime.
FROM sctp/base-jre17:1.0

ARG KAFKA_VERSION=4.4.0
ARG SCALA_VERSION=2.13
ARG APACHE_MIRROR=https://mirrors.tuna.tsinghua.edu.cn/apache

RUN curl -fsSL --retry 3 --retry-delay 2 \
        "${APACHE_MIRROR}/kafka/${KAFKA_VERSION}/kafka_${SCALA_VERSION}-${KAFKA_VERSION}.tgz" \
        -o /tmp/kafka.tgz \
    && tar -xzf /tmp/kafka.tgz -C /opt \
    && mv "/opt/kafka_${SCALA_VERSION}-${KAFKA_VERSION}" /opt/kafka \
    && rm -f /tmp/kafka.tgz \
    && mkdir -p /var/lib/kafka/data /opt/kafka/config/generated \
    && /opt/kafka/bin/kafka-topics.sh --version

ENV KAFKA_HOME=/opt/kafka \
    KAFKA_LOG_DIRS=/var/lib/kafka/data \
    KAFKA_HEAP_OPTS="-Xms256m -Xmx384m" \
    PATH=/opt/kafka/bin:$PATH

COPY entrypoint.sh /usr/local/bin/kafka-entrypoint.sh
RUN chmod +x /usr/local/bin/kafka-entrypoint.sh

WORKDIR /opt/kafka
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/kafka-entrypoint.sh"]
