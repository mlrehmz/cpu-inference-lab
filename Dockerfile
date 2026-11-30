ARG BASE_IMAGE=ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b
FROM ${BASE_IMAGE} AS fetch
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl && rm -rf /var/lib/apt/lists/*
WORKDIR /tmp
RUN curl --fail --silent --show-error --location --retry 2 -o runtime.tar.gz https://github.com/ggml-org/llama.cpp/releases/download/b12774/llama-b12774-bin-ubuntu-x64.tar.gz \
    && echo 'ab5837cca2317cfb7ecb5f85b550934e7355cd9df74cdde6e106581457034dbb  runtime.tar.gz' | sha256sum -c - \
    && tar -xzf runtime.tar.gz \
    && cd llama-b12774 \
    && mkdir /runtime \
    && cp -L llama-cli LICENSE libllama-cli-impl.so libllama-server-impl.so libllama-common.so.1 libllama.so.1 libmtmd.so.1 libggml.so.1 libggml-base.so.1 libggml-cpu-haswell.so /runtime/
FROM ${BASE_IMAGE}
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl libgomp1 libstdc++6 libssl3t64 zlib1g util-linux \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -o 10001 -g 10001 /models \
    && install -o 10001 -g 10001 -m 0600 /dev/null /models/.lfm.lock
COPY --from=fetch /runtime/ /opt/llama/
COPY --chmod=755 docker/lfm-container /usr/local/bin/lfm
COPY LICENSE /usr/share/doc/cpu-inference-lab/LICENSE
ENV LD_LIBRARY_PATH=/opt/llama HOME=/tmp
USER 10001:10001
VOLUME ["/models"]
ENTRYPOINT ["/usr/local/bin/lfm"]
