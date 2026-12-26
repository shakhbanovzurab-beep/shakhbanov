---
title: "Installing JupyterHub"
slug: deploy-jupyterhub
post: deploy-jupyterhub
locale: en
lead: "Four ways to deploy Jupyter — locally, The Littlest JupyterHub, Docker and Kubernetes — and which one to pick. Versions as of September 2026: JupyterHub 6.0, JupyterLab 4.6."
seo_title: "Install JupyterHub: local, TLJH, Docker, Kubernetes (2026)"
seo_description: "How to deploy Jupyter and JupyterHub: local install, The Littlest JupyterHub, Docker and Zero to JupyterHub for Kubernetes. Which method to choose and why."
seo_keywords: "jupyterhub, install jupyterhub, jupyter notebook, jupyterlab, the littlest jupyterhub, tljh, jupyterhub docker, zero to jupyterhub, kubernetes"
og_title: "JupyterHub: four ways to deploy it and which one to choose"
og_description: "From a local Jupyter to Kubernetes: four installation methods with current versions and an honest comparison."
updated: 2026-10-08
---

Jupyter is an environment where code, the results of running it and the explanations all live in one document. For one person it is enough to install it on your own machine. As soon as there is more than one user, **JupyterHub** appears — a layer that gives everyone their own environment, separates access and survives everyone showing up to work at once.

There are four ways to deploy this, and they differ not in "difficulty" but in the scale they are built for. Picking the wrong one is the most expensive mistake in this area: it shows up not on installation day but six months later, when moving is already painful.

This guide was verified in September 2026.

## What changed, if you have read about this before

The Jupyter ecosystem has been rebuilt over the last few years, and half the guides on the internet describe something that no longer exists.

**Classic Jupyter Notebook is gone — and at the same time it is not.** Notebook version 7 is built on JupyterLab: installing the `notebook` package pulls in `jupyterlab` as a dependency. These are not two competing products but two interfaces over the same machinery. Notebook is simpler and shows a single document; Lab gives you panels, a file browser and a terminal. The old Notebook 6, with its own engine, is history.

**JupyterHub 6.0 was released on 1 September 2026** and requires Python 3.10 or newer. It carries breaking changes: server spawn options in the URL must now be prefixed with `opt-`, statsd metrics were removed, and named-server naming rules were tightened.

**The version you get depends on how you install it.** This is not obvious and it matters: a standalone install and the Docker image give you JupyterHub 6.0, while the Zero to JupyterHub chart 4.4.2 ships 5.5.2 inside. So on Kubernetes you will not have the newest release, and that is normal — the chart catches up with a lag.

## Which method to choose

Read the table before you install anything.

| Method | Who it is for | Users | What you need to know |
|---|---|---|---|
| **Local** | One person on their own machine | 1 | Nothing |
| **The Littlest JupyterHub** | A class, a course, a small team | 0–100 | Basic Linux |
| **JupyterHub in Docker** | A team that needs different environments | 10–100 | Docker |
| **Zero to JupyterHub (Kubernetes)** | An organisation with load in waves | 100+ | Kubernetes, properly |

Three pointers so you do not get this wrong.

**If there is one user, do not install JupyterHub.** It solves the problem of separating users, which you do not have, and in exchange brings a proxy, a database and process management. A local install is enough.

**If there are fewer than a hundred users and their environments are similar, take TLJH.** The official documentation describes it exactly that way: "a simple JupyterHub distribution for a small (0-100) number of users on a single server". Installation is one command.

**Kubernetes is chosen for the shape of the load, not the number of users.** Z2JH pays off when a hundred people arrive at the start of a class and leave ninety minutes later: the cluster brings nodes up for the peak and shuts them down afterwards. If the load is steady, the same hundred people are served more cheaply by one large server. A cluster for twenty people is a monthly bill and a requirement to know how to fix it.

## What you will need

It depends on the method:

- **Local** — your computer and Python 3.10 or newer.
- **TLJH** — a server running a current LTS release of Ubuntu or Debian, at least 1 GB of RAM (realistically budget 512 MB to 1 GB per concurrently working user), and a domain name.
- **Docker** — the same plus Docker installed.
- **Kubernetes** — a working cluster and someone who knows how to run it.

The server methods need a domain: without one there is no HTTPS, and without HTTPS your users' passwords travel the network in clear text.

## Method 1. Locally on your own machine

The quickest path: one command and a browser. Right when you work alone.

### Installation

Jupyter is a Python program, and installing it into the system Python is a bad idea: sooner or later its library versions will collide with something else. Give it its own environment.

**On your computer:**

```bash
python3 -m venv ~/jupyter-env
source ~/jupyter-env/bin/activate
pip install --upgrade pip
pip install jupyterlab
```

On Windows the second line looks different: `~\jupyter-env\Scripts\activate`.

Check the version:

```bash
jupyter lab --version
```

Expected result: a number like `4.6.3` or newer.

> **`jupyterlab` or `notebook`?** Install `jupyterlab` — the full interface with a file browser, tabs and a terminal. If you prefer the "one document filling the screen" look, install `notebook` instead: it will bring JupyterLab along as a dependency anyway, because Notebook 7 is built on it. The reverse is not true — `jupyterlab` does not give you the Notebook interface — so when in doubt install both: `pip install jupyterlab notebook`.

### Running it

```bash
jupyter lab
```

The command starts a server and opens a browser. The terminal prints a line with the address and a token:

```text
    To access the server, open this file in a browser:
        file:///home/user/.local/share/jupyter/runtime/jpserver-1234-open.html
    Or copy and paste one of these URLs:
        http://localhost:8888/lab?token=8f4a2b...
```

**The token in the URL is the password.** It exists because a server started without one would hand the ability to execute arbitrary code to anyone who can reach port 8888.

This is what the working window looks like:

![The JupyterLab interface](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/iaIaY-S2-u-hdYUjpaHZZg.webp)

*The JupyterLab launcher: notebook, console, terminal and text files. The file browser is on the left and tabs are along the top, so several documents can stay open at once.*

To stop the server, press Ctrl+C in the terminal where it runs and confirm.

> **Do not expose a local Jupyter to the internet.** Plenty of advice online suggests running it with `--ip=0.0.0.0` and forwarding a port so you can "work remotely". Do not: Jupyter executes arbitrary code as your user, and the only protection is the token in the URL, which ends up in browser history, proxy logs and other people's bookmarks. If you need access from another machine, use either an SSH tunnel — `ssh -L 8888:localhost:8888 user@server` — or JupyterHub from the sections below.

## Preparing a server for the multi-user methods

Methods 2 and 3 run on a server, and their preparation is the same. If your server is already set up properly — a non-root user, key login, a firewall — skip to the method you need.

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
nslookup jupyter.example.com
```

Without a working record no certificate will be issued: Let's Encrypt verifies ownership by connecting to the domain.

## Method 2. The Littlest JupyterHub

TLJH is a JupyterHub distribution for a single server. It installs Python itself, sets up the services itself, obtains the certificate itself and separates users itself. It is the shortest path to a working multi-user Jupyter.

### Installation

**On the server**, one command:

```bash
curl -L https://tljh.jupyter.org/bootstrap.py \
  | sudo -E python3 - --admin deploy
```

Let us unpack that, because running a downloaded script as `root` deserves understanding.

- `curl -L` downloads the installer and `sudo -E python3 -` runs it as administrator: TLJH installs system packages and creates services, which an ordinary user cannot do.
- `--admin deploy` makes your user an administrator. The password is set on first login — **whatever you type into the form becomes the password**.

Installation takes five to fifteen minutes. Expected result at the end: the line `Done!`.

Check that the service came up:

```bash
sudo systemctl status jupyterhub --no-pager | head -5
```

Expected result: `active (running)`.

### Turn on HTTPS

TLJH can obtain a Let's Encrypt certificate itself. **On the server**, with your domain and email:

```bash
sudo tljh-config set https.enabled true
sudo tljh-config set https.letsencrypt.email YOUR_EMAIL
sudo tljh-config add-item https.letsencrypt.domains jupyter.example.com
sudo tljh-config reload proxy
```

The `reload` applies the settings without restarting user servers — anyone working at that moment notices nothing.

Check **on your computer**:

```bash
curl -I https://jupyter.example.com
```

Expected result: status `200` or `30x` with no certificate error.

### First login

Open `https://jupyter.example.com`.

![The JupyterHub login form](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/BMiS_-3x9lp2gA7vx4RsHQ.webp)

*The JupyterHub login form. On the administrator's first login the password becomes whatever you type into this field — make it long right away.*

Log in as `deploy` with any password, which becomes your permanent one. After logging in, JupyterLab opens — the same interface as in the local install, only running on the server and belonging to you personally.

### Add users

Users are added through the admin panel: **File → Hub Control Panel → Admin** in the interface, or directly at `https://jupyter.example.com/hub/admin`.

![The JupyterHub admin panel](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/fPOABUU576eVVRggc3DGTQ.webp)

*The admin panel: the list of users, the state of their servers and buttons to stop them. New users are added here through "Add Users".*

For every user TLJH creates a system account and a separate home directory: one person's files are not visible to another.

### Shared libraries

A library one user installs for themselves is not available to the others. To add a package **for everyone**, install it into the shared environment:

```bash
sudo -E /opt/tljh/user/bin/pip install pandas scikit-learn
```

This is the path that separates TLJH from "I just installed Jupyter": it has a dedicated user environment shared by everyone, and the system Python stays untouched.

### Cap the appetite

By default one user can eat all the server's memory and take everyone else's work down with it. Set a ceiling:

```bash
sudo tljh-config set limits.memory 2G
sudo tljh-config reload
```

Two gigabytes per user is a reasonable starting point for analytical work. Note that this is a limit per user, not per server: size the total memory by the number of people working at the same time, not the number of accounts.
## Method 3. JupyterHub in Docker

This method is chosen when users need **different environments**, or when it matters that one person's work cannot disturb another's or the system itself. Each user gets their own container: their own libraries, their own limits, their own isolation.

The price is a more involved setup than TLJH, and a new responsibility: JupyterHub manages Docker, which means it has access to the Docker socket.

### Prepare the directory and network

**On the server**, after the shared preparation above:

```bash
mkdir -p ~/jupyterhub && cd ~/jupyterhub
docker network create jupyterhub-net
```

A dedicated network lets the hub and the user containers find each other by name.

### Build the hub image

The official image contains neither the spawner nor the authenticator — those are installed on top.

```bash
cat > Dockerfile <<'EOF'
FROM jupyterhub/jupyterhub:6.0.0

RUN python3 -m pip install --no-cache-dir \
      dockerspawner==14.0.0 \
      jupyterhub-nativeauthenticator==1.3.0
EOF
```

### Describe the hub configuration

```bash
nano jupyterhub_config.py
```

Paste:

```python
c = get_config()  # noqa

# Every user gets their own container.
c.JupyterHub.spawner_class = "dockerspawner.DockerSpawner"
c.DockerSpawner.image = "quay.io/jupyter/base-notebook:2026-06-24"
c.DockerSpawner.network_name = "jupyterhub-net"

# The address a user container uses to reach the hub. Without it the container
# looks for the hub on 127.0.0.1 — that is, on itself — the server never comes
# up, and the log shows an endless wait.
c.JupyterHub.hub_ip = "0.0.0.0"
c.JupyterHub.hub_connect_ip = "jupyterhub"

# User data survives a restart: the container is disposable, the named volume
# is not.
c.DockerSpawner.notebook_dir = "/home/jovyan/work"
c.DockerSpawner.volumes = {"jupyterhub-user-{username}": "/home/jovyan/work"}
c.DockerSpawner.remove = True

# A memory ceiling per user: without it one heavy computation stops everyone
# else from working.
c.Spawner.mem_limit = "2G"

# Sign-up with administrator approval: people can create an account
# themselves, but cannot work until it is approved.
c.JupyterHub.authenticator_class = "nativeauthenticator.NativeAuthenticator"
c.NativeAuthenticator.open_signup = False
c.Authenticator.admin_users = {"admin"}

c.JupyterHub.bind_url = "http://:8000"
```

Two places trip people up most often.

**`hub_connect_ip`** is the most common reason for "the server starts forever". A user container has to tell the hub it has come up. If you do not say what name to look for, the container tries to reach itself and the launch hangs with no clear error.

**The named volume in `volumes`.** The user container is disposable — `remove = True` deletes it on exit. Anything not in a volume disappears with it. The `{username}` template gives everyone their own.

### Describe the container

```bash
nano compose.yaml
```

```yaml
name: jupyterhub

services:
  jupyterhub:
    build: .
    image: jupyterhub-local:6.0.0
    container_name: jupyterhub
    restart: unless-stopped
    networks:
      - jupyterhub-net
    ports:
      - "127.0.0.1:8000:8000"
    volumes:
      - ./jupyterhub_config.py:/srv/jupyterhub/jupyterhub_config.py:ro
      - /var/run/docker.sock:/var/run/docker.sock
      - jupyterhub-data:/srv/jupyterhub
    environment:
      DOCKER_NOTEBOOK_IMAGE: quay.io/jupyter/base-notebook:2026-06-24

volumes:
  jupyterhub-data:

networks:
  jupyterhub-net:
    external: true
```

Note `container_name: jupyterhub` — that is the same name as in `hub_connect_ip`, and the two must match.

The port is published on `127.0.0.1`: Nginx will expose it, and there is no route to it from the internet.

> **About the Docker socket.** The `/var/run/docker.sock` line gives the hub the right to create containers — without it the method does not work at all. But access to the socket is equivalent to root on the server, so the machine running JupyterHub should not be the machine where anything else valuable lives. That is the price of isolating users from each other.

Pull the user image in advance, or the first login will wait on a silent download:

```bash
docker pull quay.io/jupyter/base-notebook:2026-06-24
docker compose up -d --build
docker compose logs --tail=20 jupyterhub
```

### Install Nginx and turn on HTTPS

```bash
sudo apt install -y nginx
sudo nano /etc/nginx/sites-available/jupyterhub
```

Paste, replacing the domain:

```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen 80;
    listen [::]:80;
    server_name jupyter.example.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_redirect off;

        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_set_header Upgrade    $http_upgrade;
        proxy_set_header Connection $connection_upgrade;

        # A kernel may compute for a long time, and the connection must not drop.
        proxy_read_timeout 86400s;
    }
}
```

**The `map` block and the `Upgrade` headers are mandatory here, not optional.** JupyterLab keeps a persistent websocket connection: that is how cell results arrive. Without these lines the interface opens but cells "run" forever showing nothing — the most frustrating failure in this setup.

Enable the site and issue the certificate:

```bash
sudo ln -s /etc/nginx/sites-available/jupyterhub /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx

sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d jupyter.example.com --agree-tos -m YOUR_EMAIL --redirect --no-eff-email
```

Renewal needs no setup — the package brings a systemd timer. To check:

```bash
systemctl list-timers certbot.timer
sudo certbot renew --dry-run
```

### First login

Open `https://jupyter.example.com`. Create the `admin` account through **Signup**, then log in: it is already in the administrators list, so it needs no approval. Everyone else signs up themselves and you approve them in the admin panel.

The first launch of a user server takes about half a minute while Docker creates the container and the volume.

## Method 4. Zero to JupyterHub on Kubernetes

I will be deliberately brief here: **an honest Z2JH guide is a separate article**, not because the installation is hard but because it assumes a working cluster, and that is a separate profession.

### When it is justified

Kubernetes is chosen for the shape of the load, not the number of users. If a hundred people arrive at the start of a class and leave ninety minutes later, the cluster brings nodes up for the peak and shuts them down afterwards — you pay for hours rather than a month. With steady load, the same hundred are served more cheaply by one large server running TLJH.

### What to know before you start

**The chart does not ship the newest version.** Z2JH 4.4.2 (September 2026) contains JupyterHub 5.5.2, while a standalone install gives you 6.0. That is normal: the chart catches up with a lag because it carries the proxy, the images and compatibility with them. But do not expect version 6 behaviour from a cluster.

**The cluster has to exist already.** A managed cluster at a cloud provider, with a working load balancer and a storage class for persistent volumes. Standing up Kubernetes in order to run JupyterHub is an order of magnitude more work than the installation itself.

### The general shape of the installation

```bash
helm repo add jupyterhub https://hub.jupyter.org/helm-chart/
helm repo update

helm upgrade --cleanup-on-fail \
  --install jupyterhub jupyterhub/jupyterhub \
  --namespace jupyterhub \
  --create-namespace \
  --version 4.4.2 \
  --values config.yaml
```

Everything substantial lives in `config.yaml`: the user environment image, resources, authentication, storage. The official [Zero to JupyterHub](https://z2jh.jupyter.org/) guide works through it section by section, and paraphrasing it here would do harm — versions change, while an inaccurate paraphrase lives for years.

**What to check before installing:** whether the cluster has a default storage class (otherwise user volumes will not be created), whether it can hand an external address to a load balancer, and whether node autoscaling is configured — without the last one the main reason for choosing Kubernetes disappears.

## What to do when it does not work

### A user server "starts" forever

The most common failure in the Docker method. The cause is almost always the same: the user container cannot reach the hub.

```bash
docker compose logs --tail=50 jupyterhub
```

Check that `c.JupyterHub.hub_connect_ip` in the configuration matches `container_name` in `compose.yaml`, and that both containers are on the same network:

```bash
docker network inspect jupyterhub-net --format '{{range .Containers}}{{.Name}} {{end}}'
```

### The interface opens but cells never run

The websocket is not getting through the proxy. The Nginx configuration must contain the `map` block and both headers — `Upgrade` and `Connection`. After fixing it:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

You can confirm this is the cause in the browser console: it will show connection errors for an address starting with `wss://`.

### TLJH: nothing opens after installation

```bash
sudo systemctl status jupyterhub --no-pager | head -20
sudo journalctl -u jupyterhub -n 50 --no-pager
```

If the service does not come up, the usual obstacle is port 80 already being taken:

```bash
sudo ss -tlnp | grep ':80'
```

TLJH brings its own proxy, so any other web server on port 80 has to be stopped.

### The certificate was not issued

Check in order: `nslookup` from your computer returns the server's address, port 80 is open (`sudo ufw status`), and the domain in the settings matches the one in DNS. For TLJH the settings are visible with:

```bash
sudo tljh-config show
```

For the Docker method, read the Certbot log:

```bash
sudo tail -n 50 /var/log/letsencrypt/letsencrypt.log
```

### A user runs out of memory and the kernel restarts

The symptom is a "Kernel Restarting" message and an interrupted computation. That is the memory ceiling doing its job, and it is the right behaviour: without it the server would take everyone else's work down.

Look at the overall picture:

```bash
free -h
docker stats --no-stream   # for the Docker method
```

You can raise the ceiling (`limits.memory` in TLJH, `c.Spawner.mem_limit` in Docker), but first do the arithmetic: the ceiling multiplied by the number of concurrent users must not exceed the server's memory.

### One user has a library and the others do not

That is how it is meant to work: `pip install` inside a notebook installs the package for that user only. To install it for everyone, use the shared environment — `sudo -E /opt/tljh/user/bin/pip install ...` in TLJH, or rebuild the image in the Docker method.

### Out of disk space

```bash
df -h
du -sh /home/*        # TLJH
docker system df      # Docker
```

With Jupyter the space goes to user data and, in the Docker method, to downloaded images. Unused images are cleared with:

```bash
docker image prune -a
```

## Backups

You need to copy what people created — their files — and what lets you restore access.

**With TLJH** the data lives in home directories and in the hub's database:

```bash
sudo tar czf ~/tljh-home-$(date +%F).tar.gz /home
sudo tar czf ~/tljh-state-$(date +%F).tar.gz /opt/tljh/state
```

The second archive holds the user database and tokens — without it the restored home directories belong to nobody.

**In the Docker method** user files live in named volumes and the hub state in its own:

```bash
docker run --rm -v jupyterhub-user-admin:/data -v "$PWD":/backup alpine \
  tar czf /backup/user-admin-$(date +%F).tar.gz -C /data .
```

You can list the user volumes with:

```bash
docker volume ls --filter name=jupyterhub-user
```

**Pull the copies to another machine.** A copy on the same disk protects only against a mistake in the application, not against the server failing:

```bash
rsync -az --delete deploy@SERVER_IP:~/backups/ ~/jupyter-offsite/
```

And rehearse the restore: a copy you have never restored from is an assumption, not a backup.

## Running it in production

**What to watch.** Memory is the key number: Jupyter consumes it in bursts, and one heavy cell can affect the neighbours.

```bash
free -h
df -h /
docker stats --no-stream          # Docker method
sudo systemctl status jupyterhub  # TLJH
sudo certbot certificates
```

Set up an external uptime check against `https://jupyter.example.com/hub/health` — JupyterHub's own service endpoint, which answers without authentication.

**Limits are mandatory.** A memory ceiling per user is not a fine-tuning option but a condition for a multi-user installation to work at all. Without it the first failed computation stops the whole group.

**What these designs give you, and what they do not.** They give you: user separation, encrypted traffic, automatic certificate renewal, resource limits and tested backups. They do not give you high availability — both TLJH and the Docker method run on one machine. High availability and elasticity are exactly what people go to Kubernetes for; nothing else is worth going there.

## Verification checklist

- [ ] The method was chosen by number of users, not by habit
- [ ] Server: non-root user, key login, password login disabled
- [ ] Firewall enabled; only 22, 80 and 443 open
- [ ] fail2ban and automatic security updates enabled
- [ ] Domain A record points at the server IP
- [ ] JupyterHub installed and the service is active
- [ ] HTTPS works, http redirects to https
- [ ] Websockets get through: a notebook cell runs and shows its result
- [ ] A memory ceiling per user is set
- [ ] At least one unprivileged user exists and their login was tested
- [ ] One user's files are not visible to another
- [ ] Shared libraries are installed into the shared environment
- [ ] Home directories and hub state are backed up
- [ ] Backups are pulled to another machine and a restore was tested
- [ ] An external uptime check is configured

## What we ended up with

Four methods, and the important part is not the installation commands but understanding which one to choose. A local Jupyter for one person, TLJH for a group of up to a hundred, Docker when different environments and hard isolation are needed, Kubernetes when the load arrives in waves.

The server methods are behind HTTPS with a self-renewing certificate, users are separated, resources are capped, and backups are taken and tested. Websockets pass through the proxy — the detail without which the interface looks fine while cells never run.

What remains is what this was all for: open a notebook and compute.

---

*Verified in September 2026: JupyterHub 6.0.0, JupyterLab 4.6.3, Notebook 7.6.2, Zero to JupyterHub chart 4.4.2, Ubuntu 24.04 LTS, Docker Compose v2, Nginx and Certbot.*
