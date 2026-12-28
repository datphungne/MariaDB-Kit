# A MariaDB "server" the learner can log into: sshd + mariadbctl around the official image.
FROM mariadb:12.3

RUN apt-get update && apt-get install -y --no-install-recommends openssh-server vim-tiny less procps \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /run/sshd \
    && ssh-keygen -A \
    && printf 'PermitRootLogin yes\nPasswordAuthentication yes\n' > /etc/ssh/sshd_config.d/lab.conf \
    && ln -sf /usr/bin/vim.tiny /usr/local/bin/vim

COPY supervisor.sh /usr/local/bin/lab-supervisor
COPY mariadbctl /usr/local/bin/mariadbctl
RUN sed -i 's/\r$//' /usr/local/bin/lab-supervisor /usr/local/bin/mariadbctl \
    && chmod +x /usr/local/bin/lab-supervisor /usr/local/bin/mariadbctl

ENTRYPOINT ["/usr/local/bin/lab-supervisor"]
CMD []
