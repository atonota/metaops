# Queue worker image for b3d. The agent programs come from the ProPR agent image.
# ProPR's login files are not in that image and are never mounted here.
ARG AJAN_IMAJI
FROM ${AJAN_IMAJI}
USER root
RUN groupadd -g 10011 isci && useradd -u 10011 -g 10011 -d /ev -s /bin/bash -M isci \
 && install -m 0755 /home/node/.local/bin/agy /usr/local/bin/agy \
 && ln -s /usr/bin/gh /usr/local/bin/gh \
 && uv venv --python /usr/bin/python3 /opt/venv \
 && uv pip install --python /opt/venv/bin/python temporalio==1.38.0 \
 && npx --yes playwright@1.65.1 install-deps chromium webkit \
 && rm -rf /var/lib/apt/lists/* /root/.npm /root/.cache
COPY isci/ /opt/isci/isci/
COPY uzak-isci/ /opt/isci/uzak-isci/
RUN chmod 0755 /opt/isci/uzak-isci/*.sh /opt/isci/uzak-isci/guard.py \
 && mkdir -p /opt/yazar-koruma/hooks && ln -s /opt/isci/uzak-isci/guard.py /opt/yazar-koruma/guard.py \
 && for k in applypatch-msg commit-msg post-applypatch post-checkout post-commit post-index-change post-merge post-rewrite pre-applypatch pre-auto-gc pre-commit pre-merge-commit pre-push pre-rebase prepare-commit-msg reference-transaction sendemail-validate; do ln -s ../guard.py /opt/yazar-koruma/hooks/$k; done
ENV HOME=/ev PATH=/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin NODE_OPTIONS=--max-old-space-size=4096
USER 10011:10011
WORKDIR /ev
ENTRYPOINT ["/usr/bin/tini", "--", "/opt/isci/uzak-isci/basla.sh"]
CMD ["isci"]
