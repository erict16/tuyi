FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml LICENSE ./
COPY docs/pypi.md docs/
COPY backend/ backend/
COPY tuyi/ tuyi/
COPY glossaries/ glossaries/
COPY fonts/ fonts/
COPY skills/tuyi/SKILL.md skills/tuyi/
RUN python -m pip wheel --wheel-dir /wheels .

FROM python:3.12-slim
ENV TUYI_OFFLINE=1 TUYI_GLOSSARY_DIR=/data/glossaries PYTHONUNBUFFERED=1
RUN --mount=type=bind,from=build,source=/wheels,target=/wheels python -m pip install --no-index --find-links /wheels tuyi
# DXF needs no ODA. For DWG mount a separately installed Linux ODA tree read-only
# at /opt/oda, set CAD_ODA_EXEC, and add its Qt dependencies, xvfb and xauth
# to your private runtime image. Never redistribute the converter with Tuyi.
RUN useradd --create-home tuyi && mkdir -p /data/glossaries
USER tuyi
VOLUME ["/data/glossaries"]
EXPOSE 8765
CMD ["tuyi", "serve", "--host", "0.0.0.0", "--port", "8765"]
