"""
Creates and enables the GitHub Pull Request trigger on Composio so that
main.py receives real PR merge events.

Binds the trigger explicitly to the ACTIVE GitHub connected account via the
raw trigger_instances.upsert endpoint. This avoids the user_id="default"
ambiguity that occurs when several GitHub accounts share the same user_id
(an expired one would otherwise shadow the active one).

Edit OWNER / REPO below to point at the repository you want to watch.
"""
import os
from dotenv import load_dotenv

load_dotenv(override=True)
from composio import Composio

OWNER = os.getenv("GITHUB_OWNER")
REPO = os.getenv("GITHUB_REPO")
TRIGGER_SLUG = "GITHUB_PULL_REQUEST_EVENT"

if not OWNER or not REPO:
    print("[ERROR] GITHUB_OWNER and GITHUB_REPO must be set in your .env file.")
    raise SystemExit(1)

c = Composio(api_key=os.getenv("COMPOSIO_API_KEY"))

# Pick the ACTIVE GitHub connected account.
github_accounts = [
    a for a in c.connected_accounts.list().items
    if a.toolkit.slug == "github" and a.status == "ACTIVE"
]
if not github_accounts:
    print("[ERROR] No ACTIVE GitHub connected account found. Re-authorize GitHub in Composio.")
    raise SystemExit(1)

account_id = github_accounts[0].id
print(f"Using ACTIVE GitHub account: {account_id}")

# Already have an active PR trigger? Don't create a duplicate.
for inst in c.triggers.list_active().items:
    cfg = getattr(inst, "trigger_config", None) or getattr(inst, "config", None) or {}
    if cfg.get("owner") == OWNER and cfg.get("repo") == REPO:
        print(f"[OK] PR trigger already active for {OWNER}/{REPO}: {inst.id}")
        raise SystemExit(0)

# Create via the raw endpoint so the binding is by connected_account_id, not user_id.
result = c._client.trigger_instances.upsert(
    slug=TRIGGER_SLUG,
    connected_account_id=account_id,
    body_trigger_config_1={"owner": OWNER, "repo": REPO},
)
data = result.model_dump() if hasattr(result, "model_dump") else result
print(f"[OK] Trigger created and enabled for {OWNER}/{REPO}: {data.get('trigger_id')}")
print("main.py will now receive real PR merge events.")
