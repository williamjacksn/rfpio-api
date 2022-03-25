FROM python:3.10.4-alpine3.15

RUN /sbin/apk add --no-cache libpq
RUN /usr/sbin/adduser -g python -D python

USER python
RUN /usr/local/bin/python -m venv /home/python/venv

COPY --chown=python:python requirements.txt /home/python/rfpio-api/requirements.txt
RUN /home/python/venv/bin/pip install --no-cache-dir --requirement /home/python/rfpio-api/requirements.txt

COPY --chown=python:python get-projects.py /home/python/rfpio-api/get-projects.py
COPY --chown=python:python get-answers.py /home/python/rfpio-api/get-answers.py

ENV APP_VERSION="2022.2" \
    PATH="/home/python/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE="1" \
    PYTHONUNBUFFERED="1" \
    TZ="Etc/UTC"

ENTRYPOINT ["/home/python/venv/bin/python"]
CMD ["/home/python/rfpio-api/get-projects.py"]

LABEL org.opencontainers.image.authors="William Jackson <wjackson@informatica.com>" \
      org.opencontainers.image.source="https://github.com/informatica-na-presales-ops/rfpio-api" \
      org.opencontainers.image.version="${APP_VERSION}"
