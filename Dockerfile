FROM python:3.12-slim
WORKDIR /app
RUN pip install --retries 10 --timeout 180 --no-cache-dir "setuptools>=77" "httpx>=0.27,<1"
COPY --from=crawler-core /pyproject.toml /crawler-core/pyproject.toml
COPY --from=crawler-core /LICENSE /crawler-core/LICENSE
COPY --from=crawler-core /truehero_crawler/ /crawler-core/truehero_crawler/
COPY pyproject.toml LICENSE ./
COPY crawler_danbooru/ ./crawler_danbooru/
RUN pip install --no-build-isolation --no-deps --no-cache-dir /crawler-core .
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "-m", "crawler_danbooru"]
CMD ["run", "--daemon"]
