---
title: "Installing MLflow"
slug: deploy-mlflow
post: deploy-mlflow
locale: en
lead: "MLflow 3.16 on your own server, production-ready: PostgreSQL for metadata, S3 for artifacts, authentication, HTTPS — and the protection that silently breaks the UI behind a proxy."
seo_title: "Installing MLflow on a server with Docker — guide 2026"
seo_description: "How to deploy MLflow 3.16 on your own server: Docker Compose, PostgreSQL, S3 artifacts, authentication, HTTPS and backups."
seo_keywords: "mlflow, install mlflow, mlflow docker, mlflow tracking server, mlflow postgresql, mlflow s3, deploy mlflow"
og_title: "MLflow on your own server: from a bare machine to recorded experiments"
og_description: "A complete guide to installing MLflow 3.16: storage, authentication, reverse proxy, troubleshooting and backups."
updated: 2026-10-08
---

MLflow keeps track of machine learning experiments: which parameters you tried, what the metrics came out as, where a given model came from. Without it that lives in notebooks and in your head, and a month later nobody remembers how `model_final_v3_new.pkl` differed from `model_final_v3.pkl`.

You can use MLflow locally, writing everything into a folder next to your notebook. But the moment the results are needed by a team, you need a server: shared metadata storage, shared artifact storage and a login.

This guide was verified in September 2026 against MLflow 3.16.0.

## What changed in version 3

If you have read guides from the MLflow 2 era, four things will surprise you.

**The UI now leads with GenAI.** Opening an experiment lands you not in a table of runs but in a section with traces, prompts and a playground. Classic experiment tracking has not gone anywhere, but it lives under the **Model training** toggle in the top-left corner. That is not a bug and not a misconfiguration — this is what MLflow looks like now.

**There is new cross-origin protection, and it breaks installations behind a reverse proxy.** By default the server accepts requests only from localhost. Put it behind Nginx on your own domain and the UI returns `Request error / INTERNAL_ERROR` while the REST API keeps working as if nothing were wrong. The explanation and the cure are in the HTTPS step; this is the main trap of this installation.

**Authentication exists, but you have to turn it on and install extra packages.** The `--app-name basic-auth` flag simply will not start the server without them.

**The official image is incomplete.** `ghcr.io/mlflow/mlflow` contains neither a PostgreSQL driver, nor an S3 client, nor the authentication package. A working installation needs your own image — three lines, but they are required.

## What we are going to do

We will take a clean server and bring it to the point where MLflow opens at an address like `https://mlflow.example.com` behind a password and a valid certificate, metadata lives in PostgreSQL, artifacts go to S3, and from a notebook on your own machine you write experiments there in one line.

The installation takes about an hour and a half.

## What you will need

- **A server** running Ubuntu 24.04 LTS or 26.04 LTS, from 2 cores and 4 GB of RAM, 40 GB of disk or more. MLflow is undemanding: the heavy part is not the server but the artifact storage, and that lives elsewhere.
- **A domain name** and access to its DNS.
- **S3-compatible storage** — cloud or your own. You will need the endpoint, a key, a secret and a bucket name.
- **A computer with a terminal** and about an hour and a half.

## How it all fits together

```text
   Your laptop                        Browser
   mlflow.log_metric(...)                │
        │                                │
        └────────────┬───────────────────┘
                     │  https://mlflow.example.com
     ┌───────────────┴──────────────────────────────┐
     │  Server (Ubuntu)                             │
     │                                              │
     │   Nginx  :80 → :443   HTTPS certificate      │
     │      │                                       │
     │      ▼  127.0.0.1:5000                       │
     │   MLflow tracking server ──► PostgreSQL      │
     │      │                       (metadata)      │
     │      │  internal Docker network              │
     └──────┼───────────────────────────────────────┘
            │
            ▼  artifacts are proxied by the server
        S3 storage (models, plots, files)
```

What each piece is:

- **The tracking server** is MLflow itself: the UI, the API and the endpoint your notebooks write to.
- **PostgreSQL** holds the metadata: experiments, runs, parameters, metrics. A database rather than files, because on file storage MLflow can neither filter nor sort by metrics — which is the whole reason people install it.
- **S3** holds the artifacts: saved models, plots, reports. Everything that does not fit in a table row.
- **Artifact proxying** means the server uploads and serves artifacts itself, so only it needs the storage keys — not everyone who writes experiments. This detail matters: without it the storage keys spread across the whole team's laptops.
- **Nginx** is the only part reachable from the internet.
## Step 1. Prepare the server

If your server is already set up properly — a non-root user, key login, a firewall — skip to step 2.

**On your computer**, connect to the server:

```bash
ssh root@SERVER_IP
```

**On the server**, update the system and create a working user:

```bash
apt update && apt upgrade -y
adduser deploy
usermod -aG sudo deploy
```

Copy your key. **On your computer:**

```bash
ssh-copy-id deploy@SERVER_IP
ssh deploy@SERVER_IP
```

Once key login works, **on the server** disable password login:

```bash
sudo tee /etc/ssh/sshd_config.d/01-hardening.conf > /dev/null <<'EOF'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
EOF
sudo sshd -t && sudo systemctl restart ssh
sudo sshd -T | grep -E '^(permitrootlogin|passwordauthentication)'
```

Expected result: two lines saying `no`.

> **Why the file name starts with `01-`.** Files in `/etc/ssh/sshd_config.d/` are read in alphabetical order and the **first** value found wins, not the last. Most providers already ship a `50-cloud-init.conf` containing `PasswordAuthentication yes`. A file named `99-...` would be read after it and would have no effect — password login would stay open while everything looked right.

Close the perimeter and protect SSH from brute force:

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable

sudo apt install -y fail2ban unattended-upgrades
sudo systemctl enable --now fail2ban
sudo dpkg-reconfigure -plow unattended-upgrades
```

Finally, create an **A record** for your domain pointing at the server's IP and wait for it to propagate:

```bash
nslookup mlflow.example.com
```

Without a working record no certificate will be issued: Let's Encrypt verifies ownership by connecting to the domain.

## Step 2. Build the image

The official MLflow image is incomplete for a working installation: it has no PostgreSQL driver, no S3 client and no authentication package. You can check that right now:

```bash
docker run --rm ghcr.io/mlflow/mlflow:v3.16.0 python -c \
  "import importlib.util as u; print([m for m in ('psycopg2','boto3') if not u.find_spec(m)])"
```

Expected result: `['psycopg2', 'boto3']` — both are missing.

So the first thing we do is build our own image. **On the server:**

```bash
mkdir -p ~/mlflow && cd ~/mlflow

cat > Dockerfile <<'EOF'
FROM ghcr.io/mlflow/mlflow:v3.16.0

# mlflow[auth] — otherwise `--app-name basic-auth` will not start: the server
# needs Flask-WTF for cross-site request forgery protection.
# psycopg2 is the PostgreSQL driver, boto3 the S3 client. None of the three
# is present in the official image.
RUN pip install --no-cache-dir "mlflow[auth]==3.16.0" psycopg2-binary boto3
EOF
```

The version is pinned in both the image and the package: if they diverge, behaviour becomes unpredictable.

## Step 3. Create the secrets file

**On the server, in `~/mlflow`**, with your domain and storage details:

```bash
DOMAIN=mlflow.example.com

cat > .env <<EOF
MLFLOW_DOMAIN=${DOMAIN}

POSTGRES_PASSWORD=$(openssl rand -hex 24)

# Form-signing key. Required by basic-auth, and it must be identical if there
# is ever more than one server.
MLFLOW_FLASK_SERVER_SECRET_KEY=$(openssl rand -hex 32)

# Access to artifact storage. Only the server knows these keys.
AWS_ACCESS_KEY_ID=PUT_YOUR_STORAGE_KEY_HERE
AWS_SECRET_ACCESS_KEY=PUT_YOUR_STORAGE_SECRET_HERE
MLFLOW_S3_ENDPOINT_URL=https://s3.example.com
MLFLOW_ARTIFACTS_BUCKET=s3://mlflow-artifacts
EOF

chmod 600 .env
```

Replace the last four values with your own storage details. With a cloud provider the endpoint and keys come from its console; for Amazon S3 remove the `MLFLOW_S3_ENDPOINT_URL` line entirely — it is only for compatible storage.

| Variable | What it does |
|---|---|
| `POSTGRES_PASSWORD` | Password for the metadata database. |
| `MLFLOW_FLASK_SERVER_SECRET_KEY` | Signs forms; without it authentication will not start. |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | Access to artifact storage. The names are exactly these: MLflow talks to S3 through boto3, which reads the standard variables. |
| `MLFLOW_S3_ENDPOINT_URL` | The storage endpoint, if it is not Amazon. |
| `MLFLOW_ARTIFACTS_BUCKET` | Where artifacts go. |

**Save the file to a password manager.** Without the storage keys a restored database knows about artifacts but cannot serve them.

## Step 4. Describe the containers

```bash
nano compose.yaml
```

```yaml
name: mlflow

services:
  postgres:
    image: postgres:17-alpine
    restart: unless-stopped
    environment:
      POSTGRES_USER: mlflow
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: mlflow
    volumes:
      - postgres-data:/var/lib/postgresql/data
    deploy:
      resources:
        limits:
          memory: 1g
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U mlflow"]
      interval: 10s
      timeout: 5s
      retries: 10

  mlflow:
    build: .
    image: mlflow-local:3.16.0
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
    environment:
      MLFLOW_FLASK_SERVER_SECRET_KEY: ${MLFLOW_FLASK_SERVER_SECRET_KEY}
      AWS_ACCESS_KEY_ID: ${AWS_ACCESS_KEY_ID}
      AWS_SECRET_ACCESS_KEY: ${AWS_SECRET_ACCESS_KEY}
      MLFLOW_S3_ENDPOINT_URL: ${MLFLOW_S3_ENDPOINT_URL}
      # Without these two lines the UI does not work behind a reverse proxy.
      # Details in the next step.
      MLFLOW_SERVER_ALLOWED_HOSTS: ${MLFLOW_DOMAIN}
      MLFLOW_SERVER_CORS_ALLOWED_ORIGINS: https://${MLFLOW_DOMAIN}
    command: >
      mlflow server
      --host 0.0.0.0 --port 5000
      --app-name basic-auth
      --backend-store-uri postgresql+psycopg2://mlflow:${POSTGRES_PASSWORD}@postgres/mlflow
      --serve-artifacts
      --artifacts-destination ${MLFLOW_ARTIFACTS_BUCKET}
    ports:
      - "127.0.0.1:5000:5000"
    deploy:
      resources:
        limits:
          memory: 2g

volumes:
  postgres-data:
```

Let us go through the flags — each solves its own problem.

**`--backend-store-uri`** sends metadata to PostgreSQL. Without a database MLflow writes to files, and then neither searching by metrics, nor sorting, nor comparing runs works — that is, exactly what people install it for.

**`--serve-artifacts` together with `--artifacts-destination`** turns on proxying: the client sends an artifact to the server, and the server puts it into S3 itself. The alternative is handing storage keys to everyone who writes experiments; proxying removes that need.

**`--app-name basic-auth`** turns on password login. Without it MLflow is open to anyone who can reach the port.

**The port on `127.0.0.1`** — Nginx will expose it.

Check the file:

```bash
docker compose config -q
```

## Step 5. Install Nginx, turn on HTTPS and get past the main trap

First start the server:

```bash
docker compose up -d --build
docker compose logs --tail=20 mlflow
```

Then install Nginx:

```bash
sudo apt install -y nginx
sudo nano /etc/nginx/sites-available/mlflow
```

Paste, replacing the domain:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name mlflow.example.com;

    location / {
        proxy_pass http://127.0.0.1:5000;

        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # A model can weigh gigabytes, and both upload and download go through
        # the server, so we lift the body size cap and raise the timeout.
        client_max_body_size 0;
        proxy_read_timeout 600s;
    }
}
```

Enable the site and issue the certificate:

```bash
sudo ln -s /etc/nginx/sites-available/mlflow /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx

sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d mlflow.example.com --agree-tos -m YOUR_EMAIL --redirect --no-eff-email
```

Renewal needs no setup — the package brings a systemd timer:

```bash
systemctl list-timers certbot.timer
sudo certbot renew --dry-run
```

### The trap that makes the UI look broken while the API works

This is worth reading before you run into the symptom.

MLflow 3 checks the `Host` and `Origin` headers and by default accepts requests **only from localhost**. A server behind a reverse proxy answers on a domain — and the protection starts cutting the requests the UI makes to itself.

It looks deceptive: the page opens, the sections are there, and instead of the runs table you get **Request error / INTERNAL_ERROR**. Meanwhile `curl` against the API answers fine, and it feels as though the browser or the UI build is broken.

The server log shows the real reason:

```text
WARNING mlflow.server.fastapi_security: Blocked cross-origin request from https://mlflow.example.com
INFO: "POST /ajax-api/2.0/mlflow/runs/search HTTP/1.1" 403 Forbidden
```

The cure is the two variables we already put into `compose.yaml`:

```yaml
MLFLOW_SERVER_ALLOWED_HOSTS: ${MLFLOW_DOMAIN}
MLFLOW_SERVER_CORS_ALLOWED_ORIGINS: https://${MLFLOW_DOMAIN}
```

The first allows the domain in the `Host` header, the second the same domain as a request origin. Both accept comma-separated lists if you have several domains.

> **Do not turn the protection off wholesale.** MLflow has a `MLFLOW_SERVER_DISABLE_SECURITY_MIDDLEWARE` variable, and the internet already advises to "just disable it". That switch removes the `Host` check as well — opening the door to host header spoofing — along with the cross-origin protection. Listing your own domain is one line of work, and it configures the protection rather than removing it.

Check the result:

```bash
docker compose up -d
curl -I https://mlflow.example.com
```

## Step 6. First login and password change

Open `https://mlflow.example.com`. The browser will ask for a login and password — MLflow uses plain HTTP authentication, so the prompt is a native browser dialog rather than a page.

The default credentials are **`admin` / `password1234`**. They are the same in every MLflow installation in the world, so change the password immediately:

```bash
curl -X PATCH https://mlflow.example.com/api/2.0/mlflow/users/update-password \
  -u admin:password1234 \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "PUT_A_LONG_NEW_PASSWORD_HERE"}'
```

Expected result: an empty response with status 200. After that the old password stops working.

You can add a colleague the same way:

```bash
curl -X POST https://mlflow.example.com/api/2.0/mlflow/users/create \
  -u admin:YOUR_NEW_PASSWORD \
  -H "Content-Type: application/json" \
  -d '{"username": "analyst", "password": "THEIR_PASSWORD"}'
```

## Step 7. Verify with a real experiment

The UI opening proves nothing yet: there is nothing in it. Let us record a real run.

**On your computer:**

```bash
python3 -m venv ~/mlflow-env
source ~/mlflow-env/bin/activate
pip install mlflow
```

Create a file `healthcheck.py`:

```python
import mlflow

mlflow.set_tracking_uri("https://mlflow.example.com")
mlflow.set_experiment("healthcheck")

with mlflow.start_run(run_name="first-run"):
    mlflow.log_param("model", "gradient_boosting")
    mlflow.log_param("max_depth", 5)
    mlflow.log_metric("roc_auc", 0.8206)
    with open("report.txt", "w") as f:
        f.write("This is an artifact\n")
    mlflow.log_artifact("report.txt")

print("recorded")
```

Run it, passing the credentials through the environment:

```bash
export MLFLOW_TRACKING_USERNAME=admin
export MLFLOW_TRACKING_PASSWORD=YOUR_NEW_PASSWORD
python healthcheck.py
```

Expected result: the line `recorded` and a link to the run.

Open the UI and switch to **Model training** — the toggle in the top-left corner. The run appears in the `healthcheck` experiment:

![The runs table in MLflow](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/af4nLaeJkRDzEKTJuexI2A.webp)

*The runs table. Note the GenAI / Model training toggle in the top left: in MLflow 3 the UI opens in GenAI mode, and classic experiment tracking lives under the second tab.*

Clicking a run opens its parameters, metrics and artifacts:

![A run page in MLflow](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/8Af5UNF6bR7n3B0emaYRLg.webp)

*A run page: parameters, metrics and attached files. If the artifact opens, artifact proxying to S3 works and your laptop does not need the storage keys.*

Success means the whole chain works: the client authenticated, the metadata landed in PostgreSQL, and the artifact travelled to S3 through the server.

## What to do when it does not work

### The UI opens but shows "Request error / INTERNAL_ERROR" instead of runs

That is the cross-origin protection. Confirm it directly:

```bash
docker compose logs --tail=50 mlflow | grep -i "blocked cross-origin"
```

If such lines are there, check that `MLFLOW_SERVER_ALLOWED_HOSTS` and `MLFLOW_SERVER_CORS_ALLOWED_ORIGINS` are set in `compose.yaml` and that the domain in them matches the one you open the site with, including the `https://` scheme in the second. After fixing:

```bash
docker compose up -d
```

### The server will not start, with a Flask-WTF error in the log

```text
ImportError: The MLflow basic auth app requires the Flask-WTF package
```

The official image is being used instead of your own. Check that the `mlflow` service in `compose.yaml` has `build: .` and that a `Dockerfile` with `mlflow[auth]` sits next to it, then rebuild:

```bash
docker compose build --no-cache mlflow && docker compose up -d
```

### The server will not start, with a psycopg2 error

The same cause: the official image, which has no PostgreSQL driver. The same cure — rebuild your own image.

### The run is recorded but the artifact will not upload

Check access to the storage from inside the container:

```bash
docker compose exec mlflow python -c "
import boto3, os
s3 = boto3.client('s3', endpoint_url=os.getenv('MLFLOW_S3_ENDPOINT_URL'))
print([b['Name'] for b in s3.list_buckets()['Buckets']])
"
```

An empty list or an access error means wrong keys or a wrong endpoint. A list of buckets that does not include yours means the bucket has not been created: MLflow does not create it.

### The client cannot connect: 401

The credentials were not passed. They come from the environment:

```bash
export MLFLOW_TRACKING_USERNAME=admin
export MLFLOW_TRACKING_PASSWORD=your_password
```

If the password is right and 401 persists, check that you are using `https://` rather than `http://`: the authentication header is lost across the redirect.

### Uploading a large model breaks off

Artifacts travel through Nginx, which limits the request body size by default. The configuration must contain `client_max_body_size 0;` and a raised `proxy_read_timeout`. After fixing:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

### Out of disk space

```bash
df -h
docker system df
```

MLflow's database grows slowly, but images pile up after rebuilds:

```bash
docker image prune -a
```

Artifacts live in S3 and take no space on the server — one of the reasons to keep them outside.

## Upgrading

**Take a backup first** — an upgrade changes the database schema.

Check the [release list](https://github.com/mlflow/mlflow/releases) for what changed. **On the server, in `~/mlflow`**, raise the version in two places at once — the `Dockerfile` and the image tag:

```bash
nano Dockerfile      # FROM ghcr.io/mlflow/mlflow:v3.17.0 and mlflow[auth]==3.17.0
nano compose.yaml    # image: mlflow-local:3.17.0
```

The version in the image and in the package must match, or you end up with two different MLflow installations inside one container.

Rebuild and start:

```bash
docker compose build mlflow
docker compose up -d
```

MLflow brings the database schema up to date itself on start. Check that the server came up and the data is there:

```bash
docker compose logs --tail=30 mlflow
curl -I https://mlflow.example.com
```

**To roll back**, put the previous versions back in both files and rebuild. But if the new version already changed the schema, only a restore from backup is dependable.

## Backups

A backup has three parts, and all three are required.

1. **The metadata database** — experiments, runs, metrics, users and their passwords.
2. **The `.env` file** — without the storage keys a restored server serves no artifacts at all.
3. **The artifact storage itself** — it lives outside, and your S3 provider looks after copying it, not you. Check whether versioning is enabled on the bucket.

### Taking a backup

**On the server, in `~/mlflow`:**

```bash
docker compose exec -T postgres pg_dump -U mlflow -Fc mlflow > mlflow-$(date +%F).dump
```

Check that the file is not empty:

```bash
ls -lh mlflow-*.dump
```

**Copy it off the server. On your computer:**

```bash
scp deploy@SERVER_IP:~/mlflow/mlflow-*.dump ~/backups/
scp deploy@SERVER_IP:~/mlflow/.env ~/backups/
```

### A daily backup

```bash
nano ~/mlflow/backup.sh
```

```bash
#!/bin/bash
set -euo pipefail

BACKUP_DIR="$HOME/mlflow-backups"
mkdir -p "$BACKUP_DIR"

cd "$HOME/mlflow"
docker compose exec -T postgres pg_dump -U mlflow -Fc mlflow \
  > "$BACKUP_DIR/mlflow-$(date +%F).dump"

find "$BACKUP_DIR" -name 'mlflow-*.dump' -mtime +14 -delete
```

```bash
chmod +x ~/mlflow/backup.sh
~/mlflow/backup.sh && ls -lh ~/mlflow-backups/
crontab -e
```

Add the line:

```text
30 3 * * * /home/deploy/mlflow/backup.sh >> /home/deploy/mlflow-backups/backup.log 2>&1
```

### Restoring

```bash
docker compose stop mlflow
docker compose exec -T postgres pg_restore -U mlflow -d mlflow --clean --if-exists < mlflow-2026-09-07.dump
docker compose up -d
```

If you are restoring onto a new server, put the saved `.env` next to it with the same storage keys — otherwise the database will know about artifacts the server cannot fetch.

## Running it in production

**What to watch.** MLflow's bottleneck is not load but connectivity: the server must see both the database and the storage.

```bash
docker compose ps
df -h /
sudo certbot certificates
curl -sk -o /dev/null -w "%{http_code}\n" -u admin:password https://mlflow.example.com/health
```

The `/health` endpoint answers without authentication and is suitable for an external uptime check — set one up.

**Check the storage separately.** An S3 outage does not take the server down: the UI keeps working, metadata keeps being written, and only artifacts silently stop being saved. The periodic `boto3` check from the troubleshooting section is worth putting on a schedule.

**Storage keys must not spread across the team.** That is why artifact proxying is on: only the server knows the keys. If someone asks for them "to go direct", that is a step back to the design where revoking one person's access means rotating keys for everyone.

**What this design gives you, and what it does not.** It gives you: shared experiment tracking with search by metrics, password login, HTTPS, artifacts in external storage, memory limits and tested backups. It does not give you high availability: there is one server, and its failure stops experiment recording. For a team that is usually acceptable — the computations continue, only the bookkeeping is lost — but if MLflow is wired into a training pipeline, move the database to a separate node with a replica.

## Verification checklist

- [ ] Server: non-root user, key login, password login disabled
- [ ] Firewall enabled; only 22, 80 and 443 open
- [ ] fail2ban and automatic security updates enabled
- [ ] Domain A record points at the server IP
- [ ] Own image built: mlflow[auth], psycopg2, boto3
- [ ] `.env` created, permissions 600, passwords random
- [ ] Storage keys saved in a password manager
- [ ] The artifact bucket exists
- [ ] `compose.yaml`: port on 127.0.0.1, memory limits set
- [ ] MLFLOW_SERVER_ALLOWED_HOSTS and CORS_ALLOWED_ORIGINS contain your domain
- [ ] Nginx: `client_max_body_size 0` and a raised `proxy_read_timeout`
- [ ] Certificate issued, `certbot renew --dry-run` succeeds
- [ ] The admin password was changed from password1234
- [ ] A test run was recorded; metric and artifact are visible in the UI
- [ ] The artifact opens from the UI (proxying works)
- [ ] Database backups are taken and `.env` is stored separately
- [ ] Bucket versioning was checked
- [ ] A restore from backup was tested
- [ ] An external uptime check is configured

## What we ended up with

MLflow 3.16 runs on the server behind a password and a certificate that renews itself. Metadata lives in PostgreSQL, so search and sorting by metrics work. Artifacts go to S3 through the server — only it knows the storage keys, not every laptop on the team.

The perimeter is closed: one Nginx faces outward, MLflow listens on a local address, and the database is not published at all. The host-spoofing and cross-origin protection is not disabled but configured for your domain — the very setting whose absence looks like a broken UI on a perfectly healthy API.

What remains is what this was all for: writing experiments into it and no longer guessing how `model_final_v3` differed from `model_final_v3_new`.

---

*Verified in September 2026 against MLflow 3.16.0, Ubuntu 24.04 LTS, Docker Compose v2, PostgreSQL 17, Nginx and Certbot.*
