FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.12.0 torchvision==0.27.0
COPY requirements*.txt constraints-docker.txt ./
RUN pip install --no-cache-dir -c constraints-docker.txt -r requirements-telegram.txt sentencepiece && pip check
RUN useradd -m -u 10001 demo && mkdir data .models && chown demo data .models
COPY --chown=demo config/corpus.md100.json config/
COPY --chown=demo examples/manuel_md100_activite.pdf examples/
COPY --chown=demo scripts scripts
COPY --chown=demo maintidoc maintidoc
COPY --chown=demo prompts prompts
COPY --chown=demo ui ui
COPY --chown=demo evaluation/resultats/ evaluation/resultats/
USER demo
