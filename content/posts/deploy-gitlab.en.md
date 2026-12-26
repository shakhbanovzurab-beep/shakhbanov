---
title: "Installing GitLab with CI/CD"
slug: deploy-gitlab
post: deploy-gitlab
locale: en
lead: "GitLab CE 19.3 on your own server, production-ready: Docker Compose, built-in HTTPS, a CI/CD runner on a separate machine, backups with the encryption key and the right upgrade path."
seo_title: "Installing GitLab in Docker with CI/CD setup — guide 2026"
seo_description: "How to deploy GitLab CE on your own server: Docker Compose, HTTPS, GitLab Runner, a first pipeline, backups and safe upgrades."
seo_keywords: "gitlab, install gitlab, gitlab docker, gitlab ci cd, gitlab runner, deploy gitlab, self-hosted gitlab"
og_title: "GitLab on your own server: from a bare machine to a running pipeline"
og_description: "A complete guide to installing GitLab CE 19.3 and setting up CI/CD: containers, HTTPS, a runner, a first pipeline, backups and upgrades."
updated: 2026-10-08
---

GitLab is where a team's code lives: repositories, change reviews, issues and the build pipeline. You can rent it as a cloud service, or run it on your own server — in which case the source never leaves your infrastructure and there is no limit on users or private repositories.

In this guide we install **GitLab CE**, the free open-source edition, and take it all the way to working CI/CD: our own runner and a first pipeline that builds and checks the code on every change pushed.

This guide was verified in September 2026 against GitLab CE 19.3.1.

## Three things that break installations, up front

Before renting a server, there are three GitLab peculiarities worth knowing. None is obvious and each is expensive.

**GitLab is heavy.** The official requirements are 8 CPU cores and 16 GB of RAM as the baseline for a single node; 8 GB is allowed in memory-constrained environments. That is not "more is nicer" but the working minimum: inside the container live a Rails application, PostgreSQL, Redis, Sidekiq, Gitaly, Prometheus and its own Nginx. On the four gigabytes many guides suggest, GitLab starts and then falls over under the first real load.

**GitLab cannot be upgraded across versions.** It has required upgrade stops: from version 17.5 onward those are the `x.2`, `x.5`, `x.8` and `x.11` releases. You cannot jump from 18.3 straight to 19.3 — you have to pass the stops in order, each time waiting for the background migrations to finish. A `latest` tag in the configuration file turns upgrading into a lottery, which is why we pin the version.

**A GitLab backup does not contain the configuration.** The `gitlab-backup create` command saves the repositories and the database but not the configuration — and, more importantly, not the encryption key. Without the `gitlab-secrets.json` file a restored database is left with unreadable CI/CD variables and broken two-factor authentication. A copy without that file is not a backup.

## What we are going to do

We will take a clean Ubuntu server and bring it to the point where GitLab opens at an address like `https://gitlab.example.com` with a valid certificate, and a pipeline runs inside it: you push a change to the repository and the runner builds it.

The installation takes about two hours, twenty minutes of which GitLab simply spends starting up — that is normal, and there is a separate warning about it.

## What you will need

**Required:**

- **A server for GitLab** running Ubuntu 24.04 LTS or 26.04 LTS. Minimum 4 cores and 8 GB of RAM; for a team of more than five people take 8 cores and 16 GB. Disk from 60 GB, and it will grow with your repositories.
- **A second server for the runner** — the machine that will build the code. Two cores and 4 GB are enough. Why a separate one rather than the same machine is explained in the CI/CD step: it is a security requirement, not a preference.
- **A domain name** and access to its DNS settings.
- **A computer with a terminal** and **about two hours**.

**Not required:** experience with Linux, Docker or GitLab. Knowing git helps at the very end, when we get to the first pipeline.

## How it all fits together

```text
        Your browser                    git push
             │                              │
          Internet ─────────────────────────┤
             │                              │
   gitlab.example.com                       │
             │                              │
     ┌───────┴──────────────────────┐   ┌───┴────────────────────┐
     │  GitLab server               │   │  Runner server         │
     │                              │   │                        │
     │  :80 :443  bundled Nginx     │   │   gitlab-runner        │
     │      │     + Let's Encrypt   │◄──┤   picks up jobs        │
     │      ▼                       │   │        │               │
     │   Rails ── PostgreSQL        │   │        ▼               │
     │      ├──── Redis             │   │   Docker: the build    │
     │      ├──── Sidekiq           │   │                        │
     │      └──── Gitaly (git)      │   └────────────────────────┘
     │  :2222  git over SSH         │
     └──────────────────────────────┘
```

What each piece is:

- **The bundled Nginx.** GitLab brings its own web server and obtains a Let's Encrypt certificate itself. There is no need to put a second Nginx in front of it: that is an extra layer, another point of failure and a second place where the certificate has to be configured.
- **Rails, Sidekiq, PostgreSQL, Redis, Gitaly** are GitLab's internals. They live inside one container and are managed by its own configuration mechanism; you do not start them separately.
- **Port 2222** is where `git push` over SSH goes. Not 22, because that one is taken by your own access to the server — and because of that mismatch GitLab has to be told separately which port to show in repository addresses.
- **The runner server** is a separate machine that picks up jobs and runs the builds. It connects to GitLab rather than the other way round, so it needs no public address.

## Step 1. Rent a server

Any VPS provider will do. When creating the server, choose:

- **image** — Ubuntu Server 24.04 LTS or 26.04 LTS (LTS means long-term support with updates);
- **size** — from 2 cores and 4 GB of RAM;
- **disk** — 40 GB or more;
- **SSH key authentication**, if the provider offers the choice.

If the control panel offers a ready-made "Ubuntu with Docker preinstalled" image, skip it: we will install Docker ourselves, the official way, and will know exactly what is on the machine.

Once the server is created, the provider will show its **IP address** — four numbers separated by dots. You will need it shortly. Throughout this guide the server address is written as `SERVER_IP` and the domain as `gitlab.example.com`. Substitute your own values everywhere.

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
ssh-keygen -t ed25519 -C "gitlab-server"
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

A firewall decides which ports of the server can be reached from the internet. By default everything that listens is reachable, which is more than we need. We will leave four doors open: SSH for administration, 80 and 443 for the site and 2222 for git.

**On the server:**

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 2222/tcp
sudo ufw enable
```

The last command warns that the connection may drop — answer `y`. The `allow OpenSSH` rule is already in place, so your current session survives.

Check the result:

```bash
sudo ufw status
```

Expected result: allow rules for OpenSSH, 80, 443 and 2222, and the line `Status: active`.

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

For `gitlab.example.com` to lead to your server you need an **A record** — a rule of the form "name → IP address".

Open your domain's control panel (at the registrar, or wherever you delegated DNS) and create the record:

```text
Type:   A
Name:   gitlab
Value:  SERVER_IP
TTL:    3600
```

The "Name" field usually takes only the subdomain — `gitlab`, not `gitlab.example.com`. Panels differ; if in doubt, look at how the existing records are written.

Changes do not propagate instantly — it takes anywhere from a few minutes to a few hours. To check that the record has taken effect, **on your computer**:

```bash
nslookup gitlab.example.com
```

The answer should contain your server's IP address. While it still shows an old address or an error, it is too early to request a certificate: Let's Encrypt verifies domain ownership by reaching that same address.

## Step 7. Create the project directory

**On the server**, create the folder that will hold every file of the installation:

```bash
mkdir -p ~/gitlab
cd ~/gitlab
```

Every command from here on runs **in this directory**. If you disconnect and come back, run `cd ~/gitlab` again — otherwise Docker Compose will not find the configuration file and will say `no configuration file provided`.

## Step 8. Describe the GitLab container

**On the server, in `~/gitlab`:**

```bash
nano compose.yaml
```

Paste the text below, replacing `gitlab.example.com` with your domain and `YOUR_EMAIL` with your address (Ctrl+Shift+V to paste, **Ctrl+O** and Enter to save, **Ctrl+X** to exit):

```yaml
name: gitlab

services:
  gitlab:
    image: gitlab/gitlab-ce:19.3.1-ce.0
    hostname: gitlab.example.com
    restart: unless-stopped
    environment:
      GITLAB_OMNIBUS_CONFIG: |
        external_url 'https://gitlab.example.com'

        # GitLab obtains and renews the certificate itself.
        letsencrypt['enable'] = true
        letsencrypt['contact_emails'] = ['YOUR_EMAIL']

        # The port GitLab shows in repository addresses. It must match the one
        # published below, or the interface will offer a `git clone` on port 22,
        # where the system SSH daemon actually lives.
        gitlab_rails['gitlab_shell_ssh_port'] = 2222

        # On a small instance the bundled monitoring eats memory and nobody
        # reads it: it is not exposed anywhere.
        prometheus_monitoring['enable'] = false
    ports:
      - "80:80"
      - "443:443"
      - "2222:22"
    volumes:
      - ./config:/etc/gitlab
      - ./logs:/var/log/gitlab
      - ./data:/var/opt/gitlab
    shm_size: '256m'
```

Let us go through what matters.

**The version is pinned: `19.3.1-ce.0`.** GitLab's `latest` tag really is kept up to date — unlike many projects — and that is precisely what makes it dangerous here. A GitLab upgrade must pass through intermediate versions (there is a whole section on it below), and `latest` will one day jump over a required stop and leave you with a database that nothing can repair.

**`external_url` with the `https` scheme** is not cosmetic. GitLab derives both the addresses in its emails and the need to obtain a certificate from it. With `http` the built-in Let's Encrypt integration simply does not turn on.

**Port 2222 instead of 22.** Port 22 is taken by your own access to the server, so we publish git-over-SSH on 2222. The `gitlab_shell_ssh_port` line exists precisely so that the interface shows the right clone address. This is a common mistake in other guides: the port is published on 2222 while the setting is left at 22 — and every `git clone` command GitLab offers to copy fails.

**Three volumes.** `config` holds the settings and, crucially, the encryption key; `data` holds the repositories and the database; `logs` holds the logs. All three are directories next to `compose.yaml` rather than named volumes, which makes them easier to pick up in a backup.

**`shm_size: '256m'`** is the size of shared memory. The value comes from the official documentation; without it the PostgreSQL inside GitLab runs into Docker's 64 MB default and fails on heavy queries.

**There is deliberately no memory limit here.** In the other guides in this series each container gets a ceiling, but GitLab is the only container on the machine: there is nothing to protect it from, and if it eats all the memory it eats its own. Something else is worth doing instead — **turn swap off** if your provider enabled it: the official documentation warns plainly that swap causes severe degradation under load.

Check the file:

```bash
docker compose config -q
```

Silence means there are no errors.

## Step 9. Start GitLab and wait for it

**On the server, in `~/gitlab`:**

```bash
docker compose up -d
```

The image is about three gigabytes, so the first download takes a few minutes.

**What comes next requires patience.** On its first start GitLab sets up the database, generates keys, applies migrations and obtains a certificate. That takes between five and twenty minutes depending on the server, and throughout it the site answers with error 502. This is normal and does not mean anything is broken.

To watch what is happening:

```bash
docker compose logs -f gitlab
```

Press Ctrl+C to leave the log view; the container keeps running.

Readiness is easier to check by the container state:

```bash
docker compose ps
```

Expected result: status `Up` and, after a few minutes, the `(healthy)` mark:

```text
NAME             STATUS
gitlab-gitlab-1  Up 12 minutes (healthy)
```

While the brackets say `(health: starting)`, GitLab is still setting itself up. Wait for `(healthy)` before opening the site.

## Step 10. First login

Open `https://gitlab.example.com` in a browser. A padlock in the address bar is enough to tell you GitLab obtained the certificate on its own.

The administrator password was generated during the first start. **On the server:**

```bash
docker compose exec gitlab grep 'Password:' /etc/gitlab/initial_root_password
```

The login is `root`, and the password is in the command's output.

> **That file lives for 24 hours.** GitLab deletes `initial_root_password` a day after creating it. If you came back to the server later and the file is gone, reset the password from inside the container:
>
> ```bash
> docker compose exec -it gitlab gitlab-rake "gitlab:password:reset[root]"
> ```

Right after logging in, change the password to your own and store it in a password manager: **Admin → Overview → Users → root → Edit**.

While you are there, turn off open registration — otherwise strangers will have accounts in your GitLab within a week. **Admin → Settings → General → Sign-up restrictions**, clear the **Sign-up enabled** checkbox, then **Save changes**.

## Step 11. Verify that it works

**HTTPS and the redirect. On your computer:**

```bash
curl -I https://gitlab.example.com
curl -I http://gitlab.example.com
```

The first answer is `200`, the second `301` or `302` with a `Location` header starting with `https://`.

**Internal state. On the server:**

```bash
docker compose exec gitlab gitlab-ctl status
```

Expected result: a list of services, each with the word `run`. Lines saying `down` mean some part did not come up, and the name tells you where to look.

**Git over SSH.** Add your key in the interface: top-right corner → **Edit profile** → **SSH Keys** → **Add new key**, paste the contents of your `~/.ssh/id_ed25519.pub`. Then **on your computer**:

```bash
ssh -T -p 2222 git@gitlab.example.com
```

Expected result: a greeting like `Welcome to GitLab, @root!`. If the connection drops, check that port 2222 is open in the firewall on the server.

## Step 12. Set up a runner for CI/CD

GitLab does not build anything itself. It only stores the code and hands out jobs; the work is done by a **runner** — a separate program that asks GitLab "is there any work?" and runs the build on its own machine.

### Why the runner lives on a separate machine

This is the only place in the guide where I ask you to rent a second server, and there is a reason.

A runner that builds inside Docker gets access to the Docker socket on its machine. Access to that socket is equivalent to root: with it you can start a container with any directory of the host mounted into it. And a build job is described by a file in the repository — which means **anyone who can push a change to a project decides which commands the runner will execute**.

If the runner sits on the same server as GitLab, that chain ends badly: a developer who adds a line to the pipeline gains full access to the machine holding every team's repositories, the database and the encryption key. The official GitLab documentation recommends installing the runner on a machine separate from the GitLab instance.

A separate server breaks the chain: the worst outcome of abuse is damage to a machine that holds nothing but builds.

Every command from here on runs **on the second server**. Prepare it the same way as the first — steps 2 to 5 of this guide: user, keys, firewall, Docker. It needs no domain and no ports 80, 443 or 2222: the runner connects to GitLab itself and accepts no incoming connections.

### Create the runner in the GitLab interface

Runners used to be registered with a "registration token" shared across the whole instance. That is no longer how it is done: the method is deprecated and will be removed in GitLab 20.0. Now you first create the runner in the interface, and it issues an **authentication token** unique to that runner.

In the browser, as an administrator:

1. Top-right corner → **Admin**.
2. In the left sidebar, **CI/CD** → **Runners**.
3. Press **Create instance runner**.
4. Operating system — Linux. The **Tags** field can be left empty, but then tick **Run untagged jobs**, or the runner will never pick up a single job.
5. **Create runner**.

![The GitLab runner creation form](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/7OmnE80uGShpIsAC0x7cUA.webp)

*The runner creation form. The **Run untagged jobs** checkbox matters more than it looks: without it the runner will never pick up a job that has no tags.*

GitLab shows a token that looks like `glrt-...`. **Copy it immediately** — it is shown only once.

### Install the runner

**On the second server:**

```bash
sudo docker run -d --name gitlab-runner --restart always \
  -v /srv/gitlab-runner/config:/etc/gitlab-runner \
  -v /var/run/docker.sock:/var/run/docker.sock \
  gitlab/gitlab-runner:latest
```

The first volume stores the runner's settings; the second gives it access to Docker — the very access discussed above.

Register the runner, substituting your address and token:

```bash
sudo docker exec -it gitlab-runner gitlab-runner register \
  --non-interactive \
  --url "https://gitlab.example.com" \
  --token "glrt-PUT_THE_TOKEN_FROM_THE_UI_HERE" \
  --executor "docker" \
  --docker-image "alpine:latest"
```

What the flags mean:

| Flag | Meaning |
|---|---|
| `--non-interactive` | Ask no questions: every answer is supplied by the flags. |
| `--url` | The address of your GitLab. |
| `--token` | The authentication token from the interface. Not to be confused with the deprecated `--registration-token`. |
| `--executor "docker"` | Every job runs in its own container and leaves no traces on the machine. |
| `--docker-image` | The default image, used when a job does not name its own. |

Check that the runner is connected. Go back to **Admin → CI/CD → Runners**: it should appear in the list with a green mark. Or, on the second server:

![The GitLab runners list with a connected runner](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/qKjtdYzOuFLrPDUHQs_Pzw.webp)

*A connected runner looks like this: a green mark and the version details. A grey mark means the runner is registered but cannot reach GitLab.*

```bash
sudo docker exec gitlab-runner gitlab-runner list
```

## Step 13. The first pipeline

Let us test the whole chain, from `git push` to a built project.

In GitLab create a project: **New project** → **Create blank project**, name it `healthcheck`, clear the **Initialize repository with a README** checkbox, then **Create project**.

**On your computer**, assemble a minimal repository:

```bash
mkdir healthcheck && cd healthcheck
git init
git remote add origin ssh://git@gitlab.example.com:2222/root/healthcheck.git
```

Note the address: port 2222 and the `ssh://` scheme. This is exactly the address GitLab will show on the project page — because we set `gitlab_shell_ssh_port` in step 8.

Create the pipeline description:

```bash
nano .gitlab-ci.yml
```

Paste:

```yaml
stages:
  - test
  - build

# The default image for every job: without it the runner falls back to the one
# in its own settings, and behaviour starts depending on the machine.
default:
  image: python:3.13-slim

check:
  stage: test
  script:
    - python --version
    - echo "Tests would run here"

build:
  stage: build
  script:
    - echo "An artifact would be built here" > result.txt
    - cat result.txt
  artifacts:
    paths:
      - result.txt
    expire_in: 1 week
```

The file reads as follows: the pipeline has two stages, `test` and `build`, and they run in order — the second starts only once the first has passed. The `artifacts` section tells GitLab to keep the resulting file and offer it in the interface; `expire_in` keeps the disk from filling up with last year's build results.

Push it:

```bash
git add .gitlab-ci.yml
git commit -m "First pipeline"
git push -u origin main
```

Open the project in the browser and go to **Build** → **Pipelines**. The pipeline should appear immediately and turn green within seconds. Clicking a job shows its log — the Python version and your lines will be there.

Success means everything works: GitLab accepted the change, queued the job, the runner picked it up, ran it in a container and returned the result.

![The log of a GitLab CI job](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/mTR7uw2Az4rLDtRZIJwZIQ.webp)

*The job log: the runner pulled the image, ran the commands and returned `Job succeeded`. It also shows exactly which container the build ran in.*

![A successfully finished pipeline in GitLab](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/Maz9-9oh7pta3NTmhUcTAQ.webp)

*Success looks like this: the status «Passed» and one green circle per stage. The pipeline started on its own the moment the file reached the repository.*

If the pipeline hangs in the `pending` state and never starts, the runner cannot see it. Almost always the cause is tags: the job has none while the runner does not have **Run untagged jobs** enabled. Fix it in **Admin → CI/CD → Runners** → the pencil next to the runner → tick **Run untagged jobs**.

## What to do when it does not work

### The site answers 502

If less than twenty minutes have passed since the start, this is normal — GitLab is still setting itself up. Look at:

```bash
docker compose logs --tail=50 gitlab
docker compose ps
```

Wait for the `(healthy)` mark. If it does not appear within half an hour:

```bash
docker compose exec gitlab gitlab-ctl status
```

Services with the status `down` point at what failed to start. A common cause is a shortage of memory; see below.

### The certificate was not issued

```bash
docker compose exec gitlab cat /var/log/gitlab/lets-encrypt/*.log 2>/dev/null | tail -30
```

Check in order: `nslookup gitlab.example.com` from your computer returns the server's address; ports 80 and 443 are open (`sudo ufw status`); the scheme in `compose.yaml` is `https`, not `http`. After fixing it, re-read the configuration:

```bash
docker compose exec gitlab gitlab-ctl reconfigure
```

### `git clone` does not work although the site opens

Almost always a port mismatch. Check which port GitLab puts in repository addresses:

```bash
docker compose exec gitlab grep gitlab_shell_ssh_port /etc/gitlab/gitlab.rb
```

Check that the port is reachable from your computer:

```bash
ssh -T -p 2222 git@gitlab.example.com
```

A dropped connection means the port is closed: `sudo ufw allow 2222/tcp` on the server.

### Out of memory; GitLab keeps restarting

```bash
free -h
sudo dmesg -T | grep -i "killed process" | tail -5
```

Kill records confirm the shortage. GitLab will not live on 4 GB — that is a requirement, not a tuning preference. If you cannot add memory right now, disabling some bundled services in `GITLAB_OMNIBUS_CONFIG` buys time, but it is a postponement rather than a fix.

### The pipeline hangs in the pending state

The runner is not taking the job. Check in turn: the runner is registered and green in **Admin → CI/CD → Runners**; it has **Run untagged jobs** enabled, or the job's tags match the runner's. On the runner server:

```bash
sudo docker logs --tail=50 gitlab-runner
```

### A job fails with a Docker permission error

The runner cannot see the Docker socket. Check that `/var/run/docker.sock` was mounted at start:

```bash
sudo docker inspect gitlab-runner --format '{{range .Mounts}}{{.Source}} {{end}}'
```

### Out of disk space

```bash
df -h
du -sh ~/gitlab/data ~/gitlab/logs
```

Space goes to repositories, build artifacts and logs. Give artifacts a lifetime (`expire_in` in `.gitlab-ci.yml`), and let GitLab clear out old jobs itself: **Admin → Settings → CI/CD → Continuous Integration and Deployment**.

## Upgrading

This is the most dangerous section of the guide, and the place not to hurry.

**GitLab cannot be upgraded across versions.** It has required upgrade stops: from 17.5 onward those are the `x.2`, `x.5`, `x.8` and `x.11` releases. To get from 18.3 to 19.3 you have to pass 18.5, 18.8, 18.11, 19.2 and only then 19.3 — each time waiting for the background migrations to finish. Jumping over a stop leaves the database in a state with no supported way back.

You do not have to work the route out in your head: GitLab provides an [upgrade path calculator](https://gitlab-com.gitlab.io/support/toolbox/upgrade-path/) — give it your current and target versions and it lists the stops.

For each stop:

**1. Take a backup.** Mandatory; see the next section.

**2. Change the version in `compose.yaml`:**

```bash
nano compose.yaml
```

Replace the number in `image: gitlab/gitlab-ce:19.3.1-ce.0` with the next stop and save.

**3. Upgrade:**

```bash
docker compose pull
docker compose up -d
```

**4. Wait for the background migrations to finish.** This is the step most often skipped. In the interface: **Admin → Monitoring → Background Migrations**. While unfinished jobs remain there, you must not start the next stop.

**5. Check:**

```bash
docker compose exec gitlab gitlab-ctl status
curl -I https://gitlab.example.com
```

Only then move on to the next stop.

**Rolling back.** You can put the old image back, but the database has already been changed by the new version and the old code will not work with it. A real rollback is a restore from the backup taken before the upgrade. That is one more reason not to skip the first step.

Update the system separately and regularly:

```bash
sudo apt update && sudo apt upgrade -y
```

## Backups

GitLab's backups do not work the way people expect, and that is where data is lost.

**`gitlab-backup create` saves neither the configuration nor the encryption key.** It takes the repositories, the database, uploaded files and the registry — but not the `/etc/gitlab` directory. And that is where `gitlab-secrets.json` lives, holding the key that encrypts CI/CD variables and two-factor authentication secrets. Restore the database without that file and you get a GitLab that cannot decrypt its own data.

So a backup has two parts, and both are required.

### Taking a backup

**On the server, in `~/gitlab`:**

```bash
docker compose exec -T gitlab gitlab-backup create
```

The command runs for a few minutes and puts an archive into `~/gitlab/data/backups/` — a file named like `1757250000_2026_09_07_19.3.1_gitlab_backup.tar`.

The second part is the configuration and the keys:

```bash
tar czf ~/gitlab/config-$(date +%F).tar.gz -C ~/gitlab config
```

Check that both files exist and are not empty:

```bash
ls -lh ~/gitlab/data/backups/*.tar ~/gitlab/config-*.tar.gz
```

### A daily backup

```bash
nano ~/gitlab/backup.sh
```

Paste:

```bash
#!/bin/bash
set -euo pipefail

BACKUP_DIR="$HOME/gitlab-backups"
mkdir -p "$BACKUP_DIR"

cd "$HOME/gitlab"
docker compose exec -T gitlab gitlab-backup create

# GitLab writes its archive into its own directory; take the fresh one and
# the configuration next to it.
find data/backups -name '*_gitlab_backup.tar' -mtime -1 -exec cp {} "$BACKUP_DIR/" \;
tar czf "$BACKUP_DIR/config-$(date +%F).tar.gz" -C "$HOME/gitlab" config

find "$BACKUP_DIR" -type f -mtime +14 -delete
```

Make it executable, test it and schedule it:

```bash
chmod +x ~/gitlab/backup.sh
~/gitlab/backup.sh && ls -lh ~/gitlab-backups/
crontab -e
```

Add the line:

```text
30 3 * * * /home/deploy/gitlab/backup.sh >> /home/deploy/gitlab-backups/backup.log 2>&1
```

### Restoring

**On the server, in `~/gitlab`**, unpack the configuration back into place (it holds the encryption key), then stop the application while leaving the container running:

```bash
docker compose exec gitlab gitlab-ctl stop puma
docker compose exec gitlab gitlab-ctl stop sidekiq
```

Restore the data, giving the archive label — the file name without the `_gitlab_backup.tar` suffix:

```bash
docker compose exec gitlab gitlab-backup restore BACKUP=1757250000_2026_09_07_19.3.1
```

Re-read the configuration and check:

```bash
docker compose restart gitlab
docker compose exec gitlab gitlab-ctl status
```

**Rehearse restores in advance, on a separate machine.** With GitLab this matters especially: a backup without `gitlab-secrets.json` looks intact right up to the moment you need to decrypt a CI/CD variable.

## Running it in production

### What to watch

**On the GitLab server:**

```bash
docker compose ps                              # container state
docker compose exec gitlab gitlab-ctl status   # state of the services inside
df -h /                                        # free disk space
free -h                                        # memory
```

Disk matters more here than in other installations: repositories and artifacts grow by themselves. The warning threshold is 80%.

Set up an **external uptime check** against `https://gitlab.example.com/-/health`. That is GitLab's own service endpoint; it answers without authentication and reports whether the instance is alive.

Keep an eye on the certificate separately — GitLab sends warnings to the address in `letsencrypt['contact_emails']`, so make sure that is a mailbox you read rather than a placeholder.

### Copies that live off the server

The arrangement is the same as in the other guides in this series: the copies are **pulled by another machine** rather than pushed by the server. Then the credentials for the archive are not stored on the server and do not fall to whoever breaks into it.

```bash
rsync -az --delete deploy@SERVER_IP:~/gitlab-backups/ ~/gitlab-offsite/
```

For GitLab that rule is especially apt: the server holds the source code of every project, which makes it the most attractive target you own.

### What this design gives you, and what it does not

It gives you: a closed perimeter, HTTPS with a self-renewing certificate, a runner isolated from GitLab, log rotation, automatic system updates, SSH brute-force protection and a backup that includes the encryption key.

It does not give you high availability. GitLab runs on one machine; if it fails, both the repositories and the builds stop. For a team that is usually acceptable — every developer has the code locally — but the pipelines halt, and recovery takes as long as deploying from a backup. A resilient design needs an external database, shared storage for the repositories and several application nodes; that is a different guide.

## Verification checklist

- [ ] GitLab server created: Ubuntu LTS, at least 8 GB of RAM
- [ ] A second server created for the runner
- [ ] User `deploy` created with sudo rights, key login works
- [ ] Password login and root login disabled
- [ ] fail2ban installed, automatic security updates enabled
- [ ] Firewall enabled: 22, 80, 443 and 2222 open
- [ ] Docker installed, log rotation configured
- [ ] Domain A record points at the server IP
- [ ] `compose.yaml` created, version pinned, domain and email replaced
- [ ] `gitlab_shell_ssh_port` matches the published port 2222
- [ ] Container reports healthy
- [ ] HTTPS opens, http redirects to https
- [ ] Root password changed, open sign-up disabled
- [ ] `ssh -T -p 2222` answers with a greeting
- [ ] Runner created in the UI and registered with a `glrt-` token
- [ ] Runner runs on a separate machine
- [ ] Test pipeline passed with two green stages
- [ ] Backup includes both the archive and the config directory with the key
- [ ] Backups are pulled to another machine
- [ ] Restore tested on a separate machine
- [ ] Upgrade path calculated with the stops calculator

## What we ended up with

GitLab CE 19.3 is running on the server, reachable at your domain over HTTPS with a certificate that renews itself. Git works over both HTTPS and SSH, and repository addresses show the correct port.

CI/CD is configured and proven with a live pipeline: a change is pushed to the repository, the runner picks up the job and runs the build in a container. The runner sits on a separate machine, so the ability to run arbitrary commands inside it does not grant access to the repositories and keys.

The backup covers both parts — the data and the encryption key — and a tested restore is what separates a backup from a folder full of archives. Upgrading is described as a route with required stops rather than as advice to change a tag.

What remains is what this was all for: creating the team's projects and describing pipelines in them rather more interesting than the test one.

---

*Verified in September 2026 against GitLab CE 19.3.1, Ubuntu 24.04 LTS, Docker Compose v2 and GitLab Runner with the Docker executor.*
