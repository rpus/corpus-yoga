# syntax=docker/dockerfile:1
# The sandbox a claude.ai chat's calls are rerun in. Each line holds what the records show of the
# sandbox the calls ran in - rsc/sandbox/README.md gives the evidence and how a line may change.
# A change here changes the image's tag (sandbox.tag hashes this folder), so every room rebuilds.

# The library every command the rerun runs preloads, so that each folder lists in the order of its
# names on every room's disk (sorted_listing.c), built in a stage of its own so that the image holds
# no compiler. python3 and the records' working directory: the dev gate reruns a planted chat in
# this stage alone (check_sandbox_lists_by_name).
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09 AS listing
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends gcc libc6-dev python3 \
 && rm -rf /var/lib/apt/lists/*
COPY sorted_listing.c /usr/local/src/sorted_listing.c
RUN gcc -shared -fPIC -O2 -o /usr/local/lib/sorted_listing.so /usr/local/src/sorted_listing.c -ldl -lpthread
# The library that gives a file's time as the chat's (file_time.c).
COPY file_time.c /usr/local/src/file_time.c
RUN gcc -shared -fPIC -O2 -o /usr/local/lib/file_time.so /usr/local/src/file_time.c -ldl
WORKDIR /home/claude

# Ubuntu 24.04: the records' TeX Live 2023/Debian, python 3.12 and paths are its. The digest, not
# the tag, so a rebuild cannot take a newer base.
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09

# No prompt can be answered during a build; pip as root is what the sandbox did.
ENV DEBIAN_FRONTEND=noninteractive PIP_ROOT_USER_ACTION=ignore

# Only the programs the records' commands run, and faketime - the rerun's clock, below.
# python-is-python3: the records run `python`.
# texlive-* from the archive: pdfTeX 1.40.25, the version the records' PDFs name - TeX Live from
# elsewhere is another TeX and other bytes. No locales package and no LANG: the records' npm prints
# its tree in ASCII, as it does without a UTF-8 locale. No mermaid and no LibreOffice: no handed
# file is made by either.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3 python3-pip python-is-python3 nodejs npm jq zip unzip poppler-utils curl ca-certificates faketime \
      texlive-latex-base texlive-latex-recommended texlive-latex-extra texlive-fonts-recommended \
 && rm -rf /var/lib/apt/lists/*

# Under /usr/local/lib/python3.12, where the records' tracebacks place them; defusedxml and lxml
# are what the docx skill's scripts import. Pinned so a rebuild installs the same versions.
RUN pip3 install --break-system-packages --no-cache-dir \
      reportlab==5.1.3 numpy==2.5.5 openpyxl==3.1.5 sympy==1.14.0 jsonschema==4.26.0 defusedxml==0.7.1 lxml==6.2.1

# The skills the records' calls use, as rsc/reference/skills holds them at their pins - the
# context corpus-yoga sandbox build stages holds each skill's files and nothing of the project's.
COPY --from=skills . /mnt/skills/public/

COPY --from=listing /usr/local/lib/sorted_listing.so /usr/local/lib/sorted_listing.so

# The records' paths: the working directory, and the uploads and outputs directories.
RUN mkdir -p /home/claude /mnt/user-data/uploads /mnt/user-data/outputs
WORKDIR /home/claude

# npm's global prefix under the home directory, where the records' npm installs; the rerun's tree
# leaves it out (sandbox.json's unwatched).
ENV HOME=/home/claude NPM_CONFIG_PREFIX=/home/claude/.npm-global NODE_PATH=/home/claude/.npm-global/lib/node_modules PATH=/home/claude/.npm-global/bin:$PATH

# docx 9.5.3, the version the records' `npm ls` names.
RUN npm install -g docx@9.5.3

# A rerun has no network: npm answers from its cache at once, rather than retrying past the
# rerun's time limit before failing.
ENV NPM_CONFIG_OFFLINE=true

# Last, so that a room which holds the layers above keeps them, and the packages in them.
COPY --from=listing /usr/local/lib/file_time.so /usr/local/lib/file_time.so
