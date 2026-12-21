#!/usr/bin/env bash
# Render a KRaft server.properties from the environment, format storage once,
# then start the broker in the foreground. Mirrors the configuration surface
# used by the official apache/kafka image so compose.yaml stays portable.
set -euo pipefail

: "${KAFKA_NODE_ID:=1}"
: "${KAFKA_PROCESS_ROLES:=broker,controller}"
: "${KAFKA_LISTENERS:=PLAINTEXT://:9092,CONTROLLER://:9093}"
: "${KAFKA_ADVERTISED_LISTENERS:=PLAINTEXT://localhost:9092}"
: "${KAFKA_LISTENER_SECURITY_PROTOCOL_MAP:=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT}"
: "${KAFKA_CONTROLLER_LISTENER_NAMES:=CONTROLLER}"
: "${KAFKA_CONTROLLER_QUORUM_VOTERS:=1@localhost:9093}"
: "${KAFKA_INTER_BROKER_LISTENER_NAME:=PLAINTEXT}"
: "${KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR:=1}"
: "${KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR:=1}"
: "${KAFKA_TRANSACTION_STATE_LOG_MIN_ISR:=1}"
: "${KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS:=0}"
: "${KAFKA_NUM_PARTITIONS:=3}"
: "${KAFKA_AUTO_CREATE_TOPICS_ENABLE:=false}"
: "${KAFKA_LOG_DIRS:=/var/lib/kafka/data}"
: "${CLUSTER_ID:=MkU3OEVBNTcwNTJENDM2Qk}"

CONF=/opt/kafka/config/generated/server.properties
mkdir -p "$(dirname "$CONF")" "$KAFKA_LOG_DIRS"

cat > "$CONF" <<EOF
process.roles=${KAFKA_PROCESS_ROLES}
node.id=${KAFKA_NODE_ID}
controller.quorum.voters=${KAFKA_CONTROLLER_QUORUM_VOTERS}
listeners=${KAFKA_LISTENERS}
advertised.listeners=${KAFKA_ADVERTISED_LISTENERS}
listener.security.protocol.map=${KAFKA_LISTENER_SECURITY_PROTOCOL_MAP}
controller.listener.names=${KAFKA_CONTROLLER_LISTENER_NAMES}
inter.broker.listener.name=${KAFKA_INTER_BROKER_LISTENER_NAME}
log.dirs=${KAFKA_LOG_DIRS}
num.partitions=${KAFKA_NUM_PARTITIONS}
num.network.threads=2
num.io.threads=4
socket.send.buffer.bytes=102400
socket.receive.buffer.bytes=102400
socket.request.max.bytes=104857600
offsets.topic.replication.factor=${KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR}
transaction.state.log.replication.factor=${KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR}
transaction.state.log.min.isr=${KAFKA_TRANSACTION_STATE_LOG_MIN_ISR}
group.initial.rebalance.delay.ms=${KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS}
auto.create.topics.enable=${KAFKA_AUTO_CREATE_TOPICS_ENABLE}
log.retention.hours=168
EOF

echo "Rendered Kafka configuration:"
cat "$CONF"

if [[ ! -f "${KAFKA_LOG_DIRS}/meta.properties" ]]; then
  echo "Formatting KRaft storage in ${KAFKA_LOG_DIRS} with cluster id ${CLUSTER_ID}"
  # This deployment uses static quorum voters, so the plain format is correct;
  # --standalone is only a fallback when no voter list is configured.
  if ! /opt/kafka/bin/kafka-storage.sh format -t "${CLUSTER_ID}" -c "$CONF"; then
    /opt/kafka/bin/kafka-storage.sh format --standalone -t "${CLUSTER_ID}" -c "$CONF"
  fi
else
  echo "Existing KRaft metadata found in ${KAFKA_LOG_DIRS}"
fi

exec /opt/kafka/bin/kafka-server-start.sh "$CONF"
