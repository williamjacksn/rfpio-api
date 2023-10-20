FROM python:3.12.0-alpine3.18

RUN /sbin/apk add --no-cache libpq
RUN /usr/sbin/adduser -g python -D python

USER python
RUN /usr/local/bin/python -m venv /home/python/venv

COPY --chown=python:python requirements.txt /home/python/rfpio-api/requirements.txt
RUN /home/python/venv/bin/pip install --no-cache-dir --requirement /home/python/rfpio-api/requirements.txt

COPY --chown=python:python common.py /home/python/rfpio-api/common.py
COPY --chown=python:python get-answers.py /home/python/rfpio-api/get-answers.py
COPY --chown=python:python get-profiles.py /home/python/rfpio-api/get-profiles.py
COPY --chown=python:python get-projects.py /home/python/rfpio-api/get-projects.py

ENV PATH="/home/python/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE="1" \
    PYTHONUNBUFFERED="1" \
    TZ="Etc/UTC"

ENTRYPOINT ["/home/python/venv/bin/python"]
CMD ["/home/python/rfpio-api/get-projects.py"]

LABEL org.opencontainers.image.authors="William Jackson <wjackson@informatica.com>" \
      org.opencontainers.image.source="https://bitb.informatica.com/projects/TS/repos/rfpio-api"
