FROM python:3.12-slim

RUN useradd --create-home --shell /usr/sbin/nologin appuser
WORKDIR /app

COPY --chown=appuser:appuser pyproject.toml ./
COPY --chown=appuser:appuser fixgw ./fixgw
COPY --chown=appuser:appuser examples ./examples

RUN pip install --no-cache-dir -e . \
    && mkdir -p /app/run \
    && chown -R appuser:appuser /app
    
USER appuser
EXPOSE 9876

CMD ["python", "-m", "fixgw.server"]