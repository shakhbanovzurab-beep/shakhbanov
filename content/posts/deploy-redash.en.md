---
title: "Installing Redash"
slug: deploy-redash
post: deploy-redash
locale: en
lead: "Redash 26.3 on your own server, production-ready: Docker Compose, persistent PostgreSQL, HTTPS, a closed perimeter, resource limits and tested backups. No Linux admin experience needed."
seo_title: "Install Redash on a server with Docker: step-by-step, 2026"
seo_description: "How to deploy Redash on your own server: Docker Compose, PostgreSQL 17, Nginx, Let's Encrypt HTTPS, backups. Verified against Redash 26.3.0."
seo_keywords: "redash, install redash, redash docker, redash docker compose, deploy redash, self-hosted BI, redash nginx"
og_title: "Redash on your own server: from a bare machine to working HTTPS"
og_description: "A complete guide to installing Redash 26.3 on a VPS: containers, secrets, reverse proxy, troubleshooting and backups."
updated: 2026-10-08
---

Redash is a web application that connects to your databases, runs SQL queries and turns the results into charts and dashboards. Instead of exporting result sets into spreadsheets and mailing them around, you open a link and see current numbers.

Redash can be rented as a cloud service or run on your own server — in which case the data never leaves your infrastructure and the cost comes down to renting a virtual machine. That is what we are going to do.

This guide was verified in September 2026 against Redash 26.3.0, the current stable release.

## What we are going to do

We will take a clean virtual server running Ubuntu and bring it to the point where a working Redash opens at an address like `https://redash.example.com` with a valid certificate.

Every part of the application will run in Docker containers and start with a single command. The database will get persistent storage, outside access to it will be closed, and Nginx with a Let's Encrypt certificate will handle HTTPS.

The installation takes about an hour if you work through it carefully the first time.

## What you will need

**Required:**

- **A virtual server (VPS)** running Ubuntu 24.04 LTS or 26.04 LTS. The official Redash documentation recommends a minimum of **4 GB of RAM**; do not go below that — the application is made up of several processes and starts failing under load on 2 GB. A sensible starting size is 2 cores, 4 GB of RAM, 40 GB of disk.
- **A domain name** and access to its DNS settings. Without a domain there is no HTTPS, and without HTTPS your passwords travel to the browser unencrypted.
- **A computer with a terminal.** macOS and Linux already have one. On Windows the built-in Terminal with PowerShell will do — it ships with the `ssh` command.
- **About an hour** and a mailbox you can receive mail at.

**Not required:** experience with Linux, Docker or SQL. Everything you need is explained as it comes up.

## How it all fits together

Before typing commands it helps to picture what we are assembling.

```text
        Your browser
             │
          Internet
             │
   redash.example.com  ←  DNS tells the browser the server's IP address
             │
     ┌───────┴────────────────────────────────────┐
     │  Server (Ubuntu)                           │
     │                                            │
     │   Nginx  :80 → :443   HTTPS certificate    │
     │      │                                     │
     │      ▼  127.0.0.1:5000                     │
     │   server (Redash)  ──►  PostgreSQL         │
     │      ▲                  (dashboards, users)│
     │      │  internal Docker network            │
     │   workers, scheduler ──►  Redis            │
     │                           (task queue)     │
     └────────────────────────────────────────────┘
```

What each piece does:

- **Nginx** is the only part of the system reachable from the internet. It accepts requests on ports 80 and 443, answers over HTTPS and passes them inward. A program in that role is called a reverse proxy. It runs on the server itself rather than in a container: that makes certificates simpler, and it is how most installations are built.
- **server** is Redash itself: the web interface and the API. It listens only on the server's local address, so nothing from the internet can reach it directly — requests arrive only from Nginx.
- **PostgreSQL** is the database where Redash keeps users, queries, dashboards and connection settings. This is its own internal database, not the one you will build reports from.
- **Redis** is a fast in-memory store that Redash uses as a task queue.
- **scheduler and workers** are background processes. The scheduler decides which query is due; the workers run it. That is why Redash is not one container but several.

A **Docker container** is an isolated box in which a program runs together with everything it needs: the right version of Python, its libraries, its settings. Thanks to that we will not have to install Python or PostgreSQL on the server by hand — it is enough to describe which containers are needed, and Docker assembles the whole thing. The description lives in a file called `compose.yaml`, and the tool that builds the system from it is **Docker Compose**.

## Step 1. Rent a server

Any VPS provider will do. When creating the server, choose:

- **image** — Ubuntu Server 24.04 LTS or 26.04 LTS (LTS means long-term support with updates);
- **size** — from 2 cores and 4 GB of RAM;
- **disk** — 40 GB or more;
- **SSH key authentication**, if the provider offers the choice.

If the control panel offers a ready-made "Ubuntu with Docker preinstalled" image, skip it: we will install Docker ourselves, the official way, and will know exactly what is on the machine.

Once the server is created, the provider will show its **IP address** — four numbers separated by dots. You will need it shortly. Throughout this guide the server address is written as `SERVER_IP` and the domain as `redash.example.com`. Substitute your own values everywhere.

## Step 2. Connect to the server

From here on you manage the server over SSH — an encrypted connection in which you type commands and the server runs them.

**On your computer**, open a terminal and run:

```bash
ssh root@SERVER_IP
```

On the first connection you will be asked about an unknown host key:

```text
The authenticity of host 'SERVER_IP' can't be established.
ED25519 key fingerprint is SHA256:...
Are you sure you want to continue connecting (yes/no/[fingerprint])?
```

This is normal: your computer is seeing the server for the first time and asks you to confirm that you trust it. Type `yes` and press Enter. Then enter the `root` password the provider sent you. **The password is not echoed as you type — no dots, no asterisks.** That is not a bug; type blind and press Enter.

Success looks like a shell prompt showing the server name:

```text
root@your-server:~#
```

From this point on, commands run **on the server**. I will mark this before every block, because confusing your own machine with the server is the most common cause of baffling errors.

**On the server**, update the package lists and the packages themselves right away:

```bash
apt update && apt upgrade -y
```

This takes a few minutes. If the system asks for a reboot afterwards, run `reboot`, wait half a minute and reconnect.

## Step 3. Create a working user

The `root` user can do anything on the system, including the irreversible. Working as root all the time is a bad habit: one typo in a delete command and there is nothing left to restore. Let us create a normal user and give them the right to run administrative commands through `sudo`.

**On the server:**

```bash
adduser deploy
```

The command asks for a password (make it long and store it in a password manager), then offers to fill in a name, phone number and so on — press Enter through those and confirm with `Y`.

Now grant administrative rights:

```bash
usermod -aG sudo deploy
```

From here on almost every command on the server starts with `sudo` — a prefix meaning "run with administrator rights". The first time you use it in a session, `sudo` asks for a password, and that is the password of the `deploy` user, not root's.

### Set up key-based login

A password can be brute-forced; a key effectively cannot. So we will disable password login shortly — but first let us make key login work.

**On your computer** (not the server!), check whether you already have a key:

```bash
ls ~/.ssh/id_ed25519.pub
```

If the file is not found, create a key:

```bash
ssh-keygen -t ed25519 -C "redash-server"
```

You can press Enter at every prompt — the default path is fine. A passphrase is optional but safer: even someone who steals the key file cannot use it.

Now copy the public half of the key to the server. **On your computer:**

```bash
ssh-copy-id deploy@SERVER_IP
```

Enter the password of the `deploy` user you set earlier. The command copies the public key and sets the correct permissions on the server.

Windows usually has no `ssh-copy-id`. Run this line **in PowerShell** instead:

```powershell
type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh deploy@SERVER_IP "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
```

Check that the key works. **On your computer**, in a new terminal window:

```bash
ssh deploy@SERVER_IP
```

If you get in without being asked for a password, it worked.

### Disable password login and root login

**Do not close your current session** until you have confirmed that a new one works. That rule is what saves you from locking yourself out.

**On the server** (already as the `deploy` user), create a settings file:

```bash
sudo tee /etc/ssh/sshd_config.d/01-hardening.conf > /dev/null <<'EOF'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
EOF
```

> **Why the name starts with `01-`.** SSH settings are assembled from several files in `/etc/ssh/sshd_config.d/`, read in alphabetical order, and the rule is that **the first value found wins**, not the last. Most providers already ship a `50-cloud-init.conf` containing `PasswordAuthentication yes` — it appears when the machine is created. A file named `99-hardening.conf` would be read after it and would have no effect: password login would stay open while everything looked as though it were closed. A name beginning with `01-` is read first and overrides the rest.

Check the syntax — a mistake here can stop SSH from starting:

```bash
sudo sshd -t
```

Silence means there are no errors. Apply the change:

```bash
sudo systemctl restart ssh
```

Now confirm the settings actually took effect. This command prints not the contents of the files but the configuration SSH is really running with:

```bash
sudo sshd -T | grep -E '^(permitrootlogin|passwordauthentication)'
```

Expected result:

```text
permitrootlogin no
passwordauthentication no
```

If either line says `yes`, some other file in `/etc/ssh/sshd_config.d/` has overridden our setting. See what is there: `ls /etc/ssh/sshd_config.d/`.

Now, **in a separate new terminal window on your computer**, test the login:

```bash
ssh deploy@SERVER_IP
```

If it works, you can close the old window. If it does not, you still have a working session in which to roll the change back: `sudo rm /etc/ssh/sshd_config.d/01-hardening.conf`, then `sudo systemctl restart ssh`.

## Step 4. Close the server behind a firewall

A firewall decides which ports of the server can be reached from the internet. By default everything that listens is reachable, which is more than we need. We will leave three doors open: SSH for administration, 80 and 443 for the site.

**On the server:**

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

The last command warns that the connection may drop — answer `y`. The `allow OpenSSH` rule is already in place, so your current session survives.

Check the result:

```bash
sudo ufw status
```

Expected result: three allow rules and the line `Status: active`.

### Shield SSH from brute force

The SSH port is open to the internet and it will be probed — on a fresh server that starts within hours. We have already disabled password login, so nothing can be guessed, but the stream of attempts clutters the logs. `fail2ban` reads the log and temporarily blocks addresses that keep failing:

```bash
sudo apt install -y fail2ban
sudo systemctl enable --now fail2ban
```

Check that it picked up SSH:

```bash
sudo fail2ban-client status sshd
```

Expected result: a summary with the number of failed and banned attempts. Zeros on a fresh server are normal; the counters fill up on their own.

### Turn on automatic security updates

A server nobody touches for months is an ordinary situation, and it is exactly where vulnerabilities in system packages get exploited. Ubuntu can install security updates by itself:

```bash
sudo apt install -y unattended-upgrades
sudo dpkg-reconfigure -plow unattended-upgrades
```

The dialog asks whether to enable automatic updates — answer "Yes". To verify:

```bash
systemctl is-active unattended-upgrades
```

This covers system packages only. Updating the containers stays a manual, deliberate act; there is a separate section on it below.

> **An important thing to understand about Docker and firewalls.** UFW does not protect ports that Docker publishes: Docker inserts its own rules that bypass it. This regularly leads to a database "closed by the firewall" being reachable from anywhere on the internet. We solve this by design rather than by firewall rules: the only published port is bound to `127.0.0.1`, so it is reachable only from the server itself, while PostgreSQL and Redis are not published at all and live inside the Docker network. There is no path to them from outside, whatever the firewall rules say.

## Step 5. Install Docker

We install Docker from the official repository, so we get a current version and updates alongside the rest of the system.

**On the server**, add Docker's repository:

```bash
sudo apt update
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
```

These commands download the cryptographic key Docker signs its packages with. The system needs it to verify that a package really comes from Docker and has not been tampered with.

Now add the repository itself:

```bash
sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
```

And install the packages:

```bash
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

### Cap the growth of the logs

This is the step people skip and then wonder where the disk space went. By default Docker writes container logs to files that are never rotated: a container that has been running for six months and says a couple of lines per second comfortably eats tens of gigabytes. The disk fills up and everything falls over at once, the database included.

Set the limit once, for the whole daemon:

```bash
sudo tee /etc/docker/daemon.json > /dev/null <<'EOF'
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "10m",
    "max-file": "3"
  }
}
EOF

sudo systemctl restart docker
```

Now no container keeps more than three log files of ten megabytes each; the old ones are pushed out by the new. To check:

```bash
docker info --format '{{.LoggingDriver}}'
```

The setting applies to containers created after the daemon restarts. Ours do not exist yet, so the timing is right.

Check that everything is in place:

```bash
sudo docker run --rm hello-world
```

Expected result: text beginning with `Hello from Docker!`. It means Docker downloaded a test image, started a container and got a reply from it.

To avoid typing `sudo` before every Docker command, add yourself to the `docker` group:

```bash
sudo usermod -aG docker $USER
```

The change takes effect at your next login. Log out and back in:

```bash
exit
```

**On your computer:**

```bash
ssh deploy@SERVER_IP
```

Check that Docker now works without `sudo`:

```bash
docker compose version
```

Expected result: a line like `Docker Compose version v2.x.x`.

> **What membership of the `docker` group means.** A user in that group can start a container with any directory of the server mounted into it — which in practice amounts to root privileges. This is a deliberate trade-off for convenience on a personal server. Do not add users you do not fully trust to the `docker` group.

Note that the command is `docker compose`, with a space. The older `docker-compose` with a hyphen is version one of the tool, now out of support; on current systems it simply does not exist.

## Step 6. Configure DNS

A domain name is a convenient name for a server. Computers find each other by IP addresses, while people remember words. DNS is the service that translates one into the other.

For `redash.example.com` to lead to your server you need an **A record** — a rule of the form "name → IP address".

Open your domain's control panel (at the registrar, or wherever you delegated DNS) and create the record:

```text
Type:   A
Name:   redash
Value:  SERVER_IP
TTL:    3600
```

The "Name" field usually takes only the subdomain — `redash`, not `redash.example.com`. Panels differ; if in doubt, look at how the existing records are written.

Changes do not propagate instantly — it takes anywhere from a few minutes to a few hours. To check that the record has taken effect, **on your computer**:

```bash
nslookup redash.example.com
```

The answer should contain your server's IP address. While it still shows an old address or an error, it is too early to request a certificate: Let's Encrypt verifies domain ownership by reaching that same address.

## Step 7. Create the project directory

**On the server**, create the folder that will hold every file of the installation:

```bash
mkdir -p ~/redash
cd ~/redash
```

Every command from here on runs **in this directory**. If you disconnect and come back, run `cd ~/redash` again — otherwise Docker Compose will not find the configuration file and will say `no configuration file provided`.

## Step 8. Create the secrets file

Redash is configured through environment variables — name/value pairs handed to the application at start-up. We will collect them in a file called `redash.env`.

Four of those values must be random and unique:

- `REDASH_COOKIE_SECRET` signs user sessions. If an outsider learns it, they can forge a login as any user.
- `REDASH_SECRET_KEY` **encrypts the passwords to your databases** stored in Redash.
- `POSTGRES_PASSWORD` is the administrator password of the internal database.
- `REDASH_DATABASE_URL` is the connection string, which contains that same password.

The original version of this material used the value `redash-selfhosted` for the first two — the same string that appears in examples on many sites. It must not be used: it is publicly known, and with it forging someone else's session is trivial.

To avoid inventing secrets by hand and mistyping them, we will generate the whole file with one command. **On the server, in `~/redash`:**

```bash
DOMAIN=redash.example.com
PG_PASSWORD=$(openssl rand -hex 24)

cat > redash.env <<EOF
PYTHONUNBUFFERED=0
REDASH_LOG_LEVEL=INFO

REDASH_REDIS_URL=redis://redis:6379/0
POSTGRES_PASSWORD=${PG_PASSWORD}
REDASH_DATABASE_URL=postgresql://postgres:${PG_PASSWORD}@postgres/postgres

REDASH_COOKIE_SECRET=$(openssl rand -hex 32)
REDASH_SECRET_KEY=$(openssl rand -hex 32)

REDASH_HOST=https://${DOMAIN}
REDASH_ENFORCE_CSRF=true
REDASH_ENFORCE_HTTPS=true
REDASH_GUNICORN_TIMEOUT=60
EOF

chmod 600 redash.env
```

Before running it, replace `redash.example.com` in the first line with your own domain. Nothing else needs changing.

What just happened:

- `openssl rand -hex 32` produced a random string of 64 hexadecimal characters. Such strings are safe to paste into a database URL: they contain none of the `@`, `:` or `/` characters that would break parsing.
- `chmod 600` closed the file to everyone but its owner. It holds passwords, and there is no reason for anyone else to read it.

The remaining variables:

| Variable | What it does |
|---|---|
| `REDASH_REDIS_URL` | The address of Redis. Here `redis` is a container name on the internal Docker network, not an address on the internet. |
| `REDASH_DATABASE_URL` | The address of PostgreSQL. Note `@postgres/postgres` — a container name again. The original version of this material put the server's public IP address here, which is exactly what forced the database port to be opened to the world. |
| `REDASH_HOST` | The full public address of the installation. Redash builds links in emails and alerts from it. |
| `REDASH_ENFORCE_CSRF` | Protection against cross-site request forgery. Off by default for compatibility with older installations; for a new one you turn it on. |
| `REDASH_ENFORCE_HTTPS` | Require HTTPS. As a side effect it marks session cookies `Secure`, so the browser stops sending them over unencrypted connections. |
| `REDASH_GUNICORN_TIMEOUT` | How many seconds the web server waits for a response before treating a request as stuck. |

You can review the result with:

```bash
cat redash.env
```

**Save the contents of this file in a password manager.** If you lose `REDASH_SECRET_KEY` you lose access to the data source passwords stored in Redash: they sit in the database encrypted, and without that key they cannot be decrypted. We will come back to this in the backup section.

## Step 9. Describe the containers

Now let us describe what the installation consists of. **On the server, in `~/redash`:**

```bash
nano compose.yaml
```

`nano` is a simple text editor inside the terminal. Paste the text below (in most terminals paste is Ctrl+Shift+V, on macOS Cmd+V), then press **Ctrl+O** and Enter to save and **Ctrl+X** to exit.

```yaml
name: redash

x-redash-service: &redash-service
  image: redash/redash:26.3.0
  env_file: redash.env
  restart: unless-stopped
  deploy:
    resources:
      limits:
        memory: 1g
  depends_on:
    postgres:
      condition: service_healthy
    redis:
      condition: service_healthy

services:
  server:
    <<: *redash-service
    command: server
    ports:
      - "127.0.0.1:5000:5000"
    environment:
      REDASH_WEB_WORKERS: 4
    healthcheck:
      test: ["CMD", "curl", "-fsS", "http://localhost:5000/ping"]
      interval: 30s
      timeout: 5s
      retries: 5
      start_period: 120s

  scheduler:
    <<: *redash-service
    command: scheduler

  scheduled_worker:
    <<: *redash-service
    command: worker
    environment:
      QUEUES: "scheduled_queries,schemas"
      WORKERS_COUNT: 1

  adhoc_worker:
    <<: *redash-service
    command: worker
    environment:
      QUEUES: "queries"
      WORKERS_COUNT: 2

  worker:
    <<: *redash-service
    command: worker
    environment:
      QUEUES: "periodic,emails,default"
      WORKERS_COUNT: 1

  postgres:
    image: pgautoupgrade/pgautoupgrade:17-alpine
    env_file: redash.env
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 1g
    volumes:
      - postgres-data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 10s
      timeout: 5s
      retries: 10

  redis:
    image: redis:7-alpine
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 256m
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 5s
      retries: 10

volumes:
  postgres-data:
```

Let us go through the important parts.

**Why there are so many services.** Redash divides the work: `server` serves the web interface, `scheduler` watches the schedule, and three worker services drain task queues. The queues are split deliberately: `adhoc_worker` handles queries a user started by hand and is waiting on right now, `scheduled_worker` handles scheduled queries, and `worker` handles housekeeping and email. That split stops a heavy nightly report from blocking interactive work.

**`x-redash-service` and `<<:`** are a way of not repeating the same lines five times. The block anchored as `&redash-service` describes the common part, and `<<: *redash-service` merges it into each service.

**The image version is pinned: `redash/redash:26.3.0`.** This is worth pausing on. Redash does have a `latest` tag on Docker Hub, but it points at version 8.0.0 released in 2019 — it has not been updated in years. There is also a `preview` tag, a daily build from the development branch that can break on any given day; that is the one the original version of this material suggested. For a working installation you pin a specific release number. You can always check the current one on the [releases page](https://github.com/getredash/redash/releases).

**`volumes` means persistent storage.** A container loses everything inside it when it is recreated. The `postgres-data` volume lives separately from the containers: its contents survive both restarts and upgrades. That is where the database with all your dashboards and queries lives.

**PostgreSQL version 17.** The `pgautoupgrade` image can migrate data between PostgreSQL versions, and the number is pinned on purpose: the Redash developers fixed it at 17 so that the database does not upgrade itself at an inconvenient moment. We follow their choice.

**`deploy.resources.limits`** is a memory ceiling for the container. The point is not thrift but failure isolation: without a ceiling, one query that pulls a million rows out of the database eats all the memory on the server, and the kernel kills not the culprit but whoever is handy — usually PostgreSQL. With a ceiling the kernel stops exactly the container that ran away, and `restart: unless-stopped` brings it back. This is an upper bound, not a reservation: the sum of the ceilings may exceed the server's memory, and that is fine.

**`healthcheck`** is the command Docker uses to decide whether a container is alive. Redash has a service endpoint at `/ping` that answers with the word `PONG.`. Thanks to these checks the application does not start before the database is ready to accept connections — otherwise the first launch would fail with a connection error.

**The port is open only inward.** The entry `127.0.0.1:5000:5000` means "accept connections on port 5000, but only from the server itself". Nginx, which we install in the next step, will connect to it; from the internet it cannot be reached. `postgres` and `redis` have no `ports` section at all — they are visible only inside the Docker network. That is the perimeter protection discussed in step 4.

## Step 10. Install Nginx and turn on HTTPS

HTTPS is encryption of the traffic between the browser and the server. Without it the password you type on the login page travels the network in clear text, visible to anyone who controls a stretch of the path: the owner of the café Wi-Fi, the provider, the network administrator at the office.

The arrangement is this: **Nginx** accepts requests from the internet on ports 80 and 443, answers over HTTPS and forwards them to local port 5000 where Redash listens. The certificate is issued by **Let's Encrypt**, a non-profit certificate authority, free of charge and automatically. It verifies that the domain is really yours by connecting to it on port 80 and expecting an agreed answer. That is why the DNS record from step 6 must already be in place and ports 80 and 443 must be open.

### Install Nginx

**On the server:**

```bash
sudo apt update
sudo apt install -y nginx
```

Check that it started:

```bash
systemctl is-active nginx
```

Expected result: the word `active`. If you open the server's IP address in a browser now, you will see the default Nginx placeholder page.

### Describe the site

Nginx keeps per-site settings in `/etc/nginx/sites-available/` and enables them with a symlink from `/etc/nginx/sites-enabled/`. Create the file:

```bash
sudo nano /etc/nginx/sites-available/redash
```

Paste this, replacing `redash.example.com` with your domain:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name redash.example.com;

    location / {
        proxy_pass http://127.0.0.1:5000;

        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Database queries can be slow: a minute for a heavy report is normal,
        # and the Nginx default would cut the connection off after sixty seconds.
        proxy_read_timeout 300s;
    }
}
```

Save (**Ctrl+O**, Enter) and exit (**Ctrl+X**).

What matters here:

**`proxy_pass http://127.0.0.1:5000`** is where the request goes. That is the local port we opened in `compose.yaml`.

**There is deliberately no `Strict-Transport-Security` header here** — the application sends it itself, because we set `REDASH_ENFORCE_HTTPS=true`. Duplicating it in Nginx would mean the browser receives the same header twice.

**The four `proxy_set_header` lines** are not decoration. Without them Redash sees every request as coming from the server itself over plain HTTP: the logs will show the same `127.0.0.1` instead of your readers' addresses, and the links Redash builds itself will come out with `http://`. A missing `X-Forwarded-Proto` is the single most common cause of an endless bounce back to the login form.

Enable the site and disable the placeholder, which would otherwise intercept requests:

```bash
sudo ln -s /etc/nginx/sites-available/redash /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
```

Check the configuration **before** restarting — a habit worth keeping for good:

```bash
sudo nginx -t
```

Expected result:

```text
nginx: configuration file /etc/nginx/nginx.conf syntax is ok
nginx: configuration file /etc/nginx/nginx.conf test is successful
```

Apply it:

```bash
sudo systemctl reload nginx
```

`reload` rather than `restart`, because re-reading the configuration does not drop connections that are already open.

### Issue the certificate

Certbot is the program that obtains a certificate from Let's Encrypt. The `python3-certbot-nginx` plugin can additionally edit the Nginx configuration itself, so you will not have to write the TLS block by hand.

```bash
sudo apt install -y certbot python3-certbot-nginx
```

Issue the certificate, substituting your domain and email:

```bash
sudo certbot --nginx -d redash.example.com --agree-tos -m YOUR_EMAIL --redirect --no-eff-email
```

What the flags do:

| Flag | Meaning |
|---|---|
| `--nginx` | Take the domain from the Nginx configuration, pass the ownership check and write the certificate back into it. |
| `-d` | The domain the certificate is issued for. |
| `--agree-tos` | Accept the Let's Encrypt terms — otherwise Certbot asks interactively. |
| `-m` | Email for warnings about renewal problems. Replace `YOUR_EMAIL` with your address. |
| `--redirect` | Add a redirect from `http://` to `https://`. |
| `--no-eff-email` | Do not subscribe to the EFF mailing list. |

Success looks like the line `Successfully received certificate` and a path such as `/etc/letsencrypt/live/redash.example.com/fullchain.pem`.

See what Certbot added to your configuration:

```bash
sudo nginx -T | grep -A 3 "listen 443"
```

It added a second `server` block on port 443 with the certificates, and put a redirect to HTTPS into the first one. There is no need to edit the file by hand afterwards — Certbot relies on its own markers in it when renewing.

### Confirm that renewal is set up

Here the trick is not to do anything extra. **Do not add a cron job** — the package already brought a systemd timer:

```bash
systemctl list-timers certbot.timer
```

Expected result: a line with the timer and the time of its next run. It fires twice a day and renews the certificate only when fewer than thirty days remain.

Check that renewal will actually work:

```bash
sudo certbot renew --dry-run
```

The command does everything it would normally do, against the Let's Encrypt staging server and without writing anything. Success is the line `Congratulations, all simulated renewals succeeded`.

> **Why a separate cron job only does harm.** The original version of this material suggested adding `0 2 * * * certbot renew` to `crontab`. It duplicates a timer that already runs: the package installs both `certbot.timer` and the file `/etc/cron.d/certbot`, and that file itself checks `! -d /run/systemd/system`, so on any modern Ubuntu — that is, on a system with systemd — it does nothing at all. A hand-written job bypasses that check and runs blind: its output goes to the local user's mailbox, which nobody reads, and you find out about a failed renewal from your visitors.

## Step 11. Create the database structure

The database is still empty — no tables, no users. Let us create them.

**On the server, in `~/redash`:**

```bash
docker compose run --rm server create_db
```

The command downloads the images (a few minutes on the first run), starts PostgreSQL and Redis, waits until they are ready and creates the required tables. The `--rm` flag means the temporary container is removed as soon as it finishes — it exists for exactly one job.

Expected result: lines about tables being created and a return to the command prompt with no error messages.

## Step 12. Start Redash

**On the server, in `~/redash`:**

```bash
docker compose up -d
```

The `-d` (detached) flag starts the containers in the background: they keep running after you disconnect, and they come back by themselves after the server reboots — that is what `restart: unless-stopped` is for.

The first start takes a couple of minutes. Look at the result:

```bash
docker compose ps
```

Expected result: a table where every service shows `Up` in the `STATUS` column, with `(healthy)` in addition for `server`, `postgres` and `redis`:

```text
NAME                     STATUS
redash-adhoc_worker-1    Up 2 minutes
redash-postgres-1        Up 2 minutes (healthy)
redash-redis-1           Up 2 minutes (healthy)
redash-scheduled_worker-1 Up 2 minutes
redash-scheduler-1       Up 2 minutes
redash-server-1          Up 2 minutes (healthy)
redash-worker-1          Up 2 minutes
```

The exact names and output format depend on the Docker Compose version. What matters is that no service shows `Exited` or `Restarting`. A container that keeps restarting is a container that keeps crashing; the troubleshooting section below explains how to find out why.

The `(healthy)` mark on `server` may take a while to appear: on the first request Redash compiles its code, which can take up to two minutes. We allowed for that with `start_period: 120s`.

## Step 13. Make sure it works

Let us not settle for "the containers started, so it works". We will check along the chain, from the network to the application.

**The application answers from inside.** On the server:

```bash
docker compose exec server curl -sS http://localhost:5000/ping
```

Expected result: `PONG.` If you get it, Redash is alive and any remaining problems are in the network or the certificate, not in the application.

**The domain points at the server.** On your computer:

```bash
nslookup redash.example.com
```

The answer should contain your server's IP address.

**HTTPS works.** On your computer:

```bash
curl -I https://redash.example.com/ping
```

Expected result: a first line reading `HTTP/2 200` (depending on your curl version it may be `HTTP/1.1 200`). A certificate error at this point means Certbot did not finish its job: go back to step 10 and read its output.

**The redirect from HTTP is in place.** On your computer:

```bash
curl -I http://redash.example.com
```

Expected result: status `308` or `301` and a `Location` header starting with `https://`.

**Data survives a restart.** This is worth checking now, not on the day you need the data. On the server:

```bash
docker compose restart
docker compose ps
```

Every container should come back, and the database you created should still be there.

**No errors in the logs.** On the server:

```bash
docker compose logs --tail=50 server
```

Lines at `INFO` level are normal. `ERROR` and `Traceback` are not.

## Step 14. First login

Open `https://redash.example.com` in a browser.

On the first visit Redash shows a form for creating the administrator: name, email address, password and organisation name. This is the only moment when an account is created without an invitation — from then on the administrator invites new users.

![The Redash initial setup form](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/1aEhYWFqtbFKmt9mjPFqag.webp)

*The Redash initial setup form. It appears exactly once, on the first visit; after that new users are invited by the administrator.*

Choose a long password and store it in a password manager: password recovery only works once email is configured, and we have not configured it yet.

![The Redash home screen after installation](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/92qA4L7fJjS3oNzmP2SNaQ.webp)

*The home screen right after installation: empty dashboard and query lists and a hint with the first steps. That is what a successfully finished installation looks like.*

After logging in, Redash offers to connect your first data source — the database you will build reports from. That is working with the application rather than with the server, and it is outside the scope of this installation guide. If the database you are connecting to lives on another server, remember to allow connections from your Redash server's IP address there.

## Email (optional)

Redash works without email, but it cannot send invitations to new users, password recovery messages or alert notifications.

To turn email on, add your mail provider's settings to `redash.env`. **On the server, in `~/redash`:**

```bash
nano redash.env
```

Append to the end of the file:

```env
REDASH_MAIL_SERVER=smtp.example.com
REDASH_MAIL_PORT=465
REDASH_MAIL_USE_SSL=true
REDASH_MAIL_USE_TLS=false
REDASH_MAIL_USERNAME=redash@example.com
REDASH_MAIL_PASSWORD=PUT_AN_APP_PASSWORD_HERE
REDASH_MAIL_DEFAULT_SENDER=redash@example.com
```

Take the values from your mail provider's documentation. As a rule of thumb: port `465` goes with `REDASH_MAIL_USE_SSL=true`, and port `587` with `REDASH_MAIL_USE_TLS=true`. You do not need both at once.

Many mail services do not allow logging in with the main account password and require a separate "app password", created in the account's security settings. Do not put your main mailbox password in this file.

Apply the change:

```bash
docker compose up -d
```

Compose notices that the variables changed and recreates the affected containers.

## What to do when it does not work

### The site does not open; the browser hangs and shows a connection error

Check in order.

Does the domain point at the server — **on your computer**:

```bash
nslookup redash.example.com
```

If the address is wrong or the record is missing, the problem is DNS; go back to step 6. Remember that changes do not propagate instantly.

Are the ports open — **on the server**:

```bash
sudo ufw status
```

The list should include `80/tcp` and `443/tcp`.

Is Nginx running — **on the server**:

```bash
systemctl is-active nginx
sudo nginx -t
sudo tail -n 30 /var/log/nginx/error.log
```

### A certificate error in the browser

Look at what Certbot and Nginx have to say:

```bash
sudo certbot certificates
sudo tail -n 50 /var/log/letsencrypt/letsencrypt.log
```

The first command shows the issued certificates and their expiry dates.

Common causes:

- **DNS has not propagated yet.** Let's Encrypt reaches out to the domain from outside and does not find your server. Wait until `nslookup` returns the right address, then repeat the issue: `sudo certbot --nginx -d redash.example.com`.
- **Port 80 is closed.** The ownership check goes through it even though the site itself runs on 443. Check `sudo ufw status`.
- **Port 80 is taken by another program.** See who is listening: `sudo ss -tlnp | grep ':80'`. It should be `nginx`; if it is Apache, stop it: `sudo systemctl disable --now apache2`.
- **The issuance rate limit was hit.** Let's Encrypt limits the number of certificates per domain per week. This usually follows repeated issue attempts in a loop. Debug against the staging server — `sudo certbot --nginx -d redash.example.com --dry-run` does not consume the limit.

### Error 502 Bad Gateway

Nginx is running but gets no answer from Redash, so the problem is in the `server` container:

```bash
docker compose ps
docker compose logs --tail=100 server
```

If `server` shows `Restarting`, read the logs carefully — the reason for the crash will be there. The most common ones are a typo in `redash.env` and an unfinished database initialisation (step 11).

If `server` has only just started, wait: the first request to Redash can take up to two minutes while the code compiles.

### The server container keeps restarting

```bash
docker compose logs --tail=100 server
```

- `could not translate host name "postgres"` — the database container did not start. Check `docker compose logs postgres`.
- `password authentication failed for user "postgres"` — the password in `POSTGRES_PASSWORD` and the one inside `REDASH_DATABASE_URL` have diverged. This happens after manual editing. Compare them with `cat redash.env`. If the database was already created with the old password, it has to be changed inside the database rather than in the file.
- `relation "organizations" does not exist` — step 11 was not run. Run `docker compose run --rm server create_db`.

### Error "no configuration file provided: not found"

You are in the wrong directory. Run `cd ~/redash` and repeat the command.

### After logging in the page bounces back to the login form

This is how a mismatch in the HTTPS settings shows up. Check three things: in `redash.env` the value of `REDASH_HOST` starts with `https://` and matches `server_name` in the Nginx configuration; `REDASH_ENFORCE_HTTPS=true` is set there too; and the `location` block contains the line `proxy_set_header X-Forwarded-Proto $scheme`. Without the last one Redash considers the connection unencrypted and refuses to accept the session cookie. After fixing it: `docker compose up -d` and `sudo systemctl reload nginx`.

### Saved data sources stopped opening after a reinstall

Almost certainly the value of `REDASH_SECRET_KEY` changed. Data source passwords are stored in the database encrypted, and that is the encryption key. With the old database and a new key they cannot be decrypted; the credentials will have to be entered again. Restore the previous key if you still have it and access comes back.

### Out of memory; containers crash for no obvious reason

Check what is free:

```bash
free -h
docker stats --no-stream
```

If there is less than 4 GB of memory, this is expected behaviour. You can reduce the appetite by lowering `REDASH_WEB_WORKERS` from 4 to 2 in `compose.yaml`, but the right fix is more memory on the server.

### Out of disk space

```bash
df -h
```

Most often the space is taken by old Docker images left over from upgrades:

```bash
docker image prune -a
```

The command removes images not used by any container. It does not touch data in volumes.

## Upgrading

It is worth upgrading: new versions close vulnerabilities. The procedure is as follows.

**Take a backup first** — see the next section. This is not a formality: an upgrade changes the database structure, and without a backup there is no way back.

Check the [releases page](https://github.com/getredash/redash/releases) for the new version and what changed in it. **On the server, in `~/redash`**, set the new version in `compose.yaml`:

```bash
nano compose.yaml
```

Replace the number in the line `image: redash/redash:26.3.0` with the new one and save.

Pull the new images:

```bash
docker compose pull
```

Apply the database structure changes:

```bash
docker compose run --rm server manage db upgrade
```

Start the upgraded system:

```bash
docker compose up -d
```

Check that everything came up:

```bash
docker compose ps
curl -I https://redash.example.com/ping
```

**What happens to the data.** Dashboards, queries and users live in the `postgres-data` volume and survive the upgrade. Only the application containers change.

**How to roll back.** Put the previous version number back into `compose.yaml` and run `docker compose up -d`. Be aware, though: if the new version has already changed the database structure, the old code may not be compatible with it. A dependable rollback means restoring from the backup you took before the upgrade.

The system as a whole is also worth updating, at least once a month:

```bash
sudo apt update && sudo apt upgrade -y
```

## Backups

A Docker volume is not a backup. It sits on the same disk of the same server; if the disk fails, if something is deleted by mistake, or if you lose access to the server, it disappears along with everything else.

A complete Redash backup has two parts:

1. **A database dump** — dashboards, queries, users, settings.
2. **The `redash.env` file** — without `REDASH_SECRET_KEY` the data source passwords in the dump stay undecryptable.

### Taking a backup

**On the server, in `~/redash`:**

```bash
docker compose exec -T postgres pg_dump -U postgres -Fc postgres > redash-$(date +%F).dump
```

The command reaches into the database container and writes its contents to a file named like `redash-2026-09-07.dump`. The `-Fc` flag selects the compressed format, which supports selective restore.

Check that the file is not empty:

```bash
ls -lh redash-*.dump
```

A few hundred kilobytes for a fresh installation is normal. A size of zero means the backup did not happen.

**Copy the backup off the server.** A copy sitting on the same server only protects you from mistakes inside the application. **On your computer:**

```bash
scp deploy@SERVER_IP:~/redash/redash-*.dump ~/backups/
scp deploy@SERVER_IP:~/redash/redash.env ~/backups/
```

The `redash.env` file contains passwords — keep it where you keep passwords, not in a shared folder.

### Setting up a daily backup

**On the server**, create a script:

```bash
nano ~/redash/backup.sh
```

Paste:

```bash
#!/bin/bash
set -euo pipefail

BACKUP_DIR="$HOME/redash-backups"
mkdir -p "$BACKUP_DIR"

cd "$HOME/redash"
docker compose exec -T postgres pg_dump -U postgres -Fc postgres \
  > "$BACKUP_DIR/redash-$(date +%F).dump"

find "$BACKUP_DIR" -name 'redash-*.dump' -mtime +14 -delete
```

The script saves a fresh dump and deletes copies older than two weeks. Make it executable:

```bash
chmod +x ~/redash/backup.sh
```

Check that it works:

```bash
~/redash/backup.sh && ls -lh ~/redash-backups/
```

Add it to the schedule:

```bash
crontab -e
```

On the first run the system asks which editor to use — choose `nano`. Add the line:

```text
30 3 * * * /home/deploy/redash/backup.sh >> /home/deploy/redash-backups/backup.log 2>&1
```

A backup will be taken every night at 3:30, with the output written to a log so that you can confirm the job ran.

These are still copies on the same server. Set up an upload to object storage or another machine — otherwise they will not save you from losing the server.

### Restoring from a backup

Restores should be rehearsed in advance, not during an outage. The procedure:

**On the server, in `~/redash`**, stop the application but leave the database running:

```bash
docker compose stop server scheduler scheduled_worker adhoc_worker worker
```

Load the dump:

```bash
docker compose exec -T postgres pg_restore -U postgres -d postgres --clean --if-exists < redash-2026-09-07.dump
```

`--clean` drops the existing tables before restoring, and `--if-exists` suppresses complaints about ones that are not there. Substitute your own file name.

Start the application again:

```bash
docker compose up -d
```

If you are restoring onto a new server, put the saved `redash.env` next to it — with the same `REDASH_SECRET_KEY`, or the data source passwords will not decrypt.

## Running it in production

The installation works — but "works today" and "works six months from now unattended" are different things. What follows is the difference.

### What to watch

Four numbers cover almost every outage. **On the server:**

```bash
docker compose ps            # container state and healthchecks
df -h /                      # free disk space
free -h                      # memory
sudo certbot certificates    # certificate expiry date
```

Warning signs: a status of `Restarting` or `unhealthy`, disk usage above 80%, or no free memory together with kill records in `sudo dmesg -T | grep -i "killed process"`.

Nobody checks this by hand every day, so set up an **external uptime check** — any monitoring service that hits an address once a minute and tells you when it stops answering. What matters is that the check comes from outside: it notices a crashed application, a dead server and an expired certificate alike — precisely the cases where there is nobody left inside to ask.

The address to check: `https://redash.example.com/ping`.

### Copies that live off the server

In the backup section the copies land on the same disk. For production that is not enough: a disk failure or losing access to the server takes the data and the backups together.

The right arrangement is to **pull the copies from another machine** rather than push them from the server. The difference is fundamental: the server holds no credentials for the backup store, so an attacker who takes the server cannot wipe the archive. On a backup machine or your workstation:

```bash
rsync -az --delete deploy@SERVER_IP:~/redash-backups/ ~/redash-offsite/
```

Schedule that command where it runs. If you have no second machine, object storage with a key that lacks delete permission works too — then compromising the server still does not destroy the archive.

**Test restores on a schedule, not by accident.** A copy you have never restored from is an assumption, not a backup. Once a quarter, restore the dump onto a separate machine and confirm the data is there.

### What this design gives you, and what it does not

It gives you: a closed perimeter, encrypted traffic, automatic certificate renewal, a memory ceiling per container, log rotation, automatic system security updates, SSH brute-force protection and a tested restore procedure. That is enough for one team to run this in production.

What it does not give you is **high availability**. Everything runs on a single machine: if it dies, the service stops, and recovery means rebuilding on a new server from a backup. If downtime is unacceptable, the design changes fundamentally — the database moves to a separate node with a replica, the application runs as several instances behind a load balancer, and Docker Compose gives way to an orchestrator. That is a different guide and a different budget; pretending that one machine solves that problem would be dishonest.

## Verification checklist

- [ ] Server created: Ubuntu LTS, 4 GB of RAM
- [ ] User `deploy` created with sudo rights
- [ ] SSH key login works
- [ ] Password login and root login disabled
- [ ] Firewall enabled; only 22, 80 and 443 open
- [ ] Docker installed, `docker compose version` answers
- [ ] fail2ban installed and watching SSH
- [ ] Automatic security updates enabled
- [ ] Docker log rotation configured in daemon.json
- [ ] Domain A record points at the server IP
- [ ] `redash.env` created, permissions 600, secrets random
- [ ] Secrets saved in a password manager
- [ ] `compose.yaml` created, image version pinned
- [ ] Memory limits set on the containers
- [ ] Nginx configuration created, `nginx -t` passes
- [ ] Certificate issued, `certbot renew --dry-run` succeeds
- [ ] Database structure created with `create_db`
- [ ] `docker compose ps`: all containers Up, key ones healthy
- [ ] `/ping` answers `PONG.` from inside the container
- [ ] `https://` opens with a valid certificate
- [ ] `http://` redirects to `https://`
- [ ] Data survives `docker compose restart`
- [ ] Administrator account created
- [ ] Backups are taken and stored off the server
- [ ] External uptime check configured
- [ ] Backups are pulled to another machine, restore tested

## What we ended up with

Redash 26.3 is running on the server, reachable at your domain over HTTPS with a certificate that renews itself.

The perimeter is closed: only SSH and the Nginx web ports are visible from the internet. Redash itself listens on `127.0.0.1`, while PostgreSQL and Redis live on the internal Docker network and are unreachable from outside as a matter of design — not because a firewall blocks them, but because they are never published.

The secrets are randomly generated and live in a file with 600 permissions. The data sits in a volume that survives restarts and upgrades, and next to it is a tested backup and restore procedure.

The installation upgrades with three commands and rolls back from a backup. What remains is what this was all for: connecting data sources and building the first dashboards.

---

*Verified in September 2026 against Redash 26.3.0, Ubuntu 24.04 LTS, Docker Compose v2, PostgreSQL 17, Nginx and Certbot with the Nginx plugin.*
