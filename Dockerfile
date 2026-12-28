FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
      bash bash-completion ca-certificates curl mariadb-client openssh-client sshpass vim-tiny less procps \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY web/server/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY . .
RUN find . \( -name '*.sh' -o -name '*.bashrc' \) -exec sed -i 's/\r$//' {} + \
    && mkdir -p /workspace/answers \
    && cp web/terminal.bashrc /opt/mariadb-terminal.bashrc \
    && ln -sf /usr/bin/vim.tiny /usr/local/bin/vim

ENV PYTHONUNBUFFERED=1
EXPOSE 8766
CMD ["python", "-m", "uvicorn", "--app-dir", "web/server", "app:app", "--host", "0.0.0.0", "--port", "8766", "--no-access-log"]
