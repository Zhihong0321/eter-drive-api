FROM rclone/rclone:latest

# Railway runs containers as non-root and with an ephemeral filesystem.
# /data is where the Railway Volume must be mounted. Never rely on $HOME.
USER root

RUN mkdir -p /data && chmod 777 /data

COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

# Persistent config lives on the volume, not in the image.
ENV RCLONE_CONFIG=/data/rclone.conf

EXPOSE 9000

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
