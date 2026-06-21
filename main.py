import sys
import os
import json
import logging
from src.config import Config
from src.agent import GitHubPREventAgent

logger = logging.getLogger("PR_Agent_Main")

def run_listener():
    """
    Subscribes to the Composio event listener and processes GitHub PR events in real-time.
    """
    logger.info("Starting real-time GitHub PR Event listener...")
    
    # Start heartbeat thread
    import threading
    import time
    def write_heartbeat():
        heartbeat_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "listener_heartbeat.txt"))
        while True:
            try:
                with open(heartbeat_path, "w") as f:
                    f.write(str(time.time()))
            except Exception:
                pass
            time.sleep(5)
            
    t = threading.Thread(target=write_heartbeat, daemon=True)
    t.start()
    logger.info("Heartbeat thread started.")

    try:
        agent = GitHubPREventAgent()
        
        # Subscribe to Composio triggers
        subscription = agent.composio.triggers.subscribe()
        logger.info("Composio triggers subscription created successfully.")
        
        # Register handler for both uppercase and lowercase GitHub Pull Request event slugs
        @subscription.handle(trigger_slug="GITHUB_PULL_REQUEST_EVENT")
        @subscription.handle(trigger_slug="github_pull_request_event")
        def handle_event(event):
            logger.info("Received event trigger from Composio!")
            success = agent.process_pr_event(event)
            if success:
                logger.info("Successfully processed PR event and posted Slack report.")
            else:
                logger.warning("PR event was skipped or failed processing.")
                
        logger.info("Listening for 'GITHUB_PULL_REQUEST_EVENT' events. Press Ctrl+C to exit.")
        subscription.wait_forever()
        
    except KeyboardInterrupt:
        logger.info("Shutting down agent listener gracefully...")
    except Exception as e:
        logger.critical(f"Fatal error in listener: {e}", exc_info=True)
        sys.exit(1)

def run_local_test(mock_file_path: str = None):
    """
    Runs a local test using a mock payload file or a built-in mock payload.
    """
    logger.info("Initializing agent in local testing mode...")
    agent = GitHubPREventAgent()
    
    mock_payload = None
    if mock_file_path and os.path.exists(mock_file_path):
        logger.info(f"Loading mock payload from '{mock_file_path}'...")
        try:
            with open(mock_file_path, "r", encoding="utf-8") as f:
                mock_payload = json.load(f)
        except Exception as e:
            logger.error(f"Failed to read mock file: {e}")
            return
    else:
        logger.info("Using built-in mock payload (Add Stripe webhook retry handling)...")
        # Standard GitHub 'closed' event payload with 'merged: True'
        mock_payload = {
            "action": "closed",
            "number": 1,
            "pull_request": {
                "number": 1,
                "title": "Add Stripe webhook retry handling",
                "body": "This PR adds exponential backoff retry logic to failed Stripe webhook deliveries. Resolves issue #89.",
                "merged": True,
                "merged_at": "2026-06-14T14:00:00Z",
                "user": {
                    "login": "ayush"
                },
                "base": {
                    "repo": {
                        "name": "payment-service",
                        "owner": {
                            "login": "composiohq"
                        }
                    }
                }
            },
            "repository": {
                "name": "payment-service",
                "owner": {
                    "login": "composiohq"
                }
            }
        }
    
    # Process event
    logger.info("Processing test PR event...")
    success = agent.process_pr_event(mock_payload, source="mock")
    if success:
        logger.info("Test completed successfully! Verify the Slack message in your channel.")
    else:
        logger.error("Test failed. Check the logs above for details.")

def main():
    # 1. Validate environment configuration
    try:
        Config.validate()
    except ValueError as e:
        logger.error(e)
        print("\n[ERROR] Configuration check failed! Please ensure you have set up your .env file properly.")
        print("See .env.example for details.\n")
        sys.exit(1)

    # 2. Check for CLI arguments (testing mode)
    if len(sys.argv) > 1 and sys.argv[1] in ["--test", "-t"]:
        mock_path = sys.argv[2] if len(sys.argv) > 2 else None
        run_local_test(mock_path)
    else:
        run_listener()

if __name__ == "__main__":
    main()
