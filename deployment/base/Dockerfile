# Shared runtime base: Ubuntu 22.04 + OpenJDK 17 (JRE) + Python 3.10.
# Docker Hub is unreachable from this network and the available registry
# mirrors throttle large blobs to well under 200 KiB/s, so the engine images
# are assembled from the official Apache binary distributions instead. The
# versions therefore match the pinned upstream releases exactly.
FROM ubuntu:22.04

# Plain HTTP on purpose: ca-certificates is installed by this very layer, so an
# HTTPS mirror cannot be verified yet and apt would silently fall back to an
# empty package index (which is what broke the first build).
ARG APT_MIRROR=http://mirrors.tuna.tsinghua.edu.cn/ubuntu

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64

RUN sed -i "s|http://archive.ubuntu.com/ubuntu|${APT_MIRROR}|g; \
            s|http://security.ubuntu.com/ubuntu|${APT_MIRROR}|g" /etc/apt/sources.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        openjdk-17-jre-headless \
        python3 \
        python3-venv \
        ca-certificates \
        curl \
        procps \
        netcat-openbsd \
        less \
        tini \
    && rm -rf /var/lib/apt/lists/* \
    && java -version 2>&1 | head -n 2 \
    && python3 --version

LABEL org.opencontainers.image.title="sctp-base-jre17" \
      org.opencontainers.image.description="Ubuntu 22.04 + OpenJDK 17 + Python 3.10 base for the Smart City Traffic Data Platform"
