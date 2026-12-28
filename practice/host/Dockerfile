# PC1, PC2 and SRV in the practice topology.
FROM debian:13-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends freeradius iproute2 iputils-ping openssh-client \
      procps python3 snmp sshpass tcpdump traceroute \
 && rm -rf /var/lib/apt/lists/*
COPY services.py /usr/local/bin/services.py
CMD ["sleep", "infinity"]
