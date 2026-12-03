FROM python:3.13-slim

# ping and time zone data are not included in the slim image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends iputils-ping tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY netpulse ./netpulse
RUN pip install --no-cache-dir ".[dashboard]"

# Run as a normal user, not root.
RUN useradd --create-home netpulse && mkdir -p logs reports data && chown netpulse logs reports data
USER netpulse

ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["netpulse"]
CMD ["--inventory", "inventory.yaml", "--alert", "--interval", "300"]
