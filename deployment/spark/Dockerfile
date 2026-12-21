# Apache Spark 4.3.0 (Hadoop 3 bundle) standalone runtime.
# The official apache/spark image cannot be pulled from Docker Hub on this
# network, so the same upstream binary distribution is installed on the shared
# JRE 17 base. Spark 4.x requires Java 17 and Python 3.9+; the base provides
# OpenJDK 17 and Python 3.10.
FROM sctp/base-jre17:1.0

ARG SPARK_VERSION=4.3.0
ARG APACHE_MIRROR=https://mirrors.tuna.tsinghua.edu.cn/apache

RUN curl -fsSL --retry 3 --retry-delay 2 \
        "${APACHE_MIRROR}/spark/spark-${SPARK_VERSION}/spark-${SPARK_VERSION}-bin-hadoop3.tgz" \
        -o /tmp/spark.tgz \
    && tar -xzf /tmp/spark.tgz -C /opt \
    && mv "/opt/spark-${SPARK_VERSION}-bin-hadoop3" /opt/spark \
    && rm -f /tmp/spark.tgz \
    && ln -s /opt/spark/bin/spark-submit /usr/local/bin/spark-submit \
    && /opt/spark/bin/spark-submit --version 2>&1 | head -n 8

ENV SPARK_HOME=/opt/spark \
    SPARK_NO_DAEMONIZE=true \
    PYSPARK_PYTHON=/usr/bin/python3 \
    PYSPARK_DRIVER_PYTHON=/usr/bin/python3 \
    PATH=/opt/spark/bin:$PATH

WORKDIR /opt/spark
