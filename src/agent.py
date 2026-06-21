import logging
import os
from google import genai
from composio import Composio

from src.utils import (
    extract_event_payload,
    extract_pr_identifiers,
    extract_pr_metadata,
    extract_files_list,
    format_files_summary,
    retry_on_exception,
    save_report_to_history
)
from src.config import Config

logger = logging.getLogger("PR_Agent_Core")

class GitHubPREventAgent:
    """
    Main agent that orchestrates the GitHub PR Event analysis workflow.
    Uses Composio SDK actions to gather fresh PR details and files,
    consults Google Gemini for risk assessment, and sends a report to Slack.
    """
    def __init__(self):
        # Initialize configuration settings
        self.slack_channel = Config.SLACK_CHANNEL
        self.model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

        logger.info("Initializing Composio Client...")
        self.composio = Composio(api_key=Config.COMPOSIO_API_KEY)
        # Cache of resolved toolkit/tool versions, required by composio>=0.15 execute().
        self._tool_versions = {}

        logger.info(f"Initializing Google Gemini Client with model '{self.model_name}'...")
        self.gemini = genai.Client(api_key=Config.GEMINI_API_KEY)

    def _resolve_tool_version(self, slug: str) -> str:
        """
        Composio >= 0.15 requires an explicit tool version on every execute() call
        ("latest" is not accepted). Resolve and cache the current version per tool slug.
        Falls back to the COMPOSIO_TOOL_VERSION env var, then to skipping the check.
        """
        if slug in self._tool_versions:
            return self._tool_versions[slug]
        env_version = os.getenv("COMPOSIO_TOOL_VERSION")
        version = env_version
        if not version:
            try:
                tool = self.composio._client.tools.retrieve(slug)
                version = getattr(tool, "version", None)
            except Exception as e:
                logger.warning(f"Could not resolve version for '{slug}': {e}")
                version = None
        self._tool_versions[slug] = version
        return version

    def _execute_tool(self, slug: str, arguments: dict):
        """
        Wrapper around composio.tools.execute that supplies the required tool version.
        """
        version = self._resolve_tool_version(slug)
        kwargs = {"arguments": arguments, "user_id": "default"}
        if version:
            kwargs["version"] = version
        else:
            kwargs["dangerously_skip_version_check"] = True
        return self.composio.tools.execute(slug=slug, **kwargs)
        
    @retry_on_exception(retries=3, delay=2, backoff=2)
    def _fetch_pr_details(self, repo_owner: str, repo_name: str, pr_number: int) -> dict:
        """
        Fetches the complete details and metadata of the Pull Request from GitHub using Composio.
        """
        logger.info(f"Fetching fresh PR #{pr_number} metadata from Composio GITHUB_GET_A_PULL_REQUEST...")
        response = self._execute_tool(
            slug="GITHUB_GET_A_PULL_REQUEST",
            arguments={
                "owner": repo_owner,
                "repo": repo_name,
                "pull_number": pr_number
            }
        )
        if not response.get("successful"):
            raise ValueError(f"Composio GITHUB_GET_PULL_REQUEST failed: {response.get('error')}")
        return response.get("data", {})

    @retry_on_exception(retries=3, delay=2, backoff=2)
    def _fetch_pr_files(self, repo_owner: str, repo_name: str, pr_number: int) -> list:
        """
        Lists all the files changed in the pull request using Composio.
        """
        logger.info(f"Fetching changed files for PR #{pr_number} from Composio GITHUB_LIST_PULL_REQUESTS_FILES...")
        response = self._execute_tool(
            slug="GITHUB_LIST_PULL_REQUESTS_FILES",
            arguments={
                "owner": repo_owner,
                "repo": repo_name,
                "pull_number": pr_number
            }
        )
        if not response.get("successful"):
            raise ValueError(f"Composio GITHUB_LIST_PULL_REQUEST_FILES failed: {response.get('error')}")
        return response.get("data", [])

    @retry_on_exception(retries=3, delay=2, backoff=2)
    def _generate_report(self, prompt: str) -> str:
        """
        Sends the PR information and file diffs to Google Gemini API to analyze risk and generate a report.
        """
        logger.info("Sending code details to Gemini API...")
        gemini_response = self.gemini.models.generate_content(
            model=self.model_name,
            contents=prompt
        )
        return gemini_response.text

    @retry_on_exception(retries=3, delay=2, backoff=2)
    def _post_to_slack(self, report_text: str) -> bool:
        """
        Sends the final Markdown report to the configured Slack channel using Composio.
        """
        logger.info(f"Posting report to Slack channel '{self.slack_channel}' via Composio...")
        response = self._execute_tool(
            slug="SLACK_CHAT_POST_MESSAGE",
            arguments={
                "channel": self.slack_channel,
                "text": report_text
            }
        )
        if not response.get("successful"):
            raise ValueError(f"Composio SLACK_CHAT_POST_MESSAGE failed: {response.get('error')}")
        # Persist the report for the UI demo
        try:
            from pathlib import Path
            report_path = Path(__file__).resolve().parents[1] / "last_report.txt"
            report_path.write_text(report_text, encoding="utf-8")
        except Exception as e:
            logger.warning(f"Failed to write last report to file: {e}")
        return True

    def process_pr_event(self, event, source: str = "real") -> bool:
        """
        Receives an incoming trigger event, checks if it's a merged PR, 
        fetches PR details and file changes via Composio, queries Gemini for analysis, 
        and posts the report to Slack.
        """
        try:
            logger.info("Processing incoming GitHub event...")
            payload = extract_event_payload(event)

            if not payload:
                logger.warning("Event payload is empty. Ignoring event.")
                return False

            # Normalize identifiers from either Composio's flat payload
            # (keys: action, number, title, url, ...) or the raw/mock GitHub
            # webhook shape (nested pull_request / repository objects).
            action = payload.get("action")
            repo_owner, repo_name, pr_number = extract_pr_identifiers(payload)

            # Only act on a closed PR. GitHub also uses action="closed" for merges;
            # the authoritative merge check happens below against fresh PR metadata.
            if action and action != "closed":
                logger.info(f"PR action is '{action}', not a close/merge. Ignoring event.")
                return False

            if not (repo_owner and repo_name and pr_number):
                logger.info("Event is not a recognizable Pull Request event. Ignoring event.")
                return False

            logger.info(f"First-pass: Action={action}, {repo_owner}/{repo_name} PR #{pr_number}")

            # 1. Fetch fresh PR metadata & details from GitHub via Composio GITHUB_GET_PULL_REQUEST
            try:
                pr_details_raw = self._fetch_pr_details(repo_owner, repo_name, int(pr_number))
                pr_details = extract_pr_metadata(pr_details_raw)
            except Exception as e:
                logger.error(f"Failed to fetch PR details from GitHub via Composio: {e}")
                return False

            # Double-check merge status from fresh metadata to ensure correctness
            is_really_merged = pr_details.get("merged", False) or pr_details.get("merged_at") is not None
            if not is_really_merged:
                logger.info(f"Fresh PR metadata indicates PR #{pr_number} is NOT merged. Skipping workflow.")
                return False

            # Extract metadata from fresh GitHub state
            pr_title = pr_details.get("title", "No Title")
            author = pr_details.get("user", {}).get("login", "Unknown")
            description = pr_details.get("body", "No description provided.")

            logger.info(f"PR #{pr_number} merge confirmed. Owner: {repo_owner}, Repo: {repo_name}, Author: {author}")

            # 2. Fetch changed files list using Composio GITHUB_LIST_PULL_REQUEST_FILES
            files_summary = ""
            try:
                files_raw = self._fetch_pr_files(repo_owner, repo_name, int(pr_number))
                files = extract_files_list(files_raw)
                logger.info(f"Successfully retrieved {len(files)} changed files from GitHub.")
                files_summary = format_files_summary(files)
            except Exception as e:
                logger.error(f"Failed to list PR files via Composio: {e}")
                files_summary = f"Could not retrieve changed files due to execution error: {e}"

            # 3. Construct the AI analysis prompt
            logger.info("Constructing prompt for Gemini analysis...")
            prompt = self._build_prompt(
                repo_name=repo_name,
                pr_title=pr_title,
                author=author,
                description=description,
                files_summary=files_summary
            )

            # 4. Request summary from Gemini
            try:
                ai_report = self._generate_report(prompt)
                logger.info("Gemini analysis generated successfully.")
            except Exception as e:
                logger.error(f"Gemini API call failed: {e}")
                ai_report = (
                    f"⚠️ AI Analysis Failed\n\n"
                    f"Could not complete Gemini PR analysis due to an error: {e}"
                )

            # Format the final Slack message
            final_report = ai_report.strip()
            if final_report.startswith("```"):
                lines = final_report.splitlines()
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines and lines[-1].startswith("```"):
                    lines = lines[:-1]
                final_report = "\n".join(lines).strip()

            # 5. Post formatted report to Slack via Composio
            try:
                self._post_to_slack(final_report)
                logger.info("Report posted to Slack successfully.")
                save_report_to_history(
                    repo_name=repo_name,
                    pr_title=pr_title,
                    author=author,
                    pr_number=int(pr_number),
                    report_text=final_report,
                    source=source,
                    slack_posted=True
                )
                return True
            except Exception as e:
                logger.error(f"Failed to send Slack message: {e}")
                save_report_to_history(
                    repo_name=repo_name,
                    pr_title=pr_title,
                    author=author,
                    pr_number=int(pr_number),
                    report_text=final_report,
                    source=source,
                    slack_posted=False
                )
                return False

        except Exception as e:
            logger.error(f"Error processing PR event: {e}", exc_info=True)
            return False

    def _build_prompt(self, repo_name: str, pr_title: str, author: str, description: str, files_summary: str) -> str:
        """
        Builds the prompt that guides Gemini to output the exact Slack report structure.
        """
        return f"""You are an expert release engineer and security auditor.
Analyze the following Pull Request information and its file changes / diffs.
Your job is to generate a concise, high-impact deployment readiness report that will be posted directly to Slack.

PR Details:
- Repository: {repo_name}
- PR Title: {pr_title}
- Author: {author}
- Description: {description}

Code Changes:
{files_summary}

---

Respond ONLY with the completed template below.
Do not wrap your response in markdown code blocks (like ```text or ```). Just return the raw text report.
Make sure the Risk Level is one of: Low, Medium, High.
Ensure Deployment Notes highlight any configuration changes, migration requirements, or critical considerations.

Template:
🚀 Deployment Readiness Report

Repository: {repo_name}
PR: {pr_title}
Author: {author}

AI Summary:
[Provide a 1-2 sentence description of what the PR accomplishes and its scope.]

Risk Level:
[Low/Medium/High]

Deployment Notes:
[Provide brief note about database migrations, environment variables, dependencies, or external API impact. If none, write 'No special deployment requirements.']

Recommended Tests:
- [Test case 1]
- [Test case 2]
- [Test case 3]
"""
