# Apache Hadoop 3.5.0 HDFS runtime (NameNode + DataNodes).
# Built from the official Apache tarball because Docker Hub is unreachable.
FROM sctp/base-jre17:1.0

ARG HADOOP_VERSION=3.5.0
ARG APACHE_MIRROR=https://mirrors.tuna.tsinghua.edu.cn/apache

RUN curl -fsSL --retry 3 --retry-delay 2 \
        "${APACHE_MIRROR}/hadoop/common/hadoop-${HADOOP_VERSION}/hadoop-${HADOOP_VERSION}.tar.gz" \
        -o /tmp/hadoop.tar.gz \
    && tar -xzf /tmp/hadoop.tar.gz -C /opt \
    && mv "/opt/hadoop-${HADOOP_VERSION}" /opt/hadoop \
    && rm -f /tmp/hadoop.tar.gz \
    && mkdir -p /hadoop/dfs/name /hadoop/dfs/data \
    && /opt/hadoop/bin/hdfs version

ENV HADOOP_HOME=/opt/hadoop \
    HADOOP_CONF_DIR=/opt/hadoop/etc/hadoop \
    HADOOP_LOG_DIR=/opt/hadoop/logs \
    HADOOP_HEAPSIZE_MAX=320 \
    HADOOP_USER_NAME=root \
    PATH=/opt/hadoop/bin:/opt/hadoop/sbin:$PATH

WORKDIR /opt/hadoop
