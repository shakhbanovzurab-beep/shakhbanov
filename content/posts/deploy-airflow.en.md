---
title: "Installing Apache Airflow"
slug: deploy-airflow
post: deploy-airflow
locale: en
lead: "Apache Airflow 3.3 on your own server, production-ready: hardened official Docker Compose, closed perimeter, HTTPS, resource limits and a check with a real DAG. No Linux admin experience needed."
seo_title: "Install Apache Airflow on a server with Docker: 2026 guide"
seo_description: "How to deploy Apache Airflow 3.3 on your own server: Docker Compose, Nginx, Let's Encrypt HTTPS, Fernet key, backups and upgrades."
seo_keywords: "apache airflow, install airflow, airflow docker, airflow docker compose, deploy airflow, airflow 3, airflow nginx"
og_title: "Apache Airflow in Docker: from a bare server to a running DAG"
og_description: "A complete guide to installing Airflow 3.3 on a VPS: containers, secrets, reverse proxy, troubleshooting and backups."
updated: 2026-10-08
---

Apache Airflow is a task scheduler with history and a visual interface. Instead of a dozen lines in `crontab` that nobody remembers, you describe a sequence of steps in Python, and Airflow runs them on a schedule, shows what ran and when, retries what failed and keeps the logs of every run.

Such a sequence of steps is called a **DAG** (a directed acyclic graph). Behind the term is a simple idea: tasks are connected by arrows meaning "this first, then that", and you cannot follow those arrows back to the start.

This guide was verified in September 2026 against Airflow 3.3.1, the current stable release.

## First things first: how this differs from the official guide

The Airflow developers publish a ready-made `docker-compose.yaml` — and warn honestly that it is meant for getting acquainted and experimenting, not for running a service: the "docker compose file does not provide any security guarantees required for production system". For a real production environment they recommend Kubernetes and the official Helm chart.

That warning should be taken literally. In the official file:

- the Airflow interface is published on port 8080 **to the whole internet**, without encryption;
- the database password is the string `airflow`;
- the key that signs internal tokens has the default value `airflow_jwt_secret`;
- the administrator account is created with the login and password `airflow` / `airflow`;
- fifty-odd demonstration DAGs are loaded.

We will take the official file as our foundation — it is tested and it is updated along with Airflow — but we will put those points right and close the perimeter, then add what production use actually requires: resource limits, log rotation, monitoring and backups you can restore from. The result is an installation a small team can genuinely run.

What it does not provide, and it is fairer to say so up front, is high availability. Everything runs on one machine, and if that machine goes down, Airflow stops with it. For a team of a few people and dozens of DAGs that is usually acceptable; for critical pipelines you need Kubernetes.

## What we are going to do

We will take a clean Ubuntu server and bring it to the point where the Airflow interface opens at an address like `https://airflow.example.com` with a valid certificate, and your first DAG runs on schedule inside it.

Every part of the system will run in Docker containers and start with a single command. The installation takes about an hour and a half.

## What you will need

**Required:**

- **A virtual server (VPS)** running Ubuntu 24.04 LTS or 26.04 LTS. The official Airflow documentation requires **at least 4 GB of RAM** for the Airflow containers alone. In practice: 4 GB is the floor at which everything works but with no headroom; 8 GB is comfortable. Two or more CPU cores, 40 GB or more of disk.
- **A domain name** and access to its DNS settings.
- **A computer with a terminal.** macOS and Linux already have one; on Windows the Terminal with PowerShell will do.
- **About an hour and a half** and a mailbox.

**Not required:** experience with Linux, Docker or Airflow. Python will come in handy later, when you start writing your own DAGs, but it is not needed for the installation.

## How it all fits together

Airflow is not one program but several processes that divide the work between them. That is where the number of containers comes from.

```text
        Your browser
             │
          Internet
             │
   airflow.example.com  ←  DNS tells the browser the server's IP address
             │
     ┌───────┴──────────────────────────────────────────┐
     │  Server (Ubuntu)                                 │
     │                                                  │
     │   Nginx  :80 → :443    HTTPS certificate         │
     │      │                                           │
     │      ▼   127.0.0.1:8080                          │
     │   api-server ────────────┐                       │
     │   (interface and API)    │                       │
     │                          ▼                       │
     │   dag-processor ──►  PostgreSQL  ◄── scheduler   │
     │   (reads the files)  (state)           │         │
     │                                        ▼         │
     │   triggerer                Redis ──► worker      │
     │   (waits on events)       (queue)    (executes)  │
     └──────────────────────────────────────────────────┘
```

What each one does:

- **api-server** is the web interface and the API. In Airflow 3 it replaced the former `webserver`; if you have seen guides for version 2, that component went by a different name there.
- **dag-processor** reads the DAG files from the `dags` folder and records in the database what they describe. In Airflow 3 this is a separate process, and whether your DAG shows up in the interface depends on it.
- **scheduler** decides which task is due and puts it on the queue.
- **worker** takes tasks off the queue and runs them.
- **triggerer** looks after tasks that are waiting for something, without tying up a worker.
- **PostgreSQL** holds all the state: the list of DAGs, the run history, users, connections.
- **Redis** is the queue between the scheduler and the workers.
- **Nginx** is the only part reachable from the internet: it accepts requests, answers over HTTPS and forwards them to the local port of `api-server`. A program in that role is called a reverse proxy. It runs on the server itself rather than in a container.

A **Docker container** is an isolated box in which a program runs together with everything it needs: the right version of Python, its libraries, its settings. Thanks to that we will not have to install Python or PostgreSQL by hand. The description of which containers are needed lives in `docker-compose.yaml`, and the tool that assembles the system from it is **Docker Compose**.

## Step 1. Rent a server

Any VPS provider will do. When creating the server, choose:

- **image** — Ubuntu Server 24.04 LTS or 26.04 LTS (LTS means long-term support with updates);
- **size** — from 2 cores and 4 GB of RAM;
- **disk** — 40 GB or more;
- **SSH key authentication**, if the provider offers the choice.

If the control panel offers a ready-made "Ubuntu with Docker preinstalled" image, skip it: we will install Docker ourselves, the official way, and will know exactly what is on the machine.

Once the server is created, the provider will show its **IP address** — four numbers separated by dots. You will need it shortly. Throughout this guide the server address is written as `SERVER_IP` and the domain as `airflow.example.com`. Substitute your own values everywhere.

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
ssh-keygen -t ed25519 -C "airflow-server"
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

For `airflow.example.com` to lead to your server you need an **A record** — a rule of the form "name → IP address".

Open your domain's control panel (at the registrar, or wherever you delegated DNS) and create the record:

```text
Type:   A
Name:   airflow
Value:  SERVER_IP
TTL:    3600
```

The "Name" field usually takes only the subdomain — `airflow`, not `airflow.example.com`. Panels differ; if in doubt, look at how the existing records are written.

Changes do not propagate instantly — it takes anywhere from a few minutes to a few hours. To check that the record has taken effect, **on your computer**:

```bash
nslookup airflow.example.com
```

The answer should contain your server's IP address. While it still shows an old address or an error, it is too early to request a certificate: Let's Encrypt verifies domain ownership by reaching that same address.

## Step 7. Create the project directory

**On the server**, create the folder that will hold every file of the installation:

```bash
mkdir -p ~/airflow
cd ~/airflow
```

Every command from here on runs **in this directory**. If you disconnect and come back, run `cd ~/airflow` again — otherwise Docker Compose will not find the configuration file and will say `no configuration file provided`.

## Step 8. Download the official configuration file

The Airflow developers publish a ready-made container description for every version. Let us download it — this will be the foundation we do not rewrite.

**On the server, in `~/airflow`:**

```bash
curl -LfO 'https://airflow.apache.org/docs/apache-airflow/3.3.1/docker-compose.yaml'
```

Note the version number in the URL itself. There is no link to the "latest" version here, and that is deliberate: you always know exactly which file you downloaded, and upgrading becomes a conscious act rather than a surprise.

Check that the file arrived:

```bash
ls -l docker-compose.yaml
```

Now create the directories Airflow expects to find beside it:

```bash
mkdir -p ./dags ./logs ./plugins ./config
```

What lives in them:

- **`dags`** — your DAG files in Python. This is the only folder you will be looking into constantly.
- **`logs`** — task execution logs. They grow over time; we will come back to that.
- **`plugins`** — extensions, if you ever need them.
- **`config`** — a settings file, if you prefer that to environment variables.

These folders are mounted into the containers, so a DAG file placed in `dags` on the server becomes visible to Airflow.

## Step 9. One edit in the official file

In the file you downloaded, the Airflow interface is published outward by the line `- "8080:8080"`. That means "accept connections on port 8080 of the server on every network interface" — that is, from anywhere on the internet, unencrypted and before any authentication.

Fix it with a single substitution. **On the server, in `~/airflow`:**

```bash
sed -i 's|^      - "8080:8080"$|      - "127.0.0.1:8080:8080"|' docker-compose.yaml
```

Check that the substitution worked:

```bash
grep -n '8080:8080' docker-compose.yaml
```

Expected result: one line with the address `127.0.0.1` in front of the port:

```text
126:      - "127.0.0.1:8080:8080"
```

`127.0.0.1` means "this server, from the inside". The port stays reachable on the machine itself (handy for diagnostics), but nothing can connect to it from outside.

> **Why this is the only edit, and why it cannot be done differently.** Every other change will go into a separate file that Docker Compose lays over the main one. Publishing a port cannot be undone that way: when files are merged, port lists are **added together**, not replaced, and the line `8080:8080` would stay. So we edit it in place — but only this one line.
>
> This also explains why a firewall alone is not enough. UFW does not filter ports published by Docker: Docker adds its own rules that bypass it. A port published on every interface stays open even while UFW confidently reports `Status: active`.

## Step 10. Create the secrets file

Airflow is configured through environment variables. We will collect them in a `.env` file, which Docker Compose reads automatically.

Five values must be random:

- **`FERNET_KEY`** — the key Airflow uses to **encrypt passwords to your databases and services** stored under Connections. Lose the key and you lose access to those passwords.
- **`AIRFLOW__API_AUTH__JWT_SECRET`** — the key that signs internal tokens. In the official file it has the default value `airflow_jwt_secret`, which is to say a publicly known one.
- **`POSTGRES_PASSWORD`** — the database password. In the official file it is the string `airflow`.
- **`_AIRFLOW_WWW_USER_USERNAME`** and **`_AIRFLOW_WWW_USER_PASSWORD`** — the administrator account. By default `airflow` / `airflow`.

Let us generate the whole file with one command so that nothing has to be invented by hand. **On the server, in `~/airflow`:**

```bash
DOMAIN=airflow.example.com

cat > .env <<EOF
AIRFLOW_UID=$(id -u)
AIRFLOW_DOMAIN=${DOMAIN}

FERNET_KEY=$(openssl rand -base64 32 | tr '+/' '-_')
AIRFLOW__API_AUTH__JWT_SECRET=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -hex 24)

_AIRFLOW_WWW_USER_USERNAME=admin
_AIRFLOW_WWW_USER_PASSWORD=$(openssl rand -base64 18 | tr -d '/+=')
EOF

chmod 600 .env
```

Before running it, replace `airflow.example.com` in the first line with your own domain. Nothing else needs changing.

Look at the result and **save it to a password manager straight away** — you will not see the administrator password anywhere else:

```bash
cat .env
```

Let us go through what happened.

**`AIRFLOW_UID=$(id -u)`** substitutes your numeric user id. The containers write logs into the `logs` folder on the server, and without this variable the files would belong to `root` and you would not be able to read them.

**`FERNET_KEY` is generated in a particular way.** Airflow requires a key in Fernet format: 32 random bytes in url-safe base64. A plain `openssl rand -base64 32` produces `+` and `/`, which are not allowed in that format, so `tr '+/' '-_'` replaces them with permitted ones. That way the key is produced without installing Python on the server.

**The other secrets are hexadecimal strings.** They contain no characters that could break the parsing of a database connection string.

**`chmod 600`** closes the file to everyone but its owner.

| Variable | What it does |
|---|---|
| `AIRFLOW_UID` | The user id the containers write files as. |
| `AIRFLOW_DOMAIN` | Your domain. From here it reaches the Airflow settings. |
| `FERNET_KEY` | The encryption key for passwords under Connections. |
| `AIRFLOW__API_AUTH__JWT_SECRET` | Signs the tokens Airflow components use to talk to each other. |
| `POSTGRES_PASSWORD` | The database password. |
| `_AIRFLOW_WWW_USER_*` | The administrator login and password, created during initialisation. |

## Step 11. Describe your changes in a separate file

Docker Compose can lay one file over another: if you put a `docker-compose.override.yaml` next to `docker-compose.yaml`, it reads both and merges them. Our changes will live in the second file, leaving the official one untouched — so upgrading comes down to downloading a new version.

**On the server, in `~/airflow`:**

```bash
nano docker-compose.override.yaml
```

Paste the text below (Ctrl+Shift+V in most terminals, Cmd+V on macOS), save with **Ctrl+O** and Enter, exit with **Ctrl+X**.

```yaml
x-limits: &limits
  resources:
    limits:
      memory: 2g

x-tuning: &tuning
  AIRFLOW__CORE__LOAD_EXAMPLES: 'false'
  AIRFLOW__API__BASE_URL: https://${AIRFLOW_DOMAIN}
  FORWARDED_ALLOW_IPS: '*'
  AIRFLOW__DATABASE__SQL_ALCHEMY_CONN: postgresql+psycopg2://airflow:${POSTGRES_PASSWORD}@postgres/airflow
  AIRFLOW__CELERY__RESULT_BACKEND: db+postgresql+psycopg2://airflow:${POSTGRES_PASSWORD}@postgres/airflow

services:
  airflow-apiserver:
    command: api-server --proxy-headers
    environment: *tuning
    deploy: *limits
  airflow-scheduler:
    environment: *tuning
    deploy: *limits
  airflow-dag-processor:
    environment: *tuning
    deploy: *limits
  airflow-worker:
    environment: *tuning
    deploy: *limits
  airflow-triggerer:
    environment: *tuning
    deploy: *limits
  airflow-init:
    environment: *tuning

  postgres:
    environment:
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    deploy:
      resources:
        limits:
          memory: 1g

  redis:
    deploy:
      resources:
        limits:
          memory: 512m
```

Let us go through it line by line, because every line here fixes something.

**`x-tuning` and `*tuning`** are a way of not repeating the same list six times. The block anchored as `&tuning` describes a set of variables, and `*tuning` inserts it into each Airflow service. The variables do not replace the official file's settings wholesale — they are layered on top: matching names are taken from our file, the rest stay as they were.

**`AIRFLOW__CORE__LOAD_EXAMPLES: 'false'`** turns off the fifty-odd demonstration DAGs. With them, the interface on first login looks as though you already have an estate to manage, and finding your own DAG among them is hard.

**`AIRFLOW__API__BASE_URL`** tells Airflow its own public address. Without it, it cannot build correct links — it physically does not know which domain it is being opened under.

**`command: api-server --proxy-headers`** is the key line for working behind a reverse proxy. The flag lets api-server trust the `X-Forwarded-Proto` and `X-Forwarded-For` headers that Nginx sets. Without it Airflow believes the request arrived over plain HTTP and breaks navigation between pages.

**`FORWARDED_ALLOW_IPS: '*'`** is the other half of that setting. Airflow does not trust proxy headers from just anyone, only from trusted addresses, and by default there is one: `127.0.0.1`. Nginx runs on the server, but its request reaches the container through the Docker network and appears inside not as `127.0.0.1` but as the Docker gateway address, which is not known in advance. Hence trusting everyone. It sounds alarming, and it is safe precisely because of what we did in step 9: nothing from outside can connect to api-server, and the only thing that can send those headers is our own Nginx.

**`x-limits` and `deploy: *limits`** set a memory ceiling per container. The point is not thrift but failure isolation: without a ceiling, one task that pulls too much into memory eats all the memory on the server, and the kernel kills not the culprit but whoever is handy — usually PostgreSQL, with the whole run history in it. With a ceiling the kernel stops exactly the container that ran away, and the official file's `restart: always` brings it back. This is an upper bound, not a reservation.

**The two lines with the database address** substitute our random password for the string `airflow` from the official file. Below, in the `postgres` service, the same password is given to the database itself — the values must match, which is why both come from one variable.

## Step 12. Install Nginx and turn on HTTPS

HTTPS is encryption of the traffic between the browser and the server. Without it the password from the login page travels the network in clear text.

The arrangement is this: **Nginx** accepts requests from the internet on ports 80 and 443, answers over HTTPS and forwards them to local port 8080, which we bound to `127.0.0.1` in step 9. The certificate is issued by **Let's Encrypt**: it verifies that the domain is yours by connecting to it on port 80. So the DNS record from step 6 must be in place and ports 80 and 443 must be open.

First, make sure the two Docker configuration files agree with each other:

```bash
docker compose config -q
```

Silence means there are no errors. If the command printed something, it is a typo in the YAML — most often broken indentation: in this format indentation is significant, and a tab instead of spaces breaks the parse.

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

Expected result: the word `active`.

### Describe the site

```bash
sudo nano /etc/nginx/sites-available/airflow
```

Paste this, replacing `airflow.example.com` with your domain:

```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen 80;
    listen [::]:80;
    server_name airflow.example.com;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_redirect off;

        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_set_header Upgrade    $http_upgrade;
        proxy_set_header Connection $connection_upgrade;

        # A year during which the browser will not try plain HTTP for this domain.
        add_header Strict-Transport-Security "max-age=31536000" always;

        # Parsing a large DAG and opening a long log take time.
        proxy_read_timeout 300s;
    }
}
```

Save (**Ctrl+O**, Enter) and exit (**Ctrl+X**).

What matters here, because nearly every line fixes a specific failure:

**The four `proxy_set_header` lines** are mandatory. `X-Forwarded-Proto` in particular tells Airflow that the outside connection is encrypted; without it the interface considers itself served over HTTP and bounces you back to the login form after signing in. That is the very header for which we added `--proxy-headers` and `FORWARDED_ALLOW_IPS` in step 11: one does not work without the other.

**The `map` block and the `Upgrade`/`Connection` pair** are needed for websockets: the Airflow interface streams the log of a running task over them. Without them the log page opens but does not update as you watch. The Airflow documentation recommends this construction for running behind a reverse proxy; the `map` block must sit **outside** `server`, which is why it comes first in the file.

**`proxy_redirect off`** stops Nginx from rewriting addresses in responses: Airflow builds them itself from `AIRFLOW__API__BASE_URL`.

**`Strict-Transport-Security`** is the header with which the server tells the browser: "for the next year, come to me over HTTPS only". It closes the window in which a first `http://` request can still be intercepted and tampered with before our redirect fires. The promise has to be kept: until the header expires you cannot move the domain back to plain HTTP — the browser will refuse. The `includeSubDomains` parameter is deliberately absent: it would extend the same requirement to every subdomain, including ones that may have no certificate.

Enable the site and disable the placeholder:

```bash
sudo ln -s /etc/nginx/sites-available/airflow /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
```

Check the configuration before restarting:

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

### Issue the certificate

Certbot obtains a certificate from Let's Encrypt, and the Nginx plugin writes it into the configuration for you — no TLS block by hand.

```bash
sudo apt install -y certbot python3-certbot-nginx
```

Issue the certificate, substituting your domain and email:

```bash
sudo certbot --nginx -d airflow.example.com --agree-tos -m YOUR_EMAIL --redirect --no-eff-email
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

Success looks like the line `Successfully received certificate`.

### Confirm that renewal is set up

**Do not add a cron job** — the package already brought a systemd timer:

```bash
systemctl list-timers certbot.timer
```

It fires twice a day and renews the certificate only when fewer than thirty days remain. Check that renewal will actually work:

```bash
sudo certbot renew --dry-run
```

Success is the line `Congratulations, all simulated renewals succeeded`.

> **Why a separate cron job only does harm.** The original version of this material suggested adding `0 2 * * * certbot renew` to `crontab`. It duplicates a timer that already runs: the package installs both `certbot.timer` and the file `/etc/cron.d/certbot`, and that file itself checks `! -d /run/systemd/system`, so on any modern Ubuntu — that is, on a system with systemd — it does nothing at all. A hand-written job bypasses that check and runs blind: its output goes to the local user's mailbox, which nobody reads, and you find out about a failed renewal from your visitors.

## Step 13. Initialise the database

The database is still empty. Let us create its structure and the administrator account.

**On the server, in `~/airflow`:**

```bash
docker compose up airflow-init
```

The command downloads the images — a few minutes and around two gigabytes of traffic — then starts PostgreSQL and Redis, creates the tables and sets up an administrator with the login and password from your `.env`.

Expected result: a line at the end of the output about completion and a return to the prompt:

```text
airflow-init-1 exited with code 0
```

Code `0` means "finished without errors". Any other code is a reason to read the output above; most often the cause is a shortage of memory.

## Step 14. Start Airflow

**On the server, in `~/airflow`:**

```bash
docker compose up -d
```

The `-d` flag starts the containers in the background: they keep running after you disconnect and come back by themselves after the server reboots.

The first start takes two or three minutes. Look at the result:

```bash
docker compose ps
```

Expected result: every service in the `Up` state, most of them additionally `(healthy)`:

```text
NAME                            STATUS
airflow-airflow-apiserver-1     Up 2 minutes (healthy)
airflow-airflow-dag-processor-1 Up 2 minutes (healthy)
airflow-airflow-scheduler-1     Up 2 minutes (healthy)
airflow-airflow-triggerer-1     Up 2 minutes (healthy)
airflow-airflow-worker-1        Up 2 minutes (healthy)
airflow-postgres-1              Up 2 minutes (healthy)
airflow-redis-1                 Up 2 minutes (healthy)
```

The exact names depend on the Docker Compose version. What matters is that no service shows `Exited` or `Restarting`. The `airflow-init` container will not be in the list — it ran once and finished, which is by design.

## Step 15. Make sure it works

Let us check along the chain, from the application to the browser.

**Airflow answers from inside.** On the server:

```bash
docker compose exec airflow-apiserver curl -sS http://localhost:8080/api/v2/monitor/health
```

Expected result: JSON in which the scheduler and the other components report the state `healthy`. If you get it, Airflow is alive and any remaining problems are in the network or the certificate.

**The domain points at the server.** On your computer:

```bash
nslookup airflow.example.com
```

The answer should contain your server's IP address.

**HTTPS works.** On your computer:

```bash
curl -I https://airflow.example.com/
```

Expected result: a line with status `200` or `30x`. A certificate error means Certbot did not finish its job: go back to step 12 and read its output.

**The redirect from HTTP is in place.** On your computer:

```bash
curl -I http://airflow.example.com
```

Expected result: status `308` or `301` and a `Location` header starting with `https://`.

**Data survives a restart.** On the server:

```bash
docker compose restart
docker compose ps
```

## Step 16. First login

Open `https://airflow.example.com` in a browser.

The login is `admin` and the password is the value of `_AIRFLOW_WWW_USER_PASSWORD` from your `.env`. If you did not save it, you can look it up:

```bash
grep _AIRFLOW_WWW_USER_PASSWORD ~/airflow/.env
```

The DAG list will be empty — we turned the examples off on purpose. That is expected, not a sign of breakage.

![The Apache Airflow 3.3 login form](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/SiCV9WrNtMOX4Ncqjl_Xfw.webp)

*The Airflow 3.3 login form. If you see it at your own address with a padlock in the address bar, the domain, the certificate and the reverse proxy are all configured correctly.*

It is worth changing the administrator password to your own in the profile section; leave the line in `.env` as it is, since it is only used during the initial setup.

## Step 17. Verify the system with a real DAG

An interface that opens does not yet prove that Airflow works: the interface is served by `api-server`, while tasks are executed by entirely different processes. Let us check them with a real task.

**On the server:**

```bash
nano ~/airflow/dags/healthcheck.py
```

Paste:

```python
from datetime import datetime

from airflow.sdk import DAG
from airflow.providers.standard.operators.bash import BashOperator

with DAG(
    dag_id="healthcheck",
    description="Verifies that the installation works",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["service"],
) as dag:
    BashOperator(
        task_id="say_hello",
        bash_command="echo 'Airflow works'; date",
    )
```

A couple of notes on the code. `schedule=None` means "does not start on its own" — a DAG like that is triggered by hand, which is what we want now. `catchup=False` stops Airflow from backfilling every run since the start date: without that flag it would try to work through the intervals it "missed".

Note the imports: `airflow.sdk` and `airflow.providers.standard` are the Airflow 3 API. Guides written for version 2 use different paths (`airflow.operators.bash`), and code copied from them will not work in version 3.

Save the file (**Ctrl+O**, Enter, **Ctrl+X**) and wait about half a minute: the `dags` folder is scanned by a separate `dag-processor` process, so a new file does not appear instantly.

Refresh the page in the browser — the `healthcheck` DAG should appear in the list. Enable it with the toggle on the left and start it with the run button on the right.

![The DAG list in Airflow with a successful run](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/dlSj-_c1uZgqf_nEXWv_yg.webp)

*The DAG list after a run: the DAG is enabled and the latest run carries a green mark. There are no demonstration DAGs beside it — we turned them off in step 11.*

Success looks like this: the `say_hello` task turns green, and its logs (click the task → Logs) contain the line `Airflow works` and the current date. That means every link in the chain is sound: `dag-processor` read the file, `scheduler` queued the task, `worker` ran it.

![The logs of a successfully completed Airflow task](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/XdEX9pOdXWVxCHHFgqOzvA.webp)

*This is what success looks like: the status "Success", the BashOperator, and in the logs the line `Airflow works`, the date and `Command exited with return code 0`.*

If the DAG does not appear or the task stays grey, see the troubleshooting section below.

## Your own libraries (optional)

Sooner or later a DAG will need a library that is not in the Airflow image. The right way is to build your own image on top of the official one.

The official file has a `_PIP_ADDITIONAL_REQUIREMENTS` variable that installs packages at every start. The Airflow developers warn plainly that it is only good for a quick check: the packages are reinstalled every time a container starts, start-up slows down, and if the package repository is unreachable the system simply does not come up. For permanent use you build an image.

**On the server, in `~/airflow`**, list the packages you need:

```bash
cat > requirements.txt <<EOF
pandas
requests
apache-airflow-providers-postgres
EOF
```

Create the image description:

```bash
cat > Dockerfile <<EOF
FROM apache/airflow:3.3.1

COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir -r /requirements.txt
EOF
```

The installation runs as the `airflow` user rather than `root` — in the official image that is a requirement, otherwise the packages end up in the wrong environment.

Now tell Compose to use your own image. Open the override file:

```bash
nano docker-compose.override.yaml
```

and bring the beginning of each Airflow service to this shape (one shown as an example):

```yaml
  airflow-apiserver:
    build: .
    image: airflow-local:3.3.1
    command: api-server --proxy-headers
    environment: *tuning
    deploy: *limits
```

The `build: .` and `image: airflow-local:3.3.1` lines have to be added to all six Airflow services: `airflow-apiserver`, `airflow-scheduler`, `airflow-dag-processor`, `airflow-worker`, `airflow-triggerer`, `airflow-init`. The identical name in `image` makes Compose build the image once and reuse it.

Build and restart:

```bash
docker compose build
docker compose up -d
```

Check that the library is available:

```bash
docker compose exec airflow-scheduler python -c "import pandas; print(pandas.__version__)"
```

## What to do when it does not work

### The site does not open

Check in order. Does the domain point at the server — **on your computer**:

```bash
nslookup airflow.example.com
```

Are the ports open — **on the server**:

```bash
sudo ufw status
```

Is Nginx working — **on the server**:

```bash
systemctl is-active nginx
sudo nginx -t
sudo tail -n 30 /var/log/nginx/error.log
```

### A certificate error

```bash
sudo certbot certificates
sudo tail -n 50 /var/log/letsencrypt/letsencrypt.log
```

Common causes:

- **DNS has not propagated yet** — Let's Encrypt cannot find your server by its domain. Wait for `nslookup` to return the right answer and repeat the issue: `sudo certbot --nginx -d airflow.example.com`.
- **Port 80 is closed or taken.** The ownership check goes through it. See who is listening: `sudo ss -tlnp | grep ':80'`. It should be `nginx`; if it is Apache, stop it: `sudo systemctl disable --now apache2`.
- **The issuance rate limit was hit.** Usually the result of repeated attempts in a loop. Debug with the `--dry-run` flag, which does not consume the limit.

### Error 502 Bad Gateway

Nginx is running but gets no answer from Airflow:

```bash
docker compose ps
docker compose logs --tail=100 airflow-apiserver
```

If `airflow-apiserver` is restarting, read the logs — the reason will be there. If it has only just started, wait a minute: the first start is not instant.

### The login page bounces back to itself and the buttons do nothing

A classic sign that Airflow does not know about the proxy. Check that the `airflow-apiserver` service in `docker-compose.override.yaml` has `command: api-server --proxy-headers`, and that the variables block contains `FORWARDED_ALLOW_IPS` and `AIRFLOW__API__BASE_URL` with your domain and the `https://` scheme. Check as well that the Nginx `location` block contains `proxy_set_header X-Forwarded-Proto $scheme`. After fixing it:

```bash
docker compose up -d
sudo systemctl reload nginx
```

### Containers crash or fail to start, with nothing intelligible in the logs

With Airflow the first suspect is memory. **On the server:**

```bash
free -h
docker stats --no-stream
```

Airflow needs at least 4 GB for its own containers. With less, the system kills processes, and it looks like random crashes. To confirm directly:

```bash
sudo dmesg -T | grep -i "killed process" | tail -5
```

Lines about killed processes confirm a memory shortage. The fix is more memory on the server. As a stopgap you can shut down a component you do not use (`triggerer`, if you have no deferred tasks), but that treats the symptom.

### The DAG does not appear in the interface

- **Wait.** The folder is scanned by `dag-processor`, and a pass can take tens of seconds.
- **An error in the file.** A file with a Python syntax error fails silently. Check it:

  ```bash
  docker compose exec airflow-dag-processor python /opt/airflow/dags/healthcheck.py
  ```

  The command prints nothing on success and shows the error if there is one.
- **Airflow 2 imports.** Code with `from airflow.operators.bash import BashOperator` does not work in version 3 — it needs `airflow.providers.standard.operators.bash`.
- **The processor's logs:**

  ```bash
  docker compose logs --tail=100 airflow-dag-processor
  ```

### A task hangs forever in the queued state

The task is queued but there is nobody to pick it up. Check the worker:

```bash
docker compose ps airflow-worker
docker compose logs --tail=100 airflow-worker
```

If the worker is alive and tasks still queue, the connection to Redis is the usual culprit:

```bash
docker compose exec redis redis-cli ping
```

The expected answer is `PONG`.

### Connections will not open, or disappeared after a reinstall

The `FERNET_KEY` changed. Passwords to external systems are stored in the database encrypted with it, and with the old database and a new key they cannot be decrypted. Restore the previous key from a backup of `.env` and access comes back. If the key is lost for good, the connections have to be created again.

### Out of disk space

```bash
df -h
du -sh ~/airflow/logs
```

Airflow logs grow quickly — that is its normal behaviour, since every run of every task writes its own file. To delete old ones:

```bash
find ~/airflow/logs -type f -name '*.log' -mtime +30 -delete
```

Old images left over from upgrades also take space:

```bash
docker image prune -a
```

### Files in logs belong to root and cannot be read

The `AIRFLOW_UID` variable was not set. Check `grep AIRFLOW_UID ~/airflow/.env` — it should hold your number from `id -u`, not be empty. Fix the ownership:

```bash
sudo chown -R $(id -u):0 ~/airflow/logs ~/airflow/dags ~/airflow/plugins ~/airflow/config
```

## Upgrading

**Take a backup first** — an upgrade changes the database structure, and there is no way back without one.

Check the [list of releases](https://github.com/apache/airflow/releases) for the new version and what changed in it. Airflow is a large system, and major upgrades sometimes require changes to your DAGs; the release notes are worth reading rather than skimming.

**On the server, in `~/airflow`**, download the configuration file of the new version, substituting its number:

```bash
curl -LfO 'https://airflow.apache.org/docs/apache-airflow/3.3.2/docker-compose.yaml'
```

Repeat the single edit from step 9 — the file is new, after all:

```bash
sed -i 's|^      - "8080:8080"$|      - "127.0.0.1:8080:8080"|' docker-compose.yaml
grep -n '8080:8080' docker-compose.yaml
```

Your `docker-compose.override.yaml` needs no changes — that is exactly what it was created for.

Pull the new images, apply the database structure changes and start:

```bash
docker compose pull
docker compose up airflow-init
docker compose up -d
```

Check:

```bash
docker compose ps
curl -I https://airflow.example.com/
```

**What happens to the data.** Run history, connections and users live in the database and survive the upgrade. DAGs live in the `dags` folder on the server and are not touched at all.

**How to roll back.** Download the configuration file of the previous version, repeat the port edit and run `docker compose up -d`. If the new version has already changed the database structure, a dependable rollback means restoring from a backup.

The system itself is worth updating at least once a month:

```bash
sudo apt update && sudo apt upgrade -y
```

## Backups

A Docker volume is not a backup: it sits on the same disk of the same server.

A complete Airflow backup has three parts:

1. **A database dump** — run history, connections, users, variables.
2. **The `.env` file** — without `FERNET_KEY` the Connections in the dump will not decrypt.
3. **The `dags` folder** — your code. Best kept in a git repository, in which case it backs itself up.

### Taking a backup

**On the server, in `~/airflow`:**

```bash
docker compose exec -T postgres pg_dump -U airflow -Fc airflow > airflow-$(date +%F).dump
```

Check that the file is not empty:

```bash
ls -lh airflow-*.dump
```

**Copy the backup off the server. On your computer:**

```bash
scp deploy@SERVER_IP:~/airflow/airflow-*.dump ~/backups/
scp deploy@SERVER_IP:~/airflow/.env ~/backups/
```

The `.env` file holds every secret — keep it where you keep passwords.

### Setting up a daily backup

**On the server**, create a script:

```bash
nano ~/airflow/backup.sh
```

Paste:

```bash
#!/bin/bash
set -euo pipefail

BACKUP_DIR="$HOME/airflow-backups"
mkdir -p "$BACKUP_DIR"

cd "$HOME/airflow"
docker compose exec -T postgres pg_dump -U airflow -Fc airflow \
  > "$BACKUP_DIR/airflow-$(date +%F).dump"

find "$BACKUP_DIR" -name 'airflow-*.dump' -mtime +14 -delete
```

Make it executable and test it:

```bash
chmod +x ~/airflow/backup.sh
~/airflow/backup.sh && ls -lh ~/airflow-backups/
```

Add it to the schedule:

```bash
crontab -e
```

On the first run the system asks which editor to use — choose `nano`. Add the line:

```text
30 3 * * * /home/deploy/airflow/backup.sh >> /home/deploy/airflow-backups/backup.log 2>&1
```

A backup will be taken every night at 3:30, with the output written to a log so that you can confirm the job ran.

### Restoring from a backup

**On the server, in `~/airflow`**, stop Airflow but leave the database running:

```bash
docker compose stop airflow-apiserver airflow-scheduler airflow-dag-processor airflow-worker airflow-triggerer
```

Load the dump:

```bash
docker compose exec -T postgres pg_restore -U airflow -d airflow --clean --if-exists < airflow-2026-09-07.dump
```

Substitute your own file name. Start it back up:

```bash
docker compose up -d
```

If you are restoring onto a new server, put the saved `.env` next to it with the same `FERNET_KEY`, or the connections will not decrypt.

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

Nobody checks this by hand every day, so set up an **external uptime check** — any monitoring service that hits an address once a minute and tells you when it stops answering. What matters is that the check comes from outside: it notices a crashed application, a dead server and an expired certificate alike.

The address to check: `https://airflow.example.com/api/v2/monitor/health`.

### Copies that live off the server

In the backup section the copies land on the same disk. For production that is not enough: a disk failure or losing access to the server takes the data and the backups together.

The right arrangement is to **pull the copies from another machine** rather than push them from the server. The difference is fundamental: the server holds no credentials for the backup store, so an attacker who takes the server cannot wipe the archive. On a backup machine or your workstation:

```bash
rsync -az --delete deploy@SERVER_IP:~/airflow-backups/ ~/airflow-offsite/
```

Schedule that command where it runs. If you have no second machine, object storage with a key that lacks delete permission works too.

**Test restores on a schedule, not by accident.** A copy you have never restored from is an assumption, not a backup. Once a quarter, restore the dump onto a separate machine and confirm the data is there.

### What this design gives you, and what it does not

It gives you: a closed perimeter, encrypted traffic, automatic certificate renewal, a memory ceiling per container, log rotation, automatic system security updates, SSH brute-force protection and a tested restore procedure. That is enough for one team to run this in production.

What it does not give you is **high availability**. Everything runs on a single machine: if it dies, the service stops, and recovery means rebuilding on a new server from a backup. If downtime is unacceptable, the design changes fundamentally — the database moves to a separate node with a replica, the application runs as several instances behind a load balancer, and Docker Compose gives way to an orchestrator. That is a different guide and a different budget.

## Verification checklist

- [ ] Server created: Ubuntu LTS, at least 4 GB of RAM
- [ ] User `deploy` created with sudo rights
- [ ] SSH key login works
- [ ] Password login and root login disabled
- [ ] Firewall enabled; only 22, 80 and 443 open
- [ ] fail2ban installed and watching SSH
- [ ] Automatic security updates enabled
- [ ] Docker installed, `docker compose version` answers
- [ ] Docker log rotation configured in daemon.json
- [ ] Domain A record points at the server IP
- [ ] Official `docker-compose.yaml` downloaded with a version number
- [ ] Port 8080 bound to 127.0.0.1, verified with grep
- [ ] `.env` created, permissions 600, secrets random
- [ ] Secrets saved in a password manager
- [ ] `docker-compose.override.yaml` created, `docker compose config -q` is silent
- [ ] Memory limits set on the containers
- [ ] Nginx configuration created, `nginx -t` passes
- [ ] Certificate issued, `certbot renew --dry-run` succeeds
- [ ] `airflow-init` finished with code 0
- [ ] `docker compose ps`: all services Up, key ones healthy
- [ ] The health endpoint answers from inside the container
- [ ] `https://` opens with a valid certificate
- [ ] `http://` redirects to `https://`
- [ ] Administrator logged in, password changed
- [ ] The test DAG appeared, ran and turned green
- [ ] External uptime check configured
- [ ] Backups are pulled to another machine, restore tested

## What we ended up with

Apache Airflow 3.3 is running on the server, reachable at your domain over HTTPS with a certificate that renews itself.

The perimeter is closed: only SSH and the Nginx web ports are visible from the internet. The Airflow interface is bound to a local address, and the database and the queue live on the internal Docker network, unreachable from outside as a matter of design.

The secrets are random: neither the `airflow` password nor the `airflow_jwt_secret` key from the official example is left anywhere in the system. Passwords to external systems are encrypted with your own Fernet key.

The official configuration file stayed untouched, with every change in a separate file beside it — so upgrading comes down to downloading a new version and running one command. There is a backup with a tested restore procedure, and a live DAG that proved the whole chain works.

What remains is what this was all for: putting your own pipelines into the `dags` folder.

---

*Verified in September 2026 against Apache Airflow 3.3.1, Ubuntu 24.04 LTS, Docker Compose v2, PostgreSQL 16, Nginx and Certbot with the Nginx plugin.*
