import json
import logging
import time
import functools

logger = logging.getLogger("PR_Agent_Utils")

def retry_on_exception(retries=3, delay=2, backoff=2, exceptions=(Exception,)):
    """
    Decorator for retrying a function call with exponential backoff on specified exceptions.
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            current_delay = delay
            for attempt in range(1, retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    if attempt == retries:
                        logger.error(f"Function '{func.__name__}' failed after {retries} attempts: {e}")
                        raise
                    logger.warning(
                        f"Function '{func.__name__}' failed (attempt {attempt}/{retries}): {e}. "
                        f"Retrying in {current_delay}s..."
                    )
                    time.sleep(current_delay)
                    current_delay *= backoff
            return None
        return wrapper
    return decorator

def extract_event_payload(event) -> dict:
    """
    Safely extracts the webhook payload from the incoming Composio trigger event.
    Handles events passed as dictionaries, objects, and strings.
    """
    logger.debug(f"Extracting payload from raw event type: {type(event)}")
    
    # If it is a dictionary, inspect its keys
    if isinstance(event, dict):
        # Composio event wrapper might have a "payload" key
        if "payload" in event:
            payload = event["payload"]
            if isinstance(payload, str):
                try:
                    return json.loads(payload)
                except Exception as e:
                    logger.warning(f"Failed to parse payload string from dict: {e}")
                    return {}
            elif isinstance(payload, dict):
                return payload
        return event

    # If it's an object, check for a "payload" attribute
    if hasattr(event, "payload"):
        payload = event.payload
        if isinstance(payload, str):
            try:
                return json.loads(payload)
            except Exception as e:
                logger.warning(f"Failed to parse payload string from object: {e}")
                return {}
        elif isinstance(payload, dict):
            return payload
        return payload

    # If event has a "data" attribute
    if hasattr(event, "data"):
        data = event.data
        if isinstance(data, dict):
            return data.get("payload", data)

    logger.warning("Unknown event format. Returning empty payload dictionary.")
    return {}

def extract_pr_identifiers(payload: dict):
    """
    Extracts (owner, repo, pr_number) from a PR event payload.

    Handles two shapes:
      1. Composio's normalized flat payload, where the identifiers are embedded
         in the 'url' field, e.g. https://github.com/<owner>/<repo>/pull/<number>
      2. The raw / mock GitHub webhook shape with nested 'repository' and
         'pull_request' objects.
    """
    owner = repo = number = None

    # Shape 1: Composio flat payload — parse the html URL.
    url = payload.get("url") or payload.get("html_url")
    if url:
        import re
        m = re.search(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)", url)
        if m:
            owner, repo, number = m.group(1), m.group(2), int(m.group(3))

    # Shape 2: nested webhook payload — fill in anything still missing.
    if not (owner and repo):
        repository = payload.get("repository", {}) or {}
        repo = repo or repository.get("name")
        owner = owner or repository.get("owner", {}).get("login")
    if number is None:
        pr_data = payload.get("pull_request", {}) or {}
        number = pr_data.get("number") or payload.get("number")

    return owner, repo, number

def extract_pr_metadata(response_data) -> dict:
    """
    Safely extracts the PR metadata dictionary from a Composio GITHUB_GET_PULL_REQUEST execution response.
    Handles nested wrappers or direct dictionaries.
    """
    if isinstance(response_data, dict):
        for key in ["response_data", "data"]:
            if key in response_data and isinstance(response_data[key], dict):
                return response_data[key]
        return response_data
    return {}

def extract_files_list(response_data) -> list:
    """
    Safely extracts the list of changed files from a Composio ToolExecutionResponse.
    Accepts lists or dictionaries containing files.
    """
    if isinstance(response_data, list):
        return response_data
    
    if isinstance(response_data, dict):
        # Look for typical keys returned by Composio/GitHub wrapper
        for key in ["files", "response_data", "data"]:
            if key in response_data and isinstance(response_data[key], list):
                return response_data[key]
        
        # If response_data has a single key which is a list
        for key, val in response_data.items():
            if isinstance(val, list):
                return val
                
    logger.warning("Could not extract a valid list of files from response data.")
    return []

def format_files_summary(files: list, max_diff_chars: int = 4000) -> str:
    """
    Formats the list of changed files and their patches (diffs) into a readable
    text summary for the LLM prompt. Diffs are capped to prevent token overflow.
    """
    if not files:
        return "No changed files found or failed to retrieve file list."

    summary_lines = []
    diff_lines = []
    total_diff_chars = 0
    
    summary_lines.append("Changed Files:")
    for file in files:
        filename = file.get("filename", "unknown_file")
        status = file.get("status", "modified")
        additions = file.get("additions", 0)
        deletions = file.get("deletions", 0)
        
        # Add summary line
        summary_lines.append(f"- {filename} ({status}, +{additions} -{deletions})")
        
        # Add patch details if available and within limit
        patch = file.get("patch")
        if patch and total_diff_chars < max_diff_chars:
            chars_remaining = max_diff_chars - total_diff_chars
            if len(patch) > chars_remaining:
                truncated_patch = patch[:chars_remaining] + "\n... [Patch truncated due to size limit]"
                diff_lines.append(f"--- Diff for {filename} ---\n{truncated_patch}\n")
                total_diff_chars = max_diff_chars # hit limit
            else:
                diff_lines.append(f"--- Diff for {filename} ---\n{patch}\n")
                total_diff_chars += len(patch)

    result = "\n".join(summary_lines)
    if diff_lines:
        result += "\n\nFile Diffs:\n" + "\n".join(diff_lines)
        
    return result

def save_report_to_history(repo_name: str, pr_title: str, author: str, pr_number: int, report_text: str, source: str = "real", slack_posted: bool = True):
    """
    Saves the structured PR event report to a history list in reports.json.
    """
    import os
    from datetime import datetime
    
    # Path to reports.json in project root
    reports_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "reports.json"))
    
    new_report = {
        "id": f"{repo_name}_{pr_number}_{int(time.time())}",
        "timestamp": datetime.now().isoformat(),
        "repo_name": repo_name,
        "pr_title": pr_title,
        "author": author,
        "pr_number": pr_number,
        "report_text": report_text,
        "source": source,
        "slack_posted": slack_posted
    }
    
    reports = []
    if os.path.exists(reports_path):
        try:
            with open(reports_path, "r", encoding="utf-8") as f:
                reports = json.load(f)
                if not isinstance(reports, list):
                    reports = []
        except Exception as e:
            logger.warning(f"Error loading existing reports.json: {e}")
            reports = []
            
    reports.insert(0, new_report)
    reports = reports[:50] # Limit to 50 entries
    
    try:
        with open(reports_path, "w", encoding="utf-8") as f:
            json.dump(reports, f, indent=2, ensure_ascii=False)
        logger.info(f"Report saved to history: {reports_path}")
    except Exception as e:
        logger.warning(f"Failed to write to reports.json: {e}")

