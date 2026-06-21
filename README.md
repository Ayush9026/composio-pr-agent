# GitHub PR Event Agent 🚀

An event-driven AI agent that automatically posts a **Deployment Readiness Report** to Slack the moment a Pull Request is merged on GitHub.

When you merge a PR, this agent reads the changed files, asks **Google Gemini** to assess the risk, and drops a clean report into your Slack channel — no manual work, no polling, no servers to expose.

Built with **Python**, **[Composio](https://composio.dev)**, and the **Google Gemini API**.

---

## 🧠 How it works (in one picture)

```
  GitHub                Composio              Your Agent            Gemini AI            Slack
 (PR merged)  ──▶  (catches the event)  ──▶  (main.py)   ──▶   (writes report)  ──▶  (posts it)
```

1. You **merge a PR** on your GitHub repo.
2. **Composio** catches that event and pushes it straight to your running agent — no ngrok, no public server.
3. The **agent** asks Composio to fetch the PR details and changed files from GitHub.
4. It sends those to **Gemini**, which writes a Deployment Readiness Report.
5. The agent asks Composio to **post the report to Slack**.

All of this happens in **under a second** after the merge.

---

## ⭐ Why Composio is the heart of this project

Normally, connecting to GitHub and Slack means juggling webhooks, ngrok tunnels, OAuth scopes, and access tokens. **Composio removes all of that.** In this project, Composio does **three jobs** for you:

| Job | Without Composio | With Composio |
| :-- | :-- | :-- |
| **Receive GitHub events** | Run a web server + expose it with ngrok + register webhooks | `composio.triggers.subscribe()` — events come to you |
| **Call GitHub & Slack APIs** | Manage tokens, OAuth, rate limits, refreshes | `composio.tools.execute(slug=...)` — one line |
| **Stay authenticated** | Store and rotate secrets yourself | Composio holds your connections securely |

Your code never stores a GitHub token or a Slack token. You authorize **once** with the Composio CLI, and the agent just calls actions by name like `GITHUB_LIST_PULL_REQUESTS_FILES` and `SLACK_CHAT_POST_MESSAGE`. That's the magic — **your Python stays tiny, Composio handles the messy integration layer.**

---

## ✅ Prerequisites

- **Python 3.8+** installed
- A **GitHub** account + a repo you can merge PRs on
- A **Slack** workspace where you can post messages
- A free **[Composio](https://app.composio.dev)** account
- A free **[Google AI Studio](https://aistudio.google.com)** account (for the Gemini key)

---

## 🚀 Setup — 4 simple steps

> 💡 You will **never edit any Python code**. All your settings live in one `.env` file.

### Step 1 — Get the project & install

```bash
# Clone the repo
git clone https://github.com/<your-username>/<this-repo>.git
cd <this-repo>

# Create and activate a virtual environment
python -m venv venv
# Windows:
.\venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Step 2 — Connect your accounts to Composio

Log in to Composio and link **your own** GitHub and Slack:

```bash
composio login
composio add github     # opens a browser to authorize GitHub
composio add slack      # opens a browser to authorize Slack
```

### Step 3 — Fill in your `.env` file

Copy the template and open it:

```bash
# Windows
copy .env.example .env
# macOS / Linux
cp .env.example .env
```

Now fill in **your own** values:

```ini
# Composio API key — from https://app.composio.dev/settings
COMPOSIO_API_KEY=your_composio_api_key_here

# Gemini API key — from https://aistudio.google.com
GEMINI_API_KEY=your_gemini_api_key_here

# Slack channel ID where reports are posted (e.g. C08XXXXXXXX)
SLACK_CHANNEL=your_slack_channel_id_here

# 👇 THIS is the only place you point the agent at YOUR repo
GITHUB_OWNER=your_github_username
GITHUB_REPO=your_repo_name
```

> 📍 **Pointing it at your own repo:** just set `GITHUB_OWNER` and `GITHUB_REPO`.
> Example: for `https://github.com/octocat/hello-world`, set `GITHUB_OWNER=octocat` and `GITHUB_REPO=hello-world`.

**Where do I find my Slack Channel ID?** In Slack, right-click your channel → **View channel details** → copy the ID at the bottom (starts with `C`).

### Step 4 — Register the trigger on your repo

This tells Composio to watch **your** repository for merged PRs:

```bash
python setup_trigger.py
```

You should see: `[OK] Trigger created and enabled for <owner>/<repo>`. ✅

---

## ▶️ Running the agent

### Option A — Quick test (recommended first)

Run the full workflow instantly using sample data. It calls Gemini and posts a **real** report to your Slack channel — a great way to confirm everything is wired up:

```bash
python main.py --test
```

Check your Slack channel — you should see a Deployment Readiness Report appear. 🎉

### Option B — Live mode (real PR merges)

Start the listener and leave it running:

```bash
python main.py
```

Now go to your GitHub repo, open a Pull Request, and **merge** it. Within a second, the report lands in Slack automatically.

### Option C — Web UI (optional)

There's also a lightweight Flask dashboard to view past reports and trigger a test from your browser:

```bash
python ui/app.py
```

Then open **http://localhost:5000**.

> On Windows, `setup_and_run.ps1` can do the install + launch both the UI and listener for you in one command.

---

## 📝 Sample output

A merged PR produces a Slack message like this:

```text
🚀 Deployment Readiness Report

Repository: payment-service
PR: Add Stripe webhook retry handling
Author: ayush

AI Summary:
Adds exponential backoff retry logic for failed Stripe webhook deliveries.

Risk Level:
Medium

Deployment Notes:
No database migrations required. Add STRIPE_RETRY_LIMIT (default: 3) to your environment config.

Recommended Tests:
- Retry validation
- Duplicate event handling
- Failure recovery testing
```

---

## 📁 Project structure

```text
.
├── .env.example         # Settings template — copy to .env and fill in
├── requirements.txt     # Python dependencies
├── main.py              # Entry point: live listener + --test runner
├── setup_trigger.py     # Registers the GitHub PR trigger on your repo (reads .env)
├── mock_payload.json    # Sample PR data used by `python main.py --test`
├── setup_and_run.ps1    # Windows one-command bootstrap (optional)
├── src/
│   ├── config.py        # Loads & validates your .env settings
│   ├── agent.py         # The core workflow: Composio + Gemini + Slack
│   └── utils.py         # Parses events, formats diffs, saves reports
└── ui/
    ├── app.py           # Optional Flask dashboard
    └── templates/       # Dashboard HTML
```

---

## 🛟 Troubleshooting

| Problem | Fix |
| :-- | :-- |
| `Missing configuration` error on start | A value in `.env` is empty or still a placeholder. Re-check Step 3. |
| `GITHUB_OWNER and GITHUB_REPO must be set` | You skipped those two lines in `.env`. Add them, then re-run `setup_trigger.py`. |
| No Slack message appears | Make sure you ran `composio add slack` and that `SLACK_CHANNEL` is the channel **ID** (starts with `C`). |
| Merge doesn't trigger anything | Confirm `python setup_trigger.py` printed `[OK]`, and that `python main.py` is still running. |
| `No ACTIVE GitHub connected account` | Re-run `composio add github` to re-authorize. |

---

## 🔒 A note on secrets

Your real keys live in `.env`, which is **git-ignored** — it never gets uploaded. Only `.env.example` (with placeholders) is shared. If you ever expose a key by accident, rotate it from the provider's dashboard.

---

## 📚 Learn more about Composio

- Docs: https://docs.composio.dev
- Dashboard: https://app.composio.dev
- The whole reason this project is so short is Composio's **triggers** (to receive events) and **tools** (to act on GitHub & Slack). Explore the catalog of 250+ apps you can wire up the same way.

---

Happy shipping! If you build something on top of this, mention Composio — it's doing the heavy lifting. 🛠️
